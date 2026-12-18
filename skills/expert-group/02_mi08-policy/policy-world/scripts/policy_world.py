#!/usr/bin/env python3
"""MI08-A data utilities. Validation verifies structure, never legal truth."""
import argparse,copy,csv,hashlib,json,sqlite3
from datetime import date,timedelta
from pathlib import Path
SCHEMA='mi08-policy-world/1.0'
KEYS={'sources':'source_id','events':'event_id','evidence':'evidence_id','annotations':'annotation_id','policies':'policy_id','policy_findings':'finding_id','coverage':'coverage_id','monitor_runs':'monitor_id'}
CORE=set('topic jurisdiction product_scope regulated_actions evidence_nature event_type event_date event_status'.split())
DETAIL={'rule':set('requirement legal_force key_dates parameters eligibility'.split()),'execution':set('actor_target action_stage metrics case_followup selection_scope'.split()),'judicial':set('case_id procedural_status order_scope penalty next_step'.split()),'position':set('actor_role position_objective support_barriers'.split()),'market':set('observation sample_period comparison alternatives'.split()),'none':set()}
EVENTS=set('signal consultation draft enactment effective amendment operational authorization priority warning inspection arrest complaint seizure decision payment remediation recurrence/lawsuit motion stay market_observation statement'.replace('recurrence/lawsuit','recurrence lawsuit').split())
def load(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def write(p,d):Path(p).parent.mkdir(parents=True,exist_ok=True);Path(p).write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
def digest(d):
 payload={k:d.get(k,[]) for k in KEYS}
 # Additive extension: legacy snapshots retain their exact historical digest.
 for k in ['outlook_contract_version','policy_outlook','regulation_outlook','policy_relations','case_contract_version','inventory_ref','case_dossiers']:
  if k in d:payload[k]=d[k]
 return hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def seal(d):d['snapshot']['content_hash']=digest(d);return d
def validate(d,check_hash=True,require_cases=False):
 err=[]
 if d.get('schema_version')!=SCHEMA:err.append('invalid schema')
 for f in ['snapshot_id','version','as_of','timezone','mode','scope','content_hash','parent_snapshot_id']:
  if f not in d.get('snapshot',{}):err.append('snapshot missing '+f)
 if check_hash and d.get('snapshot',{}).get('content_hash')!=digest(d):err.append('snapshot content_hash mismatch')
 for f in ['analyses','context_packets','analysis_dependencies']: 
  if f in d:err.append('downstream field forbidden in A: '+f)
 idx={}
 for table,key in KEYS.items():
  rows=d.get(table,[])
  if not isinstance(rows,list):err.append('invalid table '+table);rows=[]
  ii={}
  for r in rows:
   rid=r.get(key)
   if not rid or rid in ii:err.append('invalid/duplicate '+table+'/'+str(rid))
   ii[rid]=r
  idx[table]=ii
 def refs(r,k,t,nonempty=False):
  vv=r.get(k,[])
  if not isinstance(vv,list):err.append('invalid '+k);return
  if nonempty and not vv:err.append('empty '+k)
  for v in vv:
   if v not in idx[t]:err.append('missing ref '+str(v))
 for e in idx['evidence'].values():
  for f,t in [('source_id','sources'),('event_id','events')]:
   if e.get(f) not in idx[t]:err.append('missing '+f)
  refs(e,'policy_ids','policies',True)
  if not e.get('modules') or any(m not in ['08.1','08.2','08.3'] for m in e['modules']):err.append('A evidence module')
  for f in ['claim','locator','verification','representativeness','event_date','evidence_nature']:
   if f not in e:err.append('evidence missing '+f)
 seen=set()
 for a in idx['annotations'].values():
  eid=a.get('evidence_id');core=a.get('core',{});typ=a.get('detail_type');detail=a.get('details',{})
  if eid not in idx['evidence'] or eid in seen:err.append('annotation evidence/duplicate '+str(eid));continue
  seen.add(eid)
  if set(core)!=CORE:err.append('not exactly 8 tags '+eid)
  if core.get('event_type') not in EVENTS or core.get('event_status') not in ['observed','scheduled','pending_verification']:err.append('tag enum '+eid)
  if typ not in DETAIL or not set(detail)<=DETAIL.get(typ,set()) or len(detail)>5:err.append('detail card '+eid)
  for f in ['jurisdiction','product_scope','regulated_actions','evidence_nature','event_date']:
   if core.get(f)!=idx['evidence'][eid].get(f):err.append('inherited tag mismatch '+eid+'/'+f)
 for eid in set(idx['evidence'])-seen:err.append('missing annotation '+eid)
 for p in idx['policies'].values():
  refs(p,'evidence_ids','evidence',True);ds=p.get('dossier',{})
  for f in ['legislative_status','legal_effect_status','implementation_status','transition_status','enforcement_status','judicial_status','current_summary']:
   if f not in p:err.append('policy missing '+f)
  if set(ds)&{'impacts','actions'}:err.append('business conclusion leaked into A '+p['policy_id'])
  for f in ['timeline','requirements','execution','watch']:
   if f not in ds:err.append('dossier missing '+f)
   for r in ds.get(f,[]):
    refs(r,'evidence_ids','evidence')
    for eid in r.get('evidence_ids',[]):
     if eid in idx['evidence'] and p['policy_id'] not in idx['evidence'][eid]['policy_ids']:err.append('dossier evidence outside policy '+eid)
 for f in idx['policy_findings'].values():
  if f.get('module') not in ['08.1','08.2','08.3']:err.append('downstream finding in A')
  refs(f,'evidence_ids','evidence',True);refs(f,'policy_ids','policies',True)
  if f.get('type') not in ['factual_synthesis','institutional_inference']:err.append('invalid policy finding type')
  if f.get('type')=='institutional_inference' and (not f.get('conditions') or not f.get('alternatives')):err.append('policy inference lacks conditions/alternatives')
 monitored=set()
 for m in idx['monitor_runs'].values():
  monitored.add(m.get('policy_id'));refs(m,'evidence_ids','evidence')
  if m.get('policy_id') not in idx['policies']:err.append('monitor policy missing')
 for pid in set(idx['policies'])-monitored:err.append('unmonitored policy '+pid)
 for p in idx['policies'].values():
  for field in ['summary_evidence_ids','direction_evidence_ids']:
   if field in p:refs(p,field,'evidence',True)
 if 'outlook_contract_version' in d or 'policy_outlook' in d:
  if d.get('outlook_contract_version') not in ['1.0','2.0']:err.append('invalid outlook contract')
  outlooks=d.get('policy_outlook',[])
  if not isinstance(outlooks,list) or not outlooks:err.append('empty/invalid policy_outlook');outlooks=[]
  oi={}
  for o in outlooks:
   oid=o.get('outlook_id')
   if not oid or oid in oi:err.append('invalid/duplicate outlook id')
   oi[oid]=o
   refs(o,'policy_ids','policies',True)
   for f in ['title','jurisdiction','as_of','drivers','barriers']:
    if not o.get(f):err.append('outlook missing '+f+' '+str(oid))
   if o.get('as_of')!=d.get('snapshot',{}).get('as_of'):err.append('outlook as_of mismatch '+str(oid))
   for horizon in ['short_term','mid_long_term']:
    q=o.get(horizon,{})
    for f in ['window','judgment','basis_type','rule_path','enforcement_path','direction_confidence','timing_confidence','confidence_basis','conditions','counter_scenario','revision_trigger']:
     if not q.get(f):err.append('outlook '+str(oid)+'/'+horizon+' missing '+f)
    refs(q,'evidence_ids','evidence',True);refs(q,'monitor_sources','sources',True)
    if q.get('basis_type') not in ['scheduled','official_signal','conditional_inference']:err.append('outlook basis_type '+str(oid))
    for f in ['direction_confidence','timing_confidence']:
     if q.get(f) not in ['high','medium','low','insufficient']:err.append('outlook confidence '+str(oid)+'/'+f)
   try:
    a=o['short_term'];b=o['mid_long_term']
    a0,a1,b0,b1=[date.fromisoformat(v) for v in [a['start_date'],a['end_date'],b['start_date'],b['end_date']]]
    if not (a0==date.fromisoformat(o['as_of']) and a0<a1<b0<b1 and b0==a1+timedelta(days=1)):err.append('outlook windows must be ordered, contiguous and begin at as_of '+str(oid))
   except (KeyError,ValueError,TypeError):err.append('invalid outlook dates '+str(oid))
  for p in idx['policies'].values():
   ids=p.get('outlook_ids',[]);st=p.get('outlook_status',{})
   if not ids and (st.get('status') not in ['stable_baseline','insufficient_signal'] or not st.get('reason')):err.append('policy missing outlook coverage '+p['policy_id'])
   if st:refs(st,'evidence_ids','evidence',True)
   for oid in ids:
    if oid not in oi or p['policy_id'] not in oi[oid].get('policy_ids',[]):err.append('policy/outlook mismatch '+str(oid))
  changes=d.get('handoff',{}).get('changed_outlook_ids')
  if not isinstance(changes,list):err.append('handoff missing changed_outlook_ids')
  elif any(oid not in oi for oid in changes):err.append('handoff missing outlook ref')
 if d.get('outlook_contract_version')=='2.0':
  from outlook_contract import validate_outlook_graph
  err.extend(validate_outlook_graph(d))
 report=d.get('report',{})
 if not {'08.1','08.2','08.3'}<={s.get('id') for s in report.get('sections',[])}:err.append('report missing 08.1—08.3')
 if d.get('outlook_contract_version'):
  flags=[]
  def horizons(sec):
   if sec.get('outlook_horizon'):flags.append(sec['outlook_horizon'])
   for sub in sec.get('subsections',[]):horizons(sub)
  for sec in report.get('sections',[]):
   if sec.get('id')=='08.1':horizons(sec)
  if sorted(flags)!=['mid_long_term','short_term']:err.append('08.1 requires exactly one rendered block per outlook horizon')
 def walk(x):
  if isinstance(x,list):
   for v in x:walk(v)
  elif isinstance(x,dict):
   if x.get('analysis_ids'):err.append('downstream analysis ref in A report')
   if 'evidence_ids' in x:refs(x,'evidence_ids','evidence')
   for k,v in x.items():
    if k not in ['evidence_ids','analysis_ids']:walk(v)
 walk(report)
 from case_contract import validate_cases
 err.extend(validate_cases(d,required=require_cases))
 return err
def validate_history(d,previous):
 """Incremental updates append historical records; corrections use new IDs."""
 errors=[]
 for table,key in [('events','event_id'),('evidence','evidence_id'),('annotations','annotation_id')]:
  current={r[key]:r for r in d.get(table,[])}
  for row in previous.get(table,[]):
   if current.get(row[key])!=row:errors.append('historical record removed/rewritten '+table+'/'+row[key])
 cases={x.get('focus_policy_id'):x for x in d.get('case_dossiers',[])}
 for old in previous.get('case_dossiers',[]):
  now=cases.get(old.get('focus_policy_id'),{})
  for table,key in [('requirements','requirement_id'),('dynamic_evidence','evidence_id'),('events','event_id')]:
   current={r[key]:r for r in now.get(table,[])}
   for row in old.get(table,[]):
    if current.get(row[key])!=row:errors.append('historical case record removed/rewritten '+str(old.get('focus_policy_id'))+'/'+table+'/'+row[key])
 return errors
def migrate(old):
 run=old['run'];d={'schema_version':SCHEMA,'snapshot':{'snapshot_id':'MI08-A-'+run['as_of']+'-v1','version':1,'as_of':run['as_of'],'timezone':run.get('timezone','Asia/Shanghai'),'mode':'rebaseline','scope':run['scope'],'parent_snapshot_id':run['run_id'],'content_hash':''}}
 for t in ['sources','events','evidence','annotations','policies','coverage','monitor_runs']:d[t]=copy.deepcopy(old[t])
 for e in d['evidence']:
  for f in ['original_snapshot','analysis_ids']:e.pop(f,None)
 for p in d['policies']:
  ds=p['dossier'];p['dossier']={k:v for k,v in ds.items() if k not in ['impacts','actions']};p['dossier']['summary']=p['current_summary']
 d['policy_findings']=[]
 d['handoff']={'changed_policy_ids':[p['policy_id'] for p in d['policies']],'changed_evidence_ids':[],'unresolved_questions':[],'migration_note':'Schema split only; author must re-evaluate findings and report. No claim of renewed full source review.'}
 d['report']={'title':'政策与执行研究报告','executive':[],'sections':[],'limitations':run['limitations']}
 return seal(d)
def export(d,folder):
 errs=validate(d)
 if errs:raise ValueError(errs)
 folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
 src={s['source_id']:s for s in d['sources']};anns={a['evidence_id']:a for a in d['annotations']}
 rows=[]
 for e in d['evidence']:
  s=src[e['source_id']];a=anns[e['evidence_id']]
  rows.append({'evidence_id':e['evidence_id'],'event_id':e['event_id'],'policy_ids':e['policy_ids'],'modules':e['modules'],'claim':e['claim'],'locator':e['locator'],'representativeness':e['representativeness'],'source_title':s['title'],'source_url':s['url'],'published_at':s.get('published_at'),'review_status':s.get('review_status'),**{'tag_'+k:v for k,v in a['core'].items()},'detail_type':a['detail_type'],'details':a['details']})
 def cell(v):
  v=json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else '' if v is None else str(v)
  return "'"+v if v[:1] in '=+@-' and v else v
 with (folder/'evidence.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]) if rows else ['evidence_id']);w.writeheader();w.writerows({k:cell(v) for k,v in r.items()} for r in rows)
 db=folder/'policy_world.sqlite'
 if db.exists():db.unlink()
 with sqlite3.connect(db) as c:
  for t,k in KEYS.items():
   c.execute(f'CREATE TABLE {t} ({k} TEXT PRIMARY KEY, record_json TEXT NOT NULL)');c.executemany(f'INSERT INTO {t} VALUES (?,?)',[(r[k],json.dumps(r,ensure_ascii=False)) for r in d[t]])
  c.execute('CREATE TABLE metadata (key TEXT PRIMARY KEY, value_json TEXT NOT NULL)');c.executemany('INSERT INTO metadata VALUES (?,?)',[(k,json.dumps(v,ensure_ascii=False)) for k,v in d.items() if k not in KEYS])
 for case in d.get('case_dossiers',[]):
  key=case['focus_policy_id']
  if any(ch in key for ch in '/\\') or key in ['.','..']:raise ValueError('unsafe policy_id')
  write(folder/'cases'/(key+'.json'),case)
 return {'evidence':len(rows),'cases':len(d.get('case_dossiers',[])),'sqlite':str(db)}
def main():
 p=argparse.ArgumentParser();p.add_argument('command',choices=['migrate-legacy','seal','validate','export']);p.add_argument('input');p.add_argument('--out');p.add_argument('--out-dir');p.add_argument('--previous');p.add_argument('--require-cases',action='store_true');a=p.parse_args();d=load(a.input)
 if a.command=='migrate-legacy':write(a.out,migrate(d))
 elif a.command=='seal':write(a.out or a.input,seal(d))
 elif a.command=='export':print(json.dumps(export(d,a.out_dir),ensure_ascii=False))
 else:
  e=validate(d,require_cases=a.require_cases)+(validate_history(d,load(a.previous)) if a.previous else []);print(json.dumps({'ok':not e,'errors':e,'policies':len(d.get('policies',[])),'evidence':len(d.get('evidence',[]))},ensure_ascii=False));raise SystemExit(bool(e))
if __name__=='__main__':main()
