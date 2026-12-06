"""Task factory: every labelled image becomes many tasks (3 questions x 6 conditions).

Perturbations are deterministic (fixed parameters, no randomness) so any judge
re-running the pipeline gets byte-identical task images.
"""
import argparse
import io
import json
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter

from .common import PERTURBATIONS, QUESTIONS, read_manifest


def apply_perturbation(img, name):
    img = img.convert("RGB")
    if name == "clean":
        return img
    if name == "blur":
        return img.filter(ImageFilter.GaussianBlur(radius=4))
    if name == "lowlight":
        return ImageEnhance.Brightness(img).enhance(0.35)
    if name == "haze":
        grey = Image.new("RGB", img.size, (190, 190, 195))
        return Image.blend(img, grey, 0.5)
    if name == "jpeg":
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=12)
        buf.seek(0)
        return Image.open(buf).convert("RGB")
    if name == "downscale":
        w, h = img.size
        small = img.resize((max(8, w // 6), max(8, h // 6)), Image.BILINEAR)
        return small.resize((w, h), Image.BILINEAR)
    raise ValueError(f"unknown perturbation {name}")


def build_tasks(data_dir, out_dir, seed=42):
    data_dir, out_dir = Path(data_dir), Path(out_dir)
    (out_dir / "images").mkdir(parents=True, exist_ok=True)
    rows = read_manifest(data_dir)
    tasks = []
    for r in rows:
        with Image.open(data_dir / r["path"]) as im:
            base = im.convert("RGB")
        for pert in PERTURBATIONS:
            rel = f"images/{r['image_id']}__{pert}.png"
            apply_perturbation(base, pert).save(out_dir / rel)
            for qid, spec in QUESTIONS.items():
                truth = r.get(spec["column"], "")
                if truth == "":
                    continue
                tasks.append({
                    "task_id": f"{r['image_id']}|{qid}|{pert}",
                    "image_id": r["image_id"],
                    "question_id": qid,
                    "question": spec["text"],
                    "perturbation": pert,
                    "image": rel,
                    "kind": spec["kind"],
                    "difficulty": r.get(spec["difficulty"], "") or "",
                    "truth": truth,
                    "danger": spec["danger"],
                    "safe": spec["safe"],
                    "source": r["source"],
                    "region": r["region"],
                })
    (out_dir / "tasks.json").write_text(json.dumps({"seed": seed, "tasks": tasks}, indent=1))
    return tasks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    t = build_tasks(a.data, a.out, a.seed)
    print(f"[tasks] {len(t)} tasks written to {a.out}")


if __name__ == "__main__":
    main()
