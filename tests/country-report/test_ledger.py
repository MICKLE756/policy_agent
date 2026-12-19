"""Source identity, download gaps and compatibility without repository data."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "country-report"))
from core import config
from core.flow.runtime import save
from core.local import acquire, sources


def test_ledger_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WS_ROOT", tmp_path)
    docs = [{"source_id": name, "url": "https://example.invalid/" + name, "role": "survey"}
            for name in ("a", "b")]
    plan = {"as_of": "2025-01-01", "batches": [{"items": docs}]}
    expected = sources.ledger_for("ZX", plan)["sources"]
    assert [r["s"] for r in expected] == ["S01", "S02"]
    listing = {"sources": docs, "not_searched": [{"jurisdiction": "ZX-N"}]}
    path = acquire._write_ledger("ZX", plan["as_of"], listing, [docs[1]])
    ledger = sources.ledger_for("ZX", plan)
    assert ledger["not_searched"] == listing["not_searched"]
    assert [row["status"] for row in ledger["sources"]] == ["downloaded", "gap"]
    save(path, ledger["sources"])
    assert sources.ledger_for("ZX", plan)["sources"] == ledger["sources"]
    path.write_text("{", encoding="utf8")
    with pytest.raises(ValueError, match="底账损坏"):
        sources.ledger_for("ZX", plan)
