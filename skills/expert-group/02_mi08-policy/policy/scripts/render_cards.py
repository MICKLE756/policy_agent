"""MI08 v17 报告第一、二、三层：法规地图、法规卡、按环节与按维度汇总。读 run['law'] 与 run['law_cards']。"""
import html, collections
H = lambda x: html.escape(str(x if x is not None else ''))
PIPE = ['拟议', '已成法', '待生效', '执行中']
SIDE = {'草案': 0, '推迟': 1, '判决': None, '候选': None}
def pipe(m):
    ph = m.get('phase', '未标'); i = PIPE.index(ph) if ph in PIPE else SIDE.get(ph)
    bar = ''.join(f'<span class="ps{" on" if i is not None and k <= i else ""}">{H(x)}</span>' for k, x in enumerate(PIPE)) if i is not None else ''
    extra = '' if ph in PIPE else f' <span class="pt">{H(ph)}</span>'
    lit = ' <span class="pt lit">诉讼中</span>' if m.get('litigation') else ''
    d = f' <span class="lv">{H("、".join(m.get("dates") or []))}</span>' if m.get('dates') else ''
    return f'<span class="pipe">{bar}</span>{extra}{lit}{d}'
SIX = ['立法/文件', '法律适用', '实施准备', '过渡/例外', '实际执行', '司法限制']
def six_cell(m):
    s6 = m.get('six')
    if not s6: return f'{H(m["status"])}<br><span class="lv">六状态未深研（列入补研）</span>'
    return f'{H(m["status"])}<br><span class="lv">六状态见下表</span>'
def six_table(f, table):
    rows = [[H(m['name'])] + [H(m['six'].get(k) or '—') for k in SIX] for m in f['members'] if m.get('six')]
    return ('<h4>C3 六状态（深研法规）</h4><div class="six">' + table(['法规'] + SIX, rows) + '</div>') if rows else ''
DIMS = [('c4', '立法过程与关键讨论'), ('c5', '执行过程与诉讼'), ('c7', '利益相关方与关键人物态度'), ('c8', '新闻与媒体'), ('c9', '社媒讨论与用户反应')]
TYPES = ['监管部门', '州执法部门', '州政府', '立法者', '行业', '零售', '公共卫生', '公共卫生／环保', '消费者']
CSS = '''
.lc .lm{table-layout:auto;min-width:1100px}.lc .lm td,.lc .lm th{text-align:center;padding:6px 5px}.lc .lm td:nth-child(2){min-width:170px;white-space:normal}.lc .lm td:nth-child(14){min-width:230px}.lc .lm td:nth-child(13){min-width:90px}.lc .lm td:nth-child(12){min-width:110px}.lc .lm td:first-child,.lc .lm td:nth-child(2),.lc .lm td:last-child{text-align:left}
.lc .dp{display:inline-block;width:12px;height:12px;border-radius:50%;background:var(--primary,#1d4f7a)}.lc .ds{display:inline-block;width:12px;height:12px;border-radius:50%;border:2px solid var(--primary,#1d4f7a);opacity:.55}
.lc details.card{border:1px solid var(--line,#ddd);border-radius:10px;margin:12px 0;background:var(--card,#fff)}.lc details.card>summary{cursor:pointer;padding:14px 16px;list-style:none}
.lc details.card>summary::-webkit-details-marker{display:none}.lc .cardbody{padding:0 18px 16px}.lc .cid{font:600 12px ui-monospace,monospace;color:var(--muted,#777);margin-right:6px}
.lc .chip{display:inline-block;font-size:11.5px;padding:1px 7px;border-radius:10px;background:var(--card2,#eef1f4);margin:2px 3px 2px 0}.lc .chip.p{background:var(--primary-bg,#e6eef6);color:var(--primary,#1d4f7a);font-weight:600}
.lc .fs{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:8px;margin-top:8px;font-size:13px}.lc .fs div{background:var(--card2,#f6f7f8);border-radius:8px;padding:8px 10px}
.lc .tl li{margin:4px 0}.lc .lv{font:11px ui-monospace,monospace;color:var(--muted,#777)}.lc .done{color:#1f6f55}.lc .miss{color:#9a5d0b}
.lc .pipe{display:inline-flex;gap:2px}.lc .ps{font-size:10.5px;padding:1px 5px;border-radius:3px;background:#eceff2;color:#8a9199}.lc .ps.on{background:var(--primary,#1d4f7a);color:#fff}.lc .pt{font-size:10.5px;padding:1px 5px;border-radius:3px;background:#efe8f7;color:#5b3f94}.lc .pt.lit{background:#f6e1de;color:#b23b2e}
.lc .six td{font-size:12px;min-width:120px}.lc .six td:first-child{min-width:150px;font-weight:600}.lc .st-sup{color:#1f6f55;font-weight:600}.lc .st-opp{color:#b23b2e;font-weight:600}.lc .st-mid{color:#7a5aa6;font-weight:600}
'''
def stance_cls(s):
    if any(k in s for k in ('反对', '担忧')): return 'st-opp'
    if any(k in s for k in ('支持', '推动', '提案', '执行', '加强')): return 'st-sup'
    return 'st-mid'

def link(u, t='来源'): return f'<a href="{H(u)}" target="_blank" rel="noopener">{H(t)}</a>' if u else H(t)

def sections(R, table):
    L = R.get('law'); C = (R.get('law_cards') or {}).get('cards', {})
    if not L: return []
    L = dict(L, grid={k: {int(a): b for a, b in v.items()} for k, v in L['grid'].items()}); ST = {int(k): v for k, v in L['stages'].items()}; arcs = {a['id']: a for a in R['archetypes']['archetypes']}
    def done(fid):
        c = C.get(fid, {}); return sum(1 for k, _ in DIMS if (c.get(k) if k != 'c9' else (c.get('c9') or {}).get('summary')))
    def impact_line(f):
        si = f.get('single_impact')
        if si:
            top = sorted(si['rows'], key=lambda r: -r['last']['ban_pop'])[:3]
            return '；'.join(f"{r['id']} {r['last']['ban_pop']}%" for r in top if r['last']['ban_pop'] > 0) or '各原型均未禁售'
        if f.get('federal_status'):
            c = collections.Counter(x['status'] for x in f['federal_status']); return '联邦：' + '、'.join(f'{k} {v} 款' for k, v in c.items())
        return '流程或成本类（不改变州层可售）'
    fams = L['families']
    # ---- 01 法规地图 ----
    head = '<tr><th>#</th><th>法规族</th>' + ''.join(f'<th>{k}<br><span class="lv">{H(v)}</span></th>' for k, v in ST.items()) + '<th>法规数</th><th>进程</th><th>下一个关键日</th><th>单法影响（2028-01，禁售人口最高的原型）</th><th>卡片</th></tr>'
    rows = ''
    for f in fams:
        cells = ''.join(f'<td>{"<span class=dp></span>" if L["grid"][f["id"]][s] == "p" else "<span class=ds></span>" if L["grid"][f["id"]][s] == "s" else ""}</td>' for s in range(1, 9))
        lv = collections.Counter(m['level'] for m in f['members'])
        rows += f'<tr><td class="lv">{f["id"]}</td><td><a href="#card-{f["id"]}"><b>{H(f["name"])}</b></a><br><span class="lv">{H("、".join(f"{k} {v}" for k, v in lv.most_common(3)))}</span></td>{cells}<td>{f["n_members"]}</td><td style="text-align:left" class="lv">{H("、".join(f"{k}{v}" for k, v in sorted(f.get("phases", {}).items(), key=lambda kv: -kv[1])))}{" · 诉讼" + str(len(f["litigation"])) if f.get("litigation") else ""}</td><td>{H("、".join(f["next_dates"][:2]) or "—")}</td><td style="text-align:left">{H(impact_line(f))}</td><td>{"<span class=done>" if done(f["id"]) >= 4 else "<span class=miss>"}{done(f["id"])}/5</span></td></tr>'
    m01 = ('LAW MAP', '法规地图：14 个法规族 × 8 个环节', '实心＝主作用环节，空心＝次要环节。点法规族名称跳到法规卡。“卡片”列为立法过程、执行过程、态度、新闻、社媒五个维度中已有内容的个数。',
           f'<div class="lc"><div class="table-wrap"><table class="lm">{head}{rows}</table></div></div>')
    # ---- 02 法规卡 ----
    cards = ''
    for f in fams:
        c = C.get(f['id'], {})
        mem = table(['法规', '层级', '辖区', '进程（拟议→成法→待生效→执行）', '状态（六状态）', '环节'], [[H(m['name']) + f'<br><span class="lv">{H(m["id"])}</span>', H(m['level']), H(m['jurisdiction']), pipe(m) + ''.join(f' <span class="pt">{H(g)}</span>' for g in m.get('flags') or []), six_cell(m), H('、'.join(ST[s] for s in m['stages']))] for m in f['members']])
        def lst(k):
            xs = c.get(k) or []
            return '<ul class="tl">' + ''.join(f'<li><b>{H(x.get("date"))}</b> {H(x.get("text"))} <span class="lv">{H(x.get("level", ""))}</span> {link(x.get("url"), x.get("source"))}</li>' for x in xs) + '</ul>' if xs else '<p class="lv">未检索：' + H(c.get('todo') or '下一轮补') + '</p>'
        st7 = c.get('c7') or []
        t7 = table(['主体', '类别', '立场', '日期', '表态', '来源'], [[H(x['actor']), H(x['type']), f'<span class="{stance_cls(x["stance"])}">{H(x["stance"])}</span>', H(x['date']), H(x['text']), link(x.get('url'), x.get('source'))] for x in st7]) if st7 else '<p class="lv">未检索</p>'
        n8 = c.get('c8') or []
        t8 = '<ul class="tl">' + ''.join(f'<li><b>{H(x["date"])}</b> {H(x["outlet"])}（{H(x["type"])}）：{H(x["title"])}</li>' for x in n8) + '</ul>' if n8 else '<p class="lv">未检索</p>'
        s9 = c.get('c9') or {}
        t9 = (f'<p>{H(s9.get("summary"))} <span class="lv">批次 {H(s9.get("batch"))}；相关帖 {s9.get("n", 0)}</span></p>' + (('<p>' + '、'.join(f'{H(k)} {v}' for k, v in s9['reactions'].items()) + '</p>') if s9.get('reactions') else '')) if s9 else '<p class="lv">未检索</p>'
        si = f.get('single_impact')
        if si:
            t10 = table(['原型', f'禁售人口 {si["days"][0]}', f'禁售人口 {si["days"][1]}', '禁售州', '锁死州（禁制造或进口）'], [[H(r['id']) + ' ' + H(arcs[r['id']]['label']), f"{r['now']['ban_pop']}%", f"<b>{r['last']['ban_pop']}%</b>", H('、'.join(r['last']['states']) or '—'), r['last']['lock_states'] or '—'] for r in si['rows']]) + f'<p class="lv">{H(si["note"])}</p>'
        elif f.get('federal_status'):
            t10 = table(['原型', '联邦状态'], [[H(x['id']) + ' ' + H(x['label']), H(x['status'])] for x in f['federal_status']])
        else:
            t10 = '<p>不直接改变州层可售；影响在成本、流程或渠道（如税负、核验、邮寄），由 MI06／MI07 量化。</p>'
        t6 = ''
        if f.get('enforcement'):
            e = f['enforcement']; t6 = '<h4>C6 执行强度（跟踪渠道差中差）</h4>' + table(['州', '执行月', '前', '后', '净效应'], [[H(x['state']), H(x['gate']), f"{x['pre']}%", f"{x['post']}%", f"<b>{x['did_pp']:+.1f}</b>"] for x in e['rows']]) + f'<p class="lv">{H(e["note"])}</p>'
        recent = sorted([x for k in ('c4', 'c5') for x in (c.get(k) or [])] + [dict(date=x['date'], text=f'{x["actor"]}：{x["text"]}') for x in st7], key=lambda x: str(x.get('date')), reverse=True)[:3]
        chips = ''.join(f'<span class="chip{" p" if s in f["stages_primary"] else ""}">{H(ST[s])}</span>' for s in f['stages'])
        rec_txt = '<br>'.join(H(str(x.get('date')) + ' ' + str(x.get('text'))[:60] + '…') for x in recent) or '—'
        phs = '、'.join(f'{H(k)} {v}' for k, v in sorted(f.get('phases', {}).items(), key=lambda kv: -kv[1])) + (f'；<span class="pt lit">诉讼中 {len(f["litigation"])}</span>' if f.get('litigation') else '')
        fs = f'<div class="fs"><div><b>管哪段</b><br>{chips}</div><div><b>走到哪一步</b><br>{phs}</div><div><b>下一个关键日</b><br>{H("、".join(f["next_dates"][:3]) or "—")}</div><div><b>对我们的影响</b><br>{H(impact_line(f))}</div><div><b>最近动态</b><br>{rec_txt}</div></div>'
        cards += f'''<details class="card" id="card-{f['id']}"><summary><span class="cid">{f['id']}</span><b style="font-size:16px">{H(f['name'])}</b>　<span class="lv">{f['n_members']} 部法规 · 卡片 {done(f['id'])}/5</span><p style="margin:6px 0 0">{H(f['summary'])}</p>{fs}</summary><div class="cardbody">
<h4>C1 包含的法规与所处进程</h4>{mem}{six_table(f, table)}<h4>C4 立法过程与关键讨论</h4>{lst('c4')}<h4>C5 执行过程与诉讼</h4>{lst('c5')}{t6}<h4>C7 利益相关方与关键人物态度</h4>{t7}<h4>C8 新闻与媒体</h4>{t8}<h4>C9 社媒讨论与用户反应</h4>{t9}<h4>C10 对我们的影响（只开本族约束）</h4>{t10}<h4>C11 可能变化与领先信号</h4><ul>{"".join(f"<li>{H(x)}</li>" for x in c.get("c11", [])) or "<li class=lv>下一轮补</li>"}</ul>
<p class="lv">C2 条款与约束：{H("、".join(f["constraints"]) or "无州层约束")}；C3 状态与日期见“近期更新与日历”与逐法档案。</p></div></details>'''
    m02 = ('LAW CARDS', '法规卡：每个法规族一张', '收起时显示一屏摘要（管哪段、下一个关键日、对我们的影响、最近动态）；展开看 C1—C11。来源层级：L3a 官方或法院一手，L3b 媒体、行业或倡导组织转述（只作线索与叙事）。',
           f'<div class="lc">{cards}</div>')
    # ---- 03 按环节 ----
    srows = []
    for s, name in ST.items():
        p = [f for f in fams if L['grid'][f['id']][s] == 'p']; q = [f for f in fams if L['grid'][f['id']][s] == 's']
        dates = sorted({d for f in p + q for d in f['next_dates']})
        srows.append([f'<b>{s} {H(name)}</b>', H('、'.join(f['name'] for f in p) or '—'), H('、'.join(f['name'] for f in q) or '—'), H('、'.join(dates[:4]) or '—')])
    m03 = ('BY STAGE', '按环节汇总：每一段的门槛', '同一环节下的法规族与即将生效的日期；门槛方向见各族卡片 C11 与整体趋势。', table(['环节', '主作用法规族', '次要', '即将生效'], srows))
    # ---- 04 按维度 ----
    mat = collections.defaultdict(lambda: collections.defaultdict(list))
    for f in fams:
        for x in (C.get(f['id'], {}).get('c7') or []): mat[x['type']][f['id']].append(x['stance'])
    tps = [t for t in TYPES if t in mat] + [t for t in mat if t not in TYPES]
    srow = [[f'<b>{H(t)}</b>'] + [('<br>'.join(f'<span class="{stance_cls(s)}">{H(s)}</span>' for s in mat[t][f['id']]) or '') for f in fams[:8]] for t in tps]
    stance_t = table(['主体类别'] + [f['id'] + ' ' + f['name'][:6] for f in fams[:8]], srow)
    heat = table(['法规族', '立法与执行事件', '表态', '新闻', '社媒相关帖'], [[H(f['id'] + ' ' + f['name']), len((C.get(f['id'], {}).get('c4') or [])) + len((C.get(f['id'], {}).get('c5') or [])), len(C.get(f['id'], {}).get('c7') or []), len(C.get(f['id'], {}).get('c8') or []), (C.get(f['id'], {}).get('c9') or {}).get('n', '—')] for f in fams])
    m04 = ('BY DIMENSION', '按维度对照：执行、阵营、舆论', '跨法规族看同一维度。阵营表只记公开表态（不推断）；热度为本轮检索到的条目数，不是全量统计。',
           '<div class="lc"><h3>各方阵营（法规族 F01—F08）</h3>' + stance_t + '<h3>热度对照</h3>' + heat + '</div>')
    return [m01, m02, m03, m04]


def trend_links(R, table):
    """整体趋势 → 依据的法规卡（按主题 basis 中的政策 ID 归族）＋各卡领先信号。"""
    L = R.get('law'); C = (R.get('law_cards') or {}).get('cards', {})
    if not L: return ''
    mem = {m['id']: f for f in L['families'] for m in f['members']}
    rows = []
    for t in R['forecasts'].get('themes', []):
        fams = list(dict.fromkeys(mem[b]['id'] for b in t.get('basis', []) if b in mem))
        sig = '；'.join(x for fid in fams for x in (C.get(fid, {}).get('c11') or [])[:2])
        rows.append([f'<b>{H(t["id"])}</b> {H(t["title"])}', ' '.join(f'<a href="#card-{fid}">{fid}</a>' for fid in fams) or '<span class="lv">未关联</span>', H(sig)])
    return '<div class="lc"><h3>每个趋势依据哪些法规卡</h3>' + table(['趋势主题', '依据的法规卡', '盯住的领先信号（来自卡片 C11）'], rows) + '</div>'
