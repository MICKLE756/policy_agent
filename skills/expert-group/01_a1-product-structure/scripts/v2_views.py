"""Readable v2 audit views. No inference or classification is performed here."""
import json
from html import escape as e
STATE={'known':'已披露','unknown':'未知','conflict':'冲突','not_applicable':'不适用'}
LEVEL={'system':'整机','subsystem':'子系统','variant':'变体'}
MATCH={'confirmed':'满足本层定义','conditional':'条件匹配','evidence_missing':'证据不足','rejected':'不匹配','combination':'组合'}
DEC={'existing_instance':'已有实例','variant':'变体','new_subplatform':'新子平台候选','new_system':'新整机原型','combination':'平台组合','insufficient_evidence':'证据不足','revise_taxonomy':'修订分类'}
def table(headers,rows):
 return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+e(str(x))+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+e(str(x))+'</td>' for x in r)+'</tr>' for r in rows)+'</tbody></table></div>'
def views(d):
 sm={s['id']:s['name'] for s in d['samples']};pm={p['id']:p['name'] for p in d['prototypes']};em={x['id']:x['name'] for x in d['entities']}
 def names(ids,m):return '；'.join(m.get(x,x) for x in ids)
 result='<section class="panel"><h2>本轮结果总览</h2><p>'+str(len(d['samples']))+'个方案样本 · '+str(len(d['dimensions']))+'个必查维度 · '+str(len(d['relations']))+'条结构关系 · '+str(len(d['cards']))+'张代表图证卡</p><p>'+e(d['coverage']['summary'])+'</p><p>字段、匹配和图证均可展开追溯。上方导航可直接查看结构卡；正文名称优先，编号仅作关联。</p></section><section class="panel"><h2>本轮分层分类与匹配</h2><p>按必要关系逐例比较；未运行统计聚类。整机、子系统及父子类不能相加为独立行业平台数。</p>'
 result+=table(['层级','平台名称','必要关系','存在性／独立性','典型性／采用'],[[LEVEL[p['level']],p['name'],'；'.join(p['required_relations']),p['assessments']['existence']+'；'+p['assessments']['independence'],p['assessments']['typicality']+'；'+p['assessments']['adoption']] for p in d['prototypes']])
 result+='<details><summary>逐样本：已确认到哪一层</summary>'+table(['样本','匹配平台','判断','依据与缺口'],[[sm[x['sample_id']],pm[x['prototype_id']],MATCH[x['status']],x['reason']+('；待补：'+'；'.join(x['missing_relations']) if x['missing_relations'] else '')] for x in d['matches']])+'</details></section>'
 result+='<section class="panel"><h2>分类边界与未匹配处理</h2>'+table(['样本','决策','解释','下一步'],[[names(x['sample_ids'],sm),DEC.get(x['decision'],x['decision']),x['reason'],x['next_action']] for x in d['classification_decisions']])+'</section>'
 result+='<section class="panel"><h2>维度覆盖与字段证据</h2><p>“已披露”只指表内的限定陈述，不代表该维度的全部细节已知。未知不等于没有该组件。</p>'+table(['维度','已披露','未知','冲突','不适用'],[[x['name']]+[d['coverage']['dimension_counts'][x['id']][k] for k in STATE] for x in d['dimensions']])
 for s in d['samples']:
  result+='<details><summary>'+e(s['name'])+' · '+e(s['unit_type'])+'</summary>'+table(['维度','值','状态','性质／置信度','证据定位与判断边界'],[[x['name'],s['facets'][x['id']]['value'] or '待补',STATE[s['facets'][x['id']]['state']],s['facets'][x['id']]['kind']+' / '+s['facets'][x['id']]['confidence'],s['facets'][x['id']]['locator']+'；'+s['facets'][x['id']]['reason']] for x in d['dimensions']])+'</details>'
 result+='</section><section class="panel"><h2>结构关系与运行记录</h2><details><summary>组件关系：供液、接触、控制和电连接</summary>'+table(['样本','组件起点','关系','组件终点','条件','身份／置信度','证据'],[[sm[x['sample_id']],em[x['from_id']],x['predicate']+('（原文：'+x['source_label']+'）' if x.get('source_label') else ''),em[x['to_id']],x.get('condition',''),x['kind']+' / '+x['confidence'],'；'.join(x['source_ids'])+'；'+x['locator']] for x in d['relations']])+'</details>'+table(['节点','输入','实际输出','未解决'],[[r['id'],'；'.join(r['inputs']),'；'.join(r['outputs']),'；'.join(r['gaps'])] for r in d['runs']])+'</section>'
 return result

FLOW={'liquid':'液路','air':'气路','pressure_balance':'压力平衡','power':'电源','heat':'热','information':'信息'}
FST={'sample_supported':'样本支持','partially_supported':'部分支持','generic_assumption':'通用假设','unknown':'未知'}
AP={'yes':'适用','no':'不适用','conditional':'条件适用'}
def v21_views(d):
 """v2.1 sections: contracts, computed matches, flows, tasks/states, CTQ focus, peer candidates, legacy map, peers."""
 sm={s['id']:s['name'] for s in d['samples']};pm={p['id']:p['name'] for p in d['prototypes']}
 def pn(i):return pm.get(i,i)+'（'+i+'）'
 r=''
 for c in d.get('platform_contracts',[]):
  sr=c['subsystem_rules']
  r+='<section class="panel"><h2>平台合约 '+e(c['id'])+' v'+e(c['version'])+'：'+e(c['name'])+'</h2><p>下游各库只引用本合约ID与版本，不各自重写目标平台。整机：'+e(pn(c['system_id']))+'</p>'
  r+=table(['规则','子系统','理由'],[[k,pn(x['id'])+(''.join(' 或 '+pn(y) for y in x.get('alt_ids',[]))),x['reason']] for k in ['required','allowed','excluded'] for x in sr[k]])
  r+=table(['合约轴','取值'],[[k,json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v] for k,v in c['axis_values'].items()])
  r+=table(['锚样本','相似','差异'],[[sm[a['sample_id']],a['similarity'],a['difference']] for a in c['anchor_samples']])
  r+='<p><b>结构未知：</b>'+e('；'.join(c['unknowns']))+'</p><p><b>引用方：</b>'+e('；'.join(k+'→'+v for k,v in c['downstream_refs'].items()))+'</p></section>'
 cs={'confirmed':0,'conditional':0,'evidence_missing':0,'not_computable':0}
 for m in d['matches']:cs[m['computed']['status']]=cs.get(m['computed']['status'],0)+1
 r+='<section class="panel"><h2>必要关系的计算核对</h2><p>compute_matches按受控角色、谓词与字段原子逐例核算：满足 '+str(cs['confirmed'])+' · 条件 '+str(cs['conditional'])+' · 证据不足 '+str(cs['evidence_missing'])+'。只由“未提及”满足的否定条件封顶为条件匹配；由标签推出的关系不计入。</p>'
 r+='<details open><summary>人工与计算分歧的裁决</summary>'+table(['样本','平台','人工','计算','裁决','最终','理由'],[[x['sample_id'],pn(x['prototype_id']),x['human'],x['computed'],x['decision'],x['final'],x['reason']] for x in d['coverage'].get('match_adjudications',[])]+[[sm[x['sample_id']],pn(x['prototype_id']),x['human'],x['computed'],'接受分歧' if x.get('accepted') else '待裁决','—',x.get('reason','')] for x in d['coverage'].get('match_disagreements',[])])+'</details>'
 r+='<details><summary>逐例核算明细</summary>'+table(['样本','平台','人工','计算','已满足','缺失'],[[sm[m['sample_id']],pn(m['prototype_id']),MATCH.get(m['status'],m['status']),MATCH.get(m['computed']['status'],m['computed']['status']),'；'.join(m['computed']['satisfied']),'；'.join(m['computed']['missing'])] for m in d['matches']])+'</details></section>'
 rows=[];trows=[]
 for p in d['prototypes']:
  for f in p.get('flow_templates',[]):rows.append([pn(p['id']),FLOW[f['flow']],' → '.join(f['chain']),'；'.join(f['interfaces']),FST[f['status']],'、'.join(f['supported_by']) or '无',f.get('note','')])
  for t in p.get('user_tasks',[]):trows.append([pn(p['id']),'任务',t['task'],AP[t['applies']],t['basis']])
  for t in p.get('product_states',[]):trows.append([pn(p['id']),'状态',t['state'],AP[t['applies']],t['basis']])
 r+='<section class="panel"><h2>流程路径模板</h2><p>链条只用受控角色；样本未披露的环节标“未知”，不由品类补全。这些是机理库通路槽位、失效库故障树结构和A2场景条件的入口。</p>'+table(['平台','流','链条','界面','状态','支持样本','说明'],rows)+'</section>'
 r+='<section class="panel"><h2>用户任务与产品状态</h2><p>A2据此决定旅程任务与CTQ适用性，不再由“开放式／封闭式”名称推断。</p>'+table(['平台','类型','代码','适用','依据'],trows)+'</section>'
 cf=d['coverage'].get('ctq_focus')
 if cf:r+='<section class="panel"><h2>问题导向补证：'+e(cf['ctq_name'])+'</h2><p>'+e(cf['note'])+'</p>'+table(['维度','已披露','未知','冲突','不适用'],[[k]+[v.get(s,0) for s in STATE] for k,v in cf['counts'].items()])+'</section>'
 pc=[p for p in d['prototypes'] if p.get('origin')=='peer_candidate']
 if pc:r+='<section class="panel"><h2>技术树导入的候选子系统</h2><p>在A1有样本支持前不得确认，也不计入平台数。</p>'+table(['ID','名称','维度','必要关系','理由'],[[p['id'],p['name'],p['subsystem'],'；'.join(p['required_relations']),p['reason']] for p in pc])+'</section>'
 if d.get('legacy_option_map'):r+='<section class="panel"><h2>旧选项T01–T10映射</h2>'+table(['旧ID','旧名称','新平台','决定','说明'],[[x['old_id'],x['old_name'],'；'.join(pn(i) for i in x['new']) or '—',x['decision'],x['note']] for x in d['legacy_option_map']])+'</section>'
 r+='<section class="panel"><h2>同级输入与回写（第'+str(d.get('round'))+'轮）</h2>'+table(['专家','快照','产出轮次','用途','改变判断'],[[x['expert'],x['snapshot_id'],x['produced_in_round'],x['used_for'],'是' if x['changed_judgment'] else '否'] for x in d.get('peer_inputs',[])])
 r+=table(['ID','回写给','对象','建议','状态'],[[x['id'],x['target_expert'],'；'.join(x['object_ids']),x['proposal'],x['status']] for x in d.get('writebacks',[])])+'</section>'
 return r
