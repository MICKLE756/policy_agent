"""MI08 v16 deterministic policy layer: T1 sellability matrix, T2 calendar & change log, T3 diffusion, exposure.
Pure functions over frozen inputs; no network, no judgment. Same inputs -> same outputs."""
import re, datetime as dt
from collections import Counter, defaultdict

RANK = {'可售': 0, '有条件': 1, '未定': 2, '禁止': 3}
STATES = None

def _active(eff, day):
    return eff == 'current' or (eff is not None and eff <= day)

def _arch_val(arch, key):
    """读原型属性；market_access/fda_status 互为别名时归一到通用准入状态。"""
    if key in ('market_access', 'fda_status'):
        return access_of(arch)
    return arch.get(key)

def _match(arch, cond, logic='all'):
    if not cond: return False
    def hit(k, v):
        vals = [_ACCESS_ALIASES.get(x, x) for x in v] if k in ('market_access', 'fda_status') else v
        return _arch_val(arch, k) in vals
    hits = [hit(k, v) for k, v in cond.items()]
    return any(hits) if logic == 'either' else all(hits)

_ACCESS_ALIASES = {'mgo': 'authorized', 'pending_priority': 'notified', 'none': 'none'}

def access_of(arch):
    """原型的通用准入状态：market_access 优先，fda_status（US 别名）映射补齐。"""
    acc = arch.get('market_access')
    if acc: return acc
    return _ACCESS_ALIASES.get(arch.get('fda_status'), arch.get('fda_status'))

def eval_state(arch, constraints, st, day, action='retail'):
    """Return (status, [(constraint_id, status, label)]) for one jurisdiction on one day."""
    out = []
    for c in constraints:
        if c['jurisdiction'] != st or c['kind'] == 'note' or action not in c.get('actions', []): continue
        if not _active(c.get('effective_from'), day): continue
        if c.get('unless') and _match(arch, c['unless']): continue
        k = c['kind']
        if k == 'gate':
            allow = c.get('allow_access') or [_ACCESS_ALIASES.get(x, x) for x in c.get('allow_fda', [])]
            s = '有条件' if access_of(arch) in allow else '禁止'
            out.append((c['id'], s, c['condition_label'] if s == '有条件' else '不具备名录资格'))
        elif k == 'condition':
            if _match(arch, c['when']): out.append((c['id'], '有条件', c['condition_label']))
        elif k == 'prohibit':
            amb = c.get('ambiguous_if') and any(arch.get(a) in v for a, v in c['ambiguous_if'].items())
            if amb: out.append((c['id'], '未定', '属性待核，无法判定'))
            elif _match(arch, c['when'], c.get('logic', 'all')): out.append((c['id'], '禁止', c.get('note', '')))
    status = max([s for _, s, _ in out], key=RANK.get, default='可售')
    return status, out

def sellability(inp):
    C, P, arcs, days = inp['constraints'], inp['population'], inp['archetypes'], inp['checkpoints']
    tot = sum(P.values()); cen = inp.get('central') or inp.get('federal') or {}
    res = {'days': days, 'rows': [], 'total_pop': tot}
    mfg_j = inp.get('mfg_jurisdiction') or next((c['jurisdiction'] for c in C if 'manufacture' in c.get('actions', [])), None)
    for a in arcs:
        cen_state = cen.get(access_of(a)) or cen.get(a.get('fda_status')) or ['未定', '该国无中央准入层']
        row = {'id': a['id'], 'label': a['label'], 'federal': cen_state, 'by_day': {}}
        for d in days:
            cells = {st: eval_state(a, C, st, d) for st in P}
            share = Counter()
            for st, (s, _) in cells.items(): share[s] += P[st] / tot
            mfg = eval_state(a, C, mfg_j, d, 'manufacture')[0] if mfg_j else '未定'
            row['by_day'][d] = {'cells': {st: {'s': s, 'why': w} for st, (s, w) in cells.items()},
                                'pop_share': {k: round(v * 100, 1) for k, v in share.items()},
                                'ca_mfg_import': mfg}
        res['rows'].append(row)
    return res

DATE = re.compile(r'(20\d\d-\d\d-\d\d)')
def calendar(inp, snapshot, inventory, today, horizon_days=800, lookback_days=90):
    t0 = dt.date.fromisoformat(today); hi = (t0 + dt.timedelta(days=horizon_days)).isoformat(); lo = (t0 - dt.timedelta(days=lookback_days)).isoformat()
    fut, past = {}, {}
    def put(bucket, d, pid, what, nature, src):
        key = (d, pid, what[:40]); bucket.setdefault(key, {'date': d, 'policy': pid, 'what': what, 'nature': nature, 'source': src})
    names = {p['policy_id']: p['name'] for p in snapshot['policies']}
    names.update({r['政策ID']: r['名称'] for r in inventory['政策目录']})
    for r in inventory['政策目录']:
        for m in re.finditer(r'date：(20\d\d-\d\d-\d\d)\s*event：([^\n；]+)', r.get('关键日期', '')):
            d, ev = m.group(1), m.group(2).strip()
            if today < d <= hi: put(fut, d, r['政策ID'], ev, '目录记录', '国家目录 v1.1')
            elif lo <= d <= today: put(past, d, r['政策ID'], ev, '目录记录', '国家目录 v1.1')
    for p in snapshot['policies']:
        for e in p['events']:
            d = (DATE.search(e['date'] or '') or [None])[0] if e['date'] else None
            if d and lo <= d <= today: put(past, d, p['policy_id'], e['title'], '已发生事件', '逐法档案')
            if d and today < d <= hi: put(fut, d, p['policy_id'], e['title'], '已排定', '逐法档案')
        for k in ('法律适用', '过渡/例外'):
            for d in DATE.findall(p['states'].get(k, '')):
                if today < d <= hi:
                    seg = [s for s in re.split('[；;]', p['states'][k]) if d in s]
                    put(fut, d, p['policy_id'], seg[0] if seg else p['states'][k], '法定适用日', '逐法档案六状态')
    for c in inp['constraints']:
        e = c.get('effective_from')
        if e and e != 'current' and today < e <= hi:
            put(fut, e, c['refs'].split('；')[0], f"{inp['names'].get(c['jurisdiction'], c['jurisdiction'])}：{c.get('condition_label') or c.get('note') or c['family']}（{'、'.join(c['actions'])}）", '约束生效', c['id'])
    for n in inp['research']['new_items']:
        if n.get('calendar') is False: continue
        eff, ena = n.get('effective') or '', n.get('enacted') or ''
        for d in DATE.findall(eff + ' ' + ena):
            if today < d <= hi: put(fut, d, n['id'], n['name'], '新增检索', '、'.join(n['sources']))
            elif lo <= d <= today: put(past, d, n['id'], n['name'] + '（' + ('生效' if d in eff else '成法') + '）', '新增检索', '、'.join(n['sources']))
    for d, what, src in inp.get('extra_dates', []):
        put(fut if d > today else past, d, 'NEW-TARIFF-2026', what, '新增检索', src)
    srt = lambda b: sorted(b.values(), key=lambda x: (x['date'], x['policy']))
    for x in list(fut.values()) + list(past.values()): x['name'] = names.get(x['policy'], x['policy'])
    return {'future': srt(fut), 'recent': srt(past), 'today': today, 'horizon': hi, 'lookback': lo}

def diffusion(inp, today, days):
    P, tot = inp['population'], sum(inp['population'].values()) or 1
    fam = inp['families']; out = {}
    year = int(str(today)[:4])
    def pop(code):
        return P.get(code, 0)
    def recent(enacted):
        text = str(enacted)
        return text.startswith(str(year)) or text.startswith(str(year - 1))
    d = fam['directory']
    rows = [{'state': r[0], 'enacted': r[1], 'gate_from': r[2], 'eligibility': r[3], 'status': r[4], 'certainty': r[5], 'refs': r[6], 'note': r[7]} for r in d]
    def cov(day):
        return round(sum(pop(r['state']) for r in rows if r['status'] in ('in_effect', 'scheduled') and r['gate_from'] and _active(r['gate_from'], day)) / tot * 100, 1)
    yrs = Counter(re.match(r'\d{4}', str(r['enacted'])).group(0) for r in rows if re.match(r'\d{4}', str(r['enacted'])) and r['status'] != 'candidate')
    out['directory'] = {'rows': rows, 'coverage': {dd: cov(dd) for dd in days}, 'by_year': dict(sorted(yrs.items())),
                        'n_effective_or_scheduled': sum(r['status'] in ('in_effect', 'scheduled') for r in rows),
                        'n_candidates': sum(r['status'] == 'candidate' for r in rows), 'last12': sum(recent(r['enacted']) for r in rows if r['status'] != 'candidate')}
    out['flavor'] = {'rows': [{'state': r[0], 'enacted': r[1], 'from': r[2], 'flavors': r[3], 'mgo_exempt': r[4], 'certainty': r[5], 'refs': r[6], 'note': r[7]} for r in fam['flavor']],
                     'coverage': round(sum(pop(r[0]) for r in fam['flavor']) / tot * 100, 1)}
    out['disposable'] = {'rows': [{'state': r[0], 'enacted': r[1], 'dates': r[2], 'logic': r[3], 'mgo_exempt': r[4], 'certainty': r[5], 'refs': r[6]} for r in fam['disposable']],
                         'coverage': round(sum(pop(r[0]) for r in fam['disposable']) / tot * 100, 1)}
    out['origin'] = {'rows': [{'state': r[0], 'enacted': r[1], 'from': r[2], 'certainty': r[3], 'refs': r[4]} for r in fam['origin']],
                     'coverage': round(sum(pop(r[0]) for r in fam['origin']) / tot * 100, 1)}
    return out

def exposure(sell, arcs, mi04_struct, day):
    """Exposure = national structure share (MI04, W/A within mapped) x share of population where the jurisdiction layer prohibits (uniform per-capita assumption)."""
    out = []
    for a, row in zip(arcs, sell['rows']):
        mk = a.get('mi04_structure') or a.get('structure'); sh = mi04_struct.get(mk, {})
        ban = row['by_day'][day]['pop_share'].get('禁止', 0)
        out.append({'id': a['id'], 'label': a['label'], 'structure': mk, 'st_share': sh.get('st'), 'fm_share': sh.get('fm'), 'fm_prior': sh.get('fm_prior'),
                    'ban_pop': ban, 'st_exposed': round(sh['st'] * ban / 100, 1) if sh.get('st') is not None else None,
                    'fm_exposed': round(sh['fm'] * ban / 100, 1) if sh.get('fm') is not None else None})
    return out
