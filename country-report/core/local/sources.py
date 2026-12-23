"""按快照发现原文、按内容去重，生产流程始终保留全文和原始行号。"""

from __future__ import annotations

import hashlib
import json
import logging
from collections import Counter
from pathlib import Path

from ..config import intake_dir, profile_value, snapshot_dir

logger = logging.getLogger(__name__)

BATCH_BYTES = 400 * 1024          # 每批目标上限


def read_manifest(doc_dir: Path) -> dict:
    """读同目录的 ``manifest.json``；缺失或损坏时返回空 dict。

    下载时记录的 URL 和来源角色用于核对底账。
    """
    mf = doc_dir / "manifest.json"
    if not mf.is_file():
        return {}
    try:
        return json.loads(mf.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def dedupe(files: list[Path]) -> tuple[list[tuple[Path, list[Path]]], dict]:
    """按内容 sha256 去重。

    同内容只保留一份（优先留体积大、目录名字典序靠前的）。返回
    ``[(保留文件, [被丢弃的同内容文件…]), …]`` 与给计划留痕用的统计。
    """
    groups: dict[str, list[Path]] = {}
    for path in files:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        groups.setdefault(digest, []).append(path)

    kept: list[tuple[Path, list[Path]]] = []
    dupes: dict[str, str] = {}
    for paths in groups.values():
        paths.sort(key=lambda p: (-p.stat().st_size, p.parent.name))
        kept.append((paths[0], paths[1:]))
        for extra in paths[1:]:
            dupes[extra.parent.name] = paths[0].parent.name
    return kept, {"files": len(files), "unique": len(kept), "duplicates": dupes}


def plan_batches(kept: list[tuple[Path, list[Path]]]) -> list[dict]:
    """按 :data:`BATCH_BYTES` 装箱，超大文件交给取证阶段按原始行号分块。

    计划按原文件字节数装箱，取证时按原始行号分块。
    """
    batches: list[dict] = []
    current: list[dict] = []
    size = 0

    for path, _ in sorted(kept, key=lambda kv: -kv[0].stat().st_size):
        mode = "full"
        payload = path.stat().st_size
        meta = read_manifest(path.parent)
        item = {
            "name": f"{path.parent.name}.txt",
            "source_id": path.parent.name,   # 作为台账 source_id，上下游统一
            "path": str(path),
            "mode": mode,
            "bytes": payload,
            "url": meta.get("url"),
            "form": meta.get("form"),        # 来源角色（statute / guidance / regulator / court）
        }
        if current and size + payload > BATCH_BYTES:
            batches.append({"items": current, "bytes": size})
            current, size = [], 0
        current.append(item)
        size += payload

    if current:
        batches.append({"items": current, "bytes": size})
    return batches


def ledger_for(country: str, plan: dict) -> dict:
    """取成稿用的来源底账：优先使用选定快照的底账，其次读取工作区底账。

    兼容来源数组和包含 sources 的对象，缺少底账时从计划合成。
    """
    path = intake_dir(country) / "ledger_sources.json"
    snapshot_ledger = False
    local = snapshot_dir(country) / "ledger_sources.json"
    if local.is_file():
        path = local
        snapshot_ledger = True
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                return {"country": country, "as_of": plan.get("as_of"), "sources": loaded}
            if loaded.get("sources"):
                if snapshot_ledger:
                    loaded["download_as_of"] = loaded.get("as_of")
                    loaded["as_of"] = plan["as_of"]
                return loaded
        except (OSError, json.JSONDecodeError):
            raise ValueError(f"底账损坏 {path}")
    rows = []
    seen: set[str] = set()
    for batch in plan.get("batches") or []:
        for item in batch.get("items") or []:
            sid = item.get("source_id")
            if not sid or sid in seen:
                continue
            seen.add(sid)
            rows.append({
                "s": f"S{len(rows) + 1:02d}",
                "source_id": sid,
                "title": "",
                "url": item.get("url"),
                "role": item.get("form") or "",
                "family": "",
                "date": None,
                "jurisdiction": country,
                "status": "downloaded",
            })
    return {"country": country, "as_of": plan.get("as_of"), "sources": rows, "not_searched": []}


def resolve_snapshot(country: str, as_of: str) -> Path:
    """读取该国当前下载快照。截止日写在底账里，不按日期挑选目录。

    底账截止日晚于报告截止日时硬停。没有可用正文时硬停。
    """
    import datetime as _dt
    try:
        cutoff = _dt.date.fromisoformat(as_of)
    except ValueError:
        raise SystemExit(f"{country} 的截止日期不是 ISO 日期：{as_of!r}") from None
    root = snapshot_dir(country)
    files = sorted(root.glob("*/extracted.txt")) if root.is_dir() else []
    if not files:
        dated = []
        if root.is_dir():
            for path in root.iterdir():
                if not path.is_dir():
                    continue
                try:
                    _dt.date.fromisoformat(path.name)
                except ValueError:
                    continue
                dated.append(path.name)
        extra = ""
        if dated:
            extra = f"。发现旧日期目录 {', '.join(sorted(dated))}，请先把内容上移到 {root}"
        raise SystemExit(f"找不到 {country} 的当前下载快照：{root}{extra}")
    ledger = root / "ledger_sources.json"
    if ledger.is_file():
        try:
            recorded = str(json.loads(ledger.read_text(encoding="utf-8")).get("as_of") or "")
        except (OSError, json.JSONDecodeError):
            raise ValueError(f"底账损坏 {ledger}") from None
        if recorded:
            try:
                snap_day = _dt.date.fromisoformat(recorded)
            except ValueError:
                raise SystemExit(f"{country} 快照底账截止日期不是 ISO 日期：{recorded!r}") from None
            if snap_day > cutoff:
                raise SystemExit(
                    f"{country} 当前快照截止日 {recorded} 晚于报告截止日 {as_of}。"
                    "请先归档或恢复不晚于截止日的快照。"
                )
    return root


def reuse_historical_snapshot(country: str, as_of: str) -> Path | None:
    """全链下载前的快照选择（method.md 5.2）。

    截止日等于运行日时返回 None，由调用方更新当前快照。
    截止日早于运行日时复用当前快照；底账截止日晚于报告截止日或没有可用快照则硬停。
    """
    import datetime as _dt
    today = _dt.date.today().isoformat()
    if as_of >= today:
        return None
    try:
        chosen = resolve_snapshot(country, as_of)
    except SystemExit as exc:
        raise SystemExit(
            f"{country} 的截止日 {as_of} 早于运行日 {today}，且没有可用的当前下载快照。"
            "历史报告复用当前快照，且快照底账截止日不得晚于报告截止日。"
            "不写 default_as_of 时截点取运行日；需要旧版原文时先恢复已归档快照，再用 make_report 取证。"
        ) from exc
    logger.info("截点 %s 早于运行日 %s，复用当前快照 %s，跳过本轮下载", as_of, today, chosen)
    return chosen


def discover(country: str, as_of: str | None) -> dict:
    """扫描原文、去重、切批，返回可直接执行的计划。

    不依赖任何已有文件——每次运行重新发现，避免用到过期的
    ``sources.plan.json``。计划落盘只作审计留痕（见 :func:`save_plan`）。
    快照目录经 :func:`resolve_snapshot` 解析为该国当前快照。
    """
    if not as_of:
        raise SystemExit(f"没有 {country} 的截止日期，无法分批取证")
    root = resolve_snapshot(country, as_of)
    files = sorted(root.glob("*/extracted.txt"))
    ledger = root / "ledger_sources.json"
    if ledger.is_file():
        meta = json.loads(ledger.read_text(encoding="utf8"))
        if meta.get("country") != country:
            raise ValueError("快照国家不匹配")
        active = {row["source_id"]: row["url"] for row in meta["sources"]
                  if row["status"] == "downloaded"}
        files = [p for p in files if p.parent.name in active]
        if len(files) != len(active):
            raise ValueError("快照清单对应的正文缺失")
        for path in files:
            doc = read_manifest(path.parent)
            if doc.get("read_status") != "extracted" or doc.get("url") != active[path.parent.name]:
                raise ValueError(f"{path.parent.name} 原文与快照清单不一致")
    if not files:
        raise SystemExit(f"找不到原文：{root}")

    kept, stats = dedupe(files)
    plan = {"country": country, "as_of": as_of, "snapshot": country,
            "stats": stats, "batches": plan_batches(kept)}

    logger.info("原文 %s 份，去重后 %s 份，%s 批", stats["files"], stats["unique"], len(plan["batches"]))
    for name, origin in stats["duplicates"].items():
        logger.info("重复：%s 与 %s 同内容", name, origin)
    for i, batch in enumerate(plan["batches"], 1):
        names = "、".join(item["source_id"] for item in batch["items"])
        logger.info("批 %s: %s 份 %3d KB %s", i, len(batch["items"]), batch["bytes"] // 1024, names)
    return plan


def save_plan(plan: dict) -> Path:
    """把计划写到 ``datas/workspaces/<国家>/04_intake/sources.plan.json``，只作审计留痕。"""
    out = intake_dir(plan["country"])
    out.mkdir(parents=True, exist_ok=True)
    path = out / "sources.plan.json"
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def coverage_from_facts(plan: dict, fact_jsons: list[Path], sources: dict | None = None) -> dict:
    """统计每个来源产出了多少条事实，供 ``coverage.json`` 与配额核对。

    用途：回答「哪几份原文其实没被读」。曾出现 17/31 个来源 0 事实而报告
    完全看不出来——这份覆盖率是唯一能暴露该问题的产物。
    """
    counts: Counter[str] = Counter()
    for path in fact_jsons:
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        items = loaded.get("Facts") if isinstance(loaded, dict) else loaded
        for fact in items if isinstance(items, list) else []:
            counts[str(fact.get("source_id"))] += 1

    rows = []
    for batch in plan.get("batches") or []:
        for item in batch.get("items") or []:
            sid = item.get("source_id") or item["name"].removesuffix(".txt")
            row = {"source_id": sid, "facts": counts.get(sid, 0), "mode": item["mode"]}
            if not row["facts"]:
                source = (sources or {}).get(sid) or {}
                reasons = [d.get("gap") for d in source.get("audit") or [] if d.get("gap")]
                row["gap"] = reasons[0] if reasons else (
                    "未能取得正文" if source.get("status") == "gap" else "已读材料未抽出事实")
            rows.append(row)
    return {
        "sources": rows,
        "with_facts": sum(1 for r in rows if r["facts"]),
        "total": len(rows),
        "facts_total": sum(counts.values()),
    }


def default_as_of(country: str) -> str:
    """默认截止日期（method.md 6.1）：档案 ``default_as_of`` 不写 = 取运行日；
    显式写过去日期 = 复用该截点及之前的已有快照，**写未来日期直接报错**
    （P19 机器防线：名义截点晚于数据实际截点属缺陷，报告只能披露兜底）。
    """
    import datetime as _dt
    today = _dt.date.today().isoformat()
    value = profile_value(country, "default_as_of")
    if not value:
        logger.info("%s 档案未写 default_as_of，取运行日 %s", country, today)
        return today
    try:
        _dt.date.fromisoformat(value)
    except ValueError:
        raise SystemExit(f"{country} 的 default_as_of 不是 ISO 日期：{value!r}") from None
    if value > today:
        raise SystemExit(f"{country} 的 default_as_of 是未来日期 {value}（今天 {today}）："
                         "名义截点不得晚于数据实际截点（method.md 6.1，problems.md P19）")
    return value
