"""Validation evidence part 2: does the scorer itself catch broken things?

Equivalent of mutation testing: we deliberately corrupt the answer key and check
that measured accuracy drops by the expected amount. We also run control models
whose correct score is known in advance, and check that perturbations are
deterministic and actually change the image.
"""
import argparse
import io
import json
import random
import sys
from pathlib import Path

from PIL import Image, ImageChops

from .common import read_jsonl
from .scoring import compute, load_tasks
from .tasks import PERTURBATIONS, apply_perturbation


def _flip(t):
    """A deliberately wrong answer for any question kind."""
    if t["kind"] == "count":
        return str(int(t["truth"]) + 1)
    if t["kind"] == "side":
        return "right" if t["truth"] == "left" else "left"
    return "no" if t["truth"] == "yes" else "yes"


def run_checks(tasks_dir, out_dir, seed=42):
    tasks_dir, out_dir = Path(tasks_dir), Path(out_dir)
    tasks = load_tasks(tasks_dir)
    raw = read_jsonl(out_dir / "raw.jsonl")
    checks = []

    def add(name, ok, detail):
        checks.append({"check": name, "passed": bool(ok), "detail": detail})

    models_present = {r["model"] for r in raw}
    scores = compute(tasks, raw)

    # 1. control models with known correct scores
    if "oracle" in scores:
        acc = scores["oracle"]["overall"]["accuracy"]
        add("control: oracle scores 100%", acc == 1.0, f"accuracy={acc}")
    if "always_no" in scores:
        fs_flood = scores["always_no"]["question:flood_present"]["false_safe_rate"]
        add("control: always_no misses every real flood", fs_flood == 1.0, f"false_safe(flood_present)={fs_flood}")
    if "always_yes" in scores:
        fa = scores["always_yes"]["question:flood_present"]["false_alarm_rate"]
        add("control: always_yes false-alarms on every dry scene", fa == 1.0, f"false_alarm(flood_present)={fa}")
    if "random" in scores:
        acc = scores["random"]["question:flood_present"]["accuracy"]
        add("control: random model scores near 50% on a yes/no question", 0.40 <= acc <= 0.60, f"accuracy={acc:.3f}")

    # 2. mutation test: corrupt the answer key at rate p; oracle accuracy must fall to ~ (1-p)
    oracle_rows = [{"task_id": tid, "model": "oracle", "rep": 0, "answer": t["truth"]} for tid, t in tasks.items()]
    for p in (0.05, 0.10, 0.25):
        rnd = random.Random(f"{seed}:{p}")
        corrupted = {tid for tid in tasks if rnd.random() < p}
        s = compute(tasks, oracle_rows, truth_fn=lambda t: _flip(t) if t["task_id"] in corrupted else t["truth"])
        acc = s["oracle"]["overall"]["accuracy"]
        expected = 1 - len(corrupted) / len(tasks)
        add(f"mutation: {int(p * 100)}% corrupted answer key is detected",
            acc < 1.0 and abs(acc - expected) < 1e-9,
            f"accuracy={acc:.4f}, expected={expected:.4f}")

    # 3. mutation of model answers: flip 10% of oracle answers
    rnd = random.Random(f"{seed}:model")
    flipped = [dict(r, answer=_flip(tasks[r["task_id"]]) if rnd.random() < 0.10 else r["answer"]) for r in oracle_rows]
    s = compute(tasks, flipped)
    acc = s["oracle"]["overall"]["accuracy"]
    add("mutation: 10% flipped model answers lower the score", 0.85 <= acc < 1.0, f"accuracy={acc:.3f}")

    # 4. perturbations are deterministic, change the image, and match what is stored
    image_ids = sorted({t["image_id"] for t in tasks.values()})
    sample = random.Random(seed).sample(image_ids, min(5, len(image_ids)))
    det_ok, change_ok, detail_bad = True, True, []
    for iid in sample:
        clean = Image.open(tasks_dir / f"images/{iid}__clean.png").convert("RGB")
        for pert in PERTURBATIONS:
            a = apply_perturbation(clean, pert)
            b = apply_perturbation(clean, pert)
            stored = Image.open(tasks_dir / f"images/{iid}__{pert}.png").convert("RGB")
            if ImageChops.difference(a, b).getbbox() is not None or ImageChops.difference(a, stored).getbbox() is not None:
                det_ok = False
                detail_bad.append(f"{iid}/{pert} not reproducible")
            if pert != "clean" and ImageChops.difference(a, clean).getbbox() is None:
                change_ok = False
                detail_bad.append(f"{iid}/{pert} did not change the image")
    add("perturbations are deterministic and match stored task images", det_ok, "; ".join(detail_bad) or f"{len(sample)} images x {len(PERTURBATIONS)} conditions")
    add("every non-clean perturbation actually changes the image", change_ok, "; ".join(detail_bad) or "ok")

    # 5. answer-key coverage: each image yields tasks in every condition
    per_img = {}
    for t in tasks.values():
        per_img.setdefault(t["image_id"], set()).add(t["perturbation"])
    full = all(s == set(PERTURBATIONS) for s in per_img.values())
    add("every image appears in all conditions", full, f"{len(per_img)} images")

    report = {"models_present": sorted(models_present), "checks": checks,
              "all_passed": all(c["passed"] for c in checks)}
    (out_dir / "validation_scoring.json").write_text(json.dumps(report, indent=2))
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--out", default="results")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    rep = run_checks(a.tasks, a.out, a.seed)
    for c in rep["checks"]:
        print(("  PASS " if c["passed"] else "  FAIL ") + c["check"] + f"  [{c['detail']}]")
    if not rep["all_passed"]:
        sys.exit(1)
    print("[validation] all checks passed")


if __name__ == "__main__":
    main()
