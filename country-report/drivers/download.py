"""只按已有地址清单下载原文。

用法：python country-report/drivers/download.py
      python country-report/drivers/download.py FR
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cli import prepare  # noqa: E402
from core.local.acquire import download_sources  # noqa: E402

USAGE = "用法：python country-report/drivers/download.py [国家代码]"


def main(argv: list[str]) -> int:
    if "--help" in argv or "-h" in argv:
        print(USAGE)
        return 0
    country, as_of = prepare(argv[1:])
    download_sources(country, as_of)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
