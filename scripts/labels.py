"""Quadrant labels, the underused flag and one-sentence recommendations.

Usage: python3 scripts/labels.py [--include-playoffs]     (run ratings.py and splits.py first)

Adds three columns to outputs/player_ratings.csv:
- quadrant: fixed zero lines. Two-Way Closer (lead > 0 and trail > 0), Lead Protector (lead > 0 only),
  Comeback Catalyst (trail > 0 only), Situational (neither). Reserves under 500 bench minutes get
  "Under 500 minutes" instead of a quadrant.
- underused: True when the reserve's combined score (mean of lead and trail) is in the top quarter of
  qualified reserves but he is on the floor for a smaller share of his team's high-leverage time
  (big_moment_share) than the median qualified reserve, and his 95% range sits above zero on at
  least one axis (so the strong score is not just noise).
- recommendation: one sentence filled in from the quadrant, best opposing unit, pace and best game state.

Also writes outputs/deck_examples.md (regular-season run only) and prints the eye test.
"""
import argparse
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MIN_MINUTES = 500     # bench minutes needed for a quadrant label
MIN_SPLIT_POSS = 200  # possessions a split level needs before the sentence mentions it
MIN_CELL_POSS = 100   # possessions a heatmap cell needs before the sentence mentions it
MIN_GAP = 1.0         # pp per 100 between the best and worst level before the sentence picks a side
QUADRANTS = ["Two-Way Closer", "Lead Protector", "Comeback Catalyst", "Situational"]
STATE = {"Two-Way Closer": "Use in close games, ahead or behind,", "Lead Protector": "Use when protecting a lead",
         "Comeback Catalyst": "Use when chasing a deficit", "Situational": "Keep to lower-leverage minutes, ideally"}
UNIT = {"starter-heavy": "against starter-heavy lineups", "mixed": "against mixed lineups", "bench-heavy": "against bench units"}
PACE = {"fast": "in fast games", "slow": "in slow games"}


def best_level(split, phrases, any_phrase):
    """Per player: the phrase for the best level, or `any_phrase` when the levels are too close or too thin."""
    d = split[split["poss"] >= MIN_SPLIT_POSS]
    g = d.groupby("player")["impact"]
    best = d.loc[g.idxmax()].set_index("player")
    clear = (g.max() - g.min() >= MIN_GAP) & (g.size() >= 2)
    return best["split_level"].map(phrases).where(clear, any_phrase), best["split_level"].where(clear)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--include-playoffs", action="store_true")
    args = ap.parse_args()
    out = ROOT / "outputs" / ("playoffs" if args.include_playoffs else "")
    r = pd.read_csv(out / "player_ratings.csv").drop(columns=["quadrant", "underused", "recommendation"], errors="ignore")
    matchup, pace = pd.read_csv(out / "matchup_split.csv"), pd.read_csv(out / "pace_split.csv")
    heat, synergy = pd.read_csv(out / "heatmap_cells.csv"), pd.read_csv(out / "synergy.csv")

    qualified = r["bench_min"] >= MIN_MINUTES
    lead, trail = r["lead_impact"] > 0, r["trail_impact"] > 0
    r["quadrant"] = "Situational"
    r.loc[lead & ~trail, "quadrant"] = "Lead Protector"
    r.loc[~lead & trail, "quadrant"] = "Comeback Catalyst"
    r.loc[lead & trail, "quadrant"] = "Two-Way Closer"
    r.loc[~qualified, "quadrant"] = "Under 500 minutes"

    score = (r["lead_impact"] + r["trail_impact"]) / 2
    strong, trusted = score[qualified].quantile(0.75), r.loc[qualified, "big_moment_share"].median()
    supported = (r["lead_lo"] > 0) | (r["trail_lo"] > 0)
    r["underused"] = qualified & (score >= strong) & (r["big_moment_share"] < trusted) & supported

    unit_phrase, unit_level = best_level(matchup, UNIT, "against any unit")
    pace_phrase, pace_level = best_level(pace, PACE, "at any pace")
    cells = heat[heat["poss"] >= MIN_CELL_POSS]
    top_cell = cells.loc[cells.groupby("player")["impact"].idxmax()].set_index("player")
    spot = (top_cell["margin_bucket"].str.lower() + " in " + top_cell["time_bucket"]).str.replace("within 2", "within 2 points")

    def sentence(row):
        if row["quadrant"] not in STATE:
            return f"Too few bench minutes ({row['bench_min']:.0f}) to label; treat the scores as a first look."
        p = row["player"]
        text = f"{STATE[row['quadrant']]} {unit_phrase.get(p, 'against any unit')} {pace_phrase.get(p, 'at any pace')}"
        if p in spot.index:
            text += f"; strongest {spot[p]}"
        text += "."
        if row["underused"]:
            text = (f"Underused: on the floor for only {row['big_moment_share']:.0%} of his team's high-leverage "
                    f"minutes, so give him more of them. ") + text
        return text

    r["recommendation"] = r.apply(sentence, axis=1)
    r.to_csv(out / "player_ratings.csv", index=False)

    q = r[qualified].assign(score=score[qualified])
    print(f"Qualified reserves ({MIN_MINUTES}+ bench minutes): {len(q)}.  Quadrants: {q['quadrant'].value_counts().to_dict()}")
    print(f"Underused rule: combined score >= {strong:+.2f} (top quarter) and on the floor for < {trusted:.1%} of the team's high-leverage time (median), with a range above zero on one axis. "
          f"Flagged: {int(r['underused'].sum())}")
    show = ["player", "team", "bench_min", "lead_impact", "trail_impact", "big_moment_share", "confident", "underused"]
    print("\nEye test. Each quadrant, sorted by combined score:")
    for quad in QUADRANTS:
        d = q[q["quadrant"] == quad].sort_values("score", ascending=False)
        print(f"\n{quad} ({len(d)}): top 10")
        print(d.head(10)[show].round(2).to_string(index=False))
        print(f"{quad}: bottom 10")
        print(d.tail(10)[show].round(2).to_string(index=False))
    print("\nUnderused reserves:")
    print(q[q["underused"]].sort_values("score", ascending=False)[show + ["recommendation"]].round(2).to_string(index=False))

    if args.include_playoffs:
        return
    # Deck examples: the clearest case in each interesting quadrant plus the strongest underused reserve.
    # A pick needs a range above zero on the axis that defines its quadrant.
    sure = {"Two-Way Closer": (q["lead_lo"] > 0) | (q["trail_lo"] > 0), "Lead Protector": q["lead_lo"] > 0,
            "Comeback Catalyst": q["trail_lo"] > 0}
    rank = {"Two-Way Closer": q["score"], "Lead Protector": q["lead_impact"] - q["trail_impact"],
            "Comeback Catalyst": q["trail_impact"] - q["lead_impact"]}
    picks, alternates = [], {}
    for quad in QUADRANTS[:3]:
        d = q[(q["quadrant"] == quad) & sure[quad] & ~q["underused"]].assign(rank=rank[quad]).sort_values("rank", ascending=False)
        picks.append(d["player"].iloc[0])
        alternates[d["player"].iloc[0]] = d["player"].iloc[1:4].tolist()
    d = q[q["underused"]].sort_values("score", ascending=False)
    picks.append(d["player"].iloc[0])
    alternates[d["player"].iloc[0]] = d["player"].iloc[1:4].tolist()
    lines = ["# Deck examples", "",
             "Auto-generated by `scripts/labels.py` from the model outputs (regular season + In-Season Tournament).",
             "Scores are percentage points of win probability added per 100 possessions of average importance, "
             "adjusted for the other nine players on court. Ranges are 95% (bootstrap over games).",
             "One pick per interesting quadrant (the clearest case whose range sits above zero on the axis that defines "
             "the quadrant), plus the strongest underused reserve. Alternates are listed in case a bigger name tells the story better.", ""]
    for name in picks:
        row = r.set_index("player").loc[name]
        mates = synergy[(synergy["player"] == name) & (synergy["kind"] == "best")].head(1)
        units = matchup[matchup["player"] == name].set_index("split_level")
        speeds = pace[pace["player"] == name].set_index("split_level")
        role = "Underused" if row["underused"] else row["quadrant"]
        lines += [
            f"## {name} ({row['team']}): {role}", "",
            f"- **Slide line:** {row['recommendation']}",
            f"- **When leading:** {row['lead_impact']:+.1f} (range {row['lead_lo']:+.1f} to {row['lead_hi']:+.1f}). "
            f"**When trailing:** {row['trail_impact']:+.1f} (range {row['trail_lo']:+.1f} to {row['trail_hi']:+.1f}).",
            f"- **Coach trust:** {row['bench_min']:.0f} bench minutes in {row['bench_games']:.0f} games; on the floor for "
            f"{row['big_moment_share']:.0%} of his team's high-leverage minutes in those games (median qualified reserve: {trusted:.0%}).",
            "- **Opposing unit:** " + ", ".join(f"{lvl} {units.loc[lvl, 'impact']:+.1f} ({units.loc[lvl, 'poss']:,.0f} poss)"
                                                for lvl in UNIT if lvl in units.index) + ".",
            "- **Pace:** " + ", ".join(f"{lvl} {speeds.loc[lvl, 'impact']:+.1f} ({speeds.loc[lvl, 'poss']:,.0f} poss)"
                                       for lvl in PACE if lvl in speeds.index) + ".",
        ]
        if len(mates):
            m = mates.iloc[0]
            lines.append(f"- **Best partner:** {m['teammate']} ({m['impact']:+.1f} over {m['shared_min']:.0f} shared minutes).")
        lines.append(f"- **Quadrant on the map:** {row['quadrant']}." +
                     ("" if row["confident"] else " His ranges include zero on both axes, so present him as a lean, not a finding."))
        lines += [f"- **Alternates:** {', '.join(alternates[name])}.", ""]
    lines += ["## How to talk about these", "",
              "- A reserve's combined score is the most reliable part. Whether he is better ahead or behind is a "
              "description of this season with wide ranges, so say \"has been\" and not \"is\".",
              "- The underused pick is the headline: strong adjusted impact, and the coach gives him fewer big moments "
              "than the typical rotation reserve.", ""]
    (out / "deck_examples.md").write_text("\n".join(lines))
    print(f"\nDeck examples: {', '.join(picks)} -> outputs/deck_examples.md")


if __name__ == "__main__":
    main()
