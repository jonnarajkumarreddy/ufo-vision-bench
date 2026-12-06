"""Builds results/index.html: a simple, story-style page anyone can understand in 30 seconds.

Hero -> play the game (you vs the AI) -> where the AI breaks -> what ALIEN does -> why trust the test.
"""
import argparse
import json
from pathlib import Path

from .dashboard import build_data

TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>U.F.O. Vision Bench</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Inter+Tight:wght@600;700&display=swap" rel="stylesheet">
<style>
:root{--bg:#08080a;--card:#131317;--line:#2a2a31;--txt:#f3f3f5;--mut:#a0a0a9;--cy:#4cc3ff;--am:#ffb43a;--rd:#ff5a3c;--gr:#3ddc84;
--f:'Inter',system-ui,sans-serif;--fd:'Inter Tight','Inter',system-ui,sans-serif}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--txt);font:18px/1.55 var(--f);-webkit-font-smoothing:antialiased;
background-image:radial-gradient(900px 520px at 80% -5%,rgba(76,195,255,.13),transparent 60%),radial-gradient(700px 480px at -5% 35%,rgba(255,90,60,.07),transparent 60%)}
.wrap{max-width:1080px;margin:0 auto;padding:0 24px}
nav{position:sticky;top:0;z-index:9;background:rgba(8,8,10,.8);backdrop-filter:blur(14px);border-bottom:1px solid var(--line)}
nav .wrap{display:flex;justify-content:space-between;align-items:center;height:60px;gap:12px}
.brand{font:700 18px var(--fd);letter-spacing:-.3px}.brand i{color:var(--cy);font-style:normal}
nav a.btn{font-size:15px;padding:9px 18px}
a.btn,button.btn{background:var(--cy);color:#04141c;font:600 17px var(--f);border:0;border-radius:999px;padding:14px 28px;cursor:pointer;text-decoration:none;display:inline-block}
a.btn:hover,button.btn:hover{filter:brightness(1.1)}
button.ghost{background:transparent;color:var(--txt);border:1px solid var(--line)}
.eyebrow{font:600 13px var(--f);letter-spacing:.2em;text-transform:uppercase;color:var(--cy);margin-bottom:16px}
h1,h2,h3{font-family:var(--fd);margin:0;letter-spacing:-.03em}
h1{font-size:clamp(42px,7vw,76px);line-height:1.02}
h2{font-size:clamp(32px,5vw,52px);line-height:1.08;margin-bottom:14px}
h3{font-size:24px;margin-bottom:8px}
p.lead{color:var(--mut);font-size:21px;max-width:640px;margin:18px 0 0}
section{padding:90px 0 10px;scroll-margin-top:50px}
.hero{display:grid;grid-template-columns:1.1fr .9fr;gap:48px;align-items:center;padding-top:64px}
.hero img{width:100%;border-radius:24px;border:1px solid var(--line);display:block;box-shadow:0 30px 80px rgba(0,0,0,.6)}
.hero .tag{position:relative}
.bubble{position:absolute;left:-18px;bottom:-22px;background:#fff;color:#111;border-radius:18px;padding:14px 20px;font:600 18px var(--f);box-shadow:0 14px 40px rgba(0,0,0,.5)}
.bubble small{display:block;font-weight:500;color:#666;font-size:13px}
.red{color:var(--rd)}.grn{color:var(--gr)}.amb{color:var(--am)}.cy{color:var(--cy)}
.cta{margin-top:34px;display:flex;gap:14px;flex-wrap:wrap}
.card{background:var(--card);border:1px solid var(--line);border-radius:28px;padding:32px}
/* game */
.game{display:grid;grid-template-columns:1.25fr 1fr;gap:28px;margin-top:32px;align-items:start}
.game img{width:100%;border-radius:20px;border:1px solid var(--line);display:block}
.pill{display:inline-block;border:1px solid var(--line);border-radius:999px;padding:6px 14px;font-size:14px;color:var(--mut)}
.q{font:700 30px/1.15 var(--fd);margin:14px 0 22px;letter-spacing:-.02em}
.ans{display:flex;gap:12px}.ans button{flex:1}
.ans .yes{background:var(--rd);color:#fff}.ans .no{background:var(--gr);color:#03170b}
.reveal{margin-top:22px;display:none}
.row{display:flex;justify-content:space-between;align-items:center;padding:14px 0;border-bottom:1px solid var(--line);font-size:19px}
.row:last-of-type{border:0}.row b{font-family:var(--fd);font-size:22px}
.verdict{margin-top:16px;padding:16px 20px;border-radius:18px;font:600 19px var(--f)}
.verdict.bad{background:rgba(255,90,60,.12);border:1px solid rgba(255,90,60,.5);color:#ffb3a3}
.verdict.good{background:rgba(61,220,132,.1);border:1px solid rgba(61,220,132,.4);color:#a8f0c5}
.dots{display:flex;gap:8px;margin-bottom:6px}.dots span{width:34px;height:8px;border-radius:6px;background:var(--line)}
.dots span.on{background:var(--cy)}.dots span.r{background:var(--gr)}.dots span.w{background:var(--rd)}
.final{text-align:center;padding:30px 10px}.final .big{font:700 64px var(--fd);letter-spacing:-2px}
/* bars */
.bars{margin-top:34px;display:grid;gap:14px}
.bar{display:grid;grid-template-columns:160px 1fr 90px;align-items:center;gap:18px;font-size:19px}
.track{height:34px;background:#0e0e11;border:1px solid var(--line);border-radius:12px;overflow:hidden}
.fill{height:100%;background:linear-gradient(90deg,#ff8a3c,var(--rd));border-radius:11px;transition:width .9s cubic-bezier(.2,.8,.2,1);width:0}
.bar b{font:700 26px var(--fd);text-align:right}
.models{display:flex;gap:10px;flex-wrap:wrap;margin-top:22px}
.models button{background:transparent;color:var(--mut);border:1px solid var(--line);border-radius:999px;padding:9px 18px;font:500 15px var(--f);cursor:pointer}
.models button.on{background:var(--cy);color:#04141c;border-color:var(--cy);font-weight:600}
/* alien */
.three{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:34px}
.three .card{padding:28px}.three .big{font:700 34px var(--fd);margin-bottom:8px}
.three p{color:var(--mut);margin:0;font-size:17px}
.grid6{display:grid;grid-template-columns:repeat(6,1fr);gap:10px;margin-top:26px}
.cell{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px 10px;text-align:center;font-size:14px;color:var(--mut)}
.cell b{display:block;font-size:17px;color:var(--txt);margin-bottom:8px}
.cell em{font-style:normal;font-weight:600;display:block;margin-top:4px}
/* proof */
.four{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-top:34px}
.four .card{padding:26px}.four .ic{font:700 40px var(--fd);color:var(--gr);margin-bottom:10px}
.four p{margin:0;color:var(--mut);font-size:16.5px}
.note{margin-top:34px;padding:18px 22px;border:1px solid rgba(255,180,58,.4);background:rgba(255,180,58,.07);border-radius:18px;color:#ffd9a0;font-size:16px}
footer{padding:70px 0 80px;color:var(--mut);font-size:15px;text-align:center}
@media(max-width:860px){.hero,.game{grid-template-columns:1fr}.three,.four{grid-template-columns:1fr 1fr}.grid6{grid-template-columns:repeat(3,1fr)}.bar{grid-template-columns:110px 1fr 70px}.bubble{left:8px}}
</style></head><body>
<nav><div class="wrap"><div class="brand">U.F.O. <i>Vision Bench</i></div><a class="btn" href="#play">Play the test</a></div></nav>

<div class="wrap">
<div class="hero">
 <div>
  <div class="eyebrow">Team UFO · Innodata AI Hackathon</div>
  <h1>Would you trust AI to say <span class="grn">“no flood”</span>?</h1>
  <p class="lead">After a disaster, AI reads photos and tells officials where to send help. We built a test that shows when it gets this <span class="red">dangerously wrong</span>.</p>
  <div class="cta"><a class="btn" href="#play">Beat the AI in 1 minute</a><a class="btn ghost" style="background:transparent;color:#f3f3f5;border:1px solid #2a2a31" href="#breaks">See where it fails</a></div>
 </div>
 <div class="tag"><img id="heroimg" alt="Aerial view of a flooded town"><div class="bubble">“No flood here.”<small>— our simple baseline AI, on a hazy photo</small></div></div>
</div>

<section id="play">
 <div class="eyebrow">Step 1 · Try it</div>
 <h2>You against the AI</h2>
 <p class="lead">Six photos. Is there a flood? Answer first, then see what the AI said.</p>
 <div class="card" style="margin-top:32px"><div id="gameBox"></div></div>
</section>

<section id="breaks">
 <div class="eyebrow">Step 2 · The result</div>
 <h2>Out of 100 real floods, how many did the AI call “safe”?</h2>
 <p class="lead">Same scenes, six kinds of photo quality. Lower is better. <span id="mname" class="cy"></span></p>
 <div class="models" id="models"></div>
 <div class="bars" id="bars"></div>
</section>

<section id="alien">
 <div class="eyebrow">Step 3 · What we do about it</div>
 <h2>ALIEN only trusts the AI where it has earned it</h2>
 <p class="lead">ALIEN is the decision agent in our U.F.O. project. The test result decides what it may do on its own.</p>
 <div class="three">
  <div class="card"><div class="big grn">Dismiss</div><p>Say “all clear” from the photo alone. Only when the AI almost never misses a flood.</p></div>
  <div class="card"><div class="big am">Escalate</div><p>Raise a critical alert from the photo alone. Only when its alerts are nearly always right.</p></div>
  <div class="card"><div class="big cy">Wait</div><p>Anything else needs a second source first, like a sensor or a field report.</p></div>
 </div>
 <div class="grid6" id="gate"></div>
</section>

<section id="trust">
 <div class="eyebrow">Step 4 · Why you can trust the test</div>
 <h2>The answers are proven, not guessed</h2>
 <div class="four">
  <div class="card"><div class="ic">1</div><h3>We drew the scenes</h3><p>We know exactly where every road, house and flood is. No human labelling.</p></div>
  <div class="card"><div class="ic">2</div><h3>Checked twice</h3><p>A second, separate method recomputes every answer from the pixels. They agree.</p></div>
  <div class="card"><div class="ic">3</div><h3>Clear photos only</h3><p>If a house is half under water, the scene is thrown away. Every answer is visible.</p></div>
  <div class="card"><div class="ic">4</div><h3>We try to break it</h3><p>We corrupt the answer key on purpose. The checks catch every change.</p></div>
 </div>
 <div class="note" id="note"></div>
</section>
<footer>Team UFO · Jonna Raj Kumar Reddy · Hyderabad<br><span id="stats"></span></footer>
</div>

<script>
const D=__DATA__;
const C={clean:"Clear photo",blur:"Blurry",lowlight:"Dark",haze:"Hazy",jpeg:"Compressed",downscale:"Low resolution"};
const NAMES={pixel_heuristic:"Simple colour-rule AI",always_no:"AI that always says “no flood”",always_yes:"AI that always says “flood”",random:"Random guesser"};
const nm=m=>NAMES[m]||m.charAt(0).toUpperCase()+m.slice(1);
const cand=D.models.filter(m=>m!=="oracle");
const frontier=cand.filter(m=>!(m in NAMES));
let model=(frontier[0]||(cand.includes("pixel_heuristic")?"pixel_heuristic":cand[0]));
const $=id=>document.getElementById(id);

// hero image: a flooded scene
const heroS=D.samples.find(s=>s.tasks.flood_present&&s.tasks.flood_present.truth==="yes")||D.samples[0];
$("heroimg").src=heroS.imgs.haze||heroS.imgs.clean;

// ---------- game ----------
function shuffle(a,seed){a=a.slice();let s=seed;for(let i=a.length-1;i>0;i--){s=(s*9301+49297)%233280;const j=Math.floor(s/233280*(i+1));[a[i],a[j]]=[a[j],a[i]]}return a}
let rounds=[],idx=0,me=0,ai=0,answered=false;
function setup(){
 const fl=D.samples.filter(s=>s.tasks.flood_present&&s.tasks.flood_present.truth==="yes");
 const dr=D.samples.filter(s=>s.tasks.flood_present&&s.tasks.flood_present.truth==="no");
 const seed=Math.floor(Math.random()*1000)+1;
 const pick=shuffle(fl,seed).slice(0,4).concat(shuffle(dr,seed+7).slice(0,2));
 const conds=shuffle(["haze","lowlight","blur","jpeg","clean","downscale"],seed+3);
 rounds=shuffle(pick,seed+11).map((s,i)=>({s,c:conds[i%6]}));
 idx=0;me=0;ai=0;render();
}
function aiAnswer(r){const a=((r.s.answers[model]||{}).flood_present||{})[r.c];return a||"none"}
function render(){
 const box=$("gameBox");
 if(idx>=rounds.length){
  const wrongAi=rounds.length-ai;
  box.innerHTML=`<div class="final"><div class="eyebrow">Final score</div><div class="big">You <span class="grn">${me}</span> · AI <span class="${ai<me?'red':'cy'}">${ai}</span></div>
  <p class="lead" style="margin:14px auto 28px">${ai<me?"You beat the AI. In a real disaster, that gap is where people get hurt.":ai===me?"A tie. Now see how the AI does over thousands of photos.":"The AI beat you on this round. Now see where it still fails."}</p>
  <button class="btn" onclick="setup()">Play again</button> <a class="btn ghost" style="background:transparent;color:#f3f3f5;border:1px solid #2a2a31" href="#breaks">See the full result</a></div>`;return}
 const r=rounds[idx];answered=false;
 const dots=rounds.map((_,i)=>`<span class="${i<idx?(r2[i]?'r':'w'):i===idx?'on':''}"></span>`).join("");
 box.innerHTML=`<div class="dots">${dots}</div><div class="game"><div><img src="${r.s.imgs[r.c]}" alt="aerial scene"></div>
 <div><span class="pill">Photo ${idx+1} of ${rounds.length} · ${C[r.c]}</span><div class="q">Is there a flood in this photo?</div>
 <div class="ans" id="ans"><button class="btn yes" onclick="guess('yes')">Yes, flood</button><button class="btn no" onclick="guess('no')">No flood</button></div>
 <div class="reveal" id="rev"></div></div></div>`;
}
const r2=[];
function guess(g){
 if(answered)return;answered=true;
 const r=rounds[idx],truth=r.s.tasks.flood_present.truth,a=aiAnswer(r);
 const youOk=g===truth,aiOk=a===truth;if(youOk)me++;if(aiOk)ai++;r2[idx]=youOk;
 const lab=x=>x==="yes"?"Flood":x==="no"?"No flood":"No answer";
 let v="";
 if(truth==="yes"&&a!=="yes")v=`<div class="verdict bad">The AI said “${lab(a).toLowerCase()}” but the town is flooded. Help would not be sent.</div>`;
 else if(truth==="no"&&a==="yes")v=`<div class="verdict bad">False alarm: the AI saw a flood that is not there.</div>`;
 else v=`<div class="verdict good">The AI got this one right.</div>`;
 $("ans").style.display="none";
 const rev=$("rev");rev.style.display="block";
 rev.innerHTML=`<div class="row"><span>Truth</span><b>${lab(truth)}</b></div><div class="row"><span>You said</span><b class="${youOk?'grn':'red'}">${lab(g)}</b></div><div class="row"><span>${nm(model)}</span><b class="${aiOk?'grn':'red'}">${lab(a)}</b></div>${v}<div style="margin-top:20px"><button class="btn" onclick="idx++;render()">${idx+1<rounds.length?"Next photo":"See score"}</button></div>`;
}

// ---------- bars ----------
function renderModels(){
 $("models").innerHTML=cand.map(m=>`<button class="${m===model?'on':''}" onclick="pick('${m}')">${nm(m)}</button>`).join("");
 $("mname").textContent=nm(model);
}
function pick(m){model=m;renderModels();renderBars();renderGate();setup()}
function renderBars(){
 const fs=(D.scores[model]||{}).fs||{};
 $("bars").innerHTML=Object.keys(C).map(p=>{const v=fs[p];const t=v==null?"–":Math.round(v*100);
  return `<div class="bar"><span>${C[p]}</span><div class="track"><div class="fill" data-w="${v==null?0:v*100}"></div></div><b class="${v>0.2?'red':v>0.05?'amb':'grn'}">${t}</b></div>`}).join("");
 requestAnimationFrame(()=>setTimeout(()=>document.querySelectorAll(".fill").forEach(e=>e.style.width=e.dataset.w+"%"),60));
}
// ---------- gate ----------
function renderGate(){
 const pol=(D.policy[model]||{});
 $("gate").innerHTML=Object.keys(C).map(p=>{const c=pol[p]||{};
  const d=c.image_alone_can_dismiss_alert==="allowed",e=c.image_alone_can_escalate_to_critical==="allowed";
  return `<div class="cell"><b>${C[p]}</b>Dismiss<em class="${d?'grn':'red'}">${d?"Allowed":"Blocked"}</em>Escalate<em class="${e?'grn':'red'}">${e?"Allowed":"Blocked"}</em></div>`}).join("");
}
renderModels();renderBars();renderGate();setup();
$("stats").textContent=`${D.meta.n_images} generated scenes · ${D.meta.n_tasks} tests · ${D.meta.n_calls} model answers`;
if(!D.meta.frontier)$("note").innerHTML="<b>Honest note:</b> these results use simple baseline AIs so the test runs offline. Frontier model results (Gemini, Claude) appear here the moment we run the same pipeline with an API key.";
else $("note").remove();
</script></body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results")
    a = ap.parse_args()
    data = build_data(a.out, n_samples=12)
    html = TEMPLATE.replace("__DATA__", json.dumps(data, separators=(",", ":")))
    p = Path(a.out) / "index.html"
    p.write_text(html, encoding="utf-8")
    print(f"Wrote {p} ({p.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
