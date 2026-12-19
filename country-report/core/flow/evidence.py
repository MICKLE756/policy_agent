"""Lossless intake, legacy enrichment and snapshot checks."""
import re
from pathlib import Path

from ..config import workspace_for, product_for
from ..local.sources import coverage_from_facts, discover, ledger_for, save_plan, resolve_snapshot
from .report_model import ask, batches, cache_model
from .runtime import (CHAPTERS, TOPICS, check_report, digest, index, read, refs,
                      require, research, save)


def fact_paths(folder):
    current = folder / "current"
    if current.is_dir():
        manifest = read(current / "manifest.json")
        require(digest(rows_from([current / "facts.01.json"])) == manifest["facts_hash"],
                "当前取证文件与清单不一致")
        return [current / "facts.01.json"]
    paths = sorted(folder.glob("facts.*.json"))
    if not paths and (folder / "facts.json").is_file():
        paths = [folder / "facts.json"]
    require(paths, f"{folder} 缺事实文件")
    return paths


def rows_from(paths):
    rows = []
    for path in paths:
        obj = read(path)
        batch = obj["Facts"] if isinstance(obj, dict) else obj
        rows.extend(index(batch, "fact_id").values())
    index(rows, "fact_id")
    return rows


def numbered(text, limit=16000):
    block, size = [], 0
    for i, line in enumerate(text.splitlines(), 1):
        for start in range(0, max(1, len(line)), limit):
            part = f"L{i}|{line[start:start+limit]}"
            if block and size + len(part) > limit:
                yield "\n".join(block)
                block, size = [], 0
            block.append(part)
            size += len(part) + 1
    if block:
        yield "\n".join(block)


def instructions():
    return refs("evidence-extraction", "source-quality") + """
返回 {Facts:[...],origin_id,version_status,version_basis,dataset_id,gap}。
origin_id 用原始发布机构和文书标识，同源转载统一，无法辨认用 unknown。dataset_id 未知用 null。
只有给出可复核的版本依据 version_basis 且截至指定日期适用状态明确才用 verified，否则 uncertain。
每条须有 statement,jurisdiction,product,family,topics(数组),chapters(数组),kind,locator,quote,date。
涉及正式法规时补 instrument_id（辖区、文书正式编号与版本组合，同文书跨来源保持一致），其他材料省略。rule 补 actor,action,legal_status,conditions,exceptions；event 补 event_type,date,legal_status；
stat 补 period,population,denominator,value,unit,method；definition 补 term；observation 补 method。
无依据的限定注明未知。日期未知用 null。章节只用给定 id。专题优先用给定 id，允许本地新增短标识。
逐条提取，不设条数上限。quote 连续原文，不含行号前缀，locator 用 L1 或 L1-L3。
若输入 legacy，按 fact_id 逐项补全，不增删、不重编号，保留原句与定位。无事实必须解释 gap。"""


def validate_rows(rows, source):
    facts = index(rows, "fact_id")
    research.validate_facts(facts, {source["source_id"]: source})
    for fid, row in facts.items():
        require(re.fullmatch(r"[\w.-]+", fid), f"引用编号无效 {fid}")
        require(set(research.items(row, "chapters")) <= set(CHAPTERS), "章节编号无效")
        research.items(row, "topics")


def extract(api, context, source, folder, text=None, legacy=None):
    sid = source["source_id"]
    chunks = (batches(legacy, count=20) if legacy is not None else numbered(text))
    output, decisions = [], []
    rules = instructions()
    for seq, chunk in enumerate(chunks, 1):
        payload = {**context, "source": source, "legacy" if legacy is not None else "lines": chunk}

        def verify(obj):
            require(obj["version_status"] in ("verified", "uncertain") and obj["origin_id"]
                    and obj["version_basis"], "缺出处或版本判断")
            rows = obj["Facts"]
            require(isinstance(rows, list) and (rows or obj.get("gap")), "空批次须解释")
            if legacy is not None:
                patches = index(rows, "fact_id")
                require(patches.keys() == index(chunk, "fact_id").keys(), "旧事实编号不一致")
                rows = [{**old, **patches[old["fact_id"]],
                         **{k: old[k] for k in ("fact_id", "source_id", "quote", "locator", "date", "family")
                            if old.get(k) is not None}, "legacy": old} for old in chunk]
            else:
                rows = [dict(row, source_id=sid, fact_id=f"F{digest(sid)[:12]}-{seq}-{i}")
                        for i, row in enumerate(rows, 1)]
            validate_rows(rows, dict(source, origin_id=obj["origin_id"], version_status=obj["version_status"]))
            check_report.read_evidence(folder, {source["s"]: source}, rows)
            return rows, {key: obj.get(key) for key in
                          ("origin_id", "version_status", "version_basis", "dataset_id", "gap")}

        cache = folder / "extractions" / (digest([cache_model(api), rules, payload])[:24] + ".json")
        if cache.exists():
            result, detail = verify(read(cache))
        else:
            def checked(obj):
                result = verify(obj)
                save(cache, obj)
                return result
            result, detail = ask(api, f"extract/{sid}/{seq}", rules, payload, checked)
        output.extend(result)
        decisions.append(dict(detail, count=len(result)))
    origins = {d["origin_id"] for d in decisions}
    known = origins - {"unknown"}
    source["origin_id"] = next(iter(known)) if len(known) == 1 else "unknown"
    datasets = {d["dataset_id"] for d in decisions if d["dataset_id"]}
    if len(datasets) == 1:
        source["dataset_id"] = next(iter(datasets))
    source["version_status"] = "verified" if (
        source.get("text_path") and len(known) == 1 and len(datasets) <= 1
        and all(d["version_status"] == "verified" for d in decisions if d["count"])
        and any(d["version_status"] == "verified" for d in decisions)
    ) else "uncertain"
    if source.get("date") and str(source["date"])[:10] > context["as_of"] and re.match(
            r"^\d{4}-\d{2}-\d{2}", str(source["date"])):
        source["version_status"] = "uncertain"
    source["audit"] = decisions
    return output


def prepare_evidence(api, country, as_of, fresh):
    ws = workspace_for(country)
    dest = ws / "05_facts"
    folder = ws / "09_report" / as_of
    for name in ("snapshots", "extractions"):
        (folder / name).mkdir(parents=True, exist_ok=True)
    plan_path = ws / "04_intake" / "sources.plan.json"
    save(folder / "production.json", dict(status="intake", country=country, as_of=as_of))
    if fresh:
        plan = discover(country, as_of)
        save_plan(plan)
    else:
        if (dest / "current").exists():
            plan = read(dest / "current/manifest.json")["plan"]
        else:
            plan = read(plan_path) if plan_path.exists() else {"batches": [], "as_of": as_of}
    if not fresh and not plan_path.exists() and not (dest / "current").exists():
        try:
            snapshot = resolve_snapshot(country, as_of)
        except SystemExit:
            snapshot = None
        if snapshot and any(snapshot.glob("*/extracted.txt")):
            plan = discover(country, as_of)
    require(plan.get("country", country) == country and plan.get("as_of") == as_of, "快照国家或日期不匹配")
    items = index([v for batch in plan["batches"] for v in batch["items"]], "source_id")
    current = dest / "current"
    if not fresh and current.exists():
        meta = read(current / "manifest.json")
        require(meta["country"] == country and meta["as_of"] == as_of, "当前取证批次国家或日期不符")
        ledger = meta["sources"]
        save(folder / "coverage_gaps.json", meta["not_searched"])
    else:
        raw = ledger_for(country, plan)
        require(raw.get("country", country) == country and raw.get("as_of", as_of) == as_of,
                "来源底账国家或日期不符")
        ledger = raw["sources"]
        save(folder / "coverage_gaps.json", raw.get("not_searched", []))
    sources = index(ledger, "source_id")
    if not fresh and current.exists():
        items = {}
    for sid, item in items.items():
        if sid not in sources:
            sources[sid] = {"source_id": sid, "url": item.get("url"), "role": item.get("form")}
        require(not item.get("url") or not sources[sid].get("url") or
                item["url"] == sources[sid]["url"], f"{sid} 原文 URL 与底账不符")
    legacy = {}
    if not fresh:
        originals = rows_from(fact_paths(dest))
        if current.exists():
            require(meta["facts_hash"] == digest(originals), "事实内容与当前批次清单不一致")
        for row in originals:
            legacy.setdefault(row["source_id"], []).append(row)
        require(legacy.keys() <= sources.keys(), f"旧事实缺少来源 {legacy.keys()-sources.keys()}")
    context = dict(country=country, as_of=as_of, product=product_for(country),
                   chapters=CHAPTERS, topics=TOPICS)
    all_rows = []
    reserved = {s.get("s") for s in sources.values()}
    for i, (sid, source) in enumerate(sources.items(), 1):
        if not source.get("s"):
            n = i
            while f"S{n:02d}" in reserved:
                n += 1
            source["s"] = f"S{n:02d}"
            reserved.add(source["s"])
        for key, default in dict(title=sid, role="未分类", jurisdiction=country,
                                 origin_id="unknown", version_status="uncertain", status="gap").items():
            source[key] = source.get(key) or default
        if sid in items and (fresh or not current.exists()):
            path = Path(items[sid]["path"])
            if path.is_file():
                text = path.read_text(encoding="utf-8-sig")
                snap = folder / "snapshots" / (digest(text)[:24] + ".txt")
                if not snap.exists():
                    snap.write_bytes(text.encode())
                require(digest(snap.read_text(encoding="utf-8-sig")) == digest(text), "快照内容不一致")
                source.update(text_path=snap.relative_to(folder).as_posix(), status="downloaded",
                              snapshot_hash=digest(text))
            elif fresh:
                raise FileNotFoundError(path)
        if source.get("snapshot_hash"):
            require(digest((folder / source["text_path"]).read_text(encoding="utf-8-sig"))
                    == source["snapshot_hash"], f"{sid} 快照内容变化")
        if not source.get("text_path"):
            source["version_status"] = "uncertain"
        if fresh and sid in items:
            all_rows.extend(extract(api, context, source, folder, text=text))
        elif sid in legacy:
            rows = legacy[sid]
            try:
                validate_rows(rows, source)
            except (ValueError, KeyError):
                rows = extract(api, context, source, folder, legacy=rows)
            all_rows.extend(rows)
    require(all_rows, "没有可用事实")
    ledger = list(sources.values())
    check_report.read_evidence(folder, index(ledger, "s"), all_rows)
    save(folder / "ledger_sources.json", ledger)
    save(folder / "facts.json", {"Facts": all_rows})
    require(digest(rows_from([folder / "facts.json"])) == digest(all_rows), "落盘事实与已核事实不一致")
    save(folder / "coverage.json", coverage_from_facts(plan, [folder / "facts.json"]))
    if fresh:
        current.mkdir(parents=True, exist_ok=True)
        save(current / "facts.01.json", {"Facts": all_rows})
        save(current / "manifest.json", {"country": country, "as_of": as_of, "sources": ledger,
                                        "facts_hash": digest(all_rows), "plan": plan,
                                        "not_searched": raw.get("not_searched", [])})
    return folder
