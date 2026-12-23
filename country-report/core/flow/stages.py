"""K0 底稿准备与复用。后续模型阶段由 host.run_stage 编排。"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from ..expert_group_loader import load as _load_group_entry
from .host import host_research_json, workspace_for

logger = logging.getLogger(__name__)


def ensure_k0(country: str, as_of: str, api) -> Path:
    """保证 K0 就绪，返回工作区路径。

    ``prepare`` 状态是 ``needs_host_ai`` 时，按 ``bootstrap_prompt.md`` 用
    research_text 交候选 JSON，再 ``commit`` 再 ``prepare``。reuse /
    provisional_ready 且未超过 90 天直接复用。``refresh_required`` 时归档旧底稿，
    跳过美国种子后重新 bootstrap。
    """
    ge = _load_group_entry()
    workspace = workspace_for(country)
    scope = ge.scope("e-cigarette", country, "国家电子烟政策基线与版图")
    status = ge.prepare(workspace, scope, as_of)
    state = status.get("status")
    logger.info("K0 状态：%s（%s）", state, workspace)
    if state in ("reuse", "provisional_ready") and status.get("refresh_required"):
        k0 = workspace / "01_k0"
        base = k0 / "industry_base.json"
        if base.is_file():
            archived = k0 / f"stale_baseline_{as_of}.json"
            if archived.exists():
                archived.unlink()
            base.rename(archived)
            logger.info("K0 底稿超过 90 天，已归档为 %s", archived.name)
        status = ge.prepare(workspace, scope, as_of, skip_seed=True)
        state = status.get("status")
        logger.info("K0 刷新后状态：%s", state)
    if state in ("reuse", "provisional_ready"):
        return workspace
    if state != "needs_host_ai":
        raise SystemExit(f"K0 prepare 返回未知状态：{status}")
    prompt = (workspace / "01_k0" / "bootstrap_prompt.md").read_text(encoding="utf-8")
    logger.info("K0 需要主持 AI 交底稿候选，调用联网研究")
    candidate = host_research_json(api, "k0", prompt, "K0 底稿候选")
    (workspace / "01_k0" / "bootstrap_candidate.json").write_text(
        json.dumps(candidate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ge.commit(workspace, candidate)
    status = ge.prepare(workspace, scope, as_of)
    if status.get("status") not in ("reuse", "provisional_ready"):
        raise SystemExit(f"K0 commit 后仍未就绪：{status}")
    logger.info("K0 就绪：%s", status.get("status"))
    return workspace
