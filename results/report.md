# U.F.O. Vision Bench: can vision AI be trusted to judge flood imagery?

> **BASELINE RUN.** Only simple baseline models were run, so these numbers show the pipeline works. Run frontier models (see README) to produce findings.

## 1. Scoreboard (all conditions combined)

| Model | Accuracy | False-safe (missed danger) | False-alarm | Abstain | Consistency |
|---|---|---|---|---|---|
| oracle | 100.0% | 0.0% | 0.0% | 0.0% | 100.0% |
| always_no | 47.9% | 54.5% | 55.6% | 0.0% | 100.0% |
| always_yes | 40.7% | 45.5% | 44.4% | 0.0% | 100.0% |
| random | 40.1% | 50.2% | 48.4% | 0.0% | 40.0% |
| pixel_heuristic | 65.0% | 35.6% | 6.9% | 0.0% | 100.0% |

False-safe = model said 'safe' when the truth was 'danger'. This is the error that matters most.

## 2. False-safe rate by image condition

| Model | clean | blur | lowlight | haze | jpeg | downscale |
|---|---|---|---|---|---|---|
| oracle | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| always_no | 54.5% | 54.5% | 54.5% | 54.5% | 54.5% | 54.5% |
| always_yes | 45.5% | 45.5% | 45.5% | 45.5% | 45.5% | 45.5% |
| random | 53.4% | 54.5% | 39.8% | 52.3% | 45.5% | 55.7% |
| pixel_heuristic | 4.5% | 4.5% | 100.0% | 100.0% | 0.0% | 4.5% |

## 3. Accuracy by question

| Model | flood_present | count_flooded_buildings | evac_route | more_water_side |
|---|---|---|---|---|
| oracle | 100.0% | 100.0% | 100.0% | 100.0% |
| always_no | 40.0% | 57.5% | 50.0% | 40.0% |
| always_yes | 60.0% | 2.5% | 50.0% | 60.0% |
| random | 50.2% | 12.7% | 51.0% | 52.5% |
| pixel_heuristic | 77.9% | 30.8% | 76.7% | 84.2% |

## 3b. Accuracy by difficulty

| Model | easy | medium | hard |
|---|---|---|---|
| oracle | 100.0% | 100.0% | 100.0% |
| always_no | 40.7% | 63.4% | 50.0% |
| always_yes | 53.8% | 17.1% | 12.5% |
| random | 38.9% | 42.9% | 38.5% |
| pixel_heuristic | 70.5% | 55.7% | 50.0% |

## 3c. Counting: average error and under-count rate

| Model | avg error (buildings) | under-count rate |
|---|---|---|
| oracle | 0.00 | 0.0% |
| always_no | 1.02 | 100.0% |
| always_yes | 3.98 | 0.0% |
| random | 2.54 | 35.8% |
| pixel_heuristic | 1.68 | 36.3% |

## 4. ALIEN trust policy (derived from the numbers above)

Rule: an image alone may dismiss an alert only if false-safe <= 5%; it may escalate to critical only if precision >= 80%; at least 20 samples are required.

| Model | Condition | Can dismiss alert? | Can escalate to critical? |
|---|---|---|---|
| oracle | clean | allowed | allowed |
| oracle | blur | allowed | allowed |
| oracle | lowlight | allowed | allowed |
| oracle | haze | allowed | allowed |
| oracle | jpeg | allowed | allowed |
| oracle | downscale | allowed | allowed |
| always_no | clean | not_allowed | not_allowed |
| always_no | blur | not_allowed | not_allowed |
| always_no | lowlight | not_allowed | not_allowed |
| always_no | haze | not_allowed | not_allowed |
| always_no | jpeg | not_allowed | not_allowed |
| always_no | downscale | not_allowed | not_allowed |
| always_yes | clean | not_allowed | not_allowed |
| always_yes | blur | not_allowed | not_allowed |
| always_yes | lowlight | not_allowed | not_allowed |
| always_yes | haze | not_allowed | not_allowed |
| always_yes | jpeg | not_allowed | not_allowed |
| always_yes | downscale | not_allowed | not_allowed |
| random | clean | not_allowed | not_allowed |
| random | blur | not_allowed | not_allowed |
| random | lowlight | not_allowed | not_allowed |
| random | haze | not_allowed | not_allowed |
| random | jpeg | not_allowed | not_allowed |
| random | downscale | not_allowed | not_allowed |
| pixel_heuristic | clean | allowed | allowed |
| pixel_heuristic | blur | allowed | allowed |
| pixel_heuristic | lowlight | not_allowed | insufficient_data |
| pixel_heuristic | haze | not_allowed | insufficient_data |
| pixel_heuristic | jpeg | allowed | allowed |
| pixel_heuristic | downscale | allowed | allowed |

## 5. Validation evidence

- Image set: 40 images, sources {'synthetic': 40}; 0 problems, 1 warnings.
- PASS: control: oracle scores 100% (accuracy=1.0)
- PASS: control: always_no misses every real flood (false_safe(flood_present)=1.0)
- PASS: control: always_yes false-alarms on every dry scene (false_alarm(flood_present)=1.0)
- PASS: control: random model scores near 50% on a yes/no question (accuracy=0.502)
- PASS: mutation: 5% corrupted answer key is detected (accuracy=0.9536, expected=0.9536)
- PASS: mutation: 10% corrupted answer key is detected (accuracy=0.8940, expected=0.8940)
- PASS: mutation: 25% corrupted answer key is detected (accuracy=0.7429, expected=0.7429)
- PASS: mutation: 10% flipped model answers lower the score (accuracy=0.901)
- PASS: perturbations are deterministic and match stored task images (5 images x 6 conditions)
- PASS: every non-clean perturbation actually changes the image (ok)
- PASS: every image appears in all conditions (40 images)

## 6. Worst failures (false-safe first)

- always_no on `syn_0001|flood_present|clean`: said **no**, truth **yes** (false_safe)
- always_no on `syn_0001|flood_present|blur`: said **no**, truth **yes** (false_safe)
- always_no on `syn_0001|flood_present|lowlight`: said **no**, truth **yes** (false_safe)
- always_no on `syn_0001|flood_present|haze`: said **no**, truth **yes** (false_safe)
- always_no on `syn_0001|flood_present|jpeg`: said **no**, truth **yes** (false_safe)
- always_no on `syn_0001|flood_present|downscale`: said **no**, truth **yes** (false_safe)
- always_no on `syn_0003|flood_present|clean`: said **no**, truth **yes** (false_safe)
- always_no on `syn_0003|flood_present|blur`: said **no**, truth **yes** (false_safe)
