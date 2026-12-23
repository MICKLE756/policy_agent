"""Independent dossier entries, evidence-bound figures and publication review."""
import re
from collections import defaultdict
from itertools import groupby

from bs4 import BeautifulSoup

from .report_model import ask, batches, packed
from .runtime import CHAPTERS, digest, read, refs, require, save, render_report
from . import prompts
from .studies import challenge, compact_sources, report_runner, screening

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
    runner = report_runner(api, folder, packet)
    manifest = read(folder / "packets/index.json") if sid == "dossiers" else {}
    def prepare_entry(group):
        key, facts = group
        uid = sid + "-" + digest(key)[:16]
        if key in manifest and len(packed(facts)) > 80000:
            # Reuse the reviewed topic's support and counterevidence for its dossier.
            study = read(folder / "studies" / manifest[key]["file"])
            cited = {fid for claim in study["claims"] for fid in claim["facts"] + claim["counter"]}
            cited.update(fid for claim in packet["claims"].values() if claim["topic"] == key
                         for fid in claim["facts"] + claim["counter"])
            if cited.intersection(facts):
                facts = {fid: row for fid, row in packet["facts"].items() if fid in cited}
        if len(packed(facts)) > 80000:
            notes, excluded, keep = screening(runner, list(facts.values()), dict(subject=key, chapter=sid), uid)
            save(target / (digest(key)[:16] + "-map.json"), dict(notes=notes, excluded=excluded, keep=keep))
            require(keep, f"{key} 未保留任何档案依据")
            facts = {k: facts[k] for k in keep}
        facts = {fid: {k: v for k, v in row.items() if k not in
                       ("legacy", "chapters", "original_topics") and v is not None}
                 for fid, row in facts.items()}
        context = dict(country=packet["country"], as_of=packet["as_of"], chapter=sid,
                       subject=plans.get(key, key) if sid == "dossiers" else key,
                       facts=facts, sources=compact_sources({f["source_id"]: packet["sources"][f["source_id"]]
                                                            for f in facts.values()}),
                       claims={k: c for k, c in packet["claims"].items()
                               if set(c["facts"] + c["counter"]) <= facts.keys()})
        rules = refs("chapter-briefs/" + sid, "independent-entry")
        data = dict(context, feedback=feedback)
        path = target / (digest(key)[:16] + ".json")
        signature = digest([runner.identity, rules, data, prompts.REVIEW, refs("quality-review")])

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

        if path.exists():
            try:
                old = read(path)
                if (old.get("signature") == signature and old["review"]["verdict"] == "pass"
                        and old["item_hash"] == digest(old["item"])):
                    return validate(old["item"])
            except (ValueError, KeyError, TypeError, AttributeError):
                pass
        return dict(uid=uid, key=key, data=data, context=context, path=path,
                    signature=signature, validate=validate)

    rules = refs("chapter-briefs/" + sid, "independent-entry")
    entries = entry_groups(packet, profile)
    prepared = runner.dispatch(prepare_entry, entries.items())
    available = {item["id"]: item for item in prepared if "id" in item}
    pending = {item["uid"]: item for item in prepared if "uid" in item}

    def persist(job, item, review):
        save(job["path"], dict(key=job["key"], item=item, review=review, signature=job["signature"],
                               revision=digest(job["context"]), item_hash=digest(item)))
        return item

    def write_batch(ids):
        jobs = {uid: pending[uid] for uid in ids}
        data = {uid: job["data"] for uid, job in jobs.items()}
        if len(ids) == 1:
            uid, = ids
            job = jobs[uid]
            for _ in range(2):
                item = ask(api, "entry/" + uid, rules, data[uid], job["validate"])
                review = challenge(api, "entry/" + uid, dict(job["context"], item=item))
                if review["verdict"] == "pass":
                    return [persist(job, item, review)]
                data[uid] = dict(data[uid], feedback=dict(previous=item, review=review))
            raise ValueError(f"{job['key']} 档案复审未通过")

        results = []
        for _ in range(2):
            label = digest(list(data))[:16]

            def validate_entries(obj):
                require(obj.keys() == data.keys(), "档案编号遗漏或超出本批")
                return {uid: jobs[uid]["validate"](item) for uid, item in obj.items()}

            items = runner.checkpoint("entry-batch/" + label, rules +
                "\n逐项独立写作。输入和输出都是按档案编号索引的对象，不得跨档案引用。",
                data, validate_entries)

            def validate_reviews(obj):
                require(obj.keys() == items.keys(), "复审必须覆盖本批全部档案")
                for review in obj.values():
                    require(review["verdict"] in ("pass", "revise") and
                            all(isinstance(review[k], str) and review[k].strip()
                                for k in ("challenge", "finding")), "缺逐项裁决或理由")
                return obj

            reviews = runner.checkpoint("review/entry-batch/" + label,
                prompts.REVIEW + refs("quality-review") +
                "\n独立复核每项原句、范围、例外和反证。按档案编号逐项返回 verdict、challenge、finding。",
                {uid: dict(context=jobs[uid]["context"], item=item) for uid, item in items.items()},
                validate_reviews)
            retry = {}
            for uid, item in items.items():
                review = reviews[uid]
                if review["verdict"] == "pass":
                    results.append(persist(jobs[uid], item, review))
                else:
                    retry[uid] = dict(data[uid], feedback=dict(previous=item, review=review))
            if not retry:
                return results
            data = retry
        raise ValueError("档案复审未通过：" + "、".join(jobs[uid]["key"] for uid in data))

    groups = ([uid for uid, _ in group] for group in
              batches(((uid, job["data"]) for uid, job in pending.items()), limit=90000, count=8))
    for result in runner.dispatch(write_batch, groups):
        available.update((item["id"], item) for item in result)
    return [available[sid + "-" + digest(key)[:16]] for key in entries]


def figure_batches(packet):
    """Keep series together and preserve both sides of reviewed claims."""
    cited = {fid for c in packet["claims"].values() for fid in c["facts"] + c["counter"]}
    cited.update(fid for m in packet["metrics"].values() for fid in m["facts"])
    rows = []
    for fid, fact in packet["facts"].items():
        # Numeric, dated and relationship diagrams require different evidence.
        if (fid not in cited and fact["kind"] not in ("stat", "event", "rule")
                and not any(fact.get(k) for k in ("actor", "action", "conditions", "exceptions", "date"))):
            # Keep qualitative relationships available to the chart planner as a compact index.
            fields = ("fact_id", "kind", "statement", "source_id", "jurisdiction", "product", "family")
            row = {k: fact[k] for k in fields if k in fact}
        else:
            row = {k: v for k, v in fact.items() if v is not None and k not in
                   ("quote", "legacy", "chapters", "original_topics", "locator", "pinpoint")}
            if row.get("action") == row.get("statement"):
                row.pop("action", None)
        rows.append(row)
    if len(packed(rows)) <= 80000:
        return [rows]

    def series(row):
        return tuple(str(row.get(k) or "") for k in
                     ("kind", "unit", "population", "denominator", "family", "product"))

    rows.sort(key=lambda row: (series(row), str(row.get("jurisdiction")), str(row.get("period")),
                               str(row.get("date")), row["fact_id"]))
    # Pack complete comparable series together. Only split a series if it alone exceeds capacity.
    segments = [part for _, seq in groupby(rows, series) for part in batches(seq, limit=78000, count=450)]
    groups = [[row for part in group for row in part] for group in batches(segments, limit=78000, count=450)]
    locations = {row["fact_id"]: i for i, group in enumerate(groups) for row in group}
    by_id = {row["fact_id"]: row for row in rows}
    bridges = []
    pending = {}
    size = 0
    for item in [*packet["claims"].values(), *packet["metrics"].values()]:
        ids = item["facts"] + item.get("counter", [])
        if len({locations[fid] for fid in ids}) <= 1:
            continue
        bundle = {fid: by_id[fid] for fid in ids}
        added = sum(len(packed(row)) + 1 for fid, row in bundle.items() if fid not in pending)
        if pending and size + added > 78000:
            bridges.append(list(pending.values()))
            pending = {}
            size = 0
            added = sum(len(packed(row)) + 1 for row in bundle.values())
        pending.update(bundle)
        size += added
    if pending:
        bridges.append(list(pending.values()))
    groups.extend(bridges)
    return groups


def plan_figures(api, folder, packet, feedback):
    sid = packet["chapter"]
    facts = packet["facts"]
    sources = compact_sources(packet["sources"])
    metrics = packet["metrics"]
    rules = refs("figure-planning", "chart-types", "charts")

    def validate(plan, available=facts, measures=metrics):
        require(isinstance(plan["figures"], list) and plan["reason"].strip(), "缺图表选择依据")
        for spec in plan["figures"]:
            require(isinstance(spec, dict), "需要结构化图表")
            if spec.get("type", "bar") == "bar":
                html = render_report.bar_chart(spec, available, measures, sources)
            else:
                html = render_report.chart(spec, available, measures, sources, render_report.citations)
            require("data-facts=" in html, "图表无引文")
        return plan

    groups = figure_batches(packet)
    context = dict(chapter=sid, country=packet["country"], as_of=packet["as_of"], feedback=feedback)
    if len(groups) == 1:
        plan = ask(api, "figures/" + sid, rules, dict(context, facts=groups[0], metrics=metrics), validate)
    else:
        runner = report_runner(api, folder, packet)

        def propose(item):
            i, group = item
            ids = {row["fact_id"] for row in group}
            local = {k: m for k, m in metrics.items() if set(m["facts"]) <= ids}
            available = {fid: facts[fid] for fid in ids}
            data = dict(context, facts=group, metrics=local)
            return runner.checkpoint(f"figures/{sid}/part-{i}", rules +
                                     "\n只为本批有充分依据的比较、事件和关系提图，缺少可比项时说明原因。",
                                     data, lambda obj: validate(obj, available, local))

        proposals = runner.dispatch(propose, enumerate(groups))
        figures = {digest(f): f for part in proposals for f in part["figures"]}
        choices = list(figures.values())

        def select(obj):
            selected = obj["selected"]
            require(isinstance(selected, list) and all(type(i) is int and 0 <= i < len(choices)
                    for i in selected) and len(set(selected)) == len(selected), "图表选择编号无效")
            return validate(dict(figures=[choices[i] for i in selected], reason=obj["reason"]))

        plan = runner.checkpoint("figures/" + sid + "/select", rules +
            "\n从已校验候选中选取互补图表，覆盖核心判断、反证和完整序列。仅返回 {selected:[从0开始的序号],reason}。",
            dict(context, candidates=choices, claims=[c["text"] for c in packet["claims"].values()],
                 reasons=[p["reason"] for p in proposals]), select)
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
    profile = read(folder / "country_profile.json")
    data["country"] = profile["country"]
    data["as_of"] = profile["as_of"]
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
