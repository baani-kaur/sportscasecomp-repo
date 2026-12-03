"""Context splits for each reserve: score x time heatmap, opposing unit, pace, teammates.

Usage: python3 scripts/splits.py [--include-playoffs]     (run scripts/ratings.py first)

Every number is on the same scale as the main ratings (percentage points of win probability added
per 100 possessions of average importance, leverage-weighted) and is adjusted the same way: for
each possession we subtract what the ridge model expects from the other nine players, home court
and the score state, so what is left is the reserve's own part. A split's value is the player's
overall rating (for that score state) plus how much better or worse than his own average that
leftover was in the split, shrunk with the same ridge penalty. A split with few possessions
therefore stays close to the overall rating, the splits average back to the overall rating, and
the `poss` column shows how thin each one is.

Writes to outputs/ (or outputs/playoffs/):
- heatmap_cells.csv   player, margin_bucket, time_bucket, poss, impact
- matchup_split.csv   player, split_level (starter-heavy 4-5 opposing starters / mixed 2-3 / bench-heavy 0-1), poss, impact
- pace_split.csv      player, split_level (fast / slow: game pace above / at or below the median game), poss, impact
- synergy.csv         player, teammate, shared_min, impact, poss, kind (best / worst; pairs with 100+ shared minutes)
- game_bench.csv      one row per reserve per game: minutes, possessions, win probability added on court
- games.csv           one row per game, for the app's game filter
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ratings import MIN_BENCH_MIN, OUT, PP100, load, long_table

MARGIN_BINS = [-np.inf, -10, -6, -3, 2, 5, 9, np.inf]
MARGIN_LABELS = ["Down 10+", "Down 6-9", "Down 3-5", "Within 2", "Up 3-5", "Up 6-9", "Up 10+"]
TIME_LABELS = ["Q1", "Q2", "Q3", "Q4 12-6 min", "Q4 last 6 / OT"]
MIN_SHARED_MIN = 100


def time_bucket(L):
    late = L["period"].ge(5) | (L["period"].eq(4) & (L["sec_left_period"] <= 360))
    return np.select([L["period"].eq(1), L["period"].eq(2), L["period"].eq(3), late],
                     TIME_LABELS[:3] + [TIME_LABELS[4]], TIME_LABELS[3])


def adjusted(L, coefs, home_terms):
    """Adds `own` (the player's rating for his role and the score state), `prior` (leverage x own) and
    `resid` (leverage x [result minus what all ten players, home court and score state predict])."""
    L = L.merge(coefs[["player", "bench", "lead_impact", "trail_impact"]], on=["player", "bench"], how="left")
    L[["lead_impact", "trail_impact"]] = L[["lead_impact", "trail_impact"]].fillna(0)
    L["own"] = np.select([L["state"] > 0, L["state"] < 0], [L["lead_impact"], L["trail_impact"]],
                         (L["lead_impact"] + L["trail_impact"]) / 2)
    side = np.where(L["home"], 1.0, -1.0)
    players_home = (L["own"] * side).groupby(L["row"]).sum()            # home five minus away five
    home_state = L["state"] * side
    fixed = home_terms["home"] + np.where(home_state > 0, home_terms["home_leading"], 0) + \
        np.where(home_state < 0, home_terms["home_trailing"], 0)
    expected_team = side * (players_home.reindex(L["row"]).to_numpy() + fixed)
    L["resid"] = PP100 * L["wpa"] - L["leverage"] * expected_team
    L["prior"] = L["leverage"] * L["own"]
    return L


def summarize(B, keys, alpha):
    g = B.groupby(keys, observed=True).agg(poss=("dev", "size"), lev=("leverage", "sum"), dev=("dev", "sum"),
                                           prior=("prior", "sum"), sec=("duration_sec", "sum")).reset_index()
    g["impact"] = g["prior"] / g["lev"].clip(lower=1e-9) + g["dev"] / (g["lev"] + alpha)
    return g


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--include-playoffs", action="store_true")
    args = ap.parse_args()
    out = OUT / "playoffs" if args.include_playoffs else OUT
    meta = json.load(open(out / "ratings_meta.json"))
    alpha = meta["alpha"]
    coefs = pd.read_csv(out / "ridge_coefs.csv")
    rated = pd.read_csv(out / "player_ratings.csv")["player"]

    p, starters, _ = load(args.include_playoffs)
    L = adjusted(long_table(p, starters), coefs, meta["home_terms"])
    L["margin"] = np.where(L["home_off"] == L["home"], L["margin_start"], -L["margin_start"])  # team's view
    B = L[L["bench"] & L["player"].isin(rated)].copy()
    # Centre each reserve's leftovers on his own average in the same score state.
    avg = B.groupby(["player", "state"])[["resid", "leverage"]].transform("sum")
    B["dev"] = B["resid"] - B["leverage"] * avg["resid"] / avg["leverage"].clip(lower=1e-9)
    B["margin_bucket"] = pd.cut(B["margin"], MARGIN_BINS, labels=MARGIN_LABELS).astype(str)
    B["time_bucket"] = time_bucket(B)
    B["matchup"] = np.select([B["opp_bench_n"] <= 1, B["opp_bench_n"] >= 4], ["starter-heavy", "bench-heavy"], "mixed")
    pace_median = p.groupby("game_id")["game_pace"].first().median()
    B["pace"] = np.where(B["game_pace"] > pace_median, "fast", "slow")

    cols = ["player", "split_level", "poss", "impact"]
    heat = summarize(B, ["player", "margin_bucket", "time_bucket"], alpha)
    heat[["player", "margin_bucket", "time_bucket", "poss", "impact"]].round(3).to_csv(out / "heatmap_cells.csv", index=False)
    matchup = summarize(B, ["player", "matchup"], alpha).rename(columns={"matchup": "split_level"})
    matchup[cols].round(3).to_csv(out / "matchup_split.csv", index=False)
    pace = summarize(B, ["player", "pace"], alpha).rename(columns={"pace": "split_level"})
    pace[cols].round(3).to_csv(out / "pace_split.csv", index=False)

    # Teammates: the reserve's adjusted impact while sharing the floor with each teammate.
    mates = L[["row", "home", "player"]].rename(columns={"player": "teammate"})
    pairs = B[["row", "home", "player", "dev", "leverage", "prior", "duration_sec"]].merge(mates, on=["row", "home"])
    pairs = summarize(pairs[pairs["player"] != pairs["teammate"]], ["player", "teammate"], alpha)
    pairs["shared_min"] = pairs["sec"] / 60
    pairs = pairs[pairs["shared_min"] >= MIN_SHARED_MIN]
    best = pairs.sort_values(["player", "impact"], ascending=[True, False]).groupby("player").head(3).assign(kind="best")
    worst = pairs.drop(best.index).sort_values(["player", "impact"]).groupby("player").head(3).assign(kind="worst")
    synergy = pd.concat([best, worst]).sort_values(["player", "kind", "impact"], ascending=[True, True, False])
    synergy[["player", "teammate", "shared_min", "impact", "poss", "kind"]].round(3).to_csv(out / "synergy.csv", index=False)

    # Game-level view for the app's game filter (what happened on court, not adjusted).
    gb = B.groupby(["game_id", "player", "team"]).agg(
        min=("duration_sec", lambda s: s.sum() / 60), poss=("dev", "size"), wpa_pp=("wpa", lambda s: 100 * s.sum()),
        avg_leverage=("leverage", "mean")).reset_index()
    gb.round(3).to_csv(out / "game_bench.csv", index=False)
    last = p.groupby("game_id").tail(1)
    end_off = last["off_score_start"] + last["points"]
    end_def = last["def_score_start"] + last["def_points"]
    games = pd.DataFrame({"game_id": last["game_id"], "date": last["date"], "game_type": last["game_type"],
                          "home_team": last["home_team"], "away_team": last["away_team"],
                          "home_score": np.where(last["home_off"], end_off, end_def),
                          "away_score": np.where(last["home_off"], end_def, end_off)})
    games.sort_values(["date", "game_id"]).to_csv(out / "games.csv", index=False)

    print(f"{p['game_id'].nunique():,} games; {B['player'].nunique()} reserves with {MIN_BENCH_MIN}+ bench minutes; "
          f"shrink penalty {alpha:g}; median game pace {pace_median:.1f}")
    print(f"heatmap_cells.csv: {len(heat):,} rows, median {heat['poss'].median():.0f} possessions per cell "
          f"({(heat['poss'] < 50).mean():.0%} of cells under 50)")
    for name, d in [("matchup_split.csv", matchup), ("pace_split.csv", pace)]:
        print(f"{name}: {len(d):,} rows; median possessions by level: "
              f"{d.groupby('split_level')['poss'].median().round(0).to_dict()}; "
              f"mean impact by level: {d.groupby('split_level')['impact'].mean().round(2).to_dict()}")
    print(f"synergy.csv: {len(synergy):,} rows for {synergy['player'].nunique()} reserves "
          f"({len(pairs):,} pairs with {MIN_SHARED_MIN}+ shared minutes)")
    print(f"game_bench.csv: {len(gb):,} rows; games.csv: {len(games):,} rows")
    # Consistency check: a reserve's splits should average back to his overall rating.
    back = (matchup["impact"] * matchup["lev"]).groupby(matchup["player"]).sum() / matchup.groupby("player")["lev"].sum()
    overall = summarize(B, ["player"], alpha).set_index("player")["impact"]
    print(f"Check: largest gap between a reserve's overall rating and the leverage-weighted average of his three "
          f"matchup splits: {(back - overall).abs().max():.2f} pp per 100")


if __name__ == "__main__":
    main()
