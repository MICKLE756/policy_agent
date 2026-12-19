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
    for expert, path in registry["primary_skills"].items():
        assert (ROOT / path).is_file(), f"{expert}: {path}"
