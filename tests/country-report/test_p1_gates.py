"""P1 生产门禁：版图 1.1、第 6/7 步校验、归族环节、扩散辖区、档案角色门。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "country-report"))
sys.path.insert(0, str(_ROOT / "skills" / "expert-group" / "02_mi08-policy" / "policy-landscape" / "scripts"))
sys.path.insert(0, str(_ROOT / "skills" / "expert-group" / "02_mi08-policy" / "policy" / "scripts"))
sys.path.insert(0, str(_ROOT / "skills" / "expert-group" / "02_mi08-policy" / "product-implications" / "scripts"))
sys.path.insert(0, str(_ROOT / "skills" / "expert-group" / "02_mi08-policy" / "policy-world" / "scripts"))

import inventory  # noqa: E402
import cover_law_families as clf  # noqa: E402
import needs_v3  # noqa: E402
import policy_layer as PL  # noqa: E402
import validate_engine_stage  # noqa: E402
import validate_implications  # noqa: E402
from core.local.addresses import families_for, roles_for  # noqa: E402


def _inventory():
    families = ["directory", "flavor", "disposable", "origin", "presentation", "tariff", "other"]
    surveys = [
        ("S1", "用户规模与使用率调查"),
        ("S2", "设备与一次性占比"),
        ("S3", "青少年使用调查"),
        ("S4", "非法市场与查获"),
        ("S5", "渠道与价格监测"),
        ("S6", "成人使用率复核"),
    ]
    data = {
        "schema_version": "mi08-policy-inventory/1.0",
        "snapshot": {
            "inventory_id": "ZX-1", "version": "1", "as_of": "2026-12-16", "mode": "baseline",
            "scope": {"country": "ZX"}, "content_hash": "",
        },
        "policies": [{
            "policy_id": "ZX-2025-DSP", "policy_family_id": "disposable", "name": "一次性禁令",
            "official_title": "Disposable Ban", "instrument_number": "未编号", "session": "不适用",
            "instrument_type": "regulation", "jurisdiction": "ZX", "authority": "ZX",
            "status": "in_effect", "status_as_of": "2026-12-16", "product_scope": "电子烟",
            "business_stages": "retail", "relevance": "禁售一次性", "priority": "P1",
            "priority_reason": "市场暴露高，节点临近", "source_ids": ["L1"],
            "related_policy_ids": [], "discovery_status": "verified",
            "deep_research_status": "not_started", "key_dates": "2025-03-12 生效",
            "instrument_family": "disposable", "market_weight": "全国",
        }],
        "sources": [{"source_id": "L1", "title": "禁令原文", "url": "https://example.invalid/law",
                     "publisher": "ZX", "source_type": "legislation", "accessed_at": "2026-12-16",
                     "read_status": "full", "permitted_use": "citation"}]
        + [{"source_id": sid, "title": title, "url": "https://example.invalid/" + sid,
            "publisher": "ZX", "source_type": "survey", "accessed_at": "2026-12-16",
            "read_status": "full", "permitted_use": "context"} for sid, title in surveys],
        "coverage": [{
            "coverage_id": "C1", "jurisdiction": "ZX", "topic": "一次性", "product_scope": "电子烟",
            "business_stage": "retail", "status": "found", "source_ids": ["L1"],
            "query": "disposable ban", "checked_at": "2026-12-16", "gap": "", "next_action": "",
        }],
        "research_queue": [{"policy_id": "ZX-2025-DSP", "questions": ["条款"], "priority": "P1",
                            "reason": "P1"}],
        "family_scan": [{
            "family": family, "scan_scope": "ZX", "scanned_at": "2026-12-16",
            "found_jurisdictions": ["ZX"] if family == "disposable" else [],
            "candidate_jurisdictions": [], "unscanned_jurisdictions": [],
        } for family in families],
        "changes": [],
    }
    data["snapshot"]["content_hash"] = inventory.digest(data)
    return data


def test_landscape_contract_11_and_survey_quota():
    data = _inventory()
    assert inventory.validate(data, require_survey=True) == []
    thin = json.loads(json.dumps(data))
    thin["policies"][0].pop("instrument_family")
    thin["snapshot"]["content_hash"] = inventory.digest(thin)
    assert any("instrument_family" in err or "missing instrument_family" in err
               for err in inventory.validate(thin, require_survey=True))
    no_survey = json.loads(json.dumps(data))
    no_survey["sources"] = [s for s in no_survey["sources"] if s["source_type"] != "survey"]
    no_survey["snapshot"]["content_hash"] = inventory.digest(no_survey)
    assert "survey quota" in inventory.validate(no_survey, require_survey=True)


def test_cover_law_families_maps_yaml_stages_and_string_labels():
    assert clf.stages_of("retail", "ZX-2025-DSP") == [5]
    assert clf.stages_of(["制造与灌装"], "ZX-MFG") == [2]
    assert clf.stages_of(["进口"], "ZX-IMP") == [3]


def test_needs_v3_missing_held_signals_is_validation_error():
    errors = needs_v3.validate_v3(
        {"needs": [], "as_of": "2026-12-16", "v3": {"trigger_sweep": [], "n1_scan": {"n_total": 1}}},
        {"constraints": []})
    assert "missing held_signals" in errors


def test_diffusion_skips_unknown_jurisdiction():
    inp = {
        "population": {"UK": 67000000},
        "families": {
            "directory": [["UK", "2024", "2025-01-01", "open", "in_effect", "deep", "UK-1", ""],
                          ["XX", "2024", "2025-01-01", "open", "in_effect", "deep", "XX-1", ""]],
            "flavor": [], "disposable": [], "origin": [],
        },
    }
    out = PL.diffusion(inp, "2026-12-16", ["2026-12-16"])
    assert out["directory"]["coverage"]["2026-12-16"] == 100.0


def test_profiles_keep_survey_and_extra_families():
    for country in ("US", "DE", "FR", "UK"):
        assert "survey" in roles_for(country)
        assert {"disposable", "origin", "presentation", "tariff", "other"} <= families_for(country)


def _pad(row):
    row = dict(row)
    row["note"] = "检索口径与条款摘录。" + ("补足档案厚度。" * 180)
    return row


def test_policy_world_engine_stage_validator(tmp_path):
    ws = tmp_path
    (ws / "03_landscape").mkdir()
    (ws / "06_policy-world").mkdir()
    inv = _inventory()
    (ws / "03_landscape" / "inventory.json").write_text(json.dumps(inv), encoding="utf-8")
    snap = {"as_of": "2026-12-16", "policies": [{
        "policy_id": "ZX-2025-DSP", "name": "一次性禁令", "lead": "禁售",
        "states": {"法律适用": "2025-03-12"}, "clauses": [
            {"id": "1", "text": "a"}, {"id": "2", "text": "b"}, {"id": "3", "text": "c"}],
        "events": [], "forecasts": [],
    }]}
    cons = {"constraints": [{"id": "C1", "kind": "prohibit", "family": "disposable",
                             "when": {"battery_rechargeable": ["contains_non_rechargeable"]}}],
            "families": {k: [] for k in ("directory", "flavor", "disposable", "origin")},
            "population": {"ZX": 1}}
    arcs = {"archetypes": [{"id": "U1", "market_access": "notified",
                            "battery_rechargeable": "contains_non_rechargeable"}]}
    forecasts = {"format": "outlook-v3", "themes": [{"id": "T1"}]}
    families = {"families": [{"id": "F01", "members": [{"id": "ZX-2025-DSP", "stages": [5]}]}]}
    dossiers = [_pad({"policy_id": "ZX-2025-DSP", "hard_conditions": ["禁售"],
                      "key_dates": ["2025-03-12"], "penalties": "未见＋检索口径"})]
    folder = ws / "06_policy-world"
    (folder / "snapshot.json").write_text(json.dumps(snap), encoding="utf-8")
    (folder / "constraints.json").write_text(json.dumps(cons), encoding="utf-8")
    (folder / "archetypes.json").write_text(json.dumps(arcs), encoding="utf-8")
    (folder / "forecasts.json").write_text(json.dumps(forecasts), encoding="utf-8")
    (folder / "law_families.yaml").write_text(json.dumps(families), encoding="utf-8")
    (folder / "law_dossiers.json").write_text(json.dumps(dossiers), encoding="utf-8")
    assert validate_engine_stage.validate(ws) == []
    snap["policies"][0]["clauses"] = [{"id": "1", "text": "a"}]
    (folder / "snapshot.json").write_text(json.dumps(snap), encoding="utf-8")
    assert any("clauses" in err for err in validate_engine_stage.validate(ws))


def test_k0_skip_seed_does_not_recopy_us_baseline(tmp_path):
    sys.path.insert(0, str(_ROOT / "expert-group"))
    import group_entry
    scope = group_entry.scope("e-cigarette", "US", "国家电子烟政策基线与版图")
    first = group_entry.prepare(tmp_path, scope, "2026-12-21")
    assert first["status"] == "reuse"
    (tmp_path / "01_k0" / "industry_base.json").rename(tmp_path / "01_k0" / "stale.json")
    refreshed = group_entry.prepare(tmp_path, scope, "2026-12-21", skip_seed=True)
    assert refreshed["status"] == "needs_host_ai"
    assert not (tmp_path / "01_k0" / "industry_base.json").exists()


def test_host_research_json_retries_invalid_payload(monkeypatch):
    from core.flow import host
    replies = iter(["not-json", '{"ok": true}'])
    monkeypatch.setattr("core.remote.respond.research_text", lambda *a, **k: next(replies))
    assert host.host_research_json(None, "landscape", "prompt", "版图") == {"ok": True}


def test_implications_match_b3_and_cover_families():
    constraints = {"constraints": [{"id": "C1", "family": "disposable", "kind": "prohibit"}]}
    archetypes = {"archetypes": [{"id": "U1"}, {"id": "U2"}]}
    design = [{"id": "DS1", "constraints": ["C1"], "allowed": "可充电", "excluded": "一次性",
               "design_moves": ["换弹"]}]
    market = [{"id": "MS1", "archetypes": ["U1"]}, {"id": "MS2", "archetypes": ["U2"]}]
    b3 = {"as_of": "2026-12-16", "design_space": design, "market_structure": market}
    implications = {"as_of": "2026-12-16", "design_space": design, "market_structure": market,
                    "b3_carried": {"from": "b3"}}
    assert validate_implications.validate(implications, b3, constraints, archetypes) == []
    thin = dict(implications, market_structure=market[:1])
    assert any("market_structure" in err for err in
               validate_implications.validate(thin, dict(b3, market_structure=market[:1]),
                                              constraints, archetypes))
