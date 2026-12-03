# Bench Deployment Map

USC MSBA Sports Data Analytics Case Competition (Round 1, Dec 2026): an interactive tool for coaches and GMs that measures the **situational value of NBA bench players** from one season of play-by-play data.

**The one sharp thing:** a four-quadrant chart of reserves. The x-axis is lead-protection impact, the y-axis is comeback impact, and both are opponent-adjusted, leverage-weighted win probability added per 100 possessions. Dot size shows how much high-leverage time coaches actually give the player. Click a player for the margin × time heatmap, opponent-unit split, pace split and teammate pairings. The situation picker ranks a team's reserves for a given score margin and time left.

> Status: work in progress. See [docs/TEAM_PLAN.pdf](docs/TEAM_PLAN.pdf) for owners, deadlines and the data contract.

## Data
Only the organizer-provided file is used: `2025-2026_combined_stats.csv` (2025-26 NBA play-by-play, ~290 MB). It is **not committed**. Download it from the competition's Google Drive and place it at `data/2025-2026_combined_stats.csv`.

## Setup
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
./run_all.sh            # rebuilds all outputs from the raw CSV
streamlit run app/app.py
```

The app reads `outputs/player_ratings.csv`, `heatmap_cells.csv`, `matchup_split.csv`, `pace_split.csv` and `synergy.csv`. Until a file exists it falls back to `outputs/preview/<same name>.csv`, built by `scripts/preview_outputs.py` (shrunk on-court net points per 100 bench possessions, no ridge or leverage yet), and the sidebar says which files are previews. Heatmap labels the app understands: margin `Down 10+, Down 6-9, Down 3-5, Within 2, Up 3-5, Up 6-9, Up 10+`; time `Q1, Q2, Q3, Q4 12-6 min, Q4 last 6 / OT`. Other labels still draw, but the situation picker then falls back to the overall lead/trail ratings.

## Repo layout
| Path | Contents |
|---|---|
| `scripts/` | Data profiling and pipeline steps (possessions → WP model → ratings → splits) |
| `app/` | Streamlit dashboard |
| `data/` | Raw CSV (gitignored) and the derived `possessions.parquet` / `stints.parquet` (committed; see [docs/DATA_TABLES.md](docs/DATA_TABLES.md)) |
| `outputs/` | Small result CSVs and figures used by the app and deck |
| `docs/` | Data brief, idea evaluation, team plan |

## Methodology (summary)
1. **Possessions and stints:** possessions come from `team_possession` changes. Consecutive possessions with the same 10 players form a stint. Lineups are given on every row of the data.
2. **Win probability:** a model of margin, time left, possession and home court, trained on this season only and checked with a calibration plot and leave-games-out CV.
3. **Leverage:** how much a possession can swing win probability, normalized so the average is 1.
4. **Adjusted impact:** ridge regression on stints, which credits each player net of the other nine on court. It is fit separately on leading and trailing states, with bootstrap intervals by game.
5. **Reserve:** a player who did not start that game.

Full details will go here as the pipeline lands.

## AI tool disclosure
This project uses AI assistants (Claude) for data profiling, planning, code drafting and documentation. All analysis choices were reviewed by the team.
