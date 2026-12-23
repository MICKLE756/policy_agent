"""发布正式报告技能并为运行绑定明确版本。"""
from __future__ import annotations

import hashlib
import logging
import time
import zipfile
from pathlib import Path

from .api import Api, ApiError, retry_network
from ..config import SKILL_DIR, SKILL_NAME, ZIP_PATH, load_state, save_state

logger = logging.getLogger(__name__)


def skill_files():
    if not (SKILL_DIR / "SKILL.md").is_file():
        raise SystemExit(f"找不到技能 {SKILL_DIR}")
    for path in sorted(SKILL_DIR.rglob("*")):
        rel = path.relative_to(SKILL_DIR)
        if path.is_symlink() or not path.is_file() or path.suffix not in {".md", ".py", ".html"}:
            continue
        if any(part.startswith(".") or part == "__pycache__" for part in rel.parts):
            continue
        if rel.as_posix() == "SKILL.md" or rel.parts[0] in {"assets", "scripts", "references"}:
            yield path, f"{SKILL_NAME}/{rel.as_posix()}"


def skill_digest():
    digest = hashlib.sha256()
    for path, name in skill_files():
        digest.update(name.encode("utf8") + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def build_zip() -> Path:
    ZIP_PATH.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path, name in skill_files():
            archive.write(path, name)
    return ZIP_PATH


def version_of(body: dict) -> str | None:
    """从各种可能的响应结构里挖出版本号。

    上传、查询、新建三个接口返回的字段名不一致（``latest_version`` /
    ``version`` / ``default_version`` / ``versions[]``），这里统一兜一遍。
    """
    if not isinstance(body, dict):
        return None
    for key in ("latest_version", "version", "default_version"):
        value = body.get(key)
        if isinstance(value, dict):
            found = version_of(value)
            if found:
                return found
        elif value not in (None, ""):
            return str(value)
    for key in ("skill", "versions"):
        value = body.get(key)
        if isinstance(value, dict):
            found = version_of(value)
            if found:
                return found
        elif isinstance(value, list) and value:
            last = value[-1]
            return version_of(last) if isinstance(last, dict) else str(last)
    return None


def wait_ready(api: Api, skill_id: str, version: str) -> None:
    """等版本可读。

    刚上传的版本要几秒才能被容器引用，期间查询返回 404 属正常，所以 404 不算
    失败、继续轮询；其他错误照常抛。
    """
    deadline = time.time() + 120
    last = ""
    while time.time() < deadline:
        try:
            body = api.request("GET", f"/skills/{skill_id}/versions/{version}")
        except ApiError as exc:
            if exc.status != 404:
                raise
            last = "404"
            time.sleep(5)
            continue
        status = str(body.get("status") or "ready").lower()
        if status in {"ready", "succeeded", "active", "available"}:
            name = body.get("name")
            if name and name != SKILL_NAME:
                raise ApiError(0, f"版本 {version} 的 name 是 {name}")
            return
        last = status
        time.sleep(5)
    raise ApiError(0, f"版本 {version} 在 2 分钟内未就绪：{last}")


def publish(api: Api, zip_path: Path) -> tuple[str, str]:
    """上传 zip，返回 ``(skill_id, version)``。

    先往已记录的 ``skill_id`` 追加版本；404 说明云端没有这个 skill（首次运行
    或换了账号），改为新建。两种情况都把 id 写回 ``state.json``。
    """
    state = load_state()
    skill_id = state.get("skill_id") if state.get("base", "https://api.openai.com/v1") == api.base else None
    created: dict

    if skill_id:
        logger.info("上传新版本：%s", skill_id)
        try:
            created = api.upload_zip(f"/skills/{skill_id}/versions", zip_path)
        except ApiError as exc:
            if exc.status != 404:
                raise
            logger.warning("云端没有这个 skill，改为新建。")
            skill_id = None

    if not skill_id:
        logger.info("新建 skill。")
        created = api.upload_zip("/skills", zip_path)
        nested = created.get("skill") if isinstance(created.get("skill"), dict) else {}
        skill_id = str(created.get("id") or nested.get("id") or "")
        if not skill_id:
            raise ApiError(0, "上传响应里没有 skill id")

    version = version_of(created)
    if not version:
        version = version_of(api.request("GET", f"/skills/{skill_id}"))
    if not version:
        raise ApiError(0, "上传响应里没有版本号")

    logger.info("等待版本可读：%s %s", skill_id, version)
    wait_ready(api, skill_id, version)
    state["base"] = api.base
    state["version"] = version

    state["skill_id"] = skill_id
    save_state(state)
    return skill_id, version


def create_container(api: Api, country: str, skill_id: str, version: str) -> str:
    """创建带 skill 的容器。

    两条实跑踩过的硬约束：

    * ``expires_after.minutes`` 上限 **20**，写 180 会 400。这是**空闲**过期，
      任何活动都会刷新 ``last_active_at``，不是总时长。
    * 组织策略可能禁用容器联网，此时传 ``network_policy`` 会 400
      （实测：``Network policy 'allowlist' is not permitted because the
      organization policy disables container network access``）。所以这里不设
      网络策略，原文改为逐个文件上传。
    """
    body = retry_network(lambda: api.request("POST", "/containers", {
        "name": f"policy-{country.lower()}",
        "memory_limit": "4g",
        "expires_after": {"anchor": "last_active_at", "minutes": 20},
        "skills": [{
            "type": "skill_reference",
            "skill_id": skill_id,
            "version": version,
        }],
    }), label="创建容器")
    container_id = str(body.get("id") or "")
    if not container_id.startswith("cntr_"):
        raise ApiError(0, f"容器 id 异常：{container_id or body}")
    logger.info("容器：%s", container_id)
    return container_id
