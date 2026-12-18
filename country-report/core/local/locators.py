"""定位回查：台账 Facts 的 ``quote`` 是否出现在原文 ``locator`` 附近。

为什么需要这一步
----------------
成稿阶段不再读原文，``check_report.py`` 只读 HTML 与台账、不解析 locator；
摘要文件曾按摘要内行号记录定位（L830 vs 全文 L2497），没有任何环节能发现。
本模块在 E 阶段做**确定性**回查：每条事实的 quote 在本地 ``datas/raw-data`` 原文里
全文搜索。原文里找不到，或命中行与 locator 偏差超过容忍度，列入修正清单。
过短 quote、页码 locator、来源文件缺失只留痕。纯文本匹配，不走模型。

输出两处：控制台一行统计；``datas/workspaces/<国家>/04_intake/locator_check.json`` 全量留痕；
返回值是给 E 阶段回送的失败项文本（空串 = 全部通过）。
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from ..config import intake_dir

logger = logging.getLogger(__name__)

TOL_LINES = 2          # 命中行相对 locator 区间的容忍行数
MIN_QUOTE = 12         # 归一化后短于此长度的 quote 不定位（太短会误命中）
MAX_LISTED = 20        # 回送文本最多列几条，避免撑爆修正 prompt

_LOC = re.compile(r"^L\s*(\d+)(?:\s*[–—-]\s*L?(\d+))?")
_LINE_PREFIX = re.compile(r"(^|\n)\s*\d{1,5}\s*\|\s*")   # 摘要行首行号，模型可能抄进 quote


def _norm_lines(text: str) -> str:
    """逐行折叠空白后用 ``\\n`` 连接；quote 与原文走同一口径，跨行 quote 也能命中。

    只按 ``\\n`` 分行，不用 ``splitlines``——后者把 \\u2028 等 Unicode 换行符
    也算行尾，行号会比编辑器/模型看到的多出几行（BAT 产品页实测偏移 4 行）。
    """
    return "\n".join(re.sub(r"\s+", " ", ln).strip() for ln in text.split("\n"))


def _source_paths(plan: dict) -> dict[str, str]:
    """``source_id → 本地 extracted.txt``。被去重丢弃的来源映射到保留的那份。"""
    paths = {item["source_id"]: item["path"]
             for batch in plan.get("batches") or []
             for item in batch.get("items") or []}
    for dropped, kept in ((plan.get("stats") or {}).get("duplicates") or {}).items():
        if kept in paths:
            paths[dropped] = paths[kept]
    return paths


class _Checker:
    def __init__(self, plan: dict):
        self.paths = _source_paths(plan)
        self._cache: dict[str, str] = {}

    def find_lines(self, source_id: str, quote: str) -> list[int] | None:
        """返回 quote 在原文里的全部 1 起始命中行号。

        ``None`` 表示无法判定（来源缺失、文件读不到、quote 过短），调用方只留痕。
        空列表表示原文已查到、quote 不在其中。

        同一段原文常在概要、附注重复出现，只取首次命中会把落在后续
        出现位置的正确 locator 误判为不符——必须收集全部命中再判定。
        """
        path = self.paths.get(source_id)
        if not path:
            return None
        if path not in self._cache:
            try:
                self._cache[path] = _norm_lines(
                    Path(path).read_text(encoding="utf-8", errors="ignore"))
            except OSError:
                self._cache[path] = ""
        joined = self._cache[path]
        if not joined:
            return None
        cleaned = _LINE_PREFIX.sub(r"\1", quote or "")
        needle = _norm_lines(cleaned)
        if len(needle) < MIN_QUOTE:
            return None
        hits: list[int] = []
        pos = joined.find(needle)
        while pos >= 0:
            hits.append(joined.count("\n", 0, pos) + 1)
            pos = joined.find(needle, pos + 1)
        return hits


def check_locators(plan: dict, ledger_path: Path) -> str:
    """回查全部 Facts，返回可回送的失败项文本；全部通过返回空串。

    页码 locator、过短 quote、来源文件缺失只留痕。quote 在原文中找不到，
    以及命中行偏离 locator，都计入不符。
    """
    try:
        loaded = json.loads(ledger_path.read_text(encoding="utf-8"))
        facts = loaded.get("Facts") if isinstance(loaded, dict) else loaded
        facts = facts or []
    except (OSError, json.JSONDecodeError):
        return ""

    checker = _Checker(plan)
    mismatches: list[dict] = []
    checked = skipped = 0
    for f in facts:
        if not isinstance(f, dict):
            continue
        locator, quote = str(f.get("locator") or ""), str(f.get("quote") or "")
        m = _LOC.match(locator)
        if not m or not quote:
            skipped += 1
            continue
        start, end = int(m.group(1)), int(m.group(2) or m.group(1))
        hits = checker.find_lines(str(f.get("source_id") or ""), quote)
        if hits is None:
            skipped += 1
            continue
        checked += 1
        if hits and any(start - TOL_LINES <= h <= end + TOL_LINES for h in hits):
            continue
        nearest = min(hits, key=lambda h: min(abs(h - start), abs(h - end))) if hits else None
        mismatches.append({"fact_id": f.get("fact_id"), "source_id": f.get("source_id"),
                           "locator": locator, "actual_line": nearest})

    logger.info("定位回查：%s 条可查，不符 %s 条%s", checked, len(mismatches),
                f"，跳过 {skipped} 条（页码/短 quote/来源缺失）" if skipped else "")

    audit = intake_dir(plan.get("country", "")) / "locator_check.json"
    audit.parent.mkdir(parents=True, exist_ok=True)
    audit.write_text(json.dumps({"checked": checked, "skipped": skipped,
                                 "mismatches": mismatches},
                                ensure_ascii=False, indent=2), encoding="utf-8")

    if not mismatches:
        return ""
    lines = []
    for m in mismatches[:MAX_LISTED]:
        if m["actual_line"] is None:
            lines.append(f"- `{m['fact_id']}`｜{m['source_id']}｜locator={m['locator']}，"
                         "quote 不在原文中 → 删掉该句，或改回原文里的连续句子")
        else:
            lines.append(f"- `{m['fact_id']}`｜{m['source_id']}｜locator={m['locator']}，"
                         f"quote 最近命中 L{m['actual_line']} → 只改 facts.json 的 locator 为该行号")
    more = f"\n（共 {len(mismatches)} 条，仅列前 {MAX_LISTED} 条）" \
        if len(mismatches) > MAX_LISTED else ""
    return ("【定位回查不符】下列事实的 quote 与原文对不上。"
            "只改 facts.json 的 locator，或删掉该句。sref 的编号和 URL 不要改：\n"
            + "\n".join(lines) + more)
