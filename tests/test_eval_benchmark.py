import json
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import eval_benchmark  # noqa: E402


class EvalBenchmarkTests(unittest.TestCase):
    def test_research_example_outscores_metaphor_fixture(self) -> None:
        good = eval_benchmark.evaluate_file(
            SKILL_ROOT / "assets" / "examples" / "job-matching" / "expansion.json"
        )
        bad = eval_benchmark.evaluate_file(
            SKILL_ROOT / "tests" / "fixtures" / "invalid_metaphor_only.json"
        )
        self.assertEqual(good["track"], "research")
        self.assertEqual(good["evaluation_scope"], "contract_and_rubric_conformance")
        self.assertTrue(good["validator"]["pass"])
        self.assertGreaterEqual(good["scores"]["overall"], 80.0)
        comp = eval_benchmark.compare_reports(bad, good)
        self.assertTrue(comp["uplift_positive"])
        self.assertGreater(comp["deltas"]["overall"], 10.0)

    def test_learning_example_outscores_no_sources_fixture(self) -> None:
        good = eval_benchmark.evaluate_file(
            SKILL_ROOT / "assets" / "examples" / "irt-adaptive-testing" / "learning_session.json",
            article_path=SKILL_ROOT / "assets" / "examples" / "irt-adaptive-testing" / "article.md",
        )
        bad = eval_benchmark.evaluate_file(
            SKILL_ROOT / "tests" / "fixtures" / "invalid_learning_no_sources.json",
            article_path=SKILL_ROOT / "tests" / "fixtures" / "invalid_article_no_refs.md",
        )
        self.assertEqual(good["track"], "learning")
        self.assertTrue(good["article_provided"])
        self.assertTrue(good["validator"]["pass"])
        self.assertGreaterEqual(good["scores"]["overall"], 85.0)
        self.assertGreaterEqual(good["stakeholders"]["project"], 80.0)
        self.assertGreaterEqual(good["stakeholders"]["agent"], 80.0)
        self.assertGreaterEqual(good["stakeholders"]["harness"], 80.0)
        self.assertGreaterEqual(good["stakeholders"]["user"], 80.0)
        comp = eval_benchmark.compare_reports(bad, good)
        self.assertTrue(comp["uplift_positive"])
        self.assertGreater(comp["deltas"]["overall"], 25.0)

    def test_cross_track_compare_rejected(self) -> None:
        res_path = SKILL_ROOT / "assets" / "examples" / "job-matching" / "expansion.json"
        learn_path = SKILL_ROOT / "assets" / "examples" / "irt-adaptive-testing" / "learning_session.json"
        res_rep = eval_benchmark.evaluate_file(res_path)
        learn_rep = eval_benchmark.evaluate_file(learn_path)
        with self.assertRaises(ValueError):
            eval_benchmark.compare_reports(res_rep, learn_rep)
        rc = eval_benchmark.main(["--compare", str(res_path), str(learn_path)])
        self.assertEqual(rc, 2)

    def test_symmetric_learning_compare_cli(self) -> None:
        bad_sess = SKILL_ROOT / "tests" / "fixtures" / "invalid_learning_no_sources.json"
        bad_art = SKILL_ROOT / "tests" / "fixtures" / "invalid_article_no_refs.md"
        good_sess = SKILL_ROOT / "assets" / "examples" / "irt-adaptive-testing" / "learning_session.json"
        good_art = SKILL_ROOT / "assets" / "examples" / "irt-adaptive-testing" / "article.md"

        # --baseline-article without --compare is a usage error (exit 2)
        self.assertEqual(
            eval_benchmark.main([str(good_sess), "--baseline-article", str(bad_art)]),
            2,
        )

        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "comp.json"
            rc = eval_benchmark.main(
                [
                    "--compare",
                    str(bad_sess),
                    str(good_sess),
                    "--baseline-article",
                    str(bad_art),
                    "--article",
                    str(good_art),
                    "--out",
                    str(out_json),
                ]
            )
            self.assertEqual(rc, 0)
            payload = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(payload["track"], "learning")
            self.assertTrue(payload["uplift_positive"])

    def test_negated_disclaimer_not_counted_as_overclaim(self) -> None:
        honest = {
            "summary": "本报告并不声称显著提升，也不认为该设计是颠覆性方案；This does not prove that X holds.",
            "limitations": ["不可包装为首创或革命性突破"],
        }
        boastful = {"summary": "这是世界领先的颠覆性首创方法，proves that our model wins."}
        self.assertEqual(eval_benchmark._count_overclaim_hits(honest), 0)
        self.assertGreaterEqual(eval_benchmark._count_overclaim_hits(boastful), 2)

    def test_self_test_passes(self) -> None:
        self.assertEqual(eval_benchmark.run_self_test(SKILL_ROOT), 0)


if __name__ == "__main__":
    unittest.main()
