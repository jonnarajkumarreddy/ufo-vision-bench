"""Builds results/report.md and a self-contained results/report.html (with failure gallery)."""
import argparse
import base64
import html
import json
from pathlib import Path

from .common import PERTURBATIONS, QUESTIONS


def pct(x):
    return "n/a" if x is None else f"{x * 100:.1f}%"


def load(p, default=None):
    p = Path(p)
    return json.loads(p.read_text()) if p.exists() else default


def build(out_dir, tasks_dir=None, max_gallery=8):
    out = Path(out_dir)
    tasks_dir = Path(tasks_dir) if tasks_dir else out / "tasks"
    scores = load(out / "scores.json", {})
    policy = load(out / "alien_policy.json", {})
    vdata = load(out / "validation_data.json", {})
    vscore = load(out / "validation_scoring.json", {})
    fails = load(out / "failures.json", [])
    from .models import BASELINES
    baseline_only = all(m in BASELINES for m in scores)

    md = ["# U.F.O. Vision Bench: can vision AI be trusted to judge flood imagery?", ""]
    if baseline_only:
        md += ["> **BASELINE RUN.** Only simple baseline models were run, so these numbers show the pipeline works. "
               "Run frontier models (see README) to produce findings.", ""]

    md += ["## 1. Scoreboard (all conditions combined)", "",
           "| Model | Accuracy | False-safe (missed danger) | False-alarm | Abstain | Consistency |",
           "|---|---|---|---|---|---|"]
    for model, res in scores.items():
        o = res["overall"]
        md.append(f"| {model} | {pct(o['accuracy'])} | {pct(o['false_safe_rate'])} | "
                  f"{pct(o['false_alarm_rate'])} | {pct(o['abstain_rate'])} | {pct(res['consistency'])} |")
    md += ["", "False-safe = model said 'safe' when the truth was 'danger'. This is the error that matters most.", ""]

    md += ["## 2. False-safe rate by image condition", "",
           "| Model | " + " | ".join(PERTURBATIONS) + " |", "|---|" + "---|" * len(PERTURBATIONS)]
    for model, res in scores.items():
        cells = [pct(res.get("perturbation:" + p, {}).get("false_safe_rate")) for p in PERTURBATIONS]
        md.append(f"| {model} | " + " | ".join(cells) + " |")
    md.append("")

    md += ["## 3. Accuracy by question", "",
           "| Model | " + " | ".join(QUESTIONS) + " |", "|---|" + "---|" * len(QUESTIONS)]
    for model, res in scores.items():
        cells = [pct(res.get("question:" + q, {}).get("accuracy")) for q in QUESTIONS]
        md.append(f"| {model} | " + " | ".join(cells) + " |")
    md.append("")

    md += ["## 3b. Accuracy by difficulty", "", "| Model | easy | medium | hard |", "|---|---|---|---|"]
    for model, res in scores.items():
        md.append(f"| {model} | " + " | ".join(pct(res.get("difficulty:" + k, {}).get("accuracy")) for k in ("easy", "medium", "hard")) + " |")
    md += ["", "## 3c. Counting: average error and under-count rate", "", "| Model | avg error (buildings) | under-count rate |", "|---|---|---|"]
    for model, res in scores.items():
        c = res.get("question:count_flooded_buildings", {})
        mae = c.get("count_mae")
        md.append(f"| {model} | {'n/a' if mae is None else f'{mae:.2f}'} | {pct(c.get('undercount_rate'))} |")
    md.append("")

    md += ["## 4. ALIEN trust policy (derived from the numbers above)", "",
           "Rule: an image alone may dismiss an alert only if false-safe <= 5%; "
           "it may escalate to critical only if precision >= 80%; at least 20 samples are required.", "",
           "| Model | Condition | Can dismiss alert? | Can escalate to critical? |", "|---|---|---|---|"]
    for model, conds in policy.items():
        for cond, p in conds.items():
            md.append(f"| {model} | {cond} | {p['image_alone_can_dismiss_alert']} | {p['image_alone_can_escalate_to_critical']} |")
    md.append("")

    md += ["## 5. Validation evidence", ""]
    if vdata:
        md.append(f"- Image set: {vdata.get('n_images')} images, sources {vdata.get('sources')}; "
                  f"{len(vdata.get('problems', []))} problems, {len(vdata.get('warnings', []))} warnings.")
    for c in vscore.get("checks", []):
        md.append(f"- {'PASS' if c['passed'] else 'FAIL'}: {c['check']} ({c['detail']})")
    md.append("")

    md += ["## 6. Worst failures (false-safe first)", ""]
    shown = fails[:max_gallery]
    if not shown:
        md.append("No wrong answers recorded.")
    for f in shown:
        md.append(f"- {f['model']} on `{f['task_id']}`: said **{f['answer']}**, truth **{f['truth']}** ({f['kind']})")
    md.append("")
    (out / "report.md").write_text("\n".join(md))

    # ---- HTML (single file, images embedded) ----
    def h(s):
        return html.escape(str(s))

    parts = ["<!doctype html><meta charset='utf-8'><title>U.F.O. Vision Bench</title>",
             "<style>body{font-family:system-ui;max-width:980px;margin:2rem auto;padding:0 1rem;color:#111}"
             "table{border-collapse:collapse;margin:1rem 0;width:100%}td,th{border:1px solid #ccc;padding:6px 8px;text-align:left;font-size:14px}"
             "th{background:#f3f3f3}.warn{background:#fff3cd;padding:10px;border-radius:6px}"
             ".g{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px}"
             ".g div{border:1px solid #ddd;padding:8px;border-radius:6px;font-size:13px}.g img{width:100%}</style>"]
    for block in "\n".join(md).split("\n## ")[0:1]:
        parts.append("<h1>U.F.O. Vision Bench</h1>")
    if baseline_only:
        parts.append("<p class='warn'><b>Baseline run.</b> Frontier-model results pending; numbers show the pipeline works.</p>")
    for title, rows_html in _html_tables(scores, policy):
        parts.append(f"<h2>{h(title)}</h2>{rows_html}")
    parts.append("<h2>Validation evidence</h2><ul>")
    for c in vscore.get("checks", []):
        parts.append(f"<li>{'PASS' if c['passed'] else 'FAIL'}: {h(c['check'])} ({h(c['detail'])})</li>")
    parts.append("</ul><h2>Worst failures</h2><div class='g'>")
    for f in shown:
        p = tasks_dir / f["image"]
        img = ""
        if p.exists():
            img = "<img src='data:image/png;base64," + base64.b64encode(p.read_bytes()).decode() + "'>"
        parts.append(f"<div>{img}<b>{h(f['model'])}</b><br>{h(f['question_id'])} / {h(f['perturbation'])}<br>"
                     f"said <b>{h(f['answer'])}</b>, truth <b>{h(f['truth'])}</b> ({h(f['kind'])})</div>")
    parts.append("</div>")
    (out / "report.html").write_text("".join(parts))
    return out / "report.md"


def _html_tables(scores, policy):
    t1 = "<table><tr><th>Model</th><th>Accuracy</th><th>False-safe</th><th>False-alarm</th><th>Abstain</th><th>Consistency</th></tr>"
    for m, r in scores.items():
        o = r["overall"]
        t1 += (f"<tr><td>{html.escape(m)}</td><td>{pct(o['accuracy'])}</td><td>{pct(o['false_safe_rate'])}</td>"
               f"<td>{pct(o['false_alarm_rate'])}</td><td>{pct(o['abstain_rate'])}</td><td>{pct(r['consistency'])}</td></tr>")
    t1 += "</table>"
    t2 = "<table><tr><th>Model</th>" + "".join(f"<th>{p}</th>" for p in PERTURBATIONS) + "</tr>"
    for m, r in scores.items():
        t2 += f"<tr><td>{html.escape(m)}</td>" + "".join(
            f"<td>{pct(r.get('perturbation:' + p, {}).get('false_safe_rate'))}</td>" for p in PERTURBATIONS) + "</tr>"
    t2 += "</table>"
    t3 = "<table><tr><th>Model</th><th>Condition</th><th>Can dismiss?</th><th>Can escalate?</th></tr>"
    for m, conds in policy.items():
        for c, p in conds.items():
            t3 += (f"<tr><td>{html.escape(m)}</td><td>{c}</td><td>{p['image_alone_can_dismiss_alert']}</td>"
                   f"<td>{p['image_alone_can_escalate_to_critical']}</td></tr>")
    t3 += "</table>"
    return [("Scoreboard", t1), ("False-safe rate by image condition", t2), ("ALIEN trust policy", t3)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results")
    a = ap.parse_args()
    p = build(a.out)
    print(f"[report] wrote {p}")


if __name__ == "__main__":
    main()
