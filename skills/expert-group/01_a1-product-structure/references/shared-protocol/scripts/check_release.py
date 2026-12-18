#!/usr/bin/env python3
"""Check a release manifest of peer-expert snapshots (structure only, not scientific truth).

Checks: files exist and sha256 matches; IDs referenced across experts exist in the consumed providers;
variable IDs exist in the shared dictionary; open dependency triggers are listed.
v2 (skill-dependencies/2.0, ../dependencies.json):
  - same-round reads are allowed only from skills earlier in the run order (single pass, no cycles);
    reads of later skills, or of edges marked prev_round, must come from an earlier round;
  - hard dependencies missing -> error; hard_or_waiver missing without snapshot.waivers -> error;
    soft dependencies missing -> listed as info; consuming an undeclared expert -> warning;
  - consumes_writebacks outside a manifest with mode = refresh -> error (writebacks are absorbed only in refresh rounds).
Usage: check_release.py MANIFEST.json [--write-hashes]
"""
import argparse, hashlib, json, sys
from pathlib import Path

PROVIDER_KEYS = {
    'tree': [('branches', 'branch_id')],
    'maturity': [('branches', 'branch_id'), ('records', 'branch_id')],
    'mechanism': [('mechanisms', 'id')],
    'failure': [('paths', 'id'), ('fault_tree.events', 'id')],
    'a1': [('prototypes', 'id'), ('platform_contracts', 'id')],
    'a2': [('ctq_catalog', 'id'), ('ctq_cards', 'card_id')],
    'causality': [('chains', 'chain_id')],
    'solutions': [('candidates', 'cand_id'), ('concepts', 'concept_id')],
}
REF_FIELDS = {'branch_id': 'branch', 'branch_ids': 'branch', 'mechanism_id': 'mechanism', 'mechanism_ids': 'mechanism',
              'path_id': 'path', 'path_ids': 'path', 'failure_path_ids': 'path', 'variable_id': 'variable', 'variable_ids': 'variable',
              'platform_contract_id': 'platform', 'platform_ids': 'platform', 'ctq_id': 'ctq', 'ctq_ids': 'ctq'}
SKIP_KEYS = {'cards', 'legacy_option_map', 'old_to_new', 'raw_artifact', 'forward_test', 'change_log', 'maturity_history', 'upstream_screen'}
# per-expert field meaning overrides (same key, different namespace)
EXPERT_OVERRIDE = {'tree': {'path_id': 'axis_path', 'path_ids': 'axis_path'}, 'maturity': {'path_id': 'axis_path', 'path_ids': 'axis_path'}}
DEPS_PATH = Path(__file__).resolve().parents[1] / 'dependencies.json'
KIND_OF = {'solutions': 'solution', 'causality': 'chain', 'a1': 'platform', 'a2': 'ctq', 'a4': 'a4obj', 'tree': 'branch', 'maturity': 'branch', 'mechanism': 'mechanism', 'failure': 'path'}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def dig(d, dotted):
    cur = d
    for k in dotted.split('.'):
        cur = cur.get(k, {}) if isinstance(cur, dict) else {}
    return cur if isinstance(cur, list) else []


def ids_of(expert, data):
    out = set()
    for coll, key in PROVIDER_KEYS.get(expert, []):
        out |= {x.get(key) for x in dig(data, coll) if isinstance(x, dict) and x.get(key)}
    return out


def walk_refs(obj, acc, path='', override=None):
    override = override or {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in SKIP_KEYS:
                continue
            if k in REF_FIELDS:
                vals = v if isinstance(v, list) else [v]
                for x in vals:
                    if isinstance(x, str) and x:
                        acc.append((override.get(k, REF_FIELDS[k]), x, path + '.' + k))
            walk_refs(v, acc, path + '.' + k, override)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            walk_refs(v, acc, f'{path}[{i}]', override)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('manifest'); ap.add_argument('--write-hashes', action='store_true')
    a = ap.parse_args(); mp = Path(a.manifest); m = json.loads(mp.read_text()); base = mp.parent
    errors, warnings = [], []
    vd = m.get('variable_dictionary', {})
    var_ids = set()
    if vd.get('path'):
        vp = base / vd['path']
        if vp.exists():
            var_ids = {v['variable_id'] for v in json.loads(vp.read_text()).get('variables', [])}
            if a.write_hashes: vd['sha256'] = sha(vp)
            elif vd.get('sha256') and vd['sha256'] != sha(vp): errors.append('variable dictionary hash mismatch')
        else:
            errors.append('variable dictionary missing')
    snaps = {s['snapshot_id']: s for s in m.get('snapshots', [])}
    data = {}
    for sid, s in snaps.items():
        p = base / s['path']
        if not p.exists():
            errors.append(f'{sid}: file missing {s["path"]}'); continue
        if a.write_hashes: s['sha256'] = sha(p)
        elif s.get('sha256') and s['sha256'] != sha(p): errors.append(f'{sid}: sha256 mismatch')
        data[sid] = json.loads(p.read_text())
    deps = json.loads(DEPS_PATH.read_text(encoding='utf-8'))['skills'] if DEPS_PATH.exists() else {}
    info = []
    for sid, s in snaps.items():
        me = deps.get(s.get('expert'))
        if deps and not me:
            warnings.append(f'{sid}: expert {s.get("expert")} not in dependencies.json')
        declared = {}
        if me:
            for kind in ('hard', 'hard_or_waiver', 'soft'):
                for e in me.get(kind) or []:
                    declared[e['from']] = (kind, bool(e.get('prev_round')))
        consumed_experts = set()
        for c in s.get('consumes', []):
            cid = c.get('snapshot_id')
            cexp = snaps.get(cid, {}).get('expert', c.get('expert'))
            consumed_experts.add(cexp)
            prod = snaps.get(cid, {}).get('produced_in_round', c.get('produced_in_round'))
            mine = s.get('produced_in_round', 0)
            if prod is None:
                warnings.append(f'{sid}: consumes {cid} with unknown round'); continue
            if prod > mine:
                errors.append(f'{sid}: consumes {cid} from a later round {prod}'); continue
            if prod == mine:
                other = deps.get(cexp)
                prev_only = declared.get(cexp, (None, False))[1]
                if not me or not other or other['order'] >= me['order'] or prev_only:
                    errors.append(f'{sid}: consumes same-round {cid} ({cexp}); same-round reads only from earlier skills in the run order')
            if me and cexp not in declared:
                warnings.append(f'{sid}: consumes {cexp}, not a declared dependency of {s.get("expert")}')
        if me:
            waived = {w.get('expert'): w for w in s.get('waivers') or []}
            for e in me.get('hard') or []:
                if e['from'] not in consumed_experts:
                    errors.append(f'{sid}: hard dependency {e["from"]} ({e["what"]}) not consumed')
            for e in me.get('hard_or_waiver') or []:
                if e['from'] not in consumed_experts:
                    w = waived.get(e['from'])
                    if not w or not w.get('reason') or not w.get('approved_by'):
                        errors.append(f'{sid}: {e["from"]} ({e["what"]}) neither consumed nor waived with reason and approved_by')
            for e in me.get('soft') or []:
                if e['from'] not in consumed_experts:
                    info.append(f'{sid}: soft input {e["from"]} absent ({e["what"]}); dependent conclusions must say so')
        if s.get('consumes_writebacks') and m.get('mode') != 'refresh':
            errors.append(f'{sid}: consumes writebacks outside a refresh round (set manifest mode = refresh)')
    # reference integrity
    for sid, s in snaps.items():
        if sid not in data: continue
        known = {'variable': var_ids}
        known.setdefault(KIND_OF.get(s['expert'], s['expert']), set()).update(ids_of(s['expert'], data[sid]))
        for c in s.get('consumes', []):
            cs = snaps.get(c.get('snapshot_id'))
            if cs and cs['snapshot_id'] in data:
                known.setdefault(KIND_OF.get(cs['expert'], cs['expert']), set()).update(ids_of(cs['expert'], data[cs['snapshot_id']]))
        if s['expert'] in ('tree', 'maturity'):
            known['axis_path'] = {x.get('id') for t_ in snaps.values() if t_['expert'] == 'tree' and t_['snapshot_id'] in data
                                  for x in data[t_['snapshot_id']].get('config', {}).get('analysis_axes', {}).get('path_axis', [])}
        refs = []; walk_refs(data[sid], refs, override=EXPERT_OVERRIDE.get(s['expert']))
        bad = {}
        for kind, val, where in refs:
            if kind in known and known[kind] and val not in known[kind]:
                bad.setdefault(kind, set()).add(val)
            elif kind not in known or not known.get(kind):
                pass
        for kind, vals in bad.items():
            errors.append(f'{sid}: {len(vals)} dangling {kind} refs e.g. {sorted(vals)[:5]}')
    open_trig = [t['trigger_id'] for t in m.get('dependency_triggers', []) if t.get('status') != 'done']
    if a.write_hashes:
        mp.write_text(json.dumps(m, ensure_ascii=False, indent=1))
    print(json.dumps({'ok': not errors, 'errors': errors, 'warnings': warnings, 'soft_inputs_absent': info, 'open_triggers': open_trig,
                      'snapshots': len(snaps), 'variables': len(var_ids),
                      'meaning': '结构与引用检查；不证明科学正确'}, ensure_ascii=False, indent=1))
    sys.exit(bool(errors))


if __name__ == '__main__':
    main()
