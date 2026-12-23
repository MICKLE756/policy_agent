"""Plan, study in isolated calls, challenge independently, then build chapter packets."""
import logging
from itertools import zip_longest

from . import prompts
from .batch_runner import BatchRunner
from .runtime import (CHAPTERS, TOPICS, digest, index, read, refs, require, research,
                      save, stages)
from .report_model import ask, batches, cache_model, packed


def compact_sources(sources):
    # 原始审计逐块存档，写作只传版本与可核查的来源信息。
    return {sid: {k: v for k, v in row.items() if k not in ("audit", "text_path")}
            for sid, row in sources.items()}


def reduce_notes(api, notes, task, limit=55000, *, checkpoint=None, dispatch=map):
    """Each validated round shrinks the serialized input, including JSON escaping."""
    size = len(packed(notes))
    level = 0
    while size > limit:
        groups = list(batches(notes, limit=30000))
        # Reserve array delimiters. A small trailing batch may keep its whole input.
        budget = min(8000, max(64, (size // 2 - 1) // len(groups) - 1))

        def merge(item):
            i, group = item
            name = f"{task}/reduce/{level}/{i}"
            rules = ("合并重复表述，优先保留独立规则、文书及证据编号、辖区、数值、时点、"
                     "例外、冲突和反证。删除重复背景，勿补写。输出 {summary}，"
                     f"summary 的 JSON 编码含引号最多 {budget} 字符，建议控制在 {budget * 4 // 5} 字内。")

            def validate(obj):
                text = obj["summary"]
                require(isinstance(text, str) and text.strip(), "归纳结果为空")
                require(len(packed(text)) <= budget, f"摘要超出 {budget} 字符，进一步合并重复内容")
                return text

            if checkpoint:
                return checkpoint(name, rules, group, validate)
            return ask(api, name, rules, group, validate)

        notes = list(dispatch(merge, enumerate(groups)))
        reduced = len(packed(notes))
        logging.info("%s 归纳第 %d 轮，%d 批，%d → %d 字符，保留 %.1f%%",
                     task, level + 1, len(groups), size, reduced, 100 * reduced / size)
        require(reduced < size, f"{task} 归纳未缩短，保留已完成批次")
        size = reduced
        level += 1
    return notes


def report_runner(api, folder, scope):
    return BatchRunner(api, folder / "batch_cache", [scope["country"], scope["as_of"]])


def validate_selection(obj, ids):
    keep = research.items(obj, "keep", allow_empty=True)
    omit = obj["excluded"]
    require(isinstance(omit, dict) and all(isinstance(v, str) and v.strip() for v in omit.values())
            and set(keep).isdisjoint(omit) and set(keep) | omit.keys() == ids
            and isinstance(obj["summary"], str) and obj["summary"].strip()
            and len(packed(obj["summary"])) <= 8000, "筛选未覆盖事实或摘要为空、超过 8000 字符")
    return obj


def shared_batches(facts, routes):
    """Bound both input size and the number of per-topic decisions requested."""
    group, topics = [], set()
    size = decisions = 0
    # Sort the slices, not the original routes. Alternating two disjoint slices of
    # a heavily referenced fact would otherwise flush a nearly empty batch each time.
    slices = [(tuple(tids[start:start + 6]), fid) for fid, tids in routes.items()
              for start in range(0, len(tids), 6)]
    for requested, fid in sorted(slices):
        fact = {k: v for k, v in facts[fid].items() if k not in ("legacy", "chapters") and v is not None}
        row = dict(fact, review_topics=list(requested))
        length = len(packed(row)) + 1
        if group and (size + length > 60000 or decisions + len(requested) > 180
                      or len(topics.union(requested)) > 6 or len(group) >= 100):
            yield group
            group, topics = [], set()
            size = decisions = 0
        group.append(row)
        topics.update(requested)
        size += length
        decisions += len(requested)
    if group:
        yield group


def shared_screening(runner, facts, plans, routes):
    """Share evidence across questions while validating each question independently."""
    outputs = {tid: ([], {}, []) for tid in plans}

    def select(item):
        i, group = item
        expected = {}
        for fact in group:
            for tid in fact["review_topics"]:
                expected.setdefault(tid, set()).add(fact["fact_id"])

        def validate(obj):
            require(obj.keys() == expected.keys(), "缺少专题或混入其他专题")
            return {tid: validate_selection(obj[tid], ids) for tid, ids in expected.items()}

        rules = ("按各自问题独立筛选。返回以专题编号为键的对象，每个值为"
                 "{summary,keep:[事实编号],excluded:{编号:具体理由}}。每题恰好覆盖 review_topics "
                 "包含该题的全部编号。同一事实可在不同问题下有不同去向。保留有区分度的规则、"
                 "数值、时点、边界、例外和反证及编号，只排除无关或重复项。每题摘要 JSON 最多8000字符。")
        return runner.checkpoint(f"shared/map/{i}", rules,
                                 dict(plans={t: plans[t] for t in expected}, facts=group), validate)

    for result in runner.dispatch(select, enumerate(shared_batches(facts, routes))):
        for tid, decision in result.items():
            notes, excluded, retained = outputs[tid]
            notes.append(decision["summary"])
            excluded.update(decision["excluded"])
            retained.extend(decision["keep"])
    return outputs


def screening(runner, rows, context, task, *, count=80):
    """Map every fact, including counterevidence. No prefix sampling."""
    summaries, excluded, retained = [], {}, []
    # Routing and migration copies add no evidence. Keep the quoted text and qualifiers.
    compact = ({k: v for k, v in row.items() if k not in ("legacy", "chapters") and v is not None}
               for row in rows)

    def select(item):
        i, group = item
        ids = set(index(group, "fact_id"))

        return runner.checkpoint(f"{task}/map/{i}",
                     "按问题整理证据。返回 {summary,keep:[事实编号],excluded:{编号:理由}}。"
                     "summary 的 JSON 编码最多 8000 字符，合并同义表述，保留独立规则、数值、时点、例外、冲突和对应编号。"
                     "keep 保留全部有区分度的证据和反证，只排除无关或重复项。",
                     dict(context=context, facts=group), lambda obj: validate_selection(obj, ids))

    for result in runner.dispatch(select, enumerate(batches(compact, count=count))):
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
    runner = report_runner(api, ws / "09_report", dict(country=country, as_of=as_of))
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
        def questions(item):
            i, group = item
            return runner.checkpoint(f"context/{name}/{i}", "返回 {questions:[研究问题]}，按辖区、产品、"
                                     "文书和时间整理线索，保留原编号，不作事实依据。",
                                     dict(country=country, as_of=as_of, material=group),
                                     lambda obj: research.items(obj, "questions"))

        parts = runner.dispatch(questions, enumerate(batches(rows)))
        notes = [note for part in parts for note in part]
        result[name] = reduce_notes(api, notes, "context/" + name, 18000,
                                    checkpoint=runner.checkpoint, dispatch=runner.dispatch)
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
        runner = report_runner(api, folder, data)

        def metrics_for(item):
            i, group = item
            def validate_metrics(obj):
                metrics = index(obj["metrics"], "id")
                research.calculate(metrics, index(group, "fact_id"))
                return list(metrics.values())
            return runner.checkpoint(f"metrics/{i}", rules + "\n本次只输出 {metrics:[...]}。",
                                  group, validate_metrics)
        parts = runner.dispatch(metrics_for, enumerate(batches(data["statistics"])))
        data["statistics"] = []
        data["metric_candidates"] = [metric for part in parts for metric in part]
    save(path, ask(api, "profile", rules, data, validate))


def challenge(api, task, data):
    def validate(obj):
        require(obj["verdict"] in ("pass", "revise") and
                all(isinstance(obj[k], str) and obj[k].strip() for k in ("challenge", "finding")),
                "复审没有明确裁决或理由")
        return obj
    return ask(api, "review/" + task, prompts.REVIEW + refs("quality-review"), data, validate)


def topic_rules(tid):
    rules = refs("independent-research", "cross-source-analysis", "insight-framework")
    if tid in TOPICS:
        rules += refs("research-briefs/" + tid)
    return rules + prompts.STUDY


def topic_signature(api, tid, entry):
    return digest([topic_rules(tid), prompts.REVIEW, refs("quality-review"), cache_model(api), entry["revision"]])


def reviewed_topic(api, folder, tid, entry):
    path = folder / "studies" / entry["file"]
    verdict = folder / "reviews" / entry["file"]
    if path.exists() and verdict.exists():
        old, review = read(path), read(verdict)
        if (old.get("signature") == topic_signature(api, tid, entry) and review.get("study_hash") == digest(old)
                and review.get("verdict") == "pass"):
            return old
    return None


def study_topic(api, folder, tid, entry, selection=None):
    name = entry["file"]
    packet = read(folder / "packets" / name)
    path, verdict = folder / "studies" / name, folder / "reviews" / name
    rules = topic_rules(tid)
    signature = topic_signature(api, tid, entry)
    runner = report_runner(api, folder, packet)
    data = dict(packet, chapters=CHAPTERS, sources=compact_sources(packet["sources"]))
    excluded = {}
    if len(packed(packet["facts"])) > 70000:
        if selection is None:
            selection = screening(runner, list(packet["facts"].values()), packet["plan"], tid)
        summaries, excluded, retained = selection
        require(len(set(retained)) == len(retained) and set(retained).isdisjoint(excluded)
                and set(retained) | excluded.keys() == packet["facts"].keys(),
                f"{tid} 筛选与专题包不一致")
        reduced = reduce_notes(api, summaries, tid, checkpoint=runner.checkpoint, dispatch=runner.dispatch)
        save(folder / "packets" / ("map-" + name), dict(summaries=summaries, excluded=excluded,
                                                      retained=retained, reduced_summaries=reduced,
                                                      revision=packet["revision"]))
        data.update(facts={k: packet["facts"][k] for k in retained}, summaries=reduced)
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

    def study_group(item):
        i, group = item
        ids = index(group, "fact_id")
        view = dict(data, facts=ids,
                    metrics=[m for m in data["metrics"] if set(m["facts"]) <= ids.keys()],
                    sources={f["source_id"]: data["sources"][f["source_id"]] for f in group})
        task = tid if len(groups) == 1 else f"{tid}/part-{i}"
        if len(groups) > 1:
            view["partition"] = "只为本批事实作判断，其他批的摘要仅用于提示反证，不得跨批虚引。"
        return reviewed_part(api, task, tid, rules, view, packet, i, runner)

    for part, review in runner.dispatch(study_group, enumerate(groups, 1)):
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


def reviewed_part(api, task, tid, rules, data, packet, part_number, runner):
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

    # An unchanged integration question can move when other groups are added.
    # The validator regenerates claim IDs for its current position.
    position = "integration" if data.get("integrating") else (task, part_number)
    signature = digest([runner.identity, position, tid, rules, data, prompts.REVIEW,
                        refs("quality-review"), packet["plan"].get("gap")])
    path = runner.cache / ("part-" + signature[:24] + ".json")
    if path.exists():
        try:
            cached = read(path)
            study, review = cached["study"], cached["review"]
            require(cached["hash"] == digest([signature, study, review]) and review["verdict"] == "pass",
                    "研究批次校验失败")
            return validate(study), review
        except (ValueError, KeyError, TypeError, AttributeError):
            logging.warning("重新研究无效缓存 %s", task)

    for attempt in range(2):
        study = ask(api, f"study/{task}", rules, data, validate)
        review = challenge(api, task, {"packet": {k: v for k, v in data.items() if k != "feedback"},
                                       "study": study})
        if review["verdict"] == "pass":
            save(path, dict(study=study, review=review, hash=digest([signature, study, review])))
            return study, review
        data["feedback"] = {"previous": study, "review": review}
    raise ValueError(f"{task} 复审未通过 {review['finding']}")


def screen_topics(api, folder, profile, manifest):
    runner = report_runner(api, folder, profile)
    ready, pending, routes = {}, {}, {}
    for tid, entry in manifest.items():
        packet = read(folder / "packets" / entry["file"])
        if len(packed(packet["facts"])) <= 70000:
            continue
        path = runner.cache / ("topic-" + entry["file"])
        key = digest(["shared-v1", runner.identity, entry["revision"]])
        if path.exists():
            try:
                cached = read(path)
                if cached["hash"] == digest([key, cached["selection"]]):
                    ready[tid] = cached["selection"]
                    continue
            except (TypeError, KeyError, ValueError):
                logging.warning("重新筛选损坏的专题缓存 %s", tid)
        pending[tid] = (packet["plan"], path, key)
        for fid in packet["facts"]:
            routes.setdefault(fid, []).append(tid)
    if len(pending) >= 2 and any(len(tids) > 1 for tids in routes.values()):
        facts = index(read(folder / "facts.json")["Facts"], "fact_id")
        plans = {tid: value[0] for tid, value in pending.items()}
        shared = shared_screening(runner, facts, plans, routes)
        for tid, selection in shared.items():
            _, path, key = pending[tid]
            save(path, dict(selection=selection, hash=digest([key, selection])))
        ready.update(shared)
    return ready


def research_all(api, folder):
    research.run(folder, "packets")
    profile = read(folder / "country_profile.json")
    plans = index(profile["topics"], "id")
    updated_topics = []
    manifest = read(folder / "packets/index.json")
    completed = {tid: reviewed_topic(api, folder, tid, entry) for tid, entry in manifest.items()}
    pending = {tid: entry for tid, entry in manifest.items() if completed[tid] is None}
    selections = screen_topics(api, folder, profile, pending)
    for tid, entry in manifest.items():
        study = completed[tid] or study_topic(api, folder, tid, entry, selections.get(tid))
        if not study["claims"] and not plans[tid].get("gap"):
            plans[tid]["gap"] = study["gap"]
            updated_topics.append(tid)
    if updated_topics:
        save(folder / "country_profile.json", profile)
        research.run(folder, "packets")
        manifest = read(folder / "packets/index.json")
        for tid in updated_topics:
            study_topic(api, folder, tid, manifest[tid])
    integrate(api, folder, profile)
    return research.run(folder, "review")


def integrate(api, folder, profile):
    manifest = read(folder / "packets/index.json")
    studies = {t: read(folder / "studies" / v["file"]) for t, v in manifest.items()}
    facts = index(read(folder / "facts.json")["Facts"], "fact_id")
    sources = index(read(folder / "ledger_sources.json"), "source_id")
    rules = refs("integration", "cross-source-analysis", "insight-framework")
    planning = rules + ("\nclaims 是已独立复审的结论。优先直接沿用，只为新比较、冲突、例外或"
                        "尚未回答的问题安排复读。避免重复已有判断，无可靠新联系时说明具体缺口。")
    revision = digest([manifest, studies])
    topic_maps = {}
    for tid, entry in manifest.items():
        map_path = folder / "packets" / ("map-" + entry["file"])
        if map_path.is_file():
            saved = read(map_path)
            if saved.get("revision") == entry["revision"]:
                topic_maps[tid] = saved
    signature = digest([revision, cache_model(api), planning, prompts.STUDY, prompts.REVIEW, topic_maps,
                        refs("quality-review")])
    path = folder / "integration.json"
    if path.exists() and read(path).get("signature") == signature:
        return
    catalogue = [{k: row.get(k) for k in ("fact_id", "source_id", "topics", "statement",
                                          "jurisdiction", "kind")} for row in facts.values()]
    conclusions = [{k: c[k] for k in ("id", "type", "scope", "text", "topic", "facts", "counter")}
                   for study in studies.values() for c in study["claims"]]
    context = dict(country=profile["country"], as_of=profile["as_of"], topics=profile["topics"])
    runner = report_runner(api, folder, profile)
    evidence = catalogue
    if len(packed(catalogue)) > 80000:
        covered = {fid for claim in conclusions for fid in claim["facts"] + claim["counter"]}
        notes = []
        for tid, saved in topic_maps.items():
            # Reuse relevant notes only. Excluded facts remain eligible for gap recovery.
            covered.update(saved["retained"])
            covered.update(saved["excluded"])
            notes.extend(saved.get("reduced_summaries", saved["summaries"]))
        remaining = [row for row in catalogue if row["fact_id"] not in covered]
        if len(packed(remaining)) > 55000:
            extra, _, _ = screening(runner, remaining, context, "integration", count=220)
            notes.extend(extra)
            remaining = []
        evidence = dict(topic_notes=reduce_notes(api, list(dict.fromkeys(notes)), "integration",
                                                checkpoint=runner.checkpoint, dispatch=runner.dispatch),
                        unscreened=remaining)

    def validate(plan):
        require(isinstance(plan["groups"], list) and isinstance(plan["gaps"], list)
                and (plan["groups"] or plan["gaps"]), "缺综合任务或缺口")
        for group in plan["groups"]:
            keys = research.items(group, "facts")
            require(isinstance(group["question"], str) and group["question"].strip() and group["topic"] in manifest and len(keys) >= 2
                    and set(keys) <= facts.keys()
                    and any(group["topic"] in facts[k]["topics"] for k in keys), "无效综合依据")
        return plan

    plan = runner.checkpoint("integration/plan", planning, dict(context, evidence=evidence, claims=conclusions), validate)

    def group_key(group):
        return group["topic"], " ".join(group["question"].split()), frozenset(group["facts"])

    distinct = {}
    for group in plan["groups"]:
        distinct.setdefault(group_key(group), group)
    plan["groups"] = list(distinct.values())
    # One targeted pass over the original fact catalogue, including excluded records.
    if plan["gaps"]:
        missing = list(plan["gaps"])
        extra = []
        seen = set(distinct)

        def recover(item):
            i, batch = item
            lookup = dict(context, gaps=missing, facts=batch, prior=plan["groups"])
            return runner.checkpoint(f"integration/recover/{i}", rules +
                        "\n只执行规划。针对 gaps 反查本批原句，可与 prior 中的事实配对。"
                        "没有可用新组合时 groups 为空并保留未解决的 gaps。", lookup, validate)

        original = ({k: v for k, v in row.items() if k not in ("legacy", "chapters")}
                    for row in facts.values())
        for found in runner.dispatch(recover, enumerate(batches(original, limit=60000))):
            for group in found["groups"]:
                ids = group_key(group)
                if ids not in seen:
                    extra.append(group)
                    seen.add(ids)
        plan["groups"].extend(extra)
        plan["recovery_count"] = len(extra)

    def integrate_group(item):
        i, group = item
        selected = {k: facts[k] for k in group["facts"]}
        view = dict(context, integrating=True, plan=dict(group, id=group["topic"]),
                    facts=selected, chapters=CHAPTERS, metrics=[],
                    sources=compact_sources({f["source_id"]: sources[f["source_id"]] for f in selected.values()}))
        study, review = reviewed_part(api, f"integration/{i}", group["topic"],
                                      rules + prompts.STUDY + "\n当前为复读阶段，仅按研究契约输出，不再生成规划。", view, view, f"global{i}", runner)
        return dict(study=study, review=review, study_hash=digest(study))

    results = runner.dispatch(integrate_group, enumerate(plan["groups"], 1))
    gaps = list(plan["gaps"])
    for group, result in zip(plan["groups"], results):
        if not result["study"]["claims"]:
            gaps.append(dict(question=group["question"], reason=result["study"].get("gap")))
    plan["gaps"] = gaps
    save(folder / "research_gaps.json", dict(unresolved=gaps,
         topics=[p for p in profile["topics"] if p.get("gap")]))
    save(path, dict(revision=revision, signature=signature, plan=plan, results=results))
