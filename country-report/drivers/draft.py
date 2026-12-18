"""步9 成稿（容器成稿＋容器外核对＋修正），独立于全链单跑。

与 run.py 尾段同逻辑：发布技能 → 新容器 → 重传 facts 与第 8 步 run.json →
run_draft_phase → finalize。容器有过期期，步5 的容器到步9 已失效，故本步自建。

用法：python country-report/drivers/draft.py
      python country-report/drivers/draft.py UK
      python country-report/drivers/draft.py UK --chapters baseline,duty,execution
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cli import prepare as cli_prepare  # noqa: E402
from core.flow.host import workspace_for  # noqa: E402
from core.flow.pipeline import (  # noqa: E402
    collect_draft_uploads, draft_upload_notes, run_chapter_pilot, run_draft_phase,
)
from core.local.sources import discover  # noqa: E402
from core.remote.api import Api, ApiError  # noqa: E402
from core.remote.skill import build_zip, create_container, publish  # noqa: E402
from core.remote.transfer import upload_texts  # noqa: E402
from drivers.make_report import finalize  # noqa: E402

USAGE = ("用法：python country-report/drivers/draft.py [国家代码]\n"
         "      python country-report/drivers/draft.py UK --chapters baseline,duty,execution")


def _chapters_of(argv: list[str]) -> tuple[list[str], list[str]]:
    """拆出 --chapters。其余参数仍交给 cli.prepare。"""
    chapters: list[str] = []
    rest = [argv[0]]
    skip = False
    for arg in argv[1:]:
        if skip:
            skip = False
            continue
        if arg == "--chapters":
            skip = True
            nxt = argv[argv.index(arg) + 1] if argv.index(arg) + 1 < len(argv) else ""
            chapters = [item for item in nxt.split(",") if item]
        elif arg.startswith("--chapters="):
            chapters = [item for item in arg.split("=", 1)[1].split(",") if item]
        else:
            rest.append(arg)
    return chapters, rest


def main(argv: list[str]) -> int:
    if "--help" in argv or "-h" in argv:
        print(USAGE)
        return 0
    chapters, rest = _chapters_of(argv)
    country, as_of = cli_prepare(rest[1:])
    api = Api()
    if "api.openai.com" not in api.base:
        raise SystemExit(f"技能上传只接受 https://api.openai.com/v1，当前是 {api.base}")
    skill_id, version = publish(api, build_zip())
    ws = workspace_for(country)
    fact_jsons = sorted((ws / "05_facts").glob("facts.*.json"))
    if not fact_jsons:
        raise SystemExit(f"{ws / '05_facts'} 无取证文件：先跑第 5 步容器取证")
    run_json = ws / "08_engine" / "mi08_run" / "run.json"
    if not run_json.is_file():
        raise SystemExit(f"缺 {run_json}：先跑第 8 步引擎")
    uploads = collect_draft_uploads(country, fact_jsons)
    try:
        container_id = create_container(api, country, skill_id, version)
        if chapters:
            return 0 if run_chapter_pilot(api, container_id, country, as_of, chapters) else 1
        remote = upload_texts(api, container_id, uploads)
        result, _saved, passed = run_draft_phase(
            api, container_id, country, as_of, discover(country, as_of),
            remote[:len(fact_jsons)],
            extra=draft_upload_notes(uploads, remote, len(fact_jsons)))
    except ApiError as exc:
        raise SystemExit(str(exc)) from exc
    return finalize(country, as_of, container_id, result, passed)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
