"""Validation evidence part 1: is the labelled image set sound?"""
import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from PIL import Image

from .common import MANIFEST_COLUMNS, QUESTIONS, read_manifest


def validate(data_dir):
    data_dir = Path(data_dir)
    rows = read_manifest(data_dir)
    problems, warnings = [], []
    if not rows:
        problems.append("manifest.csv has no rows")
    ids, hashes = Counter(), {}
    for r in rows:
        ids[r["image_id"]] += 1
        for col in MANIFEST_COLUMNS:
            if col not in r:
                problems.append(f"{r.get('image_id')}: missing column {col}")
        p = data_dir / r["path"]
        if not p.exists():
            problems.append(f"{r['image_id']}: file not found {r['path']}")
            continue
        try:
            with Image.open(p) as im:
                im.verify()
        except Exception as e:  # noqa: BLE001
            problems.append(f"{r['image_id']}: unreadable image ({e})")
            continue
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        if h in hashes:
            warnings.append(f"{r['image_id']}: duplicate of {hashes[h]}")
        hashes[h] = r["image_id"]
        for q in QUESTIONS.values():
            v = r.get(q["column"], "")
            ok = (v == "" or (q["kind"] == "yesno" and v in ("yes", "no")) or
                  (q["kind"] == "count" and v.isdigit()) or (q["kind"] == "side" and v in ("left", "right")))
            if not ok:
                problems.append(f"{r['image_id']}: bad value '{v}' in {q['column']}")
        # internal consistency: no flood -> nothing flooded, no 'more water' side, evacuation route clear
        if r.get("flooded") == "no" and (r.get("flooded_building_count") not in ("", "0")
                                         or r.get("more_water_side") or r.get("evac_route") == "no"):
            problems.append(f"{r['image_id']}: flooded=no but buildings/side/route say otherwise")
    for i, c in ids.items():
        if c > 1:
            problems.append(f"duplicate image_id {i}")

    balance = {}
    for q, spec in QUESTIONS.items():
        vals = Counter(r.get(spec["column"], "") for r in rows if r.get(spec["column"], "") != "")
        balance[q] = dict(vals)
        n = sum(vals.values())
        if n and spec["kind"] == "yesno" and min(vals.get("yes", 0), vals.get("no", 0)) / n < 0.15:
            warnings.append(f"{q}: class balance is skewed {dict(vals)}")
    sources = dict(Counter(r["source"] for r in rows))
    if set(sources) == {"synthetic"}:
        warnings.append("Synthetic data (expected for Track 2); findings need frontier models run on it")
    return {"n_images": len(rows), "sources": sources, "class_balance": balance,
            "problems": problems, "warnings": warnings}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default="results")
    a = ap.parse_args()
    res = validate(a.data)
    Path(a.out).mkdir(parents=True, exist_ok=True)
    Path(a.out, "validation_data.json").write_text(json.dumps(res, indent=2))
    print(f"[data check] {res['n_images']} images, sources={res['sources']}")
    for w in res["warnings"]:
        print("  warning:", w)
    if res["problems"]:
        for p in res["problems"]:
            print("  PROBLEM:", p)
        sys.exit(1)
    print("[data check] OK")


if __name__ == "__main__":
    main()
