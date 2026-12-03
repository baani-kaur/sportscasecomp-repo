# Bench Deployment Map

USC MSBA Sports Data Analytics Case Competition, Round 1 (December 2026). An interactive tool that helps a coach answer one question: **which bench player should I put in right now?**

**Live dashboard:** https://sportscasecomp-repo-benchdeploymentmap.streamlit.app/

**Team:** Krrish, Baani, Patrick, Vishnu, Stefan

![The deployment map: every reserve placed by lead-protection and comeback impact](docs/screenshots/after_map_1440x900.png)

## Submission checklist

| Requirement (case prompt and rulebook) | Where it is |
|---|---|
| Live interactive dashboard with scenario filtering by game, time, lineup or player | Link above; filters for team, game, playoffs and minutes, plus the situation picker (score margin, time left, team) |
| Documented source code and data pipeline | `scripts/` (each file opens with what it does and how to run it), `run_all.sh`, [pipeline table](#pipeline) |
| Execution instructions | [How to run](#how-to-run) |
| Dependency manifest | `requirements.txt` (pinned) |
| Methodology | [Method in plain English](#method-in-plain-english), [Limitations](#limitations), [docs/DATA_TABLES.md](docs/DATA_TABLES.md), the app's Methodology tab |
| AI tool disclosure | [AI-use disclosure](#ai-use-disclosure) |
| Only the provided data | [Data](#data): one 2025-26 play-by-play file, nothing else |
| Public or shared repository | This repository is public |

## What it does

The landing page is one chart. Every reserve is a dot.

- **Right** means he adds win probability when his team is **ahead** (lead protection).
- **Up** means he adds win probability when his team is **behind** (comeback).
- **Dot size** is how much of his team's high-leverage time the coach already gives him.
- A **ringed** dot is **underused**: strong scores, small share of the big moments.

That splits reserves into four groups: Go-To Closers, Lead Protectors, Comeback Catalysts and Situational players. Click a dot to see a one-sentence recommendation, both scores with 95% ranges, a score-by-time heatmap, how he does against starter-heavy or bench-heavy opposing units, in fast or slow games, and which teammates he plays best with. The **situation picker** takes a score margin, time left and team, and ranks that team's reserves for that exact moment. The **methodology** tab shows the calibration chart, the method and its limits.

## Data

Only the organizer-provided file is used: `2025-2026_combined_stats.csv` (2025-26 NBA play-by-play, about 290 MB). No other seasons and no outside data. The raw file is **not committed**. Download it from the competition's Google Drive and put it at `data/2025-2026_combined_stats.csv`.

## How to run

Use Python 3.9 to 3.12. Tested on 3.9 and on a fresh clone with 3.12. Python 3.13 will not work with these pins, because SciPy 1.13 has no 3.13 wheels.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
./run_all.sh            # rebuilds everything from the raw CSV, about 5 minutes
streamlit run app/app.py
```

`run_all.sh` takes the raw file's path as an optional argument. The repo already contains the small derived tables and outputs, so `streamlit run app/app.py` works straight after cloning, without the raw file.

### Deploying the dashboard

On [Streamlit Community Cloud](https://share.streamlit.io): **Create app**, pick this repository, branch `main`, main file `app/app.py`, and under **Advanced settings** set Python to **3.12**. The app reads only committed files (`outputs/` and `data/*.parquet`), so it needs no secrets and no raw data.

### Pipeline

| Step | Script | Writes |
|---|---|---|
| 1 | `scripts/build_possessions.py` | `data/possessions.parquet`, `data/stints.parquet` |
| 2 | `scripts/wp_model.py` | win probability and leverage on every possession, `outputs/wp_model.json`, `wp_calibration.csv`, `wp_grid.csv`, `figs/wp_calibration.png` |
| 3 | `scripts/ratings.py` | `outputs/player_ratings.csv`, `ridge_coefs.csv`, `ratings_meta.json` |
| 4 | `scripts/splits.py` | `outputs/heatmap_cells.csv`, `matchup_split.csv`, `pace_split.csv`, `synergy.csv`, `game_bench.csv`, `games.csv` |
| 5 | `scripts/labels.py` | adds `quadrant`, `underused`, `recommendation` to `player_ratings.csv`; `outputs/deck_examples.md` |

Steps 3 to 5 run a second time with `--include-playoffs` and write to `outputs/playoffs/`. That is the app's playoffs toggle. Every step also writes a plain-text report next to its outputs (`outputs/*_report.txt`) with the checks it ran.

## Repo layout

| Path | Contents |
|---|---|
| `scripts/` | The pipeline above, plus two exploration scripts (`profile_season.py`, `sample_sizes.py`) and the team-plan builder |
| `app/` | Streamlit dashboard (`app.py`) and its theme (`theme.py`) |
| `data/` | Raw CSV (gitignored) and the two derived tables (committed, about 12 MB; see [docs/DATA_TABLES.md](docs/DATA_TABLES.md)) |
| `outputs/` | Result CSVs, reports and figures the app and deck use; [judge Q&A](outputs/judge_qa.md); [deck examples](outputs/deck_examples.md) |
| `docs/` | Table definitions ([DATA_TABLES.md](docs/DATA_TABLES.md)) and app screenshots; `docs/planning/` keeps the team's working documents (meeting brief, idea evaluation, team plan, design audit) |

## Method in plain English

**1. Possessions and stints.** The play-by-play is cut into 267,985 possessions. A new possession starts when the team with the ball changes. Each possession records the score, the clock and all ten players on the floor. Back-to-back possessions with the same ten players form a stint. Check: possession points add up to the final score in 1,322 of 1,322 games.

**2. Win-probability model.** A logistic regression predicts whether the team with the ball wins, from the score margin, time left, who has the ball and who is at home. It includes margin × time terms, so a point matters more as time runs out. It is trained on the regular season and In-Season Tournament and tested with 5-fold cross-validation split **by game**, so every game is scored by a model that never saw it. Held-out log loss is 0.481 and Brier score 0.164 (a coin flip scores 0.693 and 0.250). The largest gap on the calibration chart is 1.7 percentage points.

**3. Leverage.** For each possession: how far apart are the offense's win probability if it scores and if it doesn't? That gap is scaled so the average possession is 1. The last two minutes of a one-possession game average about 6. A 20-point fourth quarter is about 0.

**4. Player scores (ridge regression).** For every stint we know the ten players and how much win probability the home team gained. A ridge regression solves for all players at once, so each player's score is his contribution **after accounting for the other nine on the floor**. The ridge penalty pulls scores toward zero (an average player) unless the data insists, which is what stops a 200-minute player from topping the list. Details:

- The target is win probability added per 100 possessions of average importance: a stint's win probability added divided by its leverage. Stints are weighted by leverage, so close, late possessions count most and garbage time counts for almost nothing.
- Each player has separate variables for games he started and games he came off the bench. Only the bench ones are reported.
- Within each, he has one variable for when his team is ahead and one for when it is behind. Those are the two axes of the map. Tied possessions count half toward each.
- The penalty (4,000) is chosen by 5-fold cross-validation split by game.
- Scores are in percentage points of win probability per 100 possessions. A +4 reserve adds about four points of win probability per 100 average-importance possessions compared with an average player.

**5. Ranges (bootstrap).** The season is re-drawn 200 times by resampling whole games with replacement, and the model is refit each time. The middle 95% of each player's results is his range. A reserve whose range includes zero on both axes is faded on the map.

**6. Context splits.** For the heatmap (score × time), opposing unit (4-5, 2-3 or 0-1 opposing starters on the floor), pace (above or below the median game) and teammates (pairs with 100+ shared minutes), we take each possession's result, subtract what the model expects from all ten players, and see where a reserve does better or worse than his own average. Each split is his overall score plus that difference, shrunk with the same penalty. Thin splits therefore stay near his overall score, and every split shows its possession count.

**7. Labels.** A reserve is a player who did not start that game. Quadrants use fixed zero lines and need 500 bench minutes. **Underused** means a top-quarter combined score, a range above zero on at least one axis, and a below-median share of his team's high-leverage minutes. The recommendation sentence is a fill-in template: quadrant, best opposing unit, pace, and strongest score-and-time cell.

## Limitations

- **One season is a small sample.** Ratings fit on odd-numbered games and on even-numbered games correlate 0.19 for a reserve's combined score and about 0.1 for each axis on its own. That is normal for one season of adjusted plus-minus, and it is why every score has a range and why the map fades uncertain players.
- **Ahead versus behind describes this season. It is not a proven trait.** The gap between a reserve's two scores does not repeat between half-seasons (correlation about 0). A quadrant says how his minutes have gone, with wide ranges.
- **No tracking or box-score inputs.** The model knows who was on the floor and what happened to win probability. It does not know who shot or who guarded whom.
- **Coaches choose the minutes.** A reserve who always plays with the same teammates is harder to separate from them, even after the adjustment.
- **The win-probability model has no team-strength term**, because adding one would need information beyond a single possession's state. It is calibrated on average, but at the same score and time it gives a 60-win team and a 20-win team the same chance.
- **Substitutions inside a possession** (11.9% of possessions, mostly between free throws) are credited to the lineup on the floor at the possession's last action.

## AI-use disclosure

AI assistants were used throughout: Anthropic's Claude (Claude Code) for data profiling, pipeline and dashboard code, statistical checks and documentation, and OpenAI Codex for an early draft of the context splits. The team chose the question and framework, reviewed the method and the results, and is responsible for everything presented.
