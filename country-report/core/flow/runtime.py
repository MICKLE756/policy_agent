"""Use the same scripts and reference files as the distributed skill."""
import sys
from ..config import SKILL_DIR

SCRIPTS = SKILL_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    import research
    import stages
    import render_report
    import check_report
finally:
    sys.path.pop(0)

read = check_report.read_json
require = check_report.require
index = check_report.index_rows
save = research.save
digest = stages.digest
CHAPTERS = research.CHAPTERS
REFS = SKILL_DIR / "references"
TOPICS = sorted(p.stem for p in (REFS / "research-briefs").glob("*.md"))


def refs(*names):
    return "\n".join((REFS / (name + ".md")).read_text(encoding="utf8") for name in names)


def chapter_id(name):
    sid = "industry-baseline" if name == "baseline" else name
    require(sid in CHAPTERS, f"未知章节 {name}，可选 {CHAPTERS}")
    return sid
