#!/usr/bin/env bash
# One command, end to end. Offline by default (synthetic set + baseline models).
# Real run:  MODELS="gemini,anthropic" DATA=data/real bash run_all.sh
set -euo pipefail

DATA="${DATA:-data/synthetic}"
MODELS="${MODELS:-oracle,always_no,always_yes,random,pixel_heuristic}"
SEED="${SEED:-42}"
REPEATS="${REPEATS:-2}"
OUT="${OUT:-results}"

if [ "$DATA" = "data/synthetic" ] && [ ! -f "data/synthetic/manifest.csv" ]; then
  python -m ufo_bench.synthetic --out data/synthetic --n 40 --seed "$SEED"
fi

python -m ufo_bench.validate_data --data "$DATA"
if [ -d "$DATA/scenes" ]; then python -m ufo_bench.verify_answers --data "$DATA" --out "$OUT"; fi
python -m ufo_bench.tasks --data "$DATA" --out "$OUT/tasks" --seed "$SEED"
python -m ufo_bench.runner --tasks "$OUT/tasks" --models "$MODELS" --repeats "$REPEATS" --out "$OUT"
python -m ufo_bench.scoring --tasks "$OUT/tasks" --out "$OUT"
python -m ufo_bench.validate_scoring --tasks "$OUT/tasks" --out "$OUT" --seed "$SEED"
python -m ufo_bench.report --out "$OUT"
python -m ufo_bench.dashboard --out "$OUT"
python -m ufo_bench.site --out "$OUT"
echo "Done. Open $OUT/index.html (the simple site) or $OUT/report.md"
