"""统计数字须能按原文写法回查到 value。"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "country-report"))
from core.flow.evidence import check_stat_numbers  # noqa: E402


def _row(value, quote, fact_id="F1"):
    return {"fact_id": fact_id, "kind": "stat", "value": value, "quote": quote}


@pytest.mark.parametrize("value,quote", [
    (227700, "increased by 227,700 (0.3%)"),
    (69500000, "reaching an estimated 69.5 million people"),
    (370000, "an estimated 370k"),
    (62.0, "A majority of adults (62%)"),
    (37.3, "OveraII, 37 · 3 ％ of participants"),
    (0.248, "interaction p = · 248 ）"),
    (0.23, "interaction p = · 230 ）"),
    (2 / 3, "kills two thirds of long-term users"),
    (66.6667, "smoking kills two thirds of its users"),
    (0.25, "1 in 4 young people aged 11 to 15"),
    (0.25, "In 2023, 1 in 4 young people aged 11 to 15 had tried vaping"),
    (37.3, "Vape shop 37 ， 3 ％"),
    ([30, 35], "30-35% of vape sales are online"),
    (0.4, "Never-smokers: 1.5% vape (400,000)"),
    (-4.4, "fell by 4.4% and by 7.8% in volume"),
    (1, "experience a fire a day in their vehicles"),
    (30, "supermarkets/convenience stores (three ;n. 10 ）"),
])
def test_stat_numbers_accept_recoverable_quote(value, quote):
    check_stat_numbers([_row(value, quote)])


def test_stat_numbers_reject_absent_value():
    with pytest.raises(ValueError, match="统计数字未在原句中出现"):
        check_stat_numbers([_row(12345, "Sample stores 10")])
