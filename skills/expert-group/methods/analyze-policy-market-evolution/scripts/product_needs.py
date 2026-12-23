#!/usr/bin/env python3
"""Validate/render product-related policy needs, preserving the legacy reader."""
import argparse, copy, html, json
from pathlib import Path
import needs_focus as old

def validate(d):
    legacy=copy.deepcopy(d);legacy['schema_version']='policy-needs-focus/1.0'
    errors=old.validate(legacy)
    delta_strict=d.get('schema_version')=='policy-product-needs/2.2'
    strict=d.get('schema_version') in ['policy-product-needs/2.1','policy-product-needs/2.2']
    if d.get('schema_version') not in ['policy-product-needs/2.0','policy-product-needs/2.1','policy-product-needs/2.2']:errors.append('schema_version')
    for k in ['input_policy_ids','policy_coverage','future_scenarios','baseline_requirements','exclusions']:
        if k not in d:errors.append('missing '+k)
    for k in ['coverage_boundary','stop_at','future_horizon']:
        if not d.get('scope',{}).get(k):errors.append('scope.'+k)
    pids=d.get('input_policy_ids',[]);rows=d.get('policy_coverage',[])
    if not pids or len(pids)!=len(set(pids)):errors.append('input policy set empty/duplicate')
    actual=[p.get('policy_id') for p in rows]
    if sorted(pids)!=sorted(actual):errors.append('policy coverage must equal input policy set exactly')
    sids={s['id'] for s in d.get('sources',[])};nids={n['id'] for n in d.get('needs',[])}
    bids={b.get('id') for b in d.get('baseline_requirements',[])}
    held=d.get('held_signals',[]);hids={h.get('id') for h in held if isinstance(h,dict)}
    attribution_reviews=d.get('validation',{}).get('policy_attribution_review',[])
    if delta_strict:
        aids=[r.get('need_id') for r in attribution_reviews]
        if len(aids)!=len(set(aids)):errors.append('duplicate policy attribution review')
        for r in attribution_reviews:
            if r.get('need_id') not in nids|hids or r.get('verdict') not in ['pass','hold'] or not r.get('reason'):errors.append('invalid policy attribution review')
            if r.get('verdict')=='hold' and r.get('need_id') in nids:errors.append('policy-attribution hold remains in core')
    if strict:
        if None in hids or len(hids)!=len(held) or hids & nids:errors.append('held signal missing/duplicate/overlapping id')
        for h in held:
            for k in ['id','title','policy_ids','reason','missing_evidence','next_validation','source_ids']:
                if not h.get(k):errors.append(str(h.get('id'))+' missing '+k)
            for x in h.get('policy_ids',[]):
                if x not in pids:errors.append('held signal unknown policy '+str(x))
                elif not any(p['policy_id']==x and h.get('id') in p.get('held_signal_ids',[]) for p in rows):errors.append('held signal policy reverse mapping missing')
        reviews=d.get('validation',{}).get('specificity_review',[])
        review_ids=[r.get('need_id') for r in reviews]
        if len(review_ids)!=len(set(review_ids)):errors.append('duplicate specificity review')
        for r in reviews:
            if r.get('need_id') not in nids|hids or r.get('verdict') not in ['pass','hold'] or not r.get('reason'):errors.append('invalid specificity review')
            if r.get('verdict')=='hold' and r.get('need_id') in nids:errors.append('held need remains in core')
    for p in rows:
        for k in ['title','status','change','disposition','reason','source_ids']:
            if not p.get(k):errors.append(str(p.get('policy_id'))+' missing '+k)
        if p.get('disposition') not in ['mapped','conditional','baseline_only','no_product_need','evidence_gap']:errors.append('invalid disposition')
        if p.get('disposition')=='mapped' and not p.get('need_ids'):errors.append('unmapped policy')
        if p.get('disposition')=='conditional' and not (p.get('need_ids') or (strict and p.get('held_signal_ids'))):errors.append('unmapped conditional policy')
        if p.get('disposition')=='baseline_only' and not p.get('baseline_ids'):errors.append('unmapped baseline policy')
        for x in p.get('need_ids',[]):
            if x not in nids:errors.append('unknown need '+str(x))
        for x in p.get('baseline_ids',[]):
            if x not in bids:errors.append('unknown baseline '+str(x))
    for n in d.get('needs',[]):
        for k in ['policy_ids','time_basis','product_relevance','stakeholders','priority','value_reason','evidence_boundary']:
            if not n.get(k):errors.append(n['id']+' missing '+k)
        for x in n.get('policy_ids',[]):
            if x not in pids:errors.append(n['id']+' unknown policy')
            elif not any(p['policy_id']==x and n['id'] in p.get('need_ids',[]) for p in rows):errors.append(n['id']+' policy reverse mapping missing')
        pr=n.get('product_relevance',{})
        if pr.get('gate')!='pass' or any(not pr.get(k) for k in ['object','outcome','path']):errors.append(n['id']+' product gate')
        if n.get('solution') is not None:errors.append(n['id']+' detailed solution outside scope')
        if n.get('priority') not in ['优先验证','条件储备','基本要求','暂存关闭']:errors.append(n['id']+' priority')
        if delta_strict:
            if n.get('policy_contribution') not in ['creates','amplifies','removes_solution','transfers_cost','changes_access']:errors.append(n['id']+' policy contribution not established')
            pd=n.get('policy_delta',{})
            for k in ['trigger','before','after','affected_task','incremental_effect','counterfactual','route','source_ids']:
                if not pd.get(k):errors.append(n['id']+' missing policy_delta.'+k)
            if pd.get('route') not in ['rule_direct','response_mediated','prospective']:errors.append(n['id']+' invalid attribution route')
            if not isinstance(pd.get('conditions'),list) or (pd.get('route')=='prospective' and not pd.get('conditions')):errors.append(n['id']+' policy delta conditions')
            for x in pd.get('source_ids',[]):
                if x not in sids:errors.append(n['id']+' unresolved policy delta source '+str(x))
            if not any(r.get('need_id')==n['id'] and r.get('verdict')=='pass' and r.get('reason') for r in attribution_reviews):errors.append(n['id']+' policy attribution review missing/not passed')
        if strict:
            if n.get('need_status')=='public_goal':errors.append(n['id']+' public goal is not a core product need')
            m=n.get('product_mismatch',{})
            for k in ['current_product','feature_or_constraint','task','barrier','consequence','basis','source_ids']:
                if not m.get(k):errors.append(n['id']+' missing product_mismatch.'+k)
            if m.get('basis') not in ['observed','conditional']:errors.append(n['id']+' mismatch basis')
            if not isinstance(m.get('conditions'),list) or (m.get('basis')=='conditional' and not m.get('conditions')):errors.append(n['id']+' mismatch conditions')
            for x in m.get('source_ids',[]):
                if x not in sids:errors.append(n['id']+' unresolved mismatch source '+str(x))
            if not any(r.get('need_id')==n['id'] and r.get('verdict')=='pass' and r.get('reason') for r in reviews):errors.append(n['id']+' specificity review missing/not passed')
    for f in d.get('future_scenarios',[]):
        for k in ['id','title','basis','source_ids','assumptions','trigger','counter_scenario','time_horizon']:
            if not f.get(k):errors.append(str(f.get('id'))+' missing '+k)
        if not (f.get('need_ids') or (strict and (f.get('held_signal_ids') or f.get('baseline_ids')))):errors.append('scenario has no valid destination')
        for x in f.get('need_ids',[]):
            if x not in nids:errors.append('scenario need unknown')
    for obj in rows+d.get('future_scenarios',[])+d.get('baseline_requirements',[])+(held if strict else []):
        for x in obj.get('source_ids',[]):
            if x not in sids:errors.append('unresolved source '+str(x))
        for x in obj.get('held_signal_ids',[]):
            if x not in hids:errors.append('unknown held signal '+str(x))
        for x in obj.get('baseline_ids',[]):
            if x not in bids:errors.append('unknown baseline '+str(x))
    return errors

def e(x):return html.escape(str(x))
def refs(ids):return old.refs(ids)
def table(head,rows):return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+e(x)+'</th>' for x in head)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+str(x)+'</td>' for x in row)+'</tr>' for row in rows)+'</tbody></table></div>'
def para(x):return '<p>'+e(x)+'</p>'
def destinations(obj):
    return '、'.join('<a href="#'+e(x)+'">'+e(x)+'</a>' for k in ['need_ids','held_signal_ids'] for x in obj.get(k,[]))+(' '+e('、'.join(obj.get('baseline_ids',[]))) if obj.get('baseline_ids') else '')
STYLE='''*{box-sizing:border-box}body{margin:0;background:#eef3f4;color:#1e3740;font:16px/1.85 system-ui,-apple-system,"Noto Sans CJK SC",sans-serif}main{max-width:1200px;margin:auto;padding:32px 24px}header{padding:38px;background:#153e46;color:#fff;border-radius:16px}header p{color:#d2e5e5}h1{font-size:32px;line-height:1.5}h2{font-size:25px;line-height:1.5}h3{font-size:19px;margin:26px 0 10px}section{padding:30px;background:white;margin:24px 0;border:1px solid #d7e3e5;border-radius:12px}nav{display:flex;gap:10px;flex-wrap:wrap;margin:22px 0}a{color:#246c7c;overflow-wrap:anywhere}nav a{background:white;padding:6px 10px;border-radius:6px;text-decoration:none;font-size:14px}table{border-collapse:collapse;width:100%;min-width:760px;font-size:14px}td,th{padding:13px;text-align:left;vertical-align:top;border-bottom:1px solid #dde7e9}th{background:#e8f2ef}td:first-child{min-width:120px;font-weight:600}.scroll{overflow:auto}.lead{background:#ecf7f2;border-left:4px solid #3a897a;padding:20px;font-size:21px;font-weight:650}.badge{display:inline-block;background:#ecf2f4;padding:4px 10px;border-radius:20px;font-size:13px;margin:0 8px 8px 0}.muted,small{color:#5e7781}.fact{padding:12px 0;border-bottom:1px solid #edf0f2}.ref{font-size:12px}details{padding:14px;background:#f6f8f9;margin:18px 0;border-radius:8px}summary{cursor:pointer;font-weight:600}dl{display:grid;grid-template-columns:150px 1fr;gap:8px}dt{font-weight:600}dd{margin:0}li{margin:8px 0}button{padding:10px 16px;border:1px solid #b7cdd2;background:white;border-radius:7px;cursor:pointer}footer{padding:22px;color:#667b83;font-size:13px}@media(max-width:700px){main{padding:12px}header,section{padding:20px}h1{font-size:26px}h2{font-size:22px}dl{display:block}}@media print{body{background:white}main{padding:0}nav,button{display:none}section{border:0;padding:10px 0}.scroll{overflow:visible}table{min-width:0;font-size:10pt}}'''

def render(d):
    state={'supported_in_scope':'需求有范围内证据','hypothesis':'条件性需求假设','public_goal':'公共结果要求','closed':'已关闭'}
    gap={'observed':'范围内缺口已观察','conditional':'剩余缺口有条件','unknown':'剩余缺口待证','covered':'现有满足已覆盖'}
    o=['<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+e(d.get('title','MI08 政策产品需求报告'))+'</title><style>'+STYLE+'</style></head><body><main><header><p>MI08-B · 政策驱动的产品需求</p><h1>'+e(d.get('title','政策条件下，产品需要满足什么？'))+'</h1><p>'+e(d.get('summary',''))+'</p><p>截至 '+e(d['as_of'])+' · 覆盖 '+str(len(d['input_policy_ids']))+' 项政策档案</p></header>']
    if d.get('schema_version') in ['policy-product-needs/2.0','policy-product-needs/2.1']:o+=[para('历史记录：尚未按2.2政策增量门槛复核；不代表通过当前政策归因验收。')]
    o+=['<nav><a href="#overview">结论与优先需求</a><a href="#policies">政策覆盖</a>'+''.join('<a href="#'+e(n['id'])+'">'+e(n['id']+' '+n['title'])+'</a>' for n in d['needs'])+'<a href="#held">待查主题</a><a href="#future">未来情景</a><a href="#boundary">基本要求与排除项</a><a href="#sources">来源</a></nav>']
    o+=['<section id="overview"><h2>01｜结论与研究优先级</h2>'+''.join(para(x) for x in d.get('key_findings',[]))+table(['需求族 / 需求','希望改变的产品结果','优先级及理由','证据与缺口'],[[e((n.get('family_id')+'｜' if n.get('family_id') else '')+n['id']+' '+n['title']),e(n['need_statement']),e(n['priority']+'：'+n['value_reason']),e(state[n['need_status']]+'；'+gap[n['gap_status']])] for n in d['needs']])+'<h3>范围</h3>'+para(d['scope']['coverage_boundary'])+para(d['scope']['stop_at'])+para(d['scope']['future_horizon'])+'</section>']
    o+=['<section id="policies"><h2>02｜原有政策逐项覆盖</h2>'+para('覆盖是逐项处理输入政策，不表示全国法规穷尽或每项需求已验证。')+table(['政策档案','现状与重要变化','需求去向','判断边界 / 依据'],[[e(p['policy_id']+' '+p['title']),e(p['status']+'。'+p['change']),destinations(p) or e(p['disposition']),e(p['reason'])+' '+refs(p['source_ids'])] for p in d['policy_coverage']])+'<h3>政府公共结果与产品要求</h3>'+old.show(d['public_goals'])+'</section>']
    o+=['<section><h2>03｜政策带来的产品需求</h2>'+para('以下按需求族合并重复影响。各主体分别表达所需结果；公开目标、已观察偏好和前瞻推断分开，避免将法规义务当成已证市场痛点。')+'</section>']
    for n in d['needs']:
        o+=['<section id="'+e(n['id'])+'"><h2>'+e(n['id']+'｜'+n['title'])+'</h2><span class="badge">'+e(n['priority'])+'</span><span class="badge">'+state[n['need_status']]+'</span><span class="badge">'+gap[n['gap_status']]+'</span><p class="lead">'+e(n['need_statement'])+'</p>'+para('情境：'+str(n['context']))+para('政策：'+'、'.join(n['policy_ids'])+'；'+n['time_basis'])]
        pd=n.get('policy_delta')
        if pd:
            route={'rule_direct':'规则直接改变满足条件','response_mediated':'通过企业选择的应对路线传导','prospective':'未来条件情景'}
            o+=['<h3>这条需求如何由政策推导</h3>'+para(route.get(pd['route'],pd['route']))+table(['环节','具体变化'],[[label,e(pd[k])] for k,label in [('trigger','政策触发'),('before','原满足方式 / 对照'),('after','改变后条件'),('affected_task','受影响的任务'),('incremental_effect','政策新增的损失或要求'),('counterfactual','没有该变化时')]])+para('成立条件：'+'；'.join(pd.get('conditions',[])))+refs(pd['source_ids'])]
        if n.get('insight'):o+=['<h3>洞察｜对产品需求判断的改变</h3>'+para(n['insight'])]
        m=n.get('product_mismatch')
        if m:
            o+=[table(['现有产品特点','具体任务与受阻','妥协 / 后果'],[[e(m['current_product']+'：'+m['feature_or_constraint'])+' '+refs(m['source_ids']),e(m['task']+'；'+m['barrier']),e(m['consequence'])]])]
            o+=[para(('条件推导，尚非已观察失败' if m['basis']=='conditional' else '观察范围内的问题链；因果边界见证据')+'；'+('成立前提：'+'；'.join(m['conditions']) if m['conditions'] else ''))]
        o+=['<h3>事实｜现有证据说明什么</h3>']
        for f in n['facts']:o+=['<div class="fact">'+e(f['text'])+' '+refs(f['source_ids'])+'<br><small>'+e(f['locator']+' · '+f.get('evidence_kind',''))+'</small></div>']
        o+=['<h3>问题与政策作用｜为什么出现缺口</h3>'+para(n['problem'])+para(n['policy_attribution_basis'])+'<h3>各参与方希望产品满足什么</h3>'+table(['主体','所需结果','证据性质'],[[e(s['actor']),e(s['need']),e(s['evidence_status'])] for s in n['stakeholders']])+'<h3>现有产品已经满足到哪里</h3>'+table(['现有满足','能力与边界','合法可得性','使用结果与负担'],[[e(s['name']),e(s['capability']),e(s['access']),e(s['effect']+'；'+s['burden'])] for s in n['existing_solutions']])+'<p><b>剩余缺口：</b>'+e(n['remaining_gap'])+'</p><h3>价值与下一判断</h3>'+para(n['value_reason'])+'<p><b>产品干预对象：</b>'+e(n['product_relevance']['object'])+'</p><p><b>不可牺牲的结果：</b>'+e(n['cost_or_tradeoff'])+'</p><p><b>可观察改善：</b>'+e(n['desired_outcome'])+'</p><p class="muted"><b>证据边界：</b>'+e(n['evidence_boundary'])+'</p><p><b>最小下一步：</b>'+e(n['next_validation'])+'</p><p><b>关闭或降级条件：</b>'+e(n['stop_condition'])+'</p><details><summary>提炼依据与竞争解释</summary>'+old.show(n['trace'])+old.show(n['methods'])+'</details></section>']
    held=d.get('held_signals',[])
    o+=['<section id="held"><h2>未纳入政策核心的条目与去向</h2>'+para('包括尚缺证据的研究主题，以及已经具体但未建立政策增量的成熟需求。均保留原记录，不计入本模块核心需求及其优先级。')]
    for h in held:
        if isinstance(h,dict) and h.get('id'):
            o+=['<article id="'+e(h['id'])+'"><h3>'+e(h['id']+' '+h.get('title',''))+'</h3>'+para(h.get('reason',''))]
            if h.get('disposition')=='transfer_to_general_needs':o+=[para('去向：成熟产品需求库；需求本身不因退出MI08而被否定。')]
            if h.get('facts'):
                o+=['<h3>已有事实</h3>']
                for f in h['facts']:o+=['<div class="fact">'+e(f['text'])+' '+refs(f['source_ids'])+'<br><small>'+e(f.get('locator','')+' · '+f.get('evidence_kind',''))+'</small></div>']
            for k,label in [('problem','尚未闭合的问题链'),('current_satisfaction','已有满足'),('candidate_conditional_chain','待查条件链')]:
                if h.get(k):o+=['<p><b>'+label+'：</b>'+e(h[k])+'</p>']
            if h.get('stakeholders'):o+=[table(['主体','希望保留的结果','当前证据'],[[e(s['actor']),e(s['need']),e(s['evidence_status'])] for s in h['stakeholders']])]
            o+=['<p><b>还缺：</b>'+e(h.get('missing_evidence',''))+'</p><p><b>下一证据：</b>'+e(h.get('next_validation',''))+' '+refs(h.get('source_ids',[]))+'</p>']
            if h.get('stop_condition'):o+=['<p><b>停止或转向条件：</b>'+e(h['stop_condition'])+'</p>']
            if h.get('trace'):o+=['<details><summary>竞争解释与证据变化</summary>'+old.show(h['trace'])+'</details>']
            o+=['</article>']
        else:o+=[old.show(h)]
    if not held:o+=[para('本轮无暂存研究主题。')]
    o+=['</section>']
    o+=['<section id="future"><h2>04｜未来政策情景与需求变化</h2>'+para('以下为有条件推导；观察窗口：'+d['scope']['future_horizon']+'。不把情景条件写成已发生结果，也不推定执法概率或商业规模。')+table(['情景与依据','时间窗口','成立前提 / 触发','需求怎样变化','反向情景'],[[e(f['id']+' '+f['title'])+'<br>'+e(f['basis'])+' '+refs(f['source_ids']),e(f['time_horizon']),e(f['assumptions']+'；触发：'+f['trigger']),e(f.get('implication',''))+'<br>'+destinations(f),e(f['counter_scenario'])] for f in d['future_scenarios']])+'</section>']
    o+=['<section id="boundary"><h2>05｜基本要求与不进入核心的条目</h2>'+table(['基本要求','产品对象','为何不算核心创新需求'],[[e(b['id']+' '+b['requirement'])+' '+refs(b['source_ids']),e(b['product_object']),e(b['why_not_core'])] for b in d['baseline_requirements']])+table(['排除或暂存项','处理原因'],[[e(x['signal']),e(x['reason'])] for x in d['exclusions']])+'<h3>各主体覆盖说明</h3>'+old.show(d['coverage'])+'</section>']
    o+=['<section><h2>06｜供后续产品创新使用的简要方向</h2>'+para('仅供后续选题；本报告未完成工程求解、技术验证或产品定义。')+table(['对应需求','简要研究方向'],[[e(n['id']+' '+n['title']),e(n.get('brief_direction') or '暂不提出方向')] for n in d['needs']])+'</section>']
    o+=['<section><h2>07｜证据、方法与执行边界</h2>'+old.show(d['model_uses'])+'<h3>本轮执行情况</h3>'+old.show(d['validation'])+'<details><summary>记录身份与研究计划</summary>'+old.show(d['policy_snapshot'])+old.show(d['plan_ref'])+'</details><button onclick="downloadData()">导出结构化证据与需求 JSON</button></section><section id="sources"><h2>来源索引</h2>']
    for s in d['sources']:
        url=s['url_or_locator'];link='<a href="'+e(url)+'">'+e(s['title'])+'</a>' if url.startswith('https://') else e(s['title'])
        o+=['<article id="'+e(s['id'])+'"><h3>'+e(s['id'])+' · '+link+'</h3><p>'+e(s['read_scope'])+'</p><p class="muted">'+e(s['type']+'；'+s['as_of']+'；'+s['limits'])+'</p></article>']
    o+=['</section><footer>需求的研究价值与证据强度分别判断。完整覆盖指原输入集合；候选缺口不等于可上市产品机会。</footer></main><script type="application/json" id="report-data">'+json.dumps(d,ensure_ascii=False,indent=2).replace('</','<\\/')+'</script><script>function downloadData(){const u=URL.createObjectURL(new Blob([document.getElementById("report-data").textContent],{type:"application/json"}));const a=document.createElement("a");a.href=u;a.download="MI08_policy_product_needs.json";a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)}</script></body></html>']
    return '\n'.join(o)

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['validate','render']);p.add_argument('input');p.add_argument('--out');a=p.parse_args();d=json.loads(Path(a.input).read_text(encoding='utf-8'));errors=validate(d)
    if errors:print(json.dumps({'valid':False,'errors':errors},ensure_ascii=False));raise SystemExit(1)
    if a.action=='render':
        if not a.out:p.error('--out required')
        Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(render(d), encoding='utf-8')
    print(json.dumps({'valid':True,'policies':len(d['policy_coverage']),'needs':len(d['needs']),'scenarios':len(d['future_scenarios']),'held_signals':len(d.get('held_signals',[])),'validation_scope':'structure_and_references_only','legacy':d.get('schema_version')!='policy-product-needs/2.2'},ensure_ascii=False))
if __name__=='__main__':main()
