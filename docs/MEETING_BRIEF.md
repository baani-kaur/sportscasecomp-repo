# Meeting brief: data check and angle options (Dec 1)

## Which data is in scope
The case prompt says organizers provide **one season** of play-by-play. The folder has 24 seasons (2002-03 to 2025-26). The **2025-26 file** is almost certainly the provided one: it has a newer schema (adds `team_possession`, `time_actual`, shot `area`, `qualifiers`), it's the most recent season, and it matches the prompt. The other 23 files use an older schema. **Using them would likely break the "provided data only" rule.** Confirm which file came from the organizers' Drive, then use only that one.

## What 2025-26 contains (`outputs/profile_2025-26.txt`)
- 762k rows, 53 columns. 1,322 games: 1,164 regular season, 67 In-Season Tournament, 6 Play-In and 85 Playoffs. 30 teams, 582 players.
- Every row lists all 10 players on court (`a1`–`a5` away, `h1`–`h5` home). Rows with a missing slot are almost all mid-substitution rows (110,915 of 110,916). **Lineups don't need to be reconstructed. They're given at every event, including period starts.**
- Score, period, game clock (`remaining_time`/`elapsed`) and `team_possession` are filled on more than 99.6% of rows. Shots have distance, x/y coordinates and zone. There are 165k substitution rows (`entered`/`left`).
- Event types: shot, sub, rebound, FT, foul, turnover, steal, timeout, block, jump ball, violation and a few more.
- **Not in the data:** player IDs on lineup columns (names only), positions, heights, salaries and injury reasons. There's no tracking data, and there are no explicit possession IDs (we'd derive them from `team_possession` changes). Defensive matchups (who guarded whom) are missing too. Dates mix two formats (0.6% use `M/D/YYYY`), which is a quick fix.

## Feasibility checks
| Need | Status |
|---|---|
| Subs logged / who starts | ✅ Yes. The starters are the lineup on each game's first row. |
| 10-man lineups | ✅ Given on every event. Summed lineup minutes come to 241.3 player-minutes per team-game, against 240 plus overtime expected, so the clock and lineups agree. |
| Score / clock / period / possession | ✅ All present. We can derive possessions and pace per stint. |
| Our own win-probability model | ✅ Feasible: about 1,300 game outcomes and 700k+ game states (margin, time left, possession, home team). A logistic regression or GBM on margin × time is standard and defensible. The weak spot is sample size in late, close states, so smooth it. Home teams won 55.5% of games, and there are no ties. |

## Sanity stats
- Reserves played **38% of all player-minutes** (242k of 638k).
- 498 players came off the bench at least once. **267 were mostly reserves** with 20 or more bench games, and **207 played 500+ bench minutes**. That's a solid sample for player-level metrics.
- The top bench-minute players were K. Johnson, Naz Reid, J. Jaquez Jr., T. Hardaway Jr. and D. Harper, each with more than 2,000 bench minutes. That passes the smell test for Sixth Man candidates.

## Biggest technical risks
1. **Noise.** On/off and lineup numbers for a single season are very noisy. We need shrinkage (ridge/RAPM-style or Bayesian) or confidence intervals to survive Q&A.
2. **Win-probability calibration.** With one season, late-game states are sparse. Fit a smooth model and show a calibration plot.
3. **Defining "reserve."** Use per-game non-starters. A 30-start player is a reserve in other games, so we need a clear rule.
4. **Possession parsing.** End-of-quarter, free-throw and and-one edge cases. Budget about 3 hours for this.
5. **Scope creep.** 44 hours is enough for one model, one view and a deck, not three.

## Three candidate "one sharp thing" angles (ranked)

**1. Leverage-weighted bench impact ("Win Probability Added off the bench"), with a "Who closes?" view.** ⭐ Recommended
- *Decision:* Which reserve to trust in high-leverage minutes, and who belongs in a closing lineup.
- *Metric:* Build a WP model, then give each stint's ΔWP to the five players on court, weighted by leverage. Adjust for opponent lineup strength with a ridge regression on stints, and report it per 100 high-leverage possessions. One chart: reserves plotted by leverage-adjusted impact against how often coaches actually use them in high leverage. Players in the "underused" quadrant are the actionable output.
- *Build (40 h):* Medium. WP model about 6 h, stints and possessions about 6 h, ridge about 4 h, Streamlit about 10 h, deck about 8 h.
- *Judge's poke:* "Isn't single-season WPA noise?" The answer is shrinkage plus intervals, so show both.

**2. Bench "stint value": did the second unit hold or grow the lead?**
- *Decision:* When to sub starters back in, and which bench combinations can be left in longer.
- *Metric:* For each reserve stint, compare expected net points per 100 possessions (given opponent lineup quality and the starting margin) with actual. Show it as a "hold rate" timeline by game minute.
- *Build:* Easier, about 70% of option 1, with no WP model needed.
- *Judge's poke:* It's close to on/off +/-, which they explicitly penalize, so the adjustments have to be visible and strong.

**3. Matchup-difficulty bench rating.**
- *Decision:* Which reserves to deploy against opponents' starters and which against their bench.
- *Metric:* Score each reserve's minutes by how strong the opposing lineup was, and split impact into "vs starter-heavy" and "vs bench-heavy" units.
- *Build:* Medium.
- *Judge's poke:* It's light on time and score leverage, which is the 35% pillar, and the sample sizes get thin once split.

**Recommendation:** Go with option 1, and fold option 3's opponent-strength adjustment into it. That covers margin, time, opponent lineup, pace and WP leverage, the exact list in the rubric, with one chart and one decision.
