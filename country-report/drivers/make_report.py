"""用已有原文出报告。不重新发现地址，也不重新下载。

用法：python country-report/drivers/make_report.py
      python country-report/drivers/make_report.py FR
"""

from __future__ import annotations

import json
import logging
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cli import prepare  # noqa: E402
from core.config import CHECK_SCRIPT, load_state, report_dir  # noqa: E402
from core.flow.pipeline import run_pipeline  # noqa: E402
from core.remote.api import Api, ApiError  # noqa: E402
from core.remote.respond import output_text  # noqa: E402
from core.remote.skill import build_zip, create_container, publish  # noqa: E402

logger = logging.getLogger(__name__)
USAGE = "用法：python country-report/drivers/make_report.py [国家代码]"


def _coverage_stats(country: str) -> dict:
    """引文覆盖统计（problems.md P15）：底账引用率 + facts quote 正文命中率，落 run.json。

    quote 命中按去空白后前/后 20 字符子串匹配（成稿允许改写连接词，锚串保留）。
    """
    dest = report_dir(country)
    htmls = sorted(dest.glob("*.html"))
    facts_path = dest / "facts.json"
    if not htmls or not facts_path.is_file():
        return {}
    scripts = str(CHECK_SCRIPT.parent)
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    from check_report import parse_ledger, parse_srefs  # noqa: PLC0415

    html = htmls[0].read_text(encoding="utf-8", errors="ignore")
    ledger = parse_ledger(html)
    cited = {s for s, _ in parse_srefs(html)} & set(ledger)
    text = re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", html))
    loaded = json.loads(facts_path.read_text(encoding="utf-8"))
    facts = loaded.get("Facts") if isinstance(loaded, dict) else loaded
    used = total = 0
    for fact in facts or []:
        quote = re.sub(r"\s+", "", str(fact.get("quote") or ""))
        if len(quote) < 12:
            continue
        total += 1
        if quote[:20] in text or quote[-20:] in text:
            used += 1
    return {
        "sref_ledger": len(ledger),
        "sref_cited": len(cited),
        "sref_uncited": sorted(set(ledger) - cited),
        "facts_total": total,
        "facts_quoted": used,
        "facts_quote_pct": round(100 * used / total, 1) if total else None,
    }


def finalize(country: str, as_of: str, container_id: str, result: dict, passed: bool) -> int:
    """成稿尾段：summary 与 run.json 落 ``reports/<国家>/``，按状态给退出码。run.py 九步复用。"""
    dest = report_dir(country)
    dest.mkdir(parents=True, exist_ok=True)
    text = output_text(result)
    (dest / "summary.txt").write_text(text or "（模型没有返回文字）", encoding="utf-8")
    coverage = _coverage_stats(country)
    if coverage:
        logger.info("引文覆盖：底账 %s/%s 项被引，facts quote 命中 %s/%s（%s%%）",
                    coverage["sref_cited"], coverage["sref_ledger"],
                    coverage["facts_quoted"], coverage["facts_total"],
                    coverage["facts_quote_pct"])
    (dest / "run.json").write_text(json.dumps({
        "skill_id": load_state().get("skill_id"),
        "container_id": container_id,
        "response_id": result.get("id"),
        "status": result.get("status"),
        "as_of": as_of,
        "coverage": coverage,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    if result.get("status") != "completed":
        logger.error("分析状态：%s", result.get("status"))
        return 1
    return 0 if passed else 1


def run_report(country: str, as_of: str) -> int:
    zip_path = build_zip()
    logger.info("已打包：%s", zip_path)
    api = Api()
    if "api.openai.com" not in api.base:
        raise SystemExit(f"技能上传只接受 https://api.openai.com/v1，当前是 {api.base}")
    try:
        skill_id, version = publish(api, zip_path)
        container_id = create_container(api, country, skill_id, version)
        result, _saved, passed = run_pipeline(api, container_id, country, as_of)
    except ApiError as exc:
        logger.error("%s", exc)
        return 1
    return finalize(country, as_of, container_id, result, passed)


def main(argv: list[str]) -> int:
    if "--help" in argv or "-h" in argv:
        print(USAGE)
        return 0
    country, as_of = prepare(argv[1:])
    return run_report(country, as_of)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
