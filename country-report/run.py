"""全链执行。取证、专题复审、分章写作和本地渲染使用同一生产流程。"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

from cli import open_api, prepare
from core.config import workspace_for
from core.flow.runtime import read, require
from core.flow.host import EngineQaFailed, run_engine, run_stage
from core.flow.evidence import prepare_evidence
from core.flow.pipeline import produce
from core.flow.stages import ensure_k0
from core.local.acquire import download_sources
from core.local.addresses import project_addresses
from core.local.sources import reuse_historical_snapshot

USAGE = "用法：python country-report/run.py [国家代码] [--resume-policy]"


def run_engine_with_repair(country: str, as_of: str, api, *, resume_policy=False) -> Path:
    """步8 + QA 拦截自动回送 repair 一次（method.md 1.3 ①，problems.md P22）。

    拦截后以失败明细为 repair 指令定向重跑步6（只修缺陷），步7 输入已变随动
    重跑，再进引擎；二次拦截不再循环，EngineQaFailed 上抛硬停。
    """
    try:
        return run_engine(country, as_of)
    except EngineQaFailed as exc:
        logger.warning("步8 QA 拦截，回送步6 repair 一次：%s", str(exc)[:300])
        run_stage(country, "policy-world", as_of, api, repair=str(exc),
                  **({"resume_policy": True} if resume_policy else {}))
        run_stage(country, "product-implications", as_of, api)
        return run_engine(country, as_of)


def main(argv: list[str]) -> int:
    if "--help" in argv or "-h" in argv:
        print(USAGE)
        return 0
    country, as_of = prepare(argv[1:])
    resume = "--resume-policy" in argv
    if resume:
        ws = workspace_for(country)
        manifest = read(ws / "05_facts/current/manifest.json")
        as_of = manifest["as_of"]
        require(manifest["country"] == country, "当前取证批次国家不符")
        for name in ("01_k0/core_brief.json", "02_a1/a1_bundle.json", "03_landscape/inventory.json"):
            require((ws / name).is_file(), f"续跑缺少 {name}")
        logger.info("从第 6 步续跑 %s，沿用当前取证截止日 %s", country, as_of)
    with open_api() as api:
        if not resume:
            historical = reuse_historical_snapshot(country, as_of)
            ensure_k0(country, as_of, api)
            run_stage(country, "a1", as_of, api)
            inventory_path = run_stage(country, "landscape", as_of, api)["inventory"]
            project_addresses(country, inventory_path, as_of)
            if historical is None:
                download_sources(country, as_of)
        folder = prepare_evidence(api, country, as_of, fresh=not resume)
        options = {"resume_policy": True} if resume else {}
        run_stage(country, "policy-world", as_of, api, **options)
        run_stage(country, "product-implications", as_of, api, **options)
        run_engine_with_repair(country, as_of, api, resume_policy=resume)
        produce(api, country, as_of, folder, resume=resume)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
