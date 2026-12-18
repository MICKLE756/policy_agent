"""Render reusable report components from chapter data."""
from html import escape

from check_report import require

BADGES = {"emerald": "ok", "amber": "warn", "crimson": "dead",
          "violet": "pend", "navy": "navy", "teal": "teal"}


def tone(item):
    name = item.get("tone", "navy")
    require(name in BADGES, f"未知色彩 {name}")
    return name


def badge(item):
    if not item.get("status"):
        return ""
    return f'<span class="badge b-{BADGES[tone(item)]}">{escape(item["status"])}</span>'


def card(kind, item):
    title = escape(item["title"])
    color = tone(item)
    status = badge(item)
    if kind == "timeline":
        return (f'<div class="tl-card tone-{color}"><div class="tl-top">'
                f'<span class="tl-dt">{escape(item["date"])}</span>{status}</div>'
                f'<div class="tl-tt">{title}</div><div class="tl-ds">{escape(item["text"])}</div></div>')
    if kind == "kpis":
        notes = "".join(f"<span>{escape(x)}</span>" for x in item["lines"])
        return (f'<div class="kpi-card tone-{color}"><div class="kpi-label">{title}</div>'
                f'<div class="kpi-num">{escape(item["value"])}</div>'
                f'<div class="kpi-tags">{notes}</div>'
                f'<div class="kpi-foot">{status}{escape(item["refs"])}</div></div>')
    bullets = "".join(f"<li>{escape(x)}</li>" for x in item["lines"])
    return f'<div class="mini-card tone-{color}"><h4>{title}{status}</h4><ul>{bullets}</ul></div>'


def drawer(item, sid):
    attrs = ""
    cls = "drawer"
    if sid == "dossiers":
        cls += " uk-topic-card"
        attrs = f' data-tgroup="{escape(item["group"])}"'
    if item.get("open"):
        attrs += " open"
    panels = []
    for part in item["panels"]:
        role = part.get("role", "")
        require(role in ("", "act", "trg"), "面板角色须为空、act 或 trg")
        panels.append(f'<div class="enc-panel {role}"><div class="enc-k">{escape(part["label"])}</div>'
                      f'<div class="enc-v">{escape(part["text"])}</div></div>')
    return (f'<details class="{cls}" id="{escape(item["id"])}"{attrs}>'
            f'<summary><span class="s-left">{badge(item)}{escape(item["title"])}</span>'
            '<span class="s-arrow" aria-hidden="true">▼</span></summary><div class="drawer-body">'
            f'<div class="enc-summary-box">{escape(item["answer"])}</div>'
            f'<div class="visual-group">{"".join(panels)}</div></div></details>')


def blocks(rows, sid):
    parts = []
    for block in rows:
        kind = block["type"]
        if block.get("heading"):
            parts.append(f'<h3>{escape(block["heading"])}</h3>')
        if kind == "html":
            parts.append(block["html"])
            continue
        require(block["items"], f"{sid} 的 {kind} 组件为空")
        if kind == "drawers":
            parts.extend(drawer(item, sid) for item in block["items"])
        else:
            require(kind in ("cards", "kpis", "timeline"), f"未知组件 {kind}")
            content = "".join(card(kind, item) for item in block["items"])
            parts.append(f'<div class="visual-group {kind}">{content}</div>')
    return '<div class="section-blocks">' + "".join(parts) + '</div>'


def chapter_body(chapter, sid):
    body = chapter.get("body", "")
    if chapter.get("blocks"):
        body += blocks(chapter["blocks"], sid)
    pages = chapter.get("pages", [])
    if not pages:
        return body
    if len(pages) == 1:
        return body + blocks(pages[0]["blocks"], sid)
    deck = sid + "-deck"
    tabs = []
    panels = []
    for index, page in enumerate(pages):
        active = " active" if index == 0 else ""
        content = blocks(page["blocks"], sid)
        table = " inv-table-page" if "inv-filter-table" in content else ""
        tabs.append(f'<button class="pager-tab{active}" onclick="goSecPage(\'{deck}\',{index})">'
                    f'{escape(page["title"])}</button>')
        panels.append(f'<div class="sec-page{active}{table}">{content}</div>')
    return (body + f'<div class="sec-pager" data-deck="{deck}"><div class="pager-tabs">{"".join(tabs)}</div>'
            f'<div class="pager-ctrl"><span class="pager-count">第 1 / {len(pages)} 页</span>'
            f'<button class="pager-arrow" onclick="stepSecPage(\'{deck}\',-1)" disabled>‹ 上一页</button>'
            f'<button class="pager-arrow" onclick="stepSecPage(\'{deck}\',1)">下一页 ›</button></div></div>'
            f'<div class="sec-deck" id="{deck}">{"".join(panels)}</div>')
