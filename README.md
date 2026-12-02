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

## Repo layout
| Path | Contents |
|---|---|
| `scripts/` | Data profiling and pipeline steps (possessions → WP model → ratings → splits) |
| `app/` | Streamlit dashboard |
| `data/` | Raw CSV and derived parquet tables (gitignored) |
| `outputs/` | Small result CSVs and figures used by the app and deck |
| `docs/` | Data brief, idea evaluation, team plan |

## Methodology (summary)
1. **Possessions and stints:** possessions come from `team_possession` changes. Consecutive possessions with the same 10 players form a stint. Lineups are given on every row of the data.
2. **Win probability:** a model of margin, time left, possession and home court, trained on this season only and checked with a calibration plot and leave-games-out CV.
3. **Leverage:** how much a possession can swing win probability, normalized so the average is 1.
4. **Adjusted impact:** ridge regression on stints, which credits each player net of the other nine on court. It is fit separately on leading and trailing states, with bootstrap intervals by game.
5. **Reserve:** a player who did not start that game.

Full details will go here as the pipeline lands.

## Player detail exports

From the repo root, run `python3 scripts/splits.py` after the enriched
`data/possessions.parquet` is ready. The raw CSV supplies opening lineups, game
types, and lineup minutes. Use `--raw PATH` and `--possessions PATH` to override
the default input paths. Regular-season and In-Season Tournament games are used
by default. `--include-playoffs` adds playoff games from the possession file.

| Output | How to read it |
|---|---|
| `outputs/matchup_split.csv` | The reserve's impact against bench-heavy (0–1 opposing starters), mixed (2–3), and starter-heavy (4–5) units. |
| `outputs/pace_split.csv` | Fast means above the median game pace. Slow includes games at or below the median. With no supplied game pace, pace is the average of both teams' possession counts scaled to 48 minutes. |
| `outputs/synergy.csv` | For each reserve, up to three highest-impact pairs followed by up to three lowest-impact remaining pairs. Pairs need 100 unrounded minutes together in games where the focal player came off the bench. |

### Dashboard integration

Read the three CSVs from the same directory and filter each on the selected
player's exact `player` value from `player_ratings.csv`. Each file has multiple
rows per player, so filter before rendering the detail panel.

| CSV | Columns | Display order |
|---|---|---|
| `matchup_split.csv` | `player, split_level, poss, impact` | `bench-heavy`, `mixed`, `starter-heavy` |
| `pace_split.csv` | `player, split_level, poss, impact` | `slow`, `fast` |
| `synergy.csv` | `player, teammate, shared_min, impact` | Preserve CSV order. The first three rows at most are the highest-impact pairs, with any lowest-impact pairs after them. |

Show `poss` for the two splits and `shared_min` for each pair. A missing row
means no qualifying sample. For a player with no rows, show “No qualifying
sample” in that panel.

`poss` counts both offensive and defensive possessions. The enriched input
expects `wp_start` and `wp_end` as probabilities from the possession offense's
perspective, including the end value when possession switches. The script
reverses the change on defense and reports 100 times the leverage-weighted
average change. Multiply `impact` by 100 to display it as win-probability
percentage points per 100 possessions. An empty impact cell means there was
no positive leverage in that split. The splits measure what happened with
the player on court and share exposure counts for context. Pair results also
reflect the other players on court and the situations in which the coach used the pair.

To populate the dashboard during development, run
`python3 scripts/splits.py --points-preview`. This reads the organizer CSV
directly and writes the same three schemas to the gitignored
`data/splits_preview/` directory. Label these values **Net points per 100
possessions (preview)** and display `impact` as written. Set the dashboard's
detail directory to `data/splits_preview/` for development and `outputs/`
when the enriched exports are ready. Possession boundaries in preview mode are estimated from
consecutive play-by-play possession tags. You can pass `--possessions PATH`
with `--points-preview` to preview from a cleaned possession table.

## AI tool disclosure
This project uses AI assistants (Claude and OpenAI Codex) for data profiling,
planning, code drafting, verification, and documentation.
