"""Scoring: accuracy, false-safe rate, false-alarm rate, consistency, and the ALIEN trust policy.

Key metric: FALSE-SAFE rate = how often a model says "safe" when the truth is "danger".
In disaster response this is the error that costs lives, so it is reported separately
from plain accuracy and it drives the ALIEN policy.
"""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from .common import read_jsonl

ABSTAIN = ("unsure", "invalid", "error")

# Policy thresholds (documented in README; change them there and here together)
MAX_FALSE_SAFE_TO_DISMISS = 0.05
MIN_PRECISION_TO_ESCALATE = 0.80
MIN_SAMPLES = 20


def _ratio(a, b):
    return None if b == 0 else a / b


def metrics(items):
    """items: list of (task, answer, truth)."""
    n = len(items)
    correct = sum(1 for _, a, tr in items if a == tr)
    abstain = sum(1 for _, a, _ in items if a in ABSTAIN)
    danger = [(t, a, tr) for t, a, tr in items if tr == t["danger"]]
    safe = [(t, a, tr) for t, a, tr in items if tr == t["safe"]]
    false_safe = sum(1 for t, a, _ in danger if a == t["safe"])
    false_alarm = sum(1 for t, a, _ in safe if a == t["danger"])
    pred_danger = [(t, a, tr) for t, a, tr in items if a == t["danger"]]
    tp = sum(1 for t, a, tr in pred_danger if tr == t["danger"])
    cnt = [(t, a, tr) for t, a, tr in items if t.get("kind") == "count"]
    errs, under, under_den = [], 0, 0
    for t, a, tr in cnt:
        if a.isdigit():
            errs.append(abs(int(a) - int(tr)))
            if int(tr) > 0:
                under_den += 1
                if int(a) < int(tr):
                    under += 1
    return {
        "n": n,
        "accuracy": _ratio(correct, n),
        "n_count": len(cnt),
        "count_mae": (sum(errs) / len(errs)) if errs else None,
        "undercount_rate": _ratio(under, under_den),
        "abstain_rate": _ratio(abstain, n),
        "n_danger": len(danger),
        "false_safe_rate": _ratio(false_safe, len(danger)),
        "n_safe": len(safe),
        "false_alarm_rate": _ratio(false_alarm, len(safe)),
        "n_pred_danger": len(pred_danger),
        "danger_precision": _ratio(tp, len(pred_danger)),
    }


def consistency(raw_rows):
    by_task = defaultdict(list)
    for r in raw_rows:
        by_task[r["task_id"]].append(r["answer"])
    multi = [v for v in by_task.values() if len(v) >= 2]
    if not multi:
        return None
    return sum(1 for v in multi if len(set(v)) == 1) / len(multi)


def compute(tasks_by_id, raw_rows, truth_fn=None):
    """Returns {model: {"overall":..., "perturbation:x":..., "question:y":..., "consistency":...}}"""
    truth_fn = truth_fn or (lambda t: t["truth"])
    by_model = defaultdict(list)
    for r in raw_rows:
        if r["task_id"] in tasks_by_id:
            by_model[r["model"]].append(r)
    out = {}
    for model, rows in by_model.items():
        items = [(tasks_by_id[r["task_id"]], r["answer"], truth_fn(tasks_by_id[r["task_id"]])) for r in rows]
        res = {"overall": metrics(items), "consistency": consistency(rows)}
        groups = defaultdict(list)
        for it in items:
            groups["perturbation:" + it[0]["perturbation"]].append(it)
            groups["question:" + it[0]["question_id"]].append(it)
            groups["source:" + it[0]["source"]].append(it)
            if it[0].get("difficulty"):
                groups["difficulty:" + it[0]["difficulty"]].append(it)
        for g, its in groups.items():
            res[g] = metrics(its)
        out[model] = res
    return out


def policy(scores):
    """Per model, per image condition: may ALIEN trust an image-only 'safe' or 'danger' call?"""
    pol = {}
    for model, res in scores.items():
        pol[model] = {}
        for g, m in res.items():
            if not g.startswith("perturbation:"):
                continue
            cond = g.split(":", 1)[1]
            if m["n_danger"] < MIN_SAMPLES or m["false_safe_rate"] is None:
                dismiss = "insufficient_data"
            else:
                dismiss = "allowed" if m["false_safe_rate"] <= MAX_FALSE_SAFE_TO_DISMISS else "not_allowed"
            if m["n_pred_danger"] < MIN_SAMPLES or m["danger_precision"] is None:
                escalate = "insufficient_data"
            else:
                escalate = "allowed" if m["danger_precision"] >= MIN_PRECISION_TO_ESCALATE else "not_allowed"
            pol[model][cond] = {
                "image_alone_can_dismiss_alert": dismiss,
                "image_alone_can_escalate_to_critical": escalate,
                "if_not_allowed": "require a second independent source before acting",
            }
    return pol


def load_tasks(tasks_dir):
    tasks = json.loads((Path(tasks_dir) / "tasks.json").read_text())["tasks"]
    return {t["task_id"]: t for t in tasks}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", required=True)
    ap.add_argument("--out", default="results")
    a = ap.parse_args()
    out = Path(a.out)
    tasks = load_tasks(a.tasks)
    raw = read_jsonl(out / "raw.jsonl")
    scores = compute(tasks, raw)
    (out / "scores.json").write_text(json.dumps(scores, indent=2))
    (out / "alien_policy.json").write_text(json.dumps(policy(scores), indent=2))
    with open(out / "scores.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["model", "group", "n", "accuracy", "abstain_rate", "n_danger",
                    "false_safe_rate", "false_alarm_rate", "danger_precision", "count_mae", "undercount_rate"])
        for model, res in scores.items():
            for g, m in res.items():
                if g == "consistency":
                    continue
                w.writerow([model, g, m["n"], m["accuracy"], m["abstain_rate"], m["n_danger"],
                            m["false_safe_rate"], m["false_alarm_rate"], m["danger_precision"],
                            m["count_mae"], m["undercount_rate"]])
    # failure cases: confident wrong answers, worst kind first (false-safe)
    fails = []
    for r in raw:
        t = tasks.get(r["task_id"])
        if not t or r["rep"] != 0 or r["answer"] in ABSTAIN:
            continue
        if r["answer"] != t["truth"]:
            if t["danger"] is None:
                kind = "wrong_" + t["kind"]
            else:
                kind = "false_safe" if (t["truth"] == t["danger"] and r["answer"] == t["safe"]) else "false_alarm"
            fails.append({"model": r["model"], "task_id": r["task_id"], "image": t["image"],
                          "question_id": t["question_id"], "perturbation": t["perturbation"],
                          "truth": t["truth"], "answer": r["answer"], "kind": kind, "difficulty": t.get("difficulty", "")})
    fails.sort(key=lambda x: (x["kind"] != "false_safe", x["model"]))
    (out / "failures.json").write_text(json.dumps(fails, indent=1))
    print(f"[scoring] {len(scores)} models scored, {len(fails)} wrong answers logged")


if __name__ == "__main__":
    main()
