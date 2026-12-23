import copy
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4] / "skills" / "legacy" / "au"
sys.path.insert(0, str(ROOT / "scripts"))
from au import gate, inventory, load, lookup, prepare


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestAU(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        (cls.root / "references").mkdir()
        shutil.copy(ROOT / "references" / "review_policy.json", cls.root / "references" / "review_policy.json")
        (cls.root / "text_index").mkdir()
        (cls.root / "pilot" / "screenshots").mkdir(parents=True)
        (cls.root / "pilot" / "screenshots" / "MI02_1440.png").write_bytes(b"png")
        manifest = []
        experts = ["MI01", "MI02", "MI03", "MI04", "MI05", "MI06", "MI07", "MI08", "MI09", "MI10", "MI11"]
        for expert in experts:
            report = cls.root / "reports" / f"{expert}.html"
            report.parent.mkdir(exist_ok=True)
            report.write_text(f"<html>{expert}</html>", encoding="utf-8")
            index = cls.root / "text_index" / f"{expert}.md"
            text = "## 包装\n未匹配包装需要回查\n" if expert == "MI07" else f"## {expert}\nfixture\n"
            index.write_text(text, encoding="utf-8")
            manifest.append({
                "expert": expert, "role": "report", "path": f"reports/{expert}.html",
                "sha256": _sha(report), "index": f"text_index/{expert}.md",
            })
        (cls.root / "snapshot_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.p = prepare("MI02", "L2", root=self.root, unit_ids=["U1"])
        pol = load(self.root / "references" / "review_policy.json")
        digest = self.p["digest"]
        ok = {"state": "通过", "basis": "SYNTHETIC TEST ONLY", "locator": "test locator"}
        self.r = {
            "packet_digest": digest, "self_review_digest": digest, "author": "fixture author",
            "reviewer": "fixture reader", "independence": "SYNTHETIC TEST", "coverage_basis": "fixture",
            "separate_execution": True, "execution_receipt": "fixture", "status": "reviewed",
            "common": {x: copy.copy(ok) for x in self.p["required_common"]},
            "domain": {x: copy.copy(ok) for x in self.p["required_domain"]},
            "core": {"U1": {"scores": {k: 3 for k in pol["rubric"]}, "disposition": "retain",
                            "locator": "fixture", "basis": "fixture"}},
            "blind_freeze": True, "freeze_receipt": "fixture",
            "omission_routes": {k: "fixture" for k in ["predefined", "open", "cross_expert"]},
            "visual": {"packet_digest": digest, "semantic_review": True, "basis": "fixture",
                       "screenshots": ["pilot/screenshots/MI02_1440.png"]},
            "open_blockers": [], "remediation": [],
        }

    def blocked(self):
        self.assertEqual(gate(self.p, self.r, root=self.root)["status"], "blocked")

    def test_inventory(self):
        self.assertEqual(len(inventory(self.root)["MI_experts"]), 11)
        self.assertEqual(inventory(self.root)["invalid"], [])

    def test_valid_fixture_not_approval(self):
        self.assertEqual(gate(self.p, self.r, root=self.root)["status"],
                         "record_conditions_met_pending_authorized_signoff")

    def test_wrong_version(self):
        self.r["packet_digest"] = "bad"
        self.blocked()

    def test_author_self(self):
        self.r["reviewer"] = self.r["author"]
        self.blocked()

    def test_no_separate_execution(self):
        self.r["separate_execution"] = False
        self.blocked()

    def test_missing_common(self):
        del self.r["common"]["AU12"]
        self.blocked()

    def test_partial_common(self):
        self.r["common"]["AU12"]["state"] = "部分"
        self.blocked()

    def test_missing_domain(self):
        self.r["domain"] = {}
        self.blocked()

    def test_core_missing(self):
        self.r["core"] = {}
        self.blocked()

    def test_low_evidence_high_score(self):
        self.r["core"]["U1"]["scores"]["evidence"] = 1
        self.blocked()

    def test_blind_missing(self):
        self.r["blind_freeze"] = False
        self.blocked()

    def test_routes_missing(self):
        del self.r["omission_routes"]["open"]
        self.blocked()

    def test_visual_only_layout(self):
        self.r["visual"]["semantic_review"] = False
        self.blocked()

    def test_screenshot_missing(self):
        self.r["visual"]["screenshots"] = ["missing.png"]
        self.blocked()

    def test_blocker(self):
        self.r["open_blockers"] = ["P0"]
        self.blocked()

    def test_stale_fix(self):
        self.r["remediation"] = [{"closed": True, "recheck_basis": "test", "packet_digest": "old"}]
        self.blocked()

    def test_tamper_packet(self):
        self.p["expert"] = "MI09"
        self.blocked()

    def test_lookup(self):
        self.assertTrue(lookup("未匹配包装", "MI07", root=self.root))

    def test_missing_production_manifest(self):
        if (ROOT / "snapshot_manifest.json").is_file():
            self.skipTest("生产清单已放回")
        with self.assertRaises(FileNotFoundError):
            inventory(ROOT)


if __name__ == "__main__":
    unittest.main()
