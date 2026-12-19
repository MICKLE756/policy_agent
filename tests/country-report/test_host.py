"""主持层 host.py 契约测试（method.md 1.1）。

不联网：run_stage 的真实模型调用不在此测（ZX 分步验收走 drivers）。
这里锁五件事：阶段注册表完整、host_json 解析、版图英中键适配、
run_engine 缺输入硬停、ZX 最小输入集真跑 engine.py 全链。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "country-report"))

from core.flow import host  # noqa: E402

_EXPERT_GROUP = _ROOT / "skills" / "expert-group"


# --- 阶段注册表完整性：技能包、references、校验脚本都真实存在 ---

def test_stages_registry_integrity():
    for stage, spec in host.STAGES.items():
        skill_dir = _EXPERT_GROUP / spec["skill"]
        assert (skill_dir / "SKILL.md").is_file(), f"{stage}: 缺 SKILL.md"
        for ref in spec.get("refs", []):
            assert (skill_dir / ref).is_file(), f"{stage}: 缺 {ref}"
        for pkg, ref in spec.get("extra_refs", []):
            assert (_EXPERT_GROUP / pkg / ref).is_file(), f"{stage}: 缺 {pkg}/{ref}"
        for key in ("post", "validators"):
            for pkg, script, _argv in spec.get(key, []):
                assert (_EXPERT_GROUP / pkg / script).is_file(), f"{stage}: 缺 {key} 脚本 {script}"
        assert spec["state"] in spec["outputs"].values(), f"{stage}: state 不在 outputs 里"
        assert spec["expert"] in ("A1", "MI08"), f"{stage}: expert 非法"
        for name in spec["inputs"]:
            if name.endswith("core_brief.json"):
                assert name == "01_k0/core_brief.json", (
                    f"{stage}: K0 提要在 01_k0/，不在工作区根（P29）")


def test_read_inputs_finds_k0_brief(tmp_path):
    """阶段输入按 01_k0/core_brief.json 读取，缺位时才写缺口（P29）。"""
    folder = tmp_path / "01_k0"
    folder.mkdir()
    (folder / "core_brief.json").write_text('{"schema":"industry-core-brief/1.1"}', encoding="utf-8")
    text = host._read_inputs(tmp_path, ["01_k0/core_brief.json"])
    assert "industry-core-brief" in text
    assert "缺位" not in text
    missing = host._read_inputs(tmp_path, ["core_brief.json"])
    assert "缺位" in missing


def test_stages_outputs_cover_engine_inputs():
    """步6/7 产物（阶段目录限定路径）合起来必须覆盖引擎六份输入与 law_families（method.md 1.3/3.1）。"""
    produced = {f"{host.STAGES[s]['dir']}/{name}"
                for s in ("policy-world", "product-implications")
                for name in host.STAGES[s]["outputs"].values()}
    for name in host._ENGINE_INPUTS:
        assert name in produced, f"引擎输入 {name} 没有阶段产出"
    assert "06_policy-world/law_families.yaml" in produced


# --- host_json：信封解析 ---

def test_host_json_parses_fenced_and_bare():
    assert host.host_json('前言 ```json\n{"a": 1}\n``` 后语', "t") == {"a": 1}
    assert host.host_json('  {"b": [1, 2]}  ', "t") == {"b": [1, 2]}


def test_host_json_rejects_garbage():
    with pytest.raises(SystemExit):
        host.host_json("这不是 JSON", "t")
    with pytest.raises(SystemExit):
        host.host_json('[1, 2, 3]', "t")


# --- inventory_zh：版图英键 → 引擎中键 ---

def test_inventory_zh_mapping():
    inv = {
        "policies": [{"policy_id": "ZX-2025-DSP", "name": "一次性禁令",
                      "instrument_type": "legislation", "jurisdiction": "ZX",
                      "status": "in_effect", "policy_family_id": "disposable",
                      "business_stages": "retail", "key_dates": "date：2025-03-12 event：生效"}],
        "sources": [],
        "coverage": [{"status": "found", "business_stage": "retail", "topic": "一次性",
                      "jurisdiction": "ZX"}],
    }
    zh = host.inventory_zh(inv)
    row = zh["政策目录"][0]
    assert row["政策ID"] == "ZX-2025-DSP" and row["名称"] == "一次性禁令"
    assert row["辖区"] == "ZX" and row["当前状态"] == "in_effect"
    assert "date：2025-03-12" in row["关键日期"]
    cell = zh["覆盖与缺口"][0]
    assert cell["状态"] == "found" and cell["业务环节"] == "retail" and cell["主题"] == "一次性"


def test_inventory_zh_key_dates_list():
    """版图 key_dates 给结构化列表时，压成引擎日历可提的 date/event 片段。"""
    inv = {"policies": [{"policy_id": "ZX-ZXPGA-2026-18", "name": "烟控大法",
                         "key_dates": [{"date": "2026-04-29", "type": "御准"},
                                       {"date": "2027-01-01", "type": "一次性禁售"}, "旧文本"]}],
           "sources": [], "coverage": []}
    text = host.inventory_zh(inv)["政策目录"][0]["关键日期"]
    assert isinstance(text, str)
    assert "date：2026-04-29 event：御准" in text and "date：2027-01-01 event：一次性禁售" in text
    assert "旧文本" in text


# --- run_engine：缺输入硬停（method.md 1.3） ---

def test_run_engine_missing_snapshot_hard_stop(tmp_path, monkeypatch):
    monkeypatch.setattr(host, "workspace_for", lambda country: tmp_path)
    with pytest.raises(SystemExit, match="snapshot"):
        host.run_engine("ZX", "2026-12-16")


def test_run_engine_missing_engine_inputs_hard_stop(tmp_path, monkeypatch):
    snap_dir = tmp_path / "06_policy-world"
    snap_dir.mkdir()
    (snap_dir / "snapshot.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(host, "workspace_for", lambda country: tmp_path)
    with pytest.raises(SystemExit, match="constraints"):
        host.run_engine("ZX", "2026-12-16")


# --- ZX 最小输入集：真跑 engine.py 全链 ---

_AS_OF = "2026-12-16"

_SNAPSHOT = {
    "source_report": "ZX 逐法研究（测试快照）", "as_of": _AS_OF,
    "policies": [{
        "policy_id": "ZX-2025-DSP", "name": "虚构国一次性电子烟禁售令",
        "lead": "2025-03-12 起禁售一次性电子烟",
        "states": {"法律适用": "2025-03-12 起适用于虚构国全国", "实施准备": "已执行",
                   "司法限制": "无", "过渡/例外": ""},
        "clauses": [{"id": "CL1", "text": "禁售一次性电子烟", "locator": "reg 2"}],
        "events": [{"date": "2025-03-12", "title": "禁售令生效"}],
        "forecasts": [{"judgment": "执行趋严", "window": "短期"}],
    }],
}

_CONSTRAINTS = {
    "as_of": _AS_OF, "scope": {"country": "ZX"},
    "constraints": [{
        "id": "C-ZX-DSP", "jurisdiction": "ZX", "family": "disposable", "kind": "prohibit",
        "actions": ["retail"], "effective_from": "2025-03-12", "logic": "either",
        "when": {"refill": ["none"], "battery_rechargeable": ["contains_non_rechargeable"]},
        "certainty": "deep", "refs": "ZX-2025-DSP", "note": "一次性禁令"}],
    "families": {"directory": [], "flavor": [],
                 "disposable": [["ZX", "2024", "2025-03-12", "either", "none", "deep", "ZX-2025-DSP"]],
                 "origin": []},
    "population": {"ZX": 68000000}, "names": {"ZX": "虚构国"},
    "central": {"notified": ["可售", "已通告"], "none": ["禁止", "未通告"]},
}

_ARCHETYPES = {
    "scope": {"country": "ZX"}, "checkpoints": [_AS_OF],
    "archetypes": [
        {"id": "U1", "label": "一次性｜水果", "structure": "one_piece", "refill": "none",
         "battery_rechargeable": "contains_non_rechargeable", "flavor": "fruit_sweet",
         "market_access": "notified", "presentation": "plain", "access_control": "none"},
        {"id": "U2", "label": "可充电换弹｜烟草", "structure": "host_powered_pod",
         "refill": "replaceable_container_sold_separately", "battery_rechargeable": "all_rechargeable",
         "flavor": "tobacco", "market_access": "notified", "presentation": "plain",
         "access_control": "none"},
    ],
}

_FORECASTS = {
    "as_of": _AS_OF, "format": "outlook-v3",
    "themes": [{
        "id": "TH1", "title": "一次性禁令执行趋严", "direction": "执法加码",
        "basis": ["ZX-2025-DSP"], "business": "一次性渠道收缩，换弹与开放式受益",
        "windows": [
            {"window": "短期 2026-12-16—2027-12-15", "judgment": "零售端执法抽查加密",
             "likelihood": {"执法加密": "中高"}, "earliest": "2027 年上半年",
             "conditions": "地方贸易标准局经费延续", "reverse": "经费削减执法放缓",
             "falsifier": "2027-06-30 前无新增执法通报则下调", "check_by": "2027-06-30"},
            {"window": "中长期 2027-12-16—2029-12-15", "judgment": "可能扩展到口味限制",
             "likelihood": {"口味限制立法": "中"}, "earliest": "2028 年",
             "conditions": "烟草与电子烟法案通过", "reverse": "法案搁置",
             "falsifier": "2028-12-31 前法案未进二读则下调", "check_by": "2028-12-31"},
        ],
    }],
}

_DESIGN_SPACE = [{
    "id": "DS1", "title": "留在虚构国市场的结构条件", "jurisdictions": ["ZX"],
    "constraints": ["C-ZX-DSP"], "allowed": "可换容器且全部电池可充电",
    "excluded": "一次性整机", "open": "无", "design_moves": ["转向可充电换弹"],
}]
_MARKET_STRUCTURE = [{
    "id": "MS1", "title": "一次性收缩", "archetypes": ["U1"],
    "structure": "一体整机", "read": "一次性禁售后可售人口归零",
}]

_IMPLICATIONS = {"as_of": _AS_OF, "design_space": _DESIGN_SPACE,
                 "market_structure": _MARKET_STRUCTURE,
                 "b3_carried": {"from": "本轮 b3_run", "note": "同步产出"}}

_RESEARCH = {"as_of": _AS_OF,
             "sources": {"R01": {"title": "示例机构 指引", "url": "https://example.invalid/",
                                  "level": "L3a", "accessed": _AS_OF}},
             "new_items": []}

_B3_RUN = {
    "schema_version": "policy-product-needs/2.2", "run_id": "ZX-B3-TEST", "as_of": _AS_OF,
    "scope": {"coverage_boundary": "虚构国电子烟政策与产品", "stop_at": "需求层，不做方案",
              "future_horizon": "2027-12-16"},
    "executed_nodes": ["B3a", "N0"], "policy_snapshot": "constraints.json 本轮",
    "plan_ref": "host 步7", "public_goals": ["减烟害"], "coverage": {"note": "单一政策"},
    "model_uses": [],
    "validation": {"policy_attribution_review": [], "specificity_review": [],
                   "completed": ["结构校验"], "gaps": []},
    "input_policy_ids": ["ZX-2025-DSP"],
    "policy_coverage": [{
        "policy_id": "ZX-2025-DSP", "title": "一次性电子烟禁售令", "status": "in_effect",
        "change": "2025-03-12 起禁售", "disposition": "baseline_only", "baseline_ids": ["BR1"],
        "reason": "合规基本要求，未形成政策增量核心需求", "source_ids": ["S1"]}],
    "baseline_requirements": [{
        "id": "BR1", "policy_ids": ["ZX-2025-DSP"], "requirement": "不得销售一次性电子烟",
        "product_object": "整机", "why_not_core": "合规底线而非增量需求", "source_ids": ["S1"]}],
    "exclusions": [], "future_scenarios": [], "needs": [], "held_signals": [],
    "sources": [{"id": "S1", "title": "示例机构 一次性禁令指引", "type": "official",
                 "url_or_locator": "https://example.invalid/", "read_scope": "全文",
                 "as_of": _AS_OF, "limits": "测试合成"}],
    "design_space": _DESIGN_SPACE, "market_structure": _MARKET_STRUCTURE, "ranking": [],
    "v3": {"trigger_sweep": [{"family": "disposable", "constraints": ["C-ZX-DSP"],
                              "result": "baseline_only：合规基本要求"}],
           "contradictions": [], "n1_scan": {"n_total": 1, "note": "合成测试样本"}},
}

_INVENTORY = {
    "policies": [{"policy_id": "ZX-2025-DSP", "name": "一次性电子烟禁售令",
                  "instrument_type": "legislation", "jurisdiction": "ZX",
                  "status": "in_effect", "policy_family_id": "disposable",
                  "business_stages": "retail", "key_dates": "date：2025-03-12 event：禁售生效"}],
    "sources": [],
    "coverage": [{"status": "found", "business_stage": "retail", "topic": "一次性"}],
}

_LAW_FAMILIES = {
    "stages": {"1": "准入", "2": "制造与灌装", "3": "进口", "4": "批发与分销",
               "5": "零售、线上与邮寄", "6": "产品设计与营销", "7": "消费者与年龄",
               "8": "执法、税与废弃"},
    "families": [{"id": "F01", "name": "一次性禁令", "summary": "禁售一次性电子烟",
                  "constraint_families": ["disposable"],
                  "members": [{"id": "ZX-2025-DSP", "stages": [5, 8], "phase": "执行中"}]}],
}


def _seed_workspace(ws: Path) -> None:
    """按 method.md 3.1 阶段目录播种最小工作区。"""
    files = {
        "06_policy-world/snapshot.json": _SNAPSHOT,
        "06_policy-world/constraints.json": _CONSTRAINTS,
        "06_policy-world/archetypes.json": _ARCHETYPES,
        "06_policy-world/forecasts.json": _FORECASTS,
        "06_policy-world/law_families.yaml": _LAW_FAMILIES,
        "07_implications/implications.json": _IMPLICATIONS,
        "07_implications/research.json": _RESEARCH,
        "07_implications/b3_run.json": _B3_RUN,
        "03_landscape/inventory.json": _INVENTORY,
    }
    for name, payload in files.items():
        path = ws / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_run_engine_synthetic_workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(host, "workspace_for", lambda country: tmp_path)
    _seed_workspace(tmp_path)
    run_json = host.run_engine("ZX", _AS_OF)
    assert run_json.is_file()
    run = json.loads(run_json.read_text(encoding="utf-8"))
    bad = [q for q in run["qa"] if not q["ok"]]
    assert not bad, f"引擎 QA 有失败项：{[q['id'] for q in bad]}"
    cell = run["sellability"]["rows"][0]["by_day"][_AS_OF]["cells"]["ZX"]
    assert cell["s"] == "禁止"
    assert not (run_json.parent / "report.html").exists()
    assert not (run_json.parent / "report_gap.md").exists()
    # law_families 按国供给生效：法规族是 ZX 的 F01 而非美国默认
    assert run["law"]["families"][0]["id"] == "F01"
    assert run["law"]["families"][0]["members"][0]["jurisdiction"] == "ZX"


# --- P22：步8 QA 拦截 → EngineQaFailed → 全链 repair 回送一次 ---

def test_run_engine_engine_failure_raises_qa_failed(tmp_path, monkeypatch):
    """engine.py 非零退出 → EngineQaFailed（明细供 repair 回送）；缺输入硬停仍是 SystemExit。"""
    monkeypatch.setattr(host, "workspace_for", lambda country: tmp_path)
    _seed_workspace(tmp_path)
    def boom(argv, label):
        raise SystemExit("engine.py 失败（退出码 1）：\n  FAIL Q-CONS 约束过薄")
    monkeypatch.setattr(host, "_run_script", boom)
    with pytest.raises(host.EngineQaFailed, match="Q-CONS"):
        host.run_engine("ZX", _AS_OF)


def test_run_engine_with_repair_retries_once(tmp_path, monkeypatch):
    """QA 拦截→以明细 repair 重跑步6、步7 随动→再进引擎成功（method.md 1.3 ①）。"""
    import run as full_chain
    engines, stages = [], []

    def fake_engine(country, as_of):
        engines.append(1)
        if len(engines) == 1:
            raise host.EngineQaFailed("FAIL Q-CONS 约束过薄")
        return tmp_path / "run.json"

    def fake_stage(country, stage, as_of, api, repair=None):
        stages.append((stage, repair))

    monkeypatch.setattr(full_chain, "run_engine", fake_engine)
    monkeypatch.setattr(full_chain, "run_stage", fake_stage)
    out = full_chain.run_engine_with_repair("ZX", _AS_OF, api=None)
    assert out == tmp_path / "run.json"
    assert len(engines) == 2
    assert stages == [("policy-world", "FAIL Q-CONS 约束过薄"),
                      ("product-implications", None)]


def test_run_engine_with_repair_second_failure_propagates(tmp_path, monkeypatch):
    """repair 后再拦截不再循环，EngineQaFailed 上抛硬停。"""
    import run as full_chain

    def fake_engine(country, as_of):
        raise host.EngineQaFailed("FAIL again")

    monkeypatch.setattr(full_chain, "run_engine", fake_engine)
    monkeypatch.setattr(full_chain, "run_stage", lambda *a, **k: None)
    with pytest.raises(host.EngineQaFailed, match="FAIL again"):
        full_chain.run_engine_with_repair("ZX", _AS_OF, api=None)


def test_engine_cannot_reuse_old_result(tmp_path, monkeypatch):
    monkeypatch.setattr(host, "workspace_for", lambda country: tmp_path)
    _seed_workspace(tmp_path)
    run = tmp_path / "08_engine/mi08_run"
    run.mkdir(parents=True)
    (run / "run.json").write_text("{}", encoding="utf8")
    monkeypatch.setattr(host, "_run_script", lambda *args: None)
    with pytest.raises(host.EngineQaFailed, match="run.json"):
        host.run_engine("ZX", _AS_OF)
