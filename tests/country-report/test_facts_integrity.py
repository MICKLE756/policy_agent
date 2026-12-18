"""facts 合并对账（core.flow.pipeline.facts_integrity_note，method.md 5.4）本机单测，不调 API。

锁四件事：全一致放行、缺条点名 fact_id 并给原样补回口径、多条点名删除、
批次/合并件缺席时不查、合并件损坏时给重出口径。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "country-report"))

from core.flow.pipeline import facts_integrity_note  # noqa: E402


def _facts(ids: list[str]) -> str:
    return json.dumps({"Facts": [
        {"fact_id": i, "source_id": "S1", "locator": "L1", "quote": "q"} for i in ids
    ]}, ensure_ascii=False)


def _setup(tmp_path: Path, batches: dict[str, list[str]], merged: list[str] | None):
    facts_dir = tmp_path / "04_intake"
    facts_dir.mkdir(parents=True, exist_ok=True)
    for name, ids in batches.items():
        (facts_dir / name).write_text(_facts(ids), encoding="utf-8")
    merged_path = tmp_path / "facts.json"
    if merged is not None:
        merged_path.write_text(_facts(merged), encoding="utf-8")
    return facts_dir, merged_path


def test_all_present_returns_empty(tmp_path):
    facts_dir, merged = _setup(
        tmp_path, {"facts.01.json": ["F1", "F2"], "facts.02.json": ["F3"]}, ["F3", "F1", "F2"])
    assert facts_integrity_note(facts_dir, merged) == ""


def test_missing_fact_ids_listed(tmp_path):
    facts_dir, merged = _setup(
        tmp_path, {"facts.01.json": ["F1", "F2"], "facts.02.json": ["F3"]}, ["F1", "F2"])
    note = facts_integrity_note(facts_dir, merged)
    assert "缺 1 条" in note and "F3" in note and "原样补回" in note


def test_extra_fact_ids_listed(tmp_path):
    facts_dir, merged = _setup(tmp_path, {"facts.01.json": ["F1"]}, ["F1", "F9"])
    note = facts_integrity_note(facts_dir, merged)
    assert "多出" in note and "F9" in note


def test_absent_inputs_skip(tmp_path):
    facts_dir, merged = _setup(tmp_path, {}, None)
    assert facts_integrity_note(facts_dir, merged) == ""
    facts_dir, merged = _setup(tmp_path, {"facts.01.json": ["F1"]}, None)
    assert facts_integrity_note(facts_dir, merged) == ""


def test_unparsable_merged(tmp_path):
    facts_dir, merged = _setup(tmp_path, {"facts.01.json": ["F1"]}, None)
    merged.write_text("not json", encoding="utf-8")
    assert "无法解析" in facts_integrity_note(facts_dir, merged)
