"""Offline checks for the repository's executable skill paths."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "country-report"))

from core import config
from core.flow import pipeline, runtime


def test_single_report_skill():
    assert config.SKILL_DIR == ROOT / "skills" / "country-report" / config.SKILL_NAME
    assert (config.SKILL_DIR / "SKILL.md").is_file()
    assert not (config.ROOT / config.SKILL_NAME).exists()
    for module in (runtime.research, runtime.stages, runtime.render_report, runtime.check_report):
        assert Path(module.__file__).resolve().parent == config.SKILL_DIR / "scripts"
    assert runtime.check_report.TEMPLATE.resolve() == config.SKILL_DIR / "assets/report_template.html"
    assert len(runtime.CHAPTERS) == 13
    for chapter in runtime.CHAPTERS:
        assert pipeline.load_chapter_brief(chapter).strip()


def test_registered_expert_skills_exist():
    registry = json.loads((ROOT / "expert-group/group_registry.json").read_text(encoding="utf8"))
    status = registry["skill_package_status"]
    for expert, path in registry["primary_skills"].items():
        skill = ROOT / path
        assert skill.is_file(), f"{expert}: {path}"
        package = skill.parent
        if expert in status["executable"]:
            assert (package / "scripts").is_dir(), f"{expert} 可执行包缺 scripts"
            assert (package / "references").is_dir(), f"{expert} 可执行包缺 references"
        if expert in status["method_only"]:
            assert not (package / "scripts").exists(), f"{expert} 标成 method_only 却带了 scripts"
    for expert, path in registry["state_paths"].items():
        assert (ROOT / path).is_file(), f"{expert} state_paths 指向缺失文件: {path}"
    for key in ("mi01_current", "mi02_current", "mi06_current"):
        block = registry[key]
        for field, value in block.items():
            if isinstance(value, str) and value.startswith(("skills/", "expert-group/", "country-report/", "tests/")):
                assert (ROOT / value).exists(), f"{key}.{field} 指向缺失文件: {value}"
    lib = registry["shared_services"]["Library"]
    assert lib["status"] == "not_installed_in_this_checkout"
    assert not lib["database"]
