"""Freeze report materials for a separate reader and verify the resulting decision."""
import hashlib
import json
from pathlib import Path

import yaml


def _unique(pairs):
    values = {}
    for key, value in pairs:
        if key in values:
            raise ValueError(f"Duplicate key: {key}")
        values[key] = value
    return values


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)


def file_digest(path):
    result = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def object_digest(data):
    encoded = json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def policy(root, registry, expert):
    if expert not in registry["active_order"]:
        raise ValueError("Unknown expert")
    with (root / registry["publication_review"]["standards"]).open(encoding="utf-8") as handle:
        standards = yaml.safe_load(handle)
    owner_source = registry["primary_skills"].get(expert) or registry[expert]["entry"]
    out = {
        "version": standards["version"], "expert": expert, "owner_source": owner_source,
        "owner_source_sha256": file_digest(root / owner_source), "common": standards["shared"],
        "domain": standards["domains"][expert], "protocol": registry["editorial_protocol"],
        "protocol_sha256": file_digest(root / registry["editorial_protocol"]),
    }
    status = registry.get("skill_package_status") or {}
    if expert in status.get("method_only", []):
        out["package_status"] = "method_only"
        out["warning"] = "method-only package: no program validation; host AI executes by outline"
    elif expert in status.get("archived_legacy", []):
        out["package_status"] = "archived_legacy"
        out["warning"] = "sealed legacy package; do not execute in this repository without regression acceptance"
    return out


def has_text(value):
    return isinstance(value, str) and bool(value.strip())


def freeze(subject_path, rules):
    subject = load_json(subject_path)
    if subject.get("expert") != rules["expert"] or not all(has_text(subject.get(k)) for k in ("author", "scope", "audience")):
        raise ValueError("The subject needs the registered owner, author, scope and audience")
    artifacts = subject.get("artifacts")
    if not isinstance(artifacts, dict) or "report" not in artifacts.values():
        raise ValueError("Include the actual report and its supporting materials")
    hashes = {}
    base = subject_path.resolve().parent
    for name, kind in artifacts.items():
        path = (base / name).resolve()
        if Path(name).is_absolute() or base not in path.parents or not path.is_file() or path.stat().st_size == 0:
            raise ValueError(f"Invalid release file: {name}")
        if kind not in ("report", "evidence", "state"):
            raise ValueError(f"Unknown artifact role: {kind}")
        hashes[name] = file_digest(path)
    units = subject.get("units")
    if not isinstance(units, dict) or not units:
        raise ValueError("List the claims and exhibits a reader will actually see")
    for key, unit in units.items():
        if not has_text(key) or not isinstance(unit, dict) or unit.get("placement") not in ("deep", "full", "appendix"):
            raise ValueError(f"Missing unit or placement: {key}")
        role = unit.get("role")
        if role not in ("finding", "baseline", "case", "support", "method", "open_question"):
            raise ValueError(f"Missing or unknown content role: {key}")
        if role in ("method", "open_question") and unit["placement"] != "appendix":
            raise ValueError(f"A standalone method or open question belongs in research notes: {key}")
        if unit["placement"] == "deep" and (role == "support" or not all(has_text(unit.get(k)) for k in ("question", "judgment"))):
            raise ValueError(f"A lead result needs the reader's question and the specific finding: {key}")
        if artifacts.get(unit.get("report")) != "report" or not all(has_text(unit.get(k)) for k in ("locator", "evidence")):
            raise ValueError(f"Missing report, visible location or evidence locator: {key}")
    payload = {"subject": subject, "files": hashes, "policy": rules}
    return {**payload, "subject_digest": object_digest(payload)}


def verify(packet, review_path):
    review = load_json(review_path)
    subject = packet["subject"]
    if review.get("subject_digest") != packet["subject_digest"]:
        raise ValueError("Content, evidence, placement or review criteria changed. Review this version.")
    reviewer = review.get("reviewer")
    if not has_text(reviewer) or reviewer.strip().casefold() == subject["author"].strip().casefold() or not has_text(review.get("independence")):
        raise ValueError("A separate reader must identify their role")
    if review.get("status") != "reviewed" or review.get("open_blockers") != [] or not has_text(review.get("coverage_check")):
        raise ValueError("Coverage or publication issues remain open")
    assessments = review.get("domain_checks")
    if not isinstance(assessments, dict) or set(assessments) != set(packet["policy"]["domain"]):
        raise ValueError("Review each applicable domain criterion or give its reason for non-applicability")
    for criterion, result in assessments.items():
        if not isinstance(result, dict) or result.get("status") not in ("supported", "scoped", "not_applicable") or not has_text(result.get("basis")):
            raise ValueError(f"Unresolved or unexplained criterion: {criterion}")
    units = subject["units"]
    decisions = review.get("decisions")
    if not isinstance(decisions, dict) or set(decisions) != set(units):
        raise ValueError("Every claim and exhibit requires an independent decision")
    for key, item in decisions.items():
        if not isinstance(item, dict) or item.get("placement") != units[key]["placement"] or not has_text(item.get("reason")):
            raise ValueError(f"Placement or disposition remains unresolved: {key}")
    return {"status": "independent_review_record_verified", "expert": subject["expert"],
            "reviewer": reviewer, "subject_digest": packet["subject_digest"],
            "review_sha256": file_digest(review_path), "reviewed_units": len(decisions), "files": packet["files"]}
