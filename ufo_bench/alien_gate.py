"""ALIEN Evidence Gate: what to do with an image-based claim, given measured model reliability.

    python -m ufo_bench.alien_gate --policy results/alien_policy.json --model gemini --condition haze --claim safe

Rule (same as the dashboard panel):
  claim 'danger': escalate to CRITICAL only if the model's danger precision in this condition passed (>= 80%)
  claim 'safe'  : stand down only if the model's false-safe rate passed (<= 5%)
  otherwise     : wait for a second independent source. Never act on an unproven image alone.
"""
import argparse
import json


def decide(policy, model, condition, claim):
    p = (policy.get(model) or {}).get(condition)
    if p is None:
        return {"action": "WAIT_FOR_SECOND_SOURCE", "reason": "no measured reliability for this model and condition"}
    if claim == "danger":
        if p["image_alone_can_escalate_to_critical"] == "allowed":
            return {"action": "ESCALATE_CRITICAL", "reason": "danger calls are reliable in this condition"}
        return {"action": "WAIT_FOR_SECOND_SOURCE", "reason": "danger calls not proven reliable in this condition"}
    if claim == "safe":
        if p["image_alone_can_dismiss_alert"] == "allowed":
            return {"action": "STAND_DOWN", "reason": "model rarely misses real danger in this condition"}
        return {"action": "WAIT_FOR_SECOND_SOURCE", "reason": "model misses real danger too often (or too little data) to dismiss"}
    raise ValueError("claim must be 'danger' or 'safe'")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--policy", default="results/alien_policy.json")
    ap.add_argument("--model", required=True)
    ap.add_argument("--condition", default="clean")
    ap.add_argument("--claim", choices=["danger", "safe"], required=True)
    a = ap.parse_args()
    print(json.dumps(decide(json.load(open(a.policy)), a.model, a.condition, a.claim), indent=2))


if __name__ == "__main__":
    main()
