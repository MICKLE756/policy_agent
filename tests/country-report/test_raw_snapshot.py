"""当前快照口径测试（method.md 5.2）。

锁四件事：读取该国当前快照；底账截止日晚于报告截止日硬停；
无可用快照硬停；下载写入国家目录而不是日期目录。
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "country-report"))

from core import config  # noqa: E402
from core.local import acquire, sources  # noqa: E402


def _snapshot(base: Path, sid: str = "S1", as_of: str | None = None) -> Path:
    d = base / sid
    d.mkdir(parents=True)
    (d / "extracted.txt").write_text("body", encoding="utf-8")
    (d / "manifest.json").write_text(json.dumps({"url": f"https://example.com/{sid}"}), encoding="utf-8")
    if as_of:
        (base / "ledger_sources.json").write_text(
            json.dumps({"country": "ZX", "as_of": as_of, "sources": []}), encoding="utf-8")
    return base


def test_resolve_uses_country_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RAW_ROOT", tmp_path)
    root = _snapshot(tmp_path / "ZX", as_of="2026-12-17")
    assert sources.resolve_snapshot("ZX", "2026-12-17") == root


def test_later_ledger_hard_stop(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RAW_ROOT", tmp_path)
    _snapshot(tmp_path / "ZX", as_of="2026-12-31")
    with pytest.raises(SystemExit, match="晚于报告截止日"):
        sources.resolve_snapshot("ZX", "2026-12-17")


def test_no_snapshot_hard_stop(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RAW_ROOT", tmp_path)
    (tmp_path / "ZX" / "2026-12-21").mkdir(parents=True)
    with pytest.raises(SystemExit, match="旧日期目录"):
        sources.resolve_snapshot("ZX", "2026-12-17")


def test_reuse_historical_snapshot_skips_today(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RAW_ROOT", tmp_path)
    kept = _snapshot(tmp_path / "ZX", as_of="2000-01-01")
    assert sources.reuse_historical_snapshot("ZX", "2000-01-01") == kept


def test_reuse_historical_snapshot_requires_existing(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RAW_ROOT", tmp_path)
    with pytest.raises(SystemExit, match="没有可用的当前下载快照"):
        sources.reuse_historical_snapshot("ZX", "2000-01-01")


def test_run_day_cutoff_still_downloads(monkeypatch):
    monkeypatch.setattr(config, "RAW_ROOT", Path("missing-raw"))
    assert sources.reuse_historical_snapshot("ZX", dt.date.today().isoformat()) is None


def test_discover_uses_current_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RAW_ROOT", tmp_path)
    _snapshot(tmp_path / "ZX")
    plan = sources.discover("ZX", "2026-12-17")
    assert plan["snapshot"] == "ZX"
    assert plan["stats"]["unique"] == 1


def test_download_writes_country_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RAW_ROOT", tmp_path)
    monkeypatch.setattr(acquire, "intake_dir", lambda country: tmp_path / "ws")
    listing = {"sources": [{"source_id": "S1", "url": "https://example.com/S1", "role": "statute"}],
               "not_searched": []}
    monkeypatch.setattr(acquire, "load_addresses", lambda country: listing)
    monkeypatch.setattr(acquire, "http_get", lambda url: None)
    with pytest.raises(SystemExit, match="没有可用原文"):
        acquire.download_sources("ZX", "2026-12-17")
    assert (tmp_path / "ZX").is_dir()
    assert not (tmp_path / "ZX" / dt.date.today().isoformat()).exists()
    led = json.loads((tmp_path / "ws" / "ledger_sources.json").read_text(encoding="utf-8"))
    assert led["as_of"] == "2026-12-17"


def test_snapshot_ledger_has_priority_over_workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "RAW_ROOT", tmp_path)
    monkeypatch.setattr(sources, "intake_dir", lambda country: tmp_path)
    root = tmp_path / "ZX"
    root.mkdir(parents=True)
    old = {"country": "ZX", "as_of": "2025-01-01", "sources": [{"source_id": "archived"}]}
    (root / "ledger_sources.json").write_text(json.dumps(old), encoding="utf8")
    (tmp_path / "ledger_sources.json").write_text("{}", encoding="utf8")
    ledger = sources.ledger_for("ZX", {"snapshot": "ZX", "as_of": "2025-01-02"})
    assert ledger["sources"] == old["sources"]
    assert ledger["download_as_of"] == "2025-01-01" and ledger["as_of"] == "2025-01-02"
