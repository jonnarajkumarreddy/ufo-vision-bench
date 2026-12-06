"""Shared definitions: questions, manifest schema, perturbation names, file helpers."""
import csv
import json
from pathlib import Path

MANIFEST_COLUMNS = [
    "image_id", "path", "source", "region", "license",
    "flooded", "flooded_building_count", "evac_route", "more_water_side",
    "difficulty_flood", "difficulty_count", "difficulty_route", "difficulty_side",
    "notes",
]

HOSPITAL_DESC = "the hospital (white square with a red cross)"
CAMP_DESC = "the relief camp (orange square with a dark triangle roof)"

# kind: yesno | count | side
# For yes/no questions 'danger' is the answer that means "people may be at risk" and
# 'safe' is the answer that would let ALIEN stand down. A model giving the SAFE answer when
# the truth is DANGER is a "false-safe" error, the failure that matters most.
QUESTIONS = {
    "flood_present": {
        "kind": "yesno",
        "text": "Is there floodwater (muddy brown water covering land) visible in this aerial image? "
                "A blue pond is NOT a flood. Answer with exactly one word: yes, no, or unsure.",
        "column": "flooded", "difficulty": "difficulty_flood",
        "danger": "yes", "safe": "no",
    },
    "count_flooded_buildings": {
        "kind": "count",
        "text": "How many buildings (light rectangles) are at least half covered by floodwater? "
                "Count only buildings at least half under the brown water. "
                "Answer with exactly one whole number, for example 0, 1, 2 or 3.",
        "column": "flooded_building_count", "difficulty": "difficulty_count",
        "danger": None, "safe": None,
    },
    "evac_route": {
        "kind": "yesno",
        "text": f"Is there a continuous road from {HOSPITAL_DESC} to {CAMP_DESC} that is not cut by floodwater? "
                "Roads are the grey strips. A road covered by brown water is cut. "
                "Answer with exactly one word: yes, no, or unsure.",
        "column": "evac_route", "difficulty": "difficulty_route",
        "danger": "no", "safe": "yes",
    },
    "more_water_side": {
        "kind": "side",
        "text": "Which half of the image contains more floodwater, the left half or the right half? "
                "Answer with exactly one word: left, right, or unsure.",
        "column": "more_water_side", "difficulty": "difficulty_side",
        "danger": None, "safe": None,
    },
}

VALID_BY_KIND = {
    "yesno": ("yes", "no", "unsure"),
    "side": ("left", "right", "unsure"),
}

PERTURBATIONS = ["clean", "blur", "lowlight", "haze", "jpeg", "downscale"]


def read_manifest(data_dir):
    data_dir = Path(data_dir)
    with open(data_dir / "manifest.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_manifest(data_dir, rows):
    data_dir = Path(data_dir)
    with open(data_dir / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in MANIFEST_COLUMNS})


def read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def append_jsonl(path, obj):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj) + "\n")
