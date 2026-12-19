"""只跑 K0 门禁，交底稿候选，不发现地址、不下载。

用法：python country-report/drivers/prepare.py
      python country-report/drivers/prepare.py ZX
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cli import prepare as cli_prepare  # noqa: E402
from core.flow.stages import ensure_k0  # noqa: E402
from core.remote.api import Api  # noqa: E402

USAGE = "用法：python country-report/drivers/prepare.py [国家代码]"


def main(argv: list[str]) -> int:
    if "--help" in argv or "-h" in argv:
        print(USAGE)
        return 0
    country, as_of = cli_prepare(argv[1:])
    workspace = ensure_k0(country, as_of, Api())
    print(f"K0 就绪：{workspace}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
