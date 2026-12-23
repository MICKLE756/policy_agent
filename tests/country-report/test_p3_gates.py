"""P3：分块重叠、引擎 needs、辖区回退、共享工具可导入。"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "country-report"))
sys.path.insert(0, str(_ROOT / "skills" / "expert-group" / "02_mi08-policy" / "policy" / "scripts"))
sys.path.insert(0, str(_ROOT / "expert-group" / "shared" / "tools"))

from core.flow.evidence import numbered  # noqa: E402
import law_layer  # noqa: E402


def test_numbered_chunks_overlap():
    text = "\n".join(f"line-{i}-" + ("x" * 40) for i in range(1, 80))
    chunks = list(numbered(text, limit=400, overlap=80))
    assert len(chunks) >= 2
    first_tail = chunks[0].splitlines()[-1]
    assert first_tail in chunks[1]


def test_jurisdiction_does_not_treat_country_code_as_state():
    assert law_layer._jurisdiction("UK-LAW-1", "UK") == "UK"
    assert law_layer._jurisdiction("US-CA-1", "US") == "CA"
    assert law_layer._jurisdiction("ZX-1", "") == "未标辖区"


def test_shared_tools_import_without_missing_industry_files():
    import industry_sync
    import deps
    assert industry_sync.CFG is None
    assert deps.reconcile() is not None


def test_engine_uses_needs_argument():
    text = (_ROOT / "skills" / "expert-group" / "02_mi08-policy" / "policy" / "scripts" / "engine.py").read_text(encoding="utf-8")
    assert "load(a.needs)" in text
    assert "'b3': needs" in text
    assert "b3_run.json')" not in text
