"""Independent verification of every reference answer (no model involved).

The generator derives answers from rasterised masks and a road-segment graph. This file
re-derives them a different way, from the saved scene graph only:
  * water is tested per pixel with the ellipse equation (not a drawn mask)
  * the hospital-to-camp route is decided by flood-filling ROAD PIXELS that are not under
    water (not by a graph of road segments)
  * building counts and the left/right water comparison are recomputed by sampling
and then checks the final image itself, so each answer can be read from the pixels:
  * every building, the hospital and the camp contrast with their surroundings
  * flooded scenes really show brown water over open ground
  * ambiguity margins hold (no building 5-50% covered, no half-cut road segment)
A disagreement on ANY image fails the run.
"""
import argparse
import json
import sys
from collections import deque
from pathlib import Path

from PIL import Image

from .common import read_manifest
from .synthetic import (BLD_DRY_MAX, BLD_WET_MIN, ROAD_CLEAR_MAX, ROAD_CUT_MIN,
                        SIDE_MIN_GAP, SIZE)

MIN_CONTRAST = 30


def _in(x, y, e):
    cx, cy, rx, ry = e
    return ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0


def _box_cov(box, water):
    x0, y0, x1, y1 = [int(v) for v in box]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(SIZE, x1), min(SIZE, y1)
    tot = hit = 0
    for y in range(y0, y1):
        row = water[y]
        for x in range(x0, x1):
            tot += 1
            hit += row[x]
    return hit / tot if tot else 0.0


def _water_grid(ellipses):
    return [[1 if any(_in(x + 0.5, y + 0.5, e) for e in ellipses) else 0 for x in range(SIZE)] for y in range(SIZE)]


def _route_labels(roads, water):
    road = [[0] * SIZE for _ in range(SIZE)]
    for x0, y0, x1, y1 in roads["hroads"] + roads["vroads"]:
        for y in range(max(0, y0), min(SIZE, y1)):
            for x in range(max(0, x0), min(SIZE, x1)):
                road[y][x] = 1
    label = [[0] * SIZE for _ in range(SIZE)]
    n = 0
    for y in range(SIZE):
        for x in range(SIZE):
            if road[y][x] and not water[y][x] and not label[y][x]:
                n += 1
                label[y][x] = n
                q = deque([(x, y)])
                while q:
                    cx, cy = q.popleft()
                    for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                        if 0 <= nx < SIZE and 0 <= ny < SIZE and road[ny][nx] and not water[ny][nx] and not label[ny][nx]:
                            label[ny][nx] = n
                            q.append((nx, ny))
    return label


def _mean_rgb(img, box):
    x0, y0, x1, y1 = [int(v) for v in box]
    px = [img.getpixel((x, y)) for y in range(max(0, y0), min(SIZE, y1)) for x in range(max(0, x0), min(SIZE, x1))]
    n = max(1, len(px))
    return tuple(sum(p[i] for p in px) / n for i in range(3))


def _ring_rgb(img, box, pad=5):
    x0, y0, x1, y1 = [int(v) for v in box]
    px = []
    for y in range(max(0, y0 - pad), min(SIZE, y1 + pad)):
        for x in range(max(0, x0 - pad), min(SIZE, x1 + pad)):
            if not (x0 <= x < x1 and y0 <= y < y1):
                px.append(img.getpixel((x, y)))
    n = max(1, len(px))
    return tuple(sum(p[i] for p in px) / n for i in range(3))


def _contrast(a, b):
    return sum(abs(a[i] - b[i]) for i in range(3))


def verify(data_dir):
    data_dir = Path(data_dir)
    rows = read_manifest(data_dir)
    problems, stats = [], {"images": 0, "min_contrast": 1e9, "flood": 0, "count": 0, "route": 0, "side": 0}
    for r in rows:
        sp = data_dir / "scenes" / f"{r['image_id']}.json"
        if not sp.exists():
            continue
        stats["images"] += 1
        iid = r["image_id"]
        sc = json.loads(sp.read_text())
        ell = sc["ellipses"]
        water = _water_grid(ell)
        img = Image.open(data_dir / r["path"]).convert("RGB")

        # 1. flood present
        if r["flooded"] != ("yes" if ell else "no"):
            problems.append(f"{iid}: flooded manifest={r['flooded']} but scene has {len(ell)} water bodies")
        else:
            stats["flood"] += 1

        # 2. building count + margins
        n_wet = 0
        for b in sc["buildings"]:
            c = _box_cov(b["box"], water)
            if BLD_DRY_MAX < c < BLD_WET_MIN:
                problems.append(f"{iid}: ambiguous building {b['box']} coverage {c:.2f}")
            if c >= BLD_WET_MIN:
                n_wet += 1
            if b["brown_roof"]:
                x0, y0, x1, y1 = b["box"]
                if _box_cov([x0 - 8, y0 - 8, x1 + 8, y1 + 8], water) > 0:
                    problems.append(f"{iid}: brown-roof decoy touches water")
            ct = _contrast(_mean_rgb(img, b["box"]), _ring_rgb(img, b["box"]))
            stats["min_contrast"] = min(stats["min_contrast"], ct)
            if ct < MIN_CONTRAST:
                problems.append(f"{iid}: building {b['box']} not visible enough (contrast {ct:.0f})")
        if str(n_wet) != r["flooded_building_count"]:
            problems.append(f"{iid}: flooded buildings manifest={r['flooded_building_count']} but method B counts {n_wet}")
        else:
            stats["count"] += 1

        # 3. evacuation route by pixel flood-fill, plus segment margins
        for s in sc["roads"]["segments"]:
            c = _box_cov(s["box"], water)
            if ROAD_CLEAR_MAX < c < ROAD_CUT_MIN:
                problems.append(f"{iid}: ambiguous road segment {s['a']}-{s['b']} coverage {c:.2f}")
        label = _route_labels(sc["roads"], water)
        na, nb = sc["roads"]["nodes"][sc["hospital"]["node"]], sc["roads"]["nodes"][sc["camp"]["node"]]
        la, lb = label[na[1]][na[0]], label[nb[1]][nb[0]]
        route = "yes" if (la != 0 and la == lb) else "no"
        if route != r["evac_route"]:
            problems.append(f"{iid}: evac_route manifest={r['evac_route']} but pixel flood-fill says {route}")
        else:
            stats["route"] += 1

        # 4. more water side
        left = sum(sum(water[y][: SIZE // 2]) for y in range(SIZE))
        right = sum(sum(water[y][SIZE // 2:]) for y in range(SIZE))
        gap = abs(left - right) / (left + right) if (left + right) else 0
        side = ("left" if left > right else "right") if (ell and gap >= SIDE_MIN_GAP) else ""
        if side != r["more_water_side"]:
            problems.append(f"{iid}: more_water_side manifest='{r['more_water_side']}' but method B says '{side}' (gap {gap:.2f})")
        else:
            stats["side"] += 1

        # 5. landmarks visible
        for name in ("hospital", "camp"):
            ct = _contrast(_mean_rgb(img, sc[name]["box"]), _ring_rgb(img, sc[name]["box"]))
            stats["min_contrast"] = min(stats["min_contrast"], ct)
            if ct < MIN_CONTRAST:
                problems.append(f"{iid}: {name} not visible enough (contrast {ct:.0f})")

        # 6. flooded scenes really show brown water over open ground
        if ell:
            occupied = (sc["roads"]["hroads"] + sc["roads"]["vroads"] + [b["box"] for b in sc["buildings"]]
                        + [sc["hospital"]["box"], sc["camp"]["box"]] + sc["trees"])
            vals = []
            for y in range(0, SIZE, 3):
                for x in range(0, SIZE, 3):
                    if water[y][x] and not any(b[0] <= x < b[2] and b[1] <= y < b[3] for b in occupied):
                        p = img.getpixel((x, y))
                        vals.append(p[0] - p[2])
            if vals and sum(vals) / len(vals) < 25:
                problems.append(f"{iid}: water over open ground is not visibly brown")
    if stats["images"] == 0:
        stats["min_contrast"] = None
    else:
        stats["min_contrast"] = round(stats["min_contrast"], 1)
    return {"stats": stats, "problems": problems}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default="results")
    a = ap.parse_args()
    res = verify(a.data)
    st = res["stats"]
    Path(a.out).mkdir(parents=True, exist_ok=True)
    checks = [{
        "check": "all 4 reference answers re-derived independently (pixel flood-fill, ellipse equation) and readable from the pixels",
        "passed": not res["problems"] and st["images"] > 0,
        "detail": (f"{st['images']} scenes: flood {st['flood']}, count {st['count']}, route {st['route']}, "
                   f"side {st['side']} agree; min contrast {st['min_contrast']}; {len(res['problems'])} problems"),
    }]
    Path(a.out, "validation_answers.json").write_text(json.dumps({"checks": checks, **res}, indent=2))
    print(("PASS " if checks[0]["passed"] else "FAIL ") + checks[0]["check"] + f"\n      [{checks[0]['detail']}]")
    for p in res["problems"][:15]:
        print("  PROBLEM:", p)
    if not checks[0]["passed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
