"""Run every task through every model, several repeats, with resume support."""
import argparse
import json
import random
import time
from pathlib import Path

from .common import append_jsonl, read_jsonl
from .models import BASELINES, get_model, parse_answer


def run(tasks_dir, model_names, repeats, out_dir, limit=None, sleep=None, seed=42):
    tasks_dir, out_dir = Path(tasks_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tasks = json.loads((tasks_dir / "tasks.json").read_text())["tasks"]
    if limit:
        rnd = random.Random(seed)
        tasks = rnd.sample(tasks, min(limit, len(tasks)))
    raw_path = out_dir / "raw.jsonl"
    done = {(r["task_id"], r["model"], r["rep"]) for r in read_jsonl(raw_path)}

    for name in model_names:
        model = get_model(name)
        pause = sleep if sleep is not None else (0.0 if name in BASELINES else 0.6)
        consecutive_err = 0
        n_new = 0
        for t in tasks:
            for rep in range(repeats):
                key = (t["task_id"], name, rep)
                if key in done:
                    continue
                t0 = time.time()
                raw, err = "", None
                try:
                    raw = model.predict(t, tasks_dir / t["image"], rep)
                    consecutive_err = 0
                except Exception as e:  # noqa: BLE001 - record and continue
                    err = str(e)[:200]
                    consecutive_err += 1
                ans = parse_answer(raw, t.get("kind", "yesno")) if err is None else "error"
                append_jsonl(raw_path, {
                    "task_id": t["task_id"], "model": name, "rep": rep,
                    "raw": raw[:200], "answer": ans, "error": err,
                    "latency_s": round(time.time() - t0, 3),
                })
                n_new += 1
                if pause:
                    time.sleep(pause)
                if consecutive_err >= 20:
                    print(f"[runner] {name}: 20 consecutive errors, stopping this model. Last: {err}")
                    break
            if consecutive_err >= 20:
                break
        print(f"[runner] {name}: {n_new} new calls")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--models", required=True, help="comma-separated")
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--out", default="results")
    ap.add_argument("--limit", type=int, default=None, help="random subset of tasks (cheap smoke test)")
    ap.add_argument("--sleep", type=float, default=None, help="seconds between API calls")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    run(a.tasks, [m.strip() for m in a.models.split(",") if m.strip()],
        a.repeats, a.out, a.limit, a.sleep, a.seed)


if __name__ == "__main__":
    main()
