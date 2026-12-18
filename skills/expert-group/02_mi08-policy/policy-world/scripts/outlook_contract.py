"""Validate the v2 derivation graph; this does not validate forecast truth."""
from datetime import date,timedelta

def validate_outlook_graph(d):
 errors=[]
 def fail(s): errors.append('outlook v2: '+s)
 ev={e['evidence_id']:e for e in d['evidence']};src={s['source_id'] for s in d['sources']};pol={p['policy_id']:p for p in d['policies']}
 def index(key,idkey):
  rows=d.get(key)
  if not isinstance(rows,list): fail('missing table '+key);return {}
  out={}
  for row in rows:
   rid=row.get(idkey)
   if not rid or rid in out: fail('invalid/duplicate '+idkey)
   out[rid]=row
  return out
 def refs(row,key,allowed,nonempty=True):
  values=row.get(key)
  if not isinstance(values,list):fail('invalid '+key);return []
  if nonempty and not values:fail('empty '+key)
  for value in values:
   if value not in allowed:fail('unknown '+key+' '+str(value))
  return values
 def fields(row,names,label):
  for name in names.split():
   if not row.get(name):fail(label+' missing '+name)
 fi=index('regulation_outlook','forecast_id');ri=index('policy_relations','relation_id');oi={o['outlook_id']:o for o in d.get('policy_outlook',[])}
 if not fi:fail('empty regulation_outlook')
 if not ri and not d.get('relation_scope_note'):fail('empty relations require scope note')
 seen={}
 for fid,f in fi.items():
  pid=f.get('policy_id')
  if pid not in pol:fail('unknown forecast policy '+str(fid))
  fields(f,'title provision_scope jurisdiction as_of drivers barriers','forecast '+str(fid))
  if f.get('as_of')!=d['snapshot']['as_of']:fail('as_of mismatch '+str(fid))
  if f.get('outlook_status') not in ['change_expected','stable_baseline','insufficient_signal']:fail('forecast status '+str(fid))
  fields(f.get('baseline',{}),'statement','baseline '+str(fid));refs(f.get('baseline',{}),'evidence_ids',ev)
  for horizon in ['short_term','mid_long_term']:
   q=f.get(horizon,{})
   fields(q,'window from_state to_state judgment basis_type rule_path enforcement_path direction_confidence timing_confidence confidence_basis conditions counter_scenario revision_trigger',str(fid)+'/'+horizon)
   ee=refs(q,'evidence_ids',ev);refs(q,'monitor_sources',src)
   if not any(pid in ev[e].get('policy_ids',[]) for e in ee if e in ev):fail('no own-policy evidence '+str(fid)+'/'+horizon)
   if q.get('basis_type') not in ['scheduled','official_signal','conditional_inference']:fail('basis type '+str(fid))
   for key in ['direction_confidence','timing_confidence']:
    if q.get(key) not in ['high','medium','low','insufficient']:fail('confidence '+str(fid))
   if q.get('judgment') in [o.get(horizon,{}).get('judgment') for o in oi.values()]:fail('global judgment copied to law '+str(fid))
  try:
   a,b=f['short_term'],f['mid_long_term'];a0,a1,b0,b1=[date.fromisoformat(x) for x in [a['start_date'],a['end_date'],b['start_date'],b['end_date']]]
   if not (a0==date.fromisoformat(f['as_of']) and a0<a1<b0<b1 and b0==a1+timedelta(days=1)):fail('invalid windows '+str(fid))
  except (KeyError,ValueError,TypeError):fail('invalid dates '+str(fid))
  if f.get('short_term',{}).get('judgment')==f.get('mid_long_term',{}).get('judgment'):fail('same judgment across horizons '+str(fid))
  signature=tuple(f.get(k,{}).get('judgment','').strip() for k in ['short_term','mid_long_term'])
  if signature in seen:fail('duplicate two-window judgments '+str(fid)+'/'+str(seen[signature]))
  seen[signature]=fid
 covered=set()
 for pid,p in pol.items():
  ids=refs(p,'regulation_outlook_ids',fi);fields(p,'outlook_scope',pid)
  for fid in ids:
   if fid in fi and fi[fid].get('policy_id')!=pid:fail('policy/forecast mismatch '+pid)
   covered.add(fid)
 for fid in set(fi)-covered:fail('unlinked forecast '+str(fid))
 for rid,r in ri.items():
  fields(r,'title type mechanism implication conditions counter_condition',str(rid));ids=refs(r,'forecast_ids',fi);refs(r,'evidence_ids',ev)
  if len(set(ids))<2 or len({fi[i]['policy_id'] for i in ids if i in fi})<2:fail('relation needs two policies '+str(rid))
  if r.get('type') not in ['reinforcement','cumulative_gate','dependency','tension','divergence']:fail('relation type '+str(rid))
 used=set()
 for oid,o in oi.items():
  ids=refs(o,'input_forecast_ids',fi);rels=refs(o,'input_relation_ids',ri,False);fields(o,'synthesis_delta',oid)
  pids={fi[i]['policy_id'] for i in ids if i in fi}
  if len(pids)<2:fail('synthesis needs at least two policies '+oid)
  if pids!=set(o.get('policy_ids',[])):fail('synthesis policy mismatch '+oid)
  for rid in rels:
   if rid in ri and not set(ri[rid]['forecast_ids'])<=set(ids):fail('relation outside synthesis inputs '+oid)
  used.update(ids)
 if set(fi)-used and not d.get('synthesis_scope_note'):fail('unsynthesized forecasts require scope note')
 for key,allowed in [('changed_regulation_outlook_ids',fi),('changed_relation_ids',ri)]:refs(d.get('handoff',{}),key,allowed,False)
 flags=[]
 def report_flags(sec):
  for key in ['relation_block','synthesis_block']:
   if sec.get(key):flags.append(key)
  for sub in sec.get('subsections',[]):report_flags(sub)
 for sec in d.get('report',{}).get('sections',[]):
  if sec.get('id')=='08.1':report_flags(sec)
 if sorted(flags)!=['relation_block','synthesis_block']:fail('08.1 requires relation and synthesis derivation blocks')
 return errors
