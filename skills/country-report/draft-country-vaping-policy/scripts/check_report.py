"""检查报告结构、同章图集和证据引用。用法见 SKILL.md。"""
from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup

TEMPLATE = Path(__file__).resolve().parents[1] / "assets/report_template.html"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def index_rows(rows, key):
    require(isinstance(rows, list), f"{key} 应来自数组")
    result = {}
    for row in rows:
        require(isinstance(row, dict), f"{key} 记录格式错误")
        value = row.get(key)
        require(isinstance(value, str) and value.strip() and value not in result,
                f"{key} 缺失或重复 {value}")
        result[value] = row
    return result


def read_evidence(folder, ledger, rows=None):
    data = rows if rows is not None else read_json(folder / "facts.json")
    facts = index_rows(data.get("Facts") if isinstance(data, dict) else data, "fact_id")
    sources = index_rows(list(ledger.values()), "source_id")
    texts = {}
    for fid, fact in facts.items():
        source = sources.get(fact.get("source_id"))
        require(source, f"{fid} 无对应来源")
        match = re.fullmatch(r"L\s*(\d+)(?:\s*[-–]\s*L?\s*(\d+))?", fact.get("locator", ""))
        quote = fact.get("quote", "").strip()
        require(match and quote, f"{fid} 缺原句或行号无效")
        start = int(match[1])
        end = int(match[2] or start)
        require(1 <= start <= end, f"{fid} 行号范围错误")
        if source.get("text_path"):
            path = folder / source["text_path"]
            if path not in texts:
                texts[path] = path.read_text(encoding="utf-8-sig").splitlines()
            lines = texts[path]
            actual = " ".join(lines[start - 1:end])
            require(end <= len(lines) and " ".join(quote.split()) in " ".join(actual.split()),
                    f"{fid} 原句与快照指定行不符")
    print(f"核对 {len(texts)} 份原文快照，其余来源需人工回查")
    return facts


def check_references(doc, ledger, facts, require_table=True):
    seen = set()
    for row in doc.select(".sources-filter-table tbody tr"):
        cells = row.find_all("td", recursive=False)
        require(len(cells) >= 2, "来源行缺少编号或文书")
        sid = cells[0].get_text(strip=True)
        require(sid in ledger and sid not in seen, f"来源行重复或未知 {sid}")
        link = cells[1].find("a")
        href = link.get("href") if link else ""
        require(href == (ledger[sid].get("url") or ""), f"{sid} 底账 URL 不符")
        seen.add(sid)
    if require_table:
        require(seen == set(ledger), f"来源表缺少 {sorted(set(ledger) - seen)}")
    else:
        require(seen <= set(ledger), f"来源行重复或未知 {sorted(seen - set(ledger))}")
    for ref in doc.select(".sref, .local-ref"):
        sid = ref.get_text(strip=True).removeprefix("本地材料").strip()
        require(sid in ledger, f"未知引文 {sid}")
        source = ledger[sid]
        url = source.get("url")
        if url:
            require(ref.name == "a" and ref.get("href") == url and re.match(r"https?://", url),
                    f"{sid} 引文 URL 错误")
        else:
            require("local-ref" in ref["class"] and not ref.has_attr("href"), f"{sid} 本地标记错误")
        ids = ref.get("data-facts", "").split()
        require(ids, f"{sid} 引文缺少 data-facts")
        for fid in ids:
            require(fid in facts and facts[fid]["source_id"] == source["source_id"],
                    f"{sid} 未匹配事实 {fid}")


def check_figures(section, ledger):
    sid = section["id"]
    groups = section.select(".chapter-figures")
    boxes = section.select(".chart-box")
    if not boxes:
        require(not groups and not section.select("img, svg"), f"{sid} 图集为空或图片缺少图盒")
        print(f"提示 {sid} 无图，复查是否有可画的规则关系或数据")
        return 0
    require(len(groups) == 1 and groups[0].parent is section, f"{sid} 所有图须在同一章级图集")
    children = groups[0].find_all(recursive=False)
    require(len(children) == len(boxes) and all(box.parent is groups[0] for box in boxes),
            f"{sid} 每图须直接放入图集")
    require(len(section.select("svg, img")) == len(boxes), f"{sid} 每盒一图")
    for i, box in enumerate(boxes, 1):
        label = f"{sid} 图 {i}"
        title = box.select_one(".chart-title")
        foot = box.select_one(".chart-foot")
        require(box.name == "figure" and title and title.get_text(strip=True)
                and foot and foot.get_text(strip=True), f"{label} 缺图题或图注")
        media = box.select("img, svg")
        require(len(media) == 1, f"{label} 每盒一图")
        graphic = media[0]
        if graphic.name == "svg":
            require(graphic.get("viewbox") and graphic.get("aria-label")
                    and graphic.select_one("rect, path, line, circle, polyline, polygon, ellipse, use"),
                    f"{label} 缺 viewBox、说明或图形")
        else:
            require(graphic.get("alt"), f"{label} 缺图片说明")
        ids = foot.get("data-ledger", "").split()
        if ids:
            require(sid == "sources" and set(ids) <= set(ledger), f"{label} 底账编号错误")
        else:
            require(foot.select_one(".sref, .local-ref"), f"{label} 无事实引文")
    return len(boxes)


def ordered_subset(ids, expected):
    if not ids or len(ids) != len(set(ids)):
        return False
    positions = []
    for item in ids:
        if item not in expected:
            return False
        positions.append(expected.index(item))
    return positions == sorted(positions)


def main(path, fragments=False):
    html = path.read_text(encoding="utf-8-sig")
    doc = BeautifulSoup(html, "html.parser")
    template = BeautifulSoup(TEMPLATE.read_text(encoding="utf-8"), "html.parser")
    sections = doc.select("section.report-section")
    expected = [s["id"] for s in template.select("section.report-section")]
    ids = [s.get("id") for s in sections]
    same_script = [x.get_text() for x in doc.find_all("script")] == [x.get_text() for x in template.find_all("script")]
    fragment = bool(fragments) or (ids != expected and ordered_subset(ids, expected) and not same_script)
    if fragment:
        require(ordered_subset(ids, expected), "片段章节不在模板顺序内")
    else:
        require(ids == expected, "章节缺失或顺序错误")
    require(not re.search(r"\{\{[A-Z0-9_]+\}\}|【(?:本章判断|判断与证据|行动与条件|本章图集|本章正文)】", html),
            "模板占位未替换")
    if not fragment:
        for tag in ("script", "style"):
            require([x.get_text() for x in doc.find_all(tag)] == [x.get_text() for x in template.find_all(tag)],
                    f"模板 {tag} 与报告不一致")
    require(not doc.select("script[src], link[href], iframe, object, embed, image, [srcset]"), "外链资源或嵌入对象")
    for img in doc.select("img"):
        match = re.fullmatch(r"data:image/(?:png|jpeg|webp);base64,(.+)", img.get("src", ""))
        require(match and base64.b64decode(match[1], validate=True), "图片须内嵌为 base64")
    ids = [tag["id"] for tag in doc.select("[id]")]
    require(len(ids) == len(set(ids)), "HTML 存在重复 id")
    for link in doc.select('a[href^="#"]'):
        target = link["href"][1:]
        require(target in ids or (fragment and target in expected), f"无效锚点 {link['href']}")
    ledger_path = path.parent / "ledger_sources.json"
    ledger = facts = None
    if not (fragment and not ledger_path.exists()):
        ledger = index_rows(read_json(ledger_path), "s")
        facts = read_evidence(path.parent, ledger)
        require(ledger and facts, "完整报告需要来源底账和已核实的事实")
        if doc.select_one(".report-section:not(#sources)"):
            require(doc.select_one(".report-section:not(#sources) .sref, .report-section:not(#sources) .local-ref"),
                    "正文缺少事实引文")
        check_references(doc, ledger, facts, require_table=not fragment)
    total = 0
    for section in sections:
        sid = section["id"]
        require(section.select_one("h2") and section.select_one(".insight-bar"), f"{sid} 缺章头")
        if section.select_one(".sec-deck"):
            pages = section.select(".sec-deck > .sec-page")
            tabs = section.select(".sec-pager .pager-tab")
            require(pages and len(pages) == len(tabs) and "active" in pages[0].get("class", []),
                    f"{sid} 分页数量或首页错误")
        total += check_figures(section, ledger or {})
    if ledger is None:
        print(f"通过片段 {len(sections)} 章，{total} 幅图，未附底账")
        return
    label = "片段" if fragment else "报告"
    print(f"通过{label} {len(sections)} 章，{total} 幅图，{len(ledger)} 项来源，{len(facts)} 条事实")


if __name__ == "__main__":
    args = [arg for arg in sys.argv[1:] if arg != "--fragments"]
    if len(args) != 1:
        sys.exit("用法：python check_report.py [--fragments] 报告.html")
    try:
        main(Path(args[0]), fragments="--fragments" in sys.argv[1:])
    except (OSError, ValueError, TypeError, KeyError) as exc:
        sys.exit(f"检查失败 {exc}")
