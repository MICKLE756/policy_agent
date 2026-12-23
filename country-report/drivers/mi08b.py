"""步7 MI08-B 政策驱动的产品含义（主持层模型阶段）。默认在容器中执行，主持研究启用搜索。

读第 6 步的 constraints/archetypes/snapshot 与 A1 合约，产 b3_run/implications/research，
过 product_needs.py validate 与 needs_v3.py 双校验。

用法：python country-report/drivers/mi08b.py
      python country-report/drivers/mi08b.py ZX
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cli import open_api, prepare as cli_prepare  # noqa: E402
from core.flow.host import run_stage  # noqa: E402

USAGE = "用法：python country-report/drivers/mi08b.py [国家代码]"


def main(argv: list[str]) -> int:
    if "--help" in argv or "-h" in argv:
        print(USAGE)
        return 0
    country, as_of = cli_prepare(argv[1:])
    with open_api() as api:
        paths = run_stage(country, "product-implications", as_of, api)
    for key, path in paths.items():
        print(f"{key}：{path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
