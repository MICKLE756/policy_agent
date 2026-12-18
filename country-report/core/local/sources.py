"""原文发现、去重、切批，以及取证计划的落盘。

这是「A 阶段」的全部内容：把 ``datas/raw-data/<国家>/<截点>/*/extracted.txt``
整理成可直接投喂的计划。

为什么不一次性把原文全给模型
---------------------------
一国政策的原文是几十份法案、条例与主管机关文件，单次调用读不完，模型
只能挑几份最容易摘的，结果专题章节没有料。切批后每批不超过
:data:`BATCH_BYTES`。

去重的必要性
------------
同一文件可能被抓两次（不同入口指向同一文本）。不去重会让模型对同一段
文字重复抽取，白占上下文。

摘要的取舍
----------
单文件超过 :data:`DIGEST_OVER`（多为合并法典或长法案）时先做「条款结构
摘要」：保留条款号行、义务关键词行与含数字行，**并额外保留它前面一
行**——条款标题和正文常分处两行，少了标题，模型就不知道这条义务属于
哪个条款。政策文本不能只按「含数字行」裁剪：义务、禁令、定义、生效日
常常没有数字，只留含数字行会把法规正文摘没。
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections import Counter
from pathlib import Path

from ..config import RAW_ROOT, intake_dir, profile_value

logger = logging.getLogger(__name__)

BATCH_BYTES = 400 * 1024          # 每批目标上限
DIGEST_OVER = 600 * 1024          # 单文件超过此值才做摘要（合并法典 / 长法案）
DIGEST_MARK = "［条款结构摘要，行首为全文行号］"    # 超大批次的摘要前缀

# 条款号与结构行：§、Section、Article、Chapter 等标题，以及 (a)/(1)/(iv) 款项目
LEGAL_STRUCT = re.compile(
    r"^\s*(§|section|sec\.|article|chapter|part|subchapter|division|title|appendix|annex)\b"
    r"|^\s*\([a-z0-9ivxl]{1,4}\)",
    re.IGNORECASE,
)
# 义务与要件关键词：禁令、义务、定义、生效、罚则、许可、税费等常无数字的行
LEGAL_KEYWORD = re.compile(
    r"\b(shall|must|prohibit|unlawful|require|means|effective|penalt|fine|licen[cs]|regist"
    r"|tax|fee|defin|enforce|restrict|exempt)\w*",
    re.IGNORECASE,
)


def read_manifest(doc_dir: Path) -> dict:
    """读同目录的 ``manifest.json``；缺失或损坏时返回空 dict。

    抓取层落盘时把原始 URL 与 form 记在这个文件里。容器不能联网，模型
    无从得知文档地址，报告要给出可点的原始来源只能靠这里带下去的 url。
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


def digest_text(text: str) -> str:
    """把大文件压成「条款结构 + 义务关键词 + 含数字行 + 上一行上下文」。

    法规正文的义务、禁令、定义、生效日常常没有数字，只留含数字行会把
    正文摘没；因此保留三类行：条款结构行（§/Section/Chapter/(a)/(1)，
    不限长度）、义务关键词行与含数字行（这两类要求长度，避开页码与
    孤字噪声）。上一行上下文同样保留：条款标题和正文常分处两行。

    行号前缀（``2497| …``）让模型记下的 locator 直接对应交付的
    ``extracted.txt`` 行号——摘要丢行后位置会重排，曾导致台账定位
    与原文对不上（L830 vs 实际 L2497）。
    """
    lines = text.splitlines()
    keep: list[str] = []
    last = -2                              # 上一条保留行的原始下标
    for i, line in enumerate(lines):
        structural = bool(LEGAL_STRUCT.match(line)) and len(line.strip()) >= 3
        substantive = len(line.strip()) > 20 and (
            bool(re.search(r"\d", line)) or bool(LEGAL_KEYWORD.search(line))
        )
        if structural or substantive:
            if i and last != i - 1:
                keep.append(f"{i}| {lines[i - 1]}")
            keep.append(f"{i + 1}| {line}")
            last = i
    return "\n".join(keep) if keep else text


def _wrap(raw: str, mode: str) -> str:
    """按 mode 包一层摘要前缀。上传与字节数计算共用这一个口径。"""
    return DIGEST_MARK + "\n" + digest_text(raw) if mode == "digest" else raw


def prepare_text(path: Path) -> tuple[str, str]:
    """读文件并判断是否需要摘要，返回 ``(要上传的文本, mode)``。

    这是「原文 → 上传内容」的唯一实现，切批算字节数和真正上传都调它，
    保证两处一致（曾分开实现过，导致计划里的字节数与实际内容对不上）。
    """
    raw = path.read_text(encoding="utf-8", errors="ignore")
    mode = "digest" if len(raw.encode("utf-8")) > DIGEST_OVER else "full"
    return _wrap(raw, mode), mode


def source_text(item: dict) -> str:
    """按计划里的 ``mode`` 读出要上传的文本。

    以计划记录的 mode 为准：阈值若在两次运行之间改动过，仍保持当时的版本。
    """
    raw = Path(item["path"]).read_text(encoding="utf-8", errors="ignore")
    return _wrap(raw, item["mode"])


def plan_batches(kept: list[tuple[Path, list[Path]]]) -> list[dict]:
    """按 :data:`BATCH_BYTES` 装箱，大文件先摘要。

    从大到小排序，让超大文件各自独占一批，小文件在最后拼满。每批的
    ``bytes`` 由 :func:`prepare_text` 的实际内容算出，与上传字节数一致。
    """
    batches: list[dict] = []
    current: list[dict] = []
    size = 0

    for path, _ in sorted(kept, key=lambda kv: -kv[0].stat().st_size):
        data, mode = prepare_text(path)
        payload = len(data.encode("utf-8"))
        meta = read_manifest(path.parent)
        item = {
            "name": f"{path.parent.name}.txt",
            "source_id": path.parent.name,   # 作为台账 source_id，上下游统一
            "path": str(path),
            "mode": mode,
            "bytes": payload,
            "url": meta.get("url"),          # 原始地址，容器内拿不到，靠它传下去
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
    """取成稿用的来源底账：优先读下载阶段预生成的 ``04_intake/ledger_sources.json``。

    容器不能联网，模型无从得知文档地址，S 编号与 URL 只能靠这张底账带下去；
    模型自己编号会幻觉。底账缺失时（旧数据目录）从计划合成等量行，
    S 编号按来源在计划里首次出现的顺序分配，保证成稿仍只引已下载来源。
    """
    path = intake_dir(country) / "ledger_sources.json"
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if loaded.get("sources"):
                return loaded
        except (OSError, json.JSONDecodeError):
            logger.warning("底账损坏，改用计划合成：%s", path)
    rows = []
    seen: set[str] = set()
    for batch in plan.get("batches") or []:
        for item in batch.get("items") or []:
            sid = item.get("source_id")
            if not sid or sid in seen or not item.get("url"):
                continue
            seen.add(sid)
            rows.append({
                "s": f"S{len(rows) + 1:02d}",
                "source_id": sid,
                "title": "",
                "url": item["url"],
                "role": item.get("form") or "",
                "family": "",
                "date": None,
                "jurisdiction": country,
                "status": "downloaded",
            })
    return {"country": country, "as_of": plan.get("as_of"), "sources": rows, "not_searched": []}


def resolve_snapshot(country: str, as_of: str) -> Path:
    """快照解析（method.md 5.2 方案 A）：取 ≤ as_of 的最新下载快照目录。

    日期目录名只记实际下载日，不承担截点语义——改 as_of、跨天补跑
    不再需要改名或 junction。精确同名优先；其余按 ISO 日期解析比较，
    非日期目录名（如 _archive）不参与。没有可用快照硬停。
    """
    import datetime as _dt
    base = RAW_ROOT / country
    exact = base / as_of
    if exact.is_dir():
        return exact
    try:
        cutoff = _dt.date.fromisoformat(as_of)
    except ValueError:
        raise SystemExit(f"{country} 的截止日期不是 ISO 日期：{as_of!r}") from None
    candidates: list[tuple[_dt.date, Path]] = []
    if base.is_dir():
        for path in base.iterdir():
            if not path.is_dir():
                continue
            try:
                day = _dt.date.fromisoformat(path.name)
            except ValueError:
                continue
            if day <= cutoff:
                candidates.append((day, path))
    if not candidates:
        raise SystemExit(f"找不到 {country} 在 {as_of} 当天或之前的下载快照：{base}")
    candidates.sort(key=lambda kv: kv[0])
    chosen = candidates[-1][1]
    if chosen.name != as_of:
        logger.info("快照解析：as_of=%s → 下载快照 %s（≤ 截点最新）", as_of, chosen.name)
    return chosen


def discover(country: str, as_of: str | None) -> dict:
    """扫描原文、去重、切批，返回可直接执行的计划。

    不依赖任何已有文件——每次运行重新发现，避免用到过期的
    ``sources.plan.json``。计划落盘只作审计留痕（见 :func:`save_plan`）。
    快照目录经 :func:`resolve_snapshot` 解析（≤ as_of 最新），不要求精确同名。
    """
    if not as_of:
        raise SystemExit(f"没有 {country} 的截止日期，无法分批取证")
    root = resolve_snapshot(country, as_of)
    files = sorted(root.glob("*/extracted.txt"))
    if not files:
        raise SystemExit(f"找不到原文：{root}")

    kept, stats = dedupe(files)
    plan = {"country": country, "as_of": as_of, "snapshot": root.name,
            "stats": stats, "batches": plan_batches(kept)}

    logger.info("原文 %s 份，去重后 %s 份，%s 批", stats["files"], stats["unique"], len(plan["batches"]))
    for name, origin in stats["duplicates"].items():
        logger.info("重复：%s 与 %s 同内容", name, origin)
    for i, batch in enumerate(plan["batches"], 1):
        names = "、".join(item["source_id"] for item in batch["items"])
        modes = {item["mode"] for item in batch["items"]}
        logger.info("批 %s: %s 份 %3d KB%s｜%s", i, len(batch["items"]), batch["bytes"] // 1024,
                    "（含摘要）" if "digest" in modes else "", names)
    return plan


def save_plan(plan: dict) -> Path:
    """把计划写到 ``datas/workspaces/<国家>/04_intake/sources.plan.json``，只作审计留痕。"""
    out = intake_dir(plan["country"])
    out.mkdir(parents=True, exist_ok=True)
    path = out / "sources.plan.json"
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def coverage_from_facts(plan: dict, fact_jsons: list[Path]) -> dict:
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
            rows.append({"source_id": sid, "facts": counts.get(sid, 0), "mode": item["mode"]})
    return {
        "sources": rows,
        "with_facts": sum(1 for r in rows if r["facts"]),
        "total": len(rows),
        "facts_total": sum(counts.values()),
    }


def default_as_of(country: str) -> str:
    """默认截止日期（method.md 6.1）：档案 ``default_as_of`` 不写 = 取运行日；
    显式写日期 = 钉住既有数据截点（分步跨天补跑用），**写未来日期直接报错**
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
