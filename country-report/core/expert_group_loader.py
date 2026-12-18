"""把顶层 ``policy/expert-group/`` 加进 sys.path 再装载 ``group_entry``。

``group_entry.py`` 只做 K0 门禁（prepare/commit/context），不替专家跑产出。
容器外主持步骤（K0 交底稿、版图）由 ``core/flow/stages.py`` 驱动。
"""

from __future__ import annotations

import sys
from pathlib import Path

_EXPERT_GROUP = Path(__file__).resolve().parents[2] / "expert-group"


def load():
    """导入并返回 ``group_entry`` 模块；找不到时退出并指出路径。"""
    if not (_EXPERT_GROUP / "group_entry.py").is_file():
        raise SystemExit(f"找不到专家组入口：{_EXPERT_GROUP / 'group_entry.py'}")
    if str(_EXPERT_GROUP) not in sys.path:
        sys.path.insert(0, str(_EXPERT_GROUP))
    import group_entry  # noqa: PLC0415
    return group_entry
