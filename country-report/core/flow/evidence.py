"""Lossless intake, legacy enrichment and snapshot checks."""
import json
import logging
import re
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..config import product_for, report_work_dir, workspace_for
from ..local.sources import coverage_from_facts, discover, ledger_for, save_plan, resolve_snapshot
from .batch_runner import BatchRunner, in_batch_worker
from .report_model import ask, batches, cache_model
from .runtime import (CHAPTERS, TOPICS, check_report, digest, index, read, refs,
                      require, research, save)

logger = logging.getLogger(__name__)
EXTRACT_WORKERS = 4
EXTRACTION_INDEX_LOCK = threading.Lock()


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


def numbered(text, limit=16000, overlap=800):
    units = []
    for i, line in enumerate(text.splitlines(), 1):
        for start in range(0, max(1, len(line)), limit):
            units.append(f"L{i}|{line[start:start+limit]}")
    start = 0
    while start < len(units):
        block, size, end = [], 0, start
        while end < len(units):
            part = units[end]
            extra = len(part) + (1 if block else 0)
            if block and size + extra > limit:
                break
            block.append(part)
            size += extra
            end += 1
        yield "\n".join(block)
        if end >= len(units):
            break
        back, taken = end, 0
        while back > start + 1 and taken < overlap:
            back -= 1
            taken += len(units[back]) + 1
        start = back if back > start else end


def instructions():
    return refs("evidence-extraction", "source-quality") + """
返回 {Facts:[...],origin_id,version_status,version_basis,dataset_id,gap}。
origin_id 用原始发布机构和文书标识，同源转载统一，无法辨认用 unknown。dataset_id 未知用 null。
只有给出可复核的版本依据 version_basis 且截至指定日期适用状态明确才用 verified，否则 uncertain。
每条须有 statement,jurisdiction,product,family,topics(数组),chapters(数组),kind,locator,quote,date。
涉及正式法规时补 instrument_id（辖区、文书正式编号与版本组合，同文书跨来源保持一致），其他材料省略。rule 补 actor,action,legal_status,conditions,exceptions；event 补 event_type,date,legal_status；
stat 补 period,population,denominator,value,unit,method；definition 补 term；observation 补 method。
无依据的限定注明未知。日期未知用 null。章节只用给定 id。专题优先用给定 id，允许本地新增小写英文短标识，
仅允许小写字母、数字及单个连字符分隔的单词，例如 use-places。禁止把法规名称、句子或翻译尾句填进 topics。
statement 必须是完整命题，英文括号内的词组也须写完整，禁止把后续词语拆进 topics。
按独立证据提取，不设条数上限。同一主体、行为、辖区、版本、时点和限定条件下的重复表述合并一次。
完整保留否定、例外、过渡期、执法差异、独立数值和统计口径，勿逐字拆解背景解释。
quote 连续原文，不含行号前缀，locator 用 L1 或 L1-L3。
若输入 legacy，按 fact_id 逐项补全，不增删、不重编号，保留原句与定位。无事实必须解释 gap。"""


_STAT_SCALES = {
    "thousand": 1_000, "k": 1_000,
    "million": 1_000_000, "m": 1_000_000,
    "billion": 1_000_000_000, "bn": 1_000_000_000,
    "trillion": 1_000_000_000_000,
}
_STAT_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
    "eighty": 80, "ninety": 90, "hundred": 100,
    "a": 1, "an": 1, "half": 0.5, "quarter": 0.25, "third": 1 / 3,
}
_STAT_FRAC = {
    "half": 0.5, "halves": 0.5, "third": 1 / 3, "thirds": 1 / 3,
    "quarter": 0.25, "quarters": 0.25,
}
_STAT_MULT = {
    "double": 2, "twice": 2, "doubled": 2,
    "treble": 3, "trebled": 3, "triple": 3, "tripled": 3,
}


def _stat_close(left, right):
    return abs(left - right) <= max(1e-6, 5e-4 * max(abs(left), abs(right), 1.0))


def _stat_parse_value(value):
    if isinstance(value, bool) or value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().lower().replace(",", "")
    matched = re.fullmatch(r"([+-]?\d+(?:\.\d+)?)\s*(thousand|million|billion|trillion|bn|[km])?", text)
    if matched:
        number = float(matched.group(1))
        scale = matched.group(2)
        return number * _STAT_SCALES[scale] if scale else number
    try:
        return float(text)
    except ValueError:
        return None


def _stat_normalize_quote(quote):
    text = unicodedata.normalize("NFKC", str(quote or ""))
    text = text.replace("\u00a0", " ").replace("–", "-").replace("—", "-")
    text = text.translate(str.maketrans({
        "％": "%", "．": ".", "。": ".", "·": ".", "℃": ".", "，": ",",
    }))
    text = text.replace("thir d", "third").replace("Thir d", "third")
    text = re.sub(r";n\.?", " in ", text, flags=re.I)
    text = re.sub(r"(\d)\s+,\s+(\d{1,2})(?!\d)", r"\1.\2", text)
    text = re.sub(r"(\d)\s*\.\s*(\d)", r"\1.\2", text)
    text = re.sub(r"\.\s+(\d)", r".\1", text)
    text = re.sub(r"\b\d{1,3}(?: \d{3})+\b", lambda m: m.group(0).replace(" ", ""), text)
    return text


def _stat_quote_numbers(quote):
    text = _stat_normalize_quote(quote)
    low = text.lower()
    found = []
    for matched in re.finditer(
            r"(?<![\d.])(\d+(?:\.\d+)?)(?:\s*(thousand|million|billion|trillion|bn)\b|([km])\b)?",
            low):
        number = float(matched.group(1))
        found.append(number)
        scale = matched.group(2) or matched.group(3)
        if scale:
            found.append(number * _STAT_SCALES[scale])
    for matched in re.finditer(r"(?<!\d)\.(\d+)\b", low):
        found.append(float("0." + matched.group(1)))
    word_alt = "|".join(sorted(_STAT_WORDS, key=len, reverse=True))
    for matched in re.finditer(
            rf"\b({word_alt})(?:[\s-]+({word_alt}))?(?:\s+(thousand|million|billion|trillion|bn)\b)?",
            low):
        first, second, scale = matched.group(1), matched.group(2), matched.group(3)
        if first in ("a", "an") and not scale and not second:
            found.append(1.0)
            continue
        number = float(_STAT_WORDS[first])
        if second and second in _STAT_WORDS:
            extra = _STAT_WORDS[second]
            if first in ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety") and extra < 10:
                number += extra
            elif second == "hundred":
                number *= 100
        found.append(number)
        if scale:
            found.append(number * _STAT_SCALES[scale])
    for matched in re.finditer(
            r"\b(a|one|two|three|four)[\s-]+(half|halves|thirds?|quarters?)\b", low):
        value = _STAT_WORDS[matched.group(1)] * _STAT_FRAC[matched.group(2)]
        found.extend((value, 100 * value))
    token = rf"(?:\d+(?:\.\d+)?|{word_alt})"

    def token_value(token_text):
        if re.fullmatch(r"\d+(?:\.\d+)?", token_text):
            return float(token_text)
        return float(_STAT_WORDS[token_text])

    for matched in re.finditer(rf"\b({token})\s+(?:in|out of)\s+({token})\b", low):
        left, right = token_value(matched.group(1)), token_value(matched.group(2))
        if right:
            found.extend((left, right, left / right, 100 * left / right))
    for word, number in _STAT_MULT.items():
        if re.search(rf"\b{word}\b", low):
            found.append(float(number))
    if re.search(r"\b(someone|somebody)\b", low):
        found.append(1.0)
    return found


def _stat_digit_fallback(value, quote):
    raw = str(value).strip().lstrip("+-").replace(",", "")
    if re.fullmatch(r"\d+(?:\.\d+)?", raw):
        if "." in raw:
            raw = raw.rstrip("0").rstrip(".")
        compact_value = re.sub(r"\D", "", raw)
    else:
        parsed = _stat_parse_value(value)
        if parsed is None:
            return False
        text = format(abs(parsed), "f").rstrip("0").rstrip(".")
        compact_value = re.sub(r"\D", "", text)
    compact_quote = re.sub(r"\D", "", _stat_normalize_quote(quote))
    return bool(compact_value) and compact_value in compact_quote


def _stat_supported(value, quote):
    if isinstance(value, (list, tuple)):
        return bool(value) and all(_stat_supported(item, quote) for item in value)
    parsed = _stat_parse_value(value)
    if parsed is None:
        return _stat_digit_fallback(value, quote)
    targets = [parsed, abs(parsed), abs(parsed) / 100.0, abs(parsed) * 100.0]
    for scale in (1_000, 1_000_000, 1_000_000_000):
        targets.append(abs(parsed) * scale)
    for candidate in _stat_quote_numbers(quote):
        for target in targets:
            if _stat_close(candidate, target) or _stat_close(abs(candidate), abs(target)):
                return True
    return _stat_digit_fallback(value, quote)


def check_stat_numbers(rows):
    for row in rows:
        if row.get("kind") != "stat" or row.get("value") in (None, ""):
            continue
        require(_stat_supported(row.get("value"), row.get("quote")),
                f"{row.get('fact_id')} 统计数字未在原句中出现")


def validate_rows(rows, source):
    facts = index(rows, "fact_id")
    research.validate_facts(facts, {source["source_id"]: source})
    for fid, row in facts.items():
        require(re.fullmatch(r"[\w.-]+", fid), f"引用编号无效 {fid}")
        require(set(research.items(row, "chapters")) <= set(CHAPTERS), "章节编号无效")
        research.items(row, "topics")


def validate_topic_tags(row):
    """Reject malformed new labels before an extraction enters the current batch."""
    topics = research.items(row, "topics")
    require(all(re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", topic) for topic in topics),
            f"{row['fact_id']} 专题须为小写英文短标识，不得含句子片段")
    require(report_fact(row)["topics"] == topics,
            f"{row['fact_id']} 陈述与专题发生错位，请补全 statement 并修复 topics")


def extract(api, context, source, folder, text=None, legacy=None):
    sid = source["source_id"]
    chunks = list(batches(legacy, count=20) if legacy is not None else numbered(text))
    output, decisions = [], []
    rules = instructions()
    logger.info("取证 %s 共 %s 块", sid, len(chunks))

    def run_chunk(seq, chunk):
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
            if legacy is None:
                for row in rows:
                    validate_topic_tags(row)
            validate_rows(rows, dict(source, origin_id=obj["origin_id"], version_status=obj["version_status"]))
            check_stat_numbers(rows)
            check_report.read_evidence(folder, {source["s"]: source}, rows)
            return rows, {key: obj.get(key) for key in
                          ("origin_id", "version_status", "version_basis", "dataset_id", "gap")}

        cache = folder / "extractions" / (digest([cache_model(api), rules, payload])[:24] + ".json")
        if cache.exists():
            logger.info("复用缓存 %s/%s", sid, seq)
            result, detail = verify(read(cache))
        else:
            logger.info("取证 %s 第 %s/%s 块", sid, seq, len(chunks))
            def checked(obj):
                result = verify(obj)
                save(cache, obj)
                return result
            result, detail = ask(api, f"extract/{sid}/{seq}", rules, payload, checked)
        index_path = folder / "extractions" / "index.jsonl"
        with EXTRACTION_INDEX_LOCK:
            with index_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"source_id": sid, "seq": seq, "cache": cache.name},
                                        ensure_ascii=False) + "\n")
        return result, dict(detail, count=len(result))

    workers = 1 if legacy is not None or in_batch_worker() else max(1, EXTRACT_WORKERS)
    jobs = list(enumerate(chunks, 1))
    if workers == 1 or len(jobs) == 1:
        pairs = [run_chunk(seq, chunk) for seq, chunk in jobs]
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            pairs = list(pool.map(lambda item: run_chunk(*item), jobs))
    for result, detail in pairs:
        output.extend(result)
        decisions.append(detail)
    if legacy is None:
        unique = {}
        for row in output:
            # A line can support several distinct numerical or legal claims.
            content = {k: v for k, v in row.items() if k not in ("fact_id", "topics", "chapters")}
            content["quote"] = " ".join(row["quote"].split())
            key = digest(content)
            if key in unique:
                previous = unique[key]
                for field in ("topics", "chapters"):
                    previous[field] = list(dict.fromkeys(previous[field] + row[field]))
            else:
                unique[key] = row
        output = list(unique.values())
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


def report_fact(row):
    """Quarantine sentence fragments split into topic IDs in older extractions."""
    topics = row["topics"]
    tail = re.search(r"([A-Za-z]+)。$", row.get("statement", ""))
    if not tail or not any(topic in TOPICS for topic in topics):
        return row
    quote = " ".join(row["quote"].split())
    phrase = tail[1]
    pending, kept = [], []
    for topic in topics:
        prefix = re.match(r"[A-Za-z0-9()]+", topic)
        if topic in TOPICS or not prefix or phrase + " " + prefix[0] not in quote:
            kept.extend(pending)
            pending = []
            kept.append(topic)
            continue
        phrase += " " + prefix[0]
        pending.append(topic)
        if prefix[0] != topic:
            # A matching quote plus prose attached to the last token confirms the split.
            pending = []
            continuation = re.search(r"([A-Za-z]+)$", topic)
            phrase = continuation[1] if continuation else ""
    kept.extend(pending)
    if kept == topics:
        return row
    logger.warning("事实 %s 的专题含句子片段，原标签保留在 original_topics", row["fact_id"])
    return dict(row, topics=kept, original_topics=topics)


def prepare_evidence(api, country, as_of, fresh):
    ws = workspace_for(country)
    dest = ws / "05_facts"
    folder = report_work_dir(country)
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
    fresh_jobs = {}
    if fresh:
        logger.info("取证来源 %s 份", len(items))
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
            logger.info("取证来源 %s/%s %s", i, len(sources), sid)
            fresh_jobs[sid] = folder / source["text_path"]
        elif sid in legacy:
            rows = legacy[sid]
            try:
                validate_rows(rows, source)
            except (ValueError, KeyError):
                rows = extract(api, context, source, folder, legacy=rows)
            all_rows.extend(rows)
    if fresh_jobs:
        partial = dest / "partial"
        partial.mkdir(parents=True, exist_ok=True)

        def extract_source(sid):
            text = fresh_jobs[sid].read_text(encoding="utf-8-sig")
            rows = extract(api, context, sources[sid], folder, text=text)
            save(partial / f"{sid}.json", {"Facts": rows})
            return rows

        runner = BatchRunner(api, folder / "extractions", context, "EXTRACTION_WORKERS", EXTRACT_WORKERS)
        # Keep all workers busy across short documents, and across chunks of very long ones.
        small = [sid for sid, path in fresh_jobs.items() if path.stat().st_size <= 48000]
        results = dict(zip(small, runner.dispatch(extract_source, small)))
        for sid in fresh_jobs:
            if sid not in results:
                results[sid] = extract_source(sid)
            all_rows.extend(results[sid])
    require(all_rows, "没有可用事实")
    ledger = list(sources.values())
    check_report.read_evidence(folder, index(ledger, "s"), all_rows)
    save(folder / "ledger_sources.json", ledger)
    report_rows = [report_fact(row) for row in all_rows]
    save(folder / "facts.json", {"Facts": report_rows})
    require(digest(rows_from([folder / "facts.json"])) == digest(report_rows), "落盘事实与已核事实不一致")
    save(folder / "coverage.json", coverage_from_facts(plan, [folder / "facts.json"], sources))
    if fresh:
        current.mkdir(parents=True, exist_ok=True)
        save(current / "facts.01.json", {"Facts": all_rows})
        save(current / "manifest.json", {"country": country, "as_of": as_of, "sources": ledger,
                                        "facts_hash": digest(all_rows), "plan": plan,
                                        "not_searched": raw.get("not_searched", [])})
    return folder
