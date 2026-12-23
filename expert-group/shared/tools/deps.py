# -*- coding: utf-8 -*-
"""专家依赖总表：读 industry/dependencies.yaml，生成依赖矩阵页（谁读谁、读什么、接到了没有），并与各状态文件的
readers 字段、MI08 订阅表对账。用法：python3 deps.py [--out 页面.html] [--expert MI07 --md]   # --md 输出单个专家的上下游（给报告或背景卡）"""
import os, sys, json, html, yaml, collections
from pathlib import Path
W = os.path.abspath(os.environ.get('EXPERT_ROOT') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
_Y = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dependencies.yaml')  # 本仓库内 yaml 与脚本同目录；兼容旧 EXPERT_ROOT/industry 布局
D = yaml.safe_load(open(_Y if os.path.exists(_Y) else f'{W}/industry/dependencies.yaml', encoding='utf-8'))
EX = D['experts']; SH = D['shared']; NAME = {**EX, **SH, 'ALL': '全体专家'}
EDGES = [dict(reader=r, writer=w, what=t, how=h, status=s, use=u) for r, w, t, h, s, u in D['edges']]
ST = {'wired': ('已接入', '#2a7a4f', '代码或运行脚本直接读对方文件'), 'cited': ('人工引用', '#2a78d6', '报告引用对方数字，人工对齐'),
      'declared': ('已声明未接入', '#b26b00', '订阅表、协同专家或读者字段里有，代码里还没读'), 'request': ('请求单', '#7a5cc7', '向对方要数据或核对')}
STATE = {'MI01': 'mi01/run/us/mi01_state.json', 'MI03': 'mi03/run/us/value_state.json', 'MI06': 'mi06/run/us/market_state.json', 'MI07': 'mi07/run/us/channel_state.json', 'MI10': 'mi10/run/us/brand_state.json'}

def up(e): return [x for x in EDGES if x['reader'] == e]
def down(e): return [x for x in EDGES if x['writer'] in (e, 'ALL') and x['reader'] != e]

def reconcile():
    """写方在状态文件 readers 里声明的读者，登记表里应有对应边；MI08 订阅表同理。"""
    out = []
    for w, p in STATE.items():
        try: rd = json.load(open(f'{W}/{p}', encoding='utf-8')).get('readers') or {}
        except Exception: continue
        for r in rd:
            if r in EX and not any(x['reader'] == r and x['writer'] == w for x in EDGES): out.append((w, r, f'{w} 的状态文件声明 {r} 会读，登记表没有这条边'))
    try:
        cons_path = Path(__file__).resolve().parents[3] / 'skills' / 'expert-group' / '02_mi08-policy' / 'policy' / 'spec' / 'consumers.yaml'
        cons = yaml.safe_load(open(cons_path, encoding='utf-8'))['consumers']
        for r in cons:
            rr = 'MI02' if r == 'DN' else r
            if rr in EX and rr != 'MV' and not any(x['reader'] == rr and x['writer'] == 'MI08' for x in EDGES): out.append(('MI08', rr, f'MI08 订阅表有 {r}，登记表没有这条边'))
    except Exception as exc:
        out.append(('MI08', 'MI08', f'订阅表未读到：{exc}'))
    return out

def md(e):
    L = [f'## {e} 的上下游（依赖登记表 {D["updated"]}）', '', '**读谁（上游）**']
    L += [f'- {x["writer"]} {NAME.get(x["writer"], "")}：{x["what"]} → {x["use"]}（{ST[x["status"]][0]}；{x["how"]}）' for x in up(e)] or ['- 无']
    L += ['', '**谁读我（下游）**'] + ([f'- {x["reader"]} {NAME.get(x["reader"], "")}：{x["what"]} → {x["use"]}（{ST[x["status"]][0]}）' for x in down(e)] or ['- 无'])
    return '\n'.join(L) + '\n'

def html_block(e, note=''):
    """给各专家正式报告用的“上下游”片段（只用通用表格标记）。"""
    H = lambda x: html.escape(str(x)); col = {'wired': '#2a7a4f', 'cited': '#2a78d6', 'declared': '#b26b00', 'request': '#7a5cc7'}
    tag = lambda s_: f'<span style="display:inline-block;font-size:11.5px;border:1px solid {col[s_]};color:{col[s_]};border-radius:8px;padding:0 7px;white-space:nowrap">{ST[s_][0]}</span>'
    tr = lambda cells: '<tr>' + ''.join(f'<td>{c}</td>' for c in cells) + '</tr>'
    u = ''.join(tr([f'<b>{H(x["writer"])}</b><br><span style="font-size:12px;opacity:.7">{H(NAME.get(x["writer"], ""))}</span>', H(x['what']), H(x['use']), H(x['how']), tag(x['status'])]) for x in up(e))
    d_ = ''.join(tr([f'<b>{H(x["reader"])}</b><br><span style="font-size:12px;opacity:.7">{H(NAME.get(x["reader"], ""))}</span>', H(x['what']), H(x['use']), tag(x['status'])]) for x in down(e))
    th = lambda hs: '<thead><tr>' + ''.join(f'<th>{h}</th>' for h in hs) + '</tr></thead>'
    return (f'<p>来源：专家依赖登记表（{D["updated"]}，全体专家共用一份）。已接入＝代码直接读对方文件；人工引用＝引用对方数字、靠人对齐；已声明未接入＝写了要读、还没读；请求单＝向对方要数据。{H(note)}</p>'
            f'<h3>读谁（上游）</h3><div class="table-wrap"><table>{th(["专家／数据", "读什么", "用在哪", "怎么读", "状态"])}<tbody>{u or tr(["无", "", "", "", ""])}</tbody></table></div>'
            f'<h3>谁读本专家（下游）</h3><div class="table-wrap"><table>{th(["专家", "读什么", "用在哪", "状态"])}<tbody>{d_ or tr(["无", "", "", ""])}</tbody></table></div>')

def page(out):
    H = lambda s: html.escape(str(s))
    rows = list(EX) ; cols = list(EX) + list(SH)
    cell = collections.defaultdict(list)
    for x in EDGES:
        ws = list(EX) if x['writer'] == 'ALL' else [x['writer']]
        for w in ws:
            if x['reader'] in rows and w in cols: cell[(x['reader'], w)].append(x)
    rank = ['wired', 'cited', 'request', 'declared']
    th = ''.join(f'<th class="v"><span>{H(c)}</span></th>' for c in cols)
    tb = ''
    for r in rows:
        tds = ''
        for c in cols:
            xs = cell.get((r, c), [])
            if r == c: tds += '<td class="self"></td>'; continue
            if not xs: tds += '<td></td>'; continue
            s = sorted(xs, key=lambda x: rank.index(x['status']))[0]['status']
            tip = '；'.join(f'{x["what"]}（{ST[x["status"]][0]}）' for x in xs)
            tds += f'<td title="{H(r)} 读 {H(c)}：{H(tip)}"><i style="background:{ST[s][1]}"></i></td>'
        tb += f'<tr><th class="rh">{H(r)}<span>{H(EX[r])}</span></th>{tds}</tr>'
    cnt = collections.Counter(x['status'] for x in EDGES)
    kp = ''.join(f'<div><b style="color:{ST[k][1]}">{cnt.get(k, 0)}</b><span>{ST[k][0]}：{ST[k][2]}</span></div>' for k in ST)
    cards = ''
    for e in EX:
        u = up(e); d_ = down(e)
        li = lambda xs, side: ''.join(f'<li><span class="pill" style="--c:{ST[x["status"]][1]}">{ST[x["status"]][0]}</span><b>{H(x[side])}</b> {H(x["what"])}<span class="mut"> → {H(x["use"])}</span></li>' for x in xs) or '<li class="mut">无</li>'
        todo = [x for x in u if x['status'] in ('declared', 'request')]
        cards += (f'<div class="card" id="{e}"><h3>{H(e)} {H(EX[e])}</h3><div class="two"><div><h4>读谁（上游 {len(u)}）</h4><ul>{li(u, "writer")}</ul></div>'
                  f'<div><h4>谁读它（下游 {len(d_)}）</h4><ul>{li(d_, "reader")}</ul></div></div>'
                  + (f'<p class="todo">待接入 {len(todo)}：' + '、'.join(f'{x["writer"]}（{x["what"]}）' for x in todo) + '</p>' if todo else '') + '</div>')
    rec = reconcile()
    rech = ''.join(f'<tr><td>{H(w)}</td><td>{H(r)}</td><td>{H(m)}</td></tr>' for w, r, m in rec) or '<tr><td colspan=3 class="mut">无不一致</td></tr>'
    leg = ''.join(f'<span><i style="background:{v[1]}"></i>{v[0]}</span>' for v in ST.values())
    css = ''':root{--bg:#f6f5f1;--card:#fff;--ink:#1d1d1b;--mut:#6b6b66;--ln:#e3e2dd;--ac:#143a40}@media(prefers-color-scheme:dark){:root{--bg:#171716;--card:#21211f;--ink:#ecebe6;--mut:#a09f99;--ln:#363632;--ac:#8db4dc}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14.5px/1.65 system-ui,"PingFang SC","Microsoft YaHei",sans-serif}.wrap{max-width:1200px;margin:0 auto;padding:28px 16px 60px}
h1{font-size:24px;margin:0 0 6px}h3{margin:0 0 8px}h4{margin:6px 0;font-size:13px;color:var(--mut)}.mut{color:var(--mut)}.no{font:600 12px ui-monospace,Menlo,monospace;color:var(--ac);letter-spacing:.06em}
.kp{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;margin:14px 0}.kp div{border:1px solid var(--ln);border-radius:8px;padding:10px 12px;background:var(--card)}.kp b{display:block;font:600 24px ui-monospace,monospace}.kp span{font-size:12.5px;color:var(--mut)}
.card{background:var(--card);border:1px solid var(--ln);border-radius:10px;padding:16px 18px;margin:14px 0}.tw{overflow-x:auto}
table.mx{border-collapse:collapse;font-size:12px}table.mx th,table.mx td{border:1px solid var(--ln);width:34px;height:30px;text-align:center;padding:0}table.mx td i{display:inline-block;width:16px;height:16px;border-radius:4px}
table.mx td.self{background:repeating-linear-gradient(45deg,transparent,transparent 3px,var(--ln) 3px,var(--ln) 4px)}th.v{height:96px;vertical-align:bottom}th.v span{writing-mode:vertical-rl;transform:rotate(180deg);font:600 12px ui-monospace,monospace}
th.rh{text-align:left!important;width:auto!important;padding:0 10px!important;white-space:nowrap;font:600 12px ui-monospace,monospace}th.rh span{font:400 12px system-ui;color:var(--mut);margin-left:6px}
.lg span{margin-right:14px;font-size:12.5px}.lg i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:5px;vertical-align:-1px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:16px}@media(max-width:800px){.two{grid-template-columns:1fr}}ul{margin:0;padding-left:0;list-style:none}li{margin:5px 0;font-size:13px}
.pill{display:inline-block;font-size:11px;border:1px solid var(--c);color:var(--c);border-radius:8px;padding:0 6px;margin-right:6px}.todo{font-size:12.5px;color:#b26b00;margin:8px 0 0}
table.t{border-collapse:collapse;width:100%;font-size:13px}table.t td,table.t th{border-bottom:1px solid var(--ln);padding:6px 8px;text-align:left}'''
    doc = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>专家依赖总表</title><style>{css}</style></head><body><div class="wrap">
<div class="no">产品创新专家群 · 依赖登记表 · {H(D["updated"])}</div><h1>专家依赖总表：谁读谁、读什么、接到了没有</h1>
<p class="mut">每一行是“读的一方”，每一列是“被读的一方”（含共享数据）。颜色是这条依赖现在的状态：已接入＝代码直接读对方文件；人工引用＝报告里引用对方数字、靠人对齐；已声明未接入＝订阅表或协同专家里写了，但还没读；请求单＝向对方要数据。悬停格子看读什么。来源：industry/dependencies.yaml（单一来源），每个专家的背景卡会列出自己的上下游。</p>
<div class="kp">{kp}</div>
<div class="card"><h3>依赖矩阵</h3><p class="lg">{leg}</p><div class="tw"><table class="mx"><thead><tr><th class="rh">读 ＼ 被读</th>{th}</tr></thead><tbody>{tb}</tbody></table></div></div>
<div class="card"><h3>对账：状态文件与订阅表里声明、但登记表没有的边</h3><table class="t"><thead><tr><th>写方</th><th>读方</th><th>问题</th></tr></thead><tbody>{rech}</tbody></table></div>
<h2 style="margin-top:22px">逐个专家：上游与下游</h2>{cards}</div></body></html>'''
    open(out, 'w', encoding='utf-8').write(doc); return cnt, rec

if __name__ == '__main__':
    a = sys.argv[1:]
    if '--md' in a: print(md(a[a.index('--expert') + 1])); sys.exit()
    out = a[a.index('--out') + 1] if '--out' in a else f'{W}/industry/专家依赖总表.html'
    cnt, rec = page(out); print(out, dict(cnt), 'mismatch', len(rec))
    for r in rec: print(' ', r)
