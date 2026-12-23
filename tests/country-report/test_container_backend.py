"""Offline simulation of the hosted skill, shell and container file endpoints."""
import json
import re
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "country-report"))
from core import config
from core.flow import pipeline
from core.flow.report_model import ask
from core.local import acquire, addresses, fetch
from core.remote import respond, skill
from core.remote.api import Api, ApiError
from test_staged_production import FixtureAPI
from datetime import date

DAY = date.today().isoformat()


@pytest.fixture
def hosted(tmp_path, monkeypatch):
    monkeypatch.delenv("COUNTRY_REPORT_BACKEND", raising=False)
    monkeypatch.setattr(config, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(config, "WS_ROOT", tmp_path / "ws")
    monkeypatch.setattr(config, "OUT_ROOT", tmp_path / "out")
    monkeypatch.setattr(config, "PROFILES", tmp_path / "profiles")
    monkeypatch.setattr(config, "RAW_ROOT", tmp_path / "raw")
    from core.flow import evidence
    monkeypatch.setattr(evidence, "EXTRACT_WORKERS", 1)
    monkeypatch.setattr(skill, "ZIP_PATH", tmp_path / "report.zip")
    for k in ("OPENAI_API_KEY", "OPENAI_MODEL", "OPENAI_BASE_URL"):
        monkeypatch.delenv(k, raising=False)
    env = tmp_path / ".env"
    env.write_text("OPENAI_API_KEY=fixture-key\nOPENAI_MODEL=fixture-model\n"
                   "OPENAI_BASE_URL=https://example.invalid/v1\n", encoding="utf8")
    config.load_env(env)
    client = Api()
    assert client.report_backend == "container"
    return client


def test_remote_pipeline(hosted, monkeypatch):
    import requests
    from io import BytesIO
    monkeypatch.setattr(addresses, "PROFILES", config.PROFILES)
    monkeypatch.setattr(fetch, "_pause", lambda: None)
    inventory = config.WS_ROOT.parent / "inventory.json"
    def download(url, **kwargs):
        response = requests.Response()
        response.status_code = 200
        name = url.split("/")[-1]
        n = 10 if name == "alpha" else 20
        response.raw = BytesIO(
            (f"<p>2024</p><p>Sample {name} {n}</p>" + "<p>Extractable fixture body.</p>" * 24).encode())
        return response
    monkeypatch.setattr(requests, "get", download)
    for names in (["old", "beta", "removed"], ["alpha", "beta"]):
        inventory.write_text(json.dumps({"sources": [
            dict(source_id=k, url="https://example.invalid/" + ("alpha" if k == "old" else k),
                 role="survey", title=k) for k in names]}), encoding="utf8")
        addresses.project_addresses("ZX", inventory, DAY)
        acquire.download_sources("ZX", DAY)
    assert (config.RAW_ROOT / "ZX" / "alpha/extracted.txt").exists()
    inputs, outputs, tasks = {}, {}, {}
    simulated = FixtureAPI()
    created = []

    def request(method, path, payload=None, **kwargs):
        if path == "/skills":
            assert b'filename="report.zip"' in kwargs["data"]
            with zipfile.ZipFile(skill.ZIP_PATH) as archive:
                assert config.SKILL_NAME + "/SKILL.md" in archive.namelist()
                assert config.SKILL_NAME + "/references/chapter-briefs/duty.md" in archive.namelist()
                assert not any(".env" in n or "__pycache__" in n for n in archive.namelist())
            created.append(path)
            return {"id": "skill_test", "version": "7"}
        if path == "/skills/skill_test/versions/7":
            return {"status": "ready"}
        if path == "/containers":
            assert payload["skills"] == [dict(type="skill_reference", skill_id="skill_test", version="7")]
            return {"id": "cntr_" + payload["name"]}
        if path == "/responses":
            assert payload["model"] == "fixture-model" and "previous_response_id" not in payload
            prompt = payload["input"]
            task = prompt.split("。")[0].split(" ", 1)[1]
            tools = {v["type"]: v for v in payload["tools"]}
            assert ("web_search" in tools) == task.startswith("host/")
            cid = tools["shell"]["environment"]["container_id"]
            tasks[task] = cid
            assert inputs[cid][0] in prompt
            obj = inputs[cid][1]
            assert "fixture-key" not in prompt
            if task.startswith("host/"):
                assert obj["prompt"] == "fixture host instructions"
                result = {"ok": True}
            else:
                result = simulated.reply(task, obj)
            filename = re.search(r"/mnt/data/result-[0-9a-f]+\.json", prompt)[0]
            outputs[cid] = (filename, json.dumps(result).encode())
            return {"id": "r1", "status": "queued"}
        if path == "/responses/r1":
            return {"status": "completed"}
        assert path.startswith("/containers/")
        cid = path.split("/")[2]
        if method == "POST":
            raw = kwargs["data"]
            name = re.search(rb'filename="([^"]+)"', raw)[1].decode()
            data = raw.split(b"\r\n\r\n", 1)[1].split(b"\r\n--", 1)[0]
            assert b"fixture-key" not in data
            inputs[cid] = ("/mnt/data/" + name, json.loads(data))
            return {"path": inputs[cid][0]}
        if path.endswith("/content"):
            assert kwargs["raw"] and path.endswith("/files/new/content")
            return outputs[cid][1]
        return {"data": [{"id": "old", "path": "/mnt/data/stale.json"},
                         {"id": "new", "path": outputs[cid][0]}]}

    monkeypatch.setattr(hosted, "request", request)
    assert json.loads(respond.research_text(hosted, "policy-world", "fixture host instructions"))["ok"]
    out, = pipeline.run_pipeline(hosted, "ZX", DAY)
    assert out.exists() and created == ["/skills"]
    state = config.workspace_for("ZX") / "09_report" / "production.json"
    production = json.loads(state.read_text(encoding="utf8"))
    assert production["facts"] == production["cited_sources"] == 2
    assert production["figures"] == 1
    execution = production["execution"]
    assert execution["backend"] == "container" and execution["skill_version"] == "7"
    assert tasks["study/market"] != tasks["review/market"]
    assert tasks["chapter/duty"] != tasks["review/chapter/duty"]
    assert tasks["chapter/duty"] != tasks["chapter/timeline"]
    assert len([k for k in tasks if k.startswith("chapter/")]) == 13
    before = out.read_bytes()
    tasks.clear()
    fragment, = pipeline.run_pipeline(hosted, "ZX", DAY, False, ["baseline"])
    assert fragment.read_text(encoding="utf8").count("<section ") == 1
    assert set(tasks) == {"figures/industry-baseline", "chapter/industry-baseline", "review/chapter/industry-baseline", "quality/0"}
    assert out.read_bytes() == before


def test_container_failure_never_uses_direct(hosted, monkeypatch):
    def fail(method, path, **kwargs):
        assert path == "/skills"
        raise ApiError(403, "no container access")
    monkeypatch.setattr(hosted, "request", fail)
    with pytest.raises(ApiError, match="403"):
        ask(hosted, "profile", "test", {})


def test_expired_container_recreates_once(hosted, monkeypatch):
    from core.remote import container_runner
    runner = hosted.container_runner
    runner.version = ("skill_test", "7")
    ids = iter(["cntr_1", "cntr_2"])
    monkeypatch.setattr(container_runner, "create_container", lambda *args: next(ids))

    def run(cid, *args):
        if cid == "cntr_1":
            raise ApiError(410, "container_expired")
        return {"ok": True}

    monkeypatch.setattr(runner, "_run", run)
    assert ask(hosted, "profile", "test", {}) == {"ok": True}


def test_repeated_file_cursor_rejected(hosted, monkeypatch):
    from core.remote.transfer import list_files
    pages = iter([{"data": [{"id": "same"}], "has_more": True}] * 2)
    monkeypatch.setattr(hosted, "request", lambda *args: next(pages))
    with pytest.raises(ValueError, match="游标"):
        list_files(hosted, "cntr_fake")


def test_missing_container_file_is_not_a_success(hosted, monkeypatch):
    from core.remote import container_runner
    runner = hosted.container_runner
    runner.version = ("skill_demo", "7")
    runner.containers["profile"] = "cntr_demo"
    monkeypatch.setattr(container_runner, "upload_texts", lambda *a: ["/mnt/data/input.json"])
    monkeypatch.setattr(container_runner, "start_response", lambda *a, **kw: {
        "status": "completed", "output": [{"type": "message", "content": []}]})
    monkeypatch.setattr(container_runner, "download_files", lambda *a, **kw: [])
    with pytest.raises(ValueError, match="容器结果文件"):
        ask(hosted, "profile", "fixture", {})
