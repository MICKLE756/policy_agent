#!/usr/bin/env python3
"""Render editorial report content with footnote sources; no online dependencies."""
import argparse,base64,html,json,re
from pathlib import Path
def load(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def h(x):return html.escape(str(x),quote=True)
CSS="""*{box-sizing:border-box}body{margin:0;background:#edf1f3;color:#24333b;font-family:ReportCJK,'Noto Sans CJK SC',sans-serif;font-size:15px;line-height:1.9}a{color:#22627d;text-decoration:none}header{background:#163f53;color:white;padding:56px max(28px,calc((100vw - 1160px)/2));border-bottom:6px solid #bd9e60}.kicker{letter-spacing:3px;font-size:12px;opacity:.75}h1{font-size:34px;font-weight:600;line-height:1.5;margin:15px 0}header p{color:#d5e2e9;font-size:14px}.layout{max-width:1280px;margin:24px auto;display:grid;grid-template-columns:205px minmax(0,1fr);gap:24px;padding:0 22px}nav{align-self:start;position:sticky;top:18px;max-height:94vh;overflow:auto;font-size:13px;background:white;border:1px solid #dce4e8;border-radius:6px;padding:18px}nav a{display:block;padding:8px 0;border-bottom:1px solid #edf1f3}main{min-width:0}.paper{background:white;border:1px solid #dae3e8;border-radius:5px;padding:32px 38px;margin-bottom:22px;scroll-margin-top:18px}h2{color:#163f53;font-size:25px;line-height:1.55;border-bottom:2px solid #c8d9e2;padding-bottom:13px;margin:0 0 22px}h3{color:#245971;font-size:19px;margin:28px 0 12px}h4{font-size:16px;color:#375562;margin:20px 0 8px}p{margin:12px 0 17px}sup{font-size:10px;margin:0 2px}.summary p{font-size:16px}.summary p:first-of-type{font-size:18px}.table-wrap{overflow:auto;border:1px solid #d8e2e7;border-radius:4px;margin:17px 0 23px}table{border-collapse:collapse;width:100%;font-size:13px;min-width:610px}th{background:#e8eff3;color:#23485a;text-align:left;font-weight:600}th,td{padding:12px 14px;vertical-align:top;border-bottom:1px solid #dce5e9;line-height:1.8}tbody tr:nth-child(even){background:#f8fafb}.meta,.note{font-size:12px;color:#687e8a}.note{border-left:3px solid #bfa36a;padding:9px 15px;background:#faf8f2}.forecast{margin:24px 0;padding:16px 20px;border:1px solid #c7dce5;border-radius:6px;background:#fcfdfd}.horizon{border-top:1px solid #e3ebef}.policy{border-top:4px solid #7797a8}.timeline{list-style:none;padding:0;margin:18px 0}.timeline li{display:grid;grid-template-columns:112px 1fr;gap:15px;padding:10px 0;border-bottom:1px solid #e8eef1}.date{color:#2b6079;font-weight:600;font-size:13px}.sources li{margin-bottom:14px;font-size:12px;overflow-wrap:anywhere}.figure{overflow:auto}svg{max-width:100%;height:auto}footer{max-width:1200px;margin:25px auto 40px;color:#748690;text-align:center;font-size:12px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:14px}.diagram{background:#f7fafb;padding:12px;border:1px solid #dce5e9;border-radius:5px}button{padding:7px 12px;border:1px solid #b9cdd7;background:white;border-radius:4px;color:#2b6079;cursor:pointer}@media(max-width:760px){header{padding:30px 22px}h1{font-size:26px}.layout{display:block;padding:0 10px}nav{position:static;max-height:200px;margin-bottom:15px}.paper{padding:23px 19px}h2{font-size:22px}.grid{grid-template-columns:1fr}.timeline li{grid-template-columns:90px 1fr}table{font-size:12px}}@media print{body{background:white;font-size:10pt}.layout{display:block;max-width:none;padding:0}nav,button{display:none}header{background:white;color:#163f53;padding:22px 0}header p{color:#647b88}.paper{border:0;border-radius:0;padding:18px 0;break-before:auto}h2{break-after:avoid}h3,h4{break-after:avoid}tr,.timeline li{break-inside:avoid}.policy{break-before:page}.table-wrap{overflow:visible}table{min-width:0;font-size:9pt}a{color:inherit}footer{display:none}}"""
def render(data,world=None,font=None):
 is_a=data.get('schema_version')=='mi08-policy-world/1.0'
 w=data if is_a else world
 if w is None:raise ValueError('B needs --world')
 if is_a:
  from policy_world import validate
  errors=validate(data)
 else:
  from impact_analysis import validate
  errors=validate(data,w)
 if errors:raise ValueError(errors)
 report=data['report'];sources={s['source_id']:s for s in w['sources']};ev={e['evidence_id']:e for e in w['evidence']};numbers={}
 contexts={c['context_id']:c for c in data.get('context_packets',[])};wnumbers={}
 def context_cite(analysis_ids):
  used=[]
  for dep in data.get('analysis_dependencies',[]):
   if dep['analysis_id'] in analysis_ids and dep['context_id'] not in used:used.append(dep['context_id'])
  out=''
  for cid in used:
   if cid not in wnumbers:wnumbers[cid]=len(wnumbers)+1
   n=wnumbers[cid];out+='<sup><a href="#world-'+str(n)+'">[W'+str(n)+']</a></sup>'
  return out
 def cite(ids):
  out=''
  visited=set()
  for eid in dict.fromkeys(ids):
   if eid not in ev:raise ValueError('unknown citation '+eid)
   sid=ev[eid]['source_id']
   if sid in visited:continue
   visited.add(sid)
   if sid not in numbers:numbers[sid]=len(numbers)+1
   out+='<sup><a href="#source-'+str(numbers[sid])+'" title="'+h(sources[sid]['title'])+'">['+str(numbers[sid])+']</a></sup>'
  return out
 def para(x):
  if isinstance(x,str):return '<p>'+h(x)+'</p>'
  return '<p>'+h(x['text'])+cite(x.get('evidence_ids',[]))+context_cite(x.get('analysis_ids',[]))+'</p>'
 def table(x):
  out='<div class="table-wrap"><table><thead><tr>'+''.join('<th>'+h(y)+'</th>' for y in x['headers'])+'</tr></thead><tbody>'
  for r in x['rows']:
   cells=r.get('cells',[]) if isinstance(r,dict) else r
   refs=r.get('evidence_ids',[]) if isinstance(r,dict) else []
   wc=context_cite(r.get('analysis_ids',[])) if isinstance(r,dict) else ''
   out+='<tr>'+''.join('<td>'+h(y)+(cite(refs)+wc if i==len(cells)-1 else '')+'</td>' for i,y in enumerate(cells))+'</tr>'
  return out+'</tbody></table></div>'
 def content(sec):
  out=''.join(para(x) for x in sec.get('paragraphs',[]))
  if is_a and sec.get('outlook_horizon'):
   key=sec['outlook_horizon'];rows=[]
   conf={'high':'高','medium':'中','low':'低','insufficient':'不足'}
   for o in data.get('policy_outlook',[]):
    q=o[key]
    extra=('方向'+conf[q['direction_confidence']]+' / 时点'+conf[q['timing_confidence']]+'。'+q['confidence_basis']) if key=='short_term' else q['counter_scenario']
    rows.append({'cells':[o['title']+'；'+o['jurisdiction'],q['judgment'],extra],'evidence_ids':q['evidence_ids']})
   out+=table({'headers':['方向与范围','路径判断','置信度与依据' if key=='short_term' else '反向情景'],'rows':rows})
  if is_a and sec.get('relation_block'):
   for r in data.get('policy_relations',[]):
    out+='<h4 id="relation-'+h(r['relation_id'])+'">'+h(r['title'])+'</h4>'+para({'text':r['mechanism']+' '+r['implication'],'evidence_ids':r['evidence_ids']})
    out+=para('成立条件：'+r['conditions']+' 修正条件：'+r['counter_condition'])
  if is_a and sec.get('synthesis_block'):
   fi={f['forecast_id']:f for f in data.get('regulation_outlook',[])}
   for o in data.get('policy_outlook',[]):
    out+='<h4 id="synthesis-'+h(o['outlook_id'])+'">'+h(o['title'])+'</h4>'+para(o['synthesis_delta'])
    out+='<p class="meta">逐法依据：'+' · '.join('<a href="#forecast-'+h(fid)+'">'+h(fi[fid]['title'])+'</a>' for fid in o['input_forecast_ids'])+'</p>'
    for key,label in [('short_term','短期'),('mid_long_term','中长期')]:
     q=o[key];out+=para({'text':label+'：'+q['rule_path']+' '+q['enforcement_path']+' 前提：'+q['conditions']+' 修正信号：'+q['revision_trigger'],'evidence_ids':q['evidence_ids']})
  for t in sec.get('tables',[]):out+=('<h4>'+h(t['title'])+'</h4>' if t.get('title') else '')+table(t)
  for sub in sec.get('subsections',[]):out+='<h3>'+h(sub['title'])+'</h3>'+content(sub)
  return out
 nav='<a href="#summary">摘要</a>';body='<section class="paper summary" id="summary"><h2>摘要</h2>'+''.join(para(x) for x in report.get('executive',[]))+'</section>'
 for sec in report['sections']:
  anchor='section-'+sec['id'];nav+='<a href="#'+anchor+'">'+h(sec['title'])+'</a>';body+='<section class="paper" id="'+anchor+'"><h2>'+h(sec['title'])+'</h2>'+content(sec)+'</section>'
 if is_a:
  body+='<section class="paper" id="policy-register"><h2>政策档案</h2><p>以下按制度与地区展开本报告覆盖的政策。法律、行政指南、具体授权及司法程序分别标明，文件层级不作混同。</p></section>';nav+='<a href="#policy-register">逐项政策档案</a>'
  for i,p in enumerate(data['policies'],1):
   ds=p['dossier'];anchor='policy-'+p['policy_id'];nav+='<a href="#'+anchor+'">'+str(i).zfill(2)+' '+h(ds.get('display_title',p['title']))+'</a>'
   body+='<article class="paper policy" id="'+anchor+'"><div class="kicker">POLICY '+str(i).zfill(2)+'</div><h2>'+h(ds.get('display_title',p['title']))+'</h2><p class="meta">'+h(ds['instrument_type'])+' · '+h(ds['instrument_number'])+' · '+h(p['jurisdiction'])+'</p>'+para({'text':p['current_summary'],'evidence_ids':p.get('summary_evidence_ids',p['evidence_ids'])})
   body+='<h3>政策议题与方向</h3>'+para({'text':p.get('direction_summary',p['topic']),'evidence_ids':p.get('direction_evidence_ids',p['evidence_ids'][:1])})
   body+='<h3>法规状态与核心规定</h3>'+table({'headers':['状态维度','截至研究截点的情况'],'rows':[[n,p[k]] for k,n in [('legislative_status','立法/文件'),('legal_effect_status','法律适用'),('implementation_status','实施准备'),('transition_status','过渡/例外'),('enforcement_status','执行'),('judicial_status','司法')]]})
   for r in ds['requirements']:body+='<h4>'+h(r['title'])+'</h4>'+para({'text':r['detail'],'evidence_ids':r['evidence_ids']})
   body+='<h3>重要节点</h3><ol class="timeline">'
   for r in ds['timeline']:body+='<li><span class="date">'+h(r['date'] or '日期待定')+'</span><div><b>'+h(r['stage'])+'</b> · '+h(r['detail'])+cite(r['evidence_ids'])+'</div></li>'
   body+='</ol><h3>实际执行与司法进展</h3>'
   for r in ds['execution']:body+='<h4>'+h(r['title'])+'</h4>'+para({'text':r['detail'],'evidence_ids':r['evidence_ids']})
   body+='<h3>后续关键节点</h3>'+table({'headers':['待观察节点','对政策状态的意义'],'rows':[{'cells':[r['trigger'],r['consequence']],'evidence_ids':r['evidence_ids']} for r in ds['watch']]})
   if data.get('outlook_contract_version')=='2.0':
    lookup={o['forecast_id']:o for o in data['regulation_outlook']}
    conf={'high':'高','medium':'中','low':'低','insufficient':'不足'}
    status={'change_expected':'预计变化','stable_baseline':'稳定基线','insufficient_signal':'信号不足'}
    basis={'scheduled':'已定安排','official_signal':'官方推进信号','conditional_inference':'条件研判'}
    body+='<h3>本法规未来趋势研判</h3><p class="note">'+h(p['outlook_scope'])+'</p>'
    for fid in p['regulation_outlook_ids']:
     f=lookup[fid];body+='<section class="forecast" id="forecast-'+h(fid)+'"><h4>'+h(f['title'])+' · '+status[f['outlook_status']]+'</h4>'
     body+=para({'text':'当前基线：'+f['baseline']['statement'],'evidence_ids':f['baseline']['evidence_ids']})
     allrefs=list(dict.fromkeys(f['short_term']['evidence_ids']+f['mid_long_term']['evidence_ids']))
     body+=para({'text':'推动因素：'+'；'.join(f['drivers'])+'。主要阻力：'+'；'.join(f['barriers']), 'evidence_ids':allrefs})
     for key,label in [('short_term','短期：未来1—2年'),('mid_long_term','中长期：第3—5年')]:
      q=f[key];body+='<div class="horizon"><h4>'+label+' · '+h(q['window'])+'</h4>'
      body+=para({'text':q['judgment'],'evidence_ids':q['evidence_ids']})
      rows=[['状态演变',q['from_state']+' → '+q['to_state']],['规则路径',q['rule_path']],['执行路径',q['enforcement_path']],['成立条件',q['conditions']],['反向/延迟情景',q['counter_scenario']],['修正判断的信号',q['revision_trigger']],['判断依据与置信度',basis[q['basis_type']]+'；方向'+conf[q['direction_confidence']]+' / 时点'+conf[q['timing_confidence']]+'。'+q['confidence_basis']]]
      body+=table({'headers':['分析维度','本法规判断'],'rows':rows})+'</div>'
     body+='</section>'
    ids=p.get('outlook_ids',[])
    if ids:
     titles={o['outlook_id']:o['title'] for o in data['policy_outlook']}
     body+='<p class="meta">关联综合趋势：'+' · '.join('<a href="#synthesis-'+h(oid)+'">'+h(titles[oid])+'</a>' for oid in ids)+'</p>'
   elif p.get('outlook_ids'):
    lookup={o['outlook_id']:o for o in data.get('policy_outlook',[])}
    body+='<h3>未来政策路径（历史综合引用）</h3>'
    for oid in p['outlook_ids']:
     o=lookup[oid];body+='<h4>'+h(o['title'])+'</h4>'+table({'headers':['窗口','方向判断','修正条件'],'rows':[{'cells':[o[k]['window'],o[k]['judgment'],o[k]['revision_trigger']],'evidence_ids':o[k]['evidence_ids']} for k in ['short_term','mid_long_term']]})
   elif p.get('outlook_status'):
    st=p['outlook_status'];body+='<h3>未来政策路径</h3>'+para({'text':st['reason'],'evidence_ids':st.get('evidence_ids',[])})
   body+='</article>'
 body+='<section class="paper" id="method"><h2>研究范围与说明</h2>'+''.join(para(x) for x in report.get('limitations',[]))+'</section>';nav+='<a href="#method">研究范围与说明</a><a href="#sources">参考资料</a>'
 if wnumbers:
  body+='<section class="paper" id="world-models"><h2>引用的专题研究</h2>'
  for cid,n in wnumbers.items():
   c=contexts[cid];body+='<h3 id="world-'+str(n)+'">W'+str(n)+' · '+h(c.get('artifact_name',c['module']))+'</h3><p class="meta">版本 '+h(c.get('artifact_version') if c.get('artifact_version') is not None else '未提供')+' · 数据截止 '+h(c.get('source_data_end') or '未确认')+' · 适用 '+h(c['applicability'])+'</p><p>'+h(c['read_scope'])+'</p><p>'+h(c['limitations'])+'</p>'
  body+='</section>';nav+='<a href="#world-models">引用的专题研究</a>'
 body+='<section class="paper" id="sources"><h2>参考资料</h2><ol class="sources">'
 for sid,n in sorted(numbers.items(),key=lambda z:z[1]):
  s=sources[sid];body+='<li id="source-'+str(n)+'"><a target="_blank" rel="noopener" href="'+h(s['url'])+'">'+h(s['title'])+'</a>。'+h(s['publisher'])+'；发布 '+h(s.get('published_at') or '未标注')+'；读取 '+h(s.get('accessed_at') or '')+'。'+h(s.get('read_scope',s.get('content_summary','')))+'</li>'
 body+='</ol></section>'
 css=CSS
 if font:css="@font-face{font-family:ReportCJK;src:url(data:font/woff;base64,"+base64.b64encode(Path(font).read_bytes()).decode()+") format('woff');}"+css
 date=data['snapshot']['as_of'] if is_a else data['run']['as_of']
 subtitle=report.get('subtitle','政策研究 · '+('08.1—08.3' if is_a else '08.4—08.6'))
 return '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+h(report['title'])+'</title><style>'+css+'</style></head><body><header><div class="kicker">MARKET INTELLIGENCE / MI08</div><h1>'+h(report['title'])+'</h1><p>'+h(subtitle)+'<br>研究截至 '+h(date)+' · 北京时间</p><button onclick="window.print()">打印 / 保存PDF</button></header><div class="layout"><nav>'+nav+'</nav><main>'+body+'</main></div><footer>MI08 · '+h(date)+' · 政策资料与条件研判按来源及适用范围理解</footer></body></html>'
def main():
 p=argparse.ArgumentParser();p.add_argument('input');p.add_argument('--world');p.add_argument('--out',required=True);p.add_argument('--font-file');a=p.parse_args();d=load(a.input);out=render(d,load(a.world) if a.world else None,a.font_file);Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(out,encoding='utf-8');print(json.dumps({'out':a.out,'bytes':len(out.encode())},ensure_ascii=False))
if __name__=='__main__':main()

