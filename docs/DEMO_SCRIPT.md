# Demo video plan (about 3 minutes, screen recording + voice)

1. **0:00 The problem (20s).** "ALIEN must decide when an image means a real flood. A wrong 'all clear' delays rescue. How far can we trust vision AI?" Show one flooded and one dry image.
2. **0:20 One command (20s).** Show the terminal: `bash run_all.sh` (or Docker). Say: one command, same result for anyone.
3. **0:40 Task factory (30s).** Open `results/tasks/images`: show one image in all 6 conditions. "18 tasks from every photo."
4. **1:10 Models running (20s).** Show `runner` output and `raw.jsonl` growing. Mention keys come from environment variables.
5. **1:30 Scoreboard (40s).** Open `report.html`. Point at the false-safe column and the condition table: "this model is fine on clean images and misses X% under haze."
6. **2:10 Proof it is not fooling itself (30s).** Show the validation list: control models, corrupted answer key detected, perturbations reproducible.
7. **2:40 ALIEN policy (20s).** Show `alien_policy.json`: "image alone may not dismiss an alert under haze; needs a second source." One line on Telangana/AP images.

Record from the REAL run, not the synthetic demo. If you must show the demo run, say so on camera.
