from pathlib import Path
import json,copy,hashlib,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[4]/'skills'/'legacy'/'insight-visualization'/'scripts'))
from jsonschema import validate as json_validate
from render import render_report,Renderer,KINDS,CHARTS
from adapt_mi09 import adapt
B=Path(__file__).resolve().parents[4]/'skills'/'legacy'/'insight-visualization';load=lambda x:json.loads((B/x).read_text());g=load('examples/gallery.json');schema=load('references/report.schema.json');json_validate(g,schema);cs={c['kind']:c for gr in g['groups'] for c in gr['components']};assert len(cs)==60==len(KINDS);assert set(cs)==set(KINDS);r=Renderer({});assert all(r.component(c) for c in cs.values());assert len(r.plots)==37
checks=[]
def reject(kind,mutate):
 c=copy.deepcopy(cs[kind]);mutate(c)
 try:Renderer({}).component(c)
 except (ValueError,KeyError,TypeError,IndexError,AssertionError) as ex:checks.append({'case':kind,'rejected':True,'reason':str(ex)[:150]});return
 raise AssertionError('accepted invalid input '+kind)
reject('bar',lambda c:c.update(kind='not_real'));reject('bar',lambda c:c.update(status='observed'));reject('bar',lambda c:c.update(refs=['nope']));reject('bar',lambda c:c['data']['values'].append(99));reject('bar',lambda c:c['data']['values'].__setitem__(0,float('nan')));reject('line',lambda c:c['data'].update(domain=[0,1],axis_note='bad'));reject('percent_stacked',lambda c:c['data'].pop('denominator'));reject('treemap',lambda c:c['data']['values'].__setitem__(0,90));reject('funnel',lambda c:c['data']['values'].__setitem__(2,999));reject('interval',lambda c:c['data']['lower'].__setitem__(0,2));reject('causal_dag',lambda c:c['data']['edges'][0].update(to='missing'));reject('radar',lambda c:c['data']['series'][0]['values'].__setitem__(0,120));reject('contour',lambda c:c['data']['values'][0].pop());reject('annotated_image',lambda c:c['data']['markers'][0].update(x=110));reject('control_chart',lambda c:c['data'].pop('limit_basis'));reject('image_compare',lambda c:c['data']['items'][0].update(src='https://example.invalid/x.png'));reject('network',lambda c:c['data']['edges'][0].update(to='missing'))
frozen=load('examples/mi09_v27_frozen.json');migrated,log=adapt(frozen);json_validate(migrated,schema);assert len(migrated['groups'])==14 and len(log)==22
for old,group in zip(frozen['cards'],migrated['groups']):
 assert old['id']==group['id'] and old['title']==group['title'] and old['mechanism']==group['conclusion'] and old['boundary']==group['boundary']
 for ob,nb in zip(old['visuals'],group['components']):
  assert ob['title']==nb['title'] and ob['caption']==nb['caption'];orig={k:v for k,v in ob.items() if k not in ['kind','title','caption','refs']};new=copy.deepcopy(nb['data']);new.pop('axis_note',None);new.pop('x_type',None)
  if ob['kind']=='grouped':new['categories']=new.pop('labels')
  if ob['kind']=='line':new['values']=new.pop('series')[0]['values']
  assert orig==new,(old['id'],orig,new)
  assert nb['refs']==[x if not x.startswith('related:') else f'{old["id"]}-related-'+x.split(':')[1] for x in ob['refs']]
 if old.get('mechanism_steps'):assert group['components'][-1]['data']['steps']==old['mechanism_steps'] and group['components'][-1]['status']=='hypothesis'
report={'schema':'shared-visual-eval/1.0','gallery_types':len(cs),'interactive_types':len(CHARTS),'invalid_input_rejected':len(checks),'invalid_input_checks':checks,'mi09_cards_preserved':len(migrated['groups']),'mi09_original_visuals_preserved':len(log),'mi09_hypothesis_flows':sum(bool(c.get('mechanism_steps')) for c in frozen['cards']),'mi09_source_snapshot_sha256':hashlib.sha256((B/'examples/mi09_v27_frozen.json').read_bytes()).hexdigest(),'status':'passed'};(B/'evals/regression.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));print({k:v for k,v in report.items() if k!='invalid_input_checks'})
