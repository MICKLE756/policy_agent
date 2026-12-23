"""MI08 v17 法规层：法规族 × 环节地图、单法影响（X2）、共享状态文件 policy_state.json。
纯函数，读 spec/law_families.yaml 与运行数据；单法影响只开该族约束，用 policy_layer.eval_state 计算。"""
import json, os, datetime as dt, collections
import yaml
import policy_layer as PL

LEVEL = {'statute': '法律', 'codified_statute': '法律（法典）', 'statutory_amendment': '法律修正', 'amendment_statute': '法律修正', 'final_rule': '联邦规则',
         'final_regulation': '州规则', 'codified_regulation': '联邦规则', 'proposed_rule': '拟议规则', 'final_guidance': '指南', 'draft_guidance': '指南草案',
         'judicial_opinion': '判决', 'import_alert': '进口警示', 'administrative_adjudication': '行政裁决', 'emergency_rule': '紧急规则',
         'local_regulation': '地方规则', 'unresolved_instrument': '候选（法源未核）'}

LIFE = ['拟议／草案', '已成法／定稿', '已生效', '实施准备', '执行中']
import re
def lifecycle(pid, level, status, six, cons, today):
    """立法与实施环节：主阶段（0—4）＋并行标记。依据：法规层级、目录当前状态、六状态（深研 24 部）、约束生效日。"""
    t = ' '.join([status or ''] + list((six or {}).values()))
    flags, nxt = [], None
    fut = sorted({c['effective_from'] for c in cons if c.get('effective_from') not in (None, 'current') and c['effective_from'] > today})
    dates = sorted(d for d in re.findall(r'20\d\d-\d\d-\d\d', t) if d > today)
    if fut or dates: nxt = (fut or dates)[0]
    if level in ('拟议规则', '指南草案'): st = 0
    elif level.startswith('候选'): st = 1; flags.append('法源待核')
    elif re.search(r'推迟|延期|未公布|尚未发布', t) and not re.search(r'进入执行|开始执行', t): st = 1; flags.append('推迟')
    elif level == '判决': st = 2
    elif re.search(r'执行|现行|已生效|实施|运行|上线', t): st = 4
    elif re.search(r'签署|成法|通过|最终', t): st = 1
    else: st = 2
    if st >= 2 and nxt and (fut or re.search(r'分期|未来阶段|施行', t)): flags.append(f'部分条款 {nxt} 起生效')
    if st == 1 and nxt: flags.append(f'{nxt} 起生效')
    six_j = (six or {}).get('司法限制', '')
    if re.search(r'诉讼|挑战|上诉|起诉|初步禁令', status or '') or (six_j and not re.match(r'^(无|未见|暂无)', six_j)): flags.append('诉讼／司法审查')
    if re.search(r'改革|替代规则|调整框架|重审|修法链|后续修法', t): flags.append('修订中或须合读后续修法')
    if re.search(r'待核|未核|待终核|另核', status or ''): flags.append('部分信息待核')
    return dict(stage=st, label=LIFE[st], flags=list(dict.fromkeys(flags)), next=nxt, six=six or None)

def _jurisdiction(member_id, country):
    parts = str(member_id).split('-')
    if country in ('', 'US') and len(parts) >= 2 and len(parts[1]) == 2 and parts[1].isalpha():
        return parts[1]
    return country or '未标辖区'


def build(R, inventory, spec_dir, research=None, snapshot=None):
    spec = yaml.safe_load(open(f'{spec_dir}/law_families.yaml', encoding='utf-8'))
    cat = {p['政策ID']: p for p in inventory['政策目录']}
    new = {x.get('id'): x for x in (research or {}).get('new_items', []) if isinstance(x, dict)}
    C = R['constraints']; cons = C['constraints']; P = C['population']; tot = sum(P.values())
    country = (C.get('scope') or {}).get('country') or ''
    arcs = R['archetypes']['archetypes']; days = R['sellability']['days']; today, last = days[0], days[-1]
    rec = R.get('recursion') or {}
    six = {p['policy_id']: (p.get('states') if isinstance(p.get('states'), dict) and 'states' not in p.get('states', {}) else (p.get('states') or {}).get('states')) for p in (snapshot or {}).get('policies', [])}
    fams = []
    for f in spec['families']:
        mem = []
        for m in f['members']:
            p = cat.get(m['id']); n = new.get(m['id'], {})
            mem.append(dict(id=m['id'], name=(p or {}).get('名称') or n.get('title') or n.get('name') or m['id'], level=LEVEL.get((p or {}).get('类型'), '新增检索项'),
                            jurisdiction=(p or {}).get('辖区') or _jurisdiction(m['id'], country), status=(p or {}).get('当前状态') or n.get('status', '本轮新增检索'), stages=m['stages'], phase=m.get('phase', '未标'), litigation=bool(m.get('litigation')),
                            dates=sorted({c['effective_from'] for c in cons if m['id'] in (c.get('refs') or '') and c.get('effective_from') not in (None, 'current')})))
        fc = [c for c in cons if c['family'] in f.get('constraint_families', [])]
        for x in mem:   # 六状态（深研法规）与补充标记；进程阶段以 spec 的 phase 为准
            lc = lifecycle(x['id'], x['level'], x['status'], six.get(x['id']) or next((mm.get('six') for mm in f['members'] if mm['id'] == x['id']), None), [c for c in fc if x['id'] in (c.get('refs') or '')], today)
            x['six'] = lc['six']; x['flags'] = [g for g in lc['flags'] if g.startswith('修订') or (g.startswith('部分') and x.get('phase') == '执行中')]
        fut = sorted({c['effective_from'] for c in fc if c.get('effective_from') not in (None, 'current') and c['effective_from'] > today})
        prim = sorted({m['stages'][0] for m in f['members']}); allst = sorted({s for m in f['members'] for s in m['stages']})
        imp = single_impact(f, fc, arcs, P, tot, today, last, C) if fc else None
        fed = None
        if f.get('federal'):
            cen = C.get('central') or C.get('federal') or {}
            fed = [dict(id=a['id'], label=a['label'], status=(cen.get(PL.access_of(a)) or cen.get(a.get('fda_status')) or ['未定'])[0]) for a in arcs]
        enf = rec.get('enforcement') if f['id'] == 'F04' else None
        exp = rec.get('exposure') if f['id'] == 'F04' else None
        import collections as _co
        fams.append(dict(phases=dict(_co.Counter(m['phase'] for m in mem)), litigation=[m['id'] for m in mem if m['litigation']], id=f['id'], name=f['name'], summary=f['summary'], federal=bool(f.get('federal')), members=mem, n_members=len(mem),
                         stages_primary=prim, stages=allst, constraints=[c['id'] for c in fc], next_dates=fut[:4], single_impact=imp, federal_status=fed,
                         enforcement=enf, exposure=exp))
    grid = {f['id']: {s: ('p' if s in f['stages_primary'] else 's' if s in f['stages'] else '') for s in range(1, 9)} for f in fams}
    return dict(schema='law/1.0', stages={int(k): v for k, v in spec['stages'].items()}, families=fams, grid=grid)

def single_impact(f, fc, arcs, P, tot, today, last, C):
    out = []
    for a in arcs:
        row = dict(id=a['id'])
        for tag, d in (('now', today), ('last', last)):
            ban = [st for st in P if PL.eval_state(a, fc, st, d)[0] == '禁止']
            cond = [st for st in P if PL.eval_state(a, fc, st, d)[0] == '有条件']
            lock = [st for st in P if st not in ban and any(PL.eval_state(a, fc, st, d, x)[0] == '禁止' for x in ('manufacture', 'import'))]
            row[tag] = dict(ban_states=len(ban), ban_pop=round(sum(P[s] for s in ban) / tot * 100, 1), cond_states=len(cond), lock_states=len(lock), states=sorted(ban))
        out.append(row)
    return dict(days=[today, last], rows=out, note='只开本族约束；与其他族叠加时有重叠，合计不等于各族之和')

def policy_state(R, law, version):
    """共享状态文件：其他专家的引擎只读这个文件。"""
    sell = R['sellability']; rec = R.get('recursion') or {}
    dirc = [c for c in R['constraints']['constraints'] if c['family'] == 'directory']
    def ndir(d): return sorted(c['jurisdiction'] for c in dirc if PL._active(c.get('effective_from'), d))
    return dict(schema='policy_state/1.0', owner='MI08', version=version, as_of=R['snapshot']['as_of'], run_today=R['today'], increment_to=rec.get('updated'),
                stages=law['stages'],
                families=[{k: f[k] for k in ('id', 'name', 'summary', 'stages_primary', 'stages', 'constraints', 'next_dates', 'n_members')} | dict(members=[{k: m[k] for k in ('id', 'name', 'level', 'jurisdiction', 'status', 'stages', 'phase', 'litigation', 'dates')} for m in f['members']], phases=f['phases'], single_impact=f['single_impact'], federal_status=f['federal_status']) for f in law['families']],
                constraints=R['constraints']['constraints'], federal=(R['constraints'].get('central') or R['constraints'].get('federal') or {}),
                sellability=dict(days=sell['days'], rows=[dict(id=r['id'], label=r['label'], federal=r['federal'][0], by_day={d: dict(pop_share=v['pop_share'], cells={st: c['s'] for st, c in v['cells'].items()}) for d, v in r['by_day'].items()}) for r in sell['rows']]),
                directory_in_effect={d: ndir(d) for d in sell['days']},
                enforcement=rec.get('enforcement'), exposure_tracked=rec.get('exposure'),
                trends=[dict(id=t['id'], title=t['title'], windows=[dict(window=w['window'], judgment=w['judgment'], likelihood=w.get('likelihood')) for w in t.get('windows', [])]) for t in R['forecasts'].get('themes', [])],
                predictions=rec.get('predictions', []),
                rules=['规则判断由 MI08 单写；引用时写明 version 与 as_of', '可售为州层判断，联邦状态见 federal 字段', '执行强度只代表跟踪渠道（不含专营店）'])
