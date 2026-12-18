"""一国雾化产品政策报告的机器自检。

用法：python check_report.py 报告.html
同目录需要 facts.json。任一项失败则退出码为 1。

检查七类：章节齐全（13 板块 id/顺序/关键词）、禁语与模板占位（{{}} 占位符＋【】骨架串）、
骨架一致性（模板 <script> 块逐字节保留、禁外链资源）、
覆盖表述须带未检索、正文引文与来源底账一致（无幻觉编号、URL 一致）、
facts.json 字段与行号格式、章体结构（facts≥200 触发：洞察条/分页 deck/特色组件/厚度/主题词）、
表达层（同触发：对冲限定词预算、h2 含数字、01 辨析表、SVG 丰富度、图题存在且含数字）。
底账来源零引用判失败（缺口行豁免）；长句与中英混杂只预警不判失败；
facts 不足门槛时打印豁免提示。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# 13 板块：id 与样稿锚点一致；关键词是该板块必须在全文出现的固定字样
SECTIONS = {
    "summary": "核心结论",
    "industry-baseline": "行业与市场基线",
    "timeline": "监管时间表",
    "inventory": "国家政策版图",
    "structure": "合规产品结构",
    "duty": "税收",
    "features": "营销",
    "execution": "执法",
    "outlook": "跨法耦合",
    "needs": "政策驱动产品需求",
    "dossiers": "政策议题索引",
    "important-laws": "重点法规独立档案",
    "sources": "来源与研究边界",
}
FORBIDDEN = ("该国没有这项规定", "法律上不存在", "不存在这项规定")
FORBIDDEN_RE = re.compile(r"(该国|本国|美国|英国|法国|德国)没有这项")
COVERAGE_RE = re.compile(r"(50\s*州|全国所有|所有州|全部辖区)")

# 分章引文密度门（references/chapters.md 密度契约，2026-12-16）：
# 证据规模达到 DENSITY_FACTS_FLOOR 才触发——小输入集（合成 fixture、试跑）不判；
# 触发规模下 survey 材料必然在场，基线按契约 ≥8 执行
DENSITY_FACTS_FLOOR = 200
DENSITY_MIN = {
    "summary": 15, "industry-baseline": 8, "timeline": 12, "inventory": 20,
    "structure": 15, "duty": 10, "features": 8, "execution": 10, "outlook": 15,
    "needs": 15,
}
# 动态章（chapters.md：10≥议题数×3、重点法规≥档案数×2，锚点计数为 0 时退平面下限）
# 议题卡是 <details class="drawer uk-topic-card" data-tgroup=…>（样稿/模板同型）；
# 不能按子串 "topic-card" 计数——筛选按钮的 onclick 字符串也含该词会虚高（样稿 17 实卡+2 按钮=19）
TOPIC_CARD_RE = re.compile(
    r'<details class="drawer uk-topic-card"[\s\S]*?(?=<details class="drawer uk-topic-card"|</section>|\Z)')
DOSSIER_MIN_FLOOR = 30
LAW_ENTRY_MARK = "<details"        # 重点法规逐法档案卡
LAW_MIN_FLOOR = 30
# 配图门（method.md 5.1 / charts.md）：全文 6 张，落点固定。
# 基线第一页 grid-2 两张；02／05／07 第一页各一张；01／04／06／08 不插 SVG。
SVG_MIN_TOTAL = 6
KPI_COLORS = ("emerald", "amber", "crimson", "violet")
NO_SVG_SECTIONS = ("summary", "structure", "features", "outlook")
FIRST_PAGE_CHART = ("timeline", "duty", "execution")
# 章体结构门（references/chapters.md 章体结构契约，2026-12-17）：与密度门同触发。
# 通用：每章洞察条 insight-bar（ib-row 两行）＋分页 deck（sec-pager＋sec-page≥2）；
# 逐章特色组件按下表下限；厚度：10 章 ≥2 万字、重点法规档案 ≤1 万字（防错位）；
# 09 章两档：need-grid 靶心形态 ≥2000 字＋chart-box，降级形态 ≥1200 字＋写缺口
STRUCTURE_MIN = {
    "summary": [("kpi-card", 4), ("pillar-box", 4), ("<table", 1)],
    "industry-baseline": [("chart-box", 2), ("<table", 1)],
    "timeline": [("tl-card", 5)],
    "inventory": [("filter-bar", 1), ("<table", 2)],
    "structure": [("mini-card", 3), ("drawer", 1), ("<table", 1)],
    "duty": [("chart-box", 1), ("drawer", 1), ("<table", 1)],
    "features": [("mini-card", 4), ("grid-4", 1)],
    "execution": [("chart-box", 1), ("drawer", 1)],
    "outlook": [("mini-card", 9), ("grid-3", 1), ("<table", 1)],
    "dossiers": [("filter-bar", 1)],
}
DOSSIER_CARDS_MIN = 15
# 每卡面板逐卡查（样稿 17 卡×7 面；七段制 1–6 段必备、第 7 段未决悬念有料则写）
DOSSIER_PANELS_PER_CARD = 6
DOSSIER_WORDS_MIN = 20000
LAW_WORDS_MAX = 10000
NEEDS_WORDS_GRID = 2000
NEEDS_WORDS_FALLBACK = 1200
# 主题词抽查（chapters.md 章体结构契约，P25 定案）：01–09 章各配主题词组，
# 章内全不中判失败——防彻底空章的钝牙，不设字数下限
CHAPTER_TOPICS = {
    "summary": ("合法", "一次性", "税"),
    "industry-baseline": ("使用率", "复用", "一次性"),
    "timeline": ("生效", "死线", "过渡"),
    "inventory": ("辖区", "通报", "登记"),
    "structure": ("可充", "换弹", "补液", "ml"),
    "duty": ("税标", "从量", "税额", "处罚"),
    "features": ("广告", "风味", "包装"),
    "execution": ("查获", "执法", "试购", "处罚"),
    "outlook": ("情景", "推演", "耦合", "趋势"),
    "needs": ("清退", "攻坚", "指标", "需求"),
}
# 表达门（references/insight-framework.md / writing-style.md / charts.md，2026-12-17）：
# 与密度门同触发；阈值按样稿实测校准——样稿全过、2026-12-17 UK 旧稿全拦
# （旧稿实测：对冲限定词 32 处、01–09 章 h2 零数字、6 张 SVG 中 3 张 text 元素 <10）
HEDGE_RES = [re.compile(x) for x in (
    r"不能[据由仅]此", r"不能简单", r"不应[据由]?此?倒推", r"不应据此", r"不应简单",
    r"无法[据仅]此", r"无法确认", r"无法核实", r"仍需[^。]{0,8}(?:验证|核对|确认|检验)",
    r"待验证", r"尚待[^。]{0,6}(?:确认|验证)", r"尚未[^。]{0,8}(?:确认|证实|明确)", r"不等于",
)]
HEDGE_BUDGET = 10
H2_DIGIT_SECTIONS = ("summary", "industry-baseline", "timeline", "inventory", "structure",
                     "duty", "features", "execution", "outlook", "needs")
SVG_TEXT_MIN = 10
H2_RE = re.compile(r"<h2>([\s\S]*?)</h2>")
CHART_TITLE_RE = re.compile(r'class="chart-title"[^>]*>([\s\S]*?)<')
SVG_BLOCK_RE = re.compile(r"<svg[\s\S]*?</svg>")
P_RE = re.compile(r"<p[^>]*>([\s\S]*?)</p>")
# 徽章类名机检（references/citation.md 五态对齐 report_template.html 样式表）
BADGE_CLASSES = {"b-ok", "b-dead", "b-warn", "b-pend", "b-navy", "b-teal"}
BADGE_RE = re.compile(r'<span class="badge ([a-z0-9-]+)"')
# 底账非缺口来源零引用判失败（缺口行「未能取得正文」豁免；底账行数门槛防小样本误伤）
ZERO_CITE_LEDGER_FLOOR = 10
GAP_MARK = "未能取得正文"
# 分章切分：report 的 13 个 <section> 顺序平铺不嵌套
SECTION_BODY_RE = re.compile(r'<section[^>]*id="([^"]+)"[^>]*>([\s\S]*?)(?=<section[^>]*id=|\Z)')
# 底账整行（判断是否缺口行）
LEDGER_FULL_ROW_RE = re.compile(r'<td class="b">\s*(S\d+)\s*</td><td><a href="[^"]+"[\s\S]*?</tr>')
# 中英混杂：中文语境夹连续小写英文词组（谓语/量词残留）；大写专名、单字缩写不算
MIXED_RE = re.compile(r'[一-龥][^。；<>\n]{0,60}?[a-z]{2,}(?:\s[a-z]{2,})+')

# 正文引文：<a class="sref" href="...">S14</a>；底账行：<td class="b">S58</td><td><a href="...">
# 属性串按双引号成对匹配，兼容 title 等属性值里出现 > 的写法
SREF_RE = re.compile(r'<a class="sref"((?:\s+[\w-]+="[^"]*")*)\s*>([^<]+)</a>')
HREF_RE = re.compile(r'href="([^"]*)"')
LEDGER_ROW_RE = re.compile(r'<td class="b">\s*(S\d+)\s*</td><td><a href="([^"]+)"')
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
PLACEHOLDER_RE = re.compile(r"\{\{[A-Za-z0-9_]+\}\}")
# 模板骨架占位（chapters.md：13 个 section 的【】占位须换成本国事实，示例数字不得照抄）。
# 只匹配骨架词，样稿正文标签「【议题全景定性与商业结论】」不含这些词，不误伤
SCAFFOLD_RE = re.compile(
    r"【[^】]*(?:结论式长标题|带数字结论|给判断|栏目名|占位|示例数字|期间与|照抄)[^】]*】")
# 渲染骨架一致性（chapters.md：渲染骨架照抄模板、不重写前端组件）——报告须逐字节
# 包含模板的 <script> 块（分页/筛选/搜索脚本），改动即失败
TEMPLATE_PATH = Path(__file__).resolve().parents[1] / "assets" / "report_template.html"
SCRIPT_BLOCK_RE = re.compile(r"<script>([\s\S]*?)</script>")
# 单文件全内联：外链图片/脚本/样式禁出现
EXTERNAL_RE = re.compile(r"<img\b|<script[^>]+src\s*=|<link\b[^>]+href\s*=")


def fail(message: str) -> None:
    print(message)
    raise SystemExit(1)


def plain_len(body: str) -> int:
    """章内纯文本字符数：去标签、去空白（章体结构门厚度口径）。"""
    return len(re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", body)))


def first_sec_page(body: str) -> str:
    """章内第一张 sec-page 的内部（主图必须落在这一页，而不是翻页之后）。"""
    match = re.search(r'<div class="sec-page\b[^>]*>', body)
    if not match:
        return ""
    rest = body[match.end():]
    nxt = rest.find('<div class="sec-page')
    return rest if nxt < 0 else rest[:nxt]


def parse_ledger(html: str) -> dict[str, str]:
    """从底账表解析 {S 编号: url}。"""
    return {num: url for num, url in LEDGER_ROW_RE.findall(html)}


def parse_srefs(html: str) -> list[tuple[str, str]]:
    """正文全部引文标记 [(S 编号, href)]。编号不是 S+数字的原样保留。"""
    out = []
    for attrs, text in SREF_RE.findall(html):
        href = HREF_RE.search(attrs)
        label = text.strip()
        match = re.fullmatch(r"S\d+", label)
        out.append((match.group(0) if match else label, href.group(1) if href else ""))
    return out


def main(html_path: Path) -> None:
    html = COMMENT_RE.sub("", html_path.read_text(encoding="utf-8", errors="ignore"))

    missing = [sid for sid in SECTIONS if f'id="{sid}"' not in html]
    if missing:
        fail("缺少章节：" + "、".join(missing))
    missing_kw = [kw for kw in SECTIONS.values() if kw not in html]
    if missing_kw:
        fail("缺少板块关键词：" + "、".join(missing_kw))
    order = [sid for sid, _ in SECTION_BODY_RE.findall(html) if sid in SECTIONS]
    if order != list(SECTIONS):
        fail("章节顺序不符契约（13 板块 id 与顺序固定）：" + " → ".join(order))

    for phrase in FORBIDDEN:
        if phrase in html:
            fail(f"出现了禁止写法：{phrase}")
    hit = FORBIDDEN_RE.search(html)
    if hit:
        fail(f"出现了禁止写法：{hit.group(0)}")
    if COVERAGE_RE.search(html) and "未检索" not in html:
        fail("写了全国覆盖，但没有「未检索」。总指标不能写成全国已经核对完")
    placeholders = sorted(set(PLACEHOLDER_RE.findall(html)))
    if placeholders:
        fail("模板占位符未替换：" + "、".join(placeholders[:8]))
    scaffolds = sorted(set(SCAFFOLD_RE.findall(html)))
    if scaffolds:
        fail("模板骨架占位未替换（【】须换成本国事实）：" + "、".join(scaffolds[:8]))
    external = sorted(set(EXTERNAL_RE.findall(html)))
    if external:
        fail("出现外链资源（报告单文件全内联，禁 img/script src/link href）：" + "、".join(external[:5]))
    template_scripts = SCRIPT_BLOCK_RE.findall(
        TEMPLATE_PATH.read_text(encoding="utf-8", errors="ignore"))
    if any(block not in html for block in template_scripts):
        fail("前端脚本与模板不一致（照抄模板 <script> 块，不重写分页/筛选/搜索组件）")

    ledger = parse_ledger(html)
    if not ledger:
        fail("11｜来源与研究边界 里没有底账表（td.b 编号 + 标题链接）")
    srefs = parse_srefs(html)
    phantom = sorted({s for s, _ in srefs if s not in ledger})
    if phantom:
        fail("正文引用了底账不存在的编号（幻觉/孤儿）：" + "、".join(phantom[:20]))
    bad_url = sorted({s for s, href in srefs if s in ledger and href != ledger[s]})
    if bad_url:
        fail("引文 URL 与底账不一致：" + "、".join(bad_url[:20]))
    uncited = sorted(set(ledger) - {s for s, _ in srefs})
    gap_ids = {m.group(1) for m in LEDGER_FULL_ROW_RE.finditer(html) if GAP_MARK in m.group(0)}
    uncited_hard = [s for s in uncited if s not in gap_ids]
    if uncited_hard and len(ledger) >= ZERO_CITE_LEDGER_FLOOR:
        fail("底账非缺口来源零引用（下载了就必须写进报告）：" + "、".join(uncited_hard[:20]))
    if uncited_hard:
        print("警告：底账来源未被正文引用：" + "、".join(uncited_hard[:20]))
    uncited_gap = [s for s in uncited if s in gap_ids]
    if uncited_gap:
        print("警告：缺口来源（未能取得正文）未被引用，属预期：" + "、".join(uncited_gap[:20]))

    facts_path = html_path.parent / "facts.json"
    if not facts_path.is_file():
        fail("同目录没有 facts.json")
    loaded = json.loads(facts_path.read_text(encoding="utf-8"))
    facts = loaded.get("Facts") if isinstance(loaded, dict) else loaded
    if not isinstance(facts, list) or not facts:
        fail("facts.json 里没有 Facts")
    for fact in facts:
        if not isinstance(fact, dict):
            fail("Facts 里有非对象条目")
        for key in ("fact_id", "source_id", "locator", "quote"):
            if not str(fact.get(key) or "").strip():
                fail(f"{fact.get('fact_id') or '某条事实'} 缺少 {key}")
        if not re.match(r"^L\s*\d+", str(fact.get("locator"))):
            fail(f"{fact.get('fact_id')} 的 locator 不是行号")

    # 分章引文密度门：证据规模足够时每章须引够契约下限（chapters.md 密度契约）
    if len(facts) >= DENSITY_FACTS_FLOOR:
        bodies = dict(SECTION_BODY_RE.findall(html))
        mins = dict(DENSITY_MIN)
        dossier_body = bodies.get("dossiers", "")
        cards = len(TOPIC_CARD_RE.findall(dossier_body))
        mins["dossiers"] = max(DOSSIER_MIN_FLOOR, cards * 3) if cards else DOSSIER_MIN_FLOOR
        law_body = bodies.get("important-laws", "")
        entries = law_body.count(LAW_ENTRY_MARK)
        mins["important-laws"] = max(LAW_MIN_FLOOR, entries * 2) if entries else LAW_MIN_FLOOR
        thin = []
        for sid, minimum in mins.items():
            count = len(SREF_RE.findall(bodies.get(sid, "")))
            if count < minimum:
                thin.append(f"{sid} 引文 {count} < 下限 {minimum}")
        if thin:
            fail("分章引文密度不达标：" + "；".join(thin))

        # 配图门：全文 SVG ≥ SVG_MIN_TOTAL；02｜监管时间表必配时间轴（method.md 5.1）
        svgs = len(re.findall(r"<svg\b", html))
        if svgs < SVG_MIN_TOTAL:
            fail(f"全文 SVG 图 {svgs} 张 < 下限 {SVG_MIN_TOTAL}（配图契约：有数据对比且数据量够即画）")
        if "<svg" not in bodies.get("timeline", ""):
            fail("02｜监管时间表缺双泳道时间轴 SVG（必配，纯 facts 可画）")
        orphan = sum(1 for m in re.finditer(r"</svg>", html)
                     if not SREF_RE.search(html[m.end():m.end() + 400]))
        if orphan:
            print(f"警告：{orphan} 张 SVG 图注邻近未见 sref 回指（图数据须回指 facts）")

        # 章体结构门：通用章体（洞察条＋分页 deck）＋逐章特色组件＋厚度纪律
        struct_fail = []
        for sid in SECTIONS:
            body = bodies.get(sid, "")
            if "insight-bar" not in body:
                struct_fail.append(f"{sid} 缺洞察条 insight-bar")
            else:
                if body.count("ib-row") < 2:
                    struct_fail.append(f"{sid} 洞察条 ib-row 不足两行（关键洞察＋应对重点）")
                if "ib-tag truth" not in body or "ib-tag edge" not in body:
                    struct_fail.append(f"{sid} 洞察条缺 ib-tag truth/edge 双标签（关键洞察∧应对重点）")
            pages = body.count("sec-page") - body.count("sec-pager")
            if "sec-pager" not in body or pages < 2:
                struct_fail.append(f"{sid} 分页 deck 不达标（sec-pager＋sec-page≥2）")
        for sid, rules in STRUCTURE_MIN.items():
            body = bodies.get(sid, "")
            short = [f"{mark}×{body.count(mark)}<{floor}"
                     for mark, floor in rules if body.count(mark) < floor]
            if short:
                struct_fail.append(f"{sid} 特色组件不足：{'、'.join(short)}")
        # 第一页版式（样稿：色卡大号数字、门槛卡网格、主图落在第一页；01/04/06/08 不插图）
        summary_body = bodies.get("summary", "")
        if summary_body.count("kpi-num") < 4:
            struct_fail.append(f"summary 大号数字 kpi-num {summary_body.count('kpi-num')} < 4"
                               "（四张色卡的数字走 kpi-num，不写进正文）")
        missing_colors = [c for c in KPI_COLORS if f"kpi-card {c}" not in summary_body]
        if missing_colors:
            struct_fail.append("summary 缺色卡：" + "、".join(missing_colors))
        structure_body = bodies.get("structure", "")
        if ("grid-3" not in structure_body or structure_body.count("<ul") < 3
                or structure_body.count("<strong>") < 3):
            struct_fail.append("structure 须为 grid-3 三张门槛卡（h4＋ul，阈值用 strong）")
        for sid in NO_SVG_SECTIONS:
            if "<svg" in bodies.get(sid, ""):
                struct_fail.append(f"{sid} 不应放 SVG（样稿此章用色卡或表）")
        base_first = first_sec_page(bodies.get("industry-baseline", ""))
        if "grid-2" not in base_first or base_first.count("chart-box") < 2:
            struct_fail.append("industry-baseline 第一页须 grid-2 并排两张主图")
        for sid in FIRST_PAGE_CHART:
            if "chart-box" not in first_sec_page(bodies.get(sid, "")):
                struct_fail.append(f"{sid} 主图须在第一页")
        if cards < DOSSIER_CARDS_MIN:
            struct_fail.append(f"dossiers 议题卡 {cards} < {DOSSIER_CARDS_MIN}")
        thin_cards = sum(1 for card in TOPIC_CARD_RE.findall(dossier_body)
                         if card.count("enc-panel") < DOSSIER_PANELS_PER_CARD)
        if thin_cards:
            struct_fail.append(
                f"dossiers {thin_cards} 张议题卡面板 <{DOSSIER_PANELS_PER_CARD}"
                "（样稿七段制：1–6 段必备、第 7 段未决悬念有料则写）")
        # 筛选脚本挂点（chapters.md：有表无挂点＝筛选空壳，判失败）
        inventory_body = bodies.get("inventory", "")
        if "inv-filter-table" not in inventory_body or "data-cat" not in inventory_body:
            struct_fail.append("inventory 缺筛选挂点（inv-filter-table＋行 data-cat）")
        if "data-tgroup" not in dossier_body:
            struct_fail.append("dossiers 议题卡缺 data-tgroup 分组挂点")
        if "sources-filter-table" not in bodies.get("sources", ""):
            struct_fail.append("sources 缺 sources-filter-table 底账筛选挂点")
        dossier_words = plain_len(dossier_body)
        if dossier_words < DOSSIER_WORDS_MIN:
            struct_fail.append(f"dossiers 纯文本 {dossier_words} 字 < {DOSSIER_WORDS_MIN}")
        law_words = plain_len(law_body)
        if law_words > LAW_WORDS_MAX:
            struct_fail.append(
                f"important-laws 纯文本 {law_words} 字 > 上限 {LAW_WORDS_MAX}（档案是速查卡，厚度让位 10 章）")
        needs_body = bodies.get("needs", "")
        needs_words = plain_len(needs_body)
        if "need-grid" in needs_body:
            if needs_words < NEEDS_WORDS_GRID:
                struct_fail.append(f"needs 靶心形态 {needs_words} 字 < {NEEDS_WORDS_GRID}")
            if "chart-box" not in needs_body:
                struct_fail.append("needs 靶心形态缺 chart-box 原声图")
        else:
            if needs_words < NEEDS_WORDS_FALLBACK:
                struct_fail.append(f"needs 降级形态 {needs_words} 字 < {NEEDS_WORDS_FALLBACK}")
            if "缺口" not in needs_body:
                struct_fail.append("needs 降级形态未写明缺口（voices 未登记的降级口径）")
        # 主题词抽查：01–09 章必答问题点的钝牙，全不中判失败（防彻底空章，不设字数下限）
        for sid, words in CHAPTER_TOPICS.items():
            if not any(w in bodies.get(sid, "") for w in words):
                struct_fail.append(f"{sid} 主题词全不中（{'/'.join(words)}），必答问题点疑似整章缺失")
        if struct_fail:
            fail("章体结构不达标：" + "；".join(struct_fail))

        # 表达门（references/insight-framework.md / writing-style.md / charts.md）
        expr_fail = []
        prose_html = "\n".join(b for sid, b in bodies.items() if sid != "sources")
        hedges = sum(len(r.findall(prose_html)) for r in HEDGE_RES)
        if hedges > HEDGE_BUDGET:
            expr_fail.append(
                f"对冲限定词 {hedges} 处 > 预算 {HEDGE_BUDGET}（改写：能确定什么＋缺口是什么）")
        for sid in H2_DIGIT_SECTIONS:
            h2s = H2_RE.findall(bodies.get(sid, ""))
            if not h2s:
                expr_fail.append(f"{sid} 缺章头 h2")
            elif not any(re.search(r"\d", x) for x in h2s):
                expr_fail.append(f"{sid} 章头 h2 无数字（结论式长标题：含数字或精确边界条件，"
                                 "样稿体例编号前缀即满足最低线）")
        summary_body = bodies.get("summary", "")
        if "误判" not in summary_body or "边界" not in summary_body:
            expr_fail.append("summary 缺辨析表（常见误判｜成文法精确边界｜商业实质影响）")
        thin_svg = [f"第{i}张仅{n}个" for i, svg in enumerate(SVG_BLOCK_RE.findall(prose_html), 1)
                    if (n := svg.count("<text")) < SVG_TEXT_MIN]
        if thin_svg:
            expr_fail.append(f"SVG 丰富度不足（每张 ≥{SVG_TEXT_MIN} 个 text 元素，图是论证不是单数字放大）："
                             + "、".join(thin_svg))
        boxes = len(re.findall(r'<div class="chart-box"', prose_html))
        titles = len(CHART_TITLE_RE.findall(prose_html))
        if boxes > titles:
            expr_fail.append(f"chart-box {boxes} 个 > chart-title {titles} 个"
                             "（图五件套：每图必备含数字图题）")
        bare_title = [t.strip()[:24] for t in CHART_TITLE_RE.findall(prose_html)
                      if not re.search(r"\d", t)]
        if bare_title:
            expr_fail.append("图题无数字（chart-title＝含数字结论＋期间）：" + "、".join(bare_title[:5]))
        if expr_fail:
            fail("表达层不达标：" + "；".join(expr_fail))
    else:
        print(f"提示：facts {len(facts)} 条 < {DENSITY_FACTS_FLOOR}，"
              "密度/配图/结构/表达门未触发（小输入集豁免）")

    # 徽章类名必须在模板样式表内，否则渲染为无样式默认（citation.md 五态）
    badges = sorted(set(BADGE_RE.findall(html)) - BADGE_CLASSES)
    if badges:
        fail("徽章类名不在模板样式表：" + "、".join(badges))

    # 中英混杂只报警不判失败（来源标题等英文专名常见，人工复核）；不含来源板块
    prose = "\n".join(body for sid, body in SECTION_BODY_RE.findall(html) if sid != "sources")
    mixed = MIXED_RE.findall(re.sub(r"<[^>]+>", " ", prose))
    if mixed:
        print("警告：疑似中英混杂残留（英文谓语/量词须中文化）："
              + "｜".join(m.strip()[-28:] for m in mixed[:8]))
    long_sents = [s for x in P_RE.findall(prose)
                  for s in re.split(r"[。！？]", re.sub(r"<[^>]+>", " ", x)) if len(s.strip()) > 100]
    if long_sents:
        print(f"预警：>100 字长句 {len(long_sents)} 句（writing-style.md §五：可拆则拆，不判失败）")

    print(f"通过：{len(facts)} 条事实，{len(SECTIONS)} 个板块，"
          f"{len(ledger)} 项来源，{len(srefs)} 处引文")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("用法：python check_report.py 报告.html")
    main(Path(sys.argv[1]))
