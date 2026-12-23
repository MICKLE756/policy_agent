from pathlib import Path
import json
import sys

import pytest

pytest.importorskip("jsonschema")
pytest.importorskip("plotly")
from jsonschema import validate as json_validate

ROOT = Path(__file__).resolve().parents[4] / "skills" / "legacy" / "insight-visualization"
sys.path.insert(0, str(ROOT / "scripts"))
from render import Renderer, KINDS, CHARTS

B = ROOT
load = lambda x: json.loads((B / x).read_text(encoding="utf-8"))


def test_gallery_components():
    gallery = B / "examples" / "gallery.json"
    if not gallery.is_file():
        pytest.skip("examples/gallery.json 未生成")
    g = load("examples/gallery.json")
    schema = load("references/report.schema.json")
    json_validate(g, schema)
    cs = {c["kind"]: c for gr in g["groups"] for c in gr["components"]}
    assert len(cs) == 60 == len(KINDS)
    assert set(cs) == set(KINDS)
    renderer = Renderer({})
    assert all(renderer.component(c) for c in cs.values())
    assert len(renderer.plots) == 37
    assert CHARTS


def test_mi09_adapter_absent_is_documented():
    adapter = B / "scripts" / "adapt_mi09.py"
    frozen = B / "examples" / "mi09_v27_frozen.json"
    if adapter.is_file() and frozen.is_file():
        pytest.skip("MI09 迁移材料已放回，需恢复原对照测试")
    assert not adapter.is_file()
    assert not frozen.is_file()
