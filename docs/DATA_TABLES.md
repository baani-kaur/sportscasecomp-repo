# Possession and stint tables

Built by `scripts/build_possessions.py` from the 2025-26 play-by-play only. Rebuild with:

```bash
python3 scripts/build_possessions.py "nba data/2025-2026_combined_stats.csv"
```

It takes about 30 seconds. Validation output is in `outputs/possessions_check_2025-26.txt`. Both tables are small enough to commit, so they are in the repo (the raw CSV is not).

**Coverage:** all 1,322 games (regular season, In-Season Tournament, Play-In and Playoffs), 267,985 possessions and 41,816 stints. Filter on `game_type` if you want regular season only.

**Checks that pass:** possession points add up to the final score in all 1,322 games; possession time adds up to every period's length; no possession is missing a player; pace is 100.8 possessions per team per 48 minutes and 113.5 points per 100 possessions; home teams won 55.6%.

## How a possession is defined
- The raw `team_possession` tag says which team has the ball. A new possession starts when it changes, or at a new period. Offensive rebounds, and-ones and technical free throws do not start a new possession.
- A possession runs from the previous possession's last event to its own last event.
- **Lineup:** the 10 players on court at the possession's last action (shot, turnover, foul, rebound), skipping free throws, subs and timeouts. Free throws therefore count for the lineup that was on court for the foul, and a shot after a dead-ball sub counts for the new lineup. Only 0.09% of made field goals end up credited to a lineup that was not on court.
- **Points:** the offense's points in the possession. The rare points the defense scores (265 all season, mostly technical free throws) are in `def_points`.

## data/possessions.parquet (one row per possession)
| Column | Meaning |
|---|---|
| game_id, game_type, date | NBA game id (string, zero-padded), `regular`/`ist`/`playin`/`playoffs`, game date |
| period, poss_num | period (5+ = OT); possession number within the game, from 1 |
| sec_left_game, sec_left_period | seconds left at the start of the possession. In OT, `sec_left_game` is the time left in that OT |
| duration_sec | possession length in seconds |
| offense, defense, home_team, away_team | team abbreviations |
| home_off | True if the home team has the ball |
| off1–off5, def1–def5 | the 10 players on court (names, as in the raw file) |
| off_bench_n, def_bench_n | how many of the five did not start this game (0–5). Use for opponent-unit types |
| off_score_start, def_score_start | each team's score at the start |
| margin_start | offense score minus defense score at the start (offense's view) |
| home_margin_start | home minus away at the start |
| points, def_points | points scored by the offense / by the defense in the possession |
| lineup_change | True if players changed during the possession (11.9%, mostly subs between free throws) |
| n_events | raw rows in the possession |
| game_pace | possessions per team per 48 minutes for that game |
| off_won | True if the offense's team won the game (target for the WP model) |
| wp_start, wp_end, leverage | empty for now; `scripts/wp_model.py` fills them |

## data/stints.parquet (one row per stint)
A stint is a run of back-to-back possessions in the same game and period with the same 10 players. All score columns are from the **home team's view**: for an away player, flip the sign of the margin and swap lead/trail.

| Column | Meaning |
|---|---|
| stint_id, game_id, game_type, period, home_team, away_team | ids |
| h1–h5, a1–a5 | the home and away five, sorted by name |
| home_bench_n, away_bench_n | non-starters in each five |
| first_poss, last_poss | `poss_num` range, to join back to possessions |
| possessions, home_poss, away_poss | possession counts (total and by team with the ball) |
| home_pts, away_pts | points for and against, from the home team's view |
| sec_left_game_start, sec_left_game_end, duration_sec | clock |
| margin_start, mean_margin | home margin at the start, and averaged over its possessions |
| state | `lead` if home margin at the start is +6 or more, `trail` if −6 or less, otherwise `close` |
| mean_leverage | average possession leverage; empty until the WP step runs |
| game_pace | as above |

After `wp_model.py` writes `wp_start`, `wp_end` and `leverage` into `data/possessions.parquet`, run `python3 scripts/build_possessions.py --stints-only` to fill `mean_leverage` without re-reading the raw CSV.
