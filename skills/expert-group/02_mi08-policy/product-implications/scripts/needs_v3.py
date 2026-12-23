#!/usr/bin/env python3
"""B-III v3 checks on top of the 2.2 contract: trigger sweep covers every constraint family; contradictions reference
existing constraints and needs; legal-boundary contradictions carry no separation direction; prior needs were re-checked.
usage: python needs_v3.py b3_run.json constraints.json"""
import json, sys

def validate_v3(d, cons):
    e = []
    v3 = d.get('v3') or {}
    cid_fam = {c['id']: c['family'] for c in cons['constraints'] if c['kind'] != 'note'}
    swept = {c for x in v3.get('trigger_sweep', []) for c in x.get('constraints', [])}
    covered = {cid_fam[c] for c in swept if c in cid_fam}
    for f in sorted(set(cid_fam.values()) - covered):
        e.append(f'trigger sweep missing family {f}')
    if 'held_signals' not in d:
        e.append('missing held_signals')
        held = []
    else:
        held = d.get('held_signals') or []
    nids = {n['id'] for n in d['needs']} | {h['id'] for h in held}
    for x in v3.get('trigger_sweep', []):
        if not x.get('result'): e.append(f'sweep {x.get("family")} has no disposition')
        for c in x.get('constraints', []):
            if c not in cid_fam: e.append(f'sweep unknown constraint {c}')
    for c in v3.get('contradictions', []):
        for k in ('id', 'title', 'type', 'constraints', 'needs', 'evidence'):
            if not c.get(k): e.append(f'{c.get("id")} missing {k}')
        if c.get('type') not in ('技术矛盾', '物理矛盾', '经营矛盾', '法律边界'): e.append(f'{c["id"]} type')
        if c.get('type') == '法律边界' and c.get('separation'): e.append(f'{c["id"]} legal boundary must not carry a separation direction')
        if c.get('type') != '法律边界' and not c.get('separation'): e.append(f'{c["id"]} missing separation direction')
        for x in c.get('constraints', []):
            if x not in cid_fam: e.append(f'{c["id"]} unknown constraint {x}')
        for x in c.get('needs', []):
            if x not in nids: e.append(f'{c["id"]} unknown need {x}')
    for n in d['needs']:
        last = n['trace']['evidence_updates'][-1]
        if d['as_of'] not in json.dumps(n['trace'], ensure_ascii=False) and 'MI08-CONS' not in last.get('source_ids', []) and 'VOC-ECIG' not in last.get('source_ids', []):
            e.append(f'{n["id"]} not re-checked in this run')
    if not v3.get('n1_scan', {}).get('n_total'): e.append('N1 scan statistics missing')
    return e

if __name__ == '__main__':
    d = json.load(open(sys.argv[1], encoding='utf-8')); c = json.load(open(sys.argv[2], encoding='utf-8'))
    err = validate_v3(d, c); print('\n'.join(err) or 'ok'); sys.exit(1 if err else 0)
