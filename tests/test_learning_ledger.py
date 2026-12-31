import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import learning_ledger  # noqa: E402

SAMPLE_INDEX = """# 认知拓展索引

| 日期 | 标题 | 核心概念 | 档位 | 留下的延伸线 | 原文件 |
|---|---|---|---|---|---|
| 2026-12-21 | 信度与效度 | 信度；效度；真分数 | 第 1 档 | 潜在类别分析 | 2026-12-21_信度与效度.md |
| 2026-12-23 | 名次的价格 | 排序评估；NDCG；AUC | 第 5 档 | 局部依赖检验；IRT 三参数模型 | 2026-12-23_排序评估.md |

## 下一档候选

- 局部依赖检验
- IRT 三参数模型
- 工具变量与断点回归
"""


class LearningLedgerTests(unittest.TestCase):
    def test_parse_markdown_table_and_candidates(self) -> None:
        parsed = learning_ledger.parse_markdown(SAMPLE_INDEX, "index.md", "Demo")
        self.assertEqual(len(parsed["articles"]), 2)
        self.assertEqual(parsed["articles"][0]["title"], "信度与效度")
        self.assertEqual(parsed["articles"][1]["title"], "名次的价格")
        self.assertIn("NDCG", parsed["articles"][1]["terms"])
        self.assertEqual(len(parsed["next_candidates"]), 3)
        self.assertIn("IRT 三参数模型", parsed["next_candidates"])

    def test_build_state_and_check_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.md").write_text(SAMPLE_INDEX, encoding="utf-8")
            state = learning_ledger.build_state([root])
            self.assertEqual(state["stats"]["articles"], 2)
            self.assertEqual(state["stats"]["next_candidates"], 3)
            self.assertIn("NDCG", state["covered_terms"])

            dup = learning_ledger.check_duplicate(state, "名次的价格", ["NDCG"])
            self.assertTrue(dup["duplicate"])
            self.assertTrue(any(m["similarity"] == "exact" for m in dup["matches"]))

            fresh = learning_ledger.check_duplicate(state, "全新的主题", ["主题模型"])
            self.assertFalse(fresh["duplicate"])

    def test_append_row_dry_run_then_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(tmp) / "index.md"
            index.write_text(SAMPLE_INDEX, encoding="utf-8")
            before = index.read_text(encoding="utf-8")

            dry = learning_ledger.append_row(
                index,
                row_date="2026-12-24",
                title="一次只做一道刚刚好的题",
                concepts="IRT 三参数模型；CAT",
                level="第 6 档",
                extension="局部依赖检验；DIF",
                project="CareerMatch",
                source_file="2026-12-24_IRT.md",
                dry_run=True,
            )
            self.assertTrue(dry["ok"])
            self.assertEqual(index.read_text(encoding="utf-8"), before)

            written = learning_ledger.append_row(
                index,
                row_date="2026-12-24",
                title="一次只做一道刚刚好的题",
                concepts="IRT 三参数模型；CAT",
                level="第 6 档",
                extension="局部依赖检验；DIF",
                project="CareerMatch",
                source_file="2026-12-24_IRT.md",
                dry_run=False,
            )
            self.assertTrue(written["ok"])
            after = index.read_text(encoding="utf-8")
            self.assertIn("一次只做一道刚刚好的题", after)
            self.assertEqual(len(after.splitlines()), len(before.splitlines()) + 1)

    def test_parse_bullet_ledger_and_fuzzy_dedup(self) -> None:
        bullet_ledger = """# 认知拓展日课台账

## 2026-12-21 ｜ 第 1 篇
- 标题：项目反应理论与自适应测验入门
- 核心概念：项目反应理论；三参数模型；自适应测验
- 档位：第 3 档
- 延伸线：局部独立性检验；DIF

## 2026-12-22 ｜ 第 2 篇
- **标题**：因果推断中的选择偏倚
- **核心概念**：选择偏倚；Heckman 两步法
"""
        parsed = learning_ledger.parse_markdown(bullet_ledger, "ledger.md", "BulletDemo")
        self.assertEqual(len(parsed["articles"]), 2)
        self.assertEqual(parsed["articles"][0]["date"], "2026-12-21")
        self.assertEqual(parsed["articles"][0]["title"], "项目反应理论与自适应测验入门")
        self.assertEqual(parsed["articles"][1]["title"], "因果推断中的选择偏倚")
        self.assertIn("Heckman", parsed["articles"][1]["terms"])

        state = {"articles": parsed["articles"]}
        # Rephrased Chinese title should trigger fuzzy_bigram match
        fuzzy = learning_ledger.check_duplicate(
            state,
            "自适应测验中的项目反应理论入门",
            ["能力估计"],
            fuzzy_threshold=0.45,
        )
        self.assertTrue(fuzzy["duplicate"])
        self.assertTrue(any(m["similarity"] == "fuzzy_bigram" for m in fuzzy["matches"]))

        # Unrelated topic should not trigger false positive
        clean = learning_ledger.check_duplicate(
            state,
            "分布式共识算法与拜占庭容错",
            ["Paxos", "Raft"],
            fuzzy_threshold=0.45,
        )
        self.assertFalse(clean["duplicate"])

    def test_adaptive_review_schedule(self) -> None:
        again = learning_ledger.compute_review_schedule(
            rating="again", stability_days=5.0, difficulty=5.0, review_date="2026-12-24"
        )
        good = learning_ledger.compute_review_schedule(
            rating="good", stability_days=5.0, difficulty=5.0, review_date="2026-12-24"
        )
        easy = learning_ledger.compute_review_schedule(
            rating="easy", stability_days=5.0, difficulty=5.0, review_date="2026-12-24"
        )
        self.assertEqual(again["recommended_level_delta"], -1)
        self.assertEqual(good["recommended_level_delta"], 1)
        self.assertLess(again["stability_days"], good["stability_days"])
        self.assertLess(good["stability_days"], easy["stability_days"])
        self.assertEqual(len(good["review_schedule"]), 3)
        self.assertGreater(
            good["review_schedule"][1]["after_days"],
            good["review_schedule"][0]["after_days"],
        )


if __name__ == "__main__":
    unittest.main()
