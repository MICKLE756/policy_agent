#!/usr/bin/env python3
"""Partial-question routing (spec v1.1 principle 7): question -> dimensions -> mechanical dependency closure -> answer from cached run.json.
usage: python route_test.py --run RUN_DIR [--out route_test.html]"""
import argparse, json, os, html, yaml
H = html.escape
SK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def closure(dims, D, G):
    need, stack = set(), [n for d in dims for n in D[d]['nodes'] if n in G]
    while stack:
        n = stack.pop()
        if n in need: continue
        need.add(n); stack += G[n].get('deps', [])
    return sorted(need, key=lambda n: (G[n]['stage'], n))

def answer(q, R):
    S = R['sellability']; rows = {r['id']: r for r in S['rows']}; o = q.get('objects', {})
    if q['id'] == 'Q1':
        return f"近 90 天 {len(R['calendar']['recent'])} 条变化，最近：" + '；'.join(f"{x['date']} {x['name']} {x['what']}" for x in R['calendar']['recent'][-4:])
    if q['id'] == 'Q2':
        out = []
        for aid in ('A4', 'A5'):
            c = rows[aid]['by_day'][o['day']]['cells'][o['jurisdiction']]
            out.append(f"{aid}（{rows[aid]['label']}）：{c['s']}（{'、'.join(w[0] for w in c['why'])}）")
        return '；'.join(out) + '。差别在烟弹电池是否可充电（AB 762“任一即受限”）。'
    if q['id'] == 'Q3':
        t = R['today']
        return '；'.join(f"{r['state']} {r['gate_from']}（{r['eligibility']}）" for r in R['diffusion']['directory']['rows'] if r['gate_from'] and r['gate_from'] not in ('current',) and r['gate_from'] > t)
    if q['id'] == 'Q4':
        e = {x['id']: x for x in R['exposure']}
        return f"一体整机全国批发份额 {e['A2']['st_share']}%；在审水果中国灌装版（A2）到 {S['days'][-1]} 州层禁售人口 {e['A2']['ban_pop']}%，批发暴露代理 {e['A2']['st_exposed']}%；名录门槛覆盖人口 {R['diffusion']['directory']['coverage'][S['days'][-1]]}%。"
    if q['id'] == 'Q5':
        d = next(x for x in R['implications']['design_space'] if x['id'] == 'DS3')
        return f"允许：{d['allowed']} 排除：{d['excluded']}"
    if q['id'] == 'Q6':
        t = next(x for x in R['forecasts']['themes'] if x['id'] == 'TH1')
        return t['direction'] + ' 短期：' + t['windows'][0]['judgment'] + f"（证伪检查日 {t['windows'][0]['check_by']}）"
    if q['id'] == 'Q7':
        r = rows['A8']['by_day'][S['days'][-1]]
        ok = [s for s, c in r['cells'].items() if c['s'] in ('可售', '有条件')]
        ban = [s for s, c in r['cells'].items() if c['s'] == '禁止']
        return f"{S['days'][-1]}：州层可售或有条件 {len(ok)} 个辖区（含 NY）；禁售：{'、'.join(sorted(ban))}。"
    if q['id'] == 'Q8':
        n = next(x for x in R['research']['new_items'] if x['family'] == 'tariff')
        return n['what'] + f"（证据：{n['certainty']}）"

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', required=True); ap.add_argument('--out'); a = ap.parse_args()
    R = json.load(open(f'{a.run}/run.json', encoding='utf-8'))
    D = {d['id']: d for d in yaml.safe_load(open(f'{SK}/spec/dimensions.yaml', encoding='utf-8'))}
    G = yaml.safe_load(open(f'{SK}/spec/dag.yaml', encoding='utf-8'))['nodes']
    Q = yaml.safe_load(open(f'{SK}/spec/routing.yaml', encoding='utf-8'))
    ev = {e['id']: e for e in yaml.safe_load(open(f'{SK}/evals/questions.yaml', encoding='utf-8'))}
    rows, ok = [], 0
    for q in Q:
        nodes = closure(q['dims'], D, G); ans = answer(q, R)
        must = ev.get(q['id'], {}).get('must_contain', []); passed = all(m in ans for m in must); ok += passed
        rows.append((q, nodes, ans, passed, must))
        print(q['id'], 'PASS' if passed else 'FAIL', len(nodes), 'nodes |', ans[:110])
    print(f'route eval {ok}/{len(Q)}')
    if a.out:
        css = open(f'{SK}/assets/base.css', encoding='utf-8').read() + open(f'{SK}/assets/report16.css', encoding='utf-8').read()
        tr = ''.join(f'<tr><td><b>{q["id"]}</b></td><td>{H(q["q"])}</td><td>{"、".join(q["dims"])}</td><td>{H(" → ".join(n))}</td><td>{H(ans)}</td><td>{"<span class=\'st st-ok\'>通过</span>" if p else "<span class=\'st st-ban\'>失败</span>"}<br><span class="foot">须含：{H("、".join(m))}</span></td></tr>' for q, n, ans, p, m in rows)
        doc = f'<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>MI08 局部问答评测</title><style>{css}</style></head><body><header class="top"><div class="top-inner"><div class="eyebrow">MI08 · ROUTING EVAL</div><h1>局部问答：问题 → 维度 → 最小子图 → 读缓存作答</h1><div class="meta">{R["today"]} · {ok}/{len(Q)} 通过</div></div></header><main class="container"><section class="module"><div class="table-wrap"><table><thead><tr><th>题</th><th>问题</th><th>维度</th><th>最小子图（机械回溯）</th><th>回答（读 run.json，未重跑全流程）</th><th>评测</th></tr></thead><tbody>{tr}</tbody></table></div></section></main></body></html>'
        open(a.out, 'w', encoding='utf-8').write(doc)
    return 0 if ok == len(Q) else 1

if __name__ == '__main__': raise SystemExit(main())
