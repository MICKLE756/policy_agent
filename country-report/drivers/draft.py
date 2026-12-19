"""分阶段研究和成稿。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from drivers.make_report import execute


def main(argv):
    return execute(argv, fresh=False)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
