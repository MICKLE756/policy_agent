"""v3.1 记录校验：必有值非空；必回应＝值或合法状态；P2 值引用片段；NEW 结构完整；片段定位齐全；每工序字段预算。
用法：python3 validate_v31.py <records.py | 记录.json | 目录> [out.json]"""
import sys, json, runpy, collections
STATES = {'原文未述', '本轮未读到', '工具不能取得', '不适用', '依赖假设'}
MUST_VALUE = {('p0', 'disposition'), ('p0', 'disposition_reason'), ('p0', 'primary_branch'), ('p2a', 'solution'), ('p2a', 'objects'), ('p2b', 'ctq_effects')}
MUST_RESPOND = {('p2a', 'technical_problem'), ('p2a', 'improvement'), ('p2a', 'condition'), ('p2a', 'platform'), ('p2b', 'causal_chain'), ('p2b', 'stated_tradeoffs'), ('p3', 'change_type'), ('p3', 'sys_level'), ('p3', 'abstract_problem')}
CTQ_KEYS = ['embodiment', 'role', 'group_id', 'ctq_id', 'direction', 'magnitude', 'condition', 'baseline', 'quote', 'evidence']
NEW_KEYS = ['raw', 'nearest_parent', 'relation', 'library']
ROLES = {'主目标', '附带改善', '副作用', '原文提到但未验证'}
BUDGET = 15
LIBS = {'CTQ 库', '工程指标', '组件 / 结构 / 界面库', '材料库', '工艺库', '共享变量字典', '工况库', '失效模式库', '机理库', '效应与功能库', '平台库', '测量方法库', '实体库', '标准法规库', '设计规则库'}

def empty(v): return v is None or v == '' or v == [] or v == {}
def is_state(v): return isinstance(v, dict) and set(v) == {'state'} and v['state'] in STATES

def walk(o, path=''):
    if isinstance(o, dict):
        yield path, o
        for k, v in o.items(): yield from walk(v, f'{path}.{k}')
    elif isinstance(o, list):
        for i, v in enumerate(o): yield from walk(v, f'{path}[{i}]')

def check(r):
    err, warn, st = [], [], collections.Counter()
    sid = r['source']['source_id']
    frag_ids = {f['id'] for f in r['p1']['fragments']}
    for f in r['p1']['fragments']:
        if not f.get('locator'): err.append(f"{f['id']} 无定位")
        if not f.get('text'): err.append(f"{f['id']} 无原文")
    for sec, key in MUST_VALUE:
        v = r[sec].get(key)
        if empty(v) or is_state(v): err.append(f'必有值缺失 {sec}.{key}')
    for sec, key in MUST_RESPOND:
        if key not in r[sec]: err.append(f'必回应未回应 {sec}.{key}')
    for p, d in walk(r):
        if 'state' in d and set(d) == {'state'}:
            if d['state'] not in STATES: err.append(f'非法状态 {p}: {d["state"]}')
            st[d['state']] += 1
    # P2 值必须引用片段
    for sec in ('p2a', 'p2b'):
        for p, d in walk(r[sec], sec):
            for k in ('frags', 'frag', 'quote'):
                if k in d:
                    refs = d[k] if isinstance(d[k], list) else [d[k]]
                    for x in refs:
                        if x not in frag_ids: err.append(f'{p}.{k} 引用不存在的片段 {x}')
    effs = r['p2b'].get('ctq_effects') if isinstance(r['p2b'].get('ctq_effects'), list) else []
    edges = r['p2b']['causal_chain'].get('edges', []) if isinstance(r['p2b'].get('causal_chain'), dict) else []
    for i, e in enumerate(effs):
        miss = [k for k in CTQ_KEYS if k not in e]
        if miss: err.append(f'CTQ[{i}] 缺键 {miss}')
        if e.get('role') not in ROLES: err.append(f'CTQ[{i}] 角色非法')
        if e.get('direction') not in ('↑', '↓', '→', '±'): err.append(f'CTQ[{i}] 方向非法')
    # NEW 结构
    news = []
    for p, d in walk(r):
        tag = d.get('id') or d.get('var') or d.get('ctq_id') or ''
        if isinstance(tag, str) and tag.startswith('NEW'):
            miss = [k for k in NEW_KEYS if k not in d and not (k == 'raw' and tag.startswith('NEW｜'))]
            if miss: err.append(f'NEW 缺键 {p}: {miss}')
            if d.get('library') not in LIBS: warn.append(f'NEW 目标库不在固定名称内 {p}: {d.get("library")}')
            news.append({'path': p, 'raw': d.get('raw') or tag.split('｜', 1)[-1], 'nearest_parent': d.get('nearest_parent'), 'relation': d.get('relation'), 'library': d.get('library')})
    # 每工序字段预算（顶层键数）
    for sec in ('p0', 'p2a', 'p2b', 'p3'):
        n = len(r[sec])
        if n > BUDGET: warn.append(f'{sec} 字段 {n} > {BUDGET}')
    # 片段被引用率
    used = set()
    for sec in ('p2a', 'p2b'):
        for p, d in walk(r[sec]):
            for k in ('frags', 'frag', 'quote'):
                if k in d: used |= set(d[k] if isinstance(d[k], list) else [d[k]])
    unused = sorted(frag_ids - used)
    locs = [f['locator'] for f in r['p1']['fragments']]
    stats = {'source_id': sid, 'fragments': len(frag_ids), 'frag_types': dict(collections.Counter(f['type'] for f in r['p1']['fragments'])),
             'frag_unused': unused, 'official_locator': sum('#snap-' not in l for l in locs), 'snapshot_locator': sum('#snap-' in l for l in locs),
             'ctq_effects': len(effs), 'ctq_roles': dict(collections.Counter(e.get('role') for e in effs)),
             'ctq_with_magnitude': sum(not is_state(e.get('magnitude')) for e in effs),
             'ctq_with_baseline': sum(not is_state(e.get('baseline')) for e in effs),
             'ctq_with_condition': sum(not is_state(e.get('condition')) for e in effs),
             'edges': len(edges), 'states': dict(st), 'new': news,
             'stage_fields': {s: len(r[s]) for s in ('p0', 'p1', 'p2a', 'p2b', 'p3')}}
    return err, warn, stats

if __name__ == '__main__':
    import os, glob
    a = sys.argv[1]
    if os.path.isdir(a): recs = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(a, '*.json')))]
    elif a.endswith('.json'):
        x = json.load(open(a)); recs = x if isinstance(x, list) else [x]
    else: recs = runpy.run_path(a)['REC']
    out, ok = [], True
    for r in recs:
        e, w, s = check(r)
        ok &= not e
        print(f"{s['source_id']}: 错误 {len(e)}  提醒 {len(w)}  片段 {s['fragments']}  CTQ {s['ctq_effects']}  NEW {len(s['new'])}  状态 {s['states']}")
        for x in e + w: print('   -', x)
        out.append({'errors': e, 'warnings': w, **s})
    if len(sys.argv) > 2:
        json.dump(out, open(sys.argv[2], 'w'), ensure_ascii=False, indent=1)
    sys.exit(0 if ok else 1)
