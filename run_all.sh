#!/usr/bin/env bash
# Rebuilds every output from the raw 2025-26 play-by-play CSV.
# Usage: ./run_all.sh [path/to/2025-2026_combined_stats.csv]
set -euo pipefail
RAW="${1:-data/2025-2026_combined_stats.csv}"

python3 scripts/profile_season.py "$RAW" > outputs/profile_2025-26.txt
python3 scripts/sample_sizes.py "$RAW" > outputs/sample_sizes_2025-26.txt
# Pipeline steps (uncomment as each script lands; see docs/TEAM_PLAN.pdf for owners):
python3 scripts/build_possessions.py "$RAW" > outputs/possessions_check_2025-26.txt   # -> data/possessions.parquet, data/stints.parquet
# python3 scripts/wp_model.py                    # -> WP model, leverage, outputs/figs/wp_calibration.png
# python3 scripts/ratings.py                     # -> outputs/player_ratings.csv
# python3 scripts/splits.py                      # -> outputs/matchup_split.csv, pace_split.csv, synergy.csv
python3 scripts/preview_outputs.py                # -> outputs/preview/*.csv (app fallback until model outputs exist)
echo "Done."
