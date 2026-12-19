"""Test the production renderer and validator with a fictional source."""
import sys
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "country-report"))
from core.flow.runtime import check_report, render_report


@pytest.mark.parametrize("url", ["https://example.invalid/document", None])
def test_roundtrip_reference(url):
    source = dict(source_id="doc", s="S01", title="测试文书", role="statute", url=url)
    facts = {"F1": dict(source_id="doc", locator="L1")}
    html = render_report.source_table({"S01": source})
    html += render_report.citations(["F1"], facts, {"doc": source})
    doc = BeautifulSoup(html, "html.parser")
    check_report.check_references(doc, {"S01": source}, facts)
    ref = doc.select_one("[data-facts]")
    ref["data-facts"] = "F9"
    with pytest.raises(ValueError, match="未匹配事实"):
        check_report.check_references(doc, {"S01": source}, facts)
    ref["data-facts"] = "F1"
    ref["href"] = "https://example.invalid/other"
    with pytest.raises(ValueError, match="引文 URL|本地标记"):
        check_report.check_references(doc, {"S01": source}, facts)


def test_wrong_line_rejected_even_when_quote_exists(tmp_path):
    (tmp_path / "snapshot.txt").write_text("first\nsecond", encoding="utf8")
    ledger = {"S01": dict(source_id="doc", text_path="snapshot.txt")}
    row = dict(fact_id="F1", source_id="doc", locator="L1", quote="second")
    with pytest.raises(ValueError, match="指定行不符"):
        check_report.read_evidence(tmp_path, ledger, [row])
    row["locator"] = "L2"
    assert check_report.read_evidence(tmp_path, ledger, [row]) == {"F1": row}
