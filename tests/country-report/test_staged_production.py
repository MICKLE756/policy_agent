"""Fully offline. All input and output live under pytest's temporary directory."""
import json
import sys
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "country-report"))
from core import config
from core.local import sources
from core.flow import pipeline, evidence, host
from core.flow.runtime import CHAPTERS, read, save

DAY = "2025-01-15"


class FixtureAPI:
    model = "fixture"

    def __init__(self):
        self.calls = []
        self.reject = False

    def close(self):
        return None

    def request(self, method, url, payload, timeout):
        assert method == "POST" and url == "/responses" and "previous_response_id" not in payload
        task = payload["input"].splitlines()[0]
        data = json.JSONDecoder().raw_decode(payload["input"].split("\n输入 JSON\n")[1])[0]
        self.calls.append(task)
        obj = self.reply(task, data)
        return {"status": "completed", "output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps(obj)}]}]}

    def reply(self, task, data):
        if task.startswith("extract/"):
            sid = data["source"]["source_id"]
            n = 10 if sid == "alpha" else 20
            row = dict(kind="stat", method="普查", statement="样本规模", product="雾化产品",
                       family="market", jurisdiction="ZX", chapters=CHAPTERS, topics=["market"],
                       value=n, unit="家", denominator="全部", population="门店",
                       period="2024", locator="L2", quote=f"Sample {sid} {n}", date=None)
            if "legacy" in data:
                row["fact_id"] = data["legacy"][0]["fact_id"]
            return dict(Facts=[row], origin_id=sid, version_status="verified", version_basis="文首日期")
        if task == "profile":
            return dict(scope="虚构产品", topics=[dict(id="market", question="规模差异")],
                        header={k: "ZX 测试" for k in
                                "TITLE COUNTRY_EN H1_TITLE HERO_LEAD COVERAGE EVIDENCE_BASE".split()})
        if task.startswith("integration/recover/"):
            return dict(groups=[], gaps=data["gaps"])
        if task == "integration/plan":
            keys = list(dict.fromkeys(k for c in data["claims"] for k in c["facts"]))
            if len(keys) < 2:
                return dict(groups=[], gaps=["缺乏对照"])
            return dict(groups=[dict(question="对比适用边界", topic="market", facts=[keys[0], keys[-1]])], gaps=[])
        if task.startswith("entry/"):
            return dict(title="样本口径", answer="区分范围", panels=[
                dict(label="规模", text="核对样本 [[fact:" + next(iter(data["facts"])) + "]]"),
                dict(label="限制", text="不可推至全国")])
        if task.startswith("figures/"):
            charts = []
            if data["chapter"] == "industry-baseline":
                charts.append(dict(type="bar", rows=[[str(i), f["fact_id"]] for i, f in enumerate(data["facts"])],
                                   unit="家", scope="样本", title="门店数", note="仅作比较"))
            return dict(figures=charts, reason="同口径优先")
        if task.startswith("quality/"):
            return dict(scores=data["weights"], reasons={k:"已核对" for k in data["weights"]},
                        repair={}, critical=[])
        if task.startswith("study/"):
            ids = list(data["facts"])
            edge = dict(pair=ids, relation="compares", place="ZX", time="同期", object="门店",
                        basis="同定义", effect="样本差异")
            claim = dict(type="synthesis", facts=ids, counter=[], chapters=CHAPTERS, text="不能直接推广至全国" if data.get("integrating") else "样本规模不同",
                         scope="受查门店", reason="样本数不同", review="核查分母", mechanism="覆盖不同",
                         alternative="调查范围", decision="核对分母", reversal="样本修订",
                         links=[edge], comparison="同年不同样本")
            return dict(search="两份快照", limitations="仅样本", claims=[claim], excluded={})
        if task.startswith("review/"):
            return dict(verdict="revise" if self.reject else "pass", challenge="口径", finding="核对样本")
        if task.startswith("chapter/"):
            mark = " ".join("[[claim:" + k + "]]" for k in data["claims"])
            chart = dict(type="bar", rows=[[str(i), k] for i, k in enumerate(data["facts"])],
                         unit="家", scope="样本", title="门店数", note="仅作比较")
            return dict(title="样本比较", finding=mark, action="核对样本", body="<p>研究范围为样本。</p>",
                        figures=[chart] if data["chapter"] == "industry-baseline" else [])
        if "/map/" in task:
            return dict(summary="样本对照", keep=[f["fact_id"] for f in data["facts"]], excluded={})
        raise AssertionError(task)


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WS_ROOT", tmp_path / "ws")
    monkeypatch.setattr(config, "OUT_ROOT", tmp_path / "out")
    monkeypatch.setattr(config, "PROFILES", tmp_path / "profiles")
    monkeypatch.setattr(config, "RAW_ROOT", tmp_path / "raw")
    monkeypatch.setattr(evidence, "EXTRACT_WORKERS", 1)
    for sid in ("alpha", "beta"):
        root = tmp_path / "raw" / "ZX" / sid
        root.mkdir(parents=True)
        n = 10 if sid == "alpha" else 20
        (root / "extracted.txt").write_text(f"2024\nSample {sid} {n}\n", encoding="utf8")
        save(root / "manifest.json", {"url": "https://example.invalid/" + sid, "form": "survey"})
    return FixtureAPI(), config.workspace_for("ZX")


def test_full_and_selected(isolated):
    api, ws = isolated
    out, = pipeline.run_pipeline(api, "ZX", DAY)
    doc = BeautifulSoup(out.read_text(encoding="utf8"), "html.parser")
    assert len(doc.select("section.report-section")) == 13
    assert doc.select_one("#industry-baseline figure svg")
    assert len([v for v in api.calls if v.startswith("chapter/")]) == 13
    assert api.calls.count("review/market") == 1
    api.calls.clear()
    fragment, = pipeline.run_pipeline(api, "ZX", DAY, False, ["baseline"])
    assert api.calls == ["figures/industry-baseline", "chapter/industry-baseline", "review/chapter/industry-baseline", "quality/0"]
    assert fragment.read_text(encoding="utf8").count("<section ") == 1
    previous = out.read_bytes()
    api.reject = True
    with pytest.raises(ValueError, match="复审未通过"):
        pipeline.run_pipeline(api, "ZX", DAY, False)
    assert out.read_bytes() == previous


def test_legacy(isolated):
    api, ws = isolated
    plan = sources.discover("ZX", DAY)
    sources.save_plan(plan)
    dest = ws / "05_facts"
    dest.mkdir()
    rows = [dict(fact_id="F"+sid, source_id=sid, locator="L2",
                 quote="Sample %s %s" % (sid, 10 if sid == "alpha" else 20),
                 date=None, family="market", kind="旧类型") for sid in ("alpha", "beta")]
    save(dest / "facts.01.json", rows)
    folder = evidence.prepare_evidence(api, "ZX", DAY, False)
    migrated = read(folder / "facts.json")["Facts"]
    assert {r["fact_id"]: r["legacy"] for r in migrated} == {r["fact_id"]: r for r in rows}
    assert read(dest / "facts.01.json") == rows


def test_long_inputs(isolated):
    api, ws = isolated
    dest = ws / "05_facts"
    dest.mkdir(parents=True)
    rows = [dict(fact_id=str(i), quote="长"*6000 + f"tail{i}") for i in range(150)]
    save(dest / "facts.01.json", rows)
    assert "tail149" in host._read_inputs(ws, ["05_facts"])
    pipeline.policy_input(api, ws, "ZX", DAY)
    assert read(ws / "04_intake/policy_map.json")["retained"] == [str(i) for i in range(150)]
    assert len(api.calls) > 1
    assert "".join(s.split("|", 1)[1] for s in evidence.numbered("a"*50000)) == "a"*50000


def test_corrupt_quote(isolated):
    api, ws = isolated
    (config.RAW_ROOT / "ZX" / "alpha/extracted.txt").write_text("2024\nwrong", encoding="utf8")
    with pytest.raises(ValueError, match="原句与快照"):
        pipeline.run_pipeline(api, "ZX", DAY)
    assert not config.report_dir("ZX").exists()



def test_real_entry_with_offline_upstream(isolated, monkeypatch):
    import run
    api, ws = isolated
    calls = []
    monkeypatch.setattr(run, "prepare", lambda args: ("ZX", DAY))
    from contextlib import contextmanager

    @contextmanager
    def fake_open():
        yield api

    monkeypatch.setattr(run, "open_api", fake_open)
    monkeypatch.setattr(run, "ensure_k0", lambda *args: calls.append("k0"))
    monkeypatch.setattr(run, "project_addresses", lambda *args: calls.append("addresses"))
    monkeypatch.setattr(run, "download_sources", lambda *args: calls.append("download"))
    monkeypatch.setattr(run, "reuse_historical_snapshot", lambda *args: None)

    def stage(country, key, as_of, model):
        calls.append(key)
        if key == "policy-world":
            assert "Sample alpha" in host._read_inputs(ws, ["05_facts"])
        return {"inventory": ws / "inventory.json"}

    monkeypatch.setattr(run, "run_stage", stage)
    monkeypatch.setattr(run, "run_engine", lambda *args: calls.append("engine"))
    assert run.main(["run.py", "ZX"]) == 0
    assert calls == ["k0", "a1", "landscape", "addresses", "download", "policy-world",
                     "product-implications", "engine"]
    assert read(ws / "09_report" / "production.json")["status"] == "passed"


@pytest.mark.parametrize("fault", ["same_origin", "omitted", "bad_review", "blank"])
def test_fail_closed(isolated, fault, monkeypatch):
    api, ws = isolated
    original = api.reply

    def reply(task, data):
        obj = original(task, data)
        if task.startswith("extract/") and fault == "same_origin":
            obj["origin_id"] = "same"
        if task.startswith("study/") and fault == "omitted":
            obj["claims"] = []
            obj["gap"] = "资料缺少说明"
        if task.startswith("review/") and fault == "bad_review":
            return {}
        if task.startswith("chapter/") and fault == "blank":
            obj["body"] = "<p></p>"
        return obj

    monkeypatch.setattr(api, "reply", reply)
    with pytest.raises(ValueError):
        pipeline.run_pipeline(api, "ZX", DAY)
    assert read(ws / "09_report" / "production.json")["status"] == "failed"
    assert not config.report_dir("ZX").exists()


def test_identity_and_url(isolated, monkeypatch):
    from core.local import addresses
    monkeypatch.setattr(addresses, "PROFILES", config.PROFILES)
    entries = [dict(source_id=sid, url="https://example.invalid/law?id=" + str(i),
                    role="statistics", family="local-code") for i, sid in enumerate(["aa", "AA"])]
    cleaned = addresses._clean({"sources": entries}, "ZX", DAY)["sources"]
    assert len({row["source_id"].casefold() for row in cleaned}) == 2


def test_stale_batch(isolated):
    api, ws = isolated
    evidence.prepare_evidence(api, "ZX", DAY, True)
    path = ws / "05_facts/current/facts.01.json"
    changed = read(path)
    changed["Facts"][0]["statement"] = "changed"
    save(path, changed)
    with pytest.raises(ValueError, match="清单不一致"):
        pipeline.run_pipeline(api, "ZX", DAY, False)


def test_multiple_topics(isolated, monkeypatch):
    api, ws = isolated
    original = api.reply

    def reply(task, data):
        obj = original(task, data)
        if task.startswith("extract/"):
            obj["Facts"][0]["topics"].append("access")
        if task == "profile":
            obj["topics"].append(dict(id="access", question="准入条件"))
        return obj

    monkeypatch.setattr(api, "reply", reply)
    pipeline.run_pipeline(api, "ZX", DAY, True, ["execution"])
    assert [v for v in api.calls if v.startswith(("study/", "review/"))] == [
        "study/market", "review/market", "study/access", "review/access", "study/integration/1", "review/integration/1", "review/chapter/execution"]



def test_large_topic_every_fact_accounted(isolated, monkeypatch):
    api, ws = isolated
    original = api.reply

    def reply(task, data):
        if task.startswith("study/") and not data.get("integrating"):
            keys = list(data["facts"])
            subset = {k: data["facts"][k] for k in keys[:2]}
            obj = original(task, dict(data, facts=subset))
            obj["excluded"] = {k: "同一样本的重复描述" for k in keys[2:]}
            return obj
        obj = original(task, data)
        if task.startswith("extract/"):
            obj["Facts"] = [dict(obj["Facts"][0], statement=f"样本说明 {i}") for i in range(60)]
        return obj

    raw = Path(config.RAW_ROOT) / "ZX"
    for sid in ("alpha", "beta"):
        n = 10 if sid == "alpha" else 20
        lines = ["2024", f"Sample {sid} {n}"] + [f"Sample {sid} {n} {i}" for i in range(1, 60)]
        (raw / sid / "extracted.txt").write_text("\n".join(lines) + "\n", encoding="utf8")

    def reply_unique(task, data):
        obj = reply(task, data)
        if task.startswith("extract/"):
            sid = data["source"]["source_id"]
            base = obj["Facts"][0]
            facts = []
            for i in range(60):
                locator = "L2" if i == 0 else f"L{i + 2}"
                n = 10 if sid == "alpha" else 20
                quote = f"Sample {sid} {n}" if i == 0 else f"Sample {sid} {n} {i}"
                facts.append(dict(base, statement=f"样本说明 {i}", locator=locator, quote=quote))
            obj["Facts"] = facts
        return obj

    monkeypatch.setattr(api, "reply", reply_unique)
    pipeline.run_pipeline(api, "ZX", DAY, True, ["execution"])
    folder = ws / "09_report"
    study = read(next((folder / "studies").glob("*.json")))
    assert len(study["excluded"]) == 116
    assert len(study["claims"]) == 2
    merged = read(folder / "integration.json")["results"][0]["study"]["claims"][0]
    assert all(set(c["facts"]) & set(merged["facts"]) for c in study["claims"])
    assert api.calls.count("review/market/part-2") == 1


def test_targeted_quality_repair(isolated, monkeypatch):
    api, ws = isolated
    original = api.reply
    def reply(task, data):
        obj = original(task, data)
        if task == "quality/0":
            obj["scores"]["insight"] = 0
            obj["repair"] = {"duty": "对齐税基"}
        return obj
    monkeypatch.setattr(api, "reply", reply)
    pipeline.run_pipeline(api, "ZX", DAY, True, ["duty", "execution"])
    assert api.calls.count("chapter/duty") == 2 and api.calls.count("chapter/execution") == 1
    folder = ws / "09_report"
    assert read(folder / "quality-0.json")["total"] == 80
    assert read(folder / "quality-1.json")["passed"]


@pytest.mark.parametrize("critical", [True, False])
def test_quality_blocks_publication(isolated, monkeypatch, critical):
    api, ws = isolated
    original = api.reply
    def reply(task, data):
        obj = original(task, data)
        if task.startswith("quality/"):
            obj.update(critical=["事实错误"] if critical else [], repair={"execution": "修正"})
        return obj
    monkeypatch.setattr(api, "reply", reply)
    with pytest.raises(ValueError, match="总审"):
        pipeline.run_pipeline(api, "ZX", DAY, True, ["execution"])
    assert not config.report_dir("ZX").exists()
    assert api.calls.count("chapter/execution") == (1 if critical else 2)


def test_independent_law_and_topic_entries(isolated, monkeypatch):
    api, ws = isolated
    original = api.reply
    def reply(task, data):
        obj = original(task, data)
        if task.startswith("extract/"):
            obj["Facts"][0]["instrument_id"] = "ZX-" + data["source"]["source_id"]
        return obj
    monkeypatch.setattr(api, "reply", reply)
    outputs = pipeline.run_pipeline(api, "ZX", DAY, True, ["dossiers", "important-laws"])
    assert [len(BeautifulSoup(p.read_text(encoding="utf8"), "html.parser").select("details.drawer"))
            for p in outputs] == [1, 2]
    assert len([t for t in api.calls if t.startswith("review/entry/")]) == 3
    assert read(ws / "09_report" / "integration.json")["results"][0]["review"]["verdict"] == "pass"

def test_one_repeated_claim_cannot_pass_full_report(isolated, monkeypatch):
    api, ws = isolated
    original = api.reply
    def reply(task, data):
        if task == "integration/plan":
            return {"groups": [], "gaps": ["没有新关系"]}
        return original(task, data)
    monkeypatch.setattr(api, "reply", reply)
    with pytest.raises(ValueError, match="只有一项"):
        pipeline.run_pipeline(api, "ZX", DAY)
    assert not config.report_dir("ZX").exists()

def test_gap_recovery_reopens_evidence(isolated, monkeypatch):
    api, ws = isolated
    original = api.reply
    def reply(task, data):
        if task == "integration/plan":
            return dict(groups=[], gaps=["口径是否一致"])
        if task.startswith("integration/recover/"):
            assert all(row["quote"] for row in data["facts"])
            return dict(groups=[dict(question="口径是否一致", topic="market",
                                     facts=[row["fact_id"] for row in data["facts"]])], gaps=[])
        return original(task, data)
    monkeypatch.setattr(api, "reply", reply)
    pipeline.run_pipeline(api, "ZX", DAY, True, ["execution"])
    result = read(ws / "09_report" / "integration.json")
    assert result["plan"]["recovery_count"] == 1
    assert result["results"][0]["review"]["verdict"] == "pass"
