"""九步全链（method.md 1.2）：K0 → A1 → 版图 → 投影地址 → 本机下载 →
容器取证 → MI08-A → MI08-B → 入口合成 → 成稿。

用法：python country-report/run.py
      python country-report/run.py FR

拆开跑（验证 UK 用这条，不直接跑本文件）：
      python country-report/drivers/prepare.py UK      # 步1 K0 底稿
      python country-report/drivers/a1.py UK           # 步2 A1 结构平台库
      python country-report/drivers/landscape.py UK    # 步3 版图 → 投影地址
      python country-report/drivers/download.py UK     # 步4 只下载
      python country-report/drivers/mi08a.py UK        # 步6 MI08-A（步5 取证看 make_report）
      python country-report/drivers/mi08b.py UK        # 步7 MI08-B
      python country-report/drivers/mi08run.py UK      # 步8 入口合成（本机脚本，不联网）
      python country-report/drivers/make_report.py UK  # 步5+9 用已有原文取证出报告
"""

from __future__ import annotations

import logging
import shutil
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

from cli import prepare
from core.flow.host import EngineQaFailed, run_engine, run_stage, workspace_for
from core.flow.pipeline import (collect_draft_uploads, draft_upload_notes,
                                run_draft_phase, run_intake_phase)
from core.flow.stages import ensure_k0
from core.local.acquire import download_sources
from core.local.addresses import project_addresses
from core.remote.api import Api, ApiError
from core.remote.skill import build_zip, create_container, publish
from core.remote.transfer import upload_texts
from drivers.make_report import finalize


USAGE = """用法：python country-report/run.py [国家代码]

  默认 US。截止日期、产品名、地址角色与工具家族读 profiles/<国家>.yaml。
  九步全链：K0 → A1 → 版图 → 投影地址 → 下载 → 容器取证 → MI08-A → MI08-B → 入口合成 → 成稿。
  拆开：drivers/prepare.py 步1；drivers/a1.py 步2；drivers/landscape.py 步3；
  drivers/download.py 步4；drivers/mi08a.py 步6；drivers/mi08b.py 步7；
  drivers/mi08run.py 步8；drivers/make_report.py 步5+9。
"""


def _stage_facts(country: str, fact_jsons: list[Path]) -> None:
    """容器取证的本地 facts 拷进工作区，供步6/7（主持层，本机）读取。

    拷贝前清掉 dest 里不在本批次的旧 ``*.json``（防上一轮 hash 前缀副本
    与旧版提取混入本轮输入，problems.md P13）。
    """
    if not fact_jsons:
        return
    dest = workspace_for(country) / "05_facts"
    dest.mkdir(parents=True, exist_ok=True)
    keep = {path.name for path in fact_jsons}
    for old in dest.glob("*.json"):
        if old.name not in keep:
            old.unlink()
    for path in fact_jsons:
        shutil.copy2(path, dest / path.name)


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
    api = Api()
    ensure_k0(country, as_of, api)                                            # 步1 K0
    run_stage(country, "a1", as_of, api)                                      # 步2 A1
    inventory_path = run_stage(country, "landscape", as_of, api)["inventory"]  # 步3 版图
    project_addresses(country, inventory_path, as_of)                         # 步4a 投影地址
    download_sources(country, as_of)                                          # 步4b 下载
    if "api.openai.com" not in api.base:
        raise SystemExit(f"技能上传只接受 https://api.openai.com/v1，当前是 {api.base}")
    zip_path = build_zip()
    skill_id, version = publish(api, zip_path)
    try:
        container_id = create_container(api, country, skill_id, version)
        plan, _facts_remote, fact_jsons = run_intake_phase(api, container_id, country, as_of)  # 步5 取证
    except ApiError as exc:
        raise SystemExit(str(exc)) from exc
    _stage_facts(country, fact_jsons)
    run_stage(country, "policy-world", as_of, api)                            # 步6 MI08-A
    run_stage(country, "product-implications", as_of, api)                    # 步7 MI08-B
    run_engine_with_repair(country, as_of, api)                               # 步8 入口合成（QA 拦截回送 repair 一次）
    fact_jsons = sorted((workspace_for(country) / "05_facts").glob("facts.*.json"))
    uploads = collect_draft_uploads(country, fact_jsons)
    try:
        container_id = create_container(api, country, skill_id, version)      # 步9 新容器
        remote = upload_texts(api, container_id, uploads)
        result, _saved, passed = run_draft_phase(
            api, container_id, country, as_of, plan, remote[:len(fact_jsons)],
            extra=draft_upload_notes(uploads, remote, len(fact_jsons)))
    except ApiError as exc:
        raise SystemExit(str(exc)) from exc
    return finalize(country, as_of, container_id, result, passed)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
