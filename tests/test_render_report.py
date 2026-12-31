import json
import sys
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from render_report import render  # noqa: E402

FIXTURES = SKILL_ROOT / "tests" / "fixtures"


class RenderReportTests(unittest.TestCase):
    def test_render_contains_sections_and_question(self) -> None:
        data = json.loads((FIXTURES / "valid_standard.json").read_text(encoding="utf-8"))
        report = render(data)
        self.assertIn("CareerMatch", report)
        self.assertIn("边界诊断", report)
        self.assertIn("跨域桥接", report)
        self.assertIn("最小判别验证", report)
        self.assertIn("证据台账", report)
        self.assertNotIn("TODO", report)

    def test_render_with_validation_summary(self) -> None:
        data = json.loads((FIXTURES / "valid_standard.json").read_text(encoding="utf-8"))
        validation = {"summary": {"errors": 0, "warnings": 1, "infos": 0, "verdict": "pass"}}
        report = render(data, validation=validation)
        self.assertIn("PASS", report.upper())


if __name__ == "__main__":
    unittest.main()
