"""分阶段研究和成稿。"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cli import open_api, prepare
from core.config import workspace_for
from core.flow.pipeline import run_pipeline

_REPORT_INPUTS = (
    "06_policy-world/law_dossiers.json",
    "07_implications/implications.json",
    "08_engine/mi08_run/run.json",
)


def execute(argv, fresh):
    parser = argparse.ArgumentParser(description="使用已下载原文取证并成稿" if fresh else "使用已有事实分章成稿")
    parser.add_argument("country", nargs="?")
    parser.add_argument("--chapters", help="以逗号分隔的章节标识，默认整稿")
    args = parser.parse_args(argv[1:])
    chapters = None
    if args.chapters is not None:
        chapters = [v.strip() for v in args.chapters.split(",")]
        if not all(chapters):
            parser.error("--chapters 不能包含空章节")
    country, as_of = prepare([args.country] if args.country else [])
    if not chapters:
        missing = [name for name in _REPORT_INPUTS if not (workspace_for(country) / name).is_file()]
        if missing:
            raise SystemExit("整稿缺少第 6–8 步产物：" + "、".join(missing)
                             + "。请先跑全链或对应分步驱动，片段可用 --chapters")
    with open_api() as api:
        run_pipeline(api, country, as_of, fresh=fresh, chapters=chapters)
    return 0


def main(argv):
    return execute(argv, fresh=True)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
