"""MI08 地图版：同一份 run.json 的第二视图（按州读）。
规则不在页面里重写：页面内的判定函数逐行对应 policy_layer.eval_state，并由 --check 用 node 与 Python 结果逐格比对。
用法：python3 render_map.py --run RUN_DIR --tiles tiles.json --out map.html [--check]"""
import argparse, json, os, sys, datetime as dt, subprocess, tempfile, html as _h
import yaml
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import policy_layer as PL
SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = lambda x: _h.escape(str(x if x is not None else ''))

STRUCTS = {  # 结构开关 → 本体属性（只用本体值）
    'one_piece_r': ('一体整机·电池可充', dict(structure='one_piece', refill='none', battery_rechargeable='all_rechargeable')),
    'one_piece_n': ('一体整机·电池不可充', dict(structure='one_piece', refill='none', battery_rechargeable='contains_non_rechargeable')),
    'dual_n': ('双电池分体·烟弹电池不可充', dict(structure='dual_battery_pod', refill='replaceable_container_sold_separately', battery_rechargeable='contains_non_rechargeable')),
    'dual_r': ('双电池分体·烟弹电池可充', dict(structure='dual_battery_pod', refill='replaceable_container_sold_separately', battery_rechargeable='all_rechargeable')),
    'host': ('主机供电换弹', dict(structure='host_powered_pod', refill='replaceable_container_sold_separately', battery_rechargeable='all_rechargeable')),
    'closed': ('预灌闭式换弹', dict(structure='closed_pod_system', refill='replaceable_container_sold_separately', battery_rechargeable='all_rechargeable')),
    'open': ('开放式可补液', dict(structure='open_refillable', refill='refillable_container', battery_rechargeable='all_rechargeable')),
}
TOGGLES = [
    ('flavor', '口味', [('tobacco', '烟草味'), ('fruit_sweet', '水果／甜味'), ('menthol_cooling', '薄荷／凉感')]),
    ('fda_status', 'FDA 状态', [('none', '未申请'), ('pending_priority', '已提交·在审'), ('mgo', '已获 MGO')]),
    ('fill_origin', '烟液灌装地', [('CN', '中国'), ('non_CN', '非中国')]),
    ('struct', '结构', [(k, v[0]) for k, v in STRUCTS.items()]),
    ('presentation', '外形与屏幕', [('plain', '常规'), ('interactive_game', '互动游戏'), ('disguised', '伪装外形')]),
]
FAM = {'directory': '名录', 'flavor': '口味', 'disposable': '一次性结构', 'origin': '产地', 'presentation': '外形'}

def struct_key(a):
    for k, (_, v) in STRUCTS.items():
        if all(a.get(x) == y for x, y in v.items()): return k
    return None

def build(run_dir, tiles_path):
    R = json.load(open(f'{run_dir}/run.json', encoding='utf-8'))
    C = R['constraints']; cons = C['constraints']; P = C['population']; names = C['names']; tot = sum(P.values())
    arcs = R['archetypes']['archetypes']; today = R['today']; end = '2028-12-31'
    tiles = json.load(open(tiles_path, encoding='utf-8'))
    # 断点：约束生效日（今天之后、2028 年底之前）
    bps = sorted({c['effective_from'] for c in cons if c.get('effective_from') not in (None, 'current') and today < c['effective_from'] <= end})
    days = [today] + bps
    def ev(a, st, d, act='retail'): return PL.eval_state(a, cons, st, d, act)
    def snap(a, d):
        out = {}
        for st in P:
            s, w = ev(a, st, d)
            if s != '禁止' and any(ev(a, st, d, x)[0] == '禁止' for x in ('manufacture', 'import')): s = '锁死'
            out[st] = s
        return out
    def ban_pop(sn): return round(sum(P[s] for s, v in sn.items() if v == '禁止') / tot * 100, 1)
    # 关键日：任一原型、任一州在该日变色
    key = []
    for i in range(1, len(days)):
        ch = []
        for a in arcs:
            s0, s1 = snap(a, days[i - 1]), snap(a, days[i])
            for st in P:
                if s0[st] != s1[st]: ch.append(dict(a=a['id'], st=st, f=s0[st], t=s1[st]))
        if ch:
            why = sorted({c['id'] for c in cons if c.get('effective_from') == days[i]})
            key.append(dict(date=days[i], n=len(ch), states=sorted({c['st'] for c in ch}), arcs=sorted({c['a'] for c in ch}, key=lambda x: int(x[1:])), cons=why,
                            what=[f"{names.get(c['jurisdiction'], c['jurisdiction'])}：{c.get('condition_label') or c.get('note') or FAM.get(c['family'], '')}（{'、'.join(c['actions'])}）" for c in cons if c['id'] in why]))
    # 十款原型 × 关键日 禁售人口（Python 侧用引擎函数算）
    cps = [today] + [k['date'] for k in key]
    ten = []
    for a in arcs:
        row = dict(id=a['id'], label=a['label'], fed=R['sellability']['rows'][[r['id'] for r in R['sellability']['rows']].index(a['id'])]['federal'][0], cells=[])
        prev = None
        for d in cps:
            sn = snap(a, d); n = sum(1 for v in sn.values() if v == '禁止'); bp = ban_pop(sn)
            lk = sum(1 for v in sn.values() if v == '锁死'); row['cells'].append(dict(d=d, pop=bp, n=n, lock=lk, delta=None if prev is None else n - prev)); prev = n
        ten.append(row)
    pairs = []
    for x, y, what in (('A1', 'A2', '只差“有没有提交申请”'), ('A2', 'A3', '只差“口味＋灌装地”'), ('A4', 'A5', '只差“烟弹电池能不能充”')):
        ax = next(a for a in arcs if a['id'] == x); ay = next(a for a in arcs if a['id'] == y)
        pairs.append(dict(x=x, y=y, what=what, now=[ban_pop(snap(ax, today)), ban_pop(snap(ay, today))], last=[ban_pop(snap(ax, cps[-1])), ban_pop(snap(ay, cps[-1]))], last_d=cps[-1]))
    # 名录计数（按“某日在执行”）
    dirc = [c for c in cons if c['family'] == 'directory']
    def ndir(d): return sorted(c['jurisdiction'] for c in dirc if PL._active(c.get('effective_from'), d))
    dcount = [dict(d=d, n=len(ndir(d)), pop=round(sum(P[s] for s in ndir(d)) / tot * 100, 1)) for d in cps]
    drows = R['diffusion']['directory']['rows']
    REC = R.get('recursion') or {}
    texts = yaml.safe_load(open(f'{SKILL}/references/mi08/map_texts.yaml', encoding='utf-8'))
    presets = [dict(id=a['id'], label=a['label'], cfg=dict(flavor=a['flavor'], fda_status=a['fda_status'], fill_origin=a['fill_origin'], struct=struct_key(a), presentation=a['presentation'], access_control=a.get('access_control', 'none'))) for a in arcs]
    DATA = dict(today=today, end=end, days=days, cons=cons, pop=P, names=names, tiles=tiles, structs={k: v[1] for k, v in STRUCTS.items()}, toggles=TOGGLES,
                presets=presets, fed=C['federal'], layer=REC.get('state_layer', {}), fam=FAM, legend=texts['legend'])
    return R, DATA, dict(key=key, ten=ten, cps=cps, pairs=pairs, dcount=dcount, drows=drows, rec=REC, texts=texts, arcs=arcs, snap=snap)

BASE_CSS = '''
:root{--ink:#1f2328;--mut:#6b7078;--line:#e3e1dc;--bg:#faf9f6;--card:#fff;--acc:#24476b}
*{box-sizing:border-box}body{margin:0;font:15px/1.6 -apple-system,"PingFang SC","Noto Sans CJK SC","Microsoft YaHei",sans-serif;color:var(--ink);background:var(--bg)}
header{padding:28px 32px 18px;border-bottom:1px solid var(--line);background:#fff}header .k{font-size:12px;letter-spacing:.08em;color:var(--mut)}header h1{margin:6px 0 4px;font-size:26px}
header p{margin:0;color:var(--mut)}nav{position:sticky;top:0;background:#fff;border-bottom:1px solid var(--line);padding:8px 32px;z-index:5;display:flex;gap:18px;flex-wrap:wrap;font-size:13px}nav a{color:var(--acc);text-decoration:none}
main{max-width:1180px;margin:0 auto;padding:8px 24px 60px}section{margin:34px 0}h2{font-size:21px;margin:0 0 6px}h2 small{font-size:12px;color:var(--mut);margin-left:8px;letter-spacing:.06em}
.lead{color:var(--mut);margin:0 0 14px}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
table{border-collapse:collapse;width:100%;font-size:13px;background:#fff}th,td{border-bottom:1px solid var(--line);padding:7px 8px;text-align:left;vertical-align:top}th{background:#f3f1ec;font-weight:600}
details{background:#fff;border:1px solid var(--line);border-radius:10px;padding:10px 14px;margin:8px 0}summary{cursor:pointer;font-weight:600}
'''
WIDGET_CSS = '''
.mv{--mv-ok:var(--c-ok,#2e7d4f);--mv-cond:var(--c-cond,#c8901a);--mv-lock:#e2701a;--mv-und:var(--c-unk,#8c887c);--mv-ban:var(--c-ban,#c0392b);--mv-line:var(--line,#e3e1dc);--mv-mut:var(--muted,#6b7078);--mv-acc:var(--primary,#24476b)}
.mv .grid6{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px}.mv .card b.t{display:block;margin-bottom:4px}
.mv .pair{display:flex;align-items:baseline;gap:10px;font-size:28px;font-weight:600;flex-wrap:wrap}.mv .pair span{font-size:13px;color:var(--mv-mut);font-weight:400}
.mv .tg{display:flex;flex-wrap:wrap;gap:6px;margin:4px 0 10px}.mv .tg .lab{width:86px;font-size:13px;color:var(--mv-mut);padding-top:5px}
.mv .tg button,.mv .presets button{border:1px solid var(--mv-line);background:var(--card,#fff);color:inherit;border-radius:16px;padding:4px 11px;font-size:13px;cursor:pointer}
.mv .tg button.on,.mv .presets button.on{background:var(--mv-acc);color:#fff;border-color:var(--mv-acc)}.mv .presets{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px}
.mv .mapwrap{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(280px,1fr);gap:16px}@media(max-width:860px){.mv .mapwrap{grid-template-columns:1fr}}
.mv #map{display:grid;grid-template-columns:repeat(13,1fr);gap:4px;max-width:680px}.mv .tile{aspect-ratio:1;border-radius:6px;display:flex;flex-direction:column;align-items:center;justify-content:center;font-size:12px;font-weight:600;color:#fff;cursor:pointer;border:2px solid transparent}
.mv .tile small{font-weight:400;font-size:10px;opacity:.9}.mv .tile.sel{border-color:var(--ink,#1f2328)}
.mv .s-可售{background:var(--mv-ok)}.mv .s-有条件{background:var(--mv-cond)}.mv .s-锁死{background:var(--mv-lock)}.mv .s-未定{background:var(--mv-und)}.mv .s-禁止{background:var(--mv-ban)}.mv .s-无{background:#d9d6cf;color:#555}
.mv .legend{display:flex;flex-wrap:wrap;gap:12px;font-size:12px;color:var(--mv-mut);margin:8px 0}.mv .legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:4px;vertical-align:-2px}
.mv .slider{display:flex;align-items:center;gap:10px;margin:8px 0}.mv .slider input{flex:1}.mv .date{font-weight:600;min-width:120px}.mv .ticks{display:flex;flex-wrap:wrap;gap:6px;font-size:12px}.mv .ticks button{border:none;background:var(--card2,#eeece7);color:inherit;border-radius:10px;padding:2px 8px;cursor:pointer}
.mv .sum{display:flex;gap:10px;margin:6px 0 10px;flex-wrap:wrap}.mv .sum div{flex:1;min-width:120px;background:var(--card,#fff);border:1px solid var(--mv-line);border-radius:8px;padding:8px;text-align:center}.mv .sum b{display:block;font-size:20px}
.mv .fed{font-size:13px;padding:8px 10px;border-radius:8px;background:var(--card2,#f3efe6);margin-bottom:8px}.mv #detail h3{margin:0 0 6px}.mv #detail ul{padding-left:18px;margin:6px 0}
.mv td.num{text-align:right;font-variant-numeric:tabular-nums}.mv td.h1{background:rgba(214,69,61,.08)}.mv td.h2{background:rgba(214,69,61,.18)}.mv td.h3{background:rgba(214,69,61,.32)}
.mv .tl{border-left:3px solid var(--mv-acc);padding-left:14px}.mv .tl .d{font-weight:600;margin-top:12px}.mv .tl ul{margin:4px 0}.mv .foot{font-size:12px;color:var(--mv-mut)}
.mv .badge{display:inline-block;font-size:11px;padding:1px 6px;border-radius:8px;background:var(--card2,#eeece7);margin-left:4px}
'''
CSS = BASE_CSS + WIDGET_CSS

JS = r'''
const D = JSON.parse(document.getElementById('data').textContent);
const RANK = {'可售':0,'有条件':1,'未定':2,'禁止':3};
// —— 与 policy_layer.eval_state 逐行对应 ——
function active(eff, day){ return eff === 'current' || (eff !== null && eff !== undefined && eff <= day); }
function match(a, cond, logic){ if(!cond) return false; const ks = Object.keys(cond); if(!ks.length) return false;
  const hits = ks.map(k => cond[k].indexOf(a[k]) >= 0); return logic === 'either' ? hits.some(x=>x) : hits.every(x=>x); }
function evalState(a, st, day, action){ action = action || 'retail'; const out = [];
  for(const c of D.cons){ if(c.jurisdiction !== st || c.kind === 'note' || (c.actions||[]).indexOf(action) < 0) continue;
    if(!active(c.effective_from, day)) continue; if(c.unless && match(a, c.unless)) continue;
    if(c.kind === 'gate'){ const s = c.allow_fda.indexOf(a.fda_status) >= 0 ? '有条件' : '禁止'; out.push([c.id, s, s === '有条件' ? c.condition_label : '不具备名录资格']); }
    else if(c.kind === 'condition'){ if(match(a, c.when)) out.push([c.id, '有条件', c.condition_label]); }
    else if(c.kind === 'prohibit'){ const amb = c.ambiguous_if && Object.keys(c.ambiguous_if).some(k => c.ambiguous_if[k].indexOf(a[k]) >= 0);
      if(amb) out.push([c.id, '未定', '属性待核，无法判定']); else if(match(a, c.when, c.logic || 'all')) out.push([c.id, '禁止', c.note || '']); } }
  let s = '可售'; for(const o of out) if(RANK[o[1]] > RANK[s]) s = o[1]; return [s, out]; }
function cell(a, st, day){ const r = evalState(a, st, day); let s = r[0], why = r[1].slice();
  if(s !== '禁止'){ for(const act of ['manufacture','import']){ const m = evalState(a, st, day, act); if(m[0] === '禁止'){ s = '锁死'; why = why.concat(m[1].map(x => [x[0], '锁死', act === 'manufacture' ? '禁止为该州制造' : '禁止进口到该州'])); } } }
  return [s, why]; }
window.__evalState = evalState; window.__cell = cell;
// —— 交互 ——
let cfg = Object.assign({}, D.presets[0].cfg), day = D.today, sel = null, mode = 'product';
const toArch = c => Object.assign({flavor:c.flavor, fda_status:c.fda_status, fill_origin:c.fill_origin, presentation:c.presentation, access_control:c.access_control||'none'}, D.structs[c.struct]);
const T0 = Date.parse(D.today), T1 = Date.parse(D.end), DAY = 864e5;
const iso = t => new Date(t).toISOString().slice(0,10);
function buildUI(){ const P = document.getElementById('presets');
  D.presets.forEach(p => { const b = document.createElement('button'); b.textContent = p.id; b.title = p.label; b.onclick = () => { cfg = Object.assign({}, p.cfg); draw(); }; b.dataset.id = p.id; P.appendChild(b); });
  const T = document.getElementById('toggles');
  D.toggles.forEach(([k, lab, opts]) => { const row = document.createElement('div'); row.className = 'tg'; row.innerHTML = '<span class="lab">'+lab+'</span>';
    opts.forEach(([v, l]) => { const b = document.createElement('button'); b.textContent = l; b.dataset.k = k; b.dataset.v = v; b.onclick = () => { cfg[k] = v; if(k !== 'struct') cfg.access_control = cfg.access_control || 'none'; draw(); }; row.appendChild(b); });
    T.appendChild(row); });
  const M = document.getElementById('map'); M.style.gridTemplateRows = 'repeat(8, auto)';
  Object.keys(D.tiles).forEach(st => { const [c, r] = D.tiles[st]; const t = document.createElement('div'); t.className = 'tile'; t.id = 't-'+st; t.style.gridColumn = c+1; t.style.gridRow = r+1;
    t.innerHTML = st+'<small></small>'; t.onclick = () => { sel = st; draw(); }; M.appendChild(t); });
  const S = document.getElementById('slider'); S.max = Math.round((T1 - T0) / DAY); S.oninput = () => { day = iso(T0 + S.value * DAY); draw(); };
  const K = document.getElementById('ticks'); D.days.forEach(d => { const b = document.createElement('button'); b.textContent = d; b.onclick = () => { day = d; S.value = Math.round((Date.parse(d) - T0) / DAY); draw(); }; K.appendChild(b); });
  document.querySelectorAll('[data-mode]').forEach(b => b.onclick = () => { mode = b.dataset.mode; draw(); });
}
function draw(){ const a = toArch(cfg); const tot = Object.values(D.pop).reduce((x,y)=>x+y,0); const cnt = {}, pp = {};
  document.querySelectorAll('.tg button').forEach(b => b.classList.toggle('on', cfg[b.dataset.k] === b.dataset.v));
  document.querySelectorAll('.presets button').forEach(b => { const p = D.presets.find(x => x.id === b.dataset.id); b.classList.toggle('on', Object.keys(p.cfg).every(k => p.cfg[k] === cfg[k])); });
  document.querySelectorAll('[data-mode]').forEach(b => b.classList.toggle('on', b.dataset.mode === mode));
  document.getElementById('date').textContent = day;
  Object.keys(D.tiles).forEach(st => { const t = document.getElementById('t-'+st); let s, lab = '';
    if(mode === 'product'){ s = D.pop[st] === undefined ? '无' : cell(a, st, day)[0]; cnt[s] = (cnt[s]||0) + 1; pp[s] = (pp[s]||0) + (D.pop[st]||0); }
    else { const L = D.layer[st]; s = L ? (L.unauth_share >= 45 ? '禁止' : L.unauth_share >= 30 ? '锁死' : L.unauth_share >= 15 ? '有条件' : '可售') : '无'; lab = L ? Math.round(L.unauth_share)+'%' : '—'; }
    t.className = 'tile s-'+s + (sel === st ? ' sel' : ''); t.querySelector('small').textContent = lab; });
  const f = D.fed[a.fda_status]; document.getElementById('fed').innerHTML = '<b>联邦（对所有州相同）：</b>'+f[0]+' — '+f[1];
  const pct = s => (100 * (pp[s]||0) / tot).toFixed(1);
  document.getElementById('sum').innerHTML = mode === 'product' ? ['可售','有条件','锁死','禁止'].map(s => '<div><b>'+(cnt[s]||0)+'</b>'+s+' 州 · '+pct(s)+'% 人口</div>').join('') : '<div>颜色＝跟踪渠道非授权品牌金额份额（2026-07—09）：≥45% 红、30—45% 橙、15—30% 黄、&lt;15% 绿；灰＝无数据</div>';
  const det = document.getElementById('detail');
  if(!sel){ det.innerHTML = '<p class="foot">点地图上的州，查看命中的约束、状态与出处。</p>'; return; }
  const [s, why] = cell(a, sel, day); const L = D.layer[sel];
  const rows = why.length ? '<ul>'+why.map(w => { const c = D.cons.find(x => x.id === w[0]) || {}; return '<li><b>'+w[1]+'</b> · '+(D.fam[c.family]||'')+'：'+(w[2]||c.condition_label||'')+'<br><span class="foot">'+w[0]+' · 生效 '+(c.effective_from||'')+' · 出处 '+(c.refs||'')+'</span></li>'; }).join('')+'</ul>' : '<p>州层没有额外限制。</p>';
  const future = D.days.filter(d => d > day).map(d => [d, cell(a, sel, d)[0]]).filter((x, i, arr) => i === 0 ? x[1] !== s : x[1] !== arr[i-1][1]);
  det.innerHTML = '<h3>'+(D.names[sel]||sel)+' <span class="badge">'+s+'</span></h3><p class="foot">'+day+' · 人口占比 '+(100*(D.pop[sel]||0)/tot).toFixed(1)+'%'+(L ? ' · 跟踪渠道金额占全国 '+L.usd_share+'%，非授权品牌份额 '+L.unauth_share+'%' : '')+'</p>'+rows+
    (future.length ? '<p class="foot">之后会变：'+future.map(x => x[0]+' → '+x[1]).join('；')+'</p>' : '<p class="foot">到 2028 年底不再变化。</p>'); }
buildUI(); draw();
'''

def page(R, DATA, X, formal=False):
    key, ten, cps, pairs, dcount, drows, REC, TX = X['key'], X['ten'], X['cps'], X['pairs'], X['dcount'], X['drows'], X['rec'], X['texts']
    names = DATA['names']; S = []
    # 00 结论
    exp = {e['id']: e for e in R['exposure']}; m4 = R['mi04']['structure']
    a2_now, a3_now = pairs[1]['now']; last = cps[-1]
    concl = [
        ('最好卖的结构配水果味：禁售面已定型', f'一体整机占批发已映射销量 {m4["one_piece"]["st"]:.0f}%、门店 {m4["one_piece"]["fm"]:.0f}%。水果味＋中国灌装的在审版本（A2）今天在 {a2_now}% 人口的州禁售，{last} 为 {pairs[1]["last"][0]}%。'),
        ('只改口味和灌装地，州层几乎全开', f'同一结构换成烟草味＋非中国灌装（A3）：今天 {a3_now}%，{last} 为 {pairs[1]["last"][1]}%（只剩结构限制州）。'),
        ('加州看烟弹里那颗小电池', f'双电池分体：烟弹电池不可充（A4）{last} 禁售人口 {pairs[2]["last"][0]}%；改成底座可充（A5）{pairs[2]["last"][1]}%。'),
        ('名录正在变成常态，但执行强度差别很大', f'今天在执行 {dcount[0]["n"]} 州（{dcount[0]["pop"]}% 人口），{cps[-1]} 前 {dcount[-1]["n"]} 州（{dcount[-1]["pop"]}%）。跟踪渠道里，威斯康星生效后非授权品牌份额净降约 39 个百分点，北卡几乎没变。' if REC else ''),
        ('“在哪灌装”是产品设计问题', '得州禁止中国调配、灌装或包装的预灌产品；硬件产地本身不被一概禁止。'),
        ('联邦“在审＝低优先”有被推翻的风险', '头部企业已按 2026-05 执法优先指南上市口味烟弹；同一指南正被公共卫生组织起诉。' if REC else '在审只是执法低优先，不是授权。'),
    ]
    if not formal: S.append(('s0', '六句结论', 'KEY POINTS', '数字由可售矩阵与执行强度数据实时计算。', '<div class="grid6">' + ''.join(f'<div class="card"><b class="t">{i}. {H(t)}</b>{H(b)}</div>' for i, (t, b) in enumerate(concl, 1) if b) + '</div>'))
    # 01 地图
    S.append(('s1', '地图：产品 × 州 × 时间', 'THE MAP', '先选产品（十款原型或五个开关），再拖时间，最后点州看命中的约束与出处。颜色由页面内判定函数读取同一份约束记录算出，与引擎逐格一致。联邦状态对所有州相同，单列在地图上方。',
              '<div class="presets" id="presets"></div><div id="toggles"></div><div class="tg"><span class="lab">地图显示</span><button data-mode="product">我的产品能不能卖</button><button data-mode="layer">跟踪渠道非授权份额</button></div>'
              + '<div class="slider"><span class="date" id="date"></span><input type="range" id="slider" min="0" value="0"></div><div class="ticks" id="ticks"></div>'
              + '<div class="legend">' + ''.join(f'<span><i class="s-{k}"></i>{k}：{H(v)}</span>' for k, v in DATA['legend'].items()) + '<span><i class="s-无"></i>灰：无人口权重或无数据</span></div>'
              + '<div class="mapwrap"><div><div class="fed" id="fed"></div><div class="sum" id="sum"></div><div id="map"></div></div><div class="card" id="detail"></div></div>'))
    # 02 三组对比 + 十款
    pc = ''.join(f'<div class="card"><b class="t">{p["x"]} → {p["y"]}：{H(p["what"])}</b><div class="pair">{p["now"][0]}% → {p["now"][1]}% <span>今天禁售人口</span></div><div class="pair">{p["last"][0]}% → {p["last"][1]}% <span>{p["last_d"]}</span></div></div>' for p in pairs)
    def heat(v): return 'h3' if v >= 30 else 'h2' if v >= 10 else 'h1' if v > 0 else ''
    rows = ''.join('<tr><td><b>' + r['id'] + '</b> ' + H(r['label']) + f'<br><span class="foot">联邦：{H(r["fed"])}</span></td>' + ''.join(f'<td class="num {heat(c["pop"])}"><b>{c["pop"]}%</b><br><span class="foot">{c["n"]} 州' + ('' if not c['delta'] else f'（{c["delta"]:+d}）') + (f' · 锁死 {c["lock"]}' if c['lock'] else '') + '</span></td>' for c in r['cells']) + '</tr>' for r in ten)
    hdr = '<tr><th>原型产品</th>' + ''.join(f'<th>{d}</th>' for d in cps) + '</tr>'
    ex_rows = ''.join(f'<tr><td><b>{e["id"]}</b> {H(e["label"])}</td><td class="num">{e["ban_pop"]}%</td><td class="num">{e["st_exposed"]}%</td><td class="num">{e["fm_exposed"] if e["fm_exposed"] is not None else "—"}%</td></tr>' for e in R['exposure'])
    S.append(('s2', '十款原型：只差一个变量，结果天差地别', 'A1—A10', '大字＝禁售州人口占全国比例；小字＝禁售州数（括号为比上一个关键日增减）；“锁死”＝零售仍可但已禁止为该州制造或进口。列只取会改变结果的关键日。',
              f'<div class="grid6">{pc}</div><h3>十款对照</h3><table>{hdr}{rows}</table>'
              + f'<details><summary>暴露度（结构份额 × 禁售人口，{cps[-1]}）</summary><p class="foot">{H(R["mi04"]["meta"])}。用于排序，不是销量预测；假设各州人均用量相同。真实州级金额见“各州与执行”。</p><table><tr><th>原型</th><th>禁售人口</th><th>批发暴露</th><th>门店暴露</th></tr>{ex_rows}</table></details>'))
    # 03 关键日
    tl = ''.join(f'<div class="d">{k["date"]}<span class="badge">{len(k["states"])} 州 · {len(k["arcs"])} 款原型变色</span></div><ul>' + ''.join(f'<li>{H(w)}</li>' for w in k['what']) + f'</ul><p class="foot">影响原型：{"、".join(k["arcs"])}；州：{"、".join(names.get(s, s) for s in k["states"])}</p>' for k in key)
    S.append(('s3', f'时间轴：只有 {len(key)} 个日子改变“能不能卖”', 'TIMELINE', '由代码筛选：可售矩阵在该日至少一格变色才列入。完整日历见正式报告。', f'<div class="tl">{tl}</div>'))
    # 04 各州与执行
    st_tab = ''.join(f'<tr><td>{names.get(r["state"], r["state"])} {r["state"]}</td><td>{H(r.get("enacted") or "")}</td><td>{H({"current": "现行（日期待核）"}.get(r.get("gate_from"), r.get("gate_from") or "未定"))}</td><td>{ {"mgo_or_pending": "MGO 或在审", "mgo_only": "仅 MGO", "unknown": "待核"}.get(r.get("eligibility"), r.get("eligibility") or "") }</td><td>{ {"in_effect": "在执行", "scheduled": "已排期", "enacted_not_in_effect": "成法未执行", "candidate": "候选待核"}.get(r["status"], r["status"]) }</td><td class="foot">{H(r.get("note") or "")}</td></tr>' for r in drows)
    enf = ''
    if REC:
        enf = ('<h3>执行强度：目录法生效前后（跟踪渠道）</h3><p class="foot">' + H(REC['enforcement']['note']) + '</p><table><tr><th>州</th><th>执行月</th><th>前</th><th>后</th><th>对照组变化</th><th>净效应</th></tr>'
               + ''.join(f'<tr><td>{H(x["state"])}</td><td>{x["gate"]}</td><td class="num">{x["pre"]}%</td><td class="num">{x["post"]}%</td><td class="num">{x["control_pp"]:+.1f}</td><td class="num"><b>{x["did_pp"]:+.1f}</b></td></tr>' for x in REC['enforcement']['rows']) + '</table>'
               + '<h3>真实州级暴露（跟踪渠道金额）</h3><p class="foot">' + H(REC['exposure']['note']) + '</p><table><tr><th>州组</th><th>州数</th><th>占跟踪渠道金额</th><th>组内非授权份额</th><th>非授权金额（3 期，百万美元）</th></tr>'
               + ''.join(f'<tr><td>{H(x["group"])}</td><td class="num">{x["states"]}</td><td class="num">{x["usd_share"]}%</td><td class="num">{x["unauth_share_in_group"]}%</td><td class="num">{x["unauth_usd_m_3mo"]}</td></tr>' for x in REC['exposure']['groups']) + '</table>')
    S.append(('s4', '各州与执行：名录写在纸上 vs 真正在查', 'STATES', '名录州按“某日在执行”计数：' + '；'.join(f'{x["d"]} {x["n"]} 州（{x["pop"]}%）' for x in dcount) + '。',
              f'<table><tr><th>州</th><th>成法</th><th>门槛生效</th><th>资格</th><th>状态</th><th>备注</th></tr>{st_tab}</table>{enf}'))
    # 05 准备 + 坑 + 预测
    imp = R['implications']; acts = ''
    try:
        b1 = imp.get('design_space') or []
        acts = ''.join(f'<div class="card"><b class="t">{H(x["id"])} {H(x["title"])}</b><b>可以：</b>{H(x.get("allowed", ""))}<br><b>不能：</b>{H(x.get("excluded", ""))}<br><b>动作：</b>{H("；".join(x.get("design_moves", [])))}<p class="foot">约束：{H("、".join(x.get("constraints", [])))}；未定：{H(x.get("open", ""))}</p></div>' for x in b1)
    except Exception: acts = ''
    back = ''.join(f'<li><b>{k["date"]} 之前</b>：' + '；'.join(H(w) for w in k['what'][:4]) + '</li>' for k in key)
    pits = ''.join(f'<li><b>“{H(a)}”</b>：{H(b)}</li>' for a, b in TX['pitfalls'])
    preds = ''.join(f'<li><b>{x["id"]}</b> {H(x["claim"])}<br><span class="foot">检查：{H(x["check"])}；判定：{H(x["criterion"])}</span></li>' for x in REC.get('predictions', []))
    S.append(('s5', '怎么准备：倒排表与常见误读', 'WHAT TO DO', '倒排表直接由关键日生成；设计边界见“产品含义”。' if formal else '倒排表直接由关键日生成；设计边界详见正式报告“产品含义”。',
              (f'<h3>合规设计空间</h3><div class="grid6">{acts}</div>' if acts and not formal else '') + f'<h3>倒排表</h3><ul>{back}</ul><h3>七个常见误读</h3><ul>{pits}</ul>' + (f'<h3>可检验预测</h3><ul>{preds}</ul>' if preds and not formal else '')))
    gl = ''.join(f'<tr><td><b>{H(a)}</b></td><td>{H(b)}</td></tr>' for a, b in TX['glossary'])
    S.append(('s6', '术语与口径', 'GLOSSARY', '', f'<table>{gl}</table><p class="foot">人口为州层代理权重，不等于销量；候选州（GA、IN、KY）不进入矩阵、地图上为可售色但不代表无监管。校验只证明格式与可追溯，不证明法律解释正确；最终合规决策请咨询执业律师。</p>'))
    return S

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run', required=True); ap.add_argument('--tiles', required=True); ap.add_argument('--out', required=True); ap.add_argument('--check', action='store_true')
    a = ap.parse_args()
    R, DATA, X = build(a.run, a.tiles)
    S = page(R, DATA, X)
    nav = ''.join(f'<a href="#{i}">{t}</a>' for i, t, *_ in S)
    body = ''.join(f'<section id="{i}"><h2>{H(t)}<small>{e}</small></h2>' + (f'<p class="lead">{l}</p>' if l else '') + b + '</section>' for i, t, e, l, b in S)
    parity = ''
    if a.check:
        ok, n, bad = parity_check(R, DATA, X)
        parity = f'页面判定与引擎逐格比对：{n - len(bad)}/{n} 一致'; R.setdefault('qa', []).append({'id': 'MAP-PARITY', 'ok': ok, 'msg': parity})
        if not ok: raise SystemExit(f'地图判定与引擎不一致：{bad[:5]}')
    doc = f'''<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>美国电子烟政策 · 地图版</title><style>{CSS}</style></head><body>
<header><div class="k">MI08 · 政策 → 产品 · 地图版（按州读）</div><h1>哪个产品、在哪个州、从哪天起还能不能卖</h1><p>与正式报告同一份运行数据（政策截点 {H(R["snapshot"]["as_of"])}，运行 {H(R["today"])}{"；近期更新 " + H(X["rec"].get("updated")) if X["rec"] else ""}）。逐法档案、条款原文与校验见正式报告。</p></header>
<nav>{nav}</nav><main class="mv">{body}<p class="foot">{H(parity)} · 由 mi08-policy-expert/render_map.py 生成</p></main>
{tail(DATA)}</body></html>'''
    open(a.out, 'w', encoding='utf-8').write(doc); print(a.out, len(doc), parity)

def tail(DATA):
    return '<script type="application/json" id="data">' + json.dumps(DATA, ensure_ascii=False).replace('</', '<\\/') + '</script><script>' + JS + '</script>'

def parity_check(R, DATA, X):
    """用 node 运行页面里的判定函数，逐格对照 Python 引擎（10 原型 × 全部断点 × 51 州 × 零售/制造/进口）。"""
    arcs = X['arcs']; js = JS.split('// —— 交互 ——')[0]
    tests = [dict(a=a['id'], arch=a, d=d) for a in arcs for d in DATA['days']]
    exp = {}
    for t in tests:
        for st in DATA['pop']:
            for act in ('retail', 'manufacture', 'import'):
                s, w = PL.eval_state(t['arch'], DATA['cons'], st, t['d'], act); exp[f"{t['a']}|{t['d']}|{st}|{act}"] = [s, [list(x) for x in w]]
    src = 'const D = ' + json.dumps(DATA, ensure_ascii=False) + ';\n' + js.replace("const D = JSON.parse(document.getElementById('data').textContent);", '').replace('window.__evalState = evalState; window.__cell = cell;', '') + \
          '\nconst T = ' + json.dumps([[t['a'], t['arch'], t['d']] for t in tests], ensure_ascii=False) + ';const out = {};\nfor(const [id,a,d] of T) for(const st of Object.keys(D.pop)) for(const act of ["retail","manufacture","import"]) out[id+"|"+d+"|"+st+"|"+act] = evalState(a, st, d, act);\nprocess.stdout.write(JSON.stringify(out));'
    with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False, encoding='utf-8') as f: f.write(src); p = f.name
    got = json.loads(subprocess.run(['node', p], capture_output=True, text=True, check=True).stdout)
    bad = [k for k in exp if exp[k] != got.get(k)]
    return not bad, len(exp), bad

if __name__ == '__main__': main()
