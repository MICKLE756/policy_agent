"""Step 6 evidence selection and resumable, ordered policy synthesis."""
import logging

from .evidence import fact_paths, rows_from
from .report_model import batches, packed
from .batch_runner import BatchRunner
from .runtime import digest, read, require, research, save
from .studies import reduce_notes

logger = logging.getLogger(__name__)
MAP_RULES = (
    "按政策相关性分级。直接规则、定义、实施与执法、例外和反证优先。统计、观察和背景仅在"
    "影响适用范围、趋势或执行判断时保留。合并同义证据并列出编号，勿合并不同辖区、时点、"
    "主体、法律状态或相反证据。返回 {summary,keep:[事实编号],excluded:{编号:具体理由}}，"
    "每个编号恰好出现一次。summary 按法规归纳，保留文书和事实编号、数值、时点、边界、"
    "冲突和例外，避免逐条复述。无相关证据时说明缺口。摘要 JSON 编码最多 8000 字符。"
)


def compact_facts(rows):
    """Drop report routing metadata and exact repeats only in the policy view."""
    unique, omitted = {}, {}
    for row in rows:
        fact = {k: v for k, v in row.items()
                if k not in ("chapters", "topics", "legacy", "fact_id") and v is not None}
        if fact.get("action") == fact.get("statement"):
            fact.pop("action", None)
        key = digest(fact)
        if key in unique:
            omitted[row["fact_id"]] = "与同源同位置事实重复：" + unique[key]["fact_id"]
        else:
            unique[key] = dict(fact, fact_id=row["fact_id"])
    return list(unique.values()), omitted


def validate_map(obj, ids):
    keep = research.items(obj, "keep", allow_empty=True)
    omit = obj["excluded"]
    require(isinstance(omit, dict) and all(isinstance(v, str) and v.strip() for v in omit.values())
            and set(keep).isdisjoint(omit) and set(keep) | omit.keys() == ids,
            "筛选未逐条交代事实去向")
    require(isinstance(obj["summary"], str) and obj["summary"].strip()
            and len(packed(obj["summary"])) <= 8000, "筛选摘要为空或超过 8000 字符")
    return obj


def legacy_summaries(obj, rows, input_hash):
    """Unsigned historical maps are accepted only on explicit current-batch resume."""
    require(obj.get("input_hash") == input_hash, "旧筛选与当前事实不匹配")
    keep = research.items({"keep": obj["retained"]}, "keep", allow_empty=True)
    excluded = obj["excluded"]
    require(isinstance(excluded, dict) and all(isinstance(v, str) and v.strip() for v in excluded.values())
            and set(keep).isdisjoint(excluded)
            and set(keep) | excluded.keys() == {r["fact_id"] for r in rows}, "旧筛选事实编号覆盖异常")
    notes = obj["summaries"]
    require(isinstance(notes, list) and len(notes) == sum(1 for _ in batches(rows, count=45))
            and all(isinstance(s, str) and s.strip() for s in notes), "旧筛选批数或摘要异常")
    logger.info("复用旧筛选 %d 批，已核对事实哈希和编号覆盖，旧版未记录模型版本", len(notes))
    return notes


def policy_input(api, ws, country, as_of, *, resume=False):
    facts = ws / "05_facts"
    manifest = facts / "current/manifest.json"
    if resume or manifest.parent.exists():
        meta = read(manifest)
        require(meta["country"] == country and meta["as_of"] == as_of, "取证批次与政策阶段不匹配")
    rows = rows_from(fact_paths(facts))
    original_size = len(packed(rows))
    if original_size <= 100000:
        return "05_facts"

    folder = ws / "04_intake"
    cache = folder / "policy_cache"
    context = dict(country=country, as_of=as_of, task="政策约束、例外、法律档案及相反证据")
    runner = BatchRunner(api, cache, context, "POLICY_WORKERS")
    input_hash = digest(rows)
    path = folder / "policy_map.json"
    signature = digest([runner.identity, MAP_RULES, input_hash, "policy-map-v1"])
    notes = None
    if path.exists():
        try:
            saved = read(path)
            if saved.get("signature") == signature:
                checksum = saved.pop("checksum", None)
                require(checksum == digest(saved), "筛选汇总校验失败")
                notes = saved["summaries"]
                logger.info("复用已校验的政策筛选 %d 批", len(notes))
        except (ValueError, KeyError, TypeError, AttributeError):
            logger.warning("筛选汇总损坏，从分批缓存恢复")
        else:
            if resume and "signature" not in saved:
                notes = legacy_summaries(saved, rows, input_hash)
    def select(item):
        i, group = item
        ids = {r["fact_id"] for r in group}
        return runner.checkpoint(f"policy-world/map/{i}", MAP_RULES, dict(context=context, facts=group),
                          lambda obj: validate_map(obj, ids))

    if notes is None:
        compact, excluded = compact_facts(rows)
        groups = list(batches(compact, count=80))
        logger.info("政策事实 %d → %d 条，%d → %d 字符", len(rows), len(compact),
                    original_size, len(packed(compact)))
        notes, retained = [], []
        for result in runner.dispatch(select, enumerate(groups)):
            notes.append(result["summary"])
            excluded.update(result["excluded"])
            retained.extend(result["keep"])
        output = dict(excluded=excluded, retained=retained, input_hash=input_hash,
                      signature=signature, summaries=notes)
        save(path, dict(output, checksum=digest(output)))
    findings = reduce_notes(api, notes, "policy-world", checkpoint=runner.checkpoint, dispatch=runner.dispatch)
    save(folder / "policy_findings.json", dict(context=context, findings=findings))
    return "04_intake/policy_findings.json"
