"""生成轻量版图并投影成地址清单，不下载、不出报告。

用法：python country-report/drivers/landscape.py
      python country-report/drivers/landscape.py UK
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cli import prepare as cli_prepare  # noqa: E402
from core.flow.host import run_stage  # noqa: E402
from core.local.addresses import project_addresses  # noqa: E402
from core.remote.api import Api  # noqa: E402

USAGE = ("用法：python country-report/drivers/landscape.py [国家代码] [--repair \"修复指令\"]\n"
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
    api = Api()
    inventory_path = run_stage(country, "landscape", as_of, api, repair=repair)["inventory"]
    cleaned = project_addresses(country, inventory_path, as_of)
    print(f"版图：{inventory_path}")
    print(f"地址清单 {len(cleaned['sources'])} 条，未检索 {len(cleaned['not_searched'])} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
