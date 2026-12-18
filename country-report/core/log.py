"""运行日志：按日追加到顶层 ``policy/logs/YYYY-MM-DD.log``，并同时打到终端。

入口在 ``main`` 里调用一次 :func:`setup_logging`。各模块用
``logging.getLogger(__name__)``，不要再写 ``print``。重复调用是空操作，
避免测试或两个入口各挂一套 handler。
"""

from __future__ import annotations

import logging
import sys
from datetime import date

from .config import LOG_DIR

_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"


def setup_logging() -> None:
    """挂上当天的文件和控制台。已经配置过则直接返回。"""
    root = logging.getLogger()
    if root.handlers:
        return
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    root.setLevel(logging.INFO)
    formatter = logging.Formatter(_FORMAT, datefmt="%H:%M:%S")
    file_handler = logging.FileHandler(
        LOG_DIR / f"{date.today():%Y-%m-%d}.log", encoding="utf-8")
    file_handler.setFormatter(formatter)
    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(formatter)
    root.addHandler(file_handler)
    root.addHandler(stream)
