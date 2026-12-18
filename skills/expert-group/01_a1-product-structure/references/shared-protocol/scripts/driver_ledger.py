#!/usr/bin/env python3
"""Order-of-magnitude driver/holding ledger following the shared physics skeleton.

Usage: driver_ledger.py PARAMS.json --out LEDGER.json
PARAMS gives named scenarios. Each term records formula, inputs, result and source ids.
Values are magnitudes for ranking mechanisms, never design limits or validated windows.
The leak instance terms are built in; other CTQs supply their own term functions.
"""
import argparse, json, math
from pathlib import Path

P0 = 101.325  # kPa

def baro(h):  # ISA troposphere, kPa
    return P0 * (1 - 2.25577e-5 * h) ** 5.25588

def thermal_rigid(T0, T1):
    return P0 * (T1 - T0) / (T0 + 273.15)

def thermal_liquid(T0, T1, VL, Vg, beta):
    dV = beta * VL * (T1 - T0)
    if dV >= Vg:
        return float('inf')
    return P0 * ((T1 + 273.15) / (T0 + 273.15)) * Vg / (Vg - dV) - P0

def capping(dV, Vg):
    return P0 * dV / (Vg - dV)

def displaced(Vg, p1):
    return Vg * (P0 / p1 - 1)

def laplace(gamma_mN, theta_deg, r_um, B=1.0):
    return 2 * B * gamma_mN * 1e-3 * math.cos(math.radians(theta_deg)) / (r_um * 1e-6) / 1000  # kPa

def hydro(rho, h_m, a=9.81):
    return rho * a * h_m / 1000

def build(p):
    L = []
    def add(tid, slot, name, formula, inputs, value, unit, sources, rtype='theory', note=''):
        L.append({'term_id': tid, 'slot': slot, 'name': name, 'formula': formula, 'inputs': inputs,
                  'value': round(value, 3) if isinstance(value, float) and math.isfinite(value) else value,
                  'unit': unit, 'range_type': rtype, 'source_ids': sources, 'note': note})
    t = p['thermal']
    add('D-THERM-RIGID', 'D', '顶空热膨胀（刚性、忽略液体膨胀）', 'Δp=p0·ΔT/T0', t, thermal_rigid(t['T0'], t['T1']), 'kPa', ['T-IDEALGAS'])
    for Vg in t['Vg_list']:
        add(f'D-THERM-LIQ-Vg{Vg}', 'D', f'顶空热膨胀（含液体膨胀，Vg={Vg} mL）', 'p2=p0·(T2/T0)·Vg/(Vg−βV_LΔT)−p0',
            {**{k: t[k] for k in ['T0', 'T1', 'VL', 'beta']}, 'Vg': Vg}, thermal_liquid(t['T0'], t['T1'], t['VL'], Vg, t['beta']), 'kPa',
            ['T-IDEALGAS'], 'example', 'β为PG/VG典型量级（未取得原始数据，标example）；壁面柔顺会降低该值')
        add(f'C-DISP-THERM-Vg{Vg}', 'C', f'热致可置换液量（Vg={Vg} mL）', 'ΔV=βV_LΔT+Vg·(T1/T0−1)', {'Vg': Vg},
            t['beta'] * t['VL'] * (t['T1'] - t['T0']) + Vg * ((t['T1'] + 273.15) / (t['T0'] + 273.15) - 1), 'mL', ['T-IDEALGAS'], 'example',
            '液体膨胀项与Vg无关；无均压时外排上限')
    for name, pa, src in [('客舱最低压力', p['cabin_kPa'], ['P-CABIN']), ('PMI方法降压', p['pmi_kPa'], ['P-PMI2016']),
                          (f"海拔{p['alt_m']} m", baro(p['alt_m']), ['P-ASTM6653', 'T-IDEALGAS'])]:
        add('D-PAMB-' + str(round(pa)), 'D', f'外压下降：{name}', 'Δp=p0−p1', {'p1_kPa': round(pa, 1)}, P0 - pa, 'kPa', src)
        for Vg in t['Vg_list']:
            add(f'C-DISP-{round(pa)}-Vg{Vg}', 'C', f'可置换液量：{name}，Vg={Vg} mL', 'ΔV=Vg·(p0/p1−1)', {'p1_kPa': round(pa, 1), 'Vg': Vg},
                displaced(Vg, pa), 'mL', src, 'theory', '无均压、无保持时的上限；有保持阈值时更小')
    c = p['capping']
    add('D-CAP', 'D', '压装/封口压缩', 'Δp≈p0·ΔV/(Vg−ΔV)', c, capping(c['dV'], c['Vg']), 'kPa', ['T-IDEALGAS'], 'example')
    h = p['hydro']
    add('D-HYDRO', 'D', f"液柱静压 h={h['h_m']*100:.0f} cm", 'ρgh', h, hydro(h['rho'], h['h_m']), 'kPa', ['T-HYDRO'])
    i = p['inertia']
    add('D-INERTIA', 'D', f"跌落惯性压 {i['g']} g，h={i['h_m']*100:.0f} cm", 'ρ·a·h', i, hydro(i['rho'], i['h_m'], 9.81 * i['g']), 'kPa', ['T-HYDRO'], 'example', '持续时间≈冲击脉宽（毫秒）')
    w = p['wick']
    vals = [laplace(g, w['theta'], r) for g in w['gamma_mN'] for r in w['r_um']]
    add('H-WICK', 'H', '棉芯毛细保持压', 'Pc=2γcosθ/r_eff', w, [round(min(vals), 2), round(max(vals), 2)], 'kPa',
        ['T-LAPLACE', 'P-ST-DE', 'P-PG-CB'], 'example', 'r_eff与θ未实测，区间只用于量级比较')
    v = p['vent']
    vals = {f"θ={th}°,B={B}": round(-laplace(v['gamma_mN'], th, v['r_max_um'], B), 2) for th in v['theta_list'] for B in v['B_list']}
    add('H-VENT', 'H', '通气膜液体进入压（PG）', 'LEP=−2Bγcosθ/r_max', v, vals, 'kPa', ['P-LEP', 'P-GORE', 'P-PG-CB'], 'example',
        'θ<90°时LEP≤0，即被润湿后不再阻液')
    return L

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('params'); ap.add_argument('--out', required=True)
    a = ap.parse_args(); p = json.loads(Path(a.params).read_text())
    L = build(p)
    d = {x['term_id']: x['value'] for x in L}
    wick_hi = d['H-WICK'][1]
    drivers = {k: v for k, v in d.items() if k.startswith('D-') and isinstance(v, (int, float))}
    findings = {'drivers_exceeding_wick_max': sorted([k for k, v in drivers.items() if v > wick_hi]),
                'drivers_below_wick_min': sorted([k for k, v in drivers.items() if v < d['H-WICK'][0]])}
    Path(a.out).write_text(json.dumps({'schema': 'driver-ledger/1.0', 'p0_kPa': P0, 'params': p, 'terms': L, 'comparison': findings,
                                       'disclaimer': '量级台账，用于机理排序与试验设计；不是设计值或验证结论'}, ensure_ascii=False, indent=1))
    for x in L: print(x['term_id'], x['value'], x['unit'])
    print(json.dumps(findings, ensure_ascii=False))

if __name__ == '__main__':
    main()
