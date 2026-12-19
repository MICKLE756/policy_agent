"""快照解析口径测试（method.md 5.2 方案 A，2026-12-17）。

锁四件事：精确同名优先；无同名取 ≤ as_of 最新快照；
未来快照与非日期目录不参与；无可用快照硬停。
下载目录名＝运行日（不再按 as_of 建目录）一并锁。
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "country-report"))

from core.local import acquire, sources  # noqa: E402


def _snapshot(base: Path, name: str, sid: str = "S1") -> Path:
    d = base / name / sid
    d.mkdir(parents=True)
    (d / "extracted.txt").write_text("body", encoding="utf-8")
    (d / "manifest.json").write_text(json.dumps({"url": f"https://example.com/{sid}"}), encoding="utf-8")
    return base / name


def test_exact_name_wins(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "RAW_ROOT", tmp_path)
    _snapshot(tmp_path / "ZX", "2026-12-10")
    exact = _snapshot(tmp_path / "ZX", "2026-12-17")
    assert sources.resolve_snapshot("ZX", "2026-12-17") == exact


def test_latest_not_after_as_of(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "RAW_ROOT", tmp_path)
    _snapshot(tmp_path / "ZX", "2026-12-10")
    newer = _snapshot(tmp_path / "ZX", "2026-12-16")
    _snapshot(tmp_path / "ZX", "2026-12-31")  # 未来快照不参与
    (tmp_path / "ZX" / "_archive").mkdir()    # 非日期目录不参与
    assert sources.resolve_snapshot("ZX", "2026-12-17") == newer


def test_no_snapshot_hard_stop(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "RAW_ROOT", tmp_path)
    _snapshot(tmp_path / "ZX", "2026-12-31")  # 只有未来快照
    with pytest.raises(SystemExit, match="下载快照"):
        sources.resolve_snapshot("ZX", "2026-12-17")


def test_discover_uses_resolved_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "RAW_ROOT", tmp_path)
    _snapshot(tmp_path / "ZX", "2026-12-16")
    plan = sources.discover("ZX", "2026-12-17")  # 无同名目录也能发现
    assert plan["snapshot"] == "2026-12-16"
    assert plan["stats"]["unique"] == 1


def test_download_writes_today_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(acquire, "RAW_ROOT", tmp_path)
    monkeypatch.setattr(acquire, "intake_dir", lambda country: tmp_path / "ws")
    listing = {"sources": [{"source_id": "S1", "url": "https://example.com/S1", "role": "statute"}],
               "not_searched": []}
    monkeypatch.setattr(acquire, "load_addresses", lambda country: listing)
    monkeypatch.setattr(acquire, "http_get", lambda url: None)  # 不真下载，只验目录名
    with pytest.raises(SystemExit, match="没有可用原文"):  # 全缺口按设计硬停
        acquire.download_sources("ZX", "2026-12-17")
    today = dt.date.today().isoformat()
    assert (tmp_path / "ZX" / today).is_dir()
    assert not (tmp_path / "ZX" / "2026-12-17").exists() or today == "2026-12-17"
    led = json.loads((tmp_path / "ws" / "ledger_sources.json").read_text(encoding="utf-8"))
    assert led["as_of"] == "2026-12-17"  # 截点进底账，不进目录名


def test_snapshot_ledger_has_priority_over_workspace(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, "RAW_ROOT", tmp_path)
    monkeypatch.setattr(sources, "intake_dir", lambda country: tmp_path)
    root = tmp_path / "ZX" / "2025-01-01"
    root.mkdir(parents=True)
    old = {"country": "ZX", "as_of": root.name, "sources": [{"source_id": "archived"}]}
    (root / "ledger_sources.json").write_text(json.dumps(old), encoding="utf8")
    (tmp_path / "ledger_sources.json").write_text("{}", encoding="utf8")
    ledger = sources.ledger_for("ZX", {"snapshot": root.name, "as_of": "2025-01-02"})
    assert ledger["sources"] == old["sources"]
    assert ledger["download_as_of"] == root.name and ledger["as_of"] == "2025-01-02"
