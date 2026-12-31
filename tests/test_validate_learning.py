import json
import sys
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from validate_learning import LearningValidator  # noqa: E402

FIXTURES = SKILL_ROOT / "tests" / "fixtures"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class ValidateLearningTests(unittest.TestCase):
    def test_valid_fixture_and_article_pass(self) -> None:
        data = load("valid_learning.json")
        article = (FIXTURES / "valid_article.md").read_text(encoding="utf-8")
        report = LearningValidator(data, "valid_learning.json").run(article)
        self.assertEqual(report["summary"]["errors"], 0, report["findings"])
        self.assertGreaterEqual(report["stats"]["article"]["cjk"], 1800)
        self.assertGreaterEqual(report["stats"]["article"]["reference_urls"], 6)

    def test_invalid_session_fixtures_fail(self) -> None:
        for name in ("invalid_learning_duplicate.json", "invalid_learning_no_sources.json"):
            with self.subTest(name=name):
                report = LearningValidator(load(name), name).run()
                self.assertGreater(report["summary"]["errors"], 0)

    def test_article_without_references_fails(self) -> None:
        data = load("valid_learning.json")
        article = (FIXTURES / "invalid_article_no_refs.md").read_text(encoding="utf-8")
        report = LearningValidator(data, "valid_learning.json").run(article)
        self.assertGreater(report["summary"]["errors"], 0)
        self.assertTrue(any(f["rule_id"] == "ART007" for f in report["findings"]))

    def test_missing_three_tier_marker_fails(self) -> None:
        data = load("valid_learning.json")
        article = (FIXTURES / "valid_article.md").read_text(encoding="utf-8")
        article = article.replace("独立能做的", "独立完成")
        report = LearningValidator(data, "valid_learning.json").run(article)
        self.assertGreater(report["summary"]["errors"], 0)
        self.assertTrue(any(f["rule_id"] == "ART003" for f in report["findings"]))


    def test_new_terms_waiver_requires_reason(self) -> None:
        data = load("valid_learning.json")
        article = (FIXTURES / "valid_article.md").read_text(encoding="utf-8")
        data["dedup"]["new_terms"] = []
        data["learner_state"]["unknown_unknowns"] = []
        r1 = LearningValidator(data, "x").run(article)
        self.assertGreater(r1["summary"]["errors"], 0)
        reason = "本篇前沿概念均可由已掌握的 IRT 与 Holland 术语精确表达，强行引入新词只会增加认知负荷。"
        data["no_new_terms_reason"] = reason
        data["dedup"]["no_new_terms_reason"] = reason
        r2 = LearningValidator(data, "x").run(article)
        self.assertEqual(r2["summary"]["errors"], 0, r2["findings"])

    def test_folded_details_answers_count(self) -> None:
        data = load("valid_learning.json")
        article = (FIXTURES / "valid_article.md").read_text(encoding="utf-8")
        import re
        # Replace plain '答：' lines with folded details blocks (keep one '答：' outside? no, make all folded)
        folded = re.sub(r"答\s*[：:]", "ANSWER_MARKER:", article)
        folded = folded.replace("ANSWER_MARKER:", "<details><summary>参考答案（先自己作答）</summary>答：</details>", 1)
        # Build at least min_answered folded blocks without bare 答：
        extra = "\n".join("<details><summary>参考答案</summary><p>答：这是示例解析，给出完整推理步骤与适用边界条件。</p></details>" for _ in range(5))
        stripped = re.sub(r"答\s*[：:]", "解析：", article) + "\n\n## 检索练习\n" + extra
        r = LearningValidator(data, "x").run(stripped)
        self.assertFalse(any(f["rule_id"] == "ART006" and f["severity"] == "error" for f in r["findings"]), r["findings"])


    def test_mixed_folded_and_plain_answers_and_empty_details(self) -> None:
        import re
        data = load("valid_learning.json")
        article = (FIXTURES / "valid_article.md").read_text(encoding="utf-8")
        # 2 plain answers outside details + 1 folded answer WITHOUT bare '答：' should count as 3
        stripped = re.sub(r"答\s*[：:]", "解析：", article)
        extra = "\n\n## 检索练习\n1. Q1？\n答：这是完整解析一\n2. Q2？\n答：这是完整解析二\n<details><summary>参考答案</summary>第三个完整解答内容</details>"
        r_ok = LearningValidator(data, "x").run(stripped + extra)
        self.assertFalse(any(f["rule_id"] == "ART006" and f["severity"] == "error" for f in r_ok["findings"]), r_ok["findings"])
        self.assertTrue(any(f["rule_id"] == "ART011" for f in r_ok["findings"]) is False)
        # Empty details blocks must NOT count
        empty_blocks = "\n".join("<details><summary>参考答案</summary></details>" for _ in range(6))
        r_empty = LearningValidator(data, "x").run(stripped + "\n\n" + empty_blocks)
        self.assertTrue(any(f["rule_id"] == "ART006" and f["severity"] == "error" for f in r_empty["findings"]))


if __name__ == "__main__":
    unittest.main()
