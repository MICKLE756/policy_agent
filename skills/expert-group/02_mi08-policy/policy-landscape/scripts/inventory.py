#!/usr/bin/env python3
"""Validate a scoped inventory, never certify legal exhaustiveness."""
import argparse
import hashlib
import json
from pathlib import Path

FAMILIES = ("directory", "flavor", "disposable", "origin", "presentation", "tariff", "other")
SURVEY_TOPICS = (
    ("用户规模", "使用率", "流行率", "使用人数"),
    ("一次性", "设备占比", "设备与一次性", "产品结构"),
    ("青少年", "青年", "未成年"),
    ("非法", "查获", "缉私", "走私"),
    ("渠道", "价格", "零售价"),
)
HIGH_IMPACT = ("关税", "HTS", "准入", "即将生效")


def digest(d):
    return hashlib.sha256(json.dumps({k: v for k, v in d.items() if k != "snapshot"},
                                     ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def _text(value):
    if isinstance(value, list):
        return " ".join(_text(x) for x in value)
    if isinstance(value, dict):
        return " ".join(_text(x) for x in value.values())
    return "" if value is None else str(value)


def validate(d, require_survey=False):
    e = []

    def need(r, fs, label):
        for f in fs.split():
            if f not in r or r[f] in (None, ""):
                e.append(label + " missing " + f)

    if d.get("schema_version") != "mi08-policy-inventory/1.0":
        e.append("schema")
    sn = d.get("snapshot", {})
    need(sn, "inventory_id version as_of mode scope content_hash", "snapshot")
    if sn.get("content_hash") != digest(d):
        e.append("hash")
    idx = {}
    for table, key in [("policies", "policy_id"), ("sources", "source_id"), ("coverage", "coverage_id")]:
        rows = d.get(table, [])
        ids = [r.get(key) for r in rows]
        idx[table] = set(ids)
        if not rows or None in ids or len(ids) != len(set(ids)):
            e.append("empty/duplicate IDs " + table)

    def refs(r):
        for x in r.get("source_ids", []):
            if x not in idx["sources"]:
                e.append("source ref " + str(x))

    for p in d.get("policies", []):
        need(p, "policy_id policy_family_id name official_title instrument_number session "
             "instrument_type jurisdiction authority status status_as_of product_scope "
             "business_stages relevance priority priority_reason source_ids discovery_status "
             "deep_research_status key_dates instrument_family market_weight", "policy")
        refs(p)
        if not p.get("source_ids"):
            e.append("policy without source")
        if p.get("priority") not in ["P1", "P2", "P3"]:
            e.append("priority")
        if p.get("instrument_family") not in FAMILIES:
            e.append("instrument_family " + str(p.get("policy_id")))
        reason = str(p.get("priority_reason") or "")
        if "市场暴露" not in reason or "节点临近" not in reason:
            e.append("priority_reason " + str(p.get("policy_id")))
        if p.get("discovery_status") not in ["verified", "candidate"]:
            e.append("discovery status")
        if p.get("deep_research_status") not in ["not_started", "in_progress", "complete", "deferred"]:
            e.append("deep research status")
        if p.get("deep_research_status") == "deferred" and not p.get("defer_reason"):
            e.append("defer reason")
        for x in p.get("related_policy_ids", []):
            if x not in idx["policies"]:
                e.append("policy ref " + x)
    queue = {x.get("policy_id") for x in d.get("research_queue", [])}
    p1_queue = {x.get("policy_id") for x in d.get("research_queue", []) if x.get("priority") == "P1"}
    for p in d.get("policies", []):
        if p.get("priority") == "P1" and p.get("deep_research_status") not in ["complete", "deferred"] and p["policy_id"] not in queue:
            e.append("P1 missing queue " + p["policy_id"])
    for q in d.get("research_queue", []):
        if q.get("policy_id") not in idx["policies"] or not q.get("questions"):
            e.append("invalid queue")
    for c in d.get("coverage", []):
        need(c, "jurisdiction topic product_scope business_stage status query checked_at", "coverage")
        refs(c)
        if c.get("status") not in ["found", "searched_no_match", "not_searched", "inaccessible", "not_applicable"]:
            e.append("coverage status")
        if c.get("status") in ["not_searched", "inaccessible"] and not c.get("next_action"):
            e.append("unresolved coverage needs next_action")
        blob = str(c.get("topic") or "") + str(c.get("business_stage") or "")
        if c.get("status") == "not_searched" and any(k in blob for k in HIGH_IMPACT) and not p1_queue:
            e.append("high-impact not_searched needs P1 queue " + str(c.get("coverage_id")))
    scans = d.get("family_scan")
    if not isinstance(scans, list) or not scans:
        e.append("family_scan")
    else:
        seen = set()
        for row in scans:
            if not isinstance(row, dict):
                e.append("family_scan row")
                continue
            need(row, "family scan_scope scanned_at", "family_scan")
            for key in ("found_jurisdictions", "candidate_jurisdictions", "unscanned_jurisdictions"):
                if not isinstance(row.get(key), list):
                    e.append("family_scan missing " + key)
            if row.get("family") not in FAMILIES:
                e.append("family_scan family " + str(row.get("family")))
            else:
                seen.add(row["family"])
        for family in FAMILIES:
            if family not in seen:
                e.append("family_scan missing " + family)
    surveys = [s for s in d.get("sources", []) if s.get("source_type") == "survey"]
    if require_survey or surveys:
        if require_survey and len(surveys) < 6:
            e.append("survey quota")
        blob = " ".join(_text(s) for s in surveys) + " " + " ".join(_text(c) for c in d.get("coverage", []))
        for topic in SURVEY_TOPICS:
            covered = any(k in blob for k in topic)
            gap = any(c.get("status") == "searched_no_match" and any(k in _text(c) for k in topic)
                      for c in d.get("coverage", []))
            if require_survey and not covered and not gap:
                e.append("survey topic " + topic[0])
    return e


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["seal", "validate"])
    p.add_argument("input")
    p.add_argument("--require-survey", action="store_true")
    a = p.parse_args()
    f = Path(a.input)
    d = json.loads(f.read_text(encoding="utf-8"))
    if a.command == "seal":
        d["snapshot"]["content_hash"] = digest(d)
        f.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        return
    errors = validate(d, require_survey=a.require_survey)
    print(json.dumps({"ok": not errors, "errors": errors}, ensure_ascii=False))
    raise SystemExit(bool(errors))


if __name__ == "__main__":
    main()
