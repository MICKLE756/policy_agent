"""Topic-specific evidence, independently reviewed findings and chapter inputs."""
import hashlib
import json

from check_report import index_rows, read_json, require


def digest(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(raw.encode("utf8")).hexdigest()


def independent(a, b):
    if any(s.get("origin_id") in (None, "", "unknown") for s in (a, b)):
        return False
    if a.get("url") and a["url"].split("#")[0] == (b.get("url") or "").split("#")[0]:
        return False
    for key in ("origin_id", "dataset_id", "_snapshot_hash"):
        if a.get(key) and a[key] == b.get(key):
            return False
    return True


def packets(folder, profile, facts, sources, topics, save):
    plans = index_rows(profile["topics"], "id")
    require(plans and topics.keys() <= plans.keys(), "核对专题清单")
    context = {k: profile[k] for k in ("country", "scope", "as_of")}
    context["jurisdictions"] = profile.get("jurisdiction_tree", profile.get("coverage"))
    context["product_map"] = profile.get("product_map")
    work = folder / "packets"
    work.mkdir(exist_ok=True)
    manifest = {}
    for tid, plan in plans.items():
        require(plan.get("question"), f"{tid} 缺研究问题")
        include = [tid, *plan.get("related", [])]
        require(set(include) <= plans.keys(), f"{tid} 未知关联专题")
        ids = sorted({fid for key in include for fid in topics.get(key, [])})
        selected = {key: facts[key] for key in ids}
        documents = {f["source_id"]: sources[f["source_id"]] for f in selected.values()}
        metrics = [m for m in profile.get("metrics", []) if set(m["facts"]) <= selected.keys()]
        packet = {**context, "plan": plan, "facts": selected, "sources": documents, "metrics": metrics}
        packet["revision"] = digest(packet)
        name = digest(tid)[:16] + ".json"
        require(name not in {row["file"] for row in manifest.values()}, "专题文件名冲突")
        save(work / name, packet)
        manifest[tid] = {"file": name, "revision": packet["revision"], "count": len(ids)}
    save(work / "index.json", manifest)
    return manifest


def check_analysis(row, sources, facts):
    cid = row["id"]
    support = set(row["facts"])
    counter = set(row["counter"])
    if row["type"] != "direct" or "summary" in row["chapters"]:
        for key in ("mechanism", "alternative", "decision", "reversal"):
            require(str(row.get(key) or "").strip(), f"{cid} 缺少分析字段 {key}")
    if row["type"] == "direct" and not counter:
        return
    covered = set()
    joined = False
    for edge in row.get("links", []):
        left, right = edge["pair"]
        require(left in support and right in support | counter and left != right, f"{cid} 无效证据对")
        require(edge["relation"] in ("supports", "implements", "limits", "changes", "conflicts", "compares"),
                f"{cid} 未知证据关系")
        for key in ("place", "time", "object", "basis", "effect"):
            require(str(edge.get(key) or "").strip(), f"{cid} 证据对缺 {key}")
        if right in counter:
            require(edge["relation"] in ("limits", "conflicts", "changes"), f"{cid} 反证关系错误")
        elif edge["relation"] != "conflicts":
            joined |= independent(sources[facts[left]["source_id"]], sources[facts[right]["source_id"]])
        covered.update((left, right))
    require(counter <= covered, f"{cid} 未解释反证")
    if row["type"] == "synthesis":
        require(joined and support <= covered, f"{cid} 缺独立来源之间的明确联系")


def collect(folder, profile, facts, sources, topics, save):
    manifest = packets(folder, profile, facts, sources, topics, save)
    results = []
    for tid, entry in manifest.items():
        name = entry["file"]
        packet = read_json(folder / "packets" / name)
        study = read_json(folder / "studies" / name)
        require(study["revision"] == entry["revision"], f"{tid} 材料已更新，请重新研究")
        require(all(set(row.get("metrics", [])) <= {m["id"] for m in packet["metrics"]}
                    for row in study["claims"]), f"{tid} 计算项缺失或依据未分配")
        require(study.get("search") and study.get("limitations"), f"{tid} 缺反查范围或局限")
        local = index_rows(study["claims"], "id")
        used = set()
        for row in local.values():
            require(row["topic"] == tid, f"{tid} 判断归属错误")
            used.update(row["facts"])
            used.update(row["counter"])
        excluded = study.get("excluded", {})
        require(isinstance(excluded, dict) and all(str(v).strip() for v in excluded.values()),
                f"{tid} 缺排除理由")
        require(not used.intersection(excluded) and used | excluded.keys() == packet["facts"].keys(),
                f"{tid} 有遗漏、重复排除或未分配的证据")
        review = read_json(folder / "reviews" / name)
        require(review["study_hash"] == digest(study) and review.get("verdict") == "pass",
                f"{tid} 请复审当前研究结果")
        require(review.get("challenge") and review.get("finding"), f"{tid} 缺审稿意见")
        results.extend(local.values())
    path = folder / "integration.json"
    if path.exists():
        combined = read_json(path)
        studies = {t: read_json(folder / "studies" / v["file"]) for t, v in manifest.items()}
        require(combined["revision"] == digest([manifest, studies]), "综合研究依据已变化")
        groups = combined["plan"]["groups"]
        require(len(groups) == len(combined["results"]), "综合任务遗漏")
        for group, result in zip(groups, combined["results"]):
            study = result["study"]
            require(result["study_hash"] == digest(study) and result["review"]["verdict"] == "pass",
                    "综合研究需重新复审")
            for claim in study["claims"]:
                require(claim["topic"] == group["topic"] and
                        set(claim["facts"] + claim["counter"]) <= set(group["facts"]), "综合证据越界")
                results.append(claim)
    return results


def chapter_packets(folder, profile, chapters, claims, facts, metrics, sources, save):
    work = folder / "chapter_inputs"
    work.mkdir(exist_ok=True)
    for chapter, ids in chapters.items():
        selected = {key: claims[key] for key in ids}
        evidence = {key for row in selected.values() for key in row["facts"] + row["counter"]}
        evidence.update(fid for fid, f in facts.items() if chapter in f["chapters"])
        if chapter == "dossiers":
            evidence.update(facts)
        if chapter == "important-laws":
            evidence.update(k for k, f in facts.items() if f["kind"] == "rule" or f.get("instrument_id"))
        packet = {"chapter": chapter, "as_of": profile["as_of"], "country": profile["country"],
                  "scope": profile["scope"], "claims": selected,
                  "facts": {key: facts[key] for key in sorted(evidence)},
                  "metrics": {k: v for k, v in metrics.items() if set(v["facts"]) <= evidence},
                  "sources": {facts[k]["source_id"]: sources[facts[k]["source_id"]] for k in evidence},
                  "gaps": [p for p in profile["topics"] if p.get("gap")]}
        if chapter == "sources":
            packet["sources"] = sources
        packet["revision"] = digest(packet)
        save(work / f"{chapter}.json", packet)
