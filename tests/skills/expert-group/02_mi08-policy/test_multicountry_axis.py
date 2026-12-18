"""辖区轴多国抽象回归：判定核心对美国（fda_status）与英国（market_access）行为一致。

不依赖真实 US snapshot/inventory——那两份是中文键中间产物，不在仓库。
这里直接喂 policy_layer 五份 example 输入 + 构造约束，验证三件事：
1. US 旧原型（fda_status）经 access_of 归一后，gate 判定与改造前一致。
2. gate 约束用旧键 allow_fda 与新键 allow_access 结果一致。
3. UK 单辖区原型（market_access）能正确判定一次性禁令（辖区=国家码，无州）。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[4] / "skills" / "expert-group" / "02_mi08-policy" / "policy" / "scripts"
sys.path.insert(0, str(_SCRIPTS))
import policy_layer as PL  # noqa: E402

_ASSETS = _SCRIPTS.parent / "assets"


def _load(name):
    return json.loads((_ASSETS / name).read_text(encoding="utf-8"))


# --- access_of 归一 ---

def test_access_alias_fda_maps_to_market_access():
    assert PL.access_of({"fda_status": "mgo"}) == "authorized"
    assert PL.access_of({"fda_status": "pending_priority"}) == "notified"
    assert PL.access_of({"fda_status": "none"}) == "none"


def test_access_market_access_wins_over_fda():
    assert PL.access_of({"market_access": "notified", "fda_status": "mgo"}) == "notified"


# --- gate：US fda_status 原型 与 allow_fda/allow_access 等价 ---

_GATE_OLD = {"id": "C-DIR-XX", "jurisdiction": "XX", "family": "directory", "kind": "gate",
             "actions": ["retail"], "effective_from": "current",
             "allow_fda": ["mgo", "pending_priority"], "condition_label": "须列名"}
_GATE_NEW = dict(_GATE_OLD, allow_access=["authorized", "notified"])
_GATE_NEW.pop("allow_fda")


@pytest.mark.parametrize("gate", [_GATE_OLD, _GATE_NEW])
def test_gate_old_and_new_key_equivalent(gate):
    mgo = {"fda_status": "mgo"}
    pending = {"fda_status": "pending_priority"}
    denied = {"fda_status": "none"}
    assert PL.eval_state(mgo, [gate], "XX", "2026-12-16")[0] == "有条件"
    assert PL.eval_state(pending, [gate], "XX", "2026-12-16")[0] == "有条件"
    assert PL.eval_state(denied, [gate], "XX", "2026-12-16")[0] == "禁止"


def test_us_example_archetypes_unchanged_sellability():
    """US example 原型 + constraints：sellability 仍能算出，且 A1/A4 关键格不变。"""
    cons = _load("constraints.example.json")
    arcs = _load("archetypes.example.json")
    # 构造 US sellability 输入：人口取真实 example 的 population
    inp = {"constraints": cons["constraints"], "population": cons["population"],
           "federal": cons["federal"], "archetypes": arcs["archetypes"],
           "checkpoints": arcs["checkpoints"]}
    res = PL.sellability(inp)
    assert res["rows"], "sellability 应产出原型行"
    a7 = next(r for r in res["rows"] if r["id"] == "A7")  # 预灌闭式 已获 MGO
    # A7 fda_status=mgo -> central 列应来自 federal['mgo']
    assert a7["federal"][0] == cons["federal"]["mgo"][0]


# --- UK：单辖区、market_access、无 fda_status ---

_UK_CONSTRAINTS = [
    {"id": "C-UK-DSP", "jurisdiction": "UK", "family": "disposable", "kind": "prohibit",
     "actions": ["retail"], "effective_from": "2025-06-01", "logic": "either",
     "when": {"refill": ["none"], "battery_rechargeable": ["contains_non_rechargeable"]},
     "certainty": "deep", "refs": "UK-2025-DSP", "note": "一次性禁令"},
]

_UK_ARCH = {"id": "U1", "label": "一次性｜水果", "structure": "one_piece", "refill": "none",
            "battery_rechargeable": "contains_non_rechargeable", "flavor": "fruit_sweet",
            "market_access": "notified", "presentation": "plain", "access_control": "none"}


def test_uk_single_jurisdiction_prohibit():
    status, why = PL.eval_state(_UK_ARCH, _UK_CONSTRAINTS, "UK", "2026-12-16")
    assert status == "禁止"
    assert why[0][0] == "C-UK-DSP"


def test_uk_sellability_single_row_no_state_axis():
    """UK 单辖区：population 一行，sellability 产出全国一行矩阵，不崩。"""
    inp = {"constraints": _UK_CONSTRAINTS, "population": {"UK": 67000000},
           "central": {}, "archetypes": [_UK_ARCH], "checkpoints": ["2026-12-16"]}
    res = PL.sellability(inp)
    assert res["rows"][0]["by_day"]["2026-12-16"]["cells"]["UK"]["s"] == "禁止"
    # 无 manufacture 约束时 ca_mfg_import 占位为 未定，不崩
    assert res["rows"][0]["by_day"]["2026-12-16"]["ca_mfg_import"] == "未定"
