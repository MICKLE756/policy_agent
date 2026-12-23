"""default_as_of 口径测试（method.md 6.1，problems.md P19）。

锁三件事：档案不写 → 取运行日；显式写过去/今天 → 照用；
写未来日期 → 直接报错（名义截点不得晚于数据实际截点）。
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "country-report"))

from core.local import sources  # noqa: E402

_TODAY = dt.date.today().isoformat()


def test_missing_falls_back_to_today(monkeypatch):
    monkeypatch.setattr(sources, "profile_value", lambda country, key: None)
    assert sources.default_as_of("ZX") == _TODAY


def test_explicit_past_date_passes(monkeypatch):
    monkeypatch.setattr(sources, "profile_value", lambda country, key: "2000-01-01")
    assert sources.default_as_of("ZX") == "2000-01-01"


def test_future_date_hard_fails(monkeypatch):
    future = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    monkeypatch.setattr(sources, "profile_value", lambda country, key: future)
    with pytest.raises(SystemExit, match="未来日期"):
        sources.default_as_of("ZX")


def test_bad_format_hard_fails(monkeypatch):
    monkeypatch.setattr(sources, "profile_value", lambda country, key: "2026/12/16")
    with pytest.raises(SystemExit, match="ISO 日期"):
        sources.default_as_of("ZX")


def test_uk_profile_uses_run_day():
    assert sources.profile_value("UK", "default_as_of") is None
    assert sources.default_as_of("UK") == _TODAY
