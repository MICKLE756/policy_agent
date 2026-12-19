"""Offline checks for the shared HTTP path used by search and staged calls."""
import json
import sys
from io import BytesIO
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "country-report"))
from core.flow.report_model import ask
from core.remote import api, respond


@pytest.mark.parametrize("search", [True, False])
def test_response_transport(monkeypatch, search):
    monkeypatch.setenv("COUNTRY_REPORT_BACKEND", "direct")
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.invalid/v1")
    calls = []

    def request(req, timeout):
        calls.append(req)
        assert req.full_url == "https://example.invalid/v1/responses"
        assert req.method == "POST" and timeout == 3600
        assert req.get_header("Content-type") == "application/json"
        payload = json.loads(req.data)
        if search:
            assert payload["tools"] == [{"type": "web_search"}]
        else:
            assert "tools" not in payload
            assert payload["text"]["format"]["type"] == "json_object"
        return BytesIO(json.dumps({"id": "r1", "status": "completed", "output": [
            {"type": "message", "content": [{"type": "output_text", "text": '{"ok":true}'}]}
        ]}).encode())

    monkeypatch.setattr(api, "urlopen", request)
    client = api.Api()
    if search:
        result = json.loads(respond.output_text(respond.search_only(client, "ZX", background=False)))
    else:
        result = ask(client, "fixture", "test", {"country": "ZX"})
    assert result == {"ok": True}
    assert len(calls) == 1
