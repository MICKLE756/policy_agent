"""按地址清单本机下载。PDF 在本机抽成文本。同一 URL 已经抽出正文的文件跳过。"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from ..config import intake_dir, snapshot_dir
from .addresses import load_addresses
from .fetch import http_get, usable_text, write_document

logger = logging.getLogger(__name__)


def _existing_hash(folder: Path, url: str) -> str | None:
    manifest = folder / "manifest.json"
    text = folder / "extracted.txt"
    if not manifest.is_file() or not text.is_file():
        return None
    try:
        meta = json.loads(manifest.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    if meta.get("url") != url or meta.get("read_status") != "extracted":
        return None
    try:
        body = text.read_text(encoding="utf-8")
    except OSError:
        return None
    if not usable_text(body):
        return None
    return str(meta.get("sha256") or "")


def _write_ledger(country: str, as_of: str, listing: dict, gaps: list[dict]) -> Path:
    """下载后预生成来源底账 ``04_intake/ledger_sources.json``。

    S 编号按地址清单顺序稳定分配，成稿阶段的引文编号与 URL 只能照抄它——
    status 记 downloaded/gap，gap 条目
    在报告底账里标注「未能取得正文」。not_searched 原样带入，供研究边界。
    """
    gap_ids = {str(gap["source_id"]) for gap in gaps}
    rows = []
    for index, item in enumerate(listing.get("sources") or [], 1):
        source_id = str(item["source_id"])
        rows.append({
            "s": f"S{index:02d}",
            "source_id": source_id,
            "title": str(item.get("title") or ""),
            "url": str(item["url"]),
            "role": str(item.get("role") or ""),
            "family": str(item.get("family") or ""),
            "date": item.get("date"),
            "jurisdiction": str(item.get("jurisdiction") or country),
            "status": "gap" if source_id in gap_ids else "downloaded",
        })
    payload = {
        "country": country,
        "as_of": as_of,
        "sources": rows,
        "not_searched": listing.get("not_searched") or [],
    }
    path = intake_dir(country) / "ledger_sources.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("来源底账 %s 项（缺口 %s），写入 %s", len(rows), len(gap_ids), path)
    return path


def download_sources(country: str, as_of: str) -> dict:
    """按地址清单下载到该国当前快照目录。截止日只进底账，不作为目录名。"""
    listing = load_addresses(country)
    root = snapshot_dir(country)
    root.mkdir(parents=True, exist_ok=True)
    saved = skipped = 0
    gaps = []
    if listing.get("country", country) != country or listing.get("as_of", as_of) != as_of:
        raise SystemExit("地址清单国家或截止日不匹配，请重新投影地址")
    ids = [str(row["source_id"]) for row in listing["sources"]]
    if len(set(k.casefold() for k in ids)) != len(ids) or any(
            not k or Path(k).name != k or k in (".", "..") or (root / k).resolve().parent != root.resolve()
            for k in ids):
        raise SystemExit("地址清单含重复或无效来源编号")
    for item in listing.get("sources") or []:
        source_id = str(item["source_id"])
        url = str(item["url"])
        folder = root / source_id
        if _existing_hash(folder, url):
            skipped += 1
            logger.info("已有且跳过 %s", source_id)
            continue
        data = http_get(url)
        if not data:
            gaps.append({"source_id": source_id, "url": url, "reason": "没有得到可用文本"})
            logger.warning("下载失败 %s", url)
            continue
        result = write_document(
            folder, doc_id=source_id, url=url,
            form=str(item.get("role") or "statute"), as_of=as_of, data=data,
        )
        if result["status"] != "extracted":
            reason = "正文过短或页面未渲染" if (result.get("text") or "").strip() else "正文无法抽出"
            gaps.append({"source_id": source_id, "url": url, "reason": reason})
            continue
        saved += 1
    gap_path = intake_dir(country) / "download_gaps.json"
    gap_path.parent.mkdir(parents=True, exist_ok=True)
    gap_path.write_text(json.dumps(gaps, ensure_ascii=False, indent=2), encoding="utf-8")
    ledger = _write_ledger(country, as_of, listing, gaps)
    # Only the current listing belongs to this download, even on a same-day rerun.
    pending = root / "ledger_sources.json.tmp"
    pending.write_bytes(ledger.read_bytes())
    pending.replace(root / "ledger_sources.json")
    logger.info("新下载 %s，跳过 %s，缺口 %s", saved, skipped, len(gaps))
    if saved == 0 and skipped == 0:
        raise SystemExit(f"没有可用原文：{root}")
    return {"saved": saved, "skipped": skipped, "gaps": gaps}
