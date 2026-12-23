"""Independent dossier entries, evidence-bound figures and publication review."""
import re
from collections import defaultdict

from bs4 import BeautifulSoup

from .report_model import ask, packed
from .runtime import CHAPTERS, digest, read, refs, require, save, render_report
from .studies import challenge, compact_sources, screening

WEIGHTS = dict(evidence=25, comparison=20, insight=20, coverage=15, charts=10, presentation=10)
PASS = 85


def entry_groups(packet, profile):
    groups = defaultdict(dict)
    topic = packet["chapter"] == "dossiers"
    if topic:
        for plan in profile["topics"]:
            groups[plan["id"]] = {}
    for fid, f in packet["facts"].items():
        src = packet["sources"][f["source_id"]]
        if topic:
            keys = f["topics"]
        elif f.get("instrument_id") or f["kind"] == "rule" or (
                src["role"] == "statute" and "important-laws" in f["chapters"]):
            origin = src.get("origin_id")
            keys = [f.get("instrument_id") or (origin if origin and origin != "unknown" else f["source_id"])]
        else:
            continue
        for key in keys:
            groups[key][fid] = f
    return groups


def draft_entries(api, folder, packet, feedback):
    sid = packet["chapter"]
    if sid not in ("dossiers", "important-laws"):
        return []
    profile = read(folder / "country_profile.json")
    plans = {p["id"]: p for p in profile["topics"]}
    target = folder / "entries" / ("topics" if sid == "dossiers" else "laws")
    target.mkdir(parents=True, exist_ok=True)
    items = []
    for key, facts in entry_groups(packet, profile).items():
        uid = sid + "-" + digest(key)[:16]
        if len(packed(facts)) > 80000:
            notes, excluded, keep = screening(api, list(facts.values()), dict(subject=key, chapter=sid), uid)
            save(target / (digest(key)[:16] + "-map.json"), dict(notes=notes, excluded=excluded, keep=keep))
            require(keep, f"{key} 未保留任何档案依据")
            facts = {k: facts[k] for k in keep}
        context = dict(country=packet["country"], as_of=packet["as_of"], chapter=sid,
                       subject=plans.get(key, key) if sid == "dossiers" else key,
                       facts=facts, sources=compact_sources({f["source_id"]: packet["sources"][f["source_id"]]
                                                            for f in facts.values()}),
                       claims={k: c for k, c in packet["claims"].items()
                               if set(c["facts"] + c["counter"]) <= facts.keys()})
        rules = refs("chapter-briefs/" + sid, "independent-entry")
        data = dict(context, feedback=feedback)

        def validate(item):
            panels = item["panels"]
            require(isinstance(panels, list) and len(panels) >= 2 and item["title"].strip()
                    and item["answer"].strip(), "档案缺标题、简答或独立面板")
            for panel in panels:
                require(panel["label"].strip() and panel["text"].strip()
                        and panel.get("role", "") in ("", "act", "trg"), "面板格式错误")
            require(len({p["label"].strip() for p in panels}) == len(panels), "档案面板标题重复")
            item = dict(title=item["title"], answer=item["answer"], panels=panels, id=uid, group=uid)
            raw = packed(item)
            used = set(re.findall(r"\[\[fact:([\w.-]+)\]\]", raw))
            require(used <= facts.keys() and (used or not facts)
                    and "[[" not in re.sub(r"\[\[fact:[\w.-]+\]\]", "", raw), "档案须引用本项事实")
            return item

        for attempt in range(2):
            item = ask(api, "entry/" + uid, rules, data, validate)
            review = challenge(api, "entry/" + uid, dict(context, item=item))
            if review["verdict"] == "pass":
                save(target / (digest(key)[:16] + ".json"), dict(key=key, item=item, review=review,
                                                   revision=digest(context), item_hash=digest(item)))
                items.append(item)
                break
            data["feedback"] = dict(previous=item, review=review)
        else:
            raise ValueError(f"{key} 档案复审未通过")
    return items


def plan_figures(api, folder, packet, feedback):
    sid = packet["chapter"]
    facts = packet["facts"]
    sources = compact_sources(packet["sources"])
    metrics = packet["metrics"]
    rules = refs("figure-planning", "chart-types", "charts")

    def validate(plan):
        require(isinstance(plan["figures"], list) and plan["reason"].strip(), "缺图表选择依据")
        for spec in plan["figures"]:
            require(isinstance(spec, dict), "需要结构化图表")
            if spec.get("type", "bar") == "bar":
                html = render_report.bar_chart(spec, facts, metrics, sources)
            else:
                html = render_report.chart(spec, facts, metrics, sources, render_report.citations)
            require("data-facts=" in html, "图表无引文")
        return plan

    candidates = [{k: v for k, v in f.items() if k not in ("legacy", "quote", "chapters")}
                  for f in facts.values()]
    if len(packed(candidates)) > 80000:
        _, _, keep = screening(api, candidates, dict(chapter=sid, task="保留可视化证据与完整可比序列"), "figures")
        retained = set(keep)
        candidates = [row for row in candidates if row["fact_id"] in retained]
    plan = ask(api, "figures/" + sid, rules, dict(chapter=sid, country=packet["country"],
               as_of=packet["as_of"], facts=candidates, metrics=metrics, feedback=feedback), validate)
    target = folder / "figure_plans"
    target.mkdir(exist_ok=True)
    save(target / (sid + ".json"), dict(plan, revision=packet["revision"]))
    return plan


def assess(api, folder, prepared, fragments, attempt):
    rows = {}
    for sid, html in fragments.items():
        doc = BeautifulSoup(html, "html.parser")
        chapter = read(folder / "chapters" / (sid + ".json"))
        rows[sid] = dict(title=chapter["title"], finding=chapter["finding"], action=chapter["action"],
                         text=doc.get_text(" ", strip=True), charts=len(doc.select("figure")),
                         entries=len(doc.select("details.drawer")), pages=len(doc.select(".sec-page")),
                         claims=list(dict.fromkeys(t["data-claim"] for t in doc.select("[data-claim]"))),
                         facts=sorted({k for t in doc.select("[data-facts]") for k in t["data-facts"].split()}))
    used = {k for row in rows.values() for k in row["claims"]}
    data = dict(chapters=rows, claims={k: prepared[2][k] for k in sorted(used)},
                gaps=read(folder / "integration.json")["plan"]["gaps"], weights=WEIGHTS)
    cited = sorted({k for row in rows.values() for k in row["facts"]})
    evidence = {k: {field: prepared[1][k].get(field) for field in
                    ("source_id", "quote", "jurisdiction", "period", "unit", "denominator")} for k in cited}
    data["evidence"] = evidence
    if len(packed(evidence)) > 60000:
        overhead = len(packed({k: {f: v for f, v in row.items() if f != "quote"}
                               for k, row in evidence.items()}))
        budget = max(40, (60000 - overhead) // max(1, len(evidence)))
        trimmed = {}
        for key, row in evidence.items():
            quote = row.get("quote") or ""
            trimmed[key] = dict(row, quote=quote if len(quote) <= budget else quote[:budget] + "…")
        data["evidence"] = trimmed
        data["evidence_scope"] = "引用原句超过容量，已按条截取并保留全部引用编号"
    data["country"] = read(folder / "country_profile.json")["country"]
    data["as_of"] = folder.name
    if len(packed(data)) > 110000:
        budget = max(400, 110000 // max(1, len(rows) * 4))
        for sid, row in rows.items():
            text = row.get("text") or ""
            row["text"] = text if len(text) <= budget else text[:budget] + "…"
            row["review"] = read(folder / "chapter_reviews" / (sid + ".json"))["finding"]
            row["headings"] = [t.get_text(" ", strip=True) for t in
                               BeautifulSoup(fragments[sid], "html.parser").select("h3,h4,summary")]

    def validate(obj):
        scores = obj["scores"]
        for k, maximum in WEIGHTS.items():
            require(type(scores[k]) is int and 0 <= scores[k] <= maximum
                    and obj["reasons"][k].strip(), f"{k} 评分或理由错误")
        total = sum(scores[k] for k in WEIGHTS)
        repair = obj["repair"]
        require(isinstance(obj["critical"], list) and isinstance(repair, dict)
                and repair.keys() <= rows.keys() and all(v.strip() for v in repair.values()),
                "总审未指定有效章节")
        require(total >= PASS or repair or obj["critical"], "低分必须指定返工章节")
        return obj

    result = ask(api, f"quality/{attempt}", refs("publication-review"), data, validate)
    # Model ratings are upper bounds. Count unique text rather than generated IDs.
    caps = WEIGHTS.copy()
    critical = result["critical"]
    if set(rows) == set(CHAPTERS):
        distinct = {prepared[2][k]["text"].strip() for k in used}
        if len(distinct) <= 1:
            critical.append("全稿只有一项独立判断，需要补充研究")
        if not any(prepared[2][k]["type"] in ("synthesis", "disputed") for k in used):
            caps["comparison"] = 4
        if not any(row["charts"] for row in rows.values()):
            caps["charts"] = 0
        if not any(prepared[2][k].get("reversal") for k in used):
            caps["insight"] = 4
        if not rows["dossiers"]["entries"]:
            critical.append("缺少议题档案")
    adjusted = {k: min(caps[k], result["scores"][k]) for k in caps}
    total = sum(adjusted.values())
    if not critical and total < PASS and not result["repair"]:
        result["repair"] = {sid: "根据评分依据修正薄弱项 " + packed(result["reasons"]) for sid in rows}
    result.update(adjusted=adjusted, total=total, revision=digest(fragments),
                  passed=total >= PASS and not result["repair"] and not critical)
    save(folder / f"quality-{attempt}.json", result)
    save(folder / "quality.json", result)
    return result
