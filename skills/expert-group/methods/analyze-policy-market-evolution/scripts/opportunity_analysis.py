#!/usr/bin/env python3
"""Validate MI08-B product-opportunity interfaces; semantic truth requires review."""
import argparse,csv,hashlib,json,sys
from pathlib import Path
WORLD_KEYS='sources events evidence annotations policies policy_findings coverage monitor_runs'.split()
def digest(w):
 payload={k:w.get(k,[]) for k in WORLD_KEYS}
 for k in ['outlook_contract_version','policy_outlook','regulation_outlook','policy_relations','case_contract_version','inventory_ref','case_dossiers']:
  if k in w:payload[k]=w[k]
 return hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
TABLES={'sources':'source_id','claims':'claim_id','context_packets':'context_id','policy_changes':'change_id','gaps':'gap_id','mechanisms':'mechanism_id','candidates':'candidate_id','competitor_scenarios':'scenario_id','scenarios':'scenario_id','opportunities':'opportunity_id','portfolio':'action_id','research_requests':'request_id'}
FIELDS={
'sources':'title url publisher published_at retrieved_at source_type read_scope limitations',
'claims':'text nature source_ids scope limitations',
'context_packets':'module artifact_id artifact_version read_scope status claim_ids scope limitations',
'policy_changes':'title goal rule execution future scope design_variables claim_ids counterfactual',
'gaps':'title adult_segment job scenario desired_outcome current_solution baseline_satisfaction policy_change_ids sacrifice claim_ids alternative_explanation falsifier confidence',
'mechanisms':'title change_ids gap_ids chain lag alternative_explanation falsifier claim_ids',
'candidates':'title gap_ids configuration benefit sacrifice engineering_conditions legal_status claim_ids baseline_comparison',
'competitor_scenarios':'title classification retained_value changed_attribute adoption_conditions regulator_response signals company_response claim_ids',
'scenarios':'title assumptions triggers',
'opportunities':'title kind novelty_reference gap_ids mechanism_ids candidate_ids claim_ids status why_now counterfactual selection_reason hard_constraints scenario_assessment product_definition validation refutation',
'portfolio':'opportunity_ids layer priority action deliverable trigger stop_condition capability_gap',
'research_requests':'target question affected_ids priority status'}
def validate(d,worlds):
 e=[];warn=[];idx={}
 def need(obj,fields,where):
  for k in fields.split():
   if k not in obj:e.append(where+': missing '+k)
 if d.get('schema_version') not in ['mi08-policy-opportunity/2.0','mi08-policy-opportunity/2.1']:e.append('schema_version')
 need(d,'run policy_inputs design_space trace report','root')
 need(d.get('run',{}),'run_id as_of timezone scope enterprise_role decision_horizon','run')
 for table,key in TABLES.items():
  rows=d.get(table)
  if not isinstance(rows,list):e.append(table+': expected list');rows=[]
  idx[table]={}
  for n,r in enumerate(rows):
   if not isinstance(r,dict):e.append(table+': row not object');continue
   rid=r.get(key)
   if not rid or rid in idx[table]:e.append(table+': missing/duplicate ID '+str(rid))
   idx[table][rid]=r;need(r,FIELDS[table],table+'/'+str(rid))
 for table in ['sources','claims','policy_changes','gaps','mechanisms','candidates','scenarios','opportunities','portfolio']:
  if not idx[table] and not (d.get('schema_version')=='mi08-policy-opportunity/2.1' and table in ['gaps','mechanisms','candidates','opportunities','portfolio']):e.append(table+': empty')
 ws={w.get('snapshot',{}).get('snapshot_id'):w for w in worlds}
 if not d.get('policy_inputs'):e.append('policy_inputs empty')
 for p in d.get('policy_inputs',[]):
  need(p,'snapshot_id content_hash path scope','policy_input')
  w=ws.get(p.get('snapshot_id'))
  if w is None:e.append('policy snapshot not supplied '+str(p.get('snapshot_id')));continue
  if p.get('content_hash')!=w.get('snapshot',{}).get('content_hash') or digest(w)!=p.get('content_hash'):e.append('policy hash mismatch '+p.get('snapshot_id',''))
 def refs(obj,key,table,where):
  vals=obj.get(key,[])
  if not isinstance(vals,list):e.append(where+': '+key+' must be list');return
  for v in vals:
   if v not in idx[table]:e.append(where+': unknown '+key+' '+str(v))
 for t,rows in idx.items():
  for rid,r in rows.items():
   where=t+'/'+str(rid)
   if 'claim_ids' in r:refs(r,'claim_ids','claims',where)
   for key,table in [('gap_ids','gaps'),('mechanism_ids','mechanisms'),('candidate_ids','candidates'),('change_ids','policy_changes'),('policy_change_ids','policy_changes'),('opportunity_ids','opportunities')]:
    if key in r:refs(r,key,table,where)
 for rid,c in idx['claims'].items():
  refs(c,'source_ids','sources','claim/'+str(rid))
  if c.get('nature') not in ['fact','insight','mechanism','hypothesis']:e.append('claim nature '+str(rid))
  if c.get('nature')=='fact' and not c.get('source_ids'):e.append('unsourced fact '+str(rid))
  pr=c.get('policy_ref')
  if pr:
   w=ws.get(pr.get('snapshot_id'))
   if w is None or pr.get('evidence_id') not in {x['evidence_id'] for x in w.get('evidence',[])}:e.append('policy_ref missing '+str(rid))
 for rid,c in idx['context_packets'].items():
  if c.get('status')=='missing' and (c.get('artifact_id') is not None or c.get('claim_ids')):e.append('fake missing context '+str(rid))
 for r in d.get('design_space',[]):
  need(r,'dimension options reason claim_ids','design_space');refs(r,'claim_ids','claims','design_space')
 if len(d.get('design_space',[]))<2:warn.append('design space under-specified; explain scope')
 for rid,o in idx['opportunities'].items():
  if o.get('kind') not in ['改进型','新形态候选','已有形态增长','能力或平台']:e.append('opportunity kind '+str(rid))
  if o.get('status') not in ['hypothesis','validation_candidate','conditional','established','rejected']:e.append('opportunity status '+str(rid))
  for k in ['gap_ids','mechanism_ids','candidate_ids','claim_ids','validation','refutation']:
   if not o.get(k):e.append('empty opportunity '+str(rid)+' '+k)
  p=o.get('product_definition',{})
  need(p,'target_user scenario job value_proposition configuration non_goals benchmark ctqs legal_boundary tradeoffs','definition/'+str(rid))
  if not p.get('ctqs'):e.append('no CTQ '+str(rid))
  for m in p.get('ctqs',[]):
   need(m,'metric definition baseline target target_status verification claim_ids','CTQ/'+str(rid));refs(m,'claim_ids','claims','CTQ')
   if m.get('target_status') not in ['legal_limit','measured','proposed','to_measure']:e.append('CTQ target_status '+str(rid))
   if m.get('target_status')=='legal_limit' and not m.get('claim_ids'):e.append('legal CTQ no evidence '+str(rid))
  for v in o.get('validation',[]):need(v,'question method decision_rule required_inputs','validation/'+str(rid))
  covered=set()
  for s in o.get('scenario_assessment',[]):
   if s.get('scenario_id') not in idx['scenarios']:e.append('unknown scenario '+str(rid))
   if s.get('result') not in ['holds','conditional','fails','unknown']:e.append('scenario result '+str(rid))
   if not s.get('reason'):e.append('scenario no reason '+str(rid))
   covered.add(s.get('scenario_id'))
  if len(covered)<2:warn.append(str(rid)+': fewer than 2 scenarios')
 for r in idx['portfolio'].values():
  if r.get('priority') not in ['现在验证','条件储备','观察','不推进']:e.append('portfolio priority')
 for r in d.get('trace',[]):need(r,'node_id inputs recall outputs checks gaps','trace')
 if not {f'B{i}' for i in range(10)}<={r.get('node_id') for r in d.get('trace',[])}:e.append('trace incomplete B0-B9')
 report=d.get('report',{});need(report,'title subtitle executive sections limitations','report')
 if not {'08.4','08.5','08.6'}<={s.get('id') for s in report.get('sections',[])}:e.append('report sections')
 def walk(x):
  if isinstance(x,list):
   for v in x:walk(v)
  elif isinstance(x,dict):
   if 'claim_ids' in x:refs(x,'claim_ids','claims','report')
   for k,v in x.items():
    if k!='claim_ids':walk(v)
 walk(report)
 if d.get('schema_version')=='mi08-policy-opportunity/2.1':
  need(d,'discovery checkpoint_directory','root')
  disc=d.get('discovery',{});need(disc,'questions updates branches coverage','discovery')
  di={}
  specs={'questions':('question_id','question policy_change_ids initial_hypothesis alternatives discriminating_evidence search_plan'),'updates':('update_id','question_id prior_position claim_ids new_position change_kind decision_consequence'),'branches':('branch_id','question_ids proposition policy_delta baseline claim_ids update_ids disposition reason')}
  for table,(key,fields) in specs.items():
   di[table]={}
   if not disc.get(table):e.append('discovery empty '+table)
   for row in disc.get(table,[]):
    need(row,key+' '+fields,'discovery/'+table);rid=row.get(key)
    if not rid or rid in di[table]:e.append('discovery duplicate/missing ID '+str(rid))
    di[table][rid]=row
    if 'claim_ids' in row:refs(row,'claim_ids','claims','discovery/'+table)
  for q in di['questions'].values():
   refs(q,'policy_change_ids','policy_changes','question')
   if not q.get('alternatives'):e.append('question has no alternative')
  for u in di['updates'].values():
   if u.get('question_id') not in di['questions']:e.append('update unknown question')
   if u.get('change_kind') not in ['strengthen','weaken','reframe','reject','unchanged']:e.append('update change_kind')
   if not u.get('claim_ids'):e.append('update without evidence')
  for b in di['branches'].values():
   if b.get('disposition') not in ['promote','research_only','reject']:e.append('branch disposition')
   for key,tab in [('question_ids','questions'),('update_ids','updates')]:
    if not b.get(key):e.append('branch empty '+key)
    for rid in b.get(key,[]):
     if rid not in di[tab]:e.append('branch unknown '+key)
  for c in disc.get('coverage',[]):need(c,'area searched used limitations','coverage')
  for oid,o in idx['opportunities'].items():
   basis=o.get('discovery_basis',{});need(basis,'branch_ids baseline_expectation new_information policy_delta selection_effect remaining_explanation claim_ids gate','discovery_basis/'+str(oid));refs(basis,'claim_ids','claims','discovery_basis')
   if basis.get('gate') not in ['promote','research_only','reject']:e.append('discovery_basis gate')
   if not basis.get('branch_ids'):e.append('basis no branch')
   for bid in basis.get('branch_ids',[]):
    if bid not in di['branches']:e.append('basis unknown branch')
    elif basis.get('gate')=='promote' and di['branches'][bid].get('disposition')!='promote':e.append('promoted opportunity unsupported by branch')
   if basis.get('gate')=='promote':
    for key in ['new_information','selection_effect','claim_ids']:
     if not basis.get(key):e.append('promoted basis empty '+key)
  warn.append('Discovery fields checked; novelty, entailment and decision value require independent review.')
 return {'ok':not e,'errors':e,'warnings':warn,'counts':{k:len(v) for k,v in idx.items()},'note':'Structural checks only; not evidence truth or opportunity validation.'}
def main():
 p=argparse.ArgumentParser();p.add_argument('command',choices=['validate']);p.add_argument('input');p.add_argument('--world',action='append',required=True);a=p.parse_args()
 d=load(a.input);r=validate(d,[load(x) for x in a.world])
 if d.get('schema_version')=='mi08-policy-opportunity/2.1':
  from research_checkpoint import verify
  cp=Path(d.get('checkpoint_directory',''));cp=cp if cp.is_absolute() else Path(a.input).parent/cp
  cv=verify(cp,Path(a.input));r['checkpoints']=cv;r['errors']+=cv['errors'];r['ok']=not r['errors']
  if not {f'B{i}' for i in range(10)}<=set(cv['nodes']):r['errors'].append('checkpoint nodes incomplete');r['ok']=False
 print(json.dumps(r,ensure_ascii=False,indent=2));sys.exit(not r['ok'])
if __name__=='__main__':main()
