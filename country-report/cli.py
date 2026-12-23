"""全链与分步命令的公共入口。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from contextlib import contextmanager  # noqa: E402

from core.config import load_env  # noqa: E402
from core.local.sources import default_as_of  # noqa: E402
from core.log import setup_logging  # noqa: E402
from core.remote.api import Api  # noqa: E402


def take_repair(argv: list[str]) -> tuple[list[str], str | None]:
    """取出 ``--repair`` 后的一条修复指令。缺参数或下一项是开关时停止。"""
    rest = list(argv)
    if "--repair" not in rest:
        return rest, None
    i = rest.index("--repair")
    if i + 1 >= len(rest) or rest[i + 1].startswith("-"):
        raise SystemExit("--repair 需要一条修复指令")
    repair = rest[i + 1]
    del rest[i:i + 2]
    return rest, repair


def prepare(argv: list[str]) -> tuple[str, str]:
    """只接受一个可选的国家代码，其余配置读 ``profiles/<国家>.yaml``。"""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--help" in argv or "-h" in argv:
        return "", ""
    tokens = [arg for arg in argv if not arg.startswith("-")]
    if len(tokens) > 1:
        raise SystemExit("只接受国家代码。其余配置写在 profiles/<国家>.yaml")
    country = tokens[0].upper() if tokens else "US"
    if not country.isalpha():
        raise SystemExit(f"国家代码无效：{country}")
    as_of = default_as_of(country)  # 不写=运行日；未来日期在函数内报错（method.md 6.1）
    load_env()
    setup_logging()
    return country, as_of


@contextmanager
def open_api():
    api = Api()
    try:
        yield api
    finally:
        api.close()
