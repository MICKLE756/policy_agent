#!/usr/bin/env python3
"""Validate evidence references and image slots, not engineering truth."""
import json,sys,base64
from pathlib import Path

def validate(d,base):
    errors=[];warnings=[]
    def need(o,keys,where):
        for k in keys:
            if k not in o: errors.append(f'{where}: missing {k}')
    need(d,['schema_version','title','scope','sources','samples','prototypes','cards','coverage','runs'],'root')
    sources=d.get('sources',[]);sids={s.get('id') for s in sources}
    if len(sids)!=len(sources):errors.append('duplicate source id')
    for s in sources:need(s,['id','title','url','kind','locator','scope'],f'source {s.get("id")}')
    def refs(o,w):
        for s in o.get('source_ids',[]):
            if s not in sids:errors.append(f'{w}: unknown source {s}')
    def confidence(o,w):
        if o.get('confidence') not in ['高','中','低','未知']:errors.append(f'{w}: invalid confidence')
        if not o.get('reason'):errors.append(f'{w}: no confidence reason')
        refs(o,w)
    samples=d.get('samples',[]);sampleids={s.get('id') for s in samples}
    if len(sampleids)!=len(samples):errors.append('duplicate sample id')
    for s in samples:
        need(s,['id','name','status','signature','source_ids','confidence','reason'],'sample');confidence(s,s.get('id'))
    protos=d.get('prototypes',[]);pids={p.get('id') for p in protos}
    if len(pids)!=len(protos):errors.append('duplicate prototype id')
    for p in protos:
        need(p,['id','name','definition','required_relations','variants','exclusions','sample_ids','source_ids','confidence','reason','status'],'prototype');confidence(p,p.get('id'))
        for s in p.get('sample_ids',[]):
            if s not in sampleids:errors.append(f'{p.get("id")}: unknown sample {s}')
    seen=set()
    for c in d.get('cards',[]):
        cid=c.get('id');need(c,['id','prototype_id','title','summary','claims','images','modules','paths','variants','gaps'],'card')
        if cid in seen:errors.append(f'duplicate card id {cid}')
        seen.add(cid)
        if c.get('prototype_id') not in pids:errors.append(f'{cid}: unknown prototype')
        for claim in c.get('claims',[]):
            need(claim,['id','text','kind','confidence','reason','source_ids'],f'{cid} claim');confidence(claim,cid)
            if claim.get('kind') not in ['product_fact','manufacturer_disclosure','patent_disclosure','inference','assumption','unknown','conflict']:errors.append(f'{cid}: invalid claim kind')
            if claim.get('kind') in ['product_fact','manufacturer_disclosure','patent_disclosure'] and not claim.get('source_ids'):errors.append(f'{cid}: sourced fact has no source')
        roles={i.get('role') for i in c.get('images',[])}
        if not {'appearance','internal'}.issubset(roles):errors.append(f'{cid}: missing appearance/internal slot')
        for im in c.get('images',[]):
            need(im,['role','status','relation','caption'],f'{cid} image')
            if im.get('relation') not in ['corresponding_product','manufacturer_system','analogous_patent','analyst_schematic']:errors.append(f'{cid}: invalid image relation')
            if im.get('status')=='available':
                path=base/str(im.get('path',''))
                if not im.get('path') or not path.is_file():
                    data=im.get('embedded_data_url','')
                    try:
                        head,payload=data.split(',',1)
                        if not head.startswith('data:image/') or not head.endswith(';base64') or not base64.b64decode(payload,validate=True):raise ValueError('bad image')
                    except (ValueError,TypeError):errors.append(f'{cid}: missing image file or embedded image {im.get("path")}')
                if im.get('relation')!='analyst_schematic' and im.get('source_id') not in sids:errors.append(f'{cid}: image has no known source')
            elif im.get('status')=='missing':
                if not im.get('reason'):errors.append(f'{cid}: missing image without reason')
                warnings.append(f'{cid}: {im.get("role")} unavailable')
            else:errors.append(f'{cid}: invalid image status')
    if d.get('scope',{}).get('mode') in ['full','cards'] and not d.get('cards'):errors.append('no cards in full/cards mode')
    if str(d.get('schema_version','')).startswith('2'):
        need(d,['dimensions','entities','relations','matches','classification_decisions'],'v2 root')
        dims=d.get('dimensions',[]); dimids={x.get('id') for x in dims}
        if len(dimids)!=len(dims):errors.append('duplicate dimension id')
        for x in dims:need(x,['id','name','definition','required','applies_to','seed_or_discovered','source_ids'],'dimension');refs(x,'dimension')
        required={x['id'] for x in dims if x.get('required')}
        states=['known','unknown','conflict','not_applicable']
        kinds=['product_fact','manufacturer_disclosure','patent_disclosure','inference','assumption','unknown','conflict']
        def fact(o,w):
            need(o,['kind','source_ids','locator','confidence','reason'],w);confidence(o,w)
            if o.get('kind') not in kinds:errors.append(f'{w}: invalid kind')
            if o.get('kind') in kinds[:3] and not o.get('source_ids'):errors.append(f'{w}: missing factual evidence')
        for s in sources:
            need(s,['root_evidence_id','read_status','access_date'],'source')
            if s.get('read_status') not in ['original_read','inherited_summary']:errors.append('invalid read_status')
        for s in samples:
            need(s,['unit_type','facets','evidence_unit','role','market_scope'],s['id'])
            if s.get('unit_type') not in ['product_model','patent_embodiment','supplier_platform']:errors.append(f'{s["id"]}: invalid unit_type')
            if s.get('role') not in ['seed','holdout','boundary']:errors.append(f'{s["id"]}: invalid role')
            fs=s.get('facets',{})
            for k in required-fs.keys():errors.append(f'{s["id"]}: missing facet {k}')
            for k,f in fs.items():
                w=s['id']+'/'+k
                if k not in dimids:errors.append(f'{w}: unknown dimension')
                need(f,['value','state'],w);fact(f,w)
                if f.get('state') not in states:errors.append(f'{w}: invalid state')
                if f.get('state')=='unknown' and f.get('value') is not None:errors.append(f'{w}: unknown value must be null')
                if f.get('state')=='known' and f.get('value') is None:errors.append(f'{w}: known value is null')
        ents=d.get('entities',[]); em={x.get('id'):x for x in ents}
        if len(em)!=len(ents):errors.append('duplicate entity id')
        for x in ents:
            need(x,['id','sample_id','name','role'],'entity')
            if x.get('sample_id') not in sampleids:errors.append('unknown entity sample')
        rels=d.get('relations',[])
        for x in rels:
            need(x,['id','sample_id','from_id','predicate','to_id','condition'],'relation');fact(x,x.get('id','relation'))
            if x.get('sample_id') not in sampleids:errors.append('unknown relation sample')
            for k in ['from_id','to_id']:
                e=em.get(x.get(k))
                if not e:errors.append(f'{x.get("id")}: unknown endpoint')
                elif e['sample_id']!=x.get('sample_id'):errors.append(f'{x.get("id")}: cross-sample endpoint')
        pm={p['id']:p for p in protos}
        for p in protos:
            need(p,['level','parent_ids','subsystem','assessments'],p['id'])
            if p.get('level') not in ['system','subsystem','variant']:errors.append('invalid platform level')
            for par in p.get('parent_ids',[]):
                if par not in pids:errors.append('unknown platform parent')
            need(p.get('assessments',{}),['existence','independence','typicality','adoption'],p['id']+' assessments')
        def walk(k,trail):
            if k in trail:errors.append('platform hierarchy cycle');return
            for q in pm.get(k,{}).get('parent_ids',[]):walk(q,trail+[k])
        for k in pids:walk(k,[])
        for x in d.get('matches',[]):
            need(x,['id','sample_id','prototype_id','status','reason','source_ids','missing_relations'],'match');refs(x,'match')
            if x.get('sample_id') not in sampleids or x.get('prototype_id') not in pids:errors.append('invalid match endpoint')
            if x.get('status') not in ['confirmed','conditional','evidence_missing','rejected','combination']:errors.append('invalid match status')
            if x.get('status')=='confirmed' and x.get('missing_relations'):errors.append('confirmed match has missing relations')
        for key in ['relations','matches','classification_decisions']:
            ids=[x.get('id') for x in d.get(key,[])]
            if len(ids)!=len(set(ids)):errors.append('duplicate '+key+' id')
        for x in d.get('classification_decisions',[]):
            need(x,['id','sample_ids','decision','level','reason','evidence_ids','next_action'],'decision')
            if x.get('decision') not in ['existing_instance','variant','new_subplatform','new_system','combination','insufficient_evidence','revise_taxonomy']:errors.append('invalid classification decision')
            if not set(x.get('sample_ids',[]))<=sampleids:errors.append('unknown decision sample')
            if not set(x.get('evidence_ids',[]))<=sids:errors.append('unknown decision evidence')
        cov=d.get('coverage',{});need(cov,['dimension_counts','cross_checks','not_searched'],'coverage')
        for k in dimids:
            actual={st:sum(s.get('facets',{}).get(k,{}).get('state')==st for s in samples) for st in states}
            if cov.get('dimension_counts',{}).get(k)!=actual:errors.append(f'coverage counts differ: {k}')
        for run in d.get('runs',[]):
            need(run,['id','inputs','queries','evidence_ids','decisions','outputs','gaps','status'],'run')
            if not set(run.get('evidence_ids',[]))<=sids:errors.append('unknown run evidence')
        rids={x.get('id') for x in d.get('runs',[])}
        if not {'B1','B2','B3','B4','B5','B6'}<=rids:errors.append('missing B1-B6 node records')
    if str(d.get('schema_version',''))>='2.1':
        v21(d,errors,warnings,base)
    if str(d.get('schema_version','')) == '2.2':
        import copy
        from compute_matches import compute
        try:
            fresh=copy.deepcopy(d); compute(fresh)
            computed={m['id']:m['computed'] for m in fresh.get('matches',[])}
            for m in d.get('matches',[]):
                expected=computed[m['id']]
                if m.get('computed')!=expected: errors.append(m['id']+': stale or missing v2.2 calculation')
                if m.get('status')=='confirmed' and expected['status']!='confirmed': errors.append(m['id']+': necessary evidence gate failed')
        except (KeyError,ValueError,TypeError) as ex:
            errors.append('v2.2 compute failed: '+str(ex))
        for key in ['structures','interfaces','combinations','interface_groups','comparisons']:
            if key not in d: errors.append('v2.2 missing relationship collection '+key)
    return {'ok':not errors,'errors':errors,'warnings':warnings,'counts':{'samples':len(samples),'prototypes':len(protos),'cards':len(d.get('cards',[]))}}

def v21(d,errors,warnings,base):
    import collections
    vp=base/'..'/'assets'
    vocab=None
    for cand in [Path(__file__).parent.parent/'assets'/('vocab.'+d.get('vocab_domain','liquid-vaping')+'.json')]:
        if cand.exists(): vocab=json.loads(cand.read_text(encoding="utf-8"))
    if not vocab: errors.append('vocab file not found'); return
    roles=set(vocab['roles']); preds=set(vocab['predicates']); tasks=set(vocab['tasks']); states=set(vocab['states']); flows=set(vocab['flows'])
    for k in ['platform_contracts','peer_inputs','writebacks','round','vocab_version','legacy_option_map']:
        if k not in d: errors.append('v2.1 missing '+k)
    for e in d.get('entities',[]):
        if e.get('role') not in roles: errors.append(f"{e.get('id')}: role not in vocab ({e.get('role')})")
    for r in d.get('relations',[]):
        if r.get('predicate') not in preds: errors.append(f"{r.get('id')}: predicate not in vocab ({r.get('predicate')})")
        if not r.get('source_label'): errors.append(f"{r.get('id')}: missing source_label")
    pids={p['id'] for p in d['prototypes']}
    for p in d['prototypes']:
        if p.get('origin')=='peer_candidate':
            if p.get('status') in ('confirmed','已确认'): errors.append(p['id']+': peer candidate cannot be confirmed')
            continue
        if not p.get('required_patterns'): errors.append(p['id']+': missing required_patterns')
        if p.get('level')=='system':
            for k in ['user_tasks','product_states','flow_templates']:
                if not p.get(k): errors.append(p['id']+': system platform missing '+k)
            for t in p.get('user_tasks',[]):
                if t.get('task') not in tasks: errors.append(p['id']+': unknown task '+str(t.get('task')))
            for t in p.get('product_states',[]):
                if t.get('state') not in states: errors.append(p['id']+': unknown state '+str(t.get('state')))
        for ft in p.get('flow_templates',[]):
            if ft.get('flow') not in flows: errors.append(p['id']+': unknown flow')
            for rl in ft.get('chain',[]):
                if rl not in roles: errors.append(p['id']+': chain role not in vocab '+rl)
            if ft.get('status') not in ['sample_supported','partially_supported','generic_assumption','unknown']: errors.append(p['id']+': invalid flow status')
    for m in d.get('matches',[]):
        if 'computed' not in m: errors.append(m['id']+': run compute_matches.py (no computed)')
    if 'match_disagreements' not in d.get('coverage',{}): errors.append('coverage missing match_disagreements')
    for x in d.get('coverage',{}).get('match_disagreements',[]):
        if not x.get('accepted'): warnings.append('unadjudicated disagreement '+str(x.get('match_id')))
        elif not x.get('reason'): errors.append('accepted disagreement without reason '+str(x.get('match_id')))
    for r in d.get('relations',[]):
        if r.get('support') not in (None,'source_stated','label_inferred','ai_inferred'): errors.append(r['id']+': bad support '+str(r.get('support')))
    for c in d.get('platform_contracts',[]):
        for k in ['id','name','version','system_id','subsystem_rules','axis_values','tasks','states','flow_templates','anchor_samples','unknowns','downstream_refs']:
            if k not in c: errors.append(f"contract {c.get('id')}: missing {k}")
        if c.get('system_id') not in pids: errors.append(f"contract {c.get('id')}: unknown system")
        for kind in ['required','allowed','excluded']:
            for x in c.get('subsystem_rules',{}).get(kind,[]):
                if x.get('id') not in pids: errors.append(f"contract {c.get('id')}: unknown subsystem {x.get('id')}")
                if not x.get('reason'): errors.append(f"contract {c.get('id')}: subsystem rule without reason")
    rnd=d.get('round',0)
    for p in d.get('peer_inputs',[]):
        if p.get('produced_in_round',0)>=rnd: errors.append('peer input same/later round '+str(p.get('snapshot_id')))
    for w in d.get('writebacks',[]):
        if w.get('status') not in ['proposed','applied','rejected']: errors.append('invalid writeback status')
    # anti-template
    def dup(vals,label):
        vals=[v for v in vals if v]
        if not vals: return
        c=collections.Counter(vals).most_common(1)[0]
        if c[1]>max(2,0.3*len(vals)): errors.append(f'templated {label} ({c[1]}/{len(vals)}): {str(c[0])[:24]}')
    dup([f.get('reason') for s in d['samples'] for f in s.get('facets',{}).values()],'facet reason')
    dup([r.get('reason') for r in d.get('relations',[])],'relation reason')
    dup([p.get('reason') for p in d['prototypes']],'prototype reason')
    hold=[s for s in d['samples'] if s.get('role')=='holdout']
    if len(hold)<0.2*len(d['samples']) and not d.get('coverage',{}).get('holdout_note'): errors.append('holdout <20% without holdout_note')

if __name__=='__main__':
    p=Path(sys.argv[1]);result=validate(json.loads(p.read_text(encoding="utf-8")),p.parent)
    print(json.dumps(result,ensure_ascii=False,indent=2));sys.exit(0 if result['ok'] else 1)
