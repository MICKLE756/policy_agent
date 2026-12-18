"""把 skill 打包并发布到云端。

云端的 skill 是可追加版本的实体：首次运行在账号下新建，之后每次往同一个
``skill_id`` 追加新版本并设为默认。``skill_id`` 记在 ``state.json``。

为什么每次重新打包
------------------
``skills/`` 下的 markdown 在迭代中频繁改动。复用旧 zip 会让报告仍按旧规则
生成。所以 :func:`build_zip` 每次运行都重建。
"""

from __future__ import annotations

import logging
import time
import zipfile
from pathlib import Path

from .api import Api, ApiError
from ..config import SKILL_DIR, SKILL_NAME, ZIP_PATH, load_state, save_state

logger = logging.getLogger(__name__)


def build_zip() -> Path:
    """把 ``skills/country-report/draft-country-vaping-policy`` 打成 zip。

    zip 内部顶层目录名必须是 ``SKILL_NAME``，路径用正斜杠——云端按这个约定
    定位 ``SKILL.md``，反斜杠会认不到。
    """
    if not (SKILL_DIR / "SKILL.md").is_file():
        raise SystemExit(f"找不到 skill：{SKILL_DIR / 'SKILL.md'}")
    ZIP_PATH.parent.mkdir(parents=True, exist_ok=True)
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(SKILL_DIR.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(SKILL_DIR)
            if "__pycache__" in rel.parts or path.suffix == ".pyc":
                continue
            archive.write(path, f"{SKILL_NAME}/{rel.as_posix()}")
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
    skill_id = state.get("skill_id")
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
    api.request("POST", f"/skills/{skill_id}", {"default_version": version})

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
    body = api.request("POST", "/containers", {
        "name": f"policy-{country.lower()}",
        "memory_limit": "4g",
        "expires_after": {"anchor": "last_active_at", "minutes": 20},
        "skills": [{
            "type": "skill_reference",
            "skill_id": skill_id,
            "version": version,
        }],
    })
    container_id = str(body.get("id") or "")
    if not container_id.startswith("cntr_"):
        raise ApiError(0, f"容器 id 异常：{container_id or body}")
    logger.info("容器：%s", container_id)
    return container_id
