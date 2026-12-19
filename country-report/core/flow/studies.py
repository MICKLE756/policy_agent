"""Plan, study in isolated calls, challenge independently, then build chapter packets."""
from itertools import zip_longest

from . import prompts
from .runtime import (CHAPTERS, TOPICS, digest, index, read, refs, require, research,
                      save, stages)
from .report_model import ask, batches, cache_model, packed


def compact_sources(sources):
    # 原始审计逐块存档，写作只传版本与可核查的来源信息。
    return {sid: {k: v for k, v in row.items() if k not in ("audit", "text_path")}
            for sid, row in sources.items()}


def reduce_notes(api, notes, task, limit=55000):
    """Keep all map outputs on disk, synthesise long lists hierarchically."""
    for level in range(6):
        if len(packed(notes)) <= limit:
            return notes
        result = []
        for i, group in enumerate(batches(notes, limit=30000)):
            def validate(obj):
                require(isinstance(obj["summary"], str) and obj["summary"].strip(), "归纳结果为空")
                return obj["summary"]
            result.append(ask(api, f"{task}/reduce/{level}/{i}",
                              "合并重复表述，保留文书编号、适用边界、冲突和反证，输出 {summary}。",
                              group, validate))
        notes = result
    raise ValueError(f"{task} 归纳超出输入容量，保留所有原始记录")


def screening(api, rows, context, task):
    """Map every fact, including counterevidence. No prefix sampling."""
    summaries, excluded, retained = [], {}, []
    for i, group in enumerate(batches(rows, count=45)):
        ids = set(index(group, "fact_id"))

        def validate(obj):
            keep = research.items(obj, "keep", allow_empty=True)
            omit = obj["excluded"]
            require(isinstance(omit, dict) and all(str(v).strip() for v in omit.values())
                    and set(keep).isdisjoint(omit) and set(keep) | omit.keys() == ids
                    and obj["summary"], "筛选未逐条交代事实去向")
            return obj

        result = ask(api, f"{task}/map/{i}",
                     "按问题整理证据。返回 {summary,keep:[事实编号],excluded:{编号:理由}}。"
                     "summary 须保留每个独立规则、数值、时点、例外、冲突和对应编号。"
                     "keep 保留全部有区分度的证据和反证，只排除无关或重复项。",
                     dict(context=context, facts=group), validate)
        summaries.append(result["summary"])
        excluded.update(result["excluded"])
        retained.extend(result["keep"])
    return summaries, excluded, retained


def context_files(ws):
    for name in ("01_k0/core_brief.json", "02_a1/a1_bundle.json", "06_policy-world/law_dossiers.json",
                 "07_implications/implications.json", "08_engine/mi08_run/run.json"):
        path = ws / name
        if path.is_file():
            yield name, read(path)


def compact_context(api, ws, country, as_of):
    result = {}
    for name, obj in context_files(ws):
        if isinstance(obj, dict):
            scope = obj.get("scope")
            region = scope.get("country") if isinstance(scope, dict) else None
            require(not region or str(region).upper() == country.upper(), f"{name} 国家不符")
            require(not obj.get("as_of") or obj["as_of"] == as_of, f"{name} 截止日不符")
        if len(packed(obj)) < 18000:
            result[name] = obj
            continue
        rows = list(obj.items()) if isinstance(obj, dict) else obj
        result[name] = []
        for i, group in enumerate(batches(rows)):
            note = ask(api, f"context/{name}/{i}", "返回 {questions:[研究问题]}，按辖区、产品、"
                       "文书和时间整理线索，保留原编号，不作事实依据。",
                       dict(country=country, as_of=as_of, material=group))
            result[name].extend(research.items(note, "questions"))
        result[name] = reduce_notes(api, result[name], "context/" + name, 18000)
    return result


def plan_research(api, folder, country, as_of, context):
    facts = index(read(folder / "facts.json")["Facts"], "fact_id")
    topics = sorted({tid for f in facts.values() for tid in f["topics"]})
    data = dict(country=country, as_of=as_of, topics=topics, leads=context,
                statistics=[{k: f.get(k) for k in ("fact_id", "statement", "unit", "value", "period",
                                                   "population", "denominator", "jurisdiction")}
                            for f in facts.values() if f["kind"] == "stat"],
                scope_options=sorted({f["product"] for f in facts.values()}),
                jurisdictions=sorted({f["jurisdiction"] for f in facts.values()}))
    if (folder / "coverage_gaps.json").exists():
        data["not_searched"] = read(folder / "coverage_gaps.json")
    rules = refs("country-profile", "quantitative-analysis") + prompts.PROFILE
    revision = digest([rules, data, cache_model(api), facts])
    path = folder / "country_profile.json"
    if path.exists() and read(path).get("input_hash") == revision:
        return

    def validate(profile):
        plans = index(profile["topics"], "id")
        require(set(topics) <= plans.keys() and all(p.get("question") and
                set(p.get("related", [])) <= plans.keys() for p in plans.values()), "专题缺失或关联错误")
        require(profile["scope"] and all(isinstance(profile["header"][k], str)
                and profile["header"][k].strip() for k in
                "TITLE COUNTRY_EN H1_TITLE HERO_LEAD COVERAGE EVIDENCE_BASE".split()), "缺报告头字段")
        research.calculate(index(profile.get("metrics", []), "id"), facts)
        return dict(profile, country=country, as_of=as_of, workflow="staged", input_hash=revision)

    if len(packed(data["statistics"])) > 60000:
        candidates = []
        for i, group in enumerate(batches(data["statistics"])):
            def validate_metrics(obj):
                metrics = index(obj["metrics"], "id")
                research.calculate(metrics, index(group, "fact_id"))
                return list(metrics.values())
            candidates.extend(ask(api, f"metrics/{i}", rules + "\n本次只输出 {metrics:[...]}。",
                                  group, validate_metrics))
        data["statistics"] = []
        data["metric_candidates"] = candidates
    save(path, ask(api, "profile", rules, data, validate))


def challenge(api, task, data):
    def validate(obj):
        require(obj["verdict"] in ("pass", "revise") and
                all(isinstance(obj[k], str) and obj[k].strip() for k in ("challenge", "finding")),
                "复审没有明确裁决或理由")
        return obj
    return ask(api, "review/" + task, prompts.REVIEW + refs("quality-review"), data, validate)


def study_topic(api, folder, tid, entry):
    name = entry["file"]
    packet = read(folder / "packets" / name)
    path, verdict = folder / "studies" / name, folder / "reviews" / name
    rules = refs("independent-research", "cross-source-analysis", "insight-framework")
    if tid in TOPICS:
        rules += refs("research-briefs/" + tid)
    rules += prompts.STUDY
    signature = digest([rules, prompts.REVIEW, refs("quality-review"), cache_model(api), packet["revision"]])
    if path.exists() and verdict.exists():
        old, review = read(path), read(verdict)
        if (old.get("signature") == signature and review.get("study_hash") == digest(old)
                and review.get("verdict") == "pass"):
            return old
    data = dict(packet, chapters=CHAPTERS, sources=compact_sources(packet["sources"]))
    excluded = {}
    if len(packed(packet["facts"])) > 70000:
        summaries, excluded, retained = screening(api, list(packet["facts"].values()), packet["plan"], tid)
        save(folder / "packets" / ("map-" + name), dict(summaries=summaries, excluded=excluded,
                                                      retained=retained, revision=packet["revision"]))
        data.update(facts={k: packet["facts"][k] for k in retained},
                    summaries=reduce_notes(api, summaries, tid))
        if len(packed(data["facts"])) > 95000:
            # 研究依据仍含原句、限定条件和编号。仅去除迁移副本及已知的章节路由。
            data["facts"] = {k: {field: value for field, value in f.items()
                                 if field not in ("legacy", "chapters")}
                             for k, f in data["facts"].items()}
    # 交错不同来源，避免长篇单一文件独占研究批次。
    by_source = {}
    for fact in data["facts"].values():
        by_source.setdefault(fact["source_id"], []).append(fact)
    ordered = (f for stripe in zip_longest(*by_source.values()) for f in stripe if f is not None)
    groups = list(batches(ordered, limit=85000, count=100)) or [[]]
    parts, reviews = [], []
    for i, group in enumerate(groups, 1):
        ids = index(group, "fact_id")
        view = dict(data, facts=ids,
                    metrics=[m for m in data["metrics"] if set(m["facts"]) <= ids.keys()],
                    sources={f["source_id"]: data["sources"][f["source_id"]] for f in group})
        task = tid if len(groups) == 1 else f"{tid}/part-{i}"
        if len(groups) > 1:
            view["partition"] = "只为本批事实作判断，其他批的摘要仅用于提示反证，不得跨批虚引。"
        part, review = reviewed_part(api, task, tid, rules, view, packet, i)
        parts.append(part)
        reviews.append(review)
        excluded.update(part["excluded"])
    study = dict(revision=packet["revision"], signature=signature,
                 claims=[row for part in parts for row in part["claims"]], excluded=excluded,
                 search=[part["search"] for part in parts],
                 limitations=[part["limitations"] for part in parts])
    if not study["claims"]:
        study["gap"] = "；".join(str(p.get("gap") or packet["plan"].get("gap")) for p in parts)
    save(path, study)
    save(verdict, dict(verdict="pass", study_hash=digest(study),
                       challenge=[r["challenge"] for r in reviews],
                       finding=[r["finding"] for r in reviews]))
    return study


def reviewed_part(api, task, tid, rules, data, packet, part_number):
    facts, sources = data["facts"], packet["sources"]

    def validate(obj):
        require(obj["search"] and obj["limitations"] and isinstance(obj["claims"], list)
                and (obj["claims"] or obj.get("gap") or packet["plan"].get("gap")), "缺研究范围、局限或缺口")
        used = set()
        for i, row in enumerate(obj["claims"], 1):
            row.update(id=f"C{digest(tid)[:12]}-{part_number}-{i}", topic=tid)
            ids = set(research.items(row, "facts"))
            counter = set(research.items(row, "counter", allow_empty=True))
            require(not ids & counter and ids | counter <= facts.keys()
                    and any(tid in facts[k]["topics"] for k in ids), "支持与反证或专题归属错误")
            require(set(research.items(row, "chapters")) <= set(CHAPTERS), "章节编号错误")
            require(row["type"] in ("direct", "synthesis", "estimate", "scenario", "disputed")
                    and all(str(row.get(k) or "").strip() for k in ("text", "scope", "reason", "review")),
                    "判断类型或依据不完整")
            require(row["type"] != "synthesis" or row.get("comparison"), "缺可比性")
            require(row["type"] != "disputed" or counter, "缺争议另一方")
            require(not counter or row.get("resolution"), "缺反证处理")
            require(row["type"] in ("scenario", "disputed") or
                    all(sources[facts[k]["source_id"]]["version_status"] == "verified" for k in ids),
                    "版本待核，不能作确定结论")
            metrics = index(data["metrics"], "id")
            require(row["type"] != "estimate" or row.get("metrics"), "缺测算记录")
            for mid in row.get("metrics", []):
                require(set(metrics[mid]["facts"]) <= ids, "测算缺输入")
            if data.get("integrating"):
                require(row["type"] in ("synthesis", "disputed"), "综合阶段需要跨来源或争议判断")
            stages.check_analysis(row, sources, facts)
            used.update(ids | counter)
        omit = obj["excluded"]
        require(isinstance(omit, dict) and all(str(v).strip() for v in omit.values())
                and not used.intersection(omit) and used | omit.keys() == facts.keys(), "事实去向不完整")
        return obj

    for attempt in range(2):
        study = ask(api, f"study/{task}", rules, data, validate)
        review = challenge(api, task, {"packet": {k: v for k, v in data.items() if k != "feedback"},
                                       "study": study})
        if review["verdict"] == "pass":
            return study, review
        data["feedback"] = {"previous": study, "review": review}
    raise ValueError(f"{task} 复审未通过 {review['finding']}")


def research_all(api, folder):
    research.run(folder, "packets")
    profile = read(folder / "country_profile.json")
    plans = index(profile["topics"], "id")
    for tid, entry in read(folder / "packets/index.json").items():
        study = study_topic(api, folder, tid, entry)
        if not study["claims"] and not plans[tid].get("gap"):
            plans[tid]["gap"] = study["gap"]
            save(folder / "country_profile.json", profile)
            research.run(folder, "packets")
            updated = read(folder / "packets/index.json")[tid]
            study_topic(api, folder, tid, updated)
    integrate(api, folder, profile)
    return research.run(folder, "review")


def integrate(api, folder, profile):
    manifest = read(folder / "packets/index.json")
    studies = {t: read(folder / "studies" / v["file"]) for t, v in manifest.items()}
    facts = index(read(folder / "facts.json")["Facts"], "fact_id")
    sources = index(read(folder / "ledger_sources.json"), "source_id")
    rules = refs("integration", "cross-source-analysis", "insight-framework")
    revision = digest([manifest, studies])
    signature = digest([revision, cache_model(api), rules, prompts.STUDY, prompts.REVIEW,
                        refs("quality-review")])
    path = folder / "integration.json"
    if path.exists() and read(path).get("signature") == signature:
        return
    catalogue = [{k: row.get(k) for k in ("fact_id", "source_id", "topics", "statement",
                                          "jurisdiction", "kind")} for row in facts.values()]
    conclusions = [{k: c[k] for k in ("id", "text", "topic", "facts", "counter")}
                   for study in studies.values() for c in study["claims"]]
    context = dict(country=profile["country"], as_of=profile["as_of"], topics=profile["topics"])
    if len(packed(catalogue)) > 80000:
        notes, _, _ = screening(api, catalogue, context, "integration")
        catalogue = reduce_notes(api, notes, "integration")

    def validate(plan):
        require(isinstance(plan["groups"], list) and isinstance(plan["gaps"], list)
                and (plan["groups"] or plan["gaps"]), "缺综合任务或缺口")
        for group in plan["groups"]:
            keys = research.items(group, "facts")
            require(group["question"] and group["topic"] in manifest and len(keys) >= 2
                    and set(keys) <= facts.keys()
                    and any(group["topic"] in facts[k]["topics"] for k in keys), "无效综合依据")
        return plan

    plan = ask(api, "integration/plan", rules, dict(context, evidence=catalogue, claims=conclusions), validate)
    # One targeted pass over the original fact catalogue, including excluded records.
    if plan["gaps"]:
        missing = list(plan["gaps"])
        extra = []
        seen = {frozenset(group["facts"]) for group in plan["groups"]}
        for i, batch in enumerate(batches(list(facts.values()), limit=60000)):
            lookup = dict(context, gaps=missing, facts=batch, prior=plan["groups"])
            found = ask(api, f"integration/recover/{i}", rules +
                        "\n只执行规划。针对 gaps 反查本批原句，可与 prior 中的事实配对。"
                        "没有可用新组合时 groups 为空并保留未解决的 gaps。", lookup, validate)
            for group in found["groups"]:
                ids = frozenset(group["facts"])
                if ids not in seen:
                    extra.append(group)
                    seen.add(ids)
        plan["groups"].extend(extra)
        plan["recovery_count"] = len(extra)
    results = []
    for i, group in enumerate(plan["groups"], 1):
        selected = {k: facts[k] for k in group["facts"]}
        view = dict(context, integrating=True, plan=dict(group, id=group["topic"]),
                    facts=selected, chapters=CHAPTERS, metrics=[],
                    sources=compact_sources({f["source_id"]: sources[f["source_id"]] for f in selected.values()}))
        study, review = reviewed_part(api, f"integration/{i}", group["topic"],
                                      rules + prompts.STUDY + "\n当前为复读阶段，仅按研究契约输出，不再生成规划。", view, view, f"global{i}")
        results.append(dict(study=study, review=review, study_hash=digest(study)))
    gaps = list(plan["gaps"])
    for group, result in zip(plan["groups"], results):
        if not result["study"]["claims"]:
            gaps.append(dict(question=group["question"], reason=result["study"].get("gap")))
    plan["gaps"] = gaps
    save(folder / "research_gaps.json", dict(unresolved=gaps,
         topics=[p for p in profile["topics"] if p.get("gap")]))
    save(path, dict(revision=revision, signature=signature, plan=plan, results=results))
