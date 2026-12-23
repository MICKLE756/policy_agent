"""P2 入口：修复参数、解码、片段校验、图表标签、出处和引擎发布检查。"""
from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "country-report"))
sys.path.insert(0, str(_ROOT / "skills" / "country-report" / "draft-country-vaping-policy" / "scripts"))
sys.path.insert(0, str(_ROOT / "skills" / "expert-group" / "02_mi08-policy" / "policy" / "scripts"))

import charts  # noqa: E402
import check_report  # noqa: E402
import research  # noqa: E402
import verify_release  # noqa: E402
from cli import take_repair  # noqa: E402
from core.local import fetch  # noqa: E402


def test_repair_requires_instruction():
    with pytest.raises(SystemExit, match="修复指令"):
        take_repair(["ZX", "--repair"])
    rest, repair = take_repair(["ZX", "--repair", "补归族"])
    assert rest == ["ZX"] and repair == "补归族"


def test_usable_text_rejects_thin_and_js_shell():
    assert not fetch.usable_text("short")
    assert not fetch.usable_text("You appear to have JavaScript disabled in your browser settings.")
    body = "The ban on advertising will come into force on 1 June 2027. " * 12
    assert fetch.usable_text(body)
    assert fetch.usable_text("You appear to have JavaScript disabled in your browser. " + body)


def test_html_uses_meta_charset():
    raw = '<html><head><meta charset="iso-8859-1"></head><body>café</body></html>'.encode("latin-1")
    assert "café" in fetch.html_to_text(raw)


def test_html_deadline_falls_back_to_curl(monkeypatch):
    import requests

    class Resp:
        status_code = 200

        def iter_content(self, n):
            yield b"<p>late</p>"

        def close(self):
            return None

    monkeypatch.setattr(fetch, "_pause", lambda: None)
    monkeypatch.setattr(fetch, "_read_body", lambda *a, **k: None)
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp())
    seen = []
    monkeypatch.setattr(fetch, "_curl_get", lambda url: seen.append(url) or b"<p>ok</p>")
    assert fetch.http_get("https://example.invalid/page.html") == b"<p>ok</p>"
    assert seen == ["https://example.invalid/page.html"]
    seen.clear()
    assert fetch.http_get("https://example.invalid/a.pdf") is None
    assert seen == []


def test_html_curl_timeout_tries_next_fingerprint(monkeypatch):
    calls = []

    class Resp:
        status_code = 200

        def close(self):
            return None

    class FakeRequests:
        @staticmethod
        def get(url, **kwargs):
            calls.append(kwargs.get("impersonate"))
            return Resp()

    fake = types.ModuleType("curl_cffi")
    fake.requests = FakeRequests
    monkeypatch.setitem(sys.modules, "curl_cffi", fake)
    monkeypatch.setattr(fetch, "_read_body", lambda *a, **k: None)
    assert fetch._curl_get("https://example.invalid/page.html") is None
    assert calls == list(fetch.IMPERSONATE)


def test_unknown_origin_is_audit_gap(tmp_path):
    ledger = {"S01": dict(source_id="doc", title="文书", role="statute", status="downloaded",
                          jurisdiction="ZX", origin_id="unknown", version_status="uncertain")}
    research.audit(tmp_path, ledger)
    saved = json.loads((tmp_path / "source_audit.json").read_text(encoding="utf-8"))
    assert "origin_id" in saved["review"]["S01"]
    assert not any(key.startswith("origin:") for key in saved["related"])


def test_unknown_origin_cannot_be_verified():
    fact = dict(kind="rule", statement="须登记", jurisdiction="ZX", product="雾化产品", family="other",
                actor="经营者", action="登记", legal_status="现行", conditions="开售前", exceptions="无",
                source_id="doc")
    sources = {"doc": dict(origin_id="unknown", version_status="verified")}
    with pytest.raises(ValueError, match="已核定"):
        research.validate_facts({"F1": fact}, sources)
    sources["doc"]["version_status"] = "uncertain"
    research.validate_facts({"F1": fact}, sources)


def _section(sid="duty"):
    return (
        f'<section class="report-section" id="{sid}">'
        f'<h2>税</h2><div class="insight-bar"><p>判断</p></div>'
        f'<p><a class="sref" data-facts="F1" href="https://example.invalid/document">S01</a></p>'
        f"</section>"
    )


def test_fragment_check_accepts_selected_chapter(tmp_path):
    path = tmp_path / "duty.html"
    path.write_text(_section(), encoding="utf-8")
    check_report.main(path, fragments=True)
    (tmp_path / "ledger_sources.json").write_text(json.dumps([
        dict(s="S01", source_id="doc", title="文书", url="https://example.invalid/document")
    ]), encoding="utf-8")
    (tmp_path / "facts.json").write_text(json.dumps([
        dict(fact_id="F1", source_id="doc", locator="L1", quote="登记")
    ]), encoding="utf-8")
    check_report.main(path)


def test_full_report_missing_chapter_still_fails(tmp_path):
    template = BeautifulSoup(check_report.TEMPLATE.read_text(encoding="utf-8"), "html.parser")
    scripts = "".join(str(tag) for tag in template.find_all("script"))
    path = tmp_path / "partial.html"
    path.write_text(scripts + _section(), encoding="utf-8")
    with pytest.raises(ValueError, match="章节缺失"):
        check_report.main(path)


def test_six_point_axis_allows_quarter_label():
    labels = ["2024Q1", "2024Q2", "2024Q3", "2024Q4", "2025Q1", "2025Q2"]
    spec = {"type": "line", "labels": labels, "series": [["地区甲", ["F1"] * 6]]}
    marks, _ = charts.series_chart(spec, lambda key, label: 1)
    assert any("2024Q1" in mark for mark in marks)
    spec["labels"] = ["2024Q1xx"] + labels[1:]
    with pytest.raises(ValueError, match="缩短"):
        charts.series_chart(spec, lambda key, label: 1)


def test_engine_release_checks_policy_state(tmp_path):
    (tmp_path / "policy_state.json").write_text(
        json.dumps({"schema": "policy_state/1.0", "as_of": "2026-12-21"}), encoding="utf-8")
    (tmp_path / "run.json").write_text(
        json.dumps({"snapshot": {"as_of": "2026-12-21"}}), encoding="utf-8")
    assert verify_release.run(tmp_path)["status"] == "passed"
    (tmp_path / "policy_state.json").write_text(
        json.dumps({"schema": "policy_state/1.0", "as_of": "2020-01-01"}), encoding="utf-8")
    with pytest.raises(ValueError, match="截点"):
        verify_release.run(tmp_path)
