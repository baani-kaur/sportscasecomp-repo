#!/usr/bin/env bash
# Rebuilds every table, model output and report from the raw 2025-26 play-by-play CSV, in order.
# Usage: ./run_all.sh [path/to/2025-2026_combined_stats.csv]      (about 5 minutes)
set -euo pipefail
cd "$(dirname "$0")"
RAW="${1:-data/2025-2026_combined_stats.csv}"
PY="${PYTHON:-python3}"
mkdir -p outputs/figs outputs/playoffs

echo "1/5 possessions and stints";  $PY scripts/build_possessions.py "$RAW" > outputs/possessions_check_2025-26.txt
echo "2/5 win probability and leverage"; $PY scripts/wp_model.py > outputs/wp_model_report.txt
$PY scripts/build_possessions.py --stints-only > /dev/null      # copy leverage onto the stint table
echo "3/5 player ratings (ridge + 200 bootstrap resamples)"; $PY scripts/ratings.py > outputs/ratings_report.txt
echo "4/5 context splits";          $PY scripts/splits.py > outputs/splits_report.txt
echo "5/5 labels and recommendations"; $PY scripts/labels.py > outputs/labels_report.txt

echo "Same three steps with play-in and playoff games added (the app's playoffs toggle)"
$PY scripts/ratings.py --include-playoffs > outputs/playoffs/ratings_report.txt
$PY scripts/splits.py --include-playoffs > outputs/playoffs/splits_report.txt
$PY scripts/labels.py --include-playoffs > outputs/playoffs/labels_report.txt

echo "Done. Start the dashboard with: streamlit run app/app.py"
