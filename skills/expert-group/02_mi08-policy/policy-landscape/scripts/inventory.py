#!/usr/bin/env python3
"""Validate a scoped inventory, never certify legal exhaustiveness."""
import argparse,hashlib,json
from pathlib import Path
def digest(d):
 return hashlib.sha256(json.dumps({k:v for k,v in d.items() if k!='snapshot'},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def validate(d):
 e=[]
 def need(r,fs,label):
  for f in fs.split():
   if f not in r or r[f] in (None,''):e.append(label+' missing '+f)
 if d.get('schema_version')!='mi08-policy-inventory/1.0':e.append('schema')
 sn=d.get('snapshot',{});need(sn,'inventory_id version as_of mode scope content_hash','snapshot')
 if sn.get('content_hash')!=digest(d):e.append('hash')
 idx={}
 for table,key in [('policies','policy_id'),('sources','source_id'),('coverage','coverage_id')]:
  rows=d.get(table,[]);ids=[r.get(key) for r in rows];idx[table]=set(ids)
  if not rows or None in ids or len(ids)!=len(set(ids)):e.append('empty/duplicate IDs '+table)
 def refs(r):
  for x in r.get('source_ids',[]):
   if x not in idx['sources']:e.append('source ref '+str(x))
 for p in d.get('policies',[]):
  need(p,'policy_id policy_family_id name official_title instrument_number session instrument_type jurisdiction authority status status_as_of product_scope business_stages relevance priority priority_reason source_ids discovery_status deep_research_status key_dates','policy');refs(p)
  if not p.get('source_ids'):e.append('policy without source')
  if p.get('priority') not in ['P1','P2','P3']:e.append('priority')
  if p.get('discovery_status') not in ['verified','candidate']:e.append('discovery status')
  if p.get('deep_research_status') not in ['not_started','in_progress','complete','deferred']:e.append('deep research status')
  if p.get('deep_research_status')=='deferred' and not p.get('defer_reason'):e.append('defer reason')
  for x in p.get('related_policy_ids',[]):
   if x not in idx['policies']:e.append('policy ref '+x)
 queue={x.get('policy_id') for x in d.get('research_queue',[])}
 for p in d.get('policies',[]):
  if p.get('priority')=='P1' and p.get('deep_research_status') not in ['complete','deferred'] and p['policy_id'] not in queue:e.append('P1 missing queue '+p['policy_id'])
 for q in d.get('research_queue',[]):
  if q.get('policy_id') not in idx['policies'] or not q.get('questions'):e.append('invalid queue')
 for c in d.get('coverage',[]):
  need(c,'jurisdiction topic product_scope business_stage status query checked_at','coverage');refs(c)
  if c.get('status') not in ['found','searched_no_match','not_searched','inaccessible','not_applicable']:e.append('coverage status')
  if c.get('status') in ['not_searched','inaccessible'] and not c.get('next_action'):e.append('unresolved coverage needs next_action')
 return e
def main():
 p=argparse.ArgumentParser();p.add_argument('command',choices=['seal','validate']);p.add_argument('input');a=p.parse_args();f=Path(a.input);d=json.loads(f.read_text(encoding="utf-8"))
 if a.command=='seal':d['snapshot']['content_hash']=digest(d);f.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding="utf-8");return
 errors=validate(d);print(json.dumps({'ok':not errors,'errors':errors},ensure_ascii=False));raise SystemExit(bool(errors))
if __name__=='__main__':main()
