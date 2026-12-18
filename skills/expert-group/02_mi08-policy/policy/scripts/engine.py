#!/usr/bin/env python3
"""MI08 v16 engine: load frozen A snapshot + inventory + run inputs (constraints, archetypes, forecasts, implications, research)
-> run T1/T2/T3/exposure -> validate -> write run.json. Rendering is done by render.py.

usage: python engine.py --run RUN_DIR --snapshot v15_snapshot.json --inventory v15_inventory.json --needs v15_b.json [--mi04 mi04_run.json] [--today YYYY-MM-DD]"""
import argparse, json, os, sys, yaml, datetime as dt
if hasattr(sys.stdout, 'reconfigure'):  # GBK 终端可读（problems.md P23）
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, os.path.dirname(__file__))
import policy_layer as PL, validate as V, law_layer as LL
SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def load(p): return json.load(open(p, encoding='utf-8'))

def mi04_structure(path):
    """Read MI04 structure layer (W/A, recent 6 months) and map to ontology structure keys."""
    if not path or not os.path.exists(path): return {}, 'MI04 指标层不可用：暴露度只给受禁人口占比'
    s = load(path)['syn']['supply']['structure']['channels']
    onto = yaml.safe_load(open(f'{SKILL}/references/shared/product-ontology.yaml', encoding='utf-8'))
    out = {}
    for key, v in onto['attributes']['structure']['values'].items():
        lab = v['mi04']; st = s['st']['rows'].get(lab, {}); fm = s.get('fm', {}).get('rows', {}).get(lab, {})
        out[key] = {'label': lab, 'st': st.get('recent_A'), 'st_prior': st.get('prior_A'), 'fm': fm.get('recent_A'), 'fm_prior': fm.get('prior_A')}
    meta = f"MI04 一次性品类运行；批发截至 {s['st']['months'][-1]}，门店截至 {s.get('fm', {}).get('months', ['?'])[-1]}；W/A 口径（已映射子样本内份额，近 6 个月均值）"
    return out, meta

def main():
    ap = argparse.ArgumentParser()
    for a in ('run', 'snapshot', 'inventory', 'needs'): ap.add_argument('--' + a, required=True)
    ap.add_argument('--mi04'); ap.add_argument('--today', default=dt.date.today().isoformat())
    a = ap.parse_args(); R = a.run
    snap, inv, needs = load(a.snapshot), load(a.inventory), load(a.needs)
    cons, arcs, fc, imp, res = (load(f'{R}/{n}.json') for n in ('constraints', 'archetypes', 'forecasts', 'implications', 'research'))
    onto = yaml.safe_load(open(f'{SKILL}/references/shared/product-ontology.yaml', encoding='utf-8'))
    # 中央/超国家准入层统一为 central；US 历史数据用 federal，原样保留向后兼容
    if 'central' not in cons and 'federal' in cons: cons['central'] = cons['federal']
    country = (cons.get('scope') or {}).get('country') or (arcs.get('scope') or {}).get('country') or ''
    if country == 'US' or not country:  # MI04 结构映射是 US 渠道口径，其他国家跳过
        for x in arcs['archetypes']: x['mi04_structure'] = 'dual_battery_pod' if x['structure'] == 'dual_battery_pod' else ('host_powered_pod' if x['structure'] in ('host_powered_pod', 'closed_pod_system') else x['structure'])
    inp = {**cons, 'archetypes': arcs['archetypes'], 'checkpoints': arcs['checkpoints'], 'research': res}
    # 国家特定的固定日期（如 US 关税节点）放 research.json 的 new_items 或 extra_dates，不写死在引擎里
    if cons.get('extra_dates'): inp['extra_dates'] = cons['extra_dates']
    sell = PL.sellability(inp)
    cal = PL.calendar(inp, snap, inv, a.today)
    dif = PL.diffusion(inp, a.today, arcs['checkpoints'])
    m4, m4meta = mi04_structure(a.mi04)
    exp = PL.exposure(sell, arcs['archetypes'], {k: v for k, v in m4.items()}, arcs['checkpoints'][-1])
    run = {'schema': 'mi08-run/16.0', 'today': a.today, 'snapshot': {'from': snap['source_report'], 'as_of': snap['as_of'], 'policies': len(snap['policies']),
           'clauses': sum(len(p['clauses']) for p in snap['policies']), 'events': sum(len(p['events']) for p in snap['policies']), 'forecast_units': sum(len(p['forecasts']) for p in snap['policies'])},
           'inventory': {'policies': len(inv['政策目录']), 'coverage_cells': len(inv['覆盖与缺口'])},
           'sellability': sell, 'calendar': cal, 'diffusion': dif, 'exposure': exp, 'mi04': {'structure': m4, 'meta': m4meta},
           'forecasts': fc, 'implications': imp, 'research': res, 'constraints': cons, 'archetypes': arcs, 'b3': load(f'{R}/b3_run.json') if os.path.exists(f'{R}/b3_run.json') else None}
    rp = f'{R}/acquired/recursion.yaml'   # 递归轮回写（小脑）：近期事件、执行强度、真实州级暴露度、社媒政策信号、冻结预测
    run['recursion'] = yaml.safe_load(open(rp, encoding='utf-8')) if os.path.exists(rp) else None
    run['qa'] = V.validate_run(run, snap, inv, onto)
    # B-III checks: 2.2 contract (product_needs.py) + v3 additions (needs_v3.py), both from the B skill
    bdir = os.path.join(os.path.dirname(SKILL), 'product-implications', 'scripts'); sys.path.insert(0, bdir)
    if run['b3'] is None:
        run['qa'].append({'id': 'B3-RUN', 'ok': False, 'msg': 'B-III 未在本轮运行（缺 b3_run.json）：不得沿用上一轮需求'})
    else:
        import product_needs, needs_v3
        e22 = product_needs.validate(run['b3']); e3 = needs_v3.validate_v3(run['b3'], cons)
        run['qa'].append({'id': 'B3-22', 'ok': not e22, 'msg': 'B-III 需求符合 2.2 合同（政策增量、具体问题链、覆盖去向）' + (f'；{e22[:5]}' if e22 else '')})
        run['qa'].append({'id': 'B3-V3', 'ok': not e3, 'msg': 'B-III 本轮触发扫描覆盖全部约束家族、矛盾引用有效、已有需求已复核（R11）' + (f'；{e3[:5]}' if e3 else '')})
        run['qa'].append({'id': 'B3-ASOF', 'ok': run['b3']['as_of'] == a.today, 'msg': 'B-III 运行日期与本轮一致（不得沿用旧需求报告）'})
    # v17 法规层：法规族 × 环节、单法影响（X2）、共享状态文件
    # law_families 按国供给：运行目录有 law_families.yaml 时优先于包内美国默认（method.md 1.3）
    spec_dir = R if os.path.exists(f'{R}/law_families.yaml') else f'{SKILL}/spec'
    run['law'] = LL.build(run, inv, spec_dir, res, snap)
    run['law_cards'] = load(f'{R}/law_cards.json') if os.path.exists(f'{R}/law_cards.json') else None
    if run['law_cards']:
        cc = run['law_cards']['cards']
        bad7 = [(k, x.get('actor')) for k, c in cc.items() for x in (c.get('c7') or []) if not (x.get('actor') and x.get('date') and x.get('source'))]
        run['qa'].append({'id': 'Q-STANCE', 'ok': not bad7, 'msg': '态度条目都有主体、日期、来源' + (f'；缺：{bad7[:3]}' if bad7 else '')})
        memids = {m['id'] for f in run['law']['families'] for m in f['members']}
        unlinked = [t['id'] for t in fc.get('themes', []) if not any(b in memids for b in t.get('basis', []))]
        run['qa'].append({'id': 'Q-TREND', 'ok': not unlinked, 'msg': '每个趋势主题至少依据一张法规卡' + (f'；未关联：{unlinked}' if unlinked else '')})
        full = [k for k, c in cc.items() if any(c.get(d) for d in ('c4', 'c5', 'c7', 'c8'))]
        rest = [f['id'] for f in run['law']['families'] if f['id'] not in full]
        run['qa'].append({'id': 'Q-CARD', 'ok': True, 'msg': f'法规卡有检索内容 {len(full)}/{len(run["law"]["families"])} 族；骨架（C4—C9 写“未检索”及下一步）：{"、".join(rest) or "无"}'})
    mem = [m['id'] for f in run['law']['families'] for m in f['members']]
    miss = sorted({p['政策ID'] for p in inv['政策目录']} - set(mem))
    run['qa'].append({'id': 'Q-STAGE', 'ok': not miss and all(m['stages'] for f in run['law']['families'] for m in f['members']), 'msg': '政策目录每部法规都归入法规族并有环节标签' + (f'；未归族：{miss[:5]}' if miss else '')})
    ver = f"{a.today}+{(run.get('recursion') or {}).get('updated', '')}"
    json.dump(LL.policy_state(run, run['law'], ver), open(f'{R}/policy_state.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(run, open(f'{R}/run.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    bad = [q for q in run['qa'] if not q['ok']]
    print(f"run.json written; checks {len(run['qa']) - len(bad)}/{len(run['qa'])} passed")
    for q in bad: print('  FAIL', q['id'], q['msg'])
    return 1 if bad else 0

if __name__ == '__main__': sys.exit(main())
