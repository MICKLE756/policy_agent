"""分章试点：按底账角色抽事实，片段只验收算式能从 quote 算出。不调 API。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "country-report"))

from core.flow.pipeline import (  # noqa: E402
    check_chapter_fragment, facts_for_sources, load_chapter_brief, sources_for_brief,
)


def test_facts_for_sources_keeps_named_ids(tmp_path):
    path = tmp_path / "facts.01.json"
    path.write_text(json.dumps({"Facts": [
        {"fact_id": "F1", "source_id": "Q1", "locator": "L1", "quote": "a", "kind": "含义"},
        {"fact_id": "F2", "source_id": "NTS", "locator": "L2", "quote": "b"},
    ]}, ensure_ascii=False), encoding="utf-8")
    got = facts_for_sources([path], {"Q1"})
    assert [item["fact_id"] for item in got] == ["F1"]
    assert "kind" not in got[0]


def test_briefs_select_by_role_not_uk_ids():
    meta, body = load_chapter_brief("baseline")
    assert meta["id"] == "industry-baseline"
    assert meta["roles"] == ["survey"]
    assert "F0871" not in body
    assert "27%" not in body
    duty, duty_body = load_chapter_brief("duty")
    assert duty["roles"] == ["statute", "guidance"]
    assert duty["families"] == ["tax"]
    assert "0.22" not in duty_body
    execution, _ = load_chapter_brief("execution")
    assert execution["roles"] == ["enforcement"]
    examples = (_ROOT / "country-report/uk-worked-examples.md").read_text(encoding="utf-8")
    assert "不进入成稿提示" in examples
    assert "54.3%" in examples


def test_sources_for_brief_uses_role_and_rescues_untagged_statute():
    rows = [
        {"source_id": "SV", "role": "survey", "family": "federal"},
        {"source_id": "LAW", "role": "statute", "family": "tax"},
        {"source_id": "FINX", "role": "statute", "family": "other"},
        {"source_id": "COP", "role": "enforcement", "family": "other"},
        {"source_id": "NEWS", "role": "regulator", "family": "tax"},
    ]
    facts = [
        {"source_id": "FINX", "quote": "The duty is charged at a rate of £2.20 per 10 millilitres."},
        {"source_id": "NEWS", "quote": "duty £2.20 per 10 ml"},
    ]
    base, _ = load_chapter_brief("baseline")
    duty, _ = load_chapter_brief("duty")
    execution, _ = load_chapter_brief("execution")
    assert sources_for_brief(rows, facts, base) == {"SV"}
    assert sources_for_brief(rows, facts, duty) == {"LAW", "FINX"}
    assert sources_for_brief(rows, facts, execution) == {"COP"}


def test_uk_ledger_picks_survey_tax_and_enforcement():
    ledger_path = _ROOT / "datas/workspaces/uk/04_intake/ledger_sources.json"
    rows = json.loads(ledger_path.read_text(encoding="utf-8"))["sources"]
    facts = [{"source_id": "FIN", "quote": "The duty is charged at a rate of £2.20 per 10 millilitres."}]
    base, _ = load_chapter_brief("baseline")
    duty, _ = load_chapter_brief("duty")
    execution, _ = load_chapter_brief("execution")
    assert {"Q1", "ASHBAN"} <= sources_for_brief(rows, facts, base)
    picked = sources_for_brief(rows, facts, duty)
    assert "VPDPREP" in picked
    assert "FIN" in picked
    assert sources_for_brief(rows, facts, execution) == {"NTS"}


def test_fragment_checks_accept_local_arithmetic():
    refill = [{"quote": "18% rarely refill and 40% refill more than 10 times. Denominator is people who dispose."}]
    base = (
        '<section id="industry-baseline"><div class="grid-2">'
        '<div class="chart-box"><div class="chart-title">图 B2｜18% 很少复充，40% 超过 10 次</div></div>'
        '<div class="chart-box"></div></div>'
        '<p>分母是丢弃电子烟的人。18% 与 40%。</p></section>'
    )
    assert check_chapter_fragment("industry-baseline", base, refill) == []
    copied = base.replace("18%", "27%").replace("40%", "47%")
    assert check_chapter_fragment("industry-baseline", copied, refill)

    duty_facts = [{"quote": "The duty is £2.20 per 10 millilitres. A 2ml pod is 44 pence."}]
    duty = (
        '<section id="duty"><div class="chart-box">'
        '<div class="chart-title">图 D1｜2ml 为 44，每毫升 £0.22，10ml 为 £2.20</div></div>'
        '<p>每毫升 = 2.20 ÷ 10。</p></section>'
    )
    assert check_chapter_fragment("duty", duty, duty_facts) == []
    taxed = duty.replace("£0.22", "£0.264")
    assert check_chapter_fragment("duty", taxed, duty_facts)

    seized = [{"quote": "inland 1038712 ports 1234023"}]
    exe = (
        '<section id="execution"><div class="chart-box">'
        '<div class="chart-title">图 E1｜口岸占 54.3%</div></div>'
        '<p>占比 = 1234023 ÷（1038712 + 1234023）。</p></section>'
    )
    assert check_chapter_fragment("execution", exe, seized) == []
    assert check_chapter_fragment("execution", exe, [{"quote": "no split"}])

    gap = '<section id="duty"><p>缺口：本批没有税率原文。</p></section>'
    assert check_chapter_fragment("duty", gap, []) == []
    invented = '<section id="duty"><p>缺口，但口岸占 54.3%。</p></section>'
    assert check_chapter_fragment("duty", invented, [])
