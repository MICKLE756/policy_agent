"""步8 MI08 入口合成（主持层脚本阶段，本机不联网）。

集齐第 6、7 步产物进 datas/workspaces/<国家>/08_engine/mi08_run/，版图英键转中键，
依次跑 engine.py → render.py。snapshot 或五份输入缺位硬停。

用法：python country-report/drivers/mi08run.py
      python country-report/drivers/mi08run.py UK
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cli import prepare as cli_prepare  # noqa: E402
from core.flow.host import EngineQaFailed, run_engine  # noqa: E402

USAGE = "用法：python country-report/drivers/mi08run.py [国家代码]"


def main(argv: list[str]) -> int:
    if "--help" in argv or "-h" in argv:
        print(USAGE)
        return 0
    country, as_of = cli_prepare(argv[1:])
    try:
        run_json = run_engine(country, as_of)
    except EngineQaFailed as exc:
        # 单跑 driver 不联网：给出口提示，repair 回送走 mi08a（全链 run.py 已自动回送）
        print(f"引擎 QA 未通过：\n{exc}")
        print("处置：把上述 FAIL 明细作为修复指令回送步6 定向重跑——")
        print(f'  python country-report/drivers/mi08a.py {country} --repair "（粘贴 FAIL 明细）"')
        print("  再跑 mi08b.py 与 mi08run.py；全链 run.py 此回路已自动化（method.md 1.3 ①）。")
        return 1
    print(f"run.json：{run_json}")
    report = run_json.parent / "report.html"
    gap = run_json.parent / "report_gap.md"
    if report.is_file():
        print(f"report.html：{report}")
    elif gap.is_file():
        print(f"报告视图缺口（render.py 美国专用）：{gap}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
