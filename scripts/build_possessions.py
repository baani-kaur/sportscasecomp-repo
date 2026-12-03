"""Build the possession and stint tables from the 2025-26 play-by-play.

Usage:
    python3 scripts/build_possessions.py [path/to/2025-2026_combined_stats.csv]
    python3 scripts/build_possessions.py --stints-only   # rebuild stints from data/possessions.parquet
                                                         # (e.g. after wp_model.py adds leverage)

Writes data/possessions.parquet and data/stints.parquet, and prints validation checks.

Possession rules
- The raw `team_possession` tag says which team has the ball on every row. It flips on
  defensive rebounds, made baskets (at the next event), turnovers and jump balls, and it
  stays put on offensive rebounds, and-ones and technical free throws.
- A new possession starts when that tag changes, or a new period starts.
- Clock: a possession runs from the previous possession's last event to its own last event,
  so the durations add up to the full period.
- Lineup: the 10 players on court at the possession's last action (shot, turnover, foul,
  rebound...), skipping free throws, subs and timeouts. So free throws count for the lineup
  that was on court for the foul, and a shot after a dead-ball sub counts for the new lineup.
  `lineup_change` is True when players changed at some point during the possession.
- Points: the offense's score change over the possession. Points the defense scores during
  the possession (technical free throws) are in `def_points`, so offense + defense points
  add up to the final score.

Stints: back-to-back possessions in the same game and period with the same 10 players.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW_CANDIDATES = [DATA / "2025-2026_combined_stats.csv", ROOT / "nba data" / "2025-2026_combined_stats.csv"]
HOME = [f"h{i}" for i in range(1, 6)]
AWAY = [f"a{i}" for i in range(1, 6)]
OFF = [f"off{i}" for i in range(1, 6)]
DEF = [f"def{i}" for i in range(1, 6)]
NON_ACTIONS = ["free throw", "substitution", "timeout", "start of period", "end of period", "end of game", "ejection"]
LEAD_THRESHOLD = 6  # |margin| >= 6 is lead/trail, otherwise close (matches docs/planning/IDEA_EVAL.md)
GAME_TYPES = {"Regular Season": "regular", "In-Season Tournament": "ist", "Play-In": "playin", "Playoffs": "playoffs"}


def clock_seconds(s):
    parts = s.str.split(":", expand=True).astype(float)
    return parts[0] * 3600 + parts[1] * 60 + parts[2]


def period_length(period):
    return np.where(period <= 4, 720.0, 300.0)


def sec_left_in_game(period, sec_left_period):
    # Regulation: this period plus the regulation periods still to come. Overtime: this period only.
    return np.where(period <= 4, (4 - period) * 720.0 + sec_left_period, sec_left_period)


def load_events(path):
    cols = ["game_id", "data_set", "date", "period", "remaining_time", "play_id", "event_type",
            "team_possession", "home_score", "away_score", "home_team", "away_team", *HOME, *AWAY]
    ev = pd.read_csv(path, usecols=cols, dtype={"game_id": "string"})
    ev = ev.sort_values(["game_id", "period", "play_id"], kind="stable").reset_index(drop=True)
    ev["game_type"] = ev["data_set"].map(lambda s: next(v for k, v in GAME_TYPES.items() if s.endswith(k)))
    ev["date"] = pd.to_datetime(ev["date"], format="mixed").dt.date.astype("string")
    ev["clock"] = clock_seconds(ev["remaining_time"])
    for c in ["home_score", "away_score"]:
        ev[c] = ev.groupby("game_id")[c].ffill().fillna(0).astype(int)
    return ev


def lineup_keys(home, away):
    """Order-free key for the 10 players on court."""
    h = np.sort(home.fillna("").to_numpy().astype(str), axis=1)
    a = np.sort(away.fillna("").to_numpy().astype(str), axis=1)
    return pd.Series(["|".join(x) + "#" + "|".join(y) for x, y in zip(h, a)], index=home.index)


def starters(ev):
    first = ev[ev["period"].eq(1)].dropna(subset=HOME + AWAY).groupby("game_id").first()
    return {(g, p) for g, row in first[HOME + AWAY].iterrows() for p in row}


def build_possessions(ev):
    gp = [ev["game_id"], ev["period"]]
    owner = ev["team_possession"].groupby(gp).ffill()
    owner = owner.groupby(gp).bfill()  # period-start rows take the first owner of the period
    ev = ev.assign(offense=owner)
    if ev["offense"].isna().any():
        raise ValueError("Some periods have no team_possession tag at all.")

    new_period = ev["game_id"].ne(ev["game_id"].shift()) | ev["period"].ne(ev["period"].shift())
    ev["poss_key"] = (new_period | ev["offense"].ne(ev["offense"].shift())).cumsum()

    # Score change on each row (first row of a game starts from 0-0).
    new_game = ev["game_id"].ne(ev["game_id"].shift())
    ev["d_home"] = ev["home_score"].diff().where(~new_game, ev["home_score"])
    ev["d_away"] = ev["away_score"].diff().where(~new_game, ev["away_score"])

    full = ev[HOME + AWAY].notna().all(axis=1)
    ev["lineup_key"] = lineup_keys(ev[HOME], ev[AWAY]).where(full)

    g = ev.groupby("poss_key", sort=True)
    p = g.agg(game_id=("game_id", "first"), game_type=("game_type", "first"), date=("date", "first"),
              period=("period", "first"), offense=("offense", "first"),
              home_team=("home_team", "first"), away_team=("away_team", "first"),
              end_clock=("clock", "last"), d_home=("d_home", "sum"), d_away=("d_away", "sum"),
              home_end=("home_score", "last"), away_end=("away_score", "last"),
              n_events=("play_id", "size"), n_lineups=("lineup_key", "nunique"))

    # Lineup: the 10 on court at the possession's last action (shot, turnover, foul, rebound...).
    # Free throws, subs and timeouts are skipped, so free throws go to the lineup at the time of
    # the foul and a shot after a dead-ball sub goes to the new lineup. Fallbacks: first complete
    # row of the possession, then the last complete row before it.
    action = full & ~ev["event_type"].isin(NON_ACTIONS)
    last_action = ev[action].groupby("poss_key").tail(1).set_index("poss_key")[HOME + AWAY]
    first_full = ev[full].groupby("poss_key").head(1).set_index("poss_key")[HOME + AWAY]
    lineups = last_action.reindex(p.index).fillna(first_full.reindex(p.index))
    if lineups.isna().any(axis=1).any():
        prior = ev[HOME + AWAY].where(full).groupby(ev["game_id"]).ffill()
        last_row = ev.groupby("poss_key").tail(1).set_index("poss_key").index
        fallback = prior.loc[ev.groupby("poss_key").tail(1).index].set_index(last_row)
        lineups = lineups.fillna(fallback.reindex(p.index))
    p = p.join(lineups)

    # Clock: start = previous possession's end in the same period (or the period start).
    same_period = p["game_id"].eq(p["game_id"].shift()) & p["period"].eq(p["period"].shift())
    p["start_clock"] = p["end_clock"].shift().where(same_period, period_length(p["period"]))
    p["start_clock"] = p["start_clock"].astype(float)
    p["duration_sec"] = (p["start_clock"] - p["end_clock"]).clip(lower=0)
    p["sec_left_period"] = p["start_clock"]
    p["sec_left_game"] = sec_left_in_game(p["period"], p["start_clock"])

    p["home_off"] = p["offense"].eq(p["home_team"])
    p["defense"] = p["away_team"].where(p["home_off"], p["home_team"])
    home_start = p["home_end"] - p["d_home"]
    away_start = p["away_end"] - p["d_away"]
    p["off_score_start"] = np.where(p["home_off"], home_start, away_start).astype(int)
    p["def_score_start"] = np.where(p["home_off"], away_start, home_start).astype(int)
    p["margin_start"] = p["off_score_start"] - p["def_score_start"]
    p["home_margin_start"] = (home_start - away_start).astype(int)
    p["points"] = np.where(p["home_off"], p["d_home"], p["d_away"]).astype(int)
    p["def_points"] = np.where(p["home_off"], p["d_away"], p["d_home"]).astype(int)

    h, a = p[HOME].to_numpy(), p[AWAY].to_numpy()
    home_off = p["home_off"].to_numpy()[:, None]
    p[OFF] = np.where(home_off, h, a)
    p[DEF] = np.where(home_off, a, h)
    p["lineup_change"] = p["n_lineups"] > 1

    st = starters(ev)
    for side, cols in [("off", OFF), ("def", DEF)]:
        is_bench = np.column_stack([[(g_, x) not in st for g_, x in zip(p["game_id"], p[c])] for c in cols])
        p[f"{side}_bench_n"] = is_bench.sum(axis=1)

    p = p.reset_index(drop=True)
    p["poss_num"] = p.groupby("game_id").cumcount() + 1
    game_poss = p.groupby("game_id")["poss_num"].transform("size")
    game_min = 48 + 5 * (p.groupby("game_id")["period"].transform("max") - 4).clip(lower=0)
    p["game_pace"] = (game_poss / 2) * 48 / game_min  # possessions per team per 48 minutes

    # Game result, as the target for the win-probability model.
    final = ev.groupby("game_id")[["home_score", "away_score"]].last()
    home_won = p["game_id"].map(final["home_score"] > final["away_score"])
    p["off_won"] = np.where(p["home_off"], home_won, ~home_won.astype(bool))

    # Filled in later by scripts/wp_model.py (Baani).
    for c in ["wp_start", "wp_end", "leverage"]:
        p[c] = np.nan

    cols = ["game_id", "game_type", "date", "period", "poss_num", "sec_left_game", "sec_left_period",
            "duration_sec", "offense", "defense", "home_team", "away_team", "home_off", *OFF, *DEF,
            "off_bench_n", "def_bench_n", "off_score_start", "def_score_start", "margin_start",
            "home_margin_start", "points", "def_points", "lineup_change", "n_events", "game_pace",
            "off_won", "wp_start", "wp_end", "leverage"]
    return p[cols], ev


def build_stints(p):
    p = p.sort_values(["game_id", "poss_num"]).reset_index(drop=True)
    home_off = p["home_off"].to_numpy()[:, None]
    hp = pd.DataFrame(np.where(home_off, p[OFF], p[DEF]), columns=HOME)
    ap = pd.DataFrame(np.where(home_off, p[DEF], p[OFF]), columns=AWAY)
    hp = pd.DataFrame(np.sort(hp.to_numpy().astype(str), axis=1), columns=HOME)
    ap = pd.DataFrame(np.sort(ap.to_numpy().astype(str), axis=1), columns=AWAY)
    key = lineup_keys(hp, ap)
    brk = (p["game_id"].ne(p["game_id"].shift()) | p["period"].ne(p["period"].shift()) | key.ne(key.shift()))
    p = pd.concat([p, hp, ap], axis=1)
    p["stint_id"] = brk.cumsum()
    p["home_pts"] = np.where(p["home_off"], p["points"], p["def_points"])
    p["away_pts"] = np.where(p["home_off"], p["def_points"], p["points"])
    p["home_bench_n"] = np.where(p["home_off"], p["off_bench_n"], p["def_bench_n"])
    p["away_bench_n"] = np.where(p["home_off"], p["def_bench_n"], p["off_bench_n"])
    p["lev_x_dur"] = p["leverage"] * p["duration_sec"]

    g = p.groupby("stint_id")
    s = g.agg(game_id=("game_id", "first"), game_type=("game_type", "first"), period=("period", "first"),
              home_team=("home_team", "first"), away_team=("away_team", "first"),
              **{c: (c, "first") for c in HOME + AWAY},
              home_bench_n=("home_bench_n", "first"), away_bench_n=("away_bench_n", "first"),
              first_poss=("poss_num", "first"), last_poss=("poss_num", "last"),
              possessions=("poss_num", "size"), home_poss=("home_off", "sum"),
              home_pts=("home_pts", "sum"), away_pts=("away_pts", "sum"),
              sec_left_game_start=("sec_left_game", "first"), duration_sec=("duration_sec", "sum"),
              margin_start=("home_margin_start", "first"), mean_margin=("home_margin_start", "mean"),
              mean_leverage=("leverage", "mean"), game_pace=("game_pace", "first"))
    s["away_poss"] = s["possessions"] - s["home_poss"]
    s["sec_left_game_end"] = s["sec_left_game_start"] - s["duration_sec"]
    s["state"] = np.select([s["margin_start"] >= LEAD_THRESHOLD, s["margin_start"] <= -LEAD_THRESHOLD],
                           ["lead", "trail"], "close")
    s = s.reset_index()
    cols = ["stint_id", "game_id", "game_type", "period", "home_team", "away_team", *HOME, *AWAY,
            "home_bench_n", "away_bench_n", "first_poss", "last_poss", "possessions", "home_poss",
            "away_poss", "home_pts", "away_pts", "sec_left_game_start", "sec_left_game_end",
            "duration_sec", "margin_start", "mean_margin", "state", "mean_leverage", "game_pace"]
    return s[cols]


def validate(p, ev, s):
    final = ev.groupby("game_id")[["home_team", "away_team", "home_score", "away_score"]].last()
    pts = p.assign(home_pts=np.where(p["home_off"], p["points"], p["def_points"]),
                   away_pts=np.where(p["home_off"], p["def_points"], p["points"]))
    tot = pts.groupby("game_id")[["home_pts", "away_pts"]].sum()
    chk = final.join(tot)
    bad = chk[(chk["home_pts"] != chk["home_score"]) | (chk["away_pts"] != chk["away_score"])]
    print(f"Games: {len(final)}  possessions: {len(p):,}  stints: {len(s):,}")
    print(f"Score check: {len(final) - len(bad)}/{len(final)} games where possession points add up to the final score")
    if len(bad):
        print(bad.head(10).to_string())
    print(f"Possessions per team per 48: mean {p.groupby('game_id')['game_pace'].first().mean():.1f}")
    off_pts = p["points"].sum()
    print(f"Points per 100 possessions: {100 * off_pts / len(p):.1f}  (defense-side points, e.g. technical FTs: {p['def_points'].sum():,})")
    played = p.groupby(["game_id", "period"])["duration_sec"].sum()
    expected = pd.Series(period_length(played.index.get_level_values("period")), index=played.index)
    print(f"Clock check: {(abs(played - expected) < 1).mean():.1%} of periods have possession time adding up to the period length")
    print(f"Possessions with a mid-possession lineup change: {p['lineup_change'].mean():.1%}")
    print(f"Possessions with a missing player slot: {p[OFF + DEF].isna().any(axis=1).sum()}")
    print(f"Mean possession length: {p['duration_sec'].mean():.1f}s;  zero-length possessions: {(p['duration_sec'] == 0).mean():.1%}")
    print(f"Stints: median {s['possessions'].median():.0f} possessions, {s['duration_sec'].median() / 60:.1f} min;  states: {s['state'].value_counts().to_dict()}")
    print(f"Game types (possessions): {p['game_type'].value_counts().to_dict()}")
    if len(bad):
        raise SystemExit("Score check failed.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw", nargs="?", help="2025-26 play-by-play CSV")
    ap.add_argument("--stints-only", action="store_true", help="rebuild stints from data/possessions.parquet")
    args = ap.parse_args()
    DATA.mkdir(exist_ok=True)
    if args.stints_only:
        p = pd.read_parquet(DATA / "possessions.parquet")
        s = build_stints(p)
        s.to_parquet(DATA / "stints.parquet", index=False)
        print(f"Rebuilt {len(s):,} stints; mean_leverage filled on {s['mean_leverage'].notna().mean():.0%}")
        return
    raw = Path(args.raw) if args.raw else next((c for c in RAW_CANDIDATES if c.exists()), None)
    if raw is None or not raw.exists():
        raise SystemExit("Raw CSV not found. Pass its path or put it at data/2025-2026_combined_stats.csv")
    ev = load_events(raw)
    p, ev = build_possessions(ev)
    s = build_stints(p)
    validate(p, ev, s)
    p.to_parquet(DATA / "possessions.parquet", index=False)
    s.to_parquet(DATA / "stints.parquet", index=False)
    print("Wrote data/possessions.parquet and data/stints.parquet")


if __name__ == "__main__":
    main()
