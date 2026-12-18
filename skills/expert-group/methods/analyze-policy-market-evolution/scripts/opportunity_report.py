#!/usr/bin/env python3
"""Render full MI08-B product opportunity report with inline definitions and evidence."""
import argparse,csv,html,json
from pathlib import Path
from formal_report import CSS
from opportunity_analysis import validate,load
def h(x):return html.escape(str(x),quote=True)
def show(x):
 if x is None:return '待测 / 未提供'
 if isinstance(x,bool):return '是' if x else '否'
 if isinstance(x,dict):return '<br>'.join('<b>'+h(k)+'：</b>'+show(v) for k,v in x.items())
 if isinstance(x,list):return '<br>'.join(show(v) for v in x) or '无'
 return h(x)
def render(d):
 sources={s['source_id']:s for s in d['sources']};claims={c['claim_id']:c for c in d['claims']};numbers={sid:i+1 for i,sid in enumerate(sources)}
 def evidence_items(ids,summary=None):
  labels={'fact':'事实 / 来源陈述','insight':'分析洞察','mechanism':'机理解释','hypothesis':'待验证假设'}
  items=[{'性质':labels[claims[cid]['nature']],'依据':claims[cid]['text'],'适用范围':claims[cid]['scope'],'限制':claims[cid]['limitations']} for cid in ids]
  return {'依据摘要':summary,'逐条性质与边界':items} if summary else items
 def cite(ids):
  sids=list(dict.fromkeys(sid for cid in ids for sid in claims[cid]['source_ids']))
  return ''.join('<sup><a href="#source-'+str(numbers[s])+'">['+str(numbers[s])+']</a></sup>' for s in sids)
 def para(p):
  if isinstance(p,str):return '<p>'+h(p)+'</p>'
  return '<p>'+show(p['text'])+cite(p.get('claim_ids',[]))+'</p>'
 def table(headers,rows):
  out='<div class="table-wrap"><table><thead><tr>'+''.join('<th>'+h(v)+'</th>' for v in headers)+'</tr></thead><tbody>'
  for row in rows:
   vals=row.get('cells',[]) if isinstance(row,dict) else row;ids=row.get('claim_ids',[]) if isinstance(row,dict) else []
   out+='<tr>'+''.join('<td>'+show(v)+(cite(ids) if i==len(vals)-1 else '')+'</td>' for i,v in enumerate(vals))+'</tr>'
  return out+'</tbody></table></div>'
 def fields(obj,labels):return table(['定义项','内容'],[[label,obj.get(key)] for key,label in labels])
 def content(sec):
  s=''.join(para(p) for p in sec.get('paragraphs',[]))
  for t in sec.get('tables',[]):s+='<h4>'+h(t.get('title',''))+'</h4>'+table(t['headers'],t['rows'])
  for sub in sec.get('subsections',[]):s+='<h3>'+h(sub['title'])+'</h3>'+content(sub)
  return s
 rp=d['report'];nav='<a href="#summary">摘要与优先判断</a>';body='<section class="paper summary" id="summary"><h2>摘要与优先判断</h2>'+''.join(para(p) for p in rp['executive'])+'</section>'
 for sec in rp['sections']:
  sid=sec['id'];nav+='<a href="#s-'+sid+'">'+h(sec['title'])+'</a>'
  body+='<section class="paper" id="s-'+sid+'"><h2>'+h(sec['title'])+'</h2>'+content(sec)
  if sid=='08.4':
   if d.get('discovery'):
    disc=d['discovery']
    body+='<h3>新增证据如何改变判断</h3>'+table(['研究问题','原判断','新增依据：性质、适用与限制','新判断 / 产品选择影响'],[{'cells':[next((q['question'] for q in disc['questions'] if q['question_id']==u['question_id']),u['question_id']),u['prior_position'],evidence_items(u['claim_ids'],u.get('evidence_summary')),{'新判断':u['new_position'],'选择影响':u['decision_consequence']}],'claim_ids':u['claim_ids']} for u in disc['updates']])
    body+='<h3>分支筛选与未升级方向</h3>'+table(['方向','政策增量 / 原有基线','阶段判断','依据'],[{'cells':[b['proposition'],{'政策增量':b['policy_delta'],'原有基线':b['baseline']},{'promote':'重点研究','research_only':'研究线索','reject':'不推进'}[b['disposition']],b['reason']],'claim_ids':b['claim_ids']} for b in disc['branches']])
   body+='<h3>政策变化与需求缺口</h3>'+table(['政策变化','目标与规则','执行与未来','设计变量'],[{'cells':[x['title'],{'目标':x['goal'],'规则':x['rule']},{'执行':x['execution'],'未来':x['future']},x['design_variables']],'claim_ids':x['claim_ids']} for x in d['policy_changes']])
   body+=table(['需求缺口','目标成年群体与场景','当前解与满足程度','新增负担 / 替代解释'],[{'cells':[x['title'],{'群体':x['adult_segment'],'场景':x['scenario']},{'当前方案':x['current_solution'],'满足程度':x['baseline_satisfaction']},{'代价':x['sacrifice'],'竞争解释':x['alternative_explanation']}],'claim_ids':x['claim_ids']} for x in d['gaps']])
   for m in d['mechanisms']:
    body+='<h4>'+h(m['title'])+'</h4><p><b>机理解释 / 待检验：</b>'+show(m['chain'])+cite(m['claim_ids'])+'</p><p class="note">竞争解释：'+show(m['alternative_explanation'])+'；传导时滞：'+show(m['lag'])+'；反证：'+show(m['falsifier'])+'</p>'
   body+='<h3>竞争者适应与监管后续反应</h3>'+table(['情景与性质','保留的价值 / 改变的属性','采用条件与监管回应','观察信号与企业应对'],[{'cells':[{'情景':x['title'],'性质':{'legal_innovation':'合法创新','interpretation_uncertain':'解释待定','explicitly_illegal':'明确违规','hypothesis':'待验证假设'}[x['classification']]},{'保留价值':x['retained_value'],'改变属性':x['changed_attribute']},{'采用条件':x['adoption_conditions'],'监管回应':x['regulator_response']},{'观察信号':x['signals'],'企业应对':x['company_response']}],'claim_ids':x['claim_ids']} for x in d['competitor_scenarios']])
  if sid=='08.5':
   body+='<h3>产品配置的选择空间</h3>'+table(['维度','候选实现','为什么影响决策'],[{'cells':[x['dimension'],x['options'],x['reason']],'claim_ids':x['claim_ids']} for x in d['design_space']])
   body+='<h3>候选配置与当前产品比较</h3>'+table(['候选','配置','预期获益与代价','当前基准 / 工程与法律条件'],[{'cells':[x['title'],x['configuration'],{'获益':x['benefit'],'代价':x['sacrifice']},{'与基准比较':x['baseline_comparison'],'工程条件':x['engineering_conditions'],'法律状态':x['legal_status']}],'claim_ids':x['claim_ids']} for x in d['candidates']])
   ordered=sorted(d['opportunities'],key=lambda o:{'promote':0,'research_only':1,'reject':2}.get(o.get('discovery_basis',{}).get('gate','promote'),1))
   if d.get('discovery'):
    count=sum(o.get('discovery_basis',{}).get('gate')=='promote' for o in ordered)
    body+='<p class="note">本轮重点研究候选：'+str(count)+'项。研究线索单独标注，其产品定义仅用于验证，尚未通过重点机会门槛。</p>'
   for i,o in enumerate(ordered,1):
    gate=o.get('discovery_basis',{}).get('gate','promote');label={'promote':'重点研究','research_only':'研究线索','reject':'不推进'}[gate]
    anchor='opportunity-'+o['opportunity_id'];nav+='<a href="#'+anchor+'">'+label+str(i)+' · '+h(o['title'])+'</a>'
    body+='<article class="opportunity" id="'+anchor+'"><div class="kicker">'+label+' '+str(i).zfill(2)+(' / 配套能力' if o['kind']=='能力或平台' else ' / 产品方向')+'</div><h3>'+h(o['title'])+'</h3><p class="meta">'+h(label)+' · '+h(o['kind'])+' · '+h({'hypothesis':'机会假设','validation_candidate':'优先验证候选','conditional':'条件成立','established':'已有支持','rejected':'不支持'}[o['status']])+' · '+h(o['novelty_reference'])+'</p>'
    body+='<p><b>为何现在：</b>'+show(o['why_now'])+cite(o['claim_ids'])+'</p><p><b>选择依据：</b>'+show(o['selection_reason'])+'</p><p class="note"><b>政策反事实：</b>'+show(o['counterfactual'])+'<br><b>硬约束：</b>'+show(o['hard_constraints'])+'</p>'
    if o.get('discovery_basis'):
     b=o['discovery_basis'];body+='<h4>本轮新增认识与政策贡献</h4>'+fields(b,[('baseline_expectation','原有认识'),('new_information','本轮新增认识'),('policy_delta','政策增量'),('selection_effect','改变了什么选择'),('remaining_explanation','尚存竞争解释')])+ '<p class="note">发现判断：'+{'promote':'重点研究候选','research_only':'研究线索，尚未升级','reject':'不推进'}[b['gate']]+cite(b['claim_ids'])+'</p>'
    pd=o['product_definition']
    body+=fields(pd,[('target_user','目标用户与购买方'),('scenario','使用场景'),('job','待完成任务'),('value_proposition','核心价值'),('configuration','产品配置'),('non_goals','本次不包含'),('benchmark','对比基准'),('legal_boundary','适用与合规边界'),('tradeoffs','代价与取舍')])
    body+='<h4>可测指标与验证口径</h4>'+table(['指标','定义','当前基线','目标 / 状态','验证方法'],[{'cells':[m['metric'],m['definition'],m['baseline'],{'目标':m['target'],'状态':{'legal_limit':'法定阈值','measured':'已有测量','proposed':'项目暂定','to_measure':'待测'}[m['target_status']]},m['verification']],'claim_ids':m['claim_ids']} for m in pd['ctqs']])
    body+='<h4>跨情景表现</h4>'+table(['情景','判断','依据'],[[next(s['title'] for s in d['scenarios'] if s['scenario_id']==a['scenario_id']),{'holds':'情景内机制成立（待验证）','conditional':'有条件成立','fails':'不成立','unknown':'未知'}[a['result']],a['reason']] for a in o['scenario_assessment']])
    body+='<h4>下一步验证与改变决策的条件</h4>'+table(['待回答问题','方法','决策规则','需要的输入'],[[v['question'],v['method'],v['decision_rule'],v['required_inputs']] for v in o['validation']])
    body+='<p class="note"><b>何时推翻这个机会：</b>'+show(o['refutation'])+'</p></article>'
  if sid=='08.6':
   body+='<h3>产品与能力布局</h3>'+table(['层级与优先级','行动与交付物','推进触发','停止条件与能力缺口'],[[p['layer']+' / '+p['priority'],{'行动':p['action'],'交付物':p['deliverable']},p['trigger'],{'停止条件':p['stop_condition'],'能力缺口':p['capability_gap']}] for p in d['portfolio']])
   body+='<h3>需要补齐的决策证据</h3>'+table(['问题','责任领域','优先级与状态'],[[p['question'],p['target'],p['priority']+' / '+p['status']] for p in d['research_requests']])
  body+='</section>'
 body+='<section class="paper" id="limitations"><h2>研究范围与证据边界</h2>'+''.join(para(p) for p in rp['limitations'])+'<p>指标状态：legal_limit 为法规值；measured 为已有测量；proposed 为项目暂定目标；to_measure 为待测。机会状态代表证据与验证阶段，不代表产品已获上市许可。</p></section>';nav+='<a href="#limitations">范围与证据边界</a><a href="#sources">参考资料</a>'
 body+='<section class="paper" id="sources"><h2>参考资料</h2><ol class="sources">'
 for sid,s in sources.items():
  source_title=('<a href="'+h(s['url'])+'" target="_blank" rel="noopener">'+h(s['title'])+'</a>') if str(s['url']).startswith(('https://','http://')) else h(s['title'])+'（用户资料；版本见输入清单）'
  body+='<li id="source-'+str(numbers[sid])+'">'+source_title+'。'+h(s['publisher'])+'；发布 '+h(s['published_at'] or '未标注')+'；读取 '+h(s['retrieved_at'])+'。读取范围：'+h(s['read_scope'])+'。边界：'+h(s['limitations'])+'</li>'
 body+='</ol></section>'
 css=CSS+' .opportunity{border-top:4px solid #b59b65;margin:34px 0 12px;padding-top:20px;scroll-margin-top:20px} .opportunity h3{font-size:23px;margin:6px 0 12px}td{overflow-wrap:anywhere} .paper p{max-width:90ch}@media print{.opportunity{break-before:page}}'
 return '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+h(rp['title'])+'</title><style>'+css+'</style></head><body><header><div class="kicker">MARKET INTELLIGENCE / MI08-B</div><h1>'+h(rp['title'])+'</h1><p>'+h(rp['subtitle'])+'<br>研究截至 '+h(d['run']['as_of'])+' · '+h(d['run']['scope'])+'</p><button onclick="window.print()">打印 / 保存 PDF</button></header><div class="layout"><nav>'+nav+'</nav><main>'+body+'</main></div><footer>政策驱动的产品机会与定义 · 研究判断与待验证假设分别理解</footer></body></html>'
def main():
 p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('--out',required=True);p.add_argument('--evidence-csv');a=p.parse_args();d=load(a.input);base=Path(a.input).parent;ws=[]
 for pi in d['policy_inputs']:
  wp=Path(pi['path']);wp=wp if wp.is_absolute() else base/wp;ws.append(load(wp))
 v=validate(d,ws)
 if not v['ok']:raise ValueError(v['errors'])
 out=Path(a.out);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(render(d),encoding='utf-8')
 if a.evidence_csv:
  with open(a.evidence_csv,'w',encoding='utf-8-sig',newline='') as f:
   writer=csv.writer(f);writer.writerow(['claim_id','nature','text','scope','source_ids','source_urls','limitations'])
   sm={s['source_id']:s for s in d['sources']}
   for c in d['claims']:writer.writerow([c['claim_id'],c['nature'],c['text'],json.dumps(c['scope'],ensure_ascii=False),';'.join(c['source_ids']),';'.join(sm[s]['url'] for s in c['source_ids']),c['limitations']])
 print(json.dumps({'out':str(out),'bytes':out.stat().st_size,'opportunities':len(d['opportunities']),'validation':v},ensure_ascii=False))
if __name__=='__main__':main()
