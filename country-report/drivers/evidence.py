"""只执行第 5 步取证。

用法：python country-report/drivers/evidence.py
      python country-report/drivers/evidence.py UK
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cli import open_api, prepare  # noqa: E402
from core.flow.evidence import prepare_evidence  # noqa: E402

USAGE = "用法：python country-report/drivers/evidence.py [国家代码]"


def main(argv: list[str]) -> int:
    if "--help" in argv or "-h" in argv:
        print(USAGE)
        return 0
    country, as_of = prepare(argv[1:])
    with open_api() as api:
        folder = prepare_evidence(api, country, as_of, True)
    print(folder)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
