"""取证 → 成稿 → 容器外核对 → 有限次修正。阶段之间用文件交接。"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from ..config import SKILL_DIR, intake_dir, report_dir, workspace_for
from ..local.locators import check_locators
from ..local.sources import coverage_from_facts, discover, ledger_for, save_plan, source_text
from ..local.verify import check_reports_detail
from ..remote.api import Api
from ..remote.respond import analyze, output_text
from ..remote.transfer import download_files, upload_texts
from .prompts import chapter_prompt_for, draft_prompt_for, fix_prompt_for, intake_prompt_for
from .urlcheck import run_spot_check

logger = logging.getLogger(__name__)

MAX_FIX_ATTEMPTS = 3


def _count_facts(said: str) -> int:
    match = re.search(r"(\d+)\s*条", said)
    return int(match.group(1)) if match else 0


def run_intake(api: Api, container_id: str, country: str, as_of: str, plan: dict) -> list[str]:
    by_id = {row.get("source_id"): row for row in (ledger_for(country, plan).get("sources") or [])}
    files: list[str] = []
    total = 0
    for index, batch in enumerate(plan["batches"], 1):
        batch["index"] = index
        uploads = [(f"b{index:02d}-{item['name']}", source_text(item)) for item in batch["items"]]
        remote_paths = upload_texts(api, container_id, uploads)
        for item, remote in zip(batch["items"], remote_paths):
            item["remotepath"] = remote
            item["family"] = str((by_id.get(item["source_id"]) or {}).get("family") or "")
        logger.info("取证批 %s/%s：%s 份", index, len(plan["batches"]), len(batch["items"]))
        body = analyze(api, container_id, intake_prompt_for(country, as_of, batch, total))
        total += _count_facts(output_text(body))
        files.append(f"/mnt/data/facts.{index:02d}.json")
    return files


def _html_of(saved: list[Path]) -> Path | None:
    htmls = [path for path in saved if path.suffix.lower() == ".html"]
    return htmls[0] if htmls else None


def facts_integrity_note(facts_dir: Path, merged_path: Path) -> str:
    """合并对账（method.md 5.4）：容器输出的合并 facts.json 按 fact_id 与输入批次对账。

    输入批次（``facts_dir`` 下 facts.*.json 并集）是全部机检门禁触发基数的权威
    来源（教训：UK 首轮 2676 进 2673 出，静默丢 3 条后密度门基数跟着缩）。缺条/
    多条都给可回送文本（缺条只许从输入批次原样补回、多条删除），全部一致返回
    空串；批次或合并件缺席时不查（返回空串）。
    """
    batches = sorted(facts_dir.glob("facts.*.json"))
    if not batches or not merged_path.is_file():
        return ""
    input_ids: dict[str, str] = {}
    for batch in batches:
        loaded = json.loads(batch.read_text(encoding="utf-8"))
        items = loaded.get("Facts") if isinstance(loaded, dict) else loaded
        for item in items or []:
            fid = str(item.get("fact_id") or "").strip()
            if fid:
                input_ids.setdefault(fid, batch.name)
    try:
        loaded = json.loads(merged_path.read_text(encoding="utf-8"))
        merged = loaded.get("Facts") if isinstance(loaded, dict) else loaded
        merged_ids = {str(item.get("fact_id") or "").strip() for item in merged or []}
    except (OSError, json.JSONDecodeError):
        return "【合并对账】输出的 facts.json 无法解析：重新输出，只做合并，不改写条目。"
    missing = sorted(set(input_ids) - merged_ids)
    extra = sorted(merged_ids - set(input_ids))
    if not missing and not extra:
        return ""
    parts = []
    if missing:
        parts.append(f"缺 {len(missing)} 条（{'、'.join(missing[:20])}）："
                     "从上传的批次文件原样补回（quote/locator 不改写）")
    if extra:
        parts.append(f"多出输入批次没有的 {len(extra)} 条（{'、'.join(extra[:20])}）：删除")
    return (f"【合并对账不符】输入 {len(input_ids)} 条／输出 {len(merged_ids)} 条——"
            + "；".join(parts))


def run_intake_phase(api: Api, container_id: str, country: str,
                     as_of: str) -> tuple[dict, list[str], list[Path]]:
    """第 5 步（容器取证）。返回 ``(plan, 容器内 facts 路径, 本地 facts 文件)``。

    本地 facts 落在 ``datas/workspaces/<国家>/04_intake/``（method.md 3.1），
    第 6、7 步（主持层，本机）可读；容器内路径只在本次容器存活期有效，
    第 9 步若换容器须重新上传。
    """
    plan = discover(country, as_of)
    save_plan(plan)
    facts_remote = run_intake(api, container_id, country, as_of, plan)

    dest = intake_dir(country)
    dest.mkdir(parents=True, exist_ok=True)
    download_files(api, container_id, dest, only=(".json",))
    fact_jsons = sorted(dest.glob("facts.*.json"))
    cover = coverage_from_facts(plan, fact_jsons)
    (dest / "coverage.json").write_text(
        json.dumps(cover, ensure_ascii=False, indent=2), encoding="utf-8")
    return plan, facts_remote, fact_jsons


def run_pipeline(api: Api, container_id: str, country: str, as_of: str) -> tuple[dict, list[Path], bool]:
    plan, facts_remote, _fact_jsons = run_intake_phase(api, container_id, country, as_of)
    return run_draft_phase(api, container_id, country, as_of, plan, facts_remote)


# 步9 上传清单中非 facts 文件的角色说明（method.md 5.3：上传清单必须等于只读清单，
# problems.md P7/P20——dossiers 是「重点法规独立档案」唯一数据源、a1 合约摘录必须上链）
_UPLOAD_ROLES = {
    "mi08_run.json": ("第 8 步政策引擎产物（可售矩阵/日历/扩散/暴露度/法规族，"
                      "本轮约束的确定性计算结果，可引用并标注 MI08 引擎；与 facts 引文冲突时以 facts 为准）"),
    "law_dossiers.json": ("第 6 步逐法档案（「重点法规独立档案」板块的唯一数据源："
                          "逐部按其 hard_conditions/key_dates/penalties 展开，不足再以 facts 补）"),
    "a1_bundle.json": "A1 产品结构合约（「合规产品结构」章的形态/结构口径以其为准）",
}


def collect_draft_uploads(country: str, fact_jsons: list[Path]) -> list[tuple[str, str]]:
    """步 9 上传清单：facts 批次 + 引擎 run.json + 逐法档案 + A1 合约（存在即传）。

    run.py 全链与 drivers/draft.py 单跑共用此清单，只留这一条路径。
    """
    ws = workspace_for(country)
    uploads = [(f.name, f.read_text(encoding="utf-8")) for f in fact_jsons]
    for name, path in (
        ("mi08_run.json", ws / "08_engine" / "mi08_run" / "run.json"),
        ("law_dossiers.json", ws / "06_policy-world" / "law_dossiers.json"),
        ("a1_bundle.json", ws / "02_a1" / "a1_bundle.json"),
    ):
        if path.is_file():
            uploads.append((name, path.read_text(encoding="utf-8")))
    return uploads


def draft_upload_notes(uploads: list[tuple[str, str]], remote: list[str], facts_count: int) -> str:
    """按实际上传结果生成成稿提示 extra（容器路径逐字给出）。"""
    notes = []
    for (name, _text), path in zip(uploads[facts_count:], remote[facts_count:]):
        role = _UPLOAD_ROLES.get(name)
        if role:
            notes.append(f"{role}已上传为 {path}。")
    return "\n".join(notes)


def run_draft_phase(api: Api, container_id: str, country: str, as_of: str,
                    plan: dict, facts_remote: list[str],
                    extra: str = "") -> tuple[dict, list[Path], bool]:
    """第 9 步（成稿＋容器外核对＋有限次修正）。

    ``facts_remote`` 必须是 ``container_id`` 这个容器内的路径；``extra`` 是附加给
    成稿模型的说明（如第 8 步 run.json 的可读口径）。容器外核对四道：机检、
    facts 合并对账（method.md 5.4）、行号回查、数字抽查，任一不过都进修正回路。
    """
    logger.info("成稿：只读事实，引文照抄底账")
    result = analyze(api, container_id,
                     draft_prompt_for(country, as_of, facts_remote, ledger_for(country, plan),
                                      extra=extra))
    saved = download_files(api, container_id, report_dir(country), only=(".html", ".json"))

    facts_local = report_dir(country) / "facts.json"
    integrity_note = facts_integrity_note(intake_dir(country), facts_local)
    if integrity_note:
        logger.warning("合并对账不符：输入批次与输出 facts.json 不一致")
    locator_note = check_locators(plan, facts_local) if facts_local.is_file() else "缺少 facts.json"
    spot_note = run_spot_check(api, _html_of(saved))
    had_spot = bool(spot_note)
    code, details = check_reports_detail(saved)
    fixes = 0
    while (code != 0 or integrity_note or locator_note or spot_note) and fixes < MAX_FIX_ATTEMPTS - 1:
        combined = "\n".join(part for part in (details, integrity_note, locator_note, spot_note) if part)
        logger.warning("第 %s 次修正回送", fixes + 1)
        result = analyze(api, container_id, fix_prompt_for(combined))
        fixes += 1
        saved = download_files(api, container_id, report_dir(country), only=(".html", ".json"))
        integrity_note = facts_integrity_note(intake_dir(country), facts_local)
        locator_note = check_locators(plan, facts_local) if facts_local.is_file() else "缺少 facts.json"
        code, details = check_reports_detail(saved)
        spot_note = ""
    if had_spot and fixes:
        logger.info("数字抽查复核")
        spot_note = run_spot_check(api, _html_of(saved))

    ok = code == 0 and not integrity_note and not locator_note and not spot_note
    if not ok:
        logger.error("自检、合并对账、行号回查或数字抽查未通过，保留当前产物")
    return result, saved, ok


# 分章试点的命令名 → 规格文件。整稿成稿仍走 run_draft_phase，这里不替换它。
CHAPTER_BRIEFS = {
    "baseline": "baseline.md",
    "duty": "duty.md",
    "execution": "execution.md",
}
_BRIEF_DIR = SKILL_DIR / "references" / "chapter-briefs"


def load_chapter_brief(name: str) -> tuple[dict, str]:
    """读一章规格。开头 --- 之间是 id、roles、families，其余是提示正文。"""
    path = _BRIEF_DIR / CHAPTER_BRIEFS[name]
    text = path.read_text(encoding="utf-8")
    meta: dict = {"sources": []}
    body = text
    if text.startswith("---"):
        _, front, body = text.split("---", 2)
        for line in front.splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            value = value.strip()
            if value.startswith("["):
                meta[key.strip()] = [item.strip() for item in value.strip("[]").split(",") if item.strip()]
            else:
                meta[key.strip()] = value
    if not meta.get("id"):
        raise SystemExit(f"{path} 缺少 id")
    return meta, body.strip()


def facts_for_sources(fact_jsons: list[Path], source_ids: set[str] | None) -> list[dict]:
    """从取证批次抽出事实。source_ids 为 None 时全留。只留成稿要用的四个字段。"""
    kept: list[dict] = []
    for path in fact_jsons:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        items = loaded.get("Facts") if isinstance(loaded, dict) else loaded
        for item in items or []:
            if not isinstance(item, dict):
                continue
            sid = str(item.get("source_id") or "")
            if source_ids is not None and sid not in source_ids:
                continue
            kept.append({key: item.get(key) for key in ("fact_id", "source_id", "locator", "quote")})
    return kept


_RATE_WORD = re.compile(r"duty|excise|steuer|accise|\btax\b|税", re.I)
_MONEY = re.compile(r"[£€$]\s?\d|\d+(?:[.,]\d+)?\s?(?:pence|cent|cents)")
_VOLUME = re.compile(r"milli(?:litre|liter)|\d+\s*ml\b|毫升", re.I)


def sources_for_brief(rows: list[dict], facts: list[dict], meta: dict) -> set[str]:
    """按规格里的角色和家族从该国底账抽来源。不使用写死的来源编号。"""
    roles = set(meta.get("roles") or [])
    families = set(meta.get("families") or [])
    by_id = {row.get("source_id"): row for row in rows if row.get("source_id")}
    picked: set[str] = set()
    for sid, row in by_id.items():
        if roles and row.get("role") not in roles:
            continue
        if families and row.get("family") not in families:
            continue
        picked.add(sid)
    if "statute" in roles and "tax" in families:
        for item in facts:
            sid = str(item.get("source_id") or "")
            row = by_id.get(sid) or {}
            if row.get("role") != "statute" or sid in picked:
                continue
            quote = str(item.get("quote") or "")
            if _RATE_WORD.search(quote) and _MONEY.search(quote) and _VOLUME.search(quote):
                picked.add(sid)
    return picked


def _quote_floats(quotes: str) -> list[float]:
    values: list[float] = []
    for token in re.findall(r"\d+(?:\.\d+)?", quotes.replace(",", "")):
        values.append(float(token))
    return values


def _close(left: float, right: float) -> bool:
    scale = max(abs(left), abs(right), 1e-9)
    return abs(left - right) <= max(scale * 0.005, 0.001)


def number_supported(token: str, values: list[float]) -> bool:
    """图题和占比里的数必须在 quote 里，或是 quote 中两个数的商、占比、以万计。"""
    if re.fullmatch(r"(?:19|20)\d{2}", token):
        return True
    try:
        target = float(token)
    except ValueError:
        return False
    if any(_close(target, value) for value in values):
        return True
    for left in values:
        if _close(target, left / 10000) or _close(target, left / 1_000_000):
            return True
        for right in values:
            if right == 0:
                continue
            if _close(target, left / right) or _close(target, left / right * 100):
                return True
            if left + right != 0 and _close(target, left / (left + right) * 100):
                return True
    return False


def _unsupported(html: str, quotes: str) -> list[str]:
    values = _quote_floats(quotes)
    found: list[str] = []
    titles = re.findall(r'class="chart-title"[^>]*>([\s\S]*?)</div>', html)
    blob = " ".join(
        re.sub(r"图\s*[A-Za-z]{0,3}\s*\d+\s*[｜|]", " ", re.sub(r"<[^>]+>", " ", title))
        for title in titles
    )
    blob += " " + " ".join(re.findall(r"\d+(?:\.\d+)?\s*[%％]", html))
    for token in ("0.264", "2.64"):
        if re.search(rf"(?<![\d.]){re.escape(token)}(?!\d)", html):
            blob += " " + token
    seen: set[str] = set()
    for token in re.findall(r"\d+(?:\.\d+)?", blob):
        if token in seen:
            continue
        seen.add(token)
        if not number_supported(token, values):
            found.append(token)
    return found


def check_chapter_fragment(section_id: str, html: str, facts: list[dict] | None = None) -> list[str]:
    """试点验收：组件在，图题数字能从本批 quote 算出。不要求英国样稿的得数。"""
    fails: list[str] = []
    if f'id="{section_id}"' not in html:
        fails.append(f"缺少 id={section_id}")
    if facts is None:
        return fails
    if not facts:
        if "缺口" not in html:
            fails.append("没有对上的来源，本章应写缺口")
        if re.search(r"\d+(?:\.\d+)?\s*[%％]", html) or _unsupported(html, ""):
            fails.append("没有来源却写出了数字")
        return fails
    quotes = "\n".join(str(item.get("quote") or "") for item in facts)
    bad = _unsupported(html, quotes)
    if bad:
        fails.append("图题或占比里的数字不能从本批 quote 算出：" + "、".join(bad))
    if section_id == "industry-baseline":
        if "分母" not in html and "缺口" not in html:
            fails.append("基线须写明分母或缺口")
        if "grid-2" not in html or html.count("chart-box") < 2:
            fails.append("基线第一页须 grid-2 并排两张图")
    elif section_id == "duty":
        if "每毫升" not in html and "每单位" not in html and "缺口" not in html:
            fails.append("05 须写出每单位税额或缺口")
        if "chart-box" not in html:
            fails.append("05 第一页缺图")
    elif section_id == "execution":
        if "占比" not in html and "缺口" not in html:
            fails.append("07 须写出口岸占比或缺口")
        if "chart-box" not in html:
            fails.append("07 第一页缺图")
    return fails


def _section_html(text: str) -> str:
    """从模型回复里取出 section。围栏和前后说明丢掉。"""
    match = re.search(r"<section\b[\s\S]*</section>", text)
    return match.group(0).strip() if match else text.strip()


def run_chapter_pilot(api: Api, container_id: str, country: str, as_of: str,
                      names: list[str]) -> bool:
    """三章试点。片段落到 reports/<国家>/chapters/，不覆盖整稿。"""
    fact_jsons = sorted((workspace_for(country) / "05_facts").glob("facts.*.json"))
    if not fact_jsons:
        raise SystemExit(f"{workspace_for(country) / '05_facts'} 无取证文件")
    ledger = ledger_for(country, {"batches": []})
    ledger_rows = ledger.get("sources") or []
    all_facts = facts_for_sources(fact_jsons, None)
    dest = report_dir(country) / "chapters"
    dest.mkdir(parents=True, exist_ok=True)
    ok = True
    for name in names:
        if name not in CHAPTER_BRIEFS:
            raise SystemExit(f"未知章节：{name}（只接受 {', '.join(CHAPTER_BRIEFS)}）")
        meta, brief = load_chapter_brief(name)
        source_ids = sources_for_brief(ledger_rows, all_facts, meta)
        facts = [item for item in all_facts if item.get("source_id") in source_ids]
        rows = [row for row in ledger_rows if row.get("source_id") in source_ids]
        logger.info("分章 %s：%s 条事实，来源 %s", meta["id"], len(facts),
                    "、".join(sorted(source_ids)) or "无，写缺口")
        result = analyze(api, container_id, chapter_prompt_for(
            country, as_of, meta["id"], brief, facts, rows))
        html = _section_html(output_text(result))
        out = dest / f"{meta['id']}.html"
        out.write_text(html, encoding="utf-8")
        fails = check_chapter_fragment(meta["id"], html, facts)
        if fails:
            ok = False
            logger.error("%s 未通过：%s", meta["id"], "；".join(fails))
        else:
            logger.info("%s 通过，已写入 %s", meta["id"], out)
    return ok
