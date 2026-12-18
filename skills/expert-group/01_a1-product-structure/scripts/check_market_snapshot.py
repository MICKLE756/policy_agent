#!/usr/bin/env python3
"""Read-only preflight. No scheduling or publishing."""
import argparse,datetime,json,hashlib
from pathlib import Path

def check(m,root,scope_key,dictionary_version,contract_version,now):
    errors=[]
    for k in ['snapshot_id','domain','scope_key','schema_version','as_of','valid_until','dictionary_version','contract_version','vocab_version','evidence_version','review_status','content_hashes','reviewer']:
        if not m.get(k):errors.append('missing '+k)
    if m.get('review_status')!='approved':errors.append('not approved')
    for k,v in [('scope_key',scope_key),('dictionary_version',dictionary_version),('contract_version',contract_version)]:
        if m.get(k)!=v:errors.append('incompatible '+k)
    try:
        a=datetime.date.fromisoformat(m['as_of']);b=datetime.date.fromisoformat(m['valid_until'])
        if not a<=now<=b:errors.append('snapshot date invalid or expired')
    except (KeyError,ValueError,TypeError):errors.append('invalid dates')
    hashes=m.get('content_hashes')
    if not isinstance(hashes,dict) or not hashes:errors.append('missing artifact hashes')
    else:
        for name,want in hashes.items():
            p=(root/name).resolve()
            if not p.is_relative_to(root.resolve()) or not p.is_file():errors.append('invalid artifact '+name);continue
            if hashlib.sha256(p.read_bytes()).hexdigest()!=want:errors.append('hash mismatch '+name)
    return {'status':'reuse_snapshot' if not errors else 'refresh_or_block','errors':errors,'snapshot_id':m.get('snapshot_id')}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('manifest');p.add_argument('--scope-key',required=True);p.add_argument('--dictionary-version',required=True);p.add_argument('--contract-version',required=True);p.add_argument('--as-of',required=True);a=p.parse_args();path=Path(a.manifest);r=check(json.loads(path.read_text()),path.parent,a.scope_key,a.dictionary_version,a.contract_version,datetime.date.fromisoformat(a.as_of));print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(0 if r['status']=='reuse_snapshot' else 1)
