"""容器外主持阶段：K0 门禁。

K0 在本机联网跑，不进容器，用 ``group_entry`` 门禁交底稿。版图与其余模型阶段
统一走 ``host.run_stage``（method.md 1.1），本模块不再另存入口。
"""

from __future__ import annotations

import logging
from pathlib import Path

from ..expert_group_loader import load as _load_group_entry
from .host import host_json as _host_json, workspace_for

logger = logging.getLogger(__name__)


def ensure_k0(country: str, as_of: str, api) -> Path:
    """保证 K0 就绪，返回工作区路径。

    ``prepare`` 状态是 ``needs_host_ai`` 时，按 ``bootstrap_prompt.md`` 用
    search_only 交候选 JSON，再 ``commit`` 再 ``prepare``。reuse /
    provisional_ready 直接复用。
    """
    ge = _load_group_entry()
    workspace = workspace_for(country)
    scope = ge.scope("e-cigarette", country, "国家电子烟政策基线与版图")
    status = ge.prepare(workspace, scope, as_of)
    state = status.get("status")
    logger.info("K0 状态：%s（%s）", state, workspace)
    if state in ("reuse", "provisional_ready"):
        return workspace
    if state != "needs_host_ai":
        raise SystemExit(f"K0 prepare 返回未知状态：{status}")
    from ..remote.respond import output_text, search_only  # 延迟导入，避免无 API 时加载
    prompt = (workspace / "01_k0" / "bootstrap_prompt.md").read_text(encoding="utf-8")
    logger.info("K0 需要主持 AI 交底稿候选，调 search_only（非后台同步）")
    candidate = _host_json(output_text(search_only(api, prompt, background=False)), "K0 底稿候选")
    ge.commit(workspace, candidate)
    status = ge.prepare(workspace, scope, as_of)
    if status.get("status") not in ("reuse", "provisional_ready"):
        raise SystemExit(f"K0 commit 后仍未就绪：{status}")
    logger.info("K0 就绪：%s", status.get("status"))
    return workspace
