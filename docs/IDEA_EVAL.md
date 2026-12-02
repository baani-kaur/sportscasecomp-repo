# Idea evaluation and combined concept (Dec 1)

These numbers come from the 2025-26 file (`scripts/sample_sizes.py`, output in `outputs/sample_sizes_2025-26.txt`). "Reserve" means a player who didn't start that game.

## What the data says about sample size

| Question | Answer | Implication |
|---|---|---|
| How long does a typical **pair of opposing players** share the court in a season? | Median **14 min**, 90th percentile 45 min. Only 810 of 78,079 pairs reach 100 min. | **1-on-1 matchup ratings are not feasible.** 14 minutes is about 30 possessions, which is pure noise. |
| How many **clutch minutes** does a reserve get (4th/OT, last 5 min, margin ≤5)? | Median **15 min** among the 207 reserves with 500+ bench minutes. Only 41 have 30+ clutch min and only 5 have 60+. | A "clutch-only" metric is too thin. **Weight all minutes by leverage** rather than filtering to clutch time. |
| Bench minutes **leading by 6+** vs **trailing by 6+**? | Median **243** and **257** min per reserve, and close games (±5) get 306. | **A lead-protection vs comeback split is workable** (about 500 possessions per side) with shrinkage. |

---

## Each idea

### Baani: WP model, high vs low leverage WPA, quadrant picks the closer, click-through margin×time heatmap
- **Feasible?** Yes. A WP model built from about 1,300 games of margin, time and possession data is standard. The heatmap is just aggregation.
- **Rubric fit:** Strong. It covers WP leverage, time and score directly, and the quadrant plus drill-down is a clean "one sharp thing."
- **Improve:**
  1. Raw WPA is still +/- in disguise, since it credits a player for teammates and opponents. Run a **ridge regression on stints** (RAPM-style) with WP change as the target, so each player's number controls for who else was on the floor.
  2. As the table shows, there are too few clutch minutes to rank "closers" on clutch WPA alone. Use **leverage-weighted impact** across all minutes as the y-axis.
  3. Show uncertainty: a confidence whisker on each dot, or grey out players with too few minutes.

### Patrick: Lead Protectors / Comeback Catalysts / All-Rounders / Low-Impact (four quadrants), adjusted for opponent, pace and time
- **Feasible?** Yes, and the sample sizes above support it.
- **Rubric fit:** Excellent for **actionability**. "We're up 8 with 6 minutes left, who do I bring in?" is exactly the decision the judges want. The quadrant names read well in a deck.
- **Improve:**
  1. Define the axes as **opponent-adjusted impact when leading** (x) and **when trailing** (y), each measured as WP added per 100 possessions and leverage-weighted. Don't use score differential alone, which is the penalized +/-.
  2. Use fixed thresholds (0 or the league median) so the quadrants mean something, rather than k-means clusters, which are hard to defend.
  3. Handle pace by working **per 100 possessions**, and use the actual possession count of each stint.

### Vishnu: best matchups for each bench player against the opponents on court, prior season as a prior
- **Feasible?** **Not as specified.** Player-vs-player samples are tiny (median 14 min), and **previous-season data probably breaks the "provided data only" rule.** The prompt says one season, so check with organizers before using any other file.
- **Rubric fit:** Matchups do appear in the rubric ("opponent lineups on the court"), so the instinct is right.
- **Improve:** Move from players to **opponent unit type**. Tag each opposing five by how many of its players started that game, or by the five's own ridge rating, giving categories like "starter-heavy," "mixed" and "bench-heavy." Then show each reserve's impact against each type. That's thousands of possessions per cell instead of 30, and it answers a real question: "Do I use him to survive the opponent's starters, or only against their bench?"

### Stefan: Elo-style 1-on-1 rating from shared +/-, cumulative across seasons
- **Feasible?** **No, for three reasons.** It's built on raw +/-, which the rubric explicitly penalizes. It spans multiple seasons, which probably breaks the data rule. And the pair samples are tiny.
- **What to keep:** Elo's core idea is rating each side while accounting for the opponent's strength. Ridge/RAPM does that in a mathematically sounder way, solving for all players at once. Stefan's idea becomes the **opponent-strength adjustment** inside the model, and he's the natural owner of the ridge regression.

---

## Combined concept: "Bench Deployment Map"

**The one sharp thing:** a four-quadrant chart of reserves. **x = lead-protection impact** and **y = comeback impact**, both opponent-adjusted win probability added per 100 possessions and weighted by leverage. Dot size shows how much high-leverage time coaches actually give each player.

**The coaching decision:** "We're up/down X with Y minutes left: which reserve goes in, and against which opposing unit?"

Each idea's part:
- **Baani:** the WP model and leverage weighting, plus the click-through margin×time heatmap for each player
- **Patrick:** the four quadrants: Lead Protectors, Comeback Catalysts, Two-Way Closers (replacing "Elite All-Rounders") and Situational/Low-Impact
- **Vishnu:** the matchup layer, as a "vs starter-heavy / vs bench-heavy" split in the player drill-down
- **Stefan:** the opponent-strength adjustment via ridge regression, which is the defensible version of Elo
- **Idea 1:** the "underused" callout. Players with high impact but little high-leverage time (big quadrant value, small dot) are the GM/coach action items.

**Dashboard (Streamlit):** a sidebar filter for team and a minimum-minutes slider, the quadrant in the main view, and a click on a dot to open the player panel. The panel has the margin×time heatmap, the opponent-unit split and an uncertainty band. A small "situation picker" (score margin plus time left) ranks the reserves on the selected team for that state. That's the live demo moment.

### Method (short version for Q&A)
1. **Possessions:** derive each possession from `team_possession` changes, then group consecutive possessions with the same 10 players into **stints** (about 30-40k per season).
2. **WP model:** logistic regression (or a small GBM) on time remaining, margin, margin×time, possession and home team, trained on regular-season games. Check it with a calibration plot and leave-games-out CV.
3. **Leverage:** for each possession, leverage is how much WP would swing on a made vs a missed possession, normalized so the average is 1.
4. **Target:** each stint's ΔWP, or its net points per 100 possessions × leverage.
5. **Ridge regression** has one +1 column for each offensive player and one -1 column for each defensive player. Fit it separately on leading and trailing states for the two axes, and pick λ by CV. That gives each player's adjusted value, net of teammates and opponents.
6. **Uncertainty:** bootstrap by game, 200 resamples, to get intervals.

### 40-hour plan (5 people, now through Thu noon)
| Block | Hours | Owner(s) | Output |
|---|---|---|---|
| Possession and stint table (parse, validate vs box-score team totals) | 0–8 | Krrish + Stefan | `stints.parquet` |
| WP model and calibration | 0–8 | Baani | `wp_model.pkl`, calibration plot |
| Ridge (lead/trail), bootstrap CIs | 8–18 | Stefan + Krrish | `player_ratings.csv` |
| Opponent-unit tagging and split | 8–14 | Vishnu | `matchup_split.csv` |
| Quadrant thresholds, labels, sanity check vs eye test | 14–18 | Patrick | quadrant table, 3 case-study players |
| Streamlit app (quadrant, drill-down, situation picker), deploy | 12–30 | Vishnu + Baani | live URL |
| README / methodology / AI disclosure, repo cleanup | 26–34 | Stefan | repo |
| Deck (story: problem → metric → 3 player stories → decision) and rehearsal | 24–40 | Patrick + Krrish | PDF deck |
| **Buffer** | 34–40 | all | bug fixes, Q&A prep |

**Cut lines if behind:** drop the bootstrap and use a minutes threshold instead. Drop the opponent-unit split. Use net points × leverage instead of ΔWP. The quadrant, the heatmap and the situation picker are the must-haves.

### Questions judges will ask (have answers ready)
- "Isn't this just +/-?" No. It's ridge-adjusted for all nine other players and weighted by win-probability leverage, so garbage time counts for almost nothing.
- "One season is noisy." That's why we use shrinkage, intervals and a minimum-minutes filter. Show a split-half reliability number if there's time.
- "Is your WP model any good?" Show the calibration plot.
- "Did you use outside data?" No. Only the 2025-26 file. Confirm this with the organizers.
