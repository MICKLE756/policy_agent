"""容器外的数字抽查。只核事实原文和引文附近的日期、税额、生效状态。"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from ..remote.api import Api
from ..remote.respond import output_text, search_only
from .prompts import spot_check_prompt_for

logger = logging.getLogger(__name__)

_DATE = re.compile(r"20\d{2}(?:-\d{2}-\d{2})?")
_MONEY = re.compile(
    r"[£$€]\s?\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s*(?:%|mg|ml|美元|英镑|欧元)"
)
_STATUS = re.compile(r"已生效|法定死线|尚未生效|待生效|已立法待生效")
_SREF_NEAR = re.compile(r".{0,80}<a class=\"sref\"", re.S)


def _collect(text: str, found: list[dict], limit: int, fact_id: str) -> None:
    seen = {item["text"] for item in found}
    for pattern in (_DATE, _MONEY, _STATUS):
        for match in pattern.finditer(text):
            snippet = match.group(0).strip()
            if len(snippet) < 2 or snippet in seen:
                continue
            found.append({"fact_id": fact_id, "text": snippet})
            seen.add(snippet)
            if len(found) >= limit:
                return


def snippets_for(html: str, facts: list, limit: int = 12) -> list[dict]:
    """只从事实 quote，以及句尾 sref 前 80 个字符里取硬事实。"""
    found: list[dict] = []
    for fact in facts or []:
        if not isinstance(fact, dict):
            continue
        _collect(str(fact.get("quote") or ""), found, limit, str(fact.get("fact_id") or "F"))
        if len(found) >= limit:
            return found
    for match in _SREF_NEAR.finditer(html):
        plain = re.sub(r"<[^>]+>", " ", match.group(0))
        _collect(plain, found, limit, "sref")
        if len(found) >= limit:
            break
    return found


def run_spot_check(api: Api, html_path: Path | None) -> str:
    if html_path is None or not html_path.is_file():
        return ""
    html = html_path.read_text(encoding="utf-8", errors="ignore")
    facts: list = []
    facts_path = html_path.parent / "facts.json"
    if facts_path.is_file():
        try:
            loaded = json.loads(facts_path.read_text(encoding="utf-8"))
            got = loaded.get("Facts") if isinstance(loaded, dict) else loaded
            facts = got if isinstance(got, list) else []
        except (OSError, json.JSONDecodeError):
            facts = []
    snippets = snippets_for(html, facts)
    if not snippets:
        return ""
    logger.info("数字抽查：%s 处", len(snippets))
    body = search_only(api, spot_check_prompt_for(snippets))
    text = output_text(body)
    out = html_path.parent / "url_check.json"
    try:
        parsed = json.loads(text[text.find("{"):text.rfind("}") + 1])
    except (json.JSONDecodeError, ValueError):
        parsed = {"mismatches": [], "unread": [], "raw": text[:2000]}
    out.write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
    mismatches = parsed.get("mismatches") or []
    hard = [item for item in mismatches if item.get("field", "value") == "value"]
    soft = [item for item in mismatches if item.get("field", "value") != "value"]
    if soft:
        logger.warning("口径类不一致（只留档不回送）：%s",
                       "；".join(f"{item.get('fact_id')} {item.get('field')}" for item in soft[:8]))
    if not hard:
        return ""
    lines = [f"- {item.get('fact_id')}：{item.get('note')}" for item in hard[:12]]
    return ("【数字抽查不一致】不要改用网上的新数字。改回事实中的原句，或删掉该句：\n"
            + "\n".join(lines))
