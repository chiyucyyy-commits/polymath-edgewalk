import json
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import evolve_skill  # noqa: E402


class EvolveSkillTests(unittest.TestCase):
    def test_ingest_and_propose_closed_loop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mem_path = Path(tmp) / "evolution_memory.json"
            prop_md = Path(tmp) / "proposals.md"

            rc1 = evolve_skill.main(
                [
                    "ingest",
                    "--memory",
                    str(mem_path),
                    "--session",
                    str(SKILL_ROOT / "assets" / "examples" / "job-matching" / "expansion.json"),
                    "--quiet",
                ]
            )
            self.assertEqual(rc1, 0)

            rc2 = evolve_skill.main(
                [
                    "ingest",
                    "--memory",
                    str(mem_path),
                    "--session",
                    str(SKILL_ROOT / "assets" / "examples" / "irt-adaptive-testing" / "learning_session.json"),
                    "--article",
                    str(SKILL_ROOT / "assets" / "examples" / "irt-adaptive-testing" / "article.md"),
                    "--quiet",
                ]
            )
            self.assertEqual(rc2, 0)

            mem = json.loads(mem_path.read_text(encoding="utf-8"))
            self.assertEqual(len(mem["runs"]), 2)
            self.assertGreaterEqual(len(mem["agent_gaps"]), 1)
            self.assertGreaterEqual(len(mem["validated_patterns"]), 1)

            rc3 = evolve_skill.main(
                [
                    "propose",
                    "--memory",
                    str(mem_path),
                    "--md",
                    str(prop_md),
                    "--quiet",
                ]
            )
            self.assertEqual(rc3, 0)
            self.assertTrue(prop_md.exists())
            md_text = prop_md.read_text(encoding="utf-8")
            self.assertIn("Evolution Proposals", md_text)

    def test_ingest_idempotency_and_distinct_folder_provenance(self) -> None:
        learn_sess = SKILL_ROOT / "assets" / "examples" / "irt-adaptive-testing" / "learning_session.json"
        learn_art = SKILL_ROOT / "assets" / "examples" / "irt-adaptive-testing" / "article.md"

        with tempfile.TemporaryDirectory() as tmp:
            mem_path = Path(tmp) / "mem.json"
            for _ in range(2):
                rc = evolve_skill.main(
                    [
                        "ingest",
                        "--memory",
                        str(mem_path),
                        "--session",
                        str(learn_sess),
                        "--article",
                        str(learn_art),
                        "--quiet",
                    ]
                )
                self.assertEqual(rc, 0)

            mem = json.loads(mem_path.read_text(encoding="utf-8"))
            self.assertEqual(len(mem["runs"]), 1)
            self.assertEqual(mem["runs"][0]["source"], "irt-adaptive-testing/learning_session.json")
            self.assertTrue(all(g["count"] == 1 for g in mem["agent_gaps"]))

            # A second distinct session in another directory sharing one gap increments count to 2
            other_dir = Path(tmp) / "second-topic"
            other_dir.mkdir(parents=True, exist_ok=True)
            second_data = json.loads(learn_sess.read_text(encoding="utf-8"))
            second_data["title"] = "第二篇独立学习会话"
            second_sess = other_dir / "learning_session.json"
            second_sess.write_text(json.dumps(second_data, ensure_ascii=False, indent=2), encoding="utf-8")

            rc2 = evolve_skill.main(
                [
                    "ingest",
                    "--memory",
                    str(mem_path),
                    "--session",
                    str(second_sess),
                    "--quiet",
                ]
            )
            self.assertEqual(rc2, 0)
            mem2 = json.loads(mem_path.read_text(encoding="utf-8"))
            self.assertEqual(len(mem2["runs"]), 2)
            self.assertEqual(mem2["agent_gaps"][0]["count"], 2)
            self.assertEqual(
                mem2["agent_gaps"][0]["sources"],
                [
                    "irt-adaptive-testing/learning_session.json",
                    "second-topic/learning_session.json",
                ],
            )

    def test_verify_gate_passes_on_uplift_and_fails_on_regression(self) -> None:
        bad = SKILL_ROOT / "tests" / "fixtures" / "invalid_metaphor_only.json"
        good = SKILL_ROOT / "assets" / "examples" / "job-matching" / "expansion.json"

        res_pass = evolve_skill.verify_evolution_gate(bad, good, min_delta=5.0)
        self.assertTrue(res_pass["gate_pass"])

        res_fail = evolve_skill.verify_evolution_gate(good, bad, min_delta=0.0)
        self.assertFalse(res_fail["gate_pass"])

    def test_verify_gate_catches_single_dimension_regression(self) -> None:
        good_path = SKILL_ROOT / "assets" / "examples" / "job-matching" / "expansion.json"
        good_data = json.loads(good_path.read_text(encoding="utf-8"))

        with tempfile.TemporaryDirectory() as tmp:
            # Baseline has 3 read-verified evidence items (higher grounding), but only 1 before/new_question.
            # Candidate drops E3 back to metadata/unverified (grounding regresses by -13.3) while expanding
            # cognitive_update so overall score still rises (+1.6) and validator passes.
            base_data = json.loads(json.dumps(good_data))
            base_data["cognitive_update"]["new_questions"] = ["Holland 六维是否满足单维 IRT 假设？"]
            for ev in base_data["evidence"]:
                if ev.get("id") == "E3":
                    ev["access"] = "abstract"
                    ev["locator"] = "Abstract"
                    ev["quote"] = "Market signaling under information asymmetry."
                    ev["verified"] = True

            cand_data = json.loads(json.dumps(good_data))
            cand_data["cognitive_update"]["before"].append("默认排序指标与测评题量相互独立。")

            base_file = Path(tmp) / "base.json"
            cand_file = Path(tmp) / "cand.json"
            base_file.write_text(json.dumps(base_data, ensure_ascii=False), encoding="utf-8")
            cand_file.write_text(json.dumps(cand_data, ensure_ascii=False), encoding="utf-8")

            gate = evolve_skill.verify_evolution_gate(base_file, cand_file, min_delta=0.0, max_dim_drop=0.0)
            self.assertTrue(gate["candidate_validator_pass"])
            self.assertGreater(gate["comparison"]["deltas"]["overall"], 0.0)
            self.assertFalse(gate["gate_pass"])
            self.assertIn("knowledge_expansion_grounding", gate["regressed_dimensions"])

    def test_bad_json_and_cross_track_return_exit_code_2(self) -> None:
        good_res = SKILL_ROOT / "assets" / "examples" / "job-matching" / "expansion.json"
        good_learn = SKILL_ROOT / "assets" / "examples" / "irt-adaptive-testing" / "learning_session.json"

        with tempfile.TemporaryDirectory() as tmp:
            bad_json = Path(tmp) / "corrupt.json"
            bad_json.write_text("{not valid json", encoding="utf-8")

            rc_gate_corrupt = evolve_skill.main(
                ["verify-gate", "--baseline", str(bad_json), "--candidate", str(good_res)]
            )
            self.assertEqual(rc_gate_corrupt, 2)

            rc_ingest_corrupt = evolve_skill.main(
                ["ingest", "--memory", str(Path(tmp) / "m.json"), "--session", str(bad_json)]
            )
            self.assertEqual(rc_ingest_corrupt, 2)

            rc_cross_track = evolve_skill.main(
                ["verify-gate", "--baseline", str(good_res), "--candidate", str(good_learn)]
            )
            self.assertEqual(rc_cross_track, 2)


if __name__ == "__main__":
    unittest.main()
