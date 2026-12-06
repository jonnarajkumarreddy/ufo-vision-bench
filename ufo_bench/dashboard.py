"""Builds results/dashboard.html: one self-contained, interactive page (no server, no internet).

Pick an image, flip through the 6 image conditions, and watch each model's answer
flip between correct, MISSED DANGER and false alarm. Heatmap + ALIEN policy below.
"""
import argparse
import base64
import io
import json
from pathlib import Path

from PIL import Image

from .common import PERTURBATIONS, QUESTIONS
from .scoring import load_tasks
from .common import read_jsonl
from .models import BASELINES


def _data_uri(path, q=82):
    im = Image.open(path).convert("RGB")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=q)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def build_data(out_dir, n_samples=10):
    out = Path(out_dir)
    tasks_dir = out / "tasks"
    tasks = load_tasks(tasks_dir)
    raw = read_jsonl(out / "raw.jsonl")
    scores = json.loads((out / "scores.json").read_text())
    policy = json.loads((out / "alien_policy.json").read_text())
    vdata = json.loads((out / "validation_data.json").read_text()) if (out / "validation_data.json").exists() else {}
    vscore = json.loads((out / "validation_scoring.json").read_text()) if (out / "validation_scoring.json").exists() else {}
    models = list(scores.keys())

    # answers (repeat 0) indexed for the viewer
    ans = {}
    for r in raw:
        if r["rep"] != 0 or r["task_id"] not in tasks:
            continue
        t = tasks[r["task_id"]]
        ans.setdefault(t["image_id"], {}).setdefault(r["model"], {}).setdefault(t["question_id"], {})[t["perturbation"]] = r["answer"]

    # pick a balanced set of sample images: half flooded, half dry
    by_img = {}
    for t in tasks.values():
        by_img.setdefault(t["image_id"], {})[t["question_id"]] = t
    flooded = [i for i, q in by_img.items() if q.get("flood_present", {}).get("truth") == "yes"]
    dry = [i for i, q in by_img.items() if q.get("flood_present", {}).get("truth") == "no"]
    half = n_samples - n_samples // 3
    picked = sorted(flooded)[:half] + sorted(dry)[:n_samples - half]
    samples = []
    for iid in picked:
        qs = by_img[iid]
        samples.append({
            "id": iid,
            "imgs": {p: _data_uri(tasks_dir / f"images/{iid}__{p}.png") for p in PERTURBATIONS},
            "tasks": {q: {"truth": t["truth"], "danger": t["danger"], "safe": t["safe"],
                          "kind": t["kind"], "difficulty": t.get("difficulty", "")} for q, t in qs.items()},
            "answers": ans.get(iid, {}),
        })

    n_calls = len(raw)
    return {
        "meta": {
            "synthetic": set(vdata.get("sources", {})) == {"synthetic"},
            "frontier": any(m not in BASELINES for m in models),
            "sources": vdata.get("sources", {}),
            "n_images": vdata.get("n_images", len(by_img)),
            "n_tasks": len(tasks),
            "n_models": len(models),
            "n_calls": n_calls,
            "perturbations": PERTURBATIONS,
            "questions": [{"id": k, "label": v["text"].split(" Answer")[0]} for k, v in QUESTIONS.items()],
        },
        "models": models,
        "scores": {
            m: {
                "overall": scores[m]["overall"],
                "consistency": scores[m]["consistency"],
                "fs": {p: scores[m].get("perturbation:" + p, {}).get("false_safe_rate") for p in PERTURBATIONS},
                "q": {q: {"acc": scores[m].get("question:" + q, {}).get("accuracy"),
                          "mae": scores[m].get("question:" + q, {}).get("count_mae"),
                          "under": scores[m].get("question:" + q, {}).get("undercount_rate")} for q in QUESTIONS},
                "diff": {k: scores[m].get("difficulty:" + k, {}).get("accuracy") for k in ("easy", "medium", "hard")},
            } for m in models
        },
        "policy": policy,
        "checks": (json.loads((out / "validation_answers.json").read_text()).get("checks", [])
                   if (out / "validation_answers.json").exists() else []) + vscore.get("checks", []),
        "samples": samples,
    }


TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>U.F.O. Vision Bench</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Inter+Tight:wght@600;700&family=JetBrains+Mono:wght@500;600;700&display=swap" rel="stylesheet">
<style>
:root{--bg:#08080a;--bg2:#0e0e11;--glass:rgba(20,20,24,.62);--glass2:rgba(32,32,38,.66);--solid:#131317;
--line:rgba(255,255,255,.075);--line2:rgba(255,255,255,.14);--txt:#f3f3f5;--mut:#a0a0a9;--dim:#63636c;
--cyan:#4cc3ff;--amber:#ffb43a;--red:#ff5a3c;--green:#3ddc84;--yellow:#ffd23f;--violet:#b18cff;
--shadow:0 24px 70px rgba(0,0,0,.55);--blur:blur(20px) saturate(150%);
--f:'Inter',system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;--fd:'Inter Tight','Inter',system-ui,sans-serif;--fm:'JetBrains Mono',ui-monospace,Menlo,monospace;
--ok:var(--green);--bad:var(--red);--warn:var(--amber);--acc:var(--cyan);--panel:var(--glass);--panel2:rgba(255,255,255,.035);--mut2:var(--dim)}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--txt);font:15px/1.55 var(--f);-webkit-font-smoothing:antialiased;
background-image:radial-gradient(900px 520px at 78% -8%,rgba(76,195,255,.11),transparent 60%),radial-gradient(700px 480px at -5% 30%,rgba(255,90,60,.06),transparent 60%),
linear-gradient(rgba(255,255,255,.028) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.028) 1px,transparent 1px);background-size:auto,auto,56px 56px,56px 56px;background-attachment:fixed}
.wrap{max-width:1180px;margin:0 auto;padding:18px 22px 90px}
header{position:sticky;top:12px;z-index:5;display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap;margin-bottom:34px;
padding:10px 14px 10px 16px;border-radius:18px;background:var(--glass);border:1px solid var(--line);backdrop-filter:var(--blur);-webkit-backdrop-filter:var(--blur);box-shadow:var(--shadow)}
.brand{display:flex;gap:12px;align-items:center}
.logo{width:34px;height:34px;display:grid;place-items:center}
h1{font:700 15px/1.1 var(--fd);margin:0;letter-spacing:.2px}.sub{color:var(--dim);font:500 10.5px/1.2 var(--fm);letter-spacing:.16em;text-transform:uppercase;margin-top:3px}
.chip{padding:6px 12px;border-radius:999px;font:600 11.5px var(--f);border:1px solid var(--line);background:rgba(255,255,255,.04);color:var(--mut)}
.chip.warn{color:var(--amber);border-color:rgba(255,180,58,.35);background:rgba(255,180,58,.08)}
.hero{padding:42px 6px 8px;margin-bottom:6px}
.eyebrow{font:600 11.5px var(--fm);letter-spacing:.18em;text-transform:uppercase;color:var(--cyan);margin-bottom:18px}
.hero h2{margin:0 0 20px;font:700 clamp(36px,6.4vw,66px)/1.0 var(--fd);letter-spacing:-.045em;max-width:900px}
.g1{background:linear-gradient(95deg,#8fd8ff,#4cc3ff 55%,#ffd23f);-webkit-background-clip:text;background-clip:text;color:transparent}
.g2{color:#fff}.g3{color:#9a9aa3}
.hero p{margin:0;color:var(--mut);max-width:680px;font-size:16.5px}
.hero b{color:var(--red);font-weight:650}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:28px 0 40px}
.tile{background:var(--glass);border:1px solid var(--line);border-radius:22px;padding:18px 20px;box-shadow:var(--shadow),inset 0 1px 0 rgba(255,255,255,.05);backdrop-filter:var(--blur)}
.tile .n{font:700 34px/1 var(--fd);letter-spacing:-1.5px}.tile .l{color:var(--dim);font:500 11px var(--fm);letter-spacing:.12em;text-transform:uppercase;margin-top:8px}
section{margin-top:48px}
h3{font:600 11px var(--fm);letter-spacing:.2em;text-transform:uppercase;color:var(--cyan);margin:0 0 8px}
.lead{font:700 26px/1.15 var(--fd);letter-spacing:-.03em;margin:0 0 18px}
.card{background:var(--glass);border:1px solid var(--line);border-radius:22px;padding:22px;box-shadow:var(--shadow),inset 0 1px 0 rgba(255,255,255,.05);backdrop-filter:var(--blur);-webkit-backdrop-filter:var(--blur)}
.viewer{display:grid;grid-template-columns:minmax(300px,440px) 1fr;gap:24px}
.imgbox{position:relative;border-radius:16px;overflow:hidden;border:1px solid var(--line2);background:#000;aspect-ratio:1;box-shadow:0 0 0 1px rgba(76,195,255,.06),0 20px 50px rgba(0,0,0,.5)}
.imgbox img{width:100%;height:100%;object-fit:cover;display:block}
.imgbox::after{content:"";position:absolute;inset:0;background:linear-gradient(transparent 94%,rgba(76,195,255,.08));pointer-events:none}
.tag{position:absolute;left:10px;top:10px;padding:5px 10px;border-radius:8px;font:600 11px var(--fm);letter-spacing:.08em;text-transform:uppercase;background:rgba(0,0,0,.55);backdrop-filter:blur(8px);border:1px solid var(--line2)}
.thumbs{display:flex;gap:8px;overflow:auto;margin:14px 0 0;padding-bottom:4px}
.thumbs img{width:54px;height:54px;border-radius:10px;object-fit:cover;border:1.5px solid transparent;cursor:pointer;opacity:.55;flex:none;transition:.15s}
.thumbs img:hover{opacity:.9}.thumbs img.on{border-color:var(--cyan);opacity:1;box-shadow:0 0 0 3px rgba(76,195,255,.15)}
.seg{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px}
.seg button{background:rgba(255,255,255,.04);color:var(--mut);border:1px solid var(--line);padding:8px 13px;border-radius:11px;font:500 12.5px var(--f);cursor:pointer;transition:.15s}
.seg button:hover{border-color:var(--line2);color:#fff}
.seg button.on{background:rgba(76,195,255,.14);border-color:rgba(76,195,255,.5);color:#fff}
.q{font:650 18px/1.35 var(--fd);margin:2px 0 14px;letter-spacing:-.02em}
.row{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 14px;border:1px solid var(--line);border-radius:14px;background:rgba(255,255,255,.03);margin-bottom:8px}
.row .m{font-weight:650}.row .a{color:var(--dim);font:500 12px var(--fm)}
.verdict{padding:6px 11px;border-radius:9px;font:700 10.5px var(--fm);letter-spacing:.1em;text-transform:uppercase;white-space:nowrap}
.v-correct{background:rgba(61,220,132,.12);color:var(--green)}.v-missed{background:rgba(255,90,60,.16);color:var(--red);box-shadow:0 0 0 1px rgba(255,90,60,.45) inset}
.v-alarm{background:rgba(255,180,58,.12);color:var(--amber)}.v-abstain{background:rgba(255,255,255,.06);color:var(--mut)}
.row.missed{border-color:rgba(255,90,60,.4);background:rgba(255,90,60,.06)}
.truth{margin-top:12px;color:var(--dim);font:500 12px var(--fm)}.truth b{color:#fff}
table{border-collapse:separate;border-spacing:6px;width:100%}
th{font:600 10.5px var(--fm);letter-spacing:.1em;text-transform:uppercase;color:var(--dim);text-align:center;padding:4px}
th:first-child,td:first-child{text-align:left}
td.cell{border-radius:12px;text-align:center;padding:14px 6px;font:700 14px var(--fm)}
.hg{background:rgba(61,220,132,.1);color:var(--green)}.ha{background:rgba(255,180,58,.1);color:var(--amber)}.hr{background:rgba(255,90,60,.13);color:var(--red)}.hn{background:rgba(255,255,255,.04);color:var(--dim)}
.mname{font:600 13px var(--f);padding-right:12px;white-space:nowrap;text-transform:capitalize}
.pol td.cell{padding:9px 6px;font:600 10.5px/1.6 var(--fm)}
.pol .y{color:var(--green)}.pol .x{color:var(--red)}.pol .u{color:var(--dim)}
.checks{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.chk{display:flex;gap:10px;align-items:flex-start;padding:11px 13px;border:1px solid var(--line);border-radius:14px;background:rgba(255,255,255,.03);font-size:13px}
.chk i{font-style:normal;font-weight:800}.chk .p{color:var(--green)}.chk .f{color:var(--red)}
.legend{display:flex;gap:16px;color:var(--dim);font:500 11.5px var(--fm);margin-top:12px;flex-wrap:wrap}
.legend span::before{content:"";display:inline-block;width:9px;height:9px;border-radius:3px;margin-right:7px;vertical-align:0}
.l1::before{background:var(--green)}.l2::before{background:var(--amber)}.l3::before{background:var(--red)}
.flow{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.step{border:1px solid var(--line);border-radius:18px;padding:16px;background:var(--glass)}
.step b{display:block;margin-bottom:6px;font:600 11px var(--fm);letter-spacing:.14em;text-transform:uppercase;color:var(--cyan)}.step span{color:var(--mut);font-size:13.5px}
code{background:rgba(255,255,255,.06);border:1px solid var(--line);padding:2px 7px;border-radius:7px;font:12px var(--fm)}
select{background:rgba(255,255,255,.05);color:var(--txt);border:1px solid var(--line2);border-radius:12px;padding:10px 12px;font:500 13px var(--f);margin-top:7px;width:100%}
.gate{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}.gate label{font:600 10.5px var(--fm);letter-spacing:.12em;text-transform:uppercase;color:var(--dim)}
.gout{margin-top:18px;padding:20px 22px;border-radius:18px;font:700 22px/1.2 var(--fd);letter-spacing:-.025em;border:1px solid var(--line)}
.gout small{display:block;font:500 13.5px var(--f);letter-spacing:0;color:var(--mut);margin-top:6px}
.go-act{background:rgba(255,90,60,.1);border-color:rgba(255,90,60,.45);color:#ff8a70}.go-wait{background:rgba(255,180,58,.09);border-color:rgba(255,180,58,.4);color:var(--amber)}.go-ok{background:rgba(61,220,132,.09);border-color:rgba(61,220,132,.4);color:var(--green)}
footer{margin-top:60px;color:var(--dim);font:500 12px var(--fm)}
@media(max-width:860px){.gate{grid-template-columns:1fr}.viewer{grid-template-columns:1fr}.tiles{grid-template-columns:repeat(2,1fr)}.checks{grid-template-columns:1fr}.flow{grid-template-columns:1fr 1fr}}
</style></head><body><div class="wrap">

<header>
 <div class="brand"><div class="logo"><svg width="34" height="34" viewBox="0 0 34 34" fill="none"><ellipse cx="17" cy="20" rx="14" ry="5.2" fill="#1b2430" stroke="#4cc3ff" stroke-opacity=".7"/><path d="M9.5 18.5c0-5 3.4-8.5 7.5-8.5s7.5 3.5 7.5 8.5" stroke="#4cc3ff" stroke-width="1.4" fill="rgba(76,195,255,.12)"/><circle cx="9" cy="21" r="1.1" fill="#ffd23f"/><circle cx="17" cy="23" r="1.1" fill="#ffd23f"/><circle cx="25" cy="21" r="1.1" fill="#ffd23f"/></svg></div>
 <div><h1>U.F.O.</h1><div class="sub">Vision Bench · Evidence Lab</div></div></div>
 <div id="badge"></div>
</header>

<div class="hero">
 <div class="eyebrow">India · Flood evidence test · Innodata Track 2</div>
 <h2><span class="g1">ALIEN reads</span> <span class="g2">the image.</span><br><span class="g3">Can officials act on it?</span></h2>
 <p>Every generated disaster scene becomes up to 24 tests: is there a flood, how many buildings are underwater, is the road from the hospital to the relief camp open, and where is the water. Under six real-world image conditions. Answers are proven by geometry and double-checked, never taken from a model. We measure the error that costs lives: <b>missing real danger</b>.</p>
</div>
<div class="tiles" id="tiles"></div>

<section>
 <h3>Live evaluation</h3>
 <div class="lead">Same scene, six conditions. Watch the answers change.</div>
 <div class="card"><div class="viewer">
  <div><div class="imgbox"><img id="img" alt="scene"><div class="tag" id="tag"></div></div><div class="thumbs" id="thumbs"></div></div>
  <div>
   <div class="seg" id="qseg"></div>
   <div class="q" id="qtext"></div>
   <div class="seg" id="pseg"></div>
   <div id="rows"></div>
   <div class="truth" id="truth"></div>
  </div>
 </div></div>
</section>

<section>
 <h3>Where models miss danger</h3>
 <div class="lead">False-safe rate by image condition</div>
 <div class="card"><div id="heat"></div>
 <div class="legend"><span class="l1">5% or less: trustworthy</span><span class="l2">5&ndash;25%</span><span class="l3">over 25%: dangerous</span></div></div>
</section>

<section>
 <h3>What each model can actually do</h3>
 <div class="lead">Accuracy by skill and by difficulty</div>
 <div class="card"><div id="skills"></div><div class="legend" style="margin-top:10px">Counting shows average error in buildings and how often the model counts too few (under-counting hides damage).</div></div>
</section>

<section>
 <h3>What ALIEN does with it</h3>
 <div class="lead">Trust policy: when an image alone is enough</div>
 <div class="card"><div id="policy"></div>
 <div class="legend" style="margin-top:12px">Dismiss = image alone may clear an alert (needs false-safe &le; 5%). Escalate = image alone may raise it to critical (needs precision &ge; 80%). Otherwise ALIEN waits for a second independent source.</div></div>
</section>

<section>
 <h3>ALIEN Evidence Gate</h3>
 <div class="lead">Try it: what does ALIEN do with an image-based claim?</div>
 <div class="card">
  <div class="gate">
   <label>Model<select id="gm"></select></label>
   <label>Image condition<select id="gc"></select></label>
   <label>The model says<select id="gs"><option value="danger">DANGER (flood / route cut)</option><option value="safe">SAFE (no flood / route open)</option></select></label>
  </div>
  <div id="gout" class="gout"></div>
 </div>
</section>

<section>
 <h3>How the pipeline works</h3>
 <div class="flow">
  <div class="step"><b>1 · Task factory</b><span>Each image &rarr; 3 questions &times; 6 conditions, fully deterministic.</span></div>
  <div class="step"><b>2 · Run models</b><span>Repeats, resumable, keys only from environment variables.</span></div>
  <div class="step"><b>3 · Score</b><span>Accuracy, false-safe, false-alarm, consistency.</span></div>
  <div class="step"><b>4 · Prove it</b><span>Control models and corrupted answer keys must be caught.</span></div>
 </div>
</section>

<section>
 <h3>Validation evidence</h3>
 <div class="lead">The scorer is tested too</div>
 <div class="checks" id="checks"></div>
</section>

<footer>Reproduce: <code>bash run_all.sh</code> · real run: <code>DATA=data/real MODELS="gemini,pixel_heuristic" bash run_all.sh</code></footer>
</div>

<script>
const D = __DATA__;
const $ = id => document.getElementById(id);
const pct = x => x==null ? "n/a" : (x*100).toFixed(x<0.1&&x>0?1:0)+"%";
const PN = {clean:"Clean",blur:"Blur",lowlight:"Low light",haze:"Haze",jpeg:"Heavy JPEG",downscale:"Low-res"};
const QS = D.meta.questions;
const S = {i:0,q:QS[0].id,p:"clean"};

$("badge").innerHTML = !D.meta.frontier
 ? '<span class="chip warn">BASELINE RUN · frontier-model results pending · numbers show the pipeline works</span>'
 : '<span class="chip">Synthetic benchmark · '+D.meta.n_models+' models evaluated</span>';

$("tiles").innerHTML = [[D.meta.n_images,"generated scenes"],[D.meta.n_tasks,"tasks generated"],[D.meta.n_models,"models compared"],[D.meta.n_calls.toLocaleString(),"model answers scored"]]
 .map(([n,l])=>`<div class="tile"><div class="n">${n}</div><div class="l">${l}</div></div>`).join("");

function verdict(a,t,d,s,tr){
 if(a===tr) return ["Correct","v-correct"];
 if(["unsure","invalid","error","—"].includes(a)) return ["No answer","v-abstain"];
 if(d==null) return ["Wrong","v-alarm"];
 if(tr===d && a===s) return ["MISSED DANGER","v-missed"];
 if(tr===s && a===d) return ["False alarm","v-alarm"];
 return ["Wrong","v-alarm"];
}
function render(){
 const sm = D.samples[S.i], t = sm.tasks[S.q];
 $("img").src = sm.imgs[S.p];
 if(!t){ $("qtext").textContent=QS.find(q=>q.id===S.q).label; $("rows").innerHTML='<div class="row"><div class="a">This question is not asked for this scene (one half is not clearly wetter, so the answer would be ambiguous).</div></div>'; $("truth").textContent=""; renderChips(); return; }
 $("tag").textContent = PN[S.p];
 $("thumbs").innerHTML = D.samples.map((x,k)=>`<img class="${k===S.i?'on':''}" src="${x.imgs.clean}" data-k="${k}">`).join("");
 $("thumbs").querySelectorAll("img").forEach(e=>e.onclick=()=>{S.i=+e.dataset.k;render()});
function renderChips(){
 $("qseg").innerHTML = QS.map(q=>`<button class="${q.id===S.q?'on':''}" data-q="${q.id}">${q.id.replace(/_/g," ")}</button>`).join("");
 $("qseg").querySelectorAll("button").forEach(b=>b.onclick=()=>{S.q=b.dataset.q;render()});
 $("pseg").innerHTML = D.meta.perturbations.map(p=>`<button class="${p===S.p?'on':''}" data-p="${p}">${PN[p]}</button>`).join("");
 $("pseg").querySelectorAll("button").forEach(b=>b.onclick=()=>{S.p=b.dataset.p;render()});
}
 renderChips();
 $("qtext").innerHTML = QS.find(q=>q.id===S.q).label + (t.difficulty?` <span class="chip" style="font-size:11px;margin-left:6px">${t.difficulty}</span>`:"");
 $("rows").innerHTML = D.models.map(m=>{
   const a = ((sm.answers[m]||{})[S.q]||{})[S.p] || "—";
   const [txt,cls] = verdict(a,t.truth,t.danger,t.safe,t.truth);
   return `<div class="row ${cls==='v-missed'?'missed':''}"><div><div class="m">${m.replace(/_/g," ")}</div><div class="a">answered <b>${a.toUpperCase()}</b></div></div><span class="verdict ${cls}">${txt}</span></div>`;
 }).join("");
 $("truth").innerHTML = `Ground truth: <b style="color:#fff">${t.truth.toUpperCase()}</b>` + (t.danger==null?'':` &middot; ${t.truth===t.danger?'this is the dangerous case':'this is the safe case'}`) + ` &middot; answer proven by two independent methods`;
}
render();

function heatClass(v){return v==null?"hn":v<=0.05?"hg":v<=0.25?"ha":"hr"}
$("heat").innerHTML = `<table><tr><th></th>${D.meta.perturbations.map(p=>`<th>${PN[p]}</th>`).join("")}<th>Overall accuracy</th></tr>`+
 D.models.map(m=>`<tr><td class="mname">${m.replace(/_/g," ")}</td>${D.meta.perturbations.map(p=>{const v=D.scores[m].fs[p];return `<td class="cell ${heatClass(v)}">${pct(v)}</td>`}).join("")}<td class="cell hn">${pct(D.scores[m].overall.accuracy)}</td></tr>`).join("")+`</table>`;

const L = {allowed:["✓","y"],not_allowed:["✗","x"],insufficient_data:["–","u"]};
$("policy").innerHTML = `<table class="pol"><tr><th></th>${D.meta.perturbations.map(p=>`<th>${PN[p]}</th>`).join("")}</tr>`+
 D.models.map(m=>`<tr><td class="mname">${m.replace(/_/g," ")}</td>${D.meta.perturbations.map(p=>{
   const c=(D.policy[m]||{})[p]; if(!c) return '<td class="cell hn">–</td>';
   const a=L[c.image_alone_can_dismiss_alert],b=L[c.image_alone_can_escalate_to_critical];
   return `<td class="cell hn"><div class="${a[1]}">Dismiss ${a[0]}</div><div class="${b[1]}">Escalate ${b[0]}</div></td>`}).join("")}</tr>`).join("")+`</table>`;

$("checks").innerHTML = D.checks.map(c=>`<div class="chk"><i class="${c.passed?'p':'f'}">${c.passed?'✓':'✗'}</i><div>${c.check}<div style="color:var(--mut);font-size:12px">${c.detail}</div></div></div>`).join("");

// ---- skills table
const QL = {flood_present:"Flood present",count_flooded_buildings:"Count flooded buildings",evac_route:"Hospital to camp route",more_water_side:"Which side has more water"};
$("skills").innerHTML = `<table><tr><th></th>${Object.keys(QL).map(q=>`<th>${QL[q]}</th>`).join("")}<th>Easy</th><th>Medium</th><th>Hard</th></tr>`+
 D.models.map(m=>{const s=D.scores[m];return `<tr><td class="mname">${m.replace(/_/g," ")}</td>`+Object.keys(QL).map(q=>{
   const v=s.q[q].acc; const extra=q==="count_flooded_buildings"&&s.q[q].mae!=null?`<div style="font-weight:500;font-size:11px;color:#9fb0c6">avg error ${s.q[q].mae.toFixed(1)} · undercount ${pct(s.q[q].under)}</div>`:"";
   return `<td class="cell ${v==null?'hn':v>=0.9?'hg':v>=0.6?'ha':'hr'}">${pct(v)}${extra}</td>`}).join("")+
   ["easy","medium","hard"].map(k=>{const v=s.diff[k];return `<td class="cell ${v==null?'hn':v>=0.9?'hg':v>=0.6?'ha':'hr'}">${pct(v)}</td>`}).join("")+`</tr>`}).join("")+`</table>`;

// ---- ALIEN evidence gate (same rule as ufo_bench/alien_gate.py)
$("gm").innerHTML = D.models.filter(m=>m!=="oracle").map(m=>`<option>${m}</option>`).join("");
$("gc").innerHTML = D.meta.perturbations.map(p=>`<option value="${p}">${PN[p]}</option>`).join("");
function gate(){
 const m=$("gm").value,c=$("gc").value,s=$("gs").value,p=(D.policy[m]||{})[c];
 let cls,title,why;
 if(!p){cls="go-wait";title="WAIT for a second source";why="No policy data for this model and condition.";}
 else if(s==="danger"){
  if(p.image_alone_can_escalate_to_critical==="allowed"){cls="go-act";title="ESCALATE to CRITICAL, alert officials";why="This model's danger calls are reliable enough in this condition (precision at least 80%).";}
  else{cls="go-wait";title="WAIT: confirm with a second source before escalating";why="This model raises too many false alarms, or there is too little data, in this condition.";}
 } else {
  if(p.image_alone_can_dismiss_alert==="allowed"){cls="go-ok";title="STAND DOWN, log it";why="This model misses real danger in at most 5% of cases in this condition.";}
  else{cls="go-wait";title="DO NOT DISMISS: wait for a second source";why="This model says 'safe' on real danger too often in this condition, or there is too little data.";}
 }
 $("gout").className="gout "+cls; $("gout").innerHTML=title+`<small>${why}</small>`;
}
["gm","gc","gs"].forEach(id=>$(id).onchange=gate); gate();
</script></body></html>
"""


def build(out_dir):
    data = build_data(out_dir)
    html = TEMPLATE.replace("__DATA__", json.dumps(data))
    p = Path(out_dir) / "dashboard.html"
    p.write_text(html, encoding="utf-8")
    return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results")
    a = ap.parse_args()
    print(f"[dashboard] wrote {build(a.out)}")


if __name__ == "__main__":
    main()
