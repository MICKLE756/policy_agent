"""各阶段交给云端技能的提示。规则的正文在 skill 里，这里只限定这一步做什么。"""

from __future__ import annotations

import json
from pathlib import Path

from ..config import product_for

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SHARED = _REPO_ROOT / "expert-group" / "shared"


def _baseline_matches(data: dict, country: str) -> bool:
    scope = data.get("scope") if isinstance(data.get("scope"), dict) else {}
    if scope.get("region") == country and scope.get("industry_id") == "e-cigarette":
        return True
    return country == "US" and data.get("market") == "US e-cigarette"


def baseline_note(country: str) -> str:
    """行业基线摘录。先读本工作区本轮 core_brief；没有再回退共享底稿。

    工作区 ``core_brief.md`` 是 K0 门禁交出的本轮共同提要（method.md 5.1）。
    范围对不上或两边都没有时，要求该章写缺口。
    """
    gap = (f"行业与市场基线：没有与 {country} / e-cigarette 匹配的行业底稿。"
           "本章写缺口，不要用模型记忆填写用户规模、销额或份额。")
    workspace_brief = _REPO_ROOT / "datas" / "workspaces" / country.lower() / "01_k0" / "core_brief.md"
    if workspace_brief.is_file():
        text = workspace_brief.read_text(encoding="utf-8", errors="ignore")
        if f"地区：{country}" in text and "e-cigarette" in text:
            return ("行业与市场基线只可使用下面本轮核心提要（K0 共同起点，候选不是已批准事实）。"
                    "提要没写的数字写成缺口，不要用模型记忆补：\n" + text[:1200])
    base_path = _SHARED / "industry_base.json"
    if not base_path.is_file():
        return gap
    try:
        data = json.loads(base_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return gap
    if not isinstance(data, dict) or not _baseline_matches(data, country):
        return gap
    brief = _SHARED / "core_brief.md"
    if brief.is_file():
        text = brief.read_text(encoding="utf-8", errors="ignore")
        if f"地区：{country}" in text and "e-cigarette" in text:
            return ("行业与市场基线只可使用下面核心提要（历史底稿，不是已批准的现行事实）。"
                    "提要没写的数字写成缺口，不要用模型记忆补：\n" + text[:1200])
    lines = [f"- {item['text']}" for item in (data.get("snapshot") or [])[:6]
             if isinstance(item, dict) and item.get("text")]
    if not lines:
        return gap
    return ("行业与市场基线只可使用下面摘录"
            f"（industry_base.json 历史底稿，范围 {country} e-cigarette，截点 {data.get('as_of') or ''}）。"
            "摘录没写的数字写成缺口，不要用模型记忆补：\n" + "\n".join(lines))


def voices_note(country: str) -> str:
    """用户原声库说明。只在已登记 voices.jsonl 时附加；只写 09 章，注明 n 与样本边界。"""
    path = _REPO_ROOT / "datas" / "research-data" / "countries" / country.lower() / "voices.jsonl"
    if not path.is_file():
        return ""
    try:
        count = sum(1 for line in path.read_text(encoding="utf-8", errors="ignore").splitlines()
                    if line.strip())
    except OSError:
        return ""
    return (f"用户原声库：已登记 {count} 条（{country}）。只写进 09 用户与场景章，"
            "每条注明样本量 n 与样本边界（招募渠道/时间/口径），不外推总体、不作合规依据。")


def intake_prompt_for(country: str, as_of: str, batch: dict, prior_facts: int) -> str:
    lines = []
    for item in batch["items"]:
        tag = "（条款结构摘要，行首数字是全文行号）" if item.get("mode") == "digest" else ""
        family = str(item.get("family") or "")
        family_part = f" family=`{family}`" if family else ""
        lines.append(
            f"- source_id=`{item['source_id']}`{family_part}"
            f" → {item.get('remotepath') or '（路径未知）'}{tag}"
        )
    listing = "\n".join(lines) or "（本批没有文件）"
    return f"""阅读这一批已上传的原文，只抽事实，不写 HTML。
国家 {country}，截止日期 {as_of}。已有事实约 {prior_facts} 条，新编号从 F{prior_facts + 1:04d} 往后。
本批文件（family 照抄该行；该行没有 family 时填 null，不要猜）：
{listing}

每条事实写入 /mnt/data/facts.{batch["index"]:02d}.json，格式是：
{{"Facts":[{{"fact_id":"F0001","source_id":"...","locator":"L120","quote":"原文中的连续句子","date":"2024-01-01 或 null","kind":"现行规定","family":"federal"}}]}}

kind 只能是：现行规定、关键变化、含义、缺口、未检索、日期不明。
locator 用原文行号，例如 L120 或 L120-L128。quote 必须是原文里的连续文字。
日期不明的材料可以抽取，kind 标成日期不明，不能标成现行规定。
晚于 {as_of} 的句子不要抽。
新闻不在这批原文里。不要把模型记忆写成事实。
这一步不要写报告。回复只需一行：本批写入 N 条事实。
"""


def draft_prompt_for(country: str, as_of: str, facts_files: list[str], ledger: dict,
                     extra: str = "") -> str:
    files = "\n".join(f"- {path}" for path in facts_files)
    rows = ledger.get("sources") or []
    table = "\n".join(
        f"- {row['s']}｜{row.get('source_id')}｜{row.get('role')}/{row.get('family')}"
        f"｜{row.get('title')}｜{row.get('url')}"
        + ("｜未能取得正文" if row.get("status") == "gap" else "")
        for row in rows
    ) or "（底账为空）"
    missed = "\n".join(
        f"- {item.get('jurisdiction')} {item.get('family')}：{item.get('reason')}"
        for item in ledger.get("not_searched") or []
    ) or "（无）"
    product = product_for(country)
    baseline = baseline_note(country)
    voices = voices_note(country)
    voices_block = f"\n{voices}\n" if voices else ""
    return f"""按技能写 {country} {product}政策 HTML 单页报告，截止日期 {as_of}。
只读这些事实文件和技能里的章节骨架，不要再打开 extracted.txt 或上传的原文：
{files}

来源底账已在本地定好，编号和 URL 逐字照抄，不新编号、不补链接：
{table}

正文引文格式：<span class="sref-group"><a class="sref" href="底账URL" target="_blank">S01</a></span>
事实的 source_id 用上面底账映射成 s 编号；底账里没有的来源一律不引。
11｜来源与研究边界 用底账渲染来源表，每行：
<td class="b">S01</td><td><a href="底账URL">标题</a></td><td>机构或角色</td><td>日期·状态</td>
标了「未能取得正文」的条目在状态列照标。研究边界写明未检索范围：
{missed}

{baseline}
{voices_block}
{extra}
底账里 role 为 survey 的来源是调查与行业监测：其数字只写进行业与市场基线章和 07 对照，
不能单独支撑「现行规定」。

规定类结论（现行规定、处罚、死线）优先引制定版/成文法源；指南版作操作解释补充。
密度、章体结构、洞察体与徽章口径按技能 references/chapters.md 与 citation.md 最新契约执行：
每章引文不低于契约下限；每章按章体结构契约写——章头结论式 h2＋洞察条 insight-bar
（关键洞察/应对重点两行条，不是长文小节）＋分页 deck（sec-pager＋sec-page≥2）＋本章特色
组件（01 KPI 卡+闸门柱、02 时间轴+tl 节点卡、03 筛选条+矩阵表、10 议题卡每卡按样稿七段制、
1–6 段必备、第 7 段未决悬念有料则写等，
逐章清单与下限见章体结构契约表，机检判失败）；01/08/09 洞察按「关键洞察→应对重点」体例，
载体就是洞察条两行。01–09 章的「必答问题点」（章体结构契约表第 4 列）逐项覆盖，
缺材料的项在章内写缺口说明，不整节略过——机检按主题词抽查，全不中判失败。
厚度纪律：10 章议题索引最厚（≥2 万字、每卡面板 ≥6），重点法规档案
是速查卡不是正文（≤1 万字）——输出预算冲突时砍档案展开度，不砍章体结构与议题卡面板。
01／04／06／08 的第一页必须是卡片网格，不许用一段话代替。
徽章只用模板已有的类（b-ok/b-dead/b-warn/b-pend）。徽章文案写判断，不写「已生效」三个字了事。
表达层契约按技能 references/insight-framework.md、writing-style.md、charts.md 执行
（机检判失败）：洞察条两行＝含数字或精确边界条件的判断（What→So what）＋
对产品/研发动作（Now what）；01–09 章 h2 按样稿体例「编号｜板块：结论式长标题」——
可量化章含数字＋期间，定性章给精确边界条件（如「公示名单≠合法可售」），禁栏目名复述；
对冲限定词（不能据此/不应倒推/无法确认/仍需验证/不等于等）全文预算 ≤10 处——
法律用语（不得/尚未生效）不算，超了改写成「能确定什么＋缺口是什么」；
01–09 每章 ≥1 处量化加工（换算/合计/差值/占比）＋≥1 处纠偏辨析；
01 章必备「常见误判｜成文法精确边界｜商业实质影响」辨析表（≥4 行）；
每图五件套（含数字图题＋≥2 数据系列图体＋读图要点＋来源行＋数据表），
单数字不画图（用 KPI 卡）。

写出两个文件：
- /mnt/data/{country}_{as_of}.html
- /mnt/data/facts.json（把各批 Facts 合并成一个对象）

页面骨架、样式与脚本照抄技能 assets/report_template.html，13 个板块按技能契约的 id 与顺序。
洞察条写完整判断句，关键数字用 <strong>，不要写成「先核对、再记录」的短句。
图只放这几处，且都在该章第一页：基线 grid-2 并排两张、02 时间轴、05 税额或每毫升价、
07 港口与内陆对照；09 没有原声库就不画。01、04、06、08 不插 SVG。
图题在编号之后写算出来的结论（每毫升价、占比、差值），编号里的数字不算。
下面三段是填好的样稿骨架，换成本国事实，保留标签和色卡类名：
<div class="kpi-card emerald"><div class="kpi-label">物理与复用硬门槛（已生效）</div><div class="kpi-num">2ml · 10ml · 20mg</div><div class="kpi-tags"><span>• 门店必须<strong>单独在售</strong>替换耗材</span></div></div>
<div class="grid-3"><div class="mini-card" style="border-top:3px solid var(--crimson);"><h4>门槛｜容器上限 <span class="badge b-ok">reg 36</span></h4><ul><li>预注烟弹 <strong>≤ 2ml</strong></li></ul></div></div>
<div class="grid-2"><div class="chart-box"><div class="chart-title">图 D1｜【每单位税额 = 税率 ÷ 体积】</div></div><div class="chart-box"><div class="chart-title">图 B2｜【同一题两个占比，写明分母】</div></div></div>
四张色卡分别用 kpi-card emerald、amber、crimson、violet。04 用 grid-3 三张卡，06 用 grid-4 四张卡，
08 用 grid-3 写六张「法 A × 法 B」再加三张情景卡（基准／收紧／缓冲）。
没有事实支撑的数字写成缺口，不要填具体值。
英国样稿里的税率、查扣占比和用户规模，只有本批 quote 里有，或能由 quote 里的数做除法得到，才能写入。
没扫到的辖区写成未检索，总指标不能写成全国都已核对。
正文中文。法条号、日期、数量、单位照抄事实里的 quote。
"""


def fix_prompt_for(failures: str) -> str:
    return f"""下面是自检、行号回查或数字抽查的失败项。只修正这些失败项。

可以改的是归类、未见和缺口的写法。
不可以改的是引文：法条号、日期、数量、单位和原句必须与事实里的 quote 一致。
对不上时，把 locator 改回原文行号，或删掉该句。
不要把联网抽查看到的新数字写进报告。
失败项含「表达层不达标」时放行表达改写：可以重写章头 h2、洞察条行文、图题与图表内容，
可以新增辨析表、给图表补数据系列、改写句子压对冲限定词；但新增或改写的数字、日期、
法条号、单位必须出自事实 quote 或由其直接换算（写明口径），禁止凭记忆补数。
失败项含「合并对账」时放行 facts.json 修复：缺条从上传的批次文件原样补回
（quote/locator/fact_id 逐字照抄，不改写），多条直接删除；不新写任何条目。
改完就地覆盖 /mnt/data 里原来的 HTML 与 facts.json，沿用原文件名，
不新建目录、不打压缩包、不另存副本。

{failures}
"""


def spot_check_prompt_for(snippets: list[dict]) -> str:
    body = json_dumps(snippets)
    return f"""下面是报告里摘出的数字和日期，只核三类硬事实：法定日期、税额与费率、生效状态。
用检索核对它们是否和公开页面上的同一口径一致。
只输出 JSON：{{"mismatches":[{{"fact_id":"...","field":"value","note":"哪里不一致"}}],"unread":[]}}
field 四选一：value（数值或日期本身不符）、unit（单位口径不同，如每 10ml 与每 ml）、
period（期间口径不同，如财年与自然年）、geography（地域口径不同，如英格兰与英国全境）。
不要改报告。PDF 正文不要靠检索重读。找不到公开页面就放进 unread，不要当成错误。

{body}
"""


def chapter_prompt_for(country: str, as_of: str, section_id: str, brief: str,
                       facts: list[dict], ledger_rows: list[dict]) -> str:
    """单章试点提示：只带这一章的规格、事实子集和对应底账行。"""
    table = "\n".join(
        f"- {row['s']}｜{row.get('source_id')}｜{row.get('title')}｜{row.get('url')}"
        for row in ledger_rows
    ) or "（底账为空）"
    payload = json.dumps({"Facts": facts}, ensure_ascii=False, indent=2)
    return f"""这一步只写一个章节，不写整份报告，不写 facts.json，不打开其他文件。
国家 {country}，截止日期 {as_of}。
回复正文只能是一个 <section class="report-section" id="{section_id}">...</section>。
不要用 markdown 代码围栏。数字只能来自下面的 quote，或由这些 quote 做加、减、除法。
禁止补增值税税率，禁止写入其他国家样稿里的税率、查扣占比和用户规模。
引文：<a class="sref" href="底账URL" target="_blank">S编号</a>，编号和 URL 照抄底账。

{brief}

来源底账（只许引这些）：
{table}

事实：
{payload}
"""


def json_dumps(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)
