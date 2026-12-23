"""MI08 v16 checks: structure, traceability, forecast format (outlook-v3), coverage escalation, and regression cases R01-R07.
Checks prove format and traceability only; they do not prove legal interpretation."""
import re

def _q(out, id_, ok, msg): out.append({'id': id_, 'ok': bool(ok), 'msg': msg})

def validate_run(run, snap, inv, onto):
    out = []
    pids = {p['policy_id'] for p in snap['policies']} | {r['政策ID'] for r in inv['政策目录']}
    new_ids = {n['id'] for n in run['research']['new_items']}; rsrc = set(run['research']['sources'])
    cons = run['constraints']['constraints']; cids = {c['id'] for c in cons}
    # --- traceability ---
    def ref_ok(ref):
        toks = [t.strip() for t in re.split('[；;]', ref) if t.strip()]
        return toks and all(t in pids or t in new_ids or t in rsrc for t in toks)
    bad = [c['id'] for c in cons if not ref_ok(c['refs'])]
    _q(out, 'T-REF', not bad, '每条约束都能回溯到政策 ID、新增检索项或来源' + (f'；失败：{bad}' if bad else ''))
    vals = onto['attributes']
    _ACC = ('market_access', 'fda_status')  # 准入状态两键互为别名：有一个合法即可
    def acc_ok(a):
        present = [a.get(k) for k in _ACC if a.get(k)]
        if not present: return False
        return any(a.get(k) in vals[k]['values'] for k in _ACC if a.get(k))
    # 校验「填了就必须合法」，不强制每国原型都填全部属性（fill_origin 等仅个别国家用）
    badattr = [(a['id'], k) for a in run['archetypes']['archetypes'] for k in vals
               if (k in _ACC and not acc_ok(a)) or (k not in _ACC and a.get(k) is not None and a.get(k) not in vals[k]['values'])]
    _q(out, 'T-ONTO', not badattr, '原型产品的属性取值都在共享本体内（准入状态 market_access/fda_status 二选一必填；其余按国适用填写）' + (f'；失败：{badattr}' if badattr else ''))
    badw = [(c['id'], k) for c in cons for cond in ('when', 'unless', 'ambiguous_if') if c.get(cond) for k, v in c[cond].items() if k not in vals or any(x not in vals[k]['values'] for x in (v if isinstance(v, list) else [v]))]
    _q(out, 'T-COND', not badw, '约束条件只使用本体属性与取值' + (f'；失败：{badw}' if badw else ''))
    cells = [w for r in run['sellability']['rows'] for d in r['by_day'].values() for c in d['cells'].values() for w in c['why']]
    _q(out, 'T-CELL', all(w[0] in cids for w in cells), '可售矩阵每个非“可售”格都指向约束 ID')
    # --- forecasts outlook-v3 ---
    need = ('judgment', 'likelihood', 'earliest', 'conditions', 'reverse', 'falsifier', 'check_by')
    miss, dup, nobiz = [], [], []
    for t in run['forecasts']['themes']:
        if not t.get('business'): nobiz.append(t['id'])
        ws = t['windows']
        for w in ws:
            for f in need:
                if not w.get(f): miss.append((t['id'], w['window'][:2], f))
            if w.get('check_by') and not re.fullmatch(r'20\d\d-\d\d-\d\d', w['check_by']): miss.append((t['id'], 'check_by 格式'))
            if any(re.search(r'\d+\s*%', str(v)) for v in w.get('likelihood', {}).values()): miss.append((t['id'], '可能性用了数字概率'))
        if len(ws) == 2:
            for f in ('conditions', 'reverse', 'falsifier', 'judgment'):
                if ws[0].get(f) == ws[1].get(f): dup.append((t['id'], f))
        bids = [b for b in t['basis'] if b not in pids and b not in new_ids and b not in rsrc and b not in cids]
        if bids: miss.append((t['id'], '依据不可回溯', bids))
    _q(out, 'F-FIELDS', not miss, '趋势每个窗口有判断、可能性档位（非数字概率）、最早时间、成立条件、反向情景、证伪条件与检查日' + (f'；失败：{miss}' if miss else ''))
    _q(out, 'F-DUP', not dup, '两个窗口的判断、条件、反向情景与证伪条件不得逐字相同（R05）' + (f'；失败：{dup}' if dup else ''))
    _q(out, 'F-BIZ', not nobiz, '每个综合趋势有业务含义' + (f'；缺：{nobiz}' if nobiz else ''))
    # --- coverage escalation ---
    hi_ns = [r for r in inv['覆盖与缺口'] if r['状态'] == 'not_searched' and re.search('关税|HTS', r['业务环节'] + r['主题'])]
    resolved = any(n['family'] == 'tariff' for n in run['research']['new_items'])
    _q(out, 'C-ESC', (not hi_ns) or resolved, '高影响覆盖格（进口关税／HTS）不得停留在“未检索”且无处理（R04）')
    # --- thickness gates（2026-12-16，problems.md P3）：输入规模大但产物薄即失败——
    # 说明第 6 步证据采集被截流；小输入集（测试 fixture、法栈小的国家）不触发 ---
    pols = snap['policies']
    if len(pols) >= 5:
        bare = [p['policy_id'] for p in pols if len(p.get('clauses') or []) < 2]
        _q(out, 'Q-CLAUSES', not bare,
           '法规规模 ≥5 时每部政策至少 2 条 clauses（不足说明条款采集被截流）'
           + (f'；不足：{bare[:5]}' if bare else ''))
    if len(pols) >= 8:
        need_k = max(3, len(pols) // 2)
        active = [c for c in cons if c.get('kind') != 'note']
        _q(out, 'Q-CONS', len(active) >= need_k,
           f'法规规模 ≥8 时 kind≠note 的约束数 ≥ 法规数一半（{need_k}）；过薄说明世界模型建在过少的证据上'
           f'（当前 {len(active)} 条）')
    # --- regression ---（以下为美国历史 fixture 的回归，仅 US 运行加载；其他国家跳过）
    is_us = (run.get('constraints', {}).get('scope') or {}).get('country') in (None, 'US') and \
            any(p['policy_id'].startswith('US-') for p in snap['policies'])
    if is_us:
        ab = next(p for p in snap['policies'] if p['policy_id'] == 'US-CA-20252026-AB762')
        st = ab['states']['法律适用']
        _q(out, 'R01', '2027-01-01' in st and '2028-01-01' in st and '2029' not in st, 'AB 762 适用日为 2027-01-01（制造／进口）与 2028-01-01（销售），不得出现 2029')
        # Historical fixture expectations apply only to the dated replay where they were observed.
        frozen_october = run.get('today') == '2026-10-27'
        if frozen_october:
            ia = next(p for p in snap['policies'] if p['policy_id'] == 'US-IA-90GA-HF2677')
            dia = next(r for r in run['diffusion']['directory']['rows'] if r['state'] == 'IA')
            _q(out, 'R02', dia['status'] != 'in_effect' and '延迟' in ia['states']['实施准备'], '爱荷华目录不得记为“已执行”')
        pm = next(p for p in snap['policies'] if p['policy_id'] == 'US-FED-2021-86FR55300')
        _q(out, 'R03', '尚不是新最终规则' in pm['lead'] or '未构成替代规则' in str(inv['政策目录']), 'FDA 2026-09-28 改革公告不得写成新最终规则')
        _q(out, 'R06', run['diffusion']['directory']['n_effective_or_scheduled'] >= 10 and 'last12' in run['diffusion']['directory'], '名录法家族列出全部已知州并给出近 12 个月新增数')
        ds = {d['id']: d for d in run['implications']['design_space']}
        _q(out, 'R07', any('灌装' in d['allowed'] for d in ds.values() if 'TX' in d['jurisdictions']), '得州产地限制必须以“灌装／包装地”设计边界出现在 B-I')
        if frozen_october:
            a4 = next(r for r in run['sellability']['rows'] if r['id'] == 'A4'); a5 = next(r for r in run['sellability']['rows'] if r['id'] == 'A5')
            hit = lambda r: any(w[0] == 'C-DSP-CA-retail' for w in r['by_day']['2028-01-01']['cells']['CA']['why'])
            _q(out, 'R08', hit(a4) and not hit(a5),
               '加州 2028：烟弹含不可充电电池的双电池分体受限，烟弹电池可充电者不因 AB 762 受限（“either, or both”）')
            a1 = next(r for r in run['sellability']['rows'] if r['id'] == 'A1')
            _q(out, 'R09', a1['by_day']['2027-01-01']['cells']['HI']['s'] == '禁止', '夏威夷 2027-01-01 起未获 MGO 产品不可售')
    return out
