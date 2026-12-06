"""Turn a folder of real images into a manifest.csv.

Layout (simplest): one subfolder per label for the flood question
    my_real_images/flooded/*.jpg
    my_real_images/not_flooded/*.jpg
Optional second question labels go in labels.csv (image filename, buildings_affected, road_passable).

    python -m ufo_bench.import_folder --src my_real_images --out data/real \
        --source "FloodNet" --region "global" --license "see dataset licence"

Telangana/AP images: put them in the same folders, use --region per run, or edit manifest.csv
and fill the 'source' column with the exact URL/official site for each image.
"""
import argparse
import csv
import shutil
from pathlib import Path

from .common import write_manifest

EXTS = {".jpg", ".jpeg", ".png"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", default="data/real")
    ap.add_argument("--source", required=True, help="dataset name or URL; judges check provenance")
    ap.add_argument("--region", default="unknown")
    ap.add_argument("--license", default="unknown")
    ap.add_argument("--prefix", default="img")
    a = ap.parse_args()

    src, out = Path(a.src), Path(a.out)
    (out / "images").mkdir(parents=True, exist_ok=True)
    extra = {}
    lab = src / "labels.csv"
    if lab.exists():
        with open(lab, newline="") as f:
            for r in csv.DictReader(f):
                extra[r["filename"]] = r
    rows, i = [], 0
    for label_dir, flooded in (("flooded", "yes"), ("not_flooded", "no")):
        d = src / label_dir
        if not d.exists():
            continue
        for p in sorted(d.iterdir()):
            if p.suffix.lower() not in EXTS:
                continue
            image_id = f"{a.prefix}_{i:04d}"
            rel = f"images/{image_id}{p.suffix.lower()}"
            shutil.copy(p, out / rel)
            e = extra.get(p.name, {})
            rows.append({"image_id": image_id, "path": rel, "source": a.source, "region": a.region,
                         "license": a.license, "flooded": flooded,
                         "buildings_affected": e.get("buildings_affected", ""),
                         "road_passable": e.get("road_passable", ""), "notes": p.name})
            i += 1
    write_manifest(out, rows)
    print(f"Wrote {len(rows)} rows to {out}/manifest.csv. Review it, then: DATA={out} bash run_all.sh")


if __name__ == "__main__":
    main()
