#!/usr/bin/env python3
"""Seal an actual research-stage artifact; timestamps describe writes, not thinking."""
import argparse, datetime, hashlib, json
from pathlib import Path

def verify(directory,analysis=None):
    root=Path(directory); log=root/'receipts.jsonl'; errors=[]; nodes=[]; last=''
    if not log.exists():return {'ok':False,'errors':['receipts.jsonl missing'],'nodes':[]}
    for line in log.read_text(encoding='utf-8').splitlines():
        r=json.loads(line); p=root/r['artifact']; nodes.append(r['node_id'])
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest()!=r['sha256']:errors.append('changed/missing '+r['artifact'])
        if last and r['created_at']<last:errors.append('nonmonotonic checkpoint time')
        last=r['created_at']
    if analysis is not None:
        try:
            binding=json.loads((root/'analysis_binding.json').read_text(encoding='utf-8'))
            expected=build_binding(root,Path(analysis))
            for key in ['run_id','analysis_sha256','adopted','policy_binding']:
                if binding.get(key)!=expected.get(key):errors.append('analysis binding mismatch: '+key)
        except (OSError,ValueError,KeyError,TypeError) as exc:errors.append('analysis binding invalid: '+str(exc))
    return {'ok':not errors,'errors':errors,'nodes':nodes,'note':'File chronology and adopted-version binding only; not research quality.'}

def seal(node,artifact,directory,note):
    if node not in [f'B{i}' for i in range(10)]:raise ValueError('node must be B0-B9')
    src=Path(artifact); raw=src.read_bytes();json.loads(raw)
    root=Path(directory);root.mkdir(parents=True,exist_ok=True);log=root/'receipts.jsonl'
    rows=[json.loads(x) for x in log.read_text(encoding='utf-8').splitlines()] if log.exists() else []
    name=f'{len(rows)+1:03d}_{node}.json';target=root/name
    with target.open('xb') as f:f.write(raw)
    r={'sequence':len(rows)+1,'node_id':node,'created_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'artifact':name,'sha256':hashlib.sha256(raw).hexdigest(),'note':note}
    with log.open('a', encoding='utf-8') as f:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    return r

def canonical_hash(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def find_values(value,key):
    if isinstance(value,dict):
        for k,v in value.items():
            if k==key:yield v
            yield from find_values(v,key)
    elif isinstance(value,list):
        for v in value:yield from find_values(v,key)

def build_binding(directory,analysis):
    root=Path(directory);path=Path(analysis);d=json.loads(path.read_text(encoding='utf-8'));run_id=d['run']['run_id']
    receipts=[json.loads(line) for line in (root/'receipts.jsonl').read_text(encoding='utf-8').splitlines()]
    stages=[(r,json.loads((root/r['artifact']).read_text(encoding='utf-8'))) for r in receipts]
    b0=[(r,v) for r,v in stages if r['node_id']=='B0' and (v.get('run_id')==run_id or v.get('run',{}).get('run_id')==run_id)]
    if not b0:raise ValueError('B0 run identity does not match final analysis')
    initial=b0[0][1].get('snapshot',{})
    policy_binding={'snapshot_id':initial.get('snapshot_id'),'content_hash':initial.get('content_hash')}
    if not all(policy_binding.values()) or not any(all(x.get(k)==v for k,v in policy_binding.items()) for x in d['policy_inputs']):
        raise ValueError('B0 policy snapshot does not match final policy inputs')
    adopted={}
    for key,node in [('questions','B2'),('updates','B3'),('branches','B6')]:
        expected=canonical_hash(d['discovery'][key]);matches=[]
        for receipt,value in stages:
            if receipt['node_id']==node and any(canonical_hash(v)==expected for v in find_values(value,key)):
                matches.append(receipt)
        if not matches:raise ValueError('final discovery.'+key+' has no matching '+node+' checkpoint')
        r=matches[-1];adopted[key]={'node_id':node,'artifact':r['artifact'],'stage_sha256':r['sha256'],'object_sha256':expected}
    return {'run_id':run_id,'analysis_file':path.name,'analysis_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'policy_binding':policy_binding,'adopted':adopted}

def bind(directory,analysis):
    root=Path(directory);r=build_binding(root,analysis);r['bound_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()
    # This pointer is regenerated after real revisions; the stage receipts remain immutable.
    (root/'analysis_binding.json').write_text(json.dumps(r,ensure_ascii=False,indent=2), encoding='utf-8')
    return r

def main():
    p=argparse.ArgumentParser();p.add_argument('--node');p.add_argument('--artifact');p.add_argument('--directory',required=True);p.add_argument('--note',default='');p.add_argument('--verify',action='store_true');p.add_argument('--bind-analysis');p.add_argument('--analysis');a=p.parse_args()
    if a.bind_analysis:
        print(json.dumps(bind(a.directory,a.bind_analysis),ensure_ascii=False));return
    if a.verify:
        r=verify(a.directory,a.analysis);print(json.dumps(r,ensure_ascii=False));raise SystemExit(not r['ok'])
    if not a.node or not a.artifact:p.error('--node and --artifact required')
    print(json.dumps(seal(a.node,a.artifact,a.directory,a.note),ensure_ascii=False))
if __name__=='__main__':main()
