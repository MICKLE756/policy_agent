#!/usr/bin/env python3
"""Validate and render the MI08-B2 needs-focused public research record."""
import argparse, html, json
from pathlib import Path
def validate(d):
    errors=[]
    if d.get("schema_version")!="policy-needs-focus/1.0": errors.append("schema_version")
    for k in ["run_id","as_of","scope","executed_nodes","policy_snapshot","plan_ref","coverage","public_goals","needs","held_signals","sources","model_uses","validation"]:
        if k not in d: errors.append("missing "+k)
    sources=d.get("sources",[])
    ids=[s.get("id") for s in sources]
    if len(ids)!=len(set(ids)) or None in ids: errors.append("duplicate/missing source id")
    for s in sources:
        for k in ["id","title","type","url_or_locator","read_scope","as_of","limits"]:
            if k not in s: errors.append(str(s.get("id"))+" missing "+k)
    seen=set()
    for n in d.get("needs",[]):
        nid=n.get("id","?")
        if nid in seen: errors.append("duplicate need "+nid)
        seen.add(nid)
        for k in ["id","title","actor","context","policy_change","facts","problem","need_statement","desired_outcome","cost_or_tradeoff","need_status","trace","methods","existing_solutions","remaining_gap","gap_status","policy_contribution","policy_attribution_basis","opportunity_hypothesis","solution","next_validation","stop_condition","source_ids"]:
            if k not in n: errors.append(nid+" missing "+k)
        if n.get("need_status") not in ["supported_in_scope","hypothesis","public_goal","closed"]: errors.append(nid+" need_status")
        if n.get("gap_status") not in ["observed","conditional","unknown","covered"]: errors.append(nid+" gap_status")
        if not n.get("facts") or not n.get("source_ids") or not n.get("need_statement"): errors.append(nid+" empty evidence or need")
        t=n.get("trace",{})
        if t.get("mode") not in ["forward","retrospective_reconstruction"]: errors.append(nid+" trace.mode")
        for k in ["initial_question","initial_explanation","final_explanation"]:
            if not t.get(k): errors.append(nid+" missing trace."+k)
        if len(t.get("rivals",[]))<2: errors.append(nid+" needs distinct rivals")
        if not t.get("evidence_updates"): errors.append(nid+" no evidence updates")
        if not n.get("methods"): errors.append(nid+" no method record")
        for m in n.get("methods",[]):
            for k in ["method","action","result","status"]:
                if not m.get(k): errors.append(nid+" missing method."+k)
        for f in n.get("facts",[]):
            if not f.get("source_ids") or not f.get("locator"): errors.append(nid+" unlocated fact")
        refs=list(n.get("source_ids",[]))
        for f in n.get("facts",[]): refs+=f.get("source_ids",[])
        for u in t.get("evidence_updates",[]):
            if not u.get("source_ids"): errors.append(nid+" unreferenced update")
            refs+=u.get("source_ids",[])
        for ref in refs:
            if ref not in ids: errors.append(nid+" unresolved source "+str(ref))
    return errors
def esc(x): return html.escape(str(x))
LABELS={"text":"内容","source_ids":"依据","locator":"定位","evidence_kind":"证据类型","status":"状态","method":"方法","action":"实际操作","result":"所得结果","initial_question":"初始问题","initial_explanation":"初始解释","rivals":"竞争解释","evidence_updates":"证据带来的改变","final_explanation":"当前判断","mode":"运行方式","explanation":"解释","prediction":"区分性预测","judgment":"判断","before":"原判断","after":"当前判断","change":"变化","evidence":"证据","name":"现有解","capability":"能力","access":"可得性","burden":"采用负担","effect":"实效","boundary":"边界","actor":"主体","stage":"阶段","basis":"依据","reason":"原因","need_id":"需求","policy":"政策","goal":"目标","used_for":"实际用途","actual_read":"读取范围","version":"版本","model":"模型","signal":"线索","disposition":"处置"}
LABELS.update({"market":"市场范围","category":"品类","target":"研究对象","research_mode":"研究模式","actual_evidence_dates":"实际证据时点","limits":"范围限制","structure":"结构检查","manual_review":"人工复核","source_independence":"来源独立性","executed":"已执行","not_run":"未执行","policy_freshness":"政策时点核对","remaining":"仍缺什么","test_limit":"测试边界","methods_not_used":"未使用的方法","visual_review":"展示检查","path":"计划文件","freeze":"冻结记录","sha256":"内容散列","frozen_at":"冻结时点","update_record":"中间更新","embedded_at":"完整计划位置","next":"下一步","id":"编号"})
VALUES={"forward":"先冻结问题，再定向取证","retrospective_reconstruction":"按已有证据回溯重构","reviewed":"已读相关材料","gap":"缺相关证据","not_applicable":"不适用","executed":"已执行","planned":"计划，未执行","not_run":"未执行","supported":"有支持证据","weakened":"被削弱","unknown":"仍未知","unchanged":"判断不变","partial":"部分满足","covered":"观察范围内已覆盖"}
def show(x):
    if x is None: return '<span class="muted">未执行 / 未确定</span>'
    if isinstance(x,dict):
        return '<dl>'+''.join('<dt>'+esc(LABELS.get(k,k))+'</dt><dd>'+show(v)+'</dd>' for k,v in x.items())+'</dl>'
    if isinstance(x,list): return '<ul>'+''.join('<li>'+show(v)+'</li>' for v in x)+'</ul>' if x else '<span class="muted">无</span>'
    return esc(VALUES.get(str(x),x)).replace("\n","<br>")
def refs(ids): return " ".join('<a class="ref" href="#'+esc(i)+'">'+esc(i)+'</a>' for i in ids)
def render(d):
    styles="""body{margin:0;background:#f3f6f7;color:#21333c;font:16px/1.75 system-ui,-apple-system,'Noto Sans CJK SC',sans-serif}main{max-width:1100px;margin:auto;padding:32px 24px}header{background:#143d43;color:white;padding:38px;border-radius:18px}h1{font-size:30px;line-height:1.4;margin:0 0 12px}h2{font-size:25px;margin:0 0 18px}h3{font-size:19px}section{margin:24px 0;padding:30px;background:white;border:1px solid #dbe6e8;border-radius:14px}.need{border-top:5px solid #36857d}.statement{font-size:21px;font-weight:650;line-height:1.75;background:#edf7f4;border-left:4px solid #338378;padding:20px}.badge{display:inline-block;background:#edf2f4;padding:4px 12px;margin:5px 8px 12px 0;border-radius:20px;font-size:13px}.muted,small{color:#657980}.ref,a{color:#196b7c;overflow-wrap:anywhere}.ref{font-size:13px}dl{display:grid;grid-template-columns:140px 1fr;gap:9px 18px;margin:10px 0}dt{font-weight:600;color:#4d6972}dd{margin:0;min-width:0}li{margin:6px 0}details{background:#f7f9fa;border:1px solid #e1e8ea;padding:16px;margin:18px 0;border-radius:8px}summary{cursor:pointer;font-weight:600}nav{display:flex;flex-wrap:wrap;gap:15px;margin:20px 0}footer{padding:20px;font-size:13px;color:#6b7c85}.fact{padding:12px 0;border-bottom:1px solid #e5ecee}button{border:0;background:#edf7f4;padding:10px 16px;border-radius:8px;cursor:pointer}pre{white-space:pre-wrap}@media(max-width:680px){main{padding:14px}section,header{padding:20px}dl{display:block}dt{margin-top:10px}h1{font-size:26px}}@media print{body{background:white}section{break-inside:auto}details{display:block}button{display:none}}"""
    state={"supported_in_scope":"需求有范围内证据","hypothesis":"需求假设","public_goal":"公共目标","closed":"已关闭"}
    gap={"observed":"范围内有剩余差距","conditional":"缺口有待条件验证","unknown":"缺口尚未确定","covered":"观察范围内已覆盖"}
    out=['<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(d.get("title","MI08-B2 政策引起的需求与缺口"))+'</title><style>'+styles+'</style></head><body><main>']
    out+=['<header><p>MI08 · B2 需求提炼</p><h1>'+esc(d.get("title","政策条件下，谁需要什么？"))+'</h1><p>'+esc(d.get("summary","本轮区分已有证据支持的需求与仍需补证的假设。"))+'</p><p>'+esc(d["as_of"])+' · '+esc(d["run_id"])+'</p></header>']
    out+=['<nav><a href="#scope">范围与公共目标</a>'+''.join('<a href="#'+esc(n["id"])+'">'+esc(n["id"])+' '+esc(n["title"])+'</a>' for n in d["needs"])+'<a href="#coverage">其他主体</a><a href="#sources">证据来源</a></nav>']
    out+=['<section id="scope"><h2>研究范围与政策公共目标</h2>'+show(d["scope"])+'<h3>公共目标与约束</h3>'+show(d["public_goals"])+'<p class="muted">公共目标不等于消费者痛点；规则变化不单独证明需求缺口。本轮不执行产品方案、投资排序和上市判断。</p></section>']
    for n in d["needs"]:
        out+=['<section class="need" id="'+esc(n["id"])+'"><h2>'+esc(n["id"])+'｜'+esc(n["title"])+'</h2><span class="badge">'+state[n["need_status"]]+'</span><span class="badge">'+gap[n["gap_status"]]+'</span><p class="statement">'+esc(n["need_statement"])+'</p>'+('<p class="muted"><b>证据适用范围：</b>'+esc(n["evidence_boundary"])+'</p>' if n.get("evidence_boundary") else '')+'<dl><dt>谁 / 什么情境</dt><dd>'+show(n["actor"])+'；'+show(n["context"])+'</dd><dt>政策改变什么</dt><dd>'+show(n["policy_change"])+'</dd></dl><h3>事实｜实际观察到了什么</h3>']
        for f in n["facts"]:
            out+=['<div class="fact">'+esc(f["text"])+' '+refs(f["source_ids"])+'<br><small>'+esc(f["locator"])+' · '+esc(f.get("evidence_kind",""))+'</small></div>']
        out+=['<h3>问题 / 解释｜在哪里受阻</h3>'+show(n["problem"])+'<h3>需求｜希望改善什么结果</h3><dl><dt>期望结果</dt><dd>'+show(n["desired_outcome"])+'</dd><dt>希望减少的代价</dt><dd>'+show(n["cost_or_tradeoff"])+'</dd></dl><h3>现有满足与剩余差距</h3>'+show(n["existing_solutions"])+'<p><b>仍差什么：</b>'+show(n["remaining_gap"])+'</p><p><b>政策归因：</b>'+show(n["policy_attribution_basis"])+'</p>']
        if n.get("opportunity_hypothesis"): out+=['<p><b>机会假设：</b>'+show(n["opportunity_hypothesis"])+'</p>']
        if n.get("solution"): out+=['<p><b>方案状态：</b>'+show(n["solution"])+'</p>']
        out+=['<h3>这条需求如何提炼出来</h3>'+show(n["trace"])+'<details><summary>实际采用的方法及未完成项</summary>'+show(n["methods"])+'</details><h3>下一步如何判断</h3><p>'+show(n["next_validation"])+'</p><p><b>何时停止：</b>'+show(n["stop_condition"])+'</p></section>']
    out+=['<section id="coverage"><h2>其他主体与未形成结论的线索</h2>'+show(d["coverage"])+'<h3>暂存或关闭的线索</h3>'+show(d["held_signals"])+'</section>']
    out+=['<section><h2>已有世界模型实际用在了哪里</h2>'+show(d["model_uses"])+'</section>']
    out+=['<section><h2>本轮执行与检验边界</h2>'+show(d["validation"])+'<p>执行节点：'+show(d["executed_nodes"])+'</p><p>初始研究计划：'+show(d["plan_ref"])+'</p><button onclick="downloadData()">导出结构化研究记录 JSON</button></section>']
    out+=['<section id="sources"><h2>来源与采用范围</h2>']
    for s in d["sources"]:
        loc=s["url_or_locator"]
        link='<a href="'+esc(loc)+'">'+esc(s["title"])+'</a>' if str(loc).startswith("https://") else esc(s["title"])
        out+=['<article id="'+esc(s["id"])+'"><h3>'+esc(s["id"])+' · '+link+'</h3><p>'+esc(s["type"])+' · '+esc(s["as_of"])+'</p><p>'+esc(s["read_scope"])+'</p><p class="muted">'+esc(s["limits"])+'</p>'+('' if str(loc).startswith("https://") else '<p class="muted">'+esc(loc)+'</p>')+'</article>']
    out+=['</section><footer>方法用于使判断可追溯、可反驳；结构校验不代表需求、因果或市场价值已经验证。</footer></main>']
    data=json.dumps(d,ensure_ascii=False,indent=2).replace("</","<\\/")
    out+=['<script type="application/json" id="report-data">'+data+'</script><script>function downloadData(){const b=new Blob([document.getElementById("report-data").textContent],{type:"application/json"});const u=URL.createObjectURL(b);const a=document.createElement("a");a.href=u;a.download="MI08_B2_needs.json";a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}</script></body></html>']
    return "\n".join(out)
def main():
    p=argparse.ArgumentParser();p.add_argument("action",choices=["validate","render"]);p.add_argument("input");p.add_argument("--out");a=p.parse_args()
    d=json.loads(Path(a.input).read_text(encoding='utf-8'));errors=validate(d)
    if errors: print(json.dumps({"valid":False,"errors":errors},ensure_ascii=False));raise SystemExit(1)
    if a.action=="render":
        if not a.out:p.error("--out required")
        Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(render(d), encoding='utf-8')
    print(json.dumps({"valid":True,"needs":len(d["needs"]),"sources":len(d["sources"]),"action":a.action},ensure_ascii=False))
if __name__=="__main__":main()

