# U.F.O. Vision Bench

**Question:** can vision AI be trusted to judge flood imagery, and under which image conditions does it fail?
**Why it matters:** U.F.O./ALIEN decides when an image-based signal is "critical". This benchmark turns that decision into a measured rule, with special attention to the deadliest error: saying "safe" when people are in danger (**false-safe**).

Built for the Innodata AI Hackathon, Track 2 (Visual Problem & Model Evaluation).

## What it does

1. **Scene generator + task factory.** Each generated scene (road grid, buildings, trees, hospital, relief camp, flood water, decoys, with a saved scene graph) becomes up to 24 tasks: 4 questions x 6 capture conditions (clean, blur, low light, haze, heavy JPEG, low resolution). Perturbations are deterministic.
   - **flood_present** (yes/no): is there floodwater? A blue pond is a decoy.
   - **count_flooded_buildings** (number): how many buildings are at least half under water? Brown-roofed dry buildings are decoys.
   - **evac_route** (yes/no): is there an uncut road from the hospital to the relief camp? Needs following roads and spotting cuts.
   - **more_water_side** (left/right): which half has more water?
   Every task also carries a difficulty tag (easy / medium / hard).
2. **Runner.** Sends every task to every model, several repeats, resumable, keys only from environment variables.
3. **Scorer.** Accuracy, **false-safe rate**, false-alarm rate, abstain rate, repeat-consistency, per condition and per question.
4. **Validation.** Control models with known correct scores, corrupted-answer-key detection (mutation testing), determinism checks, data checks.
5. **ALIEN policy.** From the numbers: for each model and condition, may an image alone dismiss an alert / escalate to critical, or must ALIEN wait for a second source?
6. **Dashboard + report.** `results/dashboard.html` is an interactive single-file page (pick an image, flip conditions, watch answers change, heatmap, ALIEN policy). `results/report.md` / `report.html` are the plain-text versions.

## Quick start (offline demo, no keys, about a minute)

```bash
docker build -t ufo-bench . && docker run --rm -v "$PWD/results:/app/results" ufo-bench
# or without Docker:
pip install -r requirements.txt && bash run_all.sh && python -m pytest -q
```

The offline demo uses generated scenes and simple baseline models, so it needs no keys. Findings come from running frontier models on the same tasks (next section).

## Run frontier models on the generated tasks (this is what produces findings)

Track 2 asks for **synthetic images + questions + verifiable answers**, so no real photos are needed.

1. Set a key (never commit it): `export GEMINI_API_KEY=...` and/or `ANTHROPIC_API_KEY=...`, or `OPENAI_COMPAT_*` for any OpenAI-style endpoint. Use the organizer-provided credits if you have them.
2. **Smoke test first (5 calls):**
   `python -m ufo_bench.tasks --data data/synthetic --out results/tasks && python -m ufo_bench.runner --tasks results/tasks --models gemini --limit 5 --out results_smoke`
3. Full run: `MODELS="gemini,anthropic,pixel_heuristic,always_no" REPEATS=1 bash run_all.sh`
   (40 scenes give 840 tasks, so 840 calls per model per repeat. For a free API tier with rate limits add `--sleep 6` to the runner or use `--limit 300`. More scenes: `python -m ufo_bench.synthetic --n 100`.)
4. Open `results/dashboard.html`. Record the demo video from this run.
5. **ALIEN gate:** `python -m ufo_bench.alien_gate --model gemini --condition haze --claim safe` returns act / wait / stand down from the measured policy.
6. **Ship `results/raw.jsonl`.** Judges without your keys can re-run `bash run_all.sh`; cached answers are reused and every number is recomputed offline.

Optional extension: real photos can be added with `ufo_bench.import_folder` (labels from a dataset), but they are not required for this track.

## Outputs

| File | What it is |
|---|---|
| `results/dashboard.html` | interactive visual dashboard (use this for the demo video) |
| `results/report.md`, `report.html` | scoreboard, condition table, ALIEN policy, validation, failure gallery |
| `results/scores.csv`, `scores.json` | every metric, every group |
| `results/alien_policy.json` | machine-readable trust rules for ALIEN |
| `results/failures.json` | every wrong answer, false-safe first |
| `results/raw.jsonl` | every raw model reply (audit trail) |
| `results/validation_*.json` | data checks and scoring checks |

## ALIEN policy rule (editable in `scoring.py`)

- Image alone may **dismiss** an alert only if false-safe <= 5%.
- Image alone may **escalate** to critical only if danger precision >= 80%.
- Fewer than 20 samples means `insufficient_data`, never "allowed".
- Anything not allowed means: require a second independent source.

## Honest limitations

- Scenes are deliberately simple (flat shapes, one road, semi-transparent water). That keeps every answer provable, but it is a controlled proxy for real imagery, not a replacement. Say so in the write-up.
- API adapters (`gemini`, `anthropic`, `openai_compat`) follow each provider's public HTTP format but **were not run live** when this was built. Smoke-test with `--limit 5` and fix model names via `UFO_GEMINI_MODEL` / `UFO_ANTHROPIC_MODEL` if needed.
- Small samples give wide error bars. Report n next to every rate.
- Ground-truth labels for real images come from dataset annotators or from you; label errors lower every model's score equally.
- Temperature 0 is requested, but hosted models are not guaranteed deterministic, hence the repeat-consistency metric.

## Layout

```
ufo_bench/  common, synthetic, import_folder, validate_data, tasks, models, runner, scoring, validate_scoring, report
tests/      pytest suite (unit tests + full offline pipeline)
docs/       TECHNICAL.md (write-up), DEMO_SCRIPT.md (video plan)
run_all.sh  one-command pipeline      Dockerfile  standard environment for judges
```
