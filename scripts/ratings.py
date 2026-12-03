"""Player ratings: leverage-weighted ridge regression on stints.

Usage: python3 scripts/ratings.py [--include-playoffs] [--boot 200]

Question it answers: with the other nine players on court accounted for, how much win probability
does a team gain per 100 possessions while this player is on the floor, (a) when his team is
ahead and (b) when it is behind?

- Rows: stints (same 10 players), split where the score changes sign, so each row is all-lead,
  all-trail or all-tied from the home team's view.
- Target: home-team win probability added per 100 possessions of average importance, in
  percentage points: the stint's win probability added divided by its total leverage.
- Weights: the stint's total leverage (from scripts/wp_model.py), so close, late possessions
  count most and garbage time counts for almost nothing.
  (Win probability added already grows with leverage. Weighting the raw number by leverage again
  counts leverage twice, and a handful of last-minute possessions then decide every rating: the
  split-half reliability of that version was 0.01. Dividing the target by leverage and then
  weighting by leverage counts it once.)
- Variables: every player on court, +1 for the home five and -1 for the away five. Each player has
  separate variables for games he started and games he came off the bench, and within each, one
  for when his team leads and one for when it trails (tied possessions count half toward each).
  Home court and the score state are included as unpenalised terms.
- Ridge penalty: chosen by 5-fold cross-validation split by game.
- Ranges: bootstrap that resamples whole games, 2.5th to 97.5th percentile.

Writes outputs/player_ratings.csv (reserves only), outputs/ridge_coefs.csv (every player and role,
used by scripts/splits.py) and outputs/ratings_meta.json. With --include-playoffs the same files
go to outputs/playoffs/ and play-in + playoff games are added.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
HOME = [f"h{i}" for i in range(1, 6)]
AWAY = [f"a{i}" for i in range(1, 6)]
OFF = [f"off{i}" for i in range(1, 6)]
DEF = [f"def{i}" for i in range(1, 6)]
TRAIN_TYPES = ["regular", "ist"]
ALPHAS = [250, 500, 1000, 2000, 4000, 8000, 16000, 32000, 64000]
HI_LEV_PCT = 90      # "high leverage" = the top 10% of possessions by leverage
MIN_BENCH_MIN = 150  # reserves below this are left out of the ratings file entirely
PP100 = 1e4          # win probability (0-1) per possession -> percentage points per 100 possessions


def load(include_playoffs=False):
    """Possessions with stint ids, the home team's win probability added, and the score state."""
    p = pd.read_parquet(ROOT / "data" / "possessions.parquet").sort_values(["game_id", "poss_num"]).reset_index(drop=True)
    s = pd.read_parquet(ROOT / "data" / "stints.parquet").sort_values("stint_id")
    if p["leverage"].isna().any():
        raise SystemExit("Run scripts/wp_model.py first: possessions have no leverage yet.")
    assert s["possessions"].sum() == len(p), "stints and possessions are out of sync; rebuild both"
    p["stint_id"] = np.repeat(s["stint_id"].to_numpy(), s["possessions"].to_numpy())
    first = p[p["poss_num"].eq(1)]
    starters = pd.MultiIndex.from_frame(first.melt("game_id", OFF + DEF, value_name="player")[["game_id", "player"]])
    hi_lev = np.percentile(p.loc[p["game_type"].isin(TRAIN_TYPES), "leverage"], HI_LEV_PCT)
    if not include_playoffs:
        p = p[p["game_type"].isin(TRAIN_TYPES)].reset_index(drop=True)
    wpa = (p["wp_end"] - p["wp_start"]).to_numpy()
    p["wpa_home"] = np.where(p["home_off"], wpa, -wpa)
    p["home_state"] = np.sign(p["home_margin_start"]).astype(int)  # 1 lead, -1 trail, 0 tied
    p["hi_lev"] = p["leverage"] >= hi_lev
    return p, starters, hi_lev


def long_table(p, starters):
    """One row per (possession, player on court), from that player's team's point of view."""
    parts = []
    for cols, is_off in [(OFF, True), (DEF, False)]:
        home = p["home_off"].to_numpy() == is_off
        for c in cols:
            parts.append(pd.DataFrame({
                "row": p.index, "game_id": p["game_id"].to_numpy(), "player": p[c].to_numpy(),
                "team": (p["offense"] if is_off else p["defense"]).to_numpy(), "home": home,
                "state": np.where(home, p["home_state"], -p["home_state"]),
                "wpa": np.where(home, p["wpa_home"], -p["wpa_home"]),
                "opp_bench_n": (p["def_bench_n"] if is_off else p["off_bench_n"]).to_numpy(),
            }))
    L = pd.concat(parts, ignore_index=True)
    L["bench"] = ~pd.MultiIndex.from_arrays([L["game_id"], L["player"]]).isin(starters)
    for c in ["leverage", "duration_sec", "hi_lev", "margin_start", "period", "sec_left_period", "game_pace", "home_off"]:
        L[c] = p[c].to_numpy()[L["row"].to_numpy()]
    return L


def design(p, starters):
    """Stint rows and the sparse player matrix. Columns: 2 per (player, role): [lead, trail]."""
    hp = np.where(p["home_off"].to_numpy()[:, None], p[OFF], p[DEF])
    ap = np.where(p["home_off"].to_numpy()[:, None], p[DEF], p[OFF])
    d = pd.DataFrame(np.hstack([hp, ap]), columns=HOME + AWAY)
    d["key"] = p["stint_id"].to_numpy() * 3 + p["home_state"].to_numpy() + 1
    d["game_id"], d["state"] = p["game_id"].to_numpy(), p["home_state"].to_numpy()
    d["w"] = p["leverage"].to_numpy()
    d["wy"] = p["wpa_home"].to_numpy() * PP100  # weight x target = leverage x (WPA / leverage)
    R = d.groupby("key", sort=True).agg(**{c: (c, "first") for c in HOME + AWAY}, game_id=("game_id", "first"),
                                        state=("state", "first"), w=("w", "sum"), wy=("wy", "sum"),
                                        poss=("w", "size")).reset_index(drop=True)
    R = R[R["w"] > 0].reset_index(drop=True)
    R["y"] = R["wy"] / R["w"]

    rows, cols, vals, keys = [], [], [], {}
    for side, sign in [(HOME, 1.0), (AWAY, -1.0)]:
        team_state = R["state"].to_numpy() * int(sign)
        for c in side:
            bench = ~pd.MultiIndex.from_arrays([R["game_id"], R[c]]).isin(starters)
            k = np.array([keys.setdefault(pr, len(keys)) for pr in zip(R[c], bench)])
            for offset, share in [(0, np.select([team_state > 0, team_state == 0], [1.0, 0.5], 0.0)),
                                  (1, np.select([team_state < 0, team_state == 0], [1.0, 0.5], 0.0))]:
                on = share > 0
                rows.append(np.flatnonzero(on)); cols.append(2 * k[on] + offset); vals.append(sign * share[on])
    n_player_cols = 2 * len(keys)
    # Unpenalised terms: home court, and whether the home team is ahead or behind.
    extra = np.column_stack([np.ones(len(R)), R["state"] > 0, R["state"] < 0]).astype(float)
    X = sparse.hstack([sparse.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
                                         shape=(len(R), n_player_cols)), sparse.csr_matrix(extra)]).tocsr()
    penalty = np.r_[np.ones(n_player_cols), np.zeros(extra.shape[1])]
    return R, X, penalty, list(keys)


def ridge(X, y, w, penalty, alpha):
    Xw = X.multiply(w[:, None]).tocsr()
    A = (X.T @ Xw).toarray() + alpha * np.diag(penalty) + 1e-8 * np.eye(X.shape[1])
    return np.linalg.solve(A, Xw.T @ y)


def choose_alpha(R, X, penalty):
    y, w, groups = R["y"].to_numpy(), R["w"].to_numpy(), R["game_id"].to_numpy()
    folds = list(GroupKFold(n_splits=5).split(X, y, groups))
    err = {a: 0.0 for a in ALPHAS}
    base = 0.0
    for tr, te in folds:
        for a in ALPHAS:
            err[a] += np.sum(w[te] * (y[te] - X[te] @ ridge(X[tr], y[tr], w[tr], penalty, a)) ** 2)
        # Reference: no player information at all (penalty so large every player is zero).
        base += np.sum(w[te] * (y[te] - X[te] @ ridge(X[tr], y[tr], w[tr], penalty, 1e12)) ** 2)
    table = pd.DataFrame({"alpha": ALPHAS, "cv_error_vs_no_players_pct": [100 * (err[a] / base - 1) for a in ALPHAS]})
    return int(table.loc[table["cv_error_vs_no_players_pct"].idxmin(), "alpha"]), table


def split_half(R, X, penalty, alpha, cols):
    """Fit odd and even games separately and correlate the two sets of ratings."""
    y, w = R["y"].to_numpy(), R["w"].to_numpy()
    even = pd.factorize(R["game_id"])[0] % 2 == 0
    a, b = ridge(X, y, w * even, penalty, alpha / 2), ridge(X, y, w * ~even, penalty, alpha / 2)
    return {"lead": float(np.corrcoef(a[cols], b[cols])[0, 1]), "trail": float(np.corrcoef(a[cols + 1], b[cols + 1])[0, 1]),
            "overall": float(np.corrcoef(a[cols] + a[cols + 1], b[cols] + b[cols + 1])[0, 1]),
            "lead_minus_trail": float(np.corrcoef(a[cols] - a[cols + 1], b[cols] - b[cols + 1])[0, 1])}


def bootstrap(R, X, penalty, alpha, n_boot, seed=0):
    rng = np.random.default_rng(seed)
    y, w = R["y"].to_numpy(), R["w"].to_numpy()
    codes, games = pd.factorize(R["game_id"])
    out = np.empty((n_boot, X.shape[1]))
    for b in range(n_boot):
        times = np.bincount(rng.integers(0, len(games), len(games)), minlength=len(games))[codes]
        out[b] = ridge(X, y, w * times, penalty, alpha)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--include-playoffs", action="store_true")
    ap.add_argument("--boot", type=int, default=200)
    ap.add_argument("--alpha", type=float, help="skip cross-validation and use this penalty")
    args = ap.parse_args()
    out = OUT / "playoffs" if args.include_playoffs else OUT
    out.mkdir(parents=True, exist_ok=True)

    p, starters, hi_lev = load(args.include_playoffs)
    R, X, penalty, keys = design(p, starters)
    print(f"{p['game_id'].nunique():,} games, {len(p):,} possessions, {len(R):,} stint rows, "
          f"{len(keys):,} player-role variables x 2 score states")

    if args.alpha:
        alpha, table = args.alpha, None
    else:
        alpha, table = choose_alpha(R, X, penalty)
        print("Ridge penalty, 5-fold cross-validation split by game (lower is better):")
        print(table.round(3).to_string(index=False))
    print(f"Ridge penalty used: {alpha:g}")

    beta = ridge(X, R["y"].to_numpy(), R["w"].to_numpy(), penalty, alpha)
    boot = bootstrap(R, X, penalty, alpha, args.boot)
    lo, hi = np.percentile(boot, [2.5, 97.5], axis=0)
    print(f"Unpenalised terms (pp per 100): home {beta[-3]:+.2f}, home leading {beta[-2]:+.2f}, home trailing {beta[-1]:+.2f}")

    coefs = pd.DataFrame({"player": [k[0] for k in keys], "bench": [k[1] for k in keys]})
    for name, off in [("lead", 0), ("trail", 1)]:
        idx = 2 * np.arange(len(keys)) + off
        coefs[f"{name}_impact"], coefs[f"{name}_lo"], coefs[f"{name}_hi"] = beta[idx], lo[idx], hi[idx]
    coefs.round(4).to_csv(out / "ridge_coefs.csv", index=False)

    # Usage numbers for reserves: minutes, possessions and the share of minutes in high-leverage moments.
    # hi_lev_share: share of his own bench minutes that were high leverage (tracks how close his team's
    # games are). big_moment_share: share of his team's high-leverage time, in games he came off the
    # bench, that he was on the floor for (tracks how much the coach uses him when it matters).
    L = long_table(p, starters)
    B = L[L["bench"]].copy()
    B["hi_sec"] = B["duration_sec"].where(B["hi_lev"], 0)
    game_hi_sec = p["duration_sec"].where(p["hi_lev"], 0).groupby(p["game_id"]).sum()
    available = B.drop_duplicates(["player", "game_id"]).assign(sec=lambda d: d["game_id"].map(game_hi_sec)).groupby("player")["sec"].sum()
    g = B.groupby("player")
    use = pd.DataFrame({
        "team": B.groupby(["player", "team"]).size().reset_index(name="n").sort_values("n").groupby("player")["team"].last(),
        "bench_games": g["game_id"].nunique(),
        "bench_min": g["duration_sec"].sum() / 60,
        "bench_poss": g.size(),
        "lead_poss": B[B["state"] > 0].groupby("player").size(),
        "trail_poss": B[B["state"] < 0].groupby("player").size(),
        "hi_lev_share": g["hi_sec"].sum() / g["duration_sec"].sum(),
        "big_moment_share": g["hi_sec"].sum() / available.clip(lower=1),
        "avg_leverage": (B["leverage"] * B["duration_sec"]).groupby(B["player"]).sum() / g["duration_sec"].sum(),
    }).fillna({"lead_poss": 0, "trail_poss": 0}).reset_index()
    r = use.merge(coefs[coefs["bench"]].drop(columns="bench"), on="player")
    r = r[r["bench_min"] >= MIN_BENCH_MIN].sort_values("bench_min", ascending=False)
    # Sure of the sign on at least one axis: the 95% range excludes zero for lead or for trail.
    r["confident"] = (r["lead_lo"] > 0) | (r["lead_hi"] < 0) | (r["trail_lo"] > 0) | (r["trail_hi"] < 0)
    cols = ["player", "team", "bench_min", "bench_poss", "lead_impact", "lead_lo", "lead_hi", "trail_impact",
            "trail_lo", "trail_hi", "hi_lev_share", "big_moment_share", "bench_games", "lead_poss", "trail_poss", "avg_leverage", "confident"]
    r[cols].round(4).to_csv(out / "player_ratings.csv", index=False)

    json.dump({"alpha": alpha, "cv": None if table is None else table.round(4).to_dict("records"),
               "n_boot": args.boot, "games": int(p["game_id"].nunique()), "possessions": int(len(p)),
               "stint_rows": int(len(R)), "hi_lev_threshold": float(hi_lev), "hi_lev_pct": HI_LEV_PCT,
               "include_playoffs": args.include_playoffs,
               "home_terms": {"home": float(beta[-3]), "home_leading": float(beta[-2]), "home_trailing": float(beta[-1])}},
              open(out / "ratings_meta.json", "w"), indent=2)

    q = r[r["bench_min"] >= 500]
    key_index = {k: i for i, k in enumerate(keys)}
    rel = split_half(R, X, penalty, alpha, 2 * np.array([key_index[(pl, True)] for pl in q["player"]]))
    meta = json.load(open(out / "ratings_meta.json"))
    json.dump({**meta, "split_half": rel}, open(out / "ratings_meta.json", "w"), indent=2)
    print(f"Split-half reliability (odd vs even games, 500+ group): lead {rel['lead']:.2f}, trail {rel['trail']:.2f}, "
          f"lead and trail combined {rel['overall']:.2f}, lead minus trail {rel['lead_minus_trail']:.2f}")
    print(f"\nReserves rated: {len(r)} with {MIN_BENCH_MIN}+ bench minutes, {len(q)} with 500+.")
    print(f"High leverage = leverage >= {hi_lev:.2f} (top {100 - HI_LEV_PCT}% of possessions). "
          f"Median share of bench minutes there: {q['hi_lev_share'].median():.1%}. "
          f"Median share of the team's high-leverage time on the floor: {q['big_moment_share'].median():.1%}")
    print(f"Among the 500+ group: lead/trail correlation {q['lead_impact'].corr(q['trail_impact']):.2f}; "
          f"range excludes zero on at least one axis for {q['confident'].sum()} ({q['confident'].mean():.0%})")
    show = ["player", "team", "bench_min", "lead_impact", "lead_lo", "lead_hi", "trail_impact", "trail_lo", "trail_hi", "big_moment_share"]
    for col, label in [("lead_impact", "when leading"), ("trail_impact", "when trailing")]:
        print(f"\nTop 10 {label} (500+ bench minutes):")
        print(q.nlargest(10, col)[show].round(2).to_string(index=False))
        print(f"Bottom 10 {label}:")
        print(q.nsmallest(10, col)[show].round(2).to_string(index=False))
    print(f"\nWrote {out / 'player_ratings.csv'} and {out / 'ridge_coefs.csv'}")


if __name__ == "__main__":
    main()
