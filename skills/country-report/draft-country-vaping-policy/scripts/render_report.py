"""Assemble chapter fragments, resolve evidence and validate before publishing."""
from __future__ import annotations

import argparse
import re
from collections import defaultdict
from decimal import Decimal, DecimalException
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile

from bs4 import BeautifulSoup

from check_report import TEMPLATE, main as check, read_json, require
from research import run
from charts import chart
from components import badge, chapter_body, tone


def source_table(ledger):
    rows = []
    for sid, source in ledger.items():
        title = escape(source["title"])
        if source.get("url"):
            title = f'<a href="{escape(source["url"])}" target="_blank" rel="noopener">{title}</a>'
            require(re.match(r"https?://", source["url"]), f"{sid} 来源链接协议无效")
        detail = " · ".join(str(source[k]) for k in ("date", "status", "note") if source.get(k))
        rows.append(f'<tr><td class="b">{sid}</td><td>{title}</td>'
                    f'<td>{escape(source["role"])}</td><td>{escape(detail)}</td></tr>')
    return ('<div class="table-wrap"><table class="sources-filter-table"><thead><tr>'
            '<th>编号</th><th>原始文献</th><th>机构与文种</th><th>版本与状态</th>'
            '</tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>')


def citations(ids, facts, sources):
    groups = defaultdict(list)
    for fid in ids:
        groups[facts[fid]["source_id"]].append(fid)
    links = []
    for key, group in groups.items():
        source = sources[key]
        sid = source["s"]
        attr = escape(" ".join(group))
        if not source.get("url"):
            links.append(f'<span class="local-ref" data-facts="{attr}">本地材料 {sid}</span>')
            continue
        positions = "、".join(facts[f].get("pinpoint") or facts[f]["locator"] for f in group)
        title = escape(f'{sid}｜{source["title"]}｜{positions}')
        links.append(f'<a class="sref" href="{escape(source["url"])}" data-facts="{attr}" '
                     f'target="_blank" rel="noopener" title="{title}">{sid}</a>')
    return '<span class="sref-group">' + "·".join(links) + '</span>'


def bar_chart(spec, facts, metrics, sources):
    """Render a compact, zero-based comparison from comparable positive values."""
    rows = []
    ids = []
    for label, key in spec["rows"]:
        if key in metrics:
            data = metrics[key]
            value = Decimal(data["result"])
            ids.extend(data["facts"])
        else:
            data = facts[key]
            value = Decimal(str(data["value"]))
            ids.append(key)
        require(data["unit"] == spec["unit"] and value.is_finite() and value >= 0,
                f"{key} 单位不统一或非有限非负数")
        require(len(label) <= 14, f"{label} 请缩短标签")
        rows.append((escape(label), value))
    require(len(rows) >= 2, "条形图需至少两项")
    peak = max(v for _, v in rows) or Decimal(1)
    title = escape(spec["title"])
    color = tone(spec)
    marks = []
    table = []
    for i, (label, value) in enumerate(rows):
        y = 44 * i + 16
        width = value * 294 / peak
        display = f"{value:.{int(spec.get('places', 2))}f}"
        table.append(f"<tr><td>{label}</td><td>{value}</td></tr>")
        marks.append(f'<text x="3" y="{y}">{label}</text>'
                     f'<text class="bar-value" x="297" y="{y}" text-anchor="end">{display}</text>'
                     f'<rect class="track" x="3" y="{y+6}" width="294" height="10" rx="4"/>'
                     f'<rect class="bar" x="3" y="{y+6}" width="{width:.2f}" height="10" rx="4"/>')
    refs = citations(dict.fromkeys(ids), facts, sources)
    return (f'<figure class="chart-box tone-{color}" data-chart="bar"><h4 class="chart-title">{title}</h4>'
            f'<p class="chart-sub">{escape(spec["scope"])} · {escape(spec["unit"])}</p>'
            f'<svg class="bar-chart" viewBox="0 0 300 {44*len(rows)}" role="img" aria-label="{title}" font-size="14">'
            + "".join(marks) + '</svg>'
            f'<figcaption class="chart-foot">{escape(spec["note"])} {refs}</figcaption>'
            '<details><summary>数据与口径</summary><table><tbody>' + "".join(table)
            + '</tbody></table></details></figure>')


def assemble(folder, selected=None, prepared=None):
    ledger, facts, claims, metrics = prepared or run(folder, "review")
    sources = {s["source_id"]: s for s in ledger.values()}
    profile = read_json(folder / "country_profile.json")
    header = dict(profile["header"], AS_OF=profile["as_of"], COUNTRY_LABEL=profile["country"],
                  SCOPE_PRODUCT=profile["scope"])
    template = TEMPLATE.read_text(encoding="utf8")
    template = re.sub(r"{{([A-Z0-9_]+)}}", lambda m: escape(header[m[1]]), template)
    used = set()

    def section(match):
        sid, body = match[1], match[0]
        if selected is not None and sid not in selected:
            return ""
        chapter = read_json(folder / "chapters" / f"{sid}.json")

        if profile.get("workflow") == "staged":
            packet = read_json(folder / "chapter_inputs" / f"{sid}.json")
            require(chapter.get("revision") == packet["revision"], f"{sid} 章节依据已变化，请复核")

        analysis = {}

        def token(m):
            kind, key = m.groups()
            if kind == "metric":
                metric = metrics[key]
                refs = citations(metric["facts"], facts, sources)
                return f'<span data-metric="{escape(key)}">{escape(metric["result"])}</span>{refs}'
            if kind == "fact":
                return citations([key], facts, sources)
            row = claims[key]
            require(sid in row["chapters"], f"{key} 未分配给 {sid}")
            used.add((sid, key))
            if row.get("mechanism") and (sid in ("summary", "outlook", "needs") or row["type"] == "disputed"):
                analysis[key] = row
            label = {"direct": "", "synthesis": "综合判断", "scenario": "情景假设",
                     "estimate": "测算", "disputed": "存在争议"}[row["type"]]
            color = {"synthesis": "teal", "scenario": "violet", "estimate": "navy",
                     "disputed": "amber"}.get(row["type"], "navy")
            tag = badge({"status": label, "tone": color})
            refs = citations(row["facts"] + row["counter"], facts, sources)
            return f'<span data-claim="{escape(key)}">{tag}{escape(row["text"])} {refs}</span>'

        figures = chapter["figures"]
        require(isinstance(figures, list), f"{sid} figures 应为数组")
        rendered = []
        for item in figures:
            if isinstance(item, str):
                rendered.append(item)
            elif item.get("type", "bar") == "bar":
                rendered.append(bar_chart(item, facts, metrics, sources))
            else:
                rendered.append(chart(item, facts, metrics, sources, citations))
        figures = rendered
        if not figures:
            body = body.replace('<div class="chapter-figures">【本章图集】</div>', "")
        if chapter.get("status"):
            body = body.replace("    </div>\n    <h2>", "      " + badge(chapter) + "\n    </div>\n    <h2>", 1)
        if sid == "sources":
            body = body.replace("关键洞察", "覆盖范围").replace("应对重点", "研究边界")
        fields = {"本章判断": escape(chapter["title"]), "判断与证据": chapter["finding"],
                  "行动与条件": chapter["action"], "本章图集": "\n".join(figures),
                  "本章正文": chapter_body(chapter, sid)}
        for name, value in fields.items():
            body = body.replace("【" + name + "】", value)
        body = re.sub(r"\[\[(claim|fact|metric):([\w.-]+)\]\]", token, body)
        require("[[" not in body, f"{sid} 未识别的引用标记")
        if analysis:
            panels = []
            for key, row in analysis.items():
                refs = citations(row["facts"] + row["counter"], facts, sources)
                fields = [("适用范围", "scope"), ("影响机制", "mechanism"),
                          ("其他解释", "alternative"), ("应对建议", "decision"),
                          ("判断失效条件", "reversal"), ("争议处理", "resolution")]
                cells = "".join(f'<dt>{label}</dt><dd>{escape(row[field])}</dd>'
                                for label, field in fields if row.get(field))
                panels.append(f'<div class="analysis-entry"><strong>{escape(row["text"])}</strong>'
                              f'{refs}<dl>{cells}</dl></div>')
            drawer = ('<details class="drawer analysis-notes"><summary>判断依据与适用边界'
                      '<span class="s-arrow" aria-hidden="true">▼</span></summary>'
                      '<div class="drawer-body">' + "".join(panels) + '</div></details>')
            body = body.replace("</section>", drawer + "</section>")
        if sid == "sources":
            body = body.replace("</section>", source_table(ledger) + "</section>")
        if sid in ("inventory", "dossiers"):
            target = "inv-filter-table" if sid == "inventory" else "uk-topic-card"
            if target not in body:
                body = re.sub(r'<div class="filter-bar">.*?</div>', "", body, flags=re.S)
        block = BeautifulSoup(body, "html.parser")
        if sid in ("inventory", "dossiers") and block.select_one(".filter-bar"):
            inventory = sid == "inventory"
            attr = "data-cat" if inventory else "data-tgroup"
            groups = list(dict.fromkeys(tag[attr] for tag in block.select(f"[{attr}]")))
            if len(groups) > 1:
                action = "filterInventory" if inventory else "filterTopicCards"
                marker = "data-inv-filter" if inventory else "data-tgrp-btn"
                buttons = []
                for key in groups:
                    require(re.fullmatch(r"[\w.-]+", key), f"无效筛选键 {key}")
                    name = chapter.get("groups", {}).get(key, key)
                    buttons.append(f'<button class="filter-btn" {marker} '
                                   f'onclick="{action}(\'{key}\', this)">{escape(name)}</button>')
                body = body.replace("全部</button>", "全部</button>" + "".join(buttons), 1)

        if profile.get("workflow") == "staged":
            refs = {fid for ref in block.select("[data-facts]") for fid in ref["data-facts"].split()}
            require(refs <= packet["facts"].keys(), f"{sid} 使用了章外事实，请补入事实的 chapters")
        if sid != "sources" and not block.select_one(".insight-bar [data-claim]"):
            require(chapter.get("gap") and chapter["gap"] in block.get_text(),
                    f"{sid} 关键发现需绑定结论或披露具体缺口")
        return body

    html = re.sub(r'<section class="report-section" id="([^"]+)">.*?</section>', section, template, flags=re.S)
    assigned = {(sid, cid) for cid, claim in claims.items() for sid in claim["chapters"]
                if selected is None or sid in selected}
    require(used == assigned, f"未呈现的章节结论 {sorted(assigned - used)}")
    if selected is not None:
        return "\n".join(re.findall(r'<section class="report-section".*?</section>', html, re.S))
    return html


def render(output):
    require(output.suffix.lower() == ".html" and output.resolve() != TEMPLATE.resolve(), "请选择报告 HTML 路径")
    html = assemble(output.parent)
    with NamedTemporaryFile(mode="w", encoding="utf8", dir=output.parent, suffix=".html", delete=False) as tmp:
        tmp.write(html)
    candidate = Path(tmp.name)
    try:
        check(candidate)
        candidate.replace(output)
    finally:
        candidate.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        render(args.output)
    except (ValueError, KeyError, TypeError, OSError, DecimalException) as exc:
        parser.error(str(exc))
