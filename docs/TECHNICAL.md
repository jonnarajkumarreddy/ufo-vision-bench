# Technical Explanation: U.F.O. Vision Bench (Track 2)

## Application and why errors matter
U.F.O. monitors for disasters; ALIEN decides when to escalate. If ALIEN trusts a vision model that says "no flooding" when there is flooding, rescue is delayed. We test the visual capabilities that decision needs: spotting floodwater, judging whether buildings are affected, judging whether a road is passable. The headline metric is the **false-safe rate** (model says safe when the truth is danger), because that error costs lives; a false alarm only costs a check.

## Image family and how synthetic scenes represent the real challenge
Top-down aerial scenes made of a road, buildings, ground, floodwater (semi-transparent muddy brown ellipses) and hard negatives (a permanent blue pond that is NOT a flood). Real flood imagery is hard for the same reasons we model: partial coverage, structures seen through water, look-alike water, and degraded capture conditions. We apply six capture conditions: clean, blur, low light, haze, heavy JPEG, low resolution.

## How reference answers are established (independent of any model)
Every scene is built from a **scene graph** (road box, building boxes, water ellipses) saved as `scenes/<id>.json`. Answers are computed from geometry:
- **flood_present:** at least one water body exists
- **count_flooded_buildings:** number of buildings at least 50% covered by water (ambiguous 5-50% buildings are removed from the scene)
- **evac_route:** the hospital and relief camp sit at road nodes; the answer is whether they are connected through road segments that are not cut (a segment is cut when 20% or more is under water; segments between 3% and 20% are rejected)
- **more_water_side:** compares water area in the left and right halves; asked only when the gap is at least 25%

## How reference answers are validated
1. **Ambiguity filter at generation.** A scene is rejected and regenerated if any building is only partly covered (5% to 50%) or the road is borderline (3% to 20%). Each question has a clear answer.
2. **Independent re-derivation (method B).** The generator derives the route from a road-segment graph and cross-checks it against a pixel flood-fill, rejecting scenes where they disagree. `verify_answers.py` then re-reads the saved scene graph and recomputes all four answers a different way: per-pixel ellipse equation for water, and a flood-fill over road pixels not under water for the route. Any disagreement on any scene fails the run.
3. **Evidence sufficiency check from the final pixels.** Every building must contrast with its surroundings in the rendered image (minimum measured contrast is reported), flooded scenes must contain visibly water-coloured pixels and dry scenes must not. So each answer can be read from the image.
4. **Corrupted-key test.** A unit test deliberately breaks one reference answer; the verifier must fail.

## Task variation strategy
Each scene yields up to 4 questions x 6 capture conditions = 24 tasks, with four different answer types (yes/no, a number, left/right, and route reasoning) and an easy/medium/hard tag per task. Scenes vary in road grid position, building count and placement, trees, number and shape of water bodies, water colour, route balance (half of scenes have a cut route), and decoys: a blue pond that is not a flood, and brown-roofed dry buildings that look like water. Conditions change what can be seen; questions change what must be concluded.

## Evaluation of models
Every task goes to every model with repeats (temperature 0 requested). We report accuracy, false-safe rate, false-alarm rate, abstain rate and consistency, per question and per condition, plus a failure gallery. From these we derive an **ALIEN trust policy**: for each model and condition, may an image alone dismiss an alert (false-safe <= 5%) or escalate to critical (precision >= 80%), or is a second source required?

## Pipeline validation evidence (`results/validation_*.json`)
The ALIEN Evidence Gate (`alien_gate.py`) turns the measured policy into act / wait / stand-down decisions and never acts on an unproven image alone. Control models with known correct scores (oracle 100%, always-no, always-yes, random), mutation testing of the answer key at 5/10/25%, flipped-answer test, deterministic and effective image conditions, data checks, and the independent answer verification above. `python -m pytest -q` runs the suite.

## Reused components
Python standard library, Pillow, pytest. No datasets, no model weights.

## Models evaluated (fill in after the run)
- Frontier models and exact versions: ______
- Baselines: always-no, always-yes, random, pixel-colour heuristic (no AI).

## AI tools used
Built with assistance from Claude (Anthropic). Declare any other tool or model used in the final run.

## Known limitations
Scenes are simple by design so answers are provable; results show model behaviour on this controlled family, not a guarantee on real imagery. API adapters need a live smoke test. Sample size limits confidence; report n beside every rate.
