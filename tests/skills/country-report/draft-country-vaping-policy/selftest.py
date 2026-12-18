"""check_report.py 的本机自测，不调 API。

用法：
  python tests/skills/country-report/draft-country-vaping-policy/selftest.py            跑合成用例（应过 / 幻觉编号 / URL 不一致）
  python tests/skills/country-report/draft-country-vaping-policy/selftest.py 样稿.html  额外用样稿实测底账与引文解析（应零孤儿、URL 全一致）
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SCRIPTS = (Path(__file__).resolve().parents[4]
           / "skills" / "country-report" / "draft-country-vaping-policy" / "scripts")
sys.path.insert(0, str(SCRIPTS))
from check_report import parse_ledger, parse_srefs  # noqa: E402

CHECK = SCRIPTS / "check_report.py"

_SECTIONS = ("summary industry-baseline timeline inventory structure duty features "
             "execution outlook needs dossiers important-laws sources").split()
_KEYWORDS = ("核心结论 行业与市场基线 监管时间表 国家政策版图 合规产品结构 税收 营销 "
             "执法 跨法耦合 政策驱动产品需求 政策议题索引 重点法规独立档案 来源与研究边界").split()


def _template_script() -> str:
    """骨架一致性门：报告须逐字节包含模板 <script> 块（夹具照搬真实模板）。"""
    text = (SCRIPTS.parent / "assets" / "report_template.html").read_text(
        encoding="utf-8", errors="ignore")
    return "".join(f"<script>{b}</script>" for b in re.findall(r"<script>([\s\S]*?)</script>", text))


def _html(sref_href: str = "https://gov.uk/a", sref_label: str = "S1",
          ledger_url: str = "https://gov.uk/a") -> str:
    secs = "\n".join(f'<section class="report-section" id="{s}">{k}</section>'
                     for s, k in zip(_SECTIONS, _KEYWORDS))
    return (f"<html><body>{secs}"
            f'<p>正文结论<span class="sref-group"><a class="sref" href="{sref_href}"'
            f' target="_blank">{sref_label}</a></span></p>'
            f'<table class="ledger"><tr><td class="b">S1</td>'
            f'<td><a href="{ledger_url}">标题</a></td><td>机构</td><td>现行有效</td></tr>'
            f"</table>{_template_script()}</body></html>")


def _run(html: str, facts_n: int = 1) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "r.html").write_text(html, encoding="utf-8")
        (folder / "facts.json").write_text(json.dumps({"Facts": [
            {"fact_id": f"F{i:04d}", "source_id": "S1", "locator": f"L{i}", "quote": "原文句子"}
            for i in range(1, facts_n + 1)
        ]}, ensure_ascii=False), encoding="utf-8")
        done = subprocess.run([sys.executable, str(CHECK), str(folder / "r.html")],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        return done.returncode, (done.stdout + done.stderr).strip()


# 章体结构门合成 fixture：facts≥200 触发，13 章通用章体＋逐章特色组件全配（chapters.md 章体结构契约）
_SREF = '<a class="sref" href="https://gov.uk/a" target="_blank">S1</a>'
_SVG = ('<svg viewBox="0 0 100 100">' + "<text>x</text>" * 10 + "</svg>" + _SREF)  # 表达门：每张 ≥10 text
_H2 = "<h2>结论含 3 个数字</h2>"  # 表达门：01–09 章 h2 须含数字
_BAR = ('<div class="insight-bar"><div class="ib-row"><span class="ib-tag truth">关键洞察</span>判断</div>'
        '<div class="ib-row"><span class="ib-tag edge">应对重点</span>动作</div></div>')


def _deck(inner: str) -> str:
    """组件放进第一页，第二页留空（主图落点机检看第一张 sec-page）。"""
    return ('<div class="sec-pager"></div><div class="sec-deck">'
            f'<div class="sec-page active">{inner}</div><div class="sec-page"></div></div>')
_DENSITY = {"summary": 15, "industry-baseline": 8, "timeline": 12, "inventory": 20,
            "structure": 15, "duty": 10, "features": 8, "execution": 10, "outlook": 15,
            "needs": 15, "dossiers": 45, "important-laws": 30}


def _rich_html() -> str:
    kpis = "".join(
        f'<div class="kpi-card {color}"><div class="kpi-num">{num}</div>合法一次性税</div>'
        for color, num in (("emerald", "2ml"), ("amber", "£2.64"), ("crimson", "2027"), ("violet", "24%")))
    gate = ('<div class="mini-card"><h4>门槛</h4><ul><li><strong>2ml</strong>可充换弹补液</li></ul></div>')
    feats = {
        "summary": ('<div class="kpi-grid">' + kpis + "</div>"
                    '<div class="pillar-grid">' + '<div class="pillar-box">柱</div>' * 4
                    + "</div><table><thead><tr><th>常见误判</th><th>成文法精确边界</th>"
                      "<th>商业实质影响</th></tr></thead></table>"),
        "industry-baseline": ('<div class="grid-2">'
                              '<div class="chart-box"><div class="chart-title">图 B1｜设备迁移 3 年</div>'
                              + _SVG + '</div>'
                              '<div class="chart-box"><div class="chart-title">图 B2｜青少年 2 口径</div>'
                              + _SVG + "</div></div><table><tr><td>使用率复用一次性</td></tr></table>"),
        "timeline": ('<div class="chart-box"><div class="chart-title">图 T1｜距死线 15 天</div>'
                     + _SVG + '</div><div class="tl-grid">'
                     + '<div class="tl-card">生效过渡节点</div>' * 5 + "</div>"),
        "inventory": ('<div class="filter-bar"></div>'
                      '<table class="inv-filter-table"><tr data-cat="a"><td>辖区</td></tr></table>'
                      "<table></table>"),
        "structure": ('<div class="grid-3">' + gate * 3
                      + '</div><div class="drawer">深</div><table></table>'),
        "duty": ('<div class="chart-box"><div class="chart-title">图 D1｜税负 £2.64（2026-10 起）</div>'
                 + _SVG + '</div><div class="drawer">税标从量税额处罚</div><table></table>'),
        "features": ('<div class="grid-4">'
                     + '<div class="mini-card"><h4>广告</h4><ul><li>风味包装</li></ul></div>' * 4
                     + "</div>"),
        "execution": ('<div class="chart-box"><div class="chart-title">图 E1｜查获 227 万支（2026）</div>'
                      + _SVG + '</div><div class="drawer">执法试购处罚</div>'),
        "outlook": ('<div class="grid-3">'
                    + '<div class="mini-card"><h4>耦合</h4><p>情景推演趋势</p></div>' * 9
                    + "</div><table></table>"),
        "needs": ('<div class="chart-box"><div class="chart-title">图 N1｜清退 2 类</div>'
                  + _SVG + "</div>需求攻坚指标" + "需" * 1200 + "（原声库缺口）<table></table>"),
        "dossiers": ('<div class="filter-bar"></div>'
                     + ('<details class="drawer uk-topic-card" data-tgroup="t"><summary>卡</summary>'
                        + '<div class="enc-panel">板</div>' * 6 + "</details>") * 15
                     + "议" * 20000),  # 15 卡×6 面板（机检逐卡 ≥6，样稿七段制）
        "important-laws": "<details><summary>法</summary></details>" * 2,
        "sources": ('<table class="sources-filter-table"><tr><td class="b">S1</td>'
                    '<td><a href="https://gov.uk/a">底</a></td></tr></table>'),  # 筛选挂点
    }
    secs = "".join(
        f'<section class="report-section" id="{sid}">'
        f'{kw}{_H2}{_BAR}{_deck(feats.get(sid, ""))}{_SREF * _DENSITY.get(sid, 0)}</section>'
        for sid, kw in zip(_SECTIONS, _KEYWORDS))
    ledger = ('<table><tr><td class="b">S1</td><td><a href="https://gov.uk/a">标题</a></td>'
              '<td>机构</td><td>现行有效</td></tr></table>')
    return f"<html><body>{secs}{ledger}{_template_script()}</body></html>"


def _body_only(html: str, old: str, new: str) -> str:
    """只在正文部分替换（模板脚本块内也含 uk-topic-card/inv-filter-table 等 JS 字符串，不能误伤）。"""
    head, sep, tail = html.partition("<script>")
    return head.replace(old, new) + sep + tail


def _comments_only() -> str:
    secs = "\n".join(f'<section class="report-section" id="{s}"></section>' for s in _SECTIONS)
    notes = "\n".join(f"<!-- {k} -->" for k in _KEYWORDS)
    return f"<html><body>{notes}{secs}</body></html>"


def _quote_missing() -> bool:
    """quote 不在原文中时，回查文本要点名该事实，并指向 facts.json。"""
    pkg = Path(__file__).resolve().parents[4] / "country-report"
    if str(pkg) not in sys.path:
        sys.path.insert(0, str(pkg))
    from core.local import locators

    tmp = Path(tempfile.mkdtemp())
    locators.OUT_ROOT = tmp
    folder = tmp / "raw" / "UK-A"
    folder.mkdir(parents=True)
    (folder / "extracted.txt").write_text("第一行是真实法规正文。\n第二行是另一句。\n", encoding="utf-8")
    facts = tmp / "facts.json"
    facts.write_text(json.dumps({"Facts": [{
        "fact_id": "F0009", "source_id": "UK-A", "locator": "L1",
        "quote": "这句在原文里完全找不到的连续句子",
    }]}, ensure_ascii=False), encoding="utf-8")
    plan = {"country": "UK", "batches": [{"items": [{
        "source_id": "UK-A", "path": str(folder / "extracted.txt"),
    }]}]}
    note = locators.check_locators(plan, facts)
    return "F0009" in note and "不在原文" in note and "facts.json" in note and "ledger.json" not in note


def main() -> None:
    rich = _rich_html()
    cases = [
        ("应过", _html(), 0, 1),
        ("幻觉编号", _html(sref_label="S9"), 1, 1),
        ("URL 不一致", _html(sref_href="https://gov.uk/b"), 1, 1),
        ("注释关键词", _comments_only(), 1, 1),
        ("占位符", _html().replace("</body>", "<p>{{TITLE}}</p></body>"), 1, 1),
        # 章体结构门（facts≥200 触发）：全配应过，缺项逐条拦截
        ("结构全配", rich, 0, 200),
        ("缺洞察条", rich.replace('class="insight-bar"', 'class="x-bar"', 1), 1, 200),
        ("缺分页deck", rich.replace('class="sec-pager"', 'class="x-pager"', 1), 1, 200),
        ("01缺KPI卡", rich.replace("kpi-card", "x-card"), 1, 200),
        ("01无大号数字", rich.replace("kpi-num", "kpi-x"), 1, 200),
        ("结构章误放图", rich.replace(
            '<div class="grid-3">', '<div class="grid-3"><svg viewBox="0 0 1 1"></svg>', 1), 1, 200),
        ("基线未并排", rich.replace("grid-2", "grid-x", 1), 1, 200),
        ("08卡片不足", rich.replace('<div class="mini-card"><h4>耦合', '<div class="x-card"><h4>耦合', 6), 1, 200),
        ("议题卡无面板", rich.replace("enc-panel", "x-panel"), 1, 200),
        ("议题卡数不足", _body_only(rich, "uk-topic-card", "uk-x-card"), 1, 200),
        ("档案超厚", rich.replace("<details>", "档" * 11000 + "<details>", 1), 1, 200),
        ("needs薄", rich.replace("需" * 1200, "需" * 500), 1, 200),
        ("05主题词空", rich.replace("税标", "某").replace("从量", "某").replace("税额", "某").replace("处罚", "某"), 1, 200),
        # 表达门（facts≥200 同触发）：对冲预算／h2 数字／01 辨析表／SVG 丰富度／图题数字
        ("对冲超限", rich.replace('<div class="kpi-grid">', "不能据此" * 11 + '<div class="kpi-grid">', 1), 1, 200),
        ("h2无数字", rich.replace("结论含 3 个数字", "无数字的栏目名"), 1, 200),
        ("缺辨析表", rich.replace("常见误判", "检查项").replace("成文法精确边界", "检查依据"), 1, 200),
        ("SVG单薄", rich.replace("<text>x</text>" * 10, "<text>x</text>" * 3, 1), 1, 200),
        ("图题无数字", rich.replace("图 B1｜设备迁移 3 年", "设备结构对照"), 1, 200),
        ("chart-box缺图题", rich.replace('<div class="chart-title">图 B2｜青少年 2 口径</div>', ""), 1, 200),
        ("骨架残留", rich.replace("<h2>结论含 3 个数字</h2>",
                              "<h2>01｜核心结论：【结论式长标题——给判断，不是栏目名复述】</h2>", 1), 1, 200),
        # 骨架一致性与筛选接线（2026-12-17 批次：脚本逐字节/章节顺序/双标签/禁外链/逐卡面板/挂点）
        ("脚本被改", rich.replace("goSecPage", "goSecPage2", 1), 1, 200),
        ("脚本被改-小输入也拦", _html().replace("goSecPage", "goSecPage2", 1), 1, 1),
        ("章节乱序", (rich.replace('id="industry-baseline"', 'id="@T@"')
                    .replace('id="timeline"', 'id="industry-baseline"')
                    .replace('id="@T@"', 'id="timeline"')), 1, 200),
        ("洞察条缺edge", rich.replace("ib-tag edge", "ib-tag x", 1), 1, 200),
        ("外链图片", rich.replace("</body>", '<img src="https://x.com/a.png"></body>'), 1, 200),
        ("议题卡面板少一张", rich.replace('<div class="enc-panel">板</div>', "", 1), 1, 200),
        ("筛选空壳", _body_only(rich, "inv-filter-table", "inv-x-table"), 1, 200),
    ]
    bad = 0
    for name, html, want, facts_n in cases:
        code, out = _run(html, facts_n)
        ok = code == want
        bad += not ok
        print(f"{'OK ' if ok else 'FAIL'} {name}: exit={code}（期望 {want}） {out.splitlines()[-1] if out else ''}")

    located = _quote_missing()
    bad += not located
    print(f"{'OK ' if located else 'FAIL'} quote 不在原文")

    if len(sys.argv) == 2:
        sample = Path(sys.argv[1]).read_text(encoding="utf-8", errors="ignore")
        ledger = parse_ledger(sample)
        srefs = parse_srefs(sample)
        phantom = sorted({s for s, _ in srefs if s not in ledger})
        bad_url = sorted({s for s, href in srefs if s in ledger and href != ledger[s]})
        print(f"样稿实测：底账 {len(ledger)} 项，正文引文 {len(srefs)} 处，"
              f"孤儿 {len(phantom)}，URL 不一致 {len(bad_url)}")
        if phantom or bad_url:
            bad += 1
            print("FAIL 样稿引文与底账不一致", phantom[:5], bad_url[:5])
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
