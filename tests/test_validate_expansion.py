import json
import sys
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from validate_expansion import Validator, is_valid_identifier, weighted_score  # noqa: E402

FIXTURES = SKILL_ROOT / "tests" / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class ValidateExpansionTests(unittest.TestCase):
    def test_valid_fixture_passes(self) -> None:
        report = Validator(load("valid_standard.json"), "valid_standard.json").run()
        self.assertEqual(report["summary"]["errors"], 0, report["findings"])

    def test_invalid_fixtures_fail(self) -> None:
        for name in (
            "invalid_metaphor_only.json",
            "invalid_verified_no_evidence.json",
            "invalid_bad_identifier.json",
        ):
            with self.subTest(name=name):
                report = Validator(load(name), name).run()
                self.assertGreater(report["summary"]["errors"], 0)

    def test_weighted_score(self) -> None:
        scores = {
            "evidence": 4,
            "mapping_specificity": 4,
            "falsifiability": 4,
            "novelty": 3,
            "feasibility": 3,
        }
        self.assertAlmostEqual(weighted_score(scores), 3.7, places=2)

    def test_verified_bridge_requires_both_source_and_target_side_evidence(self) -> None:
        data = load("valid_standard.json")
        data["bridges"][0]["source_refs"] = ["E1", "E2"]  # both tagged supports='source'
        rep = Validator(data).run()
        self.assertTrue(any(f["rule_id"] == "BRG007" and f["severity"] == "error" for f in rep["findings"]))

    def test_fewer_bridges_allowed_with_explicit_reason_not_without(self) -> None:
        d = load("valid_standard.json")
        d["bridges"] = [d["bridges"][0]]
        d["stress_tests"] = [d["stress_tests"][0]]
        d["stress_tests"].append({**d["stress_tests"][0]})
        r_no_reason = Validator(d).run()
        self.assertTrue(any(f["rule_id"] == "BRG001" for f in r_no_reason["findings"]))
        d["why_fewer_bridges"] = "其余候选桥接在 native_concept_check 中均已被目标领域既有概念覆盖，只保留最有增量的一座。"
        r_with_reason = Validator(d).run()
        self.assertEqual(r_with_reason["summary"]["errors"], 0, r_with_reason["findings"])
        self.assertTrue(any(f["rule_id"] == "BRG015" for f in r_with_reason["findings"]))

    def test_vague_disanalogy_warns(self) -> None:
        d = load("valid_standard.json")
        d["bridges"][0]["disanalogies"] = ["两个领域背景不同。"]
        rep = Validator(d).run()
        self.assertTrue(any(f["rule_id"] == "BRG017" for f in rep["findings"]))

    def test_partial_supports_tags_cannot_bypass_verified_rule(self) -> None:
        d = load("valid_standard.json")
        # refs E1,E2,E5; set E5 target, leave E1/E2 untagged -> E1/E2 must NOT count as explicit source tags
        d["evidence"][0]["supports"] = None
        d["evidence"][1]["supports"] = None
        d["evidence"][-1]["supports"] = "target"
        d["bridges"][0]["source_refs"] = ["E1", "E2", "E5"]
        rep = Validator(d).run()
        self.assertTrue(any(f["rule_id"] == "BRG007" and f["severity"] == "error" for f in rep["findings"]))
        self.assertTrue(any(f["rule_id"] == "BRG016" and f["severity"] == "warn" for f in rep["findings"]))

    def test_identifier_patterns(self) -> None:
        self.assertTrue(is_valid_identifier("doi:10.1037/0022-006X.53.6.774"))
        self.assertTrue(is_valid_identifier("arXiv:2306.10512"))
        self.assertTrue(is_valid_identifier("isbn:9780674576292"))
        self.assertTrue(is_valid_identifier("https://example.org/paper"))
        self.assertFalse(is_valid_identifier("doi:not-a-doi"))
        self.assertFalse(is_valid_identifier(""))


if __name__ == "__main__":
    unittest.main()
