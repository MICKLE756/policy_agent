"""步6 MI08-A 逐法证据与政策趋势（主持层模型阶段，本机联网）。

读工作区的版图 inventory.json、A1 合约与 05_facts 中的事实，产引擎格式
snapshot/constraints/archetypes/forecasts/law_families/law_dossiers。

用法：python country-report/drivers/mi08a.py
      python country-report/drivers/mi08a.py ZX
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cli import prepare as cli_prepare  # noqa: E402
from core.flow.host import run_stage  # noqa: E402
from core.remote.api import Api  # noqa: E402

USAGE = ("用法：python country-report/drivers/mi08a.py [国家代码] [--repair \"修复指令\"]\n"
         "  --repair：校验判出缺陷后的定向重跑，只修缺陷、保持其余 ID 稳定")


def main(argv: list[str]) -> int:
    if "--help" in argv or "-h" in argv:
        print(USAGE)
        return 0
    rest = list(argv[1:])
    repair = None
    if "--repair" in rest:
        i = rest.index("--repair")
        repair = rest[i + 1]
        del rest[i:i + 2]
    country, as_of = cli_prepare(rest)
    paths = run_stage(country, "policy-world", as_of, Api(), repair=repair)
    for key, path in paths.items():
        print(f"{key}：{path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
