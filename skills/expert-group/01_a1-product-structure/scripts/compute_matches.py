#!/usr/bin/env python3
"""A1 v2.2: fail-closed evidence gate for necessary structural patterns.
Only computes pattern satisfaction. Does not establish scientific truth, adoption,
commercial status, or release approval. Old records remain readable as candidates.
"""
import argparse, json
from pathlib import Path
from collections import Counter

FACT_KINDS = {'product_fact','manufacturer_disclosure','patent_disclosure'}
BLOCKED = {'inference','assumption','unknown','conflict','historical_only','candidate','label_inferred','ai_inferred','pending','unreviewed'}

def direct_fact(obj, sources):
    ids=obj.get('source_ids') or []
    return (obj.get('kind') in FACT_KINDS and isinstance(ids,list) and bool(ids)
        and bool(obj.get('locator')) and obj.get('admission') not in BLOCKED
        and obj.get('support') not in BLOCKED and obj.get('state') not in {'unknown','conflict','not_applicable'}
        and all(i in sources and sources[i].get('read_status')=='original_read' for i in ids))

def exact(a,b):
    # Avoid Python's True == 1 and False == 0. No substring or fuzzy matching.
    return type(a) is type(b) and a == b

def value_match(value, allowed):
    return any(exact(value, x) for x in allowed)

def ent_ok(e, spec):
    if spec.get('role') and e.get('role') != spec['role']: return False
    if spec.get('role_any') and e.get('role') not in spec['role_any']: return False
    for k,v in (spec.get('attrs') or {}).items():
        attrs=e.get('attributes') or {}
        if k not in attrs: return False
        if not value_match(attrs[k], v if isinstance(v,list) else [v]): return False
    return True

def atom_ok(atom, sample, ents, rels, sources=None):
    sources=sources or {}; sid=sample['id']; t=atom['type']
    if t=='entity':
        ids={e['id'] for e in ents if e.get('sample_id')==sid and direct_fact(e,sources) and ent_ok(e,atom)}
        count=atom.get('min_count',1)
        return isinstance(count,int) and not isinstance(count,bool) and count>=1 and len(ids)>=count
    if t=='facet':
        f=(sample.get('facets') or {}).get(atom['dimension']) or {}
        if f.get('state')!='known' or not direct_fact(f,sources): return False
        # Legacy contains_any is interpreted as exact approved value, never free-text substring.
        allowed=atom.get('value_in',atom.get('contains_any',[]))
        if not isinstance(allowed,list) or not allowed: return False
        if atom.get('negate'):
            # A rule's explicit:true is not evidence. Require explicit, source-backed absence of each named target.
            targets=f.get('absent_targets',[])
            return (f.get('assertion')=='explicit_absence' and isinstance(targets,list)
                    and all(value_match(x,targets) for x in allowed))
        if f.get('assertion')=='explicit_absence': return False
        if f.get('normalization_reviewed') is True and 'normalized_value' in f:
            value=f['normalized_value']
        else: value=f.get('value')
        return value is not None and value_match(value,allowed)
    if t=='relation':
        em={e['id']:e for e in ents if e.get('sample_id')==sid and direct_fact(e,sources)}
        for r in rels:
            if r.get('sample_id')!=sid or r.get('predicate')!=atom['predicate']: continue
            if r.get('support')!='source_stated' or not direct_fact(r,sources): continue
            if r.get('assertion')=='explicit_absence': continue
            a,b=em.get(r.get('from_id')),em.get(r.get('to_id'))
            if not a or not b: continue
            if 'condition' in atom and not exact(r.get('condition'),atom['condition']): continue
            if ent_ok(a,atom['from']) and ent_ok(b,atom['to']): return True
            if atom.get('either_direction') and ent_ok(b,atom['from']) and ent_ok(a,atom['to']): return True
        return False
    raise ValueError('unknown atom type '+t)

def label(atom):
    return atom.get('label') or json.dumps({k:v for k,v in atom.items() if k!='label'},ensure_ascii=False)

def compute(d):
    sources={s['id']:s for s in d.get('sources',[])}
    ents_by={}; rels_by={}
    for e in d.get('entities',[]): ents_by.setdefault(e['sample_id'],[]).append(e)
    for r in d.get('relations',[]): rels_by.setdefault(r['sample_id'],[]).append(r)
    samples={s['id']:s for s in d['samples']}; protos={p['id']:p for p in d['prototypes']}; dis=[]
    for m in d.get('matches',[]):
        p=protos[m['prototype_id']]; s=samples[m['sample_id']]; pats=p.get('required_patterns') or []
        sat=[]; mis=[]
        if not pats: st='not_computable'; mis=['无required_patterns']
        else:
            for a in pats:
                (sat if atom_ok(a,s,ents_by.get(s['id'],[]),rels_by.get(s['id'],[]),sources) else mis).append(label(a))
            st='confirmed' if not mis else ('conditional' if sat else 'evidence_missing')
        m['computed']={'status':st,'satisfied':sat,'missing':mis,'silent_negations':[],'gate_version':'2.2.0'}
        if st != m.get('status') and m.get('status') not in ('combination','rejected'):
            dis.append({'match_id':m['id'],'sample_id':m['sample_id'],'prototype_id':m['prototype_id'],'human':m.get('status'),'computed':st,'missing':mis})
    d.setdefault('coverage',{})['match_disagreements']=dis
    return dis

def main():
    ap=argparse.ArgumentParser();ap.add_argument('bundle');ap.add_argument('--out');a=ap.parse_args()
    d=json.loads(Path(a.bundle).read_text(encoding="utf-8"));dis=compute(d)
    Path(a.out or a.bundle).write_text(json.dumps(d,ensure_ascii=False,indent=1),encoding="utf-8")
    print(json.dumps({'computed':dict(Counter(m['computed']['status'] for m in d['matches'])),'disagreements':len(dis),'gate_version':'2.2.0'},ensure_ascii=False))
if __name__=='__main__': main()
