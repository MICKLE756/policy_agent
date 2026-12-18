#!/usr/bin/env python3
"""Structure checks only. Candidate and formal release are disjoint."""
import argparse,csv,json,sys
from collections import Counter
from pathlib import Path
DIMS='objects relations ctq_impacts causal_nodes causal_edges abstract_nodes abstract_edges abstract_mapping triz_principles technical_contradictions physical_contradictions separations functions resources scientific_effects'.split()
STATUS={'supported','partial','not_stated','not_applicable','abstain','not_read','unavailable','pending'}
NATURE={'author_claim','measured','derived','inferred','contradicted'}
def read(p):return [json.loads(l) for l in open(p,encoding='utf-8-sig') if l.strip()]
def key(r):return (r.get('source_id'),r.get('source_version'),r.get('unit_id'))
def run(mode,records,evidence,expected=None):
 errors=[];seen=set();counts=Counter(); dup=Counter()
 if mode=='candidate':
  with open(evidence,encoding='utf-8-sig') as f: evs=list(csv.DictReader(f))
  ev={e['证据ID']:e for e in evs}; rs=read(records)
  if len(ev)!=len(evs): errors.append('duplicate evidence id')
  for r in rs:
   i=r['id']; counts[r['type']]+=1
   if i in seen:errors.append(f'{i}: duplicate id')
   seen.add(i)
   if r.get('stage')!='candidate_only':errors.append(f'{i}: wrong stage')
   objs={x['id'] for x in r['components']}
   for dim in ['components','relations','causal_candidates','triz_candidates','ctq_candidates']:
    for x in r[dim]:
     ids=x.get('evidence_ids') or [x.get('evidence_id')]
     if not ids or any(j not in ev or ev[j]['公开号/DOI']!=i for j in ids):errors.append(f'{i}: {dim} broken evidence')
     if dim=='relations' and (x['from'] not in objs or x['to'] not in objs):errors.append(f'{i}: missing relation endpoint')
  return {'mode':'candidate_quarantine_only','records':len(rs),'evidence':len(ev),'counts':dict(counts),'errors':errors,'release_ready':False}
 rs=read(records);evs=read(evidence);ev={e.get('id'):e for e in evs}
 if len(ev)!=len(evs) or None in ev:errors.append('invalid/duplicate evidence IDs')
 if not expected:errors.append('expected-index required'); expected_keys=set()
 else:
  exp=read(expected);expected_keys={key(r) for r in exp}
  if not exp or len(expected_keys)!=len(exp) or any(not all(k) for k in expected_keys):errors.append('invalid expected index')
 for r in rs:
  k=key(r);prefix='/'.join(str(x) for x in k);counts['records']+=1
  def err(x):errors.append(f'{prefix}: {x}')
  if not all(k) or k in seen:err('missing/duplicate unit key')
  seen.add(k)
  if r.get('schema')!='tagging-v32/1.0' or r.get('stage')!='release_ready':err('not formal release stage')
  if r.get('source_identity_verified') is not True or r.get('read_scope',{}).get('status')!='full_reviewed':err('source/read gate')
  if not r.get('review',{}).get('reviewer') or not r.get('review',{}).get('checked_at'):err('review metadata absent')
  ids_by={};responses=r.get('responses',{}); global_ids=set()
  for dim in DIMS:
   items=r.get(dim);resp=responses.get(dim,{})
   if not isinstance(items,list):err(dim+' list absent');items=[]
   status=resp.get('status');
   if status not in STATUS:err(dim+' missing response')
   if status!='supported' and not resp.get('reason'):err(dim+' missing reason')
   if status in {'partial','not_read','unavailable','pending'}:err(dim+' unresolved coverage')
   if status=='supported' and not items:err(dim+' empty supported list')
   if items and status in {'not_stated','not_applicable','abstain'}:err(dim+' contradictory state')
   ids_by[dim]={x.get('id') for x in items}
   for x in items:
    i=x.get('id');refs=x.get('evidence_ids',[])
    if not i or i in global_ids:err(dim+' invalid item id')
    global_ids.add(i)
    if x.get('nature') not in NATURE or not x.get('confidence') or not x.get('condition'):err(dim+' missing assertion metadata')
    if not refs:err(dim+' no evidence')
    for ref in refs:
     e=ev.get(ref,{})
     if (e.get('source_id'),e.get('source_version'))!=k[:2] or e.get('unit_id') not in {k[2],'shared'} or not e.get('locator') or not e.get('text') or e.get('kind') in {'title_only','historical_note'} or not e.get('kind'):err(dim+' invalid evidence '+str(ref))
    if dim=='objects' and not x.get('roles'):err('object role missing')
    if dim=='triz_principles' and (x.get('mapping_type')!='actual_reverse' or not x.get('actual_action') or not x.get('principle_id')):err('TRIZ forward/reverse mismatch')
    if dim=='physical_contradictions' and not all(x.get(f) for f in ['carrier','variable','need_a','need_b']):err('physical contradiction incomplete')
    if dim=='technical_contradictions' and not all(x.get(f) for f in ['improve','worsen','intervention']):err('technical contradiction incomplete')
    if dim=='causal_nodes' and x.get('role') not in {'X','M','Y','C'}:err('causal node role invalid')
  for ed,node in [('relations','objects'),('causal_edges','causal_nodes'),('abstract_edges','abstract_nodes')]:
   for x in r.get(ed,[]):
    if x.get('from') not in ids_by[node] or x.get('to') not in ids_by[node]:err(ed+' endpoints invalid')
    if ed!='relations' and x.get('sign') not in {'+','-','±','unknown','threshold'}:err(ed+' sign absent')
    if ed=='relations' and not x.get('predicate'):err('relation predicate absent')
  for x in r.get('abstract_mapping',[]):
   if x.get('concrete_id') not in ids_by['causal_nodes']|ids_by['causal_edges'] or x.get('abstract_id') not in ids_by['abstract_nodes']|ids_by['abstract_edges']:err('abstract mapping invalid')
  # Detect identical *concrete* chain payloads across source units; warn not automatic proof of copying.
  sig=json.dumps([(x.get('label'),x.get('role')) for x in r.get('causal_nodes',[])],ensure_ascii=False)
  if sig!='[]':dup[sig]+=1
 if seen!=expected_keys:errors.append(f'expected index mismatch: missing={len(expected_keys-seen)}, extra={len(seen-expected_keys)}')
 return {'mode':'formal_structure_gate','records':len(rs),'evidence':len(ev),'errors':errors,'duplicate_concrete_chain_signatures':sum(v>1 for v in dup.values()),'release_ready':not errors and bool(rs),'requires_semantic_audit':True}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('mode',choices=['candidate','formal']);p.add_argument('--records',required=True);p.add_argument('--evidence',required=True);p.add_argument('--expected-index');p.add_argument('--out');a=p.parse_args();r=run(a.mode,a.records,a.evidence,a.expected_index);s=json.dumps(r,ensure_ascii=False,indent=2);print(s[:7000]);
 if a.out:Path(a.out).write_text(s,encoding='utf-8')
 sys.exit(1 if r['errors'] or (a.mode=='formal' and not r['release_ready']) else 0)
