"""Candidate AU integrity gate. Never certifies semantic truth or reviewer identity."""
from pathlib import Path
import json,hashlib,argparse,sys
ROOT=Path(__file__).resolve().parents[1]
def load(p):
    def pairs(x):
        d={}
        for k,v in x:
            if k in d: raise ValueError('duplicate key '+k)
            d[k]=v
        return d
    return json.loads(Path(p).read_text(encoding='utf-8'),object_pairs_hook=pairs)
def digest(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def filehash(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def safe(root,path):
    q=(root/path).resolve()
    if Path(path).is_absolute() or root.resolve() not in q.parents:raise ValueError('unsafe path: '+path)
    return q
def inventory(root=ROOT):
    m=load(root/'snapshot_manifest.json'); bad=[]
    for x in m:
        p=safe(root,x['path'])
        if not p.is_file() or filehash(p)!=x['sha256']:bad.append(x['path'])
    return {'artifacts':len(m),'reports':sum(x['role']=='report' for x in m),'MI_experts':sorted({x['expert'] for x in m if x['role']=='report' and x['expert'].startswith('MI')}),'invalid':bad,'status':'integrity_ok' if not bad else 'blocked'}
def prepare(expert,level,root=ROOT,unit_ids=None):
    pol=load(root/'references/review_policy.json'); manifest=load(root/'snapshot_manifest.json'); inv=inventory(root)
    if expert not in pol['domains'] or level not in pol['levels'] or inv['invalid']:raise ValueError('invalid target, level or source fingerprint')
    target=[x for x in manifest if x['expert']==expert and x['role']=='report']
    if not target:raise ValueError('no target report')
    # Unit list supplied by the author, then independently reconciled with the rendered report.
    out={'expert':expert,'level':level,'policy_digest':filehash(root/'references/review_policy.json'),'manifest_digest':digest(manifest),'target':target,'context':manifest,'required_common':[x['id'] for x in pol['common']],'required_domain':list(dict.fromkeys([x.strip() for x in pol['domains'][expert]['focus'].split('；') if x.strip()]+pol['domains'][expert].get('additional',[]))),'core_units':unit_ids or [],'status':'request_only_not_reviewed'}
    return {**out,'digest':digest(out)}
def nonempty(x):return isinstance(x,str) and bool(x.strip())
def gate(packet,review,root=ROOT):
    problems=[]; policy=load(root/'references/review_policy.json'); payload={k:v for k,v in packet.items() if k!='digest'}
    def need(ok,msg):
        if not ok:problems.append(msg)
    need(packet.get('digest')==digest(payload),'invalid packet digest')
    need(packet.get('manifest_digest')==digest(load(root/'snapshot_manifest.json')) and not inventory(root)['invalid'],'source files changed or missing')
    need(packet.get('policy_digest')==filehash(root/'references/review_policy.json'),'policy changed')
    need(review.get('packet_digest')==packet.get('digest'),'review bound to different version')
    for k in ['author','reviewer','independence','coverage_basis']:
        need(nonempty(review.get(k)),k+' missing')
    need(review.get('self_review_digest')==packet.get('digest'),'no version-bound self review')
    need(review.get('author')!=review.get('reviewer'),'author cannot self-approve')
    need(review.get('separate_execution') is True and nonempty(review.get('execution_receipt')),'no separate reviewer execution receipt')
    need(review.get('status')=='reviewed','review not completed')
    for name,req in [('common',packet.get('required_common',[])),('domain',packet.get('required_domain',[]))]:
        assess=review.get(name,{})
        need(set(assess)==set(req),name+' missing/unexpected criteria')
        for key in req:
            a=assess.get(key,{})
            need(a.get('state') in ('通过','不适用') and nonempty(a.get('basis')) and nonempty(a.get('locator')),name+': '+key+' unresolved')
    units=packet.get('core_units',[]); need(bool(units) and len(set(units))==len(units),'no unique inventoried core units')
    scores=review.get('core',{}); need(set(scores)==set(units),'core units missing')
    for key in units:
        a=scores.get(key,{})
        need(a.get('disposition') in ('retain','full_only','withdraw') and nonempty(a.get('basis')) and nonempty(a.get('locator')),'core disposition unresolved: '+key)
        sc=a.get('scores',{}); need(set(sc)==set(policy['rubric']) and all(type(v) is int and 0<=v<=4 for v in sc.values()),'missing core scores: '+key)
        if a.get('disposition')=='retain':need(all(sc.get(k,0)>=3 for k in ('relevance','increment','importance','evidence','clarity')),'retained deep core below minimum anchor: '+key)
    if packet.get('level') in ('L2','L3'):
        need(review.get('blind_freeze') is True and nonempty(review.get('freeze_receipt')),'independent pre-read discovery not verified')
        need(all(nonempty(review.get('omission_routes',{}).get(k)) for k in ('predefined','open','cross_expert')),'three omission routes incomplete')
    vis=review.get('visual',{});need(vis.get('packet_digest')==packet.get('digest') and vis.get('semantic_review') is True and nonempty(vis.get('basis')) and bool(vis.get('screenshots')),'visual semantic review missing or stale')
    for path in vis.get('screenshots',[]):
        try:need(safe(root,path).is_file(),'missing screenshot '+str(path))
        except (ValueError,TypeError):problems.append('unsafe screenshot path')
    need(review.get('open_blockers')==[],'open blockers')
    for issue in review.get('remediation',[]):need(issue.get('closed') is True and nonempty(issue.get('recheck_basis')) and issue.get('packet_digest')==packet.get('digest'),'unclosed or stale remediation')
    return {'status':'blocked' if problems else 'record_conditions_met_pending_authorized_signoff','problems':problems,'warning':'Format/version checks only. A trusted orchestrator must verify actual reviewer independence, semantic truth, underlying source access and signoff.'}
def lookup(query,expert=None,root=ROOT):
    items=load(root/'snapshot_manifest.json'); results=[]
    for x in items:
        if (expert is None or x['expert']==expert) and x.get('index'):
            lines=safe(root,x['index']).read_text(encoding='utf-8').splitlines(); heading=''
            for n,line in enumerate(lines,1):
                if line.startswith('## '):heading=line
                if query.casefold() in line.casefold():results.append({'expert':x['expert'],'report':x['path'],'index_line':n,'section':heading,'text':line[:600],'sha256':x['sha256']})
    return results[:100]
def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='cmd',required=True);s.add_parser('inventory');a=s.add_parser('prepare');a.add_argument('--expert',required=True);a.add_argument('--level',choices=['L1','L2','L3'],default='L2');a.add_argument('--units',nargs='*',default=[]);a=s.add_parser('lookup');a.add_argument('--query',required=True);a.add_argument('--expert');a=s.add_parser('gate');a.add_argument('--packet',required=True);a.add_argument('--review',required=True);a=p.parse_args()
    if a.cmd=='inventory':out=inventory()
    elif a.cmd=='prepare':out=prepare(a.expert,a.level,unit_ids=a.units)
    elif a.cmd=='lookup':out=lookup(a.query,a.expert)
    else:out=gate(load(a.packet),load(a.review))
    print(json.dumps(out,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
