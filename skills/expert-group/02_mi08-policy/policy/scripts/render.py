#!/usr/bin/env python3
"""Render the MI08 v16 report from run.json + frozen snapshot. Order (report contract v16):
0 要点 → 1 变化与日历 → 2 可售矩阵 → 3 趋势 → 4 扩散 → 5 暴露度 → 6 产品含义 → 7 逐法档案（折叠）→ 8 覆盖、缺口、来源与校验
usage: python render.py --run RUN_DIR --snapshot v15_snapshot.json --out report.html"""
import argparse, json, os, re, html
from collections import Counter, defaultdict
H = html.escape
SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ST_CLS = {'可售': 'ok', '有条件': 'cond', '未定': 'unk', '禁止': 'ban'}
GROUPS = [('CA', ['CA']), ('HI', ['HI']), ('TX', ['TX']), ('NY', ['NY']), ('口味禁令州 MA／NJ／RI／UT', ['MA', 'NJ', 'RI', 'UT'])]

def table(h, rows, cls=''):
    return f'<div class="table-wrap"><table class="{cls}"><thead><tr>' + ''.join(f'<th>{x}</th>' for x in h) + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{c}</td>' for c in r) + '</tr>' for r in rows) + '</tbody></table></div>'
def mod(i, eb, t, lead, body): return f'<section class="module" id="s{i}"><div class="mnum">{i:02d} · {eb}</div><h2>{t}</h2>' + (f'<p class="lead">{lead}</p>' if lead else '') + body + '</section>'
def pill(s, extra=''): return f'<span class="st st-{ST_CLS[s]}"{extra}>{s}</span>'
def call(t, b, k='c-info'): return f'<div class="callout {k}"><b class="t">{t}</b>{b}</div>'

def stacked(rows, day, title):
    """Horizontal 100% stacked bars of state-layer population share by status (dataviz palette; text labels carry meaning)."""
    order = [('禁止', 'var(--c-ban)'), ('未定', 'var(--c-unk)'), ('有条件', 'var(--c-cond)'), ('可售', 'var(--c-ok)')]
    W, L, bh, gap = 1000, 330, 22, 10; h = 40 + len(rows) * (bh + gap)
    s = [f'<div class="viz chart"><div class="ctitle">{title}</div><svg viewBox="0 0 {W} {h}" role="img" aria-label="{H(title)}">']
    x0 = L
    for k, (lab, col) in enumerate(order):
        s.append(f'<rect x="{L + k * 150}" y="4" width="12" height="12" fill="{col}" rx="2"/><text x="{L + k * 150 + 18}" y="14" class="lg">{lab}</text>')
    for i, r in enumerate(rows):
        y = 30 + i * (bh + gap); ps = r['by_day'][day]['pop_share']; x = L
        s.append(f'<text x="{L - 8}" y="{y + 15}" text-anchor="end" class="yl">{H(r["id"] + " " + "｜".join(r["label"].split("｜")[:3])[:24])}</text>')
        for lab, col in order:
            v = ps.get(lab, 0)
            if v <= 0: continue
            w = (W - L - 10) * v / 100
            s.append(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{bh}" fill="{col}"><title>{lab} {v}%</title></rect>')
            if w > 38: s.append(f'<text x="{x + w / 2:.1f}" y="{y + 15}" text-anchor="middle" class="bl">{v:.0f}%</text>')
            x += w
    s.append('</svg></div>')
    return ''.join(s)

NEED_ST = {'supported_in_scope': '范围内有证据', 'hypothesis': '条件性假设', 'public_goal': '公共目标', 'closed': '已关闭'}
GAP_ST = {'observed': '缺口已观察', 'conditional': '缺口有条件', 'unknown': '缺口待证', 'covered': '已覆盖'}
ROUTE = {'rule_direct': '规则直接改变', 'response_mediated': '经企业应对路线', 'prospective': '已成法、待适用'}
CONTRIB = {'creates': '新增', 'amplifies': '放大', 'removes_solution': '移除原满足方式', 'transfers_cost': '转移代价', 'changes_access': '改变可得性'}

def b3_html(R):
    b = R['b3']; v3 = b['v3']; sc = v3['n1_scan']
    o = '<h3>B-III 消费者需求与矛盾</h3>'
    o += f'<p>方法：按约束记录逐个工具家族触发 N0—N5（范围 → 扫描 → 任务与竞争解释 → 区分性取证 → 需求表述 → 已有满足）。证据：用户原声 {sc["n_total"]} 条（换弹一次性 {sc["n_pod"]} 条，按型号推断美国 {sc["pod_market"].get("US", 0)}、英国 {sc["pod_market"].get("UK", 0)}）、英国禁售一年期调查（类比）、MI04 结构层。标签占比只代表样本内分布，不代表市场发生率。</p>'
    o += '<h4>触发扫描</h4>' + table(['工具家族', '约束', '扫描的任务阶段', '证据', '结果'], [[H(x['family']), H('、'.join(x['constraints']) or '—'), H(x['stages']), H(x['evidence']), H(x['result'])] for x in v3['trigger_sweep']])
    o += '<h4>需求一览</h4>' + table(['ID', '需求', '优先级', '政策作用', '证据／缺口'], [[f'<a href="#{n["id"]}"><b>{n["id"]}</b></a>', H(n['need_statement']), H(n['priority']), H(CONTRIB.get(n['policy_contribution'], n['policy_contribution'])) + '<br><span class="foot">' + H(ROUTE.get(n.get('policy_delta', {}).get('route', ''), '')) + '</span>', H(NEED_ST[n['need_status']]) + '；' + H(GAP_ST[n['gap_status']])] for n in b['needs']])
    for n in b['needs']:
        pd = n.get('policy_delta', {}); m = n.get('product_mismatch', {})
        facts = ''.join(f'<li>{H(f["text"])} <span class="foot">（{H(f["locator"])}；{H(f.get("evidence_kind", ""))}）</span></li>' for f in n['facts'])
        rivals = '；'.join(f'{H(r["explanation"])}（若成立：{H(r["prediction"])}）' for r in n['trace']['rivals'])
        exist = '；'.join(f'{H(s["name"])}：{H(s["effect"])}' for s in n['existing_solutions'])
        cls = 'ok' if n['priority'] == '优先验证' else 'cond'
        o += f'<details class="doc need" id="{n["id"]}"><summary><b>{n["id"]}</b> {H(n["title"])} <span class="st st-{cls}">{H(n["priority"])}</span></summary><div class="mdbody"><p class="lead">{H(n["need_statement"])}</p>'
        o += table(['', ''], [['政策改变', H(pd.get('trigger', '')) + ' → ' + H(pd.get('after', ''))], ['原满足方式', H(pd.get('before', ''))],
                              ['产品特点 → 任务受阻 → 后果', H(m.get('feature_or_constraint', '')) + ' → ' + H(m.get('task', '')) + '：' + H(m.get('barrier', '')) + ' → ' + H(m.get('consequence', ''))],
                              ['没有该政策时', H(pd.get('counterfactual', ''))], ['竞争解释', rivals], ['现有满足', exist], ['剩余缺口', H(n['remaining_gap'])],
                              ['不可牺牲', H(n['cost_or_tradeoff'])], ['最小下一步', H(n['next_validation'])], ['关闭条件', H(n['stop_condition'])], ['证据边界', H(n['evidence_boundary'])]], 'kv')
        o += f'<h4>事实</h4><ul class="tight">{facts}</ul></div></details>'
    o += '<h4>政策—体验矛盾</h4><p>矛盾只说清要改善什么、会恶化什么、来自哪条约束，不给方案；法律边界类矛盾不能靠技术绕开，只记录被压抑的偏好。</p>'
    o += table(['ID', '矛盾', '类型', '改善', '恶化', '约束', '关联需求', '证据', '分离方向'],
               [[c['id'], H(c['title']), H(c['type']), H(c['improving']), H(c['worsening']), H('、'.join(c['constraints'])), H('、'.join(c['needs'])), H(c['evidence']), H(c['separation']) or '—（不可通过技术绕开）'] for c in v3['contradictions']])
    hrows = [[h['id'], H(h['title'])] for h in b['held_signals']]
    o += f'<details class="doc"><summary>待查与迁移（{len(hrows)} 条）</summary>' + table(['ID', '主题'], hrows) + '</details>'
    return o

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', required=True); ap.add_argument('--snapshot', required=True); ap.add_argument('--out', required=True)
    a = ap.parse_args()
    R = json.load(open(f'{a.run}/run.json', encoding='utf-8')); snap = json.load(open(a.snapshot, encoding='utf-8'))
    css = open(f'{SKILL}/assets/base.css', encoding='utf-8').read() + open(f'{SKILL}/assets/report16.css', encoding='utf-8').read()
    sell, cal, dif, exp, fc, imp, res = R['sellability'], R['calendar'], R['diffusion'], R['exposure'], R['forecasts'], R['implications'], R['research']
    names = R['constraints']['names']; pop = R['constraints']['population']; tot = sum(pop.values())
    days = sell['days']; last = days[-1]; now = days[0]
    rows = {r['id']: r for r in sell['rows']}
    pname = {p['policy_id']: p['name'] for p in snap['policies']}
    newname = {n['id']: n['name'] for n in res['new_items']}
    def pref(x):
        x = x.strip()
        if x in pname: return f'<a href="#{x}">{H(pname[x])}</a>'
        if x in newname: return f'<span title="{H(x)}">{H(newname[x])}</span>'
        if x in res['sources']: return f'<a href="{H(res["sources"][x]["url"])}">[{x}]</a>'
        return H(x)
    _dc = Counter(r['status'] for r in dif['directory']['rows']); DIRCNT = f"今天在执行 {_dc['in_effect']} 州、已排期 {_dc['scheduled']} 州（另：成法未执行 {_dc['enacted_not_in_effect']} 州、候选待核 {_dc['candidate']} 州）"
    dir_states = [r['state'] for r in dif['directory']['rows'] if r['status'] in ('in_effect', 'scheduled') and r['state'] != 'HI']
    S = []

    # ---------- 0 key points ----------
    def ban(aid, d): return rows[aid]['by_day'][d]['pop_share'].get('禁止', 0)
    def okc(aid, d): return round(rows[aid]['by_day'][d]['pop_share'].get('可售', 0) + rows[aid]['by_day'][d]['pop_share'].get('有条件', 0), 1)
    m4 = R['mi04']['structure']
    kp = [
     f'<b>一体整机一次性的州层可售空间在收缩。</b>它占全国已映射批发销量约 {m4["one_piece"]["st"]:.0f}%（门店 {m4["one_piece"]["fm"]:.0f}%）。已提交 PMTA 的水果味、中国灌装版本（A2），今天在占全国人口 {ban("A2", now)}% 的州被禁售，到 {last} 为 {ban("A2", last)}%；即使改成烟草味并在非中国灌装（A3），{last} 起也有 {ban("A3", last)}% 的人口所在州禁售（加州、夏威夷）。',
     f'<b>双电池分体在加州的去留取决于烟弹电池。</b>AB 762 的定义是“不可补液或含不可充电电池，任一即受限”。烟弹含不可充电小电池的版本（A4）{last} 起在加州禁售；烟弹电池可由底座充电的版本（A5）只需列入 UTL。这一结构在门店已映射销量中约占 {m4["dual_battery_pod"]["fm"]:.0f}%，且在上升。',
     f'<b>名录法已覆盖约 {dif["directory"]["coverage"][now]}% 人口，{days[2]} 前升到 {dif["directory"]["coverage"][days[2]]}%。</b>{DIRCNT}，2026 年新增 {dif["directory"]["last12"]} 个；夏威夷开了“只认 MGO”的先例，2027-01-01 生效。',
     '<b>一次性禁令扩散到第二个州。</b>夏威夷 Act 189 于 2027-01-01 生效，定义比加州窄（不可补液且电池不可充电才受限，MGO 豁免）——两种立法模板已经出现。',
     '<b>产地成为产品架构变量。</b>得州禁售在中国调配、灌装或包装的预灌产品；对华电子烟附加关税按二手来源约 37.5%（待核原文）。“硬件中国制造＋烟液非中国灌装”是同时应对两者的结构。',
     f'<b>一次性受限会把原一次性用户推向“主机＋烟弹”，新任务带来新需求。</b>用户原声里，换弹产品的“组装与维护困难”占样本 {R["b3"]["v3"]["n1_scan"]["l1_share"]["组装与维护困难"]["pod"]}%（一次性 {R["b3"]["v3"]["n1_scan"]["l1_share"]["组装与维护困难"]["disposable"]}%），并出现只买到烟弹无法使用、烟弹电量先于烟液用完、漏液损坏主机等问题；据此提炼出首购、电量匹配、装卸漏液、余量与合规替代口味五条需求（N15—N19）和七组政策—体验矛盾。',
     '<b>准入框架会重写，但两年内不会降低门槛。</b>FDA 2026-09-28 宣布启动替换现行 PMTA 框架的规则制定；判断为 2027 年内发布拟议规则可能性中高、2028 年前新规生效可能性低。']
    if R.get('recursion'):
        _rows = {x['state']: x for x in R['recursion']['enforcement']['rows']}
        kp.insert(3, '<b>名录写在纸上≠真正在查。</b>跟踪渠道里，目录法生效后非授权品牌金额份额：' + '、'.join(f"{k} 净变化 {v['did_pp']:+.1f} 个百分点" for k, v in _rows.items()) + '（差中差，对照 26 州）。')
    S.append(mod(0, 'KEY POINTS', '要点', '以下数字来自可售矩阵与 MI04 结构层，人口按 Census 2025 估计；“可售人口”只看州层规则，联邦状态另列。',
                 '<ol class="kp">' + ''.join(f'<li>{x}</li>' for x in kp) + '</ol>'))

    # ---------- 1 changes & calendar ----------
    def grp(items):
        g = defaultdict(lambda: defaultdict(list))
        for x in items: g[x['date']][x['name']].append(x['what'])
        out = []
        for d in sorted(g):
            for nm, ws in g[d].items():
                ws = list(dict.fromkeys(w for w in ws))
                out.append([d, H(nm), '；'.join(H(w) for w in ws[:3]) + ('…' if len(ws) > 3 else '')])
        return out
    body = '<h3>未来 26 个月节点</h3>' + table(['日期', '政策', '节点'], grp(cal['future']), 'cal') \
         + f'<h3>近 90 天发生的变化（{cal["lookback"]} 至 {cal["today"]}）</h3>' + table(['日期', '政策', '变化'], grp(cal['recent']), 'cal')
    S.append(mod(1, 'CHANGES & CALENDAR', '变化与日历', '监测型专家的首屏：发生了什么、接下来哪天发生什么。日历由约束生效日、六状态适用日、目录关键日期与新增检索机械生成。', body))

    # ---------- 2 sellability matrix ----------
    def group_cell(r, d, sts):
        cells = r['by_day'][d]['cells']; c = Counter(cells[s]['s'] for s in sts)
        why = '；'.join(f'{names.get(s, s)}：' + '、'.join(f'{w[0]}' for w in cells[s]['why']) for s in sts if cells[s]['why'])
        if len(c) == 1: return pill(next(iter(c)), f' title="{H(why)}"')
        return '<br>'.join(f'{pill(k)}×{v}' for k, v in sorted(c.items(), key=lambda x: -['可售', '有条件', '未定', '禁止'].index(x[0])))
    others = [s for s in pop if s not in sum([g for _, g in GROUPS], []) and s not in dir_states and s != 'HI']
    mats = ''
    for d in days:
        trs = []
        for r in sell['rows']:
            ps = r['by_day'][d]['pop_share']
            trs.append([f'<b>{r["id"]}</b> {H(r["label"])}', pill(r['federal'][0], f' title="{H(r["federal"][1])}"')]
                       + [group_cell(r, d, g) for _, g in GROUPS] + [group_cell(r, d, dir_states), group_cell(r, d, others)]
                       + [f'{ps.get("禁止", 0)}%', f'{round(ps.get("可售", 0) + ps.get("有条件", 0), 1)}%'])
        mats += f'<details class="doc"{" open" if d == last else ""}><summary><b>{d}</b> 时点</summary>' + table(['原型产品', '联邦', '加州', '夏威夷', '得州', '纽约', '口味禁令州<br>MA／NJ／RI／UT', f'名录州（{len(dir_states)}，夏威夷单列）', f'其余 {len(others)} 州', '州层禁售人口', '州层可售＋有条件人口'], trs, 'mx') + '</details>'
    why = []
    for r in sell['rows']:
        ws = {w[0]: w[2] for s in ('CA', 'HI', 'TX') for w in r['by_day'][last]['cells'][s]['why']}
        why.append([f'<b>{r["id"]}</b>', '<br>'.join(f'{H(k)}：{H(v)}' for k, v in ws.items()) or '—', H(r['federal'][1])])
    body = call('怎么读', '每行是一个“原型产品”，由共享产品本体的属性组合而成（结构、补液、电池、口味、FDA 状态、灌装地、门控、呈现）。格子里的状态由约束记录机械推出：<span class="st st-ban">禁止</span> <span class="st st-unk">未定</span> <span class="st st-cond">有条件</span>（如须入名录、须入 UTL） <span class="st st-ok">可售</span>（州层无额外限制）。分组格显示各州状态计数；悬停可看约束 ID。联邦列单独看：“有条件”表示未授权但落入 2026 执法优先指南的低优先条件，不是合法许可。') \
        + stacked(sell['rows'], now, f'{now} 州层规则下的人口占比') + stacked(sell['rows'], last, f'{last} 州层规则下的人口占比') + mats \
        + f'<h3>{last} 加州、夏威夷、得州的触发原因</h3>' + table(['原型', '触发的约束', '联邦状态'], why) \
        + '<p class="foot">名录州按已生效或已排期计入（不含候选州 GA、IN、KY）；犹他、俄克拉荷马、阿肯色生效日待核，按“现行”处理。人口为代理权重，不等于销量。</p>'
    S.append(mod(2, 'SELLABILITY', '可售矩阵：哪个产品、在哪里、从哪天起', '由约束记录与原型产品机械生成，每格可回溯到约束 ID 与政策档案。', body))

    # ---------- 3 trends ----------
    th = ''
    for t in fc['themes']:
        wrows = []
        for w in t['windows']:
            lk = '<br>'.join(f'{H(k)}：<b>{H(v)}</b>' for k, v in w['likelihood'].items())
            wrows.append([H(w['window']), H(w['judgment']), lk, H(w['earliest']), f'<b>成立：</b>{H(w["conditions"])}<br><b>反向：</b>{H(w["reverse"])}',
                          f'{H(w["falsifier"])}<br><span class="foot">检查日 {w["check_by"]}</span>' + (f'<br><span class="tag t-design">AI 先验</span> <span class="foot">{H(w["prior_used"])}</span>' if w.get('prior_used') else '')])
        th += f'<div class="theme" id="{t["id"]}"><h3>{t["id"]}｜{H(t["title"])}</h3><p class="dir">{H(t["direction"])}</p>' + table(['窗口', '判断', '可能性', '最早', '条件与反向情景', '证伪条件'], wrows, 'fc') \
              + call('业务含义', H(t['business']), 'c-ok') + '<p class="foot">依据：' + '、'.join(pref(b) for b in t['basis']) + '</p></div>'
    S.append(mod(3, 'TRENDS', '趋势：方向、可能性与证伪', '格式改为 outlook-v3：每个窗口写正面判断、可能性档位（高／中／低，不用数字概率）、最早时间、成立条件、反向情景、证伪条件与检查日；两个窗口不得复用同一组条件。到检查日由主张库回检。', th))

    # ---------- 4 diffusion ----------
    dd = dif['directory']
    CERT = {'deep': '<span class="tag t-run">深研</span>', 'catalog': '<span class="tag t-part">目录级</span>', 'new': '<span class="tag t-new">本轮新增</span>', 'candidate': '<span class="tag t-todo">候选</span>'}
    STAT = {'in_effect': '已执行', 'scheduled': '已排期', 'enacted_not_in_effect': '成法未执行', 'candidate': '候选未核'}
    drows = [[f'{names.get(r["state"], r["state"])} {r["state"]}', H(r['enacted']), H(r['gate_from'] or '—').replace('current', '现行（日期待核）'), '仅 MGO' if r['eligibility'] == 'mgo_only' else ('MGO 或在审' if r['eligibility'] == 'mgo_or_pending' else '待核'),
              STAT[r['status']], CERT[r['certainty']], H(r['note']), '、'.join(pref(x) for x in re.split('[；;]', r['refs']))] for r in sorted(dd['rows'], key=lambda r: (r['status'] == 'candidate', r['enacted']))]
    yrs = ' · '.join(f'{y}：{n} 州' for y, n in dd['by_year'].items())
    covs = ' → '.join(f'{d}：{v}%' for d, v in dd['coverage'].items())
    body = f'<div class="kpis"><div class="kpi"><b>{dd["n_effective_or_scheduled"]}</b><span>已执行或已排期的名录州（今天在执行 {_dc["in_effect"]}）</span></div><div class="kpi"><b>{dd["last12"]}</b><span>2026 年新成法</span></div><div class="kpi"><b>{dd["coverage"][last]}%</b><span>{last} 名录门槛覆盖人口</span></div><div class="kpi"><b>{dd["n_candidates"]}</b><span>候选待核州</span></div></div>' \
        + f'<p>按成法年份：{yrs}。覆盖人口：{covs}。</p>' + '<h3>名录法（准入名录）</h3>' + table(['州', '成法', '名录门槛生效', '资格', '状态', '证据层级', '说明', '依据'], drows)
    frows = [[f'{names.get(r["state"], r["state"])} {r["state"]}', r['enacted'], r['from'], '、'.join({'fruit_sweet': '水果／甜味', 'menthol_cooling': '薄荷／凉感'}[f] for f in r['flavors']), '有' if r['mgo_exempt'] else '无', CERT[r['certainty']], H(r['note'])] for r in dif['flavor']['rows']]
    body += f'<h3>口味禁令（覆盖人口 {dif["flavor"]["coverage"]}%）</h3>' + table(['州', '成法', '生效', '禁止口味', 'FDA 授权例外', '证据层级', '说明'], frows)
    xrows = [[f'{names.get(r["state"], r["state"])} {r["state"]}', r['enacted'], '；'.join(f'{k}：{v}' for k, v in r['dates'].items()), '不可补液 或 含不可充电电池（任一）' if r['logic'] == 'either' else '不可补液 且 电池不可充电（两者）', '有' if r['mgo_exempt'] else '无', CERT[r['certainty']]] for r in dif['disposable']['rows']]
    body += f'<h3>一次性结构限制（覆盖人口 {dif["disposable"]["coverage"]}%）</h3>' + table(['州', '成法', '适用日', '受限定义', 'MGO 豁免', '证据层级'], xrows)
    body += f'<h3>产地限制（覆盖人口 {dif["origin"]["coverage"]}%）</h3>' + table(['州', '成法', '生效', '证据层级'], [[f'{names.get(r["state"], r["state"])} {r["state"]}', r['enacted'], r['from'], CERT[r['certainty']]] for r in dif['origin']['rows']])
    S.append(mod(4, 'DIFFUSION', '扩散：同类工具在哪些州出现、多快', '把同类政策工具当作一个“家族”，列出全部已知州并标明证据层级（深研、目录级、补充检索、候选）。', body))

    # ---------- 5 exposure ----------
    erows = []
    for e in exp:
        f = lambda v: '—' if v is None else f'{v}%'
        erows.append([f'<b>{e["id"]}</b> {H(e["label"])}', H(m4.get(e['structure'], {}).get('label', e['structure'])), f(e['st_share']), f(e['fm_share']) + (f'<br><span class="foot">前 6 个月 {e["fm_prior"]}%</span>' if e['fm_prior'] else ''), f'{e["ban_pop"]}%', f(e['st_exposed']), f(e['fm_exposed'])])
    body = table(['原型产品', 'MI04 结构', '批发份额', '门店份额', f'{last} 州层禁售人口', '批发暴露代理', '门店暴露代理'], erows) \
         + call('口径与假设', f'{H(R["mi04"]["meta"])}。暴露代理 = 结构全国份额 × 禁售人口占比，假设人均用量各州相同、该结构的全部销量都是这一配置；它用于排序与量级判断，不是销量预测。同一结构的不同原型（如 A4 与 A5）份额相同，差别只在禁售人口——这正是设计决策的价值。', 'c-warn')
    S.append(mod(5, 'EXPOSURE', '暴露度：影响多大', '把 MI04 的结构层销量与可售矩阵连起来（取数阶梯 L4）。', body))

    # ---------- 6 product implications ----------
    dsh = ''.join(f'<div class="card"><div class="ch"><b>{d["id"]}</b> {H(d["title"])}</div>' + table(['', ''], [['允许', H(d['allowed'])], ['排除', H(d['excluded'])], ['未定边界', H(d['open'])], ['设计动作', '<br>'.join('· ' + H(x) for x in d['design_moves'])], ['最小下一证据', H(d['next_evidence'])], ['约束', '、'.join(d['constraints'])]], 'kv') + '</div>' for d in imp['design_space'])
    msh = ''
    for m in imp['market_structure']:
        nums = '；'.join(f'{x}：今天禁售人口 {ban(x, now)}%，{last} 为 {ban(x, last)}%' for x in m['archetypes'])
        msh += f'<div class="card"><div class="ch"><b>{m["id"]}</b> {H(m["title"])}</div><p>{H(m["read"])}</p><p class="foot">{nums}</p></div>'
    rank = [['1', 'DS1／MS2／N16 加州结构条件（双电池分体烟弹电池）', f'高：加州约 {pop["CA"] / tot * 100:.0f}% 人口；门店已映射约 {m4["dual_battery_pod"]["fm"]:.0f}% 的结构', '成法文本（L3a）', '2027-01-01 制造进口；2028-01-01 销售', '优先'],
            ['2', 'TH3／DS5 名录门槛（申报与配置一致）', f'高：名录州覆盖 {dd["coverage"][last]}% 人口且扩散中', '目录级＋2 州深研', '持续；TN 2027-01、SC 2027-02', '优先'],
            ['3', 'DS3 得州烟液灌装地', f'中高：得州约 {pop["TX"] / tot * 100:.0f}% 人口', '深研（含 FAQ）', '已生效', '优先'],
            ['2b', 'N15／N17 一次性迁移：换弹首购与装卸漏液', f'高：加州与夏威夷约 {(pop["CA"] + pop["HI"]) / tot * 100:.0f}% 人口的原一次性用户', '用户原声已观察', '夏威夷 2027-01；加州 2028-01', '优先'],
            ['4', 'DS4 口味＋ N08 去凉后的口感', f'中：六个口味禁令州约 {dif["flavor"]["coverage"]:.0f}% 人口', '规则深研；需求为条件假设', '已生效', '条件储备'],
            ['5', 'DS6 屏幕交互不做游戏化', '中：得州已生效，加州 2027 起', '深研', '2027-01-01（加州）', '基本要求'],
            ['6', 'N06 首次年龄核验', '中：口味授权路径的前提', '历史失败步骤', '随口味授权推进', '条件储备'],
            ['7', 'DS2 夏威夷只认 MGO', f'低：约 {pop["HI"] / tot * 100:.1f}% 人口', '机构公告（L3a）', '2027-01-01', '跟踪']]
    body = '<h3>排序：三类产品含义同表比较</h3>' + table(['#', '事项', '暴露', '证据', '时间', '建议'], rank) \
        + '<h3>B-I 合规设计空间</h3><div class="cards">' + dsh + '</div>' + '<h3>B-II 市场结构变化</h3><div class="cards">' + msh + '</div>' \
        + b3_html(R)
    S.append(mod(6, 'PRODUCT IMPLICATIONS', '产品含义：设计空间、市场结构与消费者需求', '三类产出：合规设计空间（政策允许什么样的产品）、市场结构变化（哪类产品失去或获得可售空间）、消费者需求与矛盾（政策改变后谁在哪一步受阻、要改善什么又会恶化什么）。', body))

    # ---------- 7 dossiers ----------
    segs = Counter()
    for p in snap['policies']:
        for c in p['clauses']:
            for sgm in re.split(r'(?<=。)|(?=例外：)', c['conditions'] + ' ' + c['status_note']):
                if sgm.strip(): segs[sgm.strip()] += 1
    boiler = {s for s, n in segs.items() if n >= 5}
    dos = ''
    for i, p in enumerate(snap['policies'], 1):
        six = ''.join(f'<div class="state"><b>{H(k)}</b>{H(v)}</div>' for k, v in p['states'].items())
        crs = []
        for c in p['clauses']:
            cond = ' '.join(s.strip() for s in re.split(r'(?<=。)|(?=例外：)', c['conditions'] + ' ' + c['status_note']) if s.strip() and s.strip() not in boiler)
            cites = ''.join(f'<a class="cite" href="{H(x["url"] or "")}" title="{H(x["title"] or "")}">[{H(x["id"])}]</a>' for x in c['cites'])
            crs.append([f'{H(c["title"])}<br><small>{H(c["locator"])}</small>{cites}', H(c['content']), H(cond) or '<span class="foot">见通用边界</span>'])
        evs = ''.join(f'<li><b>{H(e["date"])}</b> {H(e["title"])}</li>' for e in p['events'] if e['important'])
        fcs = ''.join(f'<li><b>{H(f["unit"])}</b>：' + ' ／ '.join(f'{H(w.get("window", ""))}：{H(w.get("lead", ""))}' for w in f['windows']) + '</li>' for f in p['forecasts'])
        dos += f'<details class="doc dossier" id="{p["policy_id"]}"><summary><b>{i:02d}</b> {H(p["name"])} <span class="foot">{H(p["meta"])}</span></summary><div class="mdbody"><p class="lead">{H(p["lead"])}</p><div class="six">{six}</div>' \
               + f'<h4>核心条款（{len(p["clauses"])}）</h4>' + table(['要求与定位', '具体规定', '条件与本条特有边界'], crs) + (f'<h4>重要事件</h4><ul>{evs}</ul>' if evs else '') + (f'<h4>逐法预测摘要</h4><ul>{fcs}</ul>' if fcs else '') + '</div></details>'
    gen = '<ul class="tight">' + ''.join(f'<li>{H(s)}（{segs[s]} 处）</li>' for s in sorted(boiler, key=lambda s: -segs[s])[:12]) + '</ul>'
    body = call('通用边界（只写一次）', '以下说明适用于多数条款，统一列在这里；条款表只保留本条特有的条件与例外：' + gen, 'c-info') + dos
    S.append(mod(7, 'DOSSIERS', '逐法档案（24 项，折叠）', f'依据世界快照（{H(R["snapshot"]["as_of"])}）：每项包括六状态、核心条款、重要事件与逐法预测。', body))

    # ---------- 8 coverage, gaps, sources, QA ----------
    gaps = [['关税税率原文', '对华电子烟适用的 301 清单与 HTS 8543.40 税率只有二手来源一致', '核 USTR 与 HTS 原文；报关行确认', 'P1'],
            ['名录州资格细则', '各州“在审”截止日、诉讼中产品的处理未逐州核；矩阵按“MGO 或在审”统一处理', '逐州读法条与机构 FAQ', 'P1'],
            ['候选州', 'GA、IN 只见于一处二手来源；KY 的名单性质待定；UT、OK、AR 生效日待核', '核法源与生效日', 'P1'],
            ['弗吉尼亚日期冲突', '目录记录 2026-04-01 执行；二手来源记为 2026-07-01', '核 AG 公告', 'P2'],
            ['AB 762 线圈判断项', '(ic) 措辞与直觉相反，影响主机供电换弹与闭式烟弹的论证', '主管机关解释或首个归类', 'P2'],
            ['州级销量', '可售矩阵暴露度仍用人口代理；跟踪渠道 45 州金额已用于执行强度与州级暴露（见“近期更新”），专营烟店渠道无州级数据', '专营烟店州级数据；非授权按 SKU 核 MGO', 'P2'],
            ['覆盖矩阵', f'覆盖格 {R["inventory"]["coverage_cells"]} 个中约 82% 未检索；已处理高影响的关税格与名录家族', '按“市场暴露×节点临近”排序补查', 'P2']]
    srows = [[k, H(v['title']), v['level'], f'<a href="{H(v["url"])}">链接</a>'] for k, v in res['sources'].items()]
    qa = [[q['id'], '<span class="st st-ok">通过</span>' if q['ok'] else '<span class="st st-ban">失败</span>', H(q['msg'])] for q in R['qa']]
    body = f'<p>研究范围：国家目录 {R["inventory"]["policies"]} 项政策工具；深研档案 {R["snapshot"]["policies"]} 项（条款 {R["snapshot"]["clauses"]} 条、事件 {R["snapshot"]["events"]} 个、逐法预测单元 {R["snapshot"]["forecast_units"]} 个、来源 174 个）；补充检索事项 {len(res["new_items"])} 项、来源 {len(res["sources"])} 个；约束 {len(R["constraints"]["constraints"])} 条、原型产品 {len(sell["rows"])} 个、综合趋势 {len(fc["themes"])} 个；用户原声 {R["b3"]["v3"]["n1_scan"]["n_total"]} 条。</p>' \
         + '<h3>未关闭的缺口</h3>' + table(['缺口', '现状', '下一步', '优先级'], gaps) + '<h3>本轮新增来源</h3>' + table(['ID', '标题', '层级', '链接'], srows) + '<h3>运行校验</h3>' + table(['检查', '结果', '内容'], qa)
    S.append(mod(8, 'COVERAGE & QA', '覆盖、缺口、来源与校验', '校验只证明格式与可追溯，不证明法律解释正确。', body))

    # ---------- 9 recursion annex (RECURSION-ANNEX) ----------
    REC = R.get('recursion')
    if REC:
        ev = table(['日期', '事项', '维度', '来源层级', '与现有判断的关系'], [[H(e['date']), H(e['what']), H(e['dim']), H(e['level']), H(e['relation'])] for e in REC.get('events', [])])
        en = table(['州', '目录执行月', '生效前非授权份额', '生效后', '变化', '对照组变化', '净效应（差中差）'], [[H(x['state']), H(x['gate']), f"{x['pre']}%", f"{x['post']}%", f"{x['change_pp']:+.1f}", f"{x['control_pp']:+.1f}", f"<b>{x['did_pp']:+.1f}</b>"] for x in REC.get('enforcement', {}).get('rows', [])])
        ex = table(['州组', '州数', '占跟踪渠道金额', '组内非授权份额', '非授权金额（3 期，百万美元）'], [[H(x['group']), x['states'], f"{x['usd_share']}%", f"{x['unauth_share_in_group']}%", x['unauth_usd_m_3mo']] for x in REC.get('exposure', {}).get('groups', [])])
        so = ''.join(f'<li>{H(x)}</li>' for x in REC.get('social', {}).get('signals', []))
        pr = table(['编号', '预测', '检查日', '判定标准'], [[H(x['id']), H(x['claim']), H(x['check']), H(x['criterion'])] for x in REC.get('predictions', [])])
        body = (f'<p class="lead">{H(REC.get("lead", ""))}</p><h3>近期事件（政策层截点之后）</h3>' + ev
                + f'<h3>社媒里的政策反应</h3><p>{H(REC["social"]["note"])}</p><ul>{so}</ul><h3>冻结预测</h3>' + pr)
        S.append(mod(9, 'UPDATE', f'近期事件、社媒信号与预测（{H(REC.get("updated", ""))}）', '执行强度与州级暴露见“各州与执行”。', body))
    # ---------- 地图版前置（按州读；与 render_map.py 共用同一份生成代码） ----------
    import render_map as RM
    _, MD, MX = RM.build(a.run, f'{SKILL}/references/shared/state_tiles.json')
    ok, ncell, bad = RM.parity_check(R, MD, MX)
    if not ok: raise SystemExit(f'地图判定与引擎不一致：{bad[:5]}')
    FR = {sid: (t, e, l, b) for sid, t, e, l, b in RM.page(R, MD, MX, formal=True)}
    front = [mod(0, e, H(t), l, f'<div class="mv">{b}</div>') for sid, (t, e, l, b) in FR.items() if sid in ('s1', 's2', 's3', 's4', 's5')]
    gl = FR['s6']
    S[8] = S[8].replace('</section>', f'<h3>术语</h3>{gl[3]}</section>')
    import render_cards as RC
    law = [mod(0, e, H(t), l, b) for e, t, l, b in RC.sections(R, table)]
    css += RC.CSS
    S[3] = S[3].replace('</h2>', '</h2>' + RC.trend_links(R, table), 1)
    body_order = [S[0]] + law + [S[3], S[4]] + front + [S[2], S[5], S[6], S[1]] + ([S[9]] if len(S) > 9 else []) + [S[7], S[8]]
    titles, final = [], []
    for k, m in enumerate(body_order):
        m = re.sub(r'id="s\d+"', f'id="s{k}"', m, count=1); m = re.sub(r'<div class="mnum">\d+ ·', f'<div class="mnum">{k:02d} ·', m, count=1)
        titles.append(re.search(r'<h2>(.*?)</h2>', m).group(1).split('：')[0].split('（')[0]); final.append(m)
    S = final
    css += RM.WIDGET_CSS
    nav = ''.join(f'<a href="#s{i}"><span class="n">{i:02d}</span>{t}</a>' for i, t in enumerate(titles))
    doc = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>美国电子烟政策与产品含义</title><style>{css}</style></head><body>
<header class="top"><div class="top-inner"><div class="eyebrow">MI08 · POLICY → PRODUCT · v16</div><h1>美国电子烟政策与产品含义报告</h1>
<p>哪个产品、在哪里、从哪天起还能不能卖，影响多大，下一步往哪走。基于 MI08-A 世界快照（24 项深研）、本轮补充检索与 MI04 结构层销量。</p>
<div class="meta">截点 {R["today"]} · 世界快照 {H(R["snapshot"]["as_of"])} · 架构 v16 · 校验 {sum(q["ok"] for q in R["qa"])}/{len(R["qa"])} 通过</div></div></header>
<nav class="nav"><div class="nav-inner">{nav}</div></nav><main class="container">{"".join(S)}</main><footer>MI08 v16 · 美国电子烟政策与产品含义报告 · 由 mi08-policy-expert 生成 · 地图判定与引擎逐格比对 {ncell}/{ncell} 一致</footer>{RM.tail(MD)}</body></html>'''
    banned = [w for w in ('上一版', '本版新', 'v15', 'v4.0', '漏掉', '迁移自', '沿用上', '沿用 v') if w in re.sub(r'<[^>]+>', '', doc)]
    if banned: raise SystemExit(f'R10 正式报告不得出现版本对照用语：{banned}（版本差异写入 CHANGELOG）')
    open(a.out, 'w', encoding='utf-8').write(doc); print(a.out, len(doc))

if __name__ == '__main__': main()
