"""Build reproducible source, evidence and topic indexes for one report."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import tempfile
from collections import defaultdict
from datetime import date
from decimal import Decimal, DecimalException
from pathlib import Path

import stages
from check_report import TEMPLATE, index_rows, read_evidence, read_json, require

CHAPTERS = re.findall(r'<section class="report-section" id="([^"]+)">', TEMPLATE.read_text(encoding="utf8"))


def save(path, value):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf8", delete=False) as tmp:
        json.dump(value, tmp, ensure_ascii=False, indent=2, allow_nan=False)
    Path(tmp.name).replace(path)


def items(row, field, allow_empty=False):
    values = row.get(field)
    require(isinstance(values, list) and (values or allow_empty)
            and all(isinstance(v, str) and v.strip() for v in values), f"{field} 需要字符串数组")
    require(len(values) == len(set(values)), f"{field} 含重复编号")
    return values


def audit(folder, ledger):
    index_rows(list(ledger.values()), "source_id")
    groups = defaultdict(list)
    missing = {}
    for sid, source in ledger.items():
        require(re.fullmatch(r"S\d+", sid), f"来源编号错误 {sid}")
        fields = ("title", "role", "status", "jurisdiction", "version_status")
        gaps = [field for field in fields if not source.get(field)]
        origin = source.get("origin_id")
        if origin in (None, "", "unknown"):
            gaps.append("origin_id")
        else:
            groups["origin:" + origin].append(sid)
        if source.get("url"):
            groups["url:" + source["url"].split("#")[0]].append(sid)
        if source.get("dataset_id"):
            groups["dataset:" + source["dataset_id"]].append(sid)
        if source.get("text_path"):
            raw = (folder / source["text_path"]).read_text(encoding="utf-8-sig")
            normalized = " ".join(raw.split())
            if normalized:
                digest = hashlib.sha256(normalized.encode()).hexdigest()
                source["_snapshot_hash"] = digest
                groups["sha256:" + digest].append(sid)
            else:
                gaps.append("空快照")
        else:
            gaps.append("无本地快照")
        if gaps:
            missing[sid] = gaps
    result = {"sources": len(ledger), "review": missing,
              "related": {k: v for k, v in groups.items() if len(v) > 1}}
    save(folder / "source_audit.json", result)
    print(f"来源 {len(ledger)}，需检查 {len(missing)}，关联组 {len(result['related'])}")


def build_index(folder, ledger, facts):
    by_topic = defaultdict(list)
    by_source = {source["source_id"]: [] for source in ledger.values()}
    by_chapter = {key: [] for key in CHAPTERS}
    for fid, fact in facts.items():
        by_source[fact["source_id"]].append(fid)
        for topic in items(fact, "topics"):
            by_topic[topic].append(fid)
        for chapter in items(fact, "chapters"):
            require(chapter in by_chapter, f"{fid} 未知章节 {chapter}")
            by_chapter[chapter].append(fid)
    save(folder / "evidence_index.json", {"topics": by_topic, "chapters": by_chapter,
         "sources": by_source, "no_facts": [k for k, v in by_source.items() if not v]})
    print(f"事实 {len(facts)}，专题 {len(by_topic)}，无事实来源 {sum(not v for v in by_source.values())}")
    return by_topic


def validate_facts(facts, sources):
    fields = {
        "rule": ("actor", "action", "legal_status", "conditions", "exceptions"),
        "event": ("event_type", "date", "legal_status"),
        "stat": ("period", "population", "denominator", "value", "unit", "method"),
        "definition": ("term",),
        "observation": ("method",),
    }
    for fid, fact in facts.items():
        source = sources[fact["source_id"]]
        origin = source.get("origin_id")
        require(origin and source.get("version_status") in ("verified", "uncertain"),
                f"{fid} 缺原始出处或版本审查")
        require(not (origin == "unknown" and source.get("version_status") == "verified"),
                f"{fid} 原始出处未知，不能标为已核定版本")
        require(fact.get("kind") in fields, f"{fid} 未知事实类型")
        for field in ("statement", "jurisdiction", "product", "family", *fields[fact["kind"]]):
            require(field in fact and fact[field] is not None and str(fact[field]).strip(),
                    f"{fid} 缺少 {field}")


def calculate(metrics, facts):
    results = {}
    for mid, row in metrics.items():
        ids = items(row, "facts")
        require(row.get("unit") and row.get("basis") and set(ids) <= facts.keys(), f"{mid} 缺口径、单位或输入")
        values = [Decimal(str(facts[fid]["value"])) for fid in ids]
        require(all(v.is_finite() for v in values), f"{mid} 数值无效")
        op = row["op"]
        if op == "sum":
            value = sum(values)
        else:
            require(len(values) == 2, f"{mid} 需要两个输入")
            a, b = values
            if op == "difference":
                value = a - b
            elif op == "multiply":
                value = a * b
            elif op in ("ratio", "percent"):
                require(b != 0, f"{mid} 分母为零")
                value = a / b * (100 if op == "percent" else 1)
            else:
                raise ValueError(f"{mid} 运算未知 {op}")
        results[mid] = {**row, "result": str(value)}
    return results


def review(folder, facts, ledger, topics):
    profile = read_json(folder / "country_profile.json")
    date.fromisoformat(profile["as_of"])
    require(profile.get("country") and profile.get("scope"), "缺国家或范围")
    sources = index_rows(list(ledger.values()), "source_id")
    validate_facts(facts, sources)
    plans = index_rows(profile["topics"], "id")
    require(plans and topics.keys() <= plans.keys(), "专题计划为空或遗漏证据专题")
    staged = profile.get("workflow") == "staged"
    if staged:
        rows = stages.collect(folder, profile, facts, sources, topics, save)
    else:
        rows = read_json(folder / "claims.json")
    claims = index_rows(rows, "id")
    metrics = calculate(index_rows(profile.get("metrics", []), "id"), facts)
    require(not metrics.keys() & facts.keys(), "计算编号和事实编号不能重复")
    chapters = {key: [] for key in CHAPTERS}
    used = set()
    dossiers = {tid: {"question": plan.get("question"), "gap": plan.get("gap"),
                      "facts": topics.get(tid, []), "claims": [], "counter": []}
                for tid, plan in plans.items()}
    for cid, row in claims.items():
        ids = set(items(row, "facts"))
        opposing = set(items(row, "counter", allow_empty=True))
        require(ids | opposing <= facts.keys() and not ids & opposing, f"{cid} 证据编号错误")
        require(row.get("topic") in plans and row["topic"] in topics
                and ids.intersection(topics[row["topic"]]), f"{cid} 专题无直接证据")
        require(row.get("type") in ("direct", "synthesis", "estimate", "scenario", "disputed"),
                f"{cid} 结论类型无效")
        for field in ("text", "scope", "reason", "review"):
            require(str(row.get(field) or "").strip(), f"{cid} 缺 {field}")
        if row["type"] == "synthesis":
            supporting = [sources[facts[f]["source_id"]] for f in ids]
            independent = any(
                stages.independent(a, b)
                for i, a in enumerate(supporting) for b in supporting[i + 1:]
            )
            require(independent and row.get("comparison"), f"{cid} 缺独立出处或可比性说明")
        if staged:
            stages.check_analysis(row, sources, facts)
        if opposing:
            require(row.get("resolution"), f"{cid} 缺反证处理")
        if row["type"] == "disputed":
            require(opposing, f"{cid} 缺冲突另一方")
        elif row["type"] != "scenario":
            require(all(sources[facts[f]["source_id"]]["version_status"] == "verified" for f in ids),
                    f"{cid} 使用了版本待核的依据")
        if row["type"] == "estimate":
            require(row.get("metrics"), f"{cid} 缺计算记录")
        for mid in row.get("metrics", []):
            require(mid in metrics and set(metrics[mid]["facts"]) <= ids, f"{cid} 计算输入未完整引用")
        for chapter in items(row, "chapters"):
            require(chapter in chapters, f"{cid} 未知章节 {chapter}")
            chapters[chapter].append(cid)
        used.update(ids | opposing)
        dossier = dossiers[row["topic"]]
        dossier["claims"].append(cid)
        dossier["counter"].extend(sorted(opposing))
    answered = {tid for tid, dossier in dossiers.items() if dossier["claims"]}
    for tid, plan in plans.items():
        require(plan.get("question") and (tid in answered or plan.get("gap")), f"{tid} 缺研究问题、结论或缺口")
    if staged:
        stages.chapter_packets(folder, profile, chapters, claims, facts, metrics, sources, save)
        save(folder / "claims.json", rows)
    save(folder / "research_review.json", {"chapters": chapters, "metrics": metrics, "topics": dossiers,
         "unused_facts": sorted(facts.keys() - used), "unanswered": sorted(plans.keys() - answered)})
    print(f"结论 {len(claims)}，计算 {len(metrics)}，未用事实 {len(facts) - len(used)}")
    return claims, metrics


def run(folder, stage):
    ledger = index_rows(read_json(folder / "ledger_sources.json"), "s")
    audit(folder, ledger)
    if stage == "audit":
        return
    if stage == "merge":
        batches = sorted(p for p in folder.glob("facts.*.json") if re.fullmatch(r"facts\.\d+\.json", p.name))
        require(batches, "没有 facts.NN.json 批次文件")
        combined = []
        for batch in batches:
            data = read_json(batch)
            rows = data["Facts"] if isinstance(data, dict) else data
            combined.extend(index_rows(rows, "fact_id").values())
        index_rows(combined, "fact_id")
        require(combined, "批次为空，无法替换事实文件")
        read_evidence(folder, ledger, combined)
        save(folder / "facts.json", {"Facts": combined})
        return
    facts = read_evidence(folder, ledger)
    topics = build_index(folder, ledger, facts)
    if stage == "packets":
        profile = read_json(folder / "country_profile.json")
        require(profile.get("workflow") == "staged", "请在新研究目录使用 staged 模式")
        sources = index_rows(list(ledger.values()), "source_id")
        validate_facts(facts, sources)
        manifest = stages.packets(folder, profile, facts, sources, topics, save)
        for name in ("studies", "reviews", "chapters"):
            (folder / name).mkdir(exist_ok=True)
        for tid, entry in manifest.items():
            path = folder / "studies" / entry["file"]
            if path.exists():
                study = read_json(path)
                state = stages.digest(study) if study.get("revision") == entry["revision"] else "已过期"
                print(tid, "study_hash", state)
            else:
                print(tid, entry["file"], "待研究")
    if stage == "review":
        claims, metrics = review(folder, facts, ledger, topics)
        return ledger, facts, claims, metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["audit", "merge", "index", "packets", "review"])
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        run(args.folder, args.stage)
    except (ValueError, KeyError, TypeError, OSError, DecimalException) as exc:
        parser.error(str(exc))
