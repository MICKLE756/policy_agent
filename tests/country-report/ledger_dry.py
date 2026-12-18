"""底账链路干跑：_write_ledger 落盘 → ledger_for 读取 → 缺底账时从计划合成。

用法：python tests/country-report/ledger_dry.py（临时目录内跑，不写真实数据）
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "country-report"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import core.local.acquire as acquire  # noqa: E402
import core.local.addresses as addresses  # noqa: E402
import core.local.sources as sources  # noqa: E402
from core.config import LOG_DIR  # noqa: E402
from core.flow.prompts import draft_prompt_for, intake_prompt_for  # noqa: E402
from core.flow.urlcheck import snippets_for  # noqa: E402
from core.remote.respond import CONTINUE_TEXT  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ledger_dry_"))
    acquire.OUT_ROOT = tmp
    sources.OUT_ROOT = tmp

    listing = {
        "sources": [
            {"source_id": "UK-TVA", "url": "https://legislation.gov.uk/a", "title": "法案 A",
             "role": "statute", "family": "federal", "date": "2026-04-29", "jurisdiction": "UK"},
            {"source_id": "UK-TS", "url": "https://staffordshire.gov.uk/b", "title": "执法通报 B",
             "role": "enforcement", "family": "directory", "date": None, "jurisdiction": "UK-STS"},
        ],
        "not_searched": [{"jurisdiction": "SCT", "family": "tax", "reason": "未找到官方入口"}],
    }
    gaps = [{"source_id": "UK-TS", "url": "https://staffordshire.gov.uk/b", "reason": "没有得到可用文本"}]

    path = acquire._write_ledger("UK", "2026-12-08", listing, gaps)
    saved = json.loads(path.read_text(encoding="utf-8"))
    rows = saved["sources"]
    assert [r["s"] for r in rows] == ["S01", "S02"], rows
    assert rows[0]["status"] == "downloaded" and rows[1]["status"] == "gap", rows
    assert saved["not_searched"][0]["jurisdiction"] == "SCT"
    print("OK 落盘：S 编号按清单顺序、gap 状态、not_searched 带入")

    plan = {"batches": []}
    loaded = sources.ledger_for("UK", plan)
    assert loaded["sources"][0]["s"] == "S01" and len(loaded["sources"]) == 2
    print("OK ledger_for 读到底账：", len(loaded["sources"]), "项")

    (tmp / "UK" / "_intake" / "ledger_sources.json").unlink()
    plan = {"as_of": "2026-12-08", "batches": [{"items": [
        {"source_id": "UK-TVA", "url": "https://legislation.gov.uk/a", "form": "statute"},
        {"source_id": "UK-TVA", "url": "https://legislation.gov.uk/a", "form": "statute"},
        {"source_id": "UK-TS", "url": "https://staffordshire.gov.uk/b", "form": "enforcement"},
    ]}]}
    synth = sources.ledger_for("UK", plan)
    assert [r["s"] for r in synth["sources"]] == ["S01", "S02"], synth["sources"]
    assert synth["sources"][0]["role"] == "statute"
    print("OK 缺底账时从计划合成：去重后", len(synth["sources"]), "项")

    cleaned = addresses._clean({"sources": [
        {"source_id": "A", "url": "https://a.example/law", "role": "legislature",
         "family": "tax", "title": "法"},
        {"source_id": "B", "url": "https://b.example/news", "role": "news",
         "family": "tax", "title": "新闻"},
    ]}, "US", "2026-12-05")
    assert [row["role"] for row in cleaned["sources"]] == ["statute"], cleaned
    print("OK legislature 映射为 statute，news 丢弃")

    addresses.OUT_ROOT = tmp
    inventory = {
        "policies": [
            {"policy_id": "UK-P1", "instrument_family": "federal", "source_ids": ["UK-TVA"]},
            {"policy_id": "UK-P2", "instrument_family": "directory", "source_ids": ["UK-TS"]},
        ],
        "sources": [
            {"source_id": "UK-TVA", "url": "https://legislation.gov.uk/a", "title": "法案 A",
             "source_type": "legislation", "jurisdiction": "UK"},
            {"source_id": "UK-TS", "url": "https://staffordshire.gov.uk/b", "title": "执法通报 B",
             "source_type": "enforcement", "jurisdiction": "UK-STS"},
            {"source_id": "UK-ASH", "url": "https://ash.org.uk/c", "title": "调查 C",
             "source_type": "survey", "jurisdiction": "UK"},
            {"source_id": "UK-NEWS", "url": "https://news.example/d", "title": "新闻 D",
             "source_type": "news", "jurisdiction": "UK"},
        ],
        "coverage": [
            {"jurisdiction": "SCT", "topic": "tax", "status": "not_searched",
             "next_action": "找官方入口"},
        ],
    }
    inv_path = tmp / "inventory.json"
    inv_path.write_text(json.dumps(inventory, ensure_ascii=False), encoding="utf-8")
    projected = addresses.project_addresses("UK", inv_path, "2026-12-08")
    roles = [row["role"] for row in projected["sources"]]
    assert roles == ["statute", "enforcement", "survey"], projected["sources"]
    assert projected["not_searched"][0]["jurisdiction"] == "SCT"
    assert (tmp / "UK" / "_intake" / "addresses.json").is_file()
    print("OK 版图投影：legislation→statute、enforcement/survey 收、news 丢、not_searched 带入")

    empty = tmp / "empty.json"
    empty.write_text(json.dumps({"sources": [], "coverage": []}), encoding="utf-8")
    try:
        addresses.project_addresses("UK", empty, "2026-12-08")
    except SystemExit:
        print("OK 空版图投影退出")
    else:
        raise AssertionError("空版图应当 SystemExit")

    prompt = intake_prompt_for("UK", "2026-12-08", {"index": 1, "items": [{
        "source_id": "UK-TVA", "family": "federal",
        "remotepath": "/mnt/data/b01-UK-TVA.txt", "mode": "full",
    }]}, 0)
    assert "/mnt/data/b01-UK-TVA.txt" in prompt and "family=`federal`" in prompt
    assert "本批写入 N 条事实" in prompt
    assert "ledger.json" not in CONTINUE_TEXT
    bare = intake_prompt_for("UK", "2026-12-08", {"index": 1, "items": [{
        "source_id": "UK-TS", "family": "",
        "remotepath": "/mnt/data/b01-UK-TS.txt", "mode": "full",
    }]}, 0)
    assert "family=``" not in bare and "填 null" in bare
    print("OK 取证提示带路径和 family，空 family 填 null，续跑不再写 ledger.json")

    assert LOG_DIR.name == "logs" and (LOG_DIR.parent / "method.md").is_file()
    print("OK 日志目录指向顶层 logs/：", LOG_DIR)

    uk = draft_prompt_for("UK", "2026-12-08", [], {"sources": []})
    fr = draft_prompt_for("FR", "2026-12-08", [], {"sources": []})
    us = draft_prompt_for("US", "2026-12-05", [], {"sources": []})
    assert "本轮核心提要" in uk and "62 亿美元" not in uk
    assert "写缺口" in fr and "62 亿美元" not in fr
    assert "62 亿美元" in us
    print("OK 行业基线：UK 用本轮核心提要，无 brief 国家写缺口，US 附底稿摘录")

    snippets = {item["text"] for item in snippets_for(
        "<p>01 13</p>",
        [{"fact_id": "F0001", "quote": "自 2026-06-01 起每 10ml 征收 2.20 英镑"}],
    )}
    assert "2026-06-01" in snippets and "2.20 英镑" in snippets
    assert "01" not in snippets and "13" not in snippets
    print("OK 数字抽查只取日期和税额")

    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
