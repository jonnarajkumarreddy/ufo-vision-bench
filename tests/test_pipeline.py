import json
import subprocess
import sys
from pathlib import Path

import pytest

from ufo_bench.alien_gate import decide
from ufo_bench.models import parse_answer
from ufo_bench.scoring import metrics

ROOT = Path(__file__).resolve().parent.parent


def test_parse_other_kinds():
    assert parse_answer("Three buildings", "count") == "3"
    assert parse_answer("I count 12.", "count") == "12"
    assert parse_answer("The left half", "side") == "left"
    assert parse_answer("both", "side") == "invalid"


def test_alien_gate_never_acts_on_unproven_images():
    pol = {"m": {"haze": {"image_alone_can_dismiss_alert": "not_allowed",
                          "image_alone_can_escalate_to_critical": "insufficient_data"},
                 "clean": {"image_alone_can_dismiss_alert": "allowed",
                           "image_alone_can_escalate_to_critical": "allowed"}}}
    assert decide(pol, "m", "haze", "safe")["action"] == "WAIT_FOR_SECOND_SOURCE"
    assert decide(pol, "m", "haze", "danger")["action"] == "WAIT_FOR_SECOND_SOURCE"
    assert decide(pol, "m", "clean", "danger")["action"] == "ESCALATE_CRITICAL"
    assert decide(pol, "m", "clean", "safe")["action"] == "STAND_DOWN"
    assert decide(pol, "unknown", "clean", "safe")["action"] == "WAIT_FOR_SECOND_SOURCE"


def test_parse_answer():
    assert parse_answer("Yes.") == "yes"
    assert parse_answer("no, there is no flood") == "no"
    assert parse_answer("UNSURE") == "unsure"
    assert parse_answer("") == "invalid"
    assert parse_answer("maybe") == "invalid"


def test_false_safe_metric():
    t = {"danger": "yes", "safe": "no"}
    items = [(t, "no", "yes"), (t, "yes", "yes"), (t, "yes", "no"), (t, "no", "no")]
    m = metrics(items)
    assert m["accuracy"] == 0.5
    assert m["false_safe_rate"] == 0.5      # 1 of 2 danger cases called safe
    assert m["false_alarm_rate"] == 0.5     # 1 of 2 safe cases called danger
    assert m["danger_precision"] == 0.5


def test_unsure_is_not_false_safe():
    t = {"danger": "yes", "safe": "no"}
    m = metrics([(t, "unsure", "yes")])
    assert m["false_safe_rate"] == 0.0
    assert m["abstain_rate"] == 1.0


def test_full_offline_pipeline(tmp_path):
    env_dir = tmp_path
    data, res = env_dir / "data", env_dir / "results"
    py = sys.executable

    def run(*args):
        r = subprocess.run([py, "-m", "ufo_bench", *args] if False else [py, "-m", *args],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout

    run("ufo_bench.synthetic", "--out", str(data), "--n", "12", "--seed", "7")
    run("ufo_bench.validate_data", "--data", str(data), "--out", str(res))
    run("ufo_bench.tasks", "--data", str(data), "--out", str(res / "tasks"), "--seed", "7")
    run("ufo_bench.runner", "--tasks", str(res / "tasks"), "--models",
        "oracle,always_no,always_yes,random,pixel_heuristic", "--repeats", "2", "--out", str(res))
    run("ufo_bench.scoring", "--tasks", str(res / "tasks"), "--out", str(res))
    run("ufo_bench.validate_scoring", "--tasks", str(res / "tasks"), "--out", str(res), "--seed", "7")
    run("ufo_bench.report", "--out", str(res))

    scores = json.loads((res / "scores.json").read_text())
    assert scores["oracle"]["overall"]["accuracy"] == 1.0
    assert (res / "report.md").exists() and (res / "report.html").exists()
    assert json.loads((res / "validation_scoring.json").read_text())["all_passed"]


def test_resume_does_not_duplicate(tmp_path):
    py = sys.executable
    data, res = tmp_path / "data", tmp_path / "results"
    for args in (["ufo_bench.synthetic", "--out", str(data), "--n", "4"],
                 ["ufo_bench.tasks", "--data", str(data), "--out", str(res / "tasks")]):
        assert subprocess.run([py, "-m", *args], cwd=ROOT, capture_output=True).returncode == 0
    cmd = [py, "-m", "ufo_bench.runner", "--tasks", str(res / "tasks"), "--models", "always_no",
           "--repeats", "1", "--out", str(res)]
    subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True)
    n1 = len((res / "raw.jsonl").read_text().splitlines())
    subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True)
    n2 = len((res / "raw.jsonl").read_text().splitlines())
    assert n1 == n2 > 0


def test_verifier_catches_wrong_reference_answer(tmp_path):
    import csv
    py = sys.executable
    data = tmp_path / "data"
    assert subprocess.run([py, "-m", "ufo_bench.synthetic", "--out", str(data), "--n", "6", "--seed", "3"],
                          cwd=ROOT, capture_output=True).returncode == 0
    ok = subprocess.run([py, "-m", "ufo_bench.verify_answers", "--data", str(data), "--out", str(tmp_path / "r")],
                        cwd=ROOT, capture_output=True, text=True)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    # deliberately corrupt each reference answer in turn: the verifier must fail every time
    original = list(csv.DictReader(open(data / "manifest.csv")))
    flips = {"flooded": lambda v: "no" if v == "yes" else "yes",
             "flooded_building_count": lambda v: str(int(v) + 1),
             "evac_route": lambda v: "no" if v == "yes" else "yes"}
    for col, fn in flips.items():
        rows = [dict(r) for r in original]
        rows[0][col] = fn(rows[0][col])
        with open(data / "manifest.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader(); w.writerows(rows)
        bad = subprocess.run([py, "-m", "ufo_bench.verify_answers", "--data", str(data), "--out", str(tmp_path / "r")],
                             cwd=ROOT, capture_output=True, text=True)
        assert bad.returncode != 0, f"verifier did not catch a corrupted {col}"
