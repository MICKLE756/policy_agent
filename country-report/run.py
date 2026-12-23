"""全链执行。取证、专题复审、分章写作和本地渲染使用同一生产流程。"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

from cli import open_api, prepare
from core.flow.host import EngineQaFailed, run_engine, run_stage
from core.flow.evidence import prepare_evidence
from core.flow.pipeline import produce
from core.flow.stages import ensure_k0
from core.local.acquire import download_sources
from core.local.addresses import project_addresses
from core.local.sources import reuse_historical_snapshot

USAGE = "用法：python country-report/run.py [国家代码]"


def run_engine_with_repair(country: str, as_of: str, api) -> Path:
    """步8 + QA 拦截自动回送 repair 一次（method.md 1.3 ①，problems.md P22）。

    拦截后以失败明细为 repair 指令定向重跑步6（只修缺陷），步7 输入已变随动
    重跑，再进引擎；二次拦截不再循环，EngineQaFailed 上抛硬停。
    """
    try:
        return run_engine(country, as_of)
    except EngineQaFailed as exc:
        logger.warning("步8 QA 拦截，回送步6 repair 一次：%s", str(exc)[:300])
        run_stage(country, "policy-world", as_of, api, repair=str(exc))
        run_stage(country, "product-implications", as_of, api)
        return run_engine(country, as_of)


def main(argv: list[str]) -> int:
    if "--help" in argv or "-h" in argv:
        print(USAGE)
        return 0
    country, as_of = prepare(argv[1:])
    historical = reuse_historical_snapshot(country, as_of)
    with open_api() as api:
        ensure_k0(country, as_of, api)                                            # 步1 K0
        run_stage(country, "a1", as_of, api)                                      # 步2 A1
        inventory_path = run_stage(country, "landscape", as_of, api)["inventory"]  # 步3 版图
        project_addresses(country, inventory_path, as_of)                         # 步4a 投影地址
        if historical is None:
            download_sources(country, as_of)                                      # 步4b 下载
        folder = prepare_evidence(api, country, as_of, fresh=True)
        run_stage(country, "policy-world", as_of, api)
        run_stage(country, "product-implications", as_of, api)
        run_engine_with_repair(country, as_of, api)
        produce(api, country, as_of, folder)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
