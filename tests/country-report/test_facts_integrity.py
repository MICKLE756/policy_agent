"""Exercise the actual batch reader and digest checks, using temporary data."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "country-report"))
from core.flow.evidence import fact_paths, rows_from
from core.flow.runtime import digest, save


def test_complete_fields_and_mixed_envelopes(tmp_path):
    rows = [{"fact_id": "F1", "kind": "stat", "value": 0, "topics": ["market"]},
            {"fact_id": "F2", "quote": "原句", "locator": "L1", "extras": {"scope": "ZX"}}]
    save(tmp_path / "facts.01.json", rows[:1])
    save(tmp_path / "facts.02.json", {"Facts": rows[1:]})
    assert rows_from(fact_paths(tmp_path)) == rows


@pytest.mark.parametrize("change", ["missing", "extra", "modified", "duplicate"])
def test_current_must_match_manifest(tmp_path, change):
    current = tmp_path / "current"
    current.mkdir()
    rows = [{"fact_id": "F1", "quote": "original"}]
    save(current / "manifest.json", {"facts_hash": digest(rows)})
    changed = {"missing": [], "extra": rows + [{"fact_id": "F2"}],
               "modified": [{"fact_id": "F1", "quote": "changed"}],
               "duplicate": rows * 2}[change]
    save(current / "facts.01.json", {"Facts": changed})
    save(tmp_path / "facts.01.json", rows)
    with pytest.raises(ValueError):
        fact_paths(tmp_path)


def test_no_fallback_for_malformed_batch(tmp_path):
    (tmp_path / "facts.01.json").write_text("{", encoding="utf8")
    with pytest.raises(ValueError):
        rows_from(fact_paths(tmp_path))


def test_duplicate_across_batches(tmp_path):
    for n in (1, 2):
        save(tmp_path / f"facts.{n}.json", [{"fact_id": "F1"}])
    with pytest.raises(ValueError, match="重复"):
        rows_from(fact_paths(tmp_path))
