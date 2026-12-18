"""调用技能里的自检脚本。规则在技能里，这里只负责执行。"""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

from ..config import CHECK_SCRIPT

logger = logging.getLogger(__name__)


def check_reports_detail(saved: list[Path]) -> tuple[int, str]:
    htmls = [path for path in saved if path.suffix.lower() == ".html"]
    if not htmls:
        return 1, "没有 HTML 报告"
    if not CHECK_SCRIPT.is_file():
        return 1, f"找不到自检脚本：{CHECK_SCRIPT}"
    code = 0
    notes: list[str] = []
    for html in htmls:
        completed = subprocess.run(
            [sys.executable, str(CHECK_SCRIPT), str(html)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if completed.returncode != 0:
            code = completed.returncode
            notes.append(completed.stdout.strip() or completed.stderr.strip() or html.name)
        else:
            logger.info("自检通过 %s", html.name)
    return code, "\n".join(notes)
