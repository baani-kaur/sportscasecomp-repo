"""Provisional dashboard inputs, built from data/possessions.parquet only.

These are stand-ins so the app can be built and demoed before the real model outputs land.
They use the agreed file formats but simpler numbers:
- impact = shrunk on-court net points per 100 bench possessions, relative to the average reserve
  in the same state (leading / trailing / heatmap cell)
  (no ridge adjustment, no win-probability leverage yet);
- hi_lev_share = share of bench possessions in the 4th quarter / OT, last 6 minutes, margin within 8.

Writes outputs/preview/{player_ratings,heatmap_cells,matchup_split,pace_split}.csv.
The app uses the real outputs/<name>.csv whenever it exists and falls back to these.
Usage: python3 scripts/preview_outputs.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "preview"
SHRINK = 300        # possessions of "average reserve" added to every estimate
MIN_POSS = 300      # bench possessions needed to be rated
MARGIN_BINS = [-np.inf, -10, -6, -3, 2, 5, 9, np.inf]
MARGIN_LABELS = ["Down 10+", "Down 6-9", "Down 3-5", "Within 2", "Up 3-5", "Up 6-9", "Up 10+"]
TIME_LABELS = ["Q1", "Q2", "Q3", "Q4 12-6 min", "Q4 last 6 / OT"]


def long_table(p):
    """One row per (possession, player on court), from that player's team's point of view."""
    first = p[p["poss_num"].eq(1)]
    starters = {(g, x) for g, row in first.set_index("game_id")[[f"off{i}" for i in range(1, 6)] + [f"def{i}" for i in range(1, 6)]].iterrows() for x in row}
    parts = []
    for side, sign in [("off", 1), ("def", -1)]:
        for i in range(1, 6):
            parts.append(pd.DataFrame({
                "game_id": p["game_id"], "player": p[f"{side}{i}"],
                "team": p["offense"] if side == "off" else p["defense"],
                "margin": sign * p["margin_start"],
                "net": sign * (p["points"] - p["def_points"]),
                "period": p["period"], "sec_left_period": p["sec_left_period"],
                "duration_sec": p["duration_sec"],
                "opp_bench_n": p["def_bench_n"] if side == "off" else p["off_bench_n"],
                "game_pace": p["game_pace"],
            }))
    L = pd.concat(parts, ignore_index=True)
    L["bench"] = [(g, x) not in starters for g, x in zip(L["game_id"], L["player"])]
    return L


def time_bucket(L):
    late = L["period"].ge(5) | (L["period"].eq(4) & (L["sec_left_period"] <= 360))
    return np.select([L["period"].eq(1), L["period"].eq(2), L["period"].eq(3), late],
                     TIME_LABELS[:3] + [TIME_LABELS[4]], TIME_LABELS[3])


def shrunk(net_sum, poss, base):
    """Net per 100 relative to the average reserve, shrunk toward 0."""
    return 100 * (net_sum - base * poss) / (poss + SHRINK)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    p = pd.read_parquet(ROOT / "data" / "possessions.parquet")
    p = p[p["game_type"].isin(["regular", "ist"])]
    L = long_table(p)
    B = L[L["bench"]].copy()
    B["state"] = np.select([B["margin"] > 0, B["margin"] < 0], ["lead", "trail"], "tied")
    B["hi_lev"] = B["period"].ge(4) & (B["sec_left_period"] <= 360) & (B["margin"].abs() <= 8)
    B["time_bucket"] = time_bucket(B)
    B["margin_bucket"] = pd.cut(B["margin"], MARGIN_BINS, labels=MARGIN_LABELS).astype(str)
    base = B["net"].mean()
    sd = B["net"].std()

    g = B.groupby("player")
    r = pd.DataFrame({
        "team": g["team"].agg(lambda s: s.value_counts().index[0]),
        "bench_min": g["duration_sec"].sum() / 60,
        "bench_poss": g.size(),
        "hi_lev_share": g["hi_lev"].mean(),
    })
    for state in ["lead", "trail"]:
        in_state = B[B["state"].eq(state)]
        s = in_state.groupby("player")["net"].agg(["sum", "size"]).reindex(r.index).fillna(0)
        # Centre on the average reserve in the same state: trailing units outscore leading ones
        # league-wide (regression to the mean), which is not a player skill.
        est = shrunk(s["sum"], s["size"], in_state["net"].mean())
        half = 100 * 1.96 * sd / np.sqrt(s["size"] + SHRINK)
        r[f"{state}_impact"], r[f"{state}_lo"], r[f"{state}_hi"] = est, est - half, est + half
    r = r[r["bench_poss"] >= MIN_POSS].copy()
    r["quadrant"] = np.select(
        [(r["lead_impact"] > 0) & (r["trail_impact"] > 0), r["lead_impact"] > 0, r["trail_impact"] > 0],
        ["Two-Way Closer", "Lead Protector", "Comeback Catalyst"], "Situational")
    med_share = r["hi_lev_share"].median()
    good = r["lead_impact"] + r["trail_impact"]
    r["recommendation"] = np.select(
        [(good > good.quantile(0.75)) & (r["hi_lev_share"] < med_share),
         (good < good.quantile(0.25)) & (r["hi_lev_share"] > med_share),
         r["quadrant"].eq("Lead Protector"), r["quadrant"].eq("Comeback Catalyst"),
         r["quadrant"].eq("Two-Way Closer")],
        ["Underused: strong impact, little late-game time",
         "Overused: weak impact, lots of late-game time",
         "Use to hold leads", "Use when chasing", "Trust in close late games"],
        "Low-leverage minutes")
    r = r.reset_index().rename(columns={"index": "player"})
    cols = ["player", "team", "bench_min", "bench_poss", "lead_impact", "lead_lo", "lead_hi",
            "trail_impact", "trail_lo", "trail_hi", "hi_lev_share", "quadrant", "recommendation"]
    r[cols].round(3).to_csv(OUT / "player_ratings.csv", index=False)

    rated = B[B["player"].isin(r["player"])]
    h = rated.groupby(["player", "margin_bucket", "time_bucket"])["net"].agg(["sum", "size"]).reset_index()
    h["poss"] = h["size"]  # possessions on court, offense and defense
    cell_base = B.groupby(["margin_bucket", "time_bucket"])["net"].mean()
    h["impact"] = shrunk(h["sum"], h["size"], cell_base.reindex(pd.MultiIndex.from_frame(h[["margin_bucket", "time_bucket"]])).to_numpy())
    h[["player", "margin_bucket", "time_bucket", "poss", "impact"]].round(3).to_csv(OUT / "heatmap_cells.csv", index=False)

    unit = pd.cut(5 - rated["opp_bench_n"], [-1, 1, 3, 5], labels=["bench-heavy", "mixed", "starter-heavy"]).astype(str)
    pace_med = p.groupby("game_id")["game_pace"].first().median()
    pace = np.where(rated["game_pace"] > pace_med, "fast", "slow")
    for name, level in [("matchup_split", unit), ("pace_split", pace)]:
        s = rated.assign(split_level=level).groupby(["player", "split_level"])["net"].agg(["sum", "size"]).reset_index()
        s["poss"] = s["size"]
        s["impact"] = shrunk(s["sum"], s["size"], base)
        s[["player", "split_level", "poss", "impact"]].round(3).to_csv(OUT / f"{name}.csv", index=False)

    print(f"Preview: {len(r)} reserves rated; quadrants {r['quadrant'].value_counts().to_dict()}")


if __name__ == "__main__":
    main()
