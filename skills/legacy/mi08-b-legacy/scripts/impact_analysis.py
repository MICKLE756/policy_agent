#!/usr/bin/env python3
"""MI08-B interface and provenance validation, not a legal or forecasting oracle."""
import argparse,hashlib,json
from pathlib import Path
WORLD_KEYS='sources events evidence annotations policies policy_findings coverage monitor_runs'.split()
def digest(d):
 payload={k:d.get(k,[]) for k in WORLD_KEYS}
 for k in ['outlook_contract_version','policy_outlook','regulation_outlook','policy_relations','case_contract_version','inventory_ref','case_dossiers']:
  if k in d:payload[k]=d[k]
 return hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def validate(d,w):
 e=[]
 if d.get('schema_version')!='mi08-policy-impact/1.0':e.append('impact schema')
 if w.get('schema_version')!='mi08-policy-world/1.0':e.append('world schema')
 wi=d.get('policy_input',{});sn=w.get('snapshot',{})
 if wi.get('snapshot_id')!=sn.get('snapshot_id') or wi.get('content_hash')!=sn.get('content_hash') or sn.get('content_hash')!=digest(w):e.append('policy snapshot/hash mismatch; re-evaluate dependencies')
 ev={r['evidence_id']:r for r in w.get('evidence',[])};ps={r['policy_id'] for r in w.get('policies',[])}
 aa={r['analysis_id']:r for r in d.get('analyses',[])};cc={r['context_id']:r for r in d.get('context_packets',[])}
 if len(aa)!=len(d.get('analyses',[])):e.append('duplicate analysis ID')
 if len(cc)!=len(d.get('context_packets',[])):e.append('duplicate context ID')
 for a in aa.values():
  if a.get('module') not in ['08.4','08.5','08.6']:e.append('invalid impact module')
  for k in ['conditions','alternatives','refutation','next_test','statement','title','status']:
   if k not in a:e.append('analysis missing '+k)
  if a.get('status') not in ['supported','conditional','needs_review','withdrawn']:e.append('analysis status')
  if not a.get('evidence_ids') or any(x not in ev for x in a['evidence_ids']):e.append('analysis evidence '+a['analysis_id'])
  if not a.get('policy_ids') or any(x not in ps for x in a['policy_ids']):e.append('analysis policy '+a['analysis_id'])
 for c in cc.values():
  for k in ['question','artifact_id','artifact_version','read_scope','source_data_end','retrieved_at','jurisdiction','claims','applicability','limitations']:
   if k not in c:e.append('context missing '+k)
  if c.get('applicability')=='missing' and (c.get('artifact_id') is not None or c.get('claims')):e.append('fake missing context')
 linked=set()
 for dep in d.get('analysis_dependencies',[]):
  aid=dep.get('analysis_id');cid=dep.get('context_id');usage=dep.get('usage')
  if aid not in aa or cid not in cc:e.append('missing dependency target');continue
  linked.add(aid);c=cc[cid]
  if usage not in ['used_fact','used_hypothesis','method_only','excluded','missing']:e.append('dependency usage')
  if usage!='missing' and dep.get('claim_id') not in {r['claim_id'] for r in c['claims']}:e.append('missing claim')
  if usage=='used_fact' and c['applicability'] in ['method_only','missing','excluded']:e.append('ineligible fact input')
  if not dep.get('rationale'):e.append('empty use reason')
 for a in aa.values():
  if a['status']!='withdrawn' and a['analysis_id'] not in linked:e.append('no world model use/missing record '+a['analysis_id'])
 def walk(x):
  if isinstance(x,list):
   for v in x:walk(v)
  elif isinstance(x,dict):
   for eid in x.get('evidence_ids',[]):
    if eid not in ev:e.append('report evidence missing '+str(eid))
   for aid in x.get('analysis_ids',[]):
    if aid not in aa:e.append('report analysis missing '+str(aid))
    elif aa[aid]['status'] in ['needs_review','withdrawn'] and x.get('presentation')!='unresolved':e.append('unreviewed report conclusion '+aid)
   for k,v in x.items():
    if k not in ['evidence_ids','analysis_ids']:walk(v)
 walk(d.get('report',{}))
 if not {'08.4','08.5','08.6'}<={s.get('id') for s in d.get('report',{}).get('sections',[])}:e.append('report missing 08.4—08.6')
 return e
def main():
 p=argparse.ArgumentParser();p.add_argument('command',choices=['validate']);p.add_argument('input');p.add_argument('--world',required=True);a=p.parse_args();d=load(a.input);e=validate(d,load(a.world));print(json.dumps({'ok':not e,'errors':e,'analyses':len(d.get('analyses',[]))},ensure_ascii=False));raise SystemExit(bool(e))
if __name__=='__main__':main()
