"""Offline SVG figures. Numeric marks resolve to evidence or computed measures."""
from decimal import Decimal
from math import isfinite
from html import escape

from check_report import require

COLORS = ("#1e40af", "#047857", "#b45309", "#6d28d9", "#be123c", "#0f766e")


def text(x, y, value, anchor="start", color="#334155"):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{color}">'
            f'{escape(str(value))}</text>')


def box(x, y, w, h, color, radius=3):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{color}"/>'


def segment(x1, y1, x2, y2, color="#cbd5e1"):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="1.5"/>'


def short(label, limit):
    require(isinstance(label, str) and 0 < len(label) <= limit, f"请将图标签缩短至 {limit} 字符以内 {label}")
    return label


def axis_limit(width):
    """横轴标签至少允许 6 个字符，6 个点时可以写下 2024Q1。"""
    return max(6, int(width / 8))


def series_chart(spec, number):
    labels = spec["labels"]
    series = spec["series"]
    require(2 <= len(labels) <= 6 and 1 <= len(series) <= len(COLORS), "分图展示过长的序列")
    rows = []
    marks = []
    for i, (name, keys) in enumerate(series):
        require(len(keys) == len(labels), "系列与横轴不等长")
        rows.append([number(key, f"{name} · {label}") for label, key in zip(labels, keys)])
        x, y = 12 + i % 2 * 156, 16 + i // 2 * 20
        marks.extend([box(x, y - 10, 10, 10, COLORS[i]), text(x + 15, y, short(name, 9))])
    top = 30 + (len(rows) + 1) // 2 * 20
    width = 264 / len(labels)
    stacked = spec["type"] == "stacked"
    low = min(0, min(min(row) for row in rows))
    if stacked:
        require(low == 0 and len(rows) > 1, "堆叠图需要两组以上互斥非负数")
        high = max(sum(col) for col in zip(*rows))
    else:
        high = max(0, max(max(row) for row in rows))
    if high == low:
        high = low + 1
    scale = 132 / (high - low)
    zero = top + high * scale
    for level in [high, (high + low) / 2, low]:
        y = zero - level * scale
        marks.extend([text(44, y + 4, f"{level:.4g}", "end"), segment(48, y, 314, y)])
    marks.append(segment(48, zero, 314, zero, "#64748b"))
    for j, label in enumerate(labels):
        x = 48 + width * (j + .5)
        marks.append(text(x, top + 154, short(label, axis_limit(width)), "middle"))
        base = zero
        for i, row in enumerate(rows):
            y = zero - row[j] * scale
            if stacked:
                base -= row[j] * scale
                marks.append(box(x - width * .3, base, width * .6, row[j] * scale, COLORS[i], 0))
            else:
                if j:
                    marks.append(segment(x - width, zero - row[j-1] * scale, x, y, COLORS[i]))
                marks.append(f'<circle cx="{x}" cy="{y}" r="3.5" fill="{COLORS[i]}"/>')
    return marks, top + 166


def waterfall(spec, number):
    rows = spec["rows"]
    require(2 <= len(rows) <= 6, "瀑布图需 2–6 项，首项为基数")
    current = 0
    values = [current]
    for label, key in rows:
        current += number(key, label)
        values.append(current)
    low, high = min(values), max(values)
    scale = 130 / (high - low or 1)
    zero = 26 + high * scale
    marks = [segment(3, zero, 317, zero)]
    width = 318 / len(values)
    for i, (label, _) in enumerate([*rows, ("合计", None)]):
        total = i == len(rows)
        a, b = (0, current) if total else (values[i], values[i+1])
        color = COLORS[0] if total or i == 0 else COLORS[1] if b >= a else COLORS[4]
        x = 1 + width * (i + .5)
        y = zero - max(a, b) * scale
        marks.append(box(x - width * .34, y, width * .68, abs(b - a) * scale, color))
        marks.append(text(x, y - 6, f"{b-a:.4g}", "middle", color))
        marks.append(text(x, 178, short(label, axis_limit(width)), "middle"))
        if not total:
            marks.append(segment(x + width * .34, zero - b * scale, x + width * .66, zero - b * scale))
    return marks, 190


def matrix(spec, number):
    columns = spec["labels"]
    require(1 <= len(columns) <= 5 and spec["rows"], "矩阵需行和 1–5 列")
    width = 234 / len(columns)
    marks = [text(84 + (j + .5) * width, 16, short(label, axis_limit(width)), "middle")
             for j, label in enumerate(columns)]
    cells = []
    for i, (label, keys) in enumerate(spec["rows"]):
        require(len(keys) == len(columns), "矩阵列数不符")
        marks.append(text(2, 44 + i * 32, short(label, 6)))
        for j, key in enumerate(keys):
            cells.append((84 + j * width, 25 + i * 32, number(key, f"{label} · {columns[j]}")))
    low = min(v for _, _, v in cells)
    high = max(v for _, _, v in cells)
    for x, y, value in cells:
        fraction = (value - low) / (high - low or 1)
        color = ("#eff6ff", "#bfdbfe", "#93c5fd", "#1d4ed8", "#1e3a8a")[int(fraction * 4)]
        marks.extend([box(x, y, width - 3, 29, color),
                      text(x + (width - 3) / 2, y + 19, f"{value:.4g}", "middle",
                           "#fff" if fraction >= .75 else "#0f172a")])
    return marks, 28 + len(spec["rows"]) * 32


def timeline(spec, facts, record):
    lanes = spec["lanes"]
    require(len(lanes) == 2 and spec["events"], "时间轴需两条泳道及事件")
    marks = []
    height = 36 + len(spec["events"]) * 52
    for i, lane in enumerate(lanes):
        x = 4 + i * 160
        marks.extend([text(x + 76, 16, short(lane, 11), "middle", COLORS[i]),
                      segment(x + 4, 24, x + 4, height - 8)])
    for i, (lane, label, fid) in enumerate(spec["events"]):
        require(lane in (0, 1) and facts[fid]["kind"] == "event", "事件缺泳道或日期事实")
        date = facts[fid]["date"]
        record(fid, label, date)
        x, y = 8 + lane * 160, 28 + i * 52
        marks.extend([box(x + 5, y, 144, 46, ("#eff6ff", "#ecfdf5")[lane]),
                      text(x + 10, y + 17, short(date, 15), color=COLORS[lane]),
                      text(x + 10, y + 36, short(label, 10))])
    return marks, height


def relations(spec, record):
    """A directed edge list retains branch labels even in narrow three-column cards."""
    marks = []
    require(spec["edges"], "缺关系")
    for i, (left, action, right, fid) in enumerate(spec["edges"]):
        y = 4 + i * 46
        record(fid, f"{left} → {right}", action)
        marks.extend([box(1, y, 110, 38, "#eff6ff"), box(209, y, 110, 38, "#ecfdf5"),
                      text(56, y + 24, short(left, 8), "middle", COLORS[0]),
                      text(264, y + 24, short(right, 8), "middle", COLORS[1]),
                      text(160, y + 15, short(action, 7), "middle"),
                      segment(114, y + 24, 204, y + 24, "#64748b"),
                      f'<path d="M197 {y+20} l8 4 -8 4Z" fill="#64748b"/>'])
    return marks, len(spec["edges"]) * 46 + 5


def sankey(spec, number):
    flows = []
    totals = [{}, {}]
    for left, right, key in spec["flows"]:
        value = number(key, f"{left} → {right}")
        require(value > 0, "流量须为正值")
        flows.append((left, right, value))
        for side, label in enumerate((left, right)):
            totals[side][label] = totals[side].get(label, 0) + value
    require(len(flows) >= 2, "至少两条可追溯流向")
    scale = 140 / sum(totals[0].values())
    positions = [{}, {}]
    marks = []
    for side, groups in enumerate(totals):
        y = 6
        for label, value in groups.items():
            positions[side][label] = y
            marks.extend([box(82 + side * 150, y, 6, value * scale, COLORS[side], 0),
                          text(77 if not side else 243, y + value * scale / 2 + 4,
                               short(label, 6), "start" if side else "end")])
            y += value * scale + 18
    for left, right, value in flows:
        height = value * scale
        a, b = positions[0][left] + height / 2, positions[1][right] + height / 2
        marks.append(f'<path d="M88 {a} C155 {a} 165 {b} 232 {b}" fill="none" '
                     f'stroke="#0f766e" stroke-opacity=".45" stroke-width="{height}"/>')
        positions[0][left] += height
        positions[1][right] += height
    return marks, 154 + 18 * (max(map(len, totals)) - 1)


def chart(spec, facts, metrics, sources, citations):
    ids = []
    table = []
    kind = spec["type"]

    def record(key, label, display):
        keys = metrics[key]["facts"] if key in metrics else [key]
        ids.extend(keys)
        refs = citations(keys, facts, sources)
        table.append(f"<tr><td>{escape(label)}</td><td>{escape(str(display))} {refs}</td></tr>")

    def number(key, label):
        data = metrics[key] if key in metrics else facts[key]
        value = Decimal(str(data["result"] if key in metrics else data["value"]))
        require(value.is_finite() and data["unit"] == spec["unit"], f"{key} 数值或单位错误")
        record(key, label, value)
        numeric = float(value)
        require(isfinite(numeric) and abs(numeric) < 1e100, "请先换算成便于阅读的单位")
        return numeric

    if kind == "timeline":
        marks, height = timeline(spec, facts, record)
    elif kind in ("decision", "network"):
        marks, height = relations(spec, record)
    else:
        renderers = {"line": series_chart, "stacked": series_chart, "sensitivity": series_chart,
                     "waterfall": waterfall, "heatmap": matrix, "sankey": sankey}
        require(kind in renderers, f"不支持的图型 {kind}")
        if kind in ("sankey", "stacked", "sensitivity"):
            require(spec.get("basis"), f"{kind} 须说明流向、互斥分项或情景依据")
        marks, height = renderers[kind](spec, number)
    title = escape(spec["title"])
    scope = escape(spec["scope"])
    if spec.get("unit"):
        scope += " · " + escape(spec["unit"])
    if spec.get("basis"):
        scope += " · " + escape(spec["basis"])
    refs = citations(dict.fromkeys(ids), facts, sources)
    return (f'<figure class="chart-box" data-chart="{kind}"><h4 class="chart-title">{title}</h4>'
            f'<p class="chart-sub">{scope}</p><svg viewBox="0 0 320 {height}" role="img" '
            f'aria-label="{title}" font-size="12.5">' + "".join(marks) + '</svg>'
            f'<figcaption class="chart-foot">{escape(spec["note"])} {refs}</figcaption>'
            '<details><summary>数据与依据</summary><table><tbody>' + "".join(table)
            + '</tbody></table></details></figure>')
