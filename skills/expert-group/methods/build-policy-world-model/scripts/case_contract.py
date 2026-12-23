#!/usr/bin/env python3
"""Structural checks for detailed case dossiers; not legal verification."""
import argparse,json
from pathlib import Path
def validate_case(d):
 e=[]
 def need(r,fields,label):
  for f in fields.split():
   if f not in r or r[f] in (None,''):e.append(label+' missing '+f)
 if d.get('schema_version')!='mi08-policy-case/1.0':e.append('case schema')
 need(d.get('snapshot',{}),'as_of case_version','snapshot')
 focus=d.get('focus_policy_id')
 idx={}
 for t,k in [('regulations','policy_id'),('requirements','requirement_id'),('dynamic_evidence','evidence_id'),('events','event_id'),('sources','source_id')]:
  ids=[r.get(k) for r in d.get(t,[])];idx[t]=set(ids)
  if None in ids or len(ids)!=len(set(ids)):e.append('case duplicate/missing '+t+' ID')
 if focus not in idx['regulations']:e.append('missing focus policy')
 if not idx['sources']:e.append('case missing sources')
 def refs(r,key,table,required=False):
  v=r.get(key,[])
  if not isinstance(v,list):e.append('invalid '+key);return
  if required and not v:e.append('empty '+key)
  for x in v:
   if x not in idx[table]:e.append('case unknown '+key+' '+str(x))
 for p in d.get('regulations',[]):
  need(p,'policy_id title number','regulation')
  if p.get('policy_id')==focus:need(p,'official_title jurisdiction','focus regulation')
 for s in d.get('sources',[]):
  need(s,'source_id title publisher url source_type accessed_at read_status permitted_use','source')
 for r in d.get('requirements',[]):
  need(r,'policy_id law_name provision version product_scope business_stages obligated_actor regulated_action norm_type requirement conditions exceptions current_status source_locator legal_force verification scope_boundary','requirement')
  refs(r,'source_ids','sources',True)
  if r.get('policy_id') not in idx['regulations']:e.append('requirement policy ref')
 for r in d.get('dynamic_evidence',[]):
  need(r,'policy_id law_name event_id event_type evidence_nature title claim content_detail source_locator actor actor_role stance stance_target observed_outcome analyst_inference influence_evidence_level representativeness scope_boundary importance_reason reviewed_at','dynamic')
  if not r.get('event_date') and not r.get('date_precision'):e.append('unknown dynamic date needs precision/reason')
  refs(r,'source_ids','sources',True);refs(r,'related_requirement_ids','requirements')
  if r.get('policy_id') not in idx['regulations']:e.append('dynamic policy ref')
  if r.get('event_id') not in idx['events']:e.append('dynamic event ref')
  if not isinstance(r.get('important_node'),bool):e.append('dynamic important_node must be boolean')
  if 'vote' in r:
   v=r['vote']
   need(v,'body stage result status','vote')
   for k in ['yes','no','abstain','absent']:
    if k not in v:e.append('vote missing '+k)
    elif v[k] is not None and (not isinstance(v[k],int) or isinstance(v[k],bool) or v[k]<0):e.append('invalid vote count '+k)
 for r in d.get('events',[]):
  need(r,'event_label','event');refs(r,'evidence_ids','dynamic_evidence',True);refs(r,'source_ids','sources',True)
  if not r.get('event_date') and not r.get('date_precision'):e.append('unknown event date needs precision/reason')
  if r.get('policy_id') not in idx['regulations']:e.append('event policy ref')
  for eid in r.get('evidence_ids',[]):
   row=next((x for x in d.get('dynamic_evidence',[]) if x.get('evidence_id')==eid),{})
   if row.get('event_id')!=r.get('event_id'):e.append('event/evidence reciprocal mismatch '+str(eid))
 if not d.get('coverage_audit'):e.append('case missing coverage')
 axes=set('身份条款 程序表决 修订承接 人物立场 公众态度 实施资源 执行后果 司法 相关政策 未来研判'.split())
 if not axes<={x.get('dimension') for x in d.get('coverage_audit',[])}:e.append('case missing coverage axis')
 for c in d.get('coverage_audit',[]):need(c,'dimension status evidence gap next_action','coverage')
 if not d.get('regulation_outlook'):e.append('case missing outlook')
 for o in d.get('regulation_outlook',[]):
  need(o,'forecast_id title baseline','case outlook');refs(o,'source_ids','sources',True);refs(o,'requirement_ids','requirements')
  for h in ['short_term','mid_long_term']:
   need(o.get(h,{}),'window judgment basis rule_path enforcement_path confidence conditions counter trigger',h)
 for key in ['evidence_conflicts','amendment_links','research_log']:
  if key not in d:e.append('case missing '+key)
 return e
def validate_cases(w,required=False):
 e=[]
 if not required and 'case_contract_version' not in w:return e
 if w.get('case_contract_version')!='1.0':e.append('missing/invalid case contract version')
 inv=w.get('inventory_ref',{})
 if inv.get('mode') not in ['inventory','direct_case'] or not inv.get('scope'):e.append('case inventory ref')
 if inv.get('mode')=='inventory' and any(not inv.get(k) for k in ['inventory_id','version','content_hash']):e.append('inventory binding incomplete')
 cases=w.get('case_dossiers',[]);pids=[x.get('focus_policy_id') for x in cases]
 if len(pids)!=len(set(pids)):e.append('duplicate focus policy')
 if set(pids)!={p.get('policy_id') for p in w.get('policies',[])}:e.append('case/policy coverage mismatch')
 if not cases:e.append('empty case dossiers')
 for c in cases:e.extend(str(c.get('focus_policy_id'))+': '+x for x in validate_case(c))
 return e
def main():
 p=argparse.ArgumentParser();p.add_argument('input');a=p.parse_args();d=json.loads(Path(a.input).read_text(encoding='utf-8'));errors=validate_case(d)
 print(json.dumps({'ok':not errors,'errors':errors},ensure_ascii=False));raise SystemExit(bool(errors))
if __name__=='__main__':main()
