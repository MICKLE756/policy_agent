"""路径、环境变量和运行状态。其他模块只从这里取路径。"""

from __future__ import annotations

import json
import os
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
ROOT = PACKAGE_DIR.parent

ENV_FILE = ROOT / ".env"
REPO_ENV = ROOT.parent / ".env"
PROFILES = ROOT / "profiles"
RAW_ROOT = ROOT.parent / "datas" / "raw-data"
WS_ROOT = ROOT.parent / "datas" / "workspaces"

SKILL_NAME = "draft-country-vaping-policy"
SKILL_DIR = ROOT.parent / "skills" / "country-report" / SKILL_NAME
ZIP_PATH = ROOT / "dist" / f"{SKILL_NAME}.zip"

STATE_PATH = ROOT / "state.json"
OUT_ROOT = ROOT.parent / "reports"
LOG_DIR = ROOT.parent / "logs"

TERMINAL = {"completed", "failed", "cancelled", "incomplete"}


def workspace_for(country: str) -> Path:
    """一国运行工作区根（method.md 3.1：K0 群管文件 + 阶段目录）。"""
    return WS_ROOT / country.lower()


def stage_dir(country: str, stage: str) -> Path:
    """阶段目录：``datas/workspaces/<国家>/<stage>/``，按需创建。"""
    path = workspace_for(country) / stage
    path.mkdir(parents=True, exist_ok=True)
    return path


def intake_dir(country: str) -> Path:
    """步4-5 过程痕目录（method.md 3.1 ``04_intake/``）。"""
    return stage_dir(country, "04_intake")


def snapshot_dir(country: str) -> Path:
    """当前下载快照 ``datas/raw-data/<国家>/``。截止日写在底账里，不作为目录名。"""
    return RAW_ROOT / country.upper()


def report_work_dir(country: str) -> Path:
    """当前报告工作目录 ``datas/workspaces/<国家>/09_report/``。"""
    return workspace_for(country) / "09_report"


def report_dir(country: str) -> Path:
    """成品目录 ``reports/<国家>/``：只放给人看的产物（method.md 3.1）。"""
    return OUT_ROOT / country.lower()


def load_env(path: Path | None = None) -> None:
    """读 .env。本目录没有文件时用仓库根目录的 .env。已存在的环境变量不覆盖。"""
    chosen = path or (ENV_FILE if ENV_FILE.exists() else REPO_ENV)
    if not chosen.exists():
        raise SystemExit(f"找不到环境文件：{ENV_FILE} 或 {REPO_ENV}")
    for line in chosen.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value
    os.environ.setdefault("OPENAI_BASE_URL", "https://api.openai.com/v1")


def profile_value(country: str, key: str) -> str | None:
    """读 ``profiles/<国家>.yaml`` 的顶层标量键（简易行解析，不引依赖）。取不到返回 ``None``。"""
    path = PROFILES / f"{country.lower()}.yaml"
    if not path.exists():
        return None
    prefix = f"{key}:"
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(prefix):
            return line.split(":", 1)[1].strip().strip('"').strip("'")
    return None


def product_for(country: str) -> str:
    """产品中文名，发现与成稿提示词用；档案缺失时回退「雾化产品」。"""
    return profile_value(country, "product") or "雾化产品"


def load_state() -> dict:
    if not STATE_PATH.exists():
        return {}
    return json.loads(STATE_PATH.read_text(encoding="utf-8"))


def save_state(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
