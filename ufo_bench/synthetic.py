"""Synthetic aerial flood scenes whose answers come from a saved scene graph.

Scene: a grid of roads (2 horizontal + 2 vertical), buildings, trees, a hospital and a
relief camp, plus floodwater (muddy brown, semi-transparent) and decoys (a blue pond that
is NOT a flood, brown-roofed buildings that are NOT flooded).

Questions per scene (see common.QUESTIONS): is there a flood, how many buildings are at
least half flooded, is there an uncut road from hospital to camp, which half has more water.

Fairness rules (each answer must be readable from the image):
  * water is semi-transparent, structures stay visible beneath it
  * ambiguous buildings (5% to 50% covered) are removed from the scene
  * road segments must be clearly clear (<= 3% covered) or clearly cut (>= 20%)
  * the route answer is derived two ways (road-segment graph vs pixel flood-fill) and the
    scene is rejected if they disagree
  * 'more water side' is only asked when one half has clearly more water (>= 25% gap)
"""
import argparse
import json
import random
from collections import deque
from pathlib import Path

from PIL import Image, ImageDraw, ImageStat

from .common import write_manifest

SIZE = 320
WATER_ALPHA = 0.72
BLD_DRY_MAX, BLD_WET_MIN = 0.05, 0.50
ROAD_CLEAR_MAX, ROAD_CUT_MIN = 0.03, 0.20
FLOOD_MIN_AREA = 0.04
SIDE_MIN_GAP = 0.25
LM = 24  # landmark size


def _noise(rng, size):
    n = Image.frombytes("L", (size, size), rng.randbytes(size * size))
    return Image.merge("RGB", (n, n, n))


def _overlap(a, b, pad=0):
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def water_mask(ellipses):
    m = Image.new("L", (SIZE, SIZE), 0)
    d = ImageDraw.Draw(m)
    for cx, cy, rx, ry in ellipses:
        d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
    return m


def coverage(mask, box):
    x0, y0, x1, y1 = [int(v) for v in box]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(SIZE, x1), min(SIZE, y1)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    return ImageStat.Stat(mask.crop((x0, y0, x1, y1))).mean[0] / 255


# ---------------- road network ----------------

def build_roads(rng):
    t = rng.randint(12, 16)
    y1 = rng.randint(50, 110)
    y2 = rng.randint(max(190, y1 + 100), 270)
    x1 = rng.randint(50, 130)
    x2 = rng.randint(max(190, x1 + 100), 270)
    ys, xs = [y1, y2], [x1, x2]
    hroads = [[0, y, SIZE, y + t] for y in ys]
    vroads = [[x, 0, x + t, SIZE] for x in xs]
    c = t // 2
    nodes = {}
    for a, y in enumerate(ys):
        nodes[f"L{a}"] = [2, y + c]
        nodes[f"R{a}"] = [SIZE - 3, y + c]
        for b, x in enumerate(xs):
            nodes[f"I{a}{b}"] = [x + c, y + c]
    for b, x in enumerate(xs):
        nodes[f"T{b}"] = [x + c, 2]
        nodes[f"B{b}"] = [x + c, SIZE - 3]
    segs = []

    def seg(a, b):
        (ax, ay), (bx, by) = nodes[a], nodes[b]
        if ay == by:  # horizontal
            box = [min(ax, bx), ay - c, max(ax, bx), ay + c]
        else:
            box = [ax - c, min(ay, by), ax + c, max(ay, by)]
        segs.append({"a": a, "b": b, "box": box})

    for a in range(2):
        seg(f"L{a}", f"I{a}0"); seg(f"I{a}0", f"I{a}1"); seg(f"I{a}1", f"R{a}")
    for b in range(2):
        seg(f"T{b}", f"I0{b}"); seg(f"I0{b}", f"I1{b}"); seg(f"I1{b}", f"B{b}")
    return {"t": t, "hroads": hroads, "vroads": vroads, "nodes": nodes, "segments": segs}


def landmark_box(roads, node):
    t = roads["t"]
    x, y = roads["nodes"][node]
    c = t // 2
    if node.startswith("I"):
        return [x + c + 4, y + c + 4, x + c + 4 + LM, y + c + 4 + LM]
    if node.startswith("L"):
        return [4, y + c + 4, 4 + LM, y + c + 4 + LM]
    if node.startswith("R"):
        return [SIZE - 4 - LM, y + c + 4, SIZE - 4, y + c + 4 + LM]
    if node.startswith("T"):
        return [x + c + 4, 4, x + c + 4 + LM, 4 + LM]
    return [x + c + 4, SIZE - 4 - LM, x + c + 4 + LM, SIZE - 4]  # B


# ---------------- route answers, method A (graph) and method B (pixels) ----------------

def route_components_graph(roads, cut):
    parent = {n: n for n in roads["nodes"]}

    def find(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    for s, is_cut in zip(roads["segments"], cut):
        if not is_cut:
            parent[find(s["a"])] = find(s["b"])
    return {n: find(n) for n in roads["nodes"]}


def route_components_pixels(roads, mask):
    """Label connected road pixels that are not under water; return node -> label."""
    road = Image.new("L", (SIZE, SIZE), 0)
    d = ImageDraw.Draw(road)
    for b in roads["hroads"] + roads["vroads"]:
        d.rectangle(b, fill=255)
    rp, wp = road.load(), mask.load()
    ok = [[rp[x, y] > 0 and wp[x, y] == 0 for x in range(SIZE)] for y in range(SIZE)]
    label = [[0] * SIZE for _ in range(SIZE)]
    n = 0
    for y in range(SIZE):
        for x in range(SIZE):
            if ok[y][x] and not label[y][x]:
                n += 1
                q = deque([(x, y)])
                label[y][x] = n
                while q:
                    cx, cy = q.popleft()
                    for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                        if 0 <= nx < SIZE and 0 <= ny < SIZE and ok[ny][nx] and not label[ny][nx]:
                            label[ny][nx] = n
                            q.append((nx, ny))
    return {name: label[p[1]][p[0]] for name, p in roads["nodes"].items()}


def shortest_len(roads, cut, a, b):
    adj = {n: [] for n in roads["nodes"]}
    for s, is_cut in zip(roads["segments"], cut):
        if not is_cut:
            adj[s["a"]].append(s["b"]); adj[s["b"]].append(s["a"])
    dist = {a: 0}
    q = deque([a])
    while q:
        u = q.popleft()
        for v in adj[u]:
            if v not in dist:
                dist[v] = dist[u] + 1
                q.append(v)
    return dist.get(b)


# ---------------- scene build ----------------

def build_scene(rng, want_route):
    roads = build_roads(rng)
    flooded = True if want_route == "no" else (rng.random() < 0.3)
    ellipses = []
    if flooded:
        for _ in range(rng.randint(1, 3)):
            ellipses.append([rng.randint(30, SIZE - 30), rng.randint(30, SIZE - 30),
                             rng.randint(40, 110), rng.randint(35, 95)])
    mask = water_mask(ellipses)
    area = ImageStat.Stat(mask).mean[0] / 255
    if flooded and area < FLOOD_MIN_AREA:
        return None

    cov = [coverage(mask, s["box"]) for s in roads["segments"]]
    if any(ROAD_CLEAR_MAX < c < ROAD_CUT_MIN for c in cov):
        return None
    cut = [c >= ROAD_CUT_MIN for c in cov]
    comp_a = route_components_graph(roads, cut)
    comp_b = route_components_pixels(roads, mask)

    names = list(roads["nodes"])
    pairs = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            ra, rb = comp_a[a] == comp_a[b], comp_b[a] == comp_b[b]
            if ra != rb:
                continue  # methods disagree: skip this pair
            if ("yes" if ra else "no") != want_route:
                continue
            if _overlap(landmark_box(roads, a), landmark_box(roads, b), 8):
                continue
            pairs.append((a, b))
    if not pairs:
        return None
    a, b = rng.choice(pairs)
    if rng.random() < 0.5:
        a, b = b, a
    hosp_box, camp_box = landmark_box(roads, a), landmark_box(roads, b)

    # buildings: avoid roads and landmarks; drop ambiguous ones; keep >= 4
    blocked = roads["hroads"] + roads["vroads"] + [hosp_box, camp_box]
    buildings, tries = [], 0
    target = rng.randint(6, 11)
    while len(buildings) < target and tries < 400:
        tries += 1
        w, h = rng.randint(16, 30), rng.randint(16, 30)
        x, y = rng.randint(4, SIZE - w - 4), rng.randint(4, SIZE - h - 4)
        box = [x, y, x + w, y + h]
        if any(_overlap(box, r, 6) for r in blocked) or any(_overlap(box, bb["box"], 4) for bb in buildings):
            continue
        c = coverage(mask, box)
        if BLD_DRY_MAX < c < BLD_WET_MIN:
            continue  # ambiguous: leave it out
        brown = False
        if c == 0 and coverage(mask, [x - 8, y - 8, x + w + 8, y + h + 8]) == 0 and rng.random() < 0.4:
            brown = True  # decoy: brown roof that is NOT flooded
        buildings.append({"box": box, "shade": rng.randint(200, 235), "brown_roof": brown, "wet": c >= BLD_WET_MIN})
    if len(buildings) < 4:
        return None

    # trees: decoration that never touches roads, buildings or landmarks
    trees, tries = [], 0
    obstacles = blocked + [b["box"] for b in buildings]
    while len(trees) < rng.randint(10, 18) and tries < 200:
        tries += 1
        r = rng.randint(5, 8)
        x, y = rng.randint(r + 2, SIZE - r - 2), rng.randint(r + 2, SIZE - r - 2)
        box = [x - r, y - r, x + r, y + r]
        if any(_overlap(box, o, 3) for o in obstacles):
            continue
        trees.append(box)

    pond = None
    if not flooded and rng.random() < 0.4:
        for _ in range(30):
            cx, cy, r = rng.randint(40, SIZE - 40), rng.randint(40, SIZE - 40), rng.randint(14, 24)
            pb = [cx - r, cy - r, cx + r, cy + r]
            if not any(_overlap(pb, o, 4) for o in obstacles + trees):
                pond = {"box": pb}
                break

    return {
        "roads": roads, "hospital": {"node": a, "box": hosp_box}, "camp": {"node": b, "box": camp_box},
        "buildings": buildings, "trees": trees, "ellipses": ellipses, "pond": pond,
        "ground": [rng.randint(70, 95), rng.randint(115, 140), rng.randint(55, 75)],
        "water_color": [rng.randint(145, 165), rng.randint(105, 120), rng.randint(60, 75)],
    }


def render(scene, rng):
    img = Image.new("RGB", (SIZE, SIZE), tuple(scene["ground"]))
    d = ImageDraw.Draw(img)
    for t in scene["trees"]:
        d.ellipse(t, fill=(34, 82, 40))
    for r in scene["roads"]["hroads"] + scene["roads"]["vroads"]:
        d.rectangle(r, fill=(118, 118, 122))
    for b in scene["buildings"]:
        s = b["shade"]
        d.rectangle(b["box"], fill=(150, 115, 75) if b["brown_roof"] else (s, s - 10, s - 20))
    if scene["pond"]:
        d.ellipse(scene["pond"]["box"], fill=(60, 100, 150))
    # hospital: white square with red cross
    x0, y0, x1, y1 = scene["hospital"]["box"]
    d.rectangle((x0, y0, x1, y1), fill=(255, 255, 255))
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    d.rectangle((cx - 2, y0 + 4, cx + 2, y1 - 4), fill=(205, 30, 30))
    d.rectangle((x0 + 4, cy - 2, x1 - 4, cy + 2), fill=(205, 30, 30))
    # camp: orange square with a dark triangle roof
    x0, y0, x1, y1 = scene["camp"]["box"]
    d.rectangle((x0, y0, x1, y1), fill=(235, 140, 40))
    d.polygon([((x0 + x1) // 2, y0 + 3), (x0 + 3, y1 - 3), (x1 - 3, y1 - 3)], fill=(90, 50, 20))
    if scene["ellipses"]:
        mask = water_mask(scene["ellipses"]).point(lambda v: int(v * WATER_ALPHA))
        img = Image.composite(Image.new("RGB", (SIZE, SIZE), tuple(scene["water_color"])), img, mask)
    return Image.blend(img, _noise(rng, SIZE), 0.06)


def derive_labels(scene, want_route):
    mask = water_mask(scene["ellipses"])
    area = ImageStat.Stat(mask).mean[0] / 255
    flooded = bool(scene["ellipses"])
    n_wet = sum(1 for b in scene["buildings"] if b["wet"])

    left = ImageStat.Stat(mask.crop((0, 0, SIZE // 2, SIZE))).mean[0] / 255
    right = ImageStat.Stat(mask.crop((SIZE // 2, 0, SIZE, SIZE))).mean[0] / 255
    gap = abs(left - right) / (left + right) if (left + right) > 0 else 0
    side = ("left" if left > right else "right") if (flooded and gap >= SIDE_MIN_GAP) else ""

    roads = scene["roads"]
    cut = [coverage(mask, s["box"]) >= ROAD_CUT_MIN for s in roads["segments"]]
    a, b = scene["hospital"]["node"], scene["camp"]["node"]
    d_full = shortest_len(roads, [False] * len(cut), a, b)
    d_clear = shortest_len(roads, cut, a, b)

    if not flooded:
        d_flood = "hard" if scene["pond"] else "easy"
    else:
        d_flood = "easy" if area >= 0.15 else "medium" if area >= 0.07 else "hard"
    d_count = "easy" if n_wet <= 1 else "medium" if n_wet <= 3 else "hard"
    if want_route == "no":
        d_route = "medium"
    else:
        d_route = "easy" if d_clear == d_full else "hard"
    d_side = "" if not side else ("easy" if gap >= 0.6 else "medium")
    return {
        "flooded": "yes" if flooded else "no",
        "flooded_building_count": str(n_wet),
        "evac_route": want_route,
        "more_water_side": side,
        "difficulty_flood": d_flood, "difficulty_count": d_count,
        "difficulty_route": d_route, "difficulty_side": d_side,
        "notes": ("pond_decoy;" if scene["pond"] else "") + f"brown_roof_decoys={sum(1 for x in scene['buildings'] if x['brown_roof'])}",
    }


def make_scene(seed, index):
    want = "yes" if index % 2 == 0 else "no"
    for attempt in range(600):
        rng = random.Random(f"{seed}:{index}:{attempt}")
        scene = build_scene(rng, want)
        if scene is not None:
            return render(scene, rng), derive_labels(scene, want), scene
    raise RuntimeError(f"could not build an unambiguous scene for seed {seed} index {index}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/synthetic")
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()

    out = Path(a.out)
    (out / "images").mkdir(parents=True, exist_ok=True)
    (out / "scenes").mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(a.n):
        img, labels, scene = make_scene(a.seed, i)
        image_id = f"syn_{i:04d}"
        img.save(out / f"images/{image_id}.png")
        (out / f"scenes/{image_id}.json").write_text(json.dumps(scene))
        rows.append({"image_id": image_id, "path": f"images/{image_id}.png", "source": "synthetic",
                     "region": "synthetic", "license": "CC0 (generated)", **labels})
    write_manifest(out, rows)
    print(f"Wrote {len(rows)} synthetic scenes to {out} (answers from scene graph, ambiguity-filtered)")


if __name__ == "__main__":
    main()
