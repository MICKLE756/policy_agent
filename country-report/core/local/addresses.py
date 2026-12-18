"""地址清单：从 MI08-0 版图 ``inventory.json`` 投影，过角色门与家族门。

不再做一轮自由搜索。版图由 ``core/flow/stages.py`` 生成并校验；这里只把
它的 ``sources`` 投影成下载器认识的清单。新闻页不进入清单。
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

from ..config import PROFILES, intake_dir

logger = logging.getLogger(__name__)

# 与 policy-landscape 对齐：role 默认收官方入口四类（立法/公报法典→statute、
# 主管机构→regulator、司法执行→court）。档案 source_map 声明后另开扩展门
# （parliament_record/local_gov/enforcement/statistics/survey，与 source_map
# 扩展入口同词），不进默认门。survey 是调查与行业监测（5.5）：只进基线与
# 07 对照，不能单独支撑「现行规定」。family 由档案 families 声明，四国
# 现为 federal/directory/flavor/tax；合同 instrument_family 全量七家族见
# skills/expert-group/02_mi08-policy/policy-landscape/references/contract.md，
# 扩范围另行评审，不在此处混入。
DEFAULT_ROLES = {"statute", "guidance", "regulator", "court"}
EXTENDED_ROLES = {"parliament_record", "local_gov", "enforcement", "statistics", "survey"}
DEFAULT_FAMILIES = {"federal", "directory", "flavor", "tax"}
ROLE_ALIAS = {"legislature": "statute", "code": "guidance"}


def canonical_role(role: str) -> str:
    """档案和模型输出共用的角色映射。未登记的词原样返回。"""
    return ROLE_ALIAS.get(role, role)


def norm_url(url: str) -> str:
    """URL 归一化（method.md 5.2，P27）：视图变体视为同一来源。

    去掉尾斜杠与 ``/data.xht|xml`` 尾；查询只留 ``view``（plain/wrap/snippet
    等视图参数不影响正文归属，统一丢弃）；``/contents`` 与 ``/body`` 入口
    归到法案根路径。下载幂等与地址判重共用这一个口径。
    """
    parts = urlsplit(url.strip())
    path = parts.path.rstrip("/")
    if path.endswith(("/data.xht", "/data.xml")):
        path = path[: path.rfind("/")]
    for suffix in ("/contents", "/body"):
        if path.endswith(suffix):
            path = path[: -len(suffix)]
            break
    # 日期版本段（/2026-10-29）保留：不同修订版是不同来源
    return urlunsplit((parts.scheme, parts.netloc.lower(), path, "", ""))


def _profile_list(country: str, key: str) -> list[str]:
    """读 ``profiles/<国家>.yaml`` 里某个顶层键的 ``- `` 列表（简易解析，不引依赖）。"""
    path = PROFILES / f"{country.lower()}.yaml"
    if not path.exists():
        return []
    items: list[str] = []
    in_block = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{key}:"):
            in_block = True
            continue
        if in_block:
            item = re.match(r"^\s*-\s*(\S+)", line)
            if item:
                items.append(item.group(1))
            elif line.strip():
                break
    return items


def _profile_block(country: str, key: str) -> str:
    """读档案 ``key: |`` 块标量（缩进续行拼回），供 extra_sources 等 JSON 块。"""
    path = PROFILES / f"{country.lower()}.yaml"
    if not path.exists():
        return ""
    lines: list[str] = []
    in_block = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(f"{key}:"):
            in_block = True
            continue
        if in_block:
            if line.startswith((" ", "\t")):
                lines.append(line.strip())
            elif line.strip():
                break
    return "\n".join(lines)


def extra_sources_for(country: str) -> list[dict]:
    """档案补充源（method.md 5.2/6.1，P28）：extra_sources 块内 JSON 数组。

    人工确认的已验证入口（如样稿引用过的 URL），与版图 sources 合并过同一道门。
    块缺失返回空；JSON 损坏硬停（档案是依据，不静默吞）。
    """
    block = _profile_block(country, "extra_sources")
    if not block:
        return []
    try:
        items = json.loads(block)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{country} 档案 extra_sources 不是合法 JSON：{exc}") from None
    if not isinstance(items, list):
        raise SystemExit(f"{country} 档案 extra_sources 必须是 JSON 数组")
    return [item for item in items if isinstance(item, dict)]


def roles_for(country: str) -> set[str]:
    """地址角色门：默认四类 ∪ 档案 source_map 声明过的扩展四类。"""
    declared = {canonical_role(item) for item in _profile_list(country, "source_map")}
    return DEFAULT_ROLES | (EXTENDED_ROLES & declared)


def families_for(country: str) -> set[str]:
    """工具家族门：档案 families 声明；档案缺失时回退默认四家。"""
    declared = set(_profile_list(country, "families"))
    return declared or DEFAULT_FAMILIES


def addresses_path(country: str) -> Path:
    return intake_dir(country) / "addresses.json"


def _clean(raw: dict, country: str, as_of: str) -> dict:
    roles = roles_for(country)
    families = families_for(country)
    sources = []
    seen: set[str] = set()
    for item in raw.get("sources") or []:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        key = norm_url(url)
        if key in seen:
            logger.info("地址判重跳过（归一化同 URL）：%s", url)
            continue
        raw_role = str(item.get("role") or "")
        role = canonical_role(raw_role)
        family = str(item.get("family") or "")
        if role not in roles or family not in families:
            logger.warning("丢弃地址 %s：role=%s family=%s", url, raw_role or "空", family or "空")
            continue
        seen.add(key)
        file_type = "pdf" if url.lower().split("?", 1)[0].endswith(".pdf") else str(item.get("file_type") or "html")
        if file_type not in {"html", "pdf"}:
            file_type = "html"
        sources.append({
            "source_id": str(item.get("source_id") or f"S{len(sources) + 1:03d}"),
            "url": url,
            "file_type": file_type,
            "date": item.get("date") or None,
            "role": role,
            "family": family,
            "title": str(item.get("title") or ""),
            "jurisdiction": str(item.get("jurisdiction") or country),
        })
    not_searched = []
    for item in raw.get("not_searched") or []:
        if isinstance(item, dict):
            not_searched.append({
                "jurisdiction": str(item.get("jurisdiction") or ""),
                "family": str(item.get("family") or ""),
                "reason": str(item.get("reason") or "未检索"),
            })
    return {"country": country, "as_of": as_of, "sources": sources, "not_searched": not_searched}


_ROLE_BY_SOURCE_TYPE = (
    ("legislation", "statute"), ("statute", "statute"), ("gazette", "statute"),
    ("guidance", "guidance"), ("code", "guidance"), ("manual", "guidance"),
    ("regulator", "regulator"), ("agency", "regulator"), ("consultation", "regulator"),
    ("court", "court"), ("hansard", "parliament_record"), ("parliament", "parliament_record"),
    ("local", "local_gov"), ("council", "local_gov"),
    ("enforcement", "enforcement"), ("trading", "enforcement"),
    ("statistics", "statistics"), ("ons", "statistics"),
    ("survey", "survey"), ("ash", "survey"), ("monitor", "survey"),
)


def _role_for(item: dict) -> str:
    """版图 sources 的角色：优先用显式 role，否则从 source_type 推。"""
    explicit = str(item.get("role") or "").strip()
    if explicit:
        return explicit
    source_type = str(item.get("source_type") or "").lower()
    if any(k in source_type for k in ("news", "press", "media", "article", "blog")):
        return "news"
    for key, role in _ROLE_BY_SOURCE_TYPE:
        if key in source_type:
            return role
    return "regulator"


def project_addresses(country: str, inventory_path: Path, as_of: str) -> dict:
    """把版图 ``inventory.json`` 的 sources 投影成地址清单，过角色门与家族门。"""
    inventory = json.loads(Path(inventory_path).read_text(encoding="utf-8"))
    family_by_source: dict[str, str] = {}
    for policy in inventory.get("policies") or []:
        family = str(policy.get("instrument_family") or "")
        for sid in policy.get("source_ids") or []:
            family_by_source.setdefault(sid, family)
    raw_sources = []
    for item in inventory.get("sources") or []:
        if not isinstance(item, dict):
            continue
        sid = str(item.get("source_id") or "")
        raw_sources.append({
            "source_id": sid,
            "url": item.get("url"),
            "role": _role_for(item),
            "family": family_by_source.get(sid) or "federal",
            "title": item.get("title") or "",
            "jurisdiction": item.get("jurisdiction") or country,
        })
    # 档案补充源（P28）：人工确认的已验证入口，与版图合并过同一道门；
    # 放后面，归一化判重时版图优先（同 URL 留版图条目）
    extra = extra_sources_for(country)
    if extra:
        logger.info("档案补充源 %s 条并入投影", len(extra))
        raw_sources.extend(extra)
    not_searched = [
        {"jurisdiction": c.get("jurisdiction"), "family": c.get("topic") or "",
         "reason": c.get("next_action") or c.get("status") or "未检索"}
        for c in inventory.get("coverage") or []
        if isinstance(c, dict) and c.get("status") in ("not_searched", "inaccessible")
    ]
    cleaned = _clean({"sources": raw_sources, "not_searched": not_searched}, country, as_of)
    path = addresses_path(country)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("地址 %s 条，未检索 %s 条，写入 %s",
                len(cleaned["sources"]), len(cleaned["not_searched"]), path)
    if not cleaned["sources"]:
        raise SystemExit("地址清单是空的：版图没有投出可下载的官方 URL")
    return cleaned


def load_addresses(country: str) -> dict:
    path = addresses_path(country)
    if not path.is_file():
        raise SystemExit(f"还没有地址清单：{path}。先运行版图阶段（drivers/landscape.py）生成地址清单")
    return json.loads(path.read_text(encoding="utf-8"))
