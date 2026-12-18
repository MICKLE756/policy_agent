"""Generate casebook from persisted cases; source facts separated from VIS design interpretation."""
from pathlib import Path
import json, copy, argparse
from learn import Store, BASE
from render import render_report

def main():
 p=argparse.ArgumentParser();p.add_argument('--store',default=str(BASE/'learning/store'));p.add_argument('--output',default=str(BASE/'preview/VIS_案例研究库.html'));p.add_argument('--json-output',default=str(BASE/'examples/casebook.json'));a=p.parse_args()
 cases=list(Store(a.store).state()['cases'].values());g=json.loads((BASE/'examples/gallery.json').read_text());demos={c['kind']:c for x in g['groups'] for c in x['components']}
 result={'title':'VIS｜优秀知识表达案例研究库','subtitle':'外部原始案例、方法规范及内部反馈 · 原始来源事实与可迁移设计规律分离 · 首批研究 2026-12-05 · 候选经典案例须独立审核','sources':{},'groups':[]}
 for c in cases:
  i=c['case_id'];source=i+'-source';result['sources'][source]={'label':c['publisher']+'｜'+c['locator'],'url':c.get('source_url','')}
  status={'candidate':'待独立复审','reference_approved':'参考通过','classic_approved':'经典通过','revise':'待整改','reject':'排除'}[c['status']]
  components=[{'id':i+'-fact','kind':'table','title':'原始案例如何表达知识','caption':c['qualification']+'；查阅原始出处可核实。','status':'observed','refs':[source],'data':{'headers':['原始出处观察','设计归纳（VIS）'],'rows':[[c['source_observation'],c['design_pattern']]]},'wide':True}]
  kind=c['demo'];v=None
  if kind=='owid':
   v={'kind':'pairs','title':'仅以来源中明确的两个世界平均值做对照','status':'observed','refs':[source],'caption':'来源网页报告的近似值（1900年、2023年）；并非原始完整曲线。','data':{'items':[{'label':'世界平均期望寿命','start':32,'end':73,'start_label':'1900年（约）','end_label':'2023年（约）','unit':'岁','delta':'约 +41岁'}]},'wide':True}
  elif kind=='nist':
   x=[49.6,47.6,49.9,51.3,47.8,51.2,52.6,52.4,53.6,52.1];mean=sum(x)/len(x);mr=sum(abs(b-a) for a,b in zip(x,x[1:]))/(len(x)-1);w=3*mr/1.128
   v={'kind':'control_chart','title':'复算教学例：10批个体值与移动极差估计控制限','status':'observed','refs':[source],'caption':'根据 NIST 教材原始10个数值复绘。中心线50.81；控制限约45.816、55.804。教学例，不是企业实测，也不能据10批确认长期过程稳定。','data':{'labels':[str(j) for j in range(1,11)],'values':x,'lower':mean-w,'center':mean,'upper':mean+w,'limit_basis':'均值±3×平均移动极差/1.128；独立个体值教学例','unit':'流量（原例未注明物理单位）'},'wide':True}
  elif kind=='reference':
   v=copy.deepcopy(demos['small_multiples']);v['title']='同一时间轴中重复共同参考序列';v['data']['reference']={'label':'共同参考','values':[28,28,29,30,31],'basis':'合成示例：相同测量口径与时间'};v['caption']='自主构造的教学数据；不是 ONS 原始图或数据。灰色虚线为相同参考值；各分面共同量纲。';v['wide']=True
  elif kind!='none':
   v=copy.deepcopy(demos[kind]);v['title']='可迁移组件示例｜'+v['title'];v['caption']='合成示例，不是原始案例数据；演示表达思想。'+v['caption'];v['wide']=True
  if v:
   v['id']=i+'-example';components.append(v)
  if c['kind']=='failure':typ='失败模式'
  else:typ={'publication':'原始公开案例','method':'专业方法规范','internal':'内部实际案例'}[c['kind']]
  result['groups'].append({'id':i,'title':c['title'],'intro':typ+' · '+status+' · '+c['publisher']+' · '+c['access_date'],'components':components,'conclusion':c['proposed_action'],'boundary':c['limitations'],'details':[{'label':'证据状态','detail':c['qualification']},{'label':'可迁移组件','detail':'、'.join(c['components'])},{'label':'原始出处','detail':c.get('source_url') or c.get('artifact_name','')+' SHA256: '+c.get('artifact_sha256','')},{'label':'版权与数据保真','detail':c['rights']}]})
 Path(a.json_output).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');Path(a.output).write_text(render_report(result),encoding='utf-8');print(f'cases={len(cases)} components={sum(len(g["components"]) for g in result["groups"])}')
if __name__=='__main__':main()
