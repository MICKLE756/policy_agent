#!/usr/bin/env python3
"""render_deps.py - 从 dependencies.json 生成各技能 SKILL.md 中的“上下游依赖”段，并检查是否一致。

  render_deps.py block KEY                 打印某技能的依赖段（markdown）
  render_deps.py check ROOT [--write]      在 ROOT 下找各技能 SKILL.md，核对 <!-- deps:begin --> 与 <!-- deps:end --> 之间的内容；
                                           --write 时就地替换（没有标记的，插到第一个二级标题前）
  render_deps.py table                     打印全体依赖总表（markdown）
"""
import argparse, json, sys
from pathlib import Path

REG = Path(__file__).resolve().parents[1] / 'dependencies.json'
BEGIN, END = '<!-- deps:begin -->', '<!-- deps:end -->'


def load():
    return json.loads(REG.read_text(encoding='utf-8'))


def block(key, d=None):
    d = d or load(); S = d['skills']; s = S[key]
    nm = lambda k: S[k]['name']
    lines = [BEGIN, '## 上下游依赖（共享层 skill-dependencies/2.0，由 render_deps.py 生成，勿手改）', '',
             '第 %d 层，运行顺序第 %d 位。本技能负责：%s。' % (s['layer'], s['order'], '；'.join(s['owns'])), '']
    hard = s.get('hard') or []
    how = s.get('hard_or_waiver') or []
    if hard:
        lines.append('- **必读（缺了不能运行）**：' + '；'.join('%s（%s）' % (nm(e['from']), e['what']) for e in hard))
    if how:
        lines.append('- **必读，或记录放弃理由与批准人**：' + '；'.join('%s（%s）' % (nm(e['from']), e['what']) for e in how))
    if not hard and not how:
        lines.append('- **必读**：无。只用原始资料也能完整运行。')
    soft = s.get('soft') or []
    if soft:
        lines.append('- **有就读（缺了照常运行，相关结论标注依据不足）**：' + '；'.join(
            '%s（%s%s）' % (nm(e['from']), e['what'], '，只读上一轮' if e.get('prev_round') else '') for e in soft))
    wb = s.get('writeback') or []
    if wb:
        lines.append('- **回写提案（只在刷新轮被吸收）**：' + '；'.join('给%s（%s）' % (nm(e['to']), e['what']) for e in wb))
    users = sorted({k for k, v in S.items() for e in (v.get('hard') or []) + (v.get('hard_or_waiver') or []) + (v.get('soft') or []) if e['from'] == key},
                   key=lambda k: S[k]['order'])
    if users:
        lines.append('- **被谁读取**：' + '、'.join(nm(k) for k in users))
    lines += ['', '读取规则：同一轮内只读运行顺序在前的技能快照，并登记读了哪个快照、哪些字段、作何用途；标“只读上一轮”的只能读上一轮冻结快照。', END]
    return '\n'.join(lines)


def table(d=None):
    d = d or load(); S = d['skills']
    out = ['| 顺序 | 层 | 技能 | 必读 | 有就读 | 回写给 |', '|---|---|---|---|---|---|']
    for k, s in sorted(S.items(), key=lambda kv: kv[1]['order']):
        hard = [S[e['from']]['name'] for e in s.get('hard') or []] + [S[e['from']]['name'] + '（可放弃）' for e in s.get('hard_or_waiver') or []]
        soft = [S[e['from']]['name'] + ('（上一轮）' if e.get('prev_round') else '') for e in s.get('soft') or []]
        wb = [S[e['to']]['name'] for e in s.get('writeback') or []]
        out.append('| %d | %d | %s | %s | %s | %s |' % (s['order'], s['layer'], s['name'], '、'.join(hard) or '—', '、'.join(soft) or '—', '、'.join(wb) or '—'))
    return '\n'.join(out)


def skill_files(root, d):
    m = {}
    for k, s in d['skills'].items():
        for nm in [x.strip().split('（')[0].strip() for x in s['skill'].split('+')]:
            for p in Path(root).rglob('%s/SKILL.md' % nm):
                if '99_' in str(p): continue
                m.setdefault(k, []).append(p)
    return m


def check(root, write=False):
    d = load(); bad = []
    for k, paths in skill_files(root, d).items():
        want = block(k, d)
        for p in paths:
            s = p.read_text(encoding='utf-8')
            if BEGIN in s and END in s:
                cur = s[s.index(BEGIN): s.index(END) + len(END)]
                if cur != want:
                    bad.append(str(p))
                    if write: p.write_text(s.replace(cur, want), encoding='utf-8')
            else:
                bad.append(str(p))
                if write:
                    i = s.find('\n## ')
                    s = (s[:i + 1] + want + '\n\n' + s[i + 1:]) if i >= 0 else s + '\n\n' + want + '\n'
                    p.write_text(s, encoding='utf-8')
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    s = sp.add_parser('block'); s.add_argument('key')
    s = sp.add_parser('check'); s.add_argument('root'); s.add_argument('--write', action='store_true')
    sp.add_parser('table')
    a = ap.parse_args(argv)
    if a.cmd == 'block': print(block(a.key)); return 0
    if a.cmd == 'table': print(table()); return 0
    bad = check(a.root, a.write)
    print(json.dumps({'out_of_date': bad, 'written': a.write}, ensure_ascii=False, indent=1))
    return 0 if (a.write or not bad) else 1


if __name__ == '__main__':
    sys.exit(main())
