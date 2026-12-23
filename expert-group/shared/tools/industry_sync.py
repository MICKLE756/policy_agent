# -*- coding: utf-8 -*-
"""行业综合报告：共享背景与同步（通用架构 v1.4 §13.5）。

专家开跑前：  python3 industry_sync.py --brief MI07 [--out brief.md]
    打印该专家的共享背景卡：底稿版本、自己模块的断言与待验证、涉及自己的跨专家冲突与修订单、
    提到自己的共识主题、别的专家在上次重建后有什么变化（可能影响自己的先验）。
专家运行后：  python3 industry_sync.py --after-run MI07 --note "R1：渠道状态文件重写" [--order MI06 "主题" "内容"]...
    记录本次运行（写 industry/change_log.json），可同时给负责专家开修订单（写 industry/revision_orders.json），
    然后做一次同步检查。batch 模式只记录，不重建。
MV 每月 / 随时检查：python3 industry_sync.py            # 写 industry/sync_status.json
关闭修订单：  python3 industry_sync.py --close-order RO-003 --note "MI04 已用 2026-09 重跑"
重建完成后：  python3 industry_sync.py --record           # 记录各状态文件指纹，开始新一轮累积
"""
import os, sys, json, hashlib, datetime as dt, yaml
W = os.path.abspath(os.environ.get('EXPERT_ROOT') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
IND = f'{W}/industry'
NOW = dt.datetime.now().strftime('%Y-%m-%d %H:%M')
A = sys.argv[1:]
CFG = SRC = MODE = RND = None

def ensure_cfg():
    global CFG, SRC, MODE, RND
    if CFG is not None:
        return
    path = f'{IND}/sources.yaml'
    if not os.path.isfile(path):
        raise SystemExit('本仓库没有 expert-group/shared/industry/sources.yaml，industry_sync 不能运行')
    CFG = yaml.safe_load(open(path, encoding='utf-8'))
    SRC = CFG.get('experts', CFG); MODE = CFG.get('update_mode', 'batch'); RND = CFG.get('round') or {}

def jload(p, d):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d
def jsave(p, o): json.dump(o, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
def arg(flag, n=1):
    if flag not in A: return None
    i = A.index(flag); return A[i + 1] if n == 1 else A[i + 1:i + 1 + n]
def fp(p):
    a = f'{W}/{p}'
    if not os.path.exists(a): return None
    return dict(path=p, sha=hashlib.sha256(open(a, 'rb').read()).hexdigest()[:16],
                mtime=dt.datetime.fromtimestamp(os.path.getmtime(a)).strftime('%Y-%m-%d %H:%M'))
def claims(p):
    d = jload(f'{W}/{p}', None)
    L = d.get('claims') if isinstance(d, dict) else None
    return {c.get('id') for c in L if isinstance(c, dict) and c.get('id')} if isinstance(L, list) else set()

base = jload(f'{IND}/industry_base.json', {})
LOG = f'{IND}/change_log.json'; ORD = f'{IND}/revision_orders.json'
log = jload(LOG, []); orders = jload(ORD, [])

def changes():
    ensure_cfg()
    old = base.get('sources', {}); out = []
    for e, ps in SRC.items():
        for p in ps:
            now = fp(p); prev = next((x for x in old.get(e, []) if x['path'] == p), None)
            if not now: continue
            if not prev or prev.get('sha') != now['sha']:
                c0, c1 = set(prev.get('claims', [])) if prev else set(), claims(p)
                out.append(dict(expert=e, path=p, changed_at=now['mtime'], new_claims=sorted(c1 - c0), dropped_claims=sorted(c0 - c1)))
    return out

def round_status():
    ensure_cfg()
    st = RND.get('started', '0000'); mem = RND.get('members', [])
    done = {}
    for x in log:
        if x['at'][:10] >= st and x['expert'] in mem: done[x['expert']] = x['at'][:10]
    rec = (base.get('sources_recorded') or '')[:16]
    merged = [e for e, d in done.items() if rec and d <= rec[:10] and any(x['expert'] == e and x['at'] <= rec for x in log)]
    return dict(name=RND.get('name'), started=st, members=mem, done=done,
                pending=[e for e in mem if e not in done], merged_in_base=merged,
                complete=bool(mem) and all(e in done for e in mem))

def check(write=True):
    ensure_cfg()
    ch = changes(); rs = round_status()
    op = [o for o in orders if o.get('status') == 'open']
    if not ch: act = '无需重建'
    elif MODE == 'on_change': act = '即时更新模式：现在重建'
    elif rs['complete']: act = f"统一更新模式：本轮（{rs['name']}）成员已全部收尾，可以统一重建"
    else: act = '统一更新模式：已记录变化，等本轮其余专家收尾或你说“更新综合报告”时统一重建'
    if ch: act += '；重建步骤：industry_base.json（机读底稿）→ 按变化清单改写受影响章节 → industry_sync.py --record'
    st = dict(mode=MODE, checked=NOW, base_version=base.get('version'), base_recorded=base.get('sources_recorded'),
              stale=bool(ch), changes=ch, round=rs, open_orders=op, action=act)
    if write: jsave(f'{IND}/sync_status.json', st)
    return st

def brief(e):
    L = [f"# {e} 共享背景卡（{NOW}）", '',
         f"- 综合报告底稿：版本 {base.get('version')}（{base.get('as_of')}），schema {base.get('schema')}；全文见 共享参考/美国电子烟行业综合报告.html",
         f"- 你的模块数据窗口：{(base.get('freshness') or {}).get(e, '底稿未单列')}",
         '- 用法：对齐口径、找该交给别人的问题、作为先验；引用数字回到负责专家的状态文件，写明版本与截点；矛盾不自行改写，运行后开修订单。', '']
    m = next((x for x in base.get('modules', []) if x.get('code') == e), None)
    if m:
        L += [f"## 你的模块：{m['title']}（{m.get('window', '')}）"]
        L += [f"- [{c.get('type')}/{c.get('grade')}] {c.get('text')}" + (f"（{c['note']}）" if c.get('note') else '') for c in m.get('claims', [])]
        L += [f"- 待验证：{o}" for o in m.get('open', [])] + ['']
    cf = [c for c in base.get('conflicts', []) if e in (c.get('owner'), ) or e in c.get('a', '') or e in c.get('b', '')]
    od = [o for o in orders if o.get('status') == 'open' and e in (o.get('to'), o.get('from'))]
    if cf or od:
        L += ['## 涉及你的冲突与修订单']
        L += [f"- 冲突「{c['topic']}」：{c['a']} ↔ {c['b']}；处理：{c['resolution']}（负责 {c['owner']}）" for c in cf]
        L += [f"- 修订单 {o['id']}（{o['from']}→{o['to']}，{o['at'][:10]}）「{o['topic']}」：{o['content']}" for o in od] + ['']
    cr = [c for c in base.get('cross', []) if e in c.get('evidence', '')]
    if cr: L += ['## 提到你的跨专家共识'] + [f"- {c['theme']}（{c['agreement']}）：{c['evidence']}" for c in cr] + ['']
    rv = [r for r in base.get('revisions', []) if r.get('owner') != e]
    if rv: L += ['## 本版底稿里别人的修订（可能改你的先验）'] + [f"- {r['owner']} {r['id']}：{r['old']} → {r['new']}" for r in rv] + ['']
    gp = [g for g in base.get('gaps', []) if g.get('owner') == e or e in g.get('impact', '')]
    if gp: L += ['## 与你有关的数据缺口'] + [f"- {g['gap']}（负责 {g['owner']}）：{g['impact']}" for g in gp] + ['']
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import deps as DP
        chx = {c['expert'] for c in changes()}
        L += [f'## 你的上下游（依赖登记表 {DP.D["updated"]}）', '**读谁（上游）**']
        L += [f'- {x["writer"]}：{x["what"]} → {x["use"]}（{DP.ST[x["status"]][0]}）' + ('　**上次重建后有更新**' if x['writer'] in chx else '') for x in DP.up(e)] or ['- 无']
        L += ['**谁读你（下游）**'] + ([f'- {x["reader"]}：{x["what"]}（{DP.ST[x["status"]][0]}）' for x in DP.down(e)] or ['- 无'])
        td = [x for x in DP.up(e) if x['status'] in ('declared', 'request')]
        if td: L += [f'- 待接入的上游 {len(td)} 条：本次运行能接的就接，接不了写进缺口'] 
        L += ['']
    except Exception as ex: L += [f'（依赖登记表读取失败：{ex}）', '']
    ch = [c for c in changes() if c['expert'] != e]
    L += ['## 上次重建后别的专家的变化（底稿尚未并入，开跑时读他们的最新状态文件）']
    L += [f"- {c['expert']}：{c['path']}（{c['changed_at']}）" + (f"，新增断言 {', '.join(c['new_claims'])}" if c['new_claims'] else '') for c in ch] or ['- 无']
    return '\n'.join(L) + '\n'

if __name__ == '__main__':
    ensure_cfg()
    if '--record' in A:
        base['sources'] = {e: [dict(fp(p) or {'path': p, 'sha': None}, claims=sorted(claims(p))) for p in ps] for e, ps in SRC.items()}
        base['sources_recorded'] = NOW
        jsave(f'{IND}/industry_base.json', base); print('recorded', NOW); sys.exit()
    if '--brief' in A:
        t = brief(arg('--brief'))
        if arg('--out'): open(arg('--out'), 'w', encoding='utf-8').write(t)
        print(t); sys.exit()
    if '--close-order' in A:
        i = arg('--close-order'); o = next((x for x in orders if x['id'] == i), None)
        if not o: sys.exit(f'无此修订单 {i}')
        o.update(status='closed', closed_at=NOW, close_note=arg('--note') or ''); jsave(ORD, orders); print('closed', i); sys.exit()
    if '--after-run' in A:
        e = arg('--after-run'); me = [c for c in changes() if c['expert'] == e]
        ent = dict(expert=e, at=NOW, note=arg('--note') or '', files=[c['path'] for c in me],
                   new_claims=sorted({x for c in me for x in c['new_claims']}), dropped_claims=sorted({x for c in me for x in c['dropped_claims']}))
        if not me: ent['warning'] = '状态文件与上次重建相同：本次运行没有改动共享结论，或忘了写状态文件'
        log.append(ent); jsave(LOG, log)
        idx = [k for k, x in enumerate(A) if x == '--order']
        for k in idx:
            to, topic, content = A[k + 1:k + 4]
            orders.append(dict(id=f'RO-{len(orders) + 1:03d}', at=NOW, status='open', **{'from': e}, to=to, topic=topic, content=content))
        if idx: jsave(ORD, orders)
        print(json.dumps(ent, ensure_ascii=False, indent=1))
    print(json.dumps(check(), ensure_ascii=False, indent=1))
