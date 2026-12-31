import contextlib
from collections import Counter
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import domain_compass  # noqa: E402


class DomainAtlasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.atlas = domain_compass.load_atlas()

    def test_atlas_schema_counts_and_field_integrity(self) -> None:
        self.assertEqual(self.atlas["schema_version"], "2.0")
        signatures = self.atlas["signatures"]
        families = self.atlas["families"]
        domains = self.atlas["domains"]
        self.assertGreaterEqual(len(signatures), 28)
        self.assertLessEqual(len(signatures), 36)
        self.assertTrue(all(isinstance(label, str) and label.strip() for label in signatures.values()))
        self.assertGreaterEqual(len(families), 20)
        self.assertLessEqual(len(families), 30)
        self.assertGreaterEqual(len(domains), 64)
        self.assertLessEqual(len(domains), 90)

        ids = [domain["id"] for domain in domains]
        self.assertEqual(len(ids), len(set(ids)), "domain id must be unique")
        family_counts = Counter(domain["family"] for domain in domains)
        self.assertGreaterEqual(len(family_counts), 20)

        for domain in domains:
            with self.subTest(domain=domain["id"]):
                self.assertRegex(domain["id"], r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")
                self.assertIn(domain["family"], families)
                self.assertIsInstance(domain["name_zh"], str)
                self.assertTrue(domain["name_zh"].strip())
                self.assertIsInstance(domain["name_en"], str)
                self.assertTrue(domain["name_en"].strip())
                self.assertIsInstance(domain["near_cs"], bool)
                self.assertTrue(3 <= len(domain["tags"]) <= 7)
                self.assertEqual(len(domain["tags"]), len(set(domain["tags"])))
                self.assertTrue(set(domain["tags"]).issubset(signatures))
                self.assertTrue(3 <= len(domain["mechanisms"]) <= 5)
                self.assertTrue(all(isinstance(m, str) and len(m) >= 4 for m in domain["mechanisms"]))
                self.assertTrue(3 <= len(domain["query_en"]) <= 5)
                self.assertTrue(all(isinstance(q, str) and len(q.split()) >= 2 for q in domain["query_en"]))
                self.assertIsInstance(domain["cliche_for"], list)
                self.assertTrue(set(domain["cliche_for"]).issubset(signatures))

        expected_cliches = {
            "evolutionary_biology",
            "ant_foraging",
            "free_market_pricing",
            "adaptive_immune",
            "ecosystem_niche",
            "brain_neural_plasticity",
            "generic_queueing",
            "physics_wave_metaphor",
        }
        cliche_domains = {domain["id"] for domain in domains if domain["cliche_for"]}
        self.assertTrue(expected_cliches.issubset(cliche_domains))
        self.assertTrue(self.atlas["domains"][[d["id"] for d in domains].index("generic_queueing")]["near_cs"])


class DomainCompassTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.atlas = domain_compass.load_atlas()

    def test_cliche_sources_excluded_by_default_and_opt_in(self) -> None:
        target = [
            "queue_congestion",
            "explore_exploit",
            "resource_scarcity",
            "boundary_isolation",
            "competition_exclusion",
            "credit_assignment",
        ]
        expected_cliches = {d["id"] for d in self.atlas["domains"] if d["cliche_for"]}
        self.assertGreaterEqual(len(expected_cliches), 4)

        picked = domain_compass.sample_domains(
            target_signatures=target, count=20, seed=11, atlas=self.atlas
        )
        self.assertEqual(len({item["id"] for item in picked}), len(picked))
        self.assertTrue(expected_cliches.isdisjoint({item["id"] for item in picked}))
        for item in picked:
            self.assertEqual(set(item["cliche_avoided"]), expected_cliches)
            self.assertTrue(set(item["shared_tags"]).issubset(target))
            self.assertIn("seen_count", item)
            self.assertTrue(0.0 <= item["distance_score"] <= 1.0)

        opt_in_ids = set()
        for seed in range(30):
            opt_in_ids.update(
                item["id"]
                for item in domain_compass.sample_domains(
                    target_signatures=target,
                    count=5,
                    seed=seed,
                    allow_cliche=True,
                    atlas=self.atlas,
                )
            )
        self.assertTrue(expected_cliches & opt_in_ids)

    def test_colloquial_ban_words_and_list_domains(self) -> None:
        results = domain_compass.sample_domains(
            target_signatures=[], count=30, seed=5,
            exclude_domains=["演化论", "蚁群", "市场经济", "生态位"],
            atlas=self.atlas,
        )
        ids = {item["id"] for item in results}
        self.assertTrue({"evolutionary_biology", "ant_foraging", "free_market_pricing", "ecosystem_niche"}.isdisjoint(ids))
        rc = domain_compass.main(["list-domains"])
        self.assertEqual(rc, 0)

    def test_explicit_domain_and_family_exclusions(self) -> None:
        excluded_name = "进化生物学"
        excluded_id = "coral_symbiosis"
        results = domain_compass.sample_domains(
            target_signatures=[],
            count=12,
            seed=7,
            exclude_domains=[excluded_name, excluded_id],
            exclude_families=["food_fermentation", "games_strategy"],
            atlas=self.atlas,
        )
        ids = {item["id"] for item in results}
        self.assertNotIn("evolutionary_biology", ids)
        self.assertNotIn(excluded_id, ids)
        self.assertTrue(all(item["family"] not in {"food_fermentation", "games_strategy"} for item in results))

    def test_near_cs_strong_downweight_over_many_seeds(self) -> None:
        near_cs_ids = {d["id"] for d in self.atlas["domains"] if d["near_cs"]}
        self.assertTrue(near_cs_ids)
        draws = 0
        trials = 200
        for seed in range(trials):
            sample = domain_compass.sample_domains(
                target_signatures=["queue_congestion", "priority_inversion"],
                count=1,
                seed=seed,
                allow_cliche=True,
                atlas=self.atlas,
            )
            if sample[0]["id"] in near_cs_ids:
                draws += 1
        uniform_expectation = trials * len(near_cs_ids) / len(self.atlas["domains"])
        self.assertLess(draws, uniform_expectation)

        custom_atlas = {
            "signatures": {"s1": "测试", "s2": "测试2"},
            "families": {"f": "F"},
            "domains": [
                {
                    "id": "near_a",
                    "name_zh": "近亲",
                    "name_en": "near",
                    "family": "f",
                    "tags": ["s1", "s2"],
                    "near_cs": True,
                    "cliche_for": [],
                },
                {
                    "id": "far_b",
                    "name_zh": "远域",
                    "name_en": "far",
                    "family": "f",
                    "tags": ["s1"],
                    "near_cs": False,
                    "cliche_for": [],
                },
            ],
        }
        far_draws = sum(
            domain_compass.sample_domains(
                ["s1"], count=1, seed=seed, atlas=custom_atlas
            )[0]["id"]
            == "far_b"
            for seed in range(300)
        )
        self.assertGreater(far_draws, 240)

    def test_ledger_reduces_repeated_domain_weight(self) -> None:
        target_id = "mycorrhizal_networks"
        baseline = Counter(
            domain_compass.sample_domains([], count=1, seed=seed, atlas=self.atlas)[0]["id"]
            for seed in range(600)
        )
        ledger = Counter({target_id: 25, "进化生物学": 4})
        weighted = Counter(
            domain_compass.sample_domains([], count=1, seed=seed, ledger_domains=ledger, atlas=self.atlas)[0]["id"]
            for seed in range(600)
        )
        self.assertLess(weighted[target_id], baseline[target_id] * 0.2)

        listed = domain_compass.sample_domains(
            [], count=5, seed=3, ledger_domains=["mycorrhizal_networks", "mycorrhizal_networks"], atlas=self.atlas
        )
        by_id = {item["id"]: item for item in listed}
        if target_id in by_id:
            self.assertEqual(by_id[target_id]["seen_count"], 2)

        by_zh = domain_compass.sample_domains(
            [], count=8, seed=42, ledger_domains={"进化生物学": 6}, atlas=self.atlas
        )
        seen_lookup = {item["id"]: item["seen_count"] for item in by_zh}
        if "evolutionary_biology" in seen_lookup:
            self.assertEqual(seen_lookup["evolutionary_biology"], 6)

    def test_seed_reproducible_without_replacement_and_empty_signatures(self) -> None:
        for target in (["flow_control", "timing_scheduling"], [], None):
            first = domain_compass.sample_domains(target, count=6, seed=2026, atlas=self.atlas)
            second = domain_compass.sample_domains(target, count=6, seed=2026, atlas=self.atlas)
            self.assertEqual(first, second)
            self.assertEqual(len(first), 6)
            self.assertEqual(len({item["id"] for item in first}), 6)
        self.assertNotEqual(
            [d["id"] for d in domain_compass.sample_domains([], count=6, seed=1, atlas=self.atlas)],
            [d["id"] for d in domain_compass.sample_domains([], count=6, seed=2, atlas=self.atlas)],
        )
        with self.assertRaises(ValueError):
            domain_compass.sample_domains([], count=200, atlas=self.atlas)

    def test_unknown_signature_and_invalid_args_raise_value_error(self) -> None:
        with self.assertRaises(ValueError):
            domain_compass.sample_domains(["not_a_signature"], atlas=self.atlas)
        with self.assertRaises(ValueError):
            domain_compass.sample_domains([], count=0, atlas=self.atlas)

    def test_distance_proxy_formula_and_penalties(self) -> None:
        domain = next(d for d in self.atlas["domains"] if d["id"] == "shell_tube_fouling")
        distance = domain_compass.domain_distance_proxy(domain, domain["tags"])
        self.assertEqual(distance, 0.0)
        full_miss = domain_compass.domain_distance_proxy(domain, ["two_sided_matching"])
        self.assertEqual(full_miss, 1.0)
        near_cs = dict(domain, near_cs=True)
        self.assertGreater(domain_compass.domain_distance_proxy(near_cs, ["flow_control"]), domain_compass.domain_distance_proxy(domain, ["flow_control"]))
        same_family = domain_compass.domain_distance_proxy(
            domain, ["flow_control"], target_families=[domain["family"]]
        )
        self.assertGreater(same_family, domain_compass.domain_distance_proxy(domain, ["flow_control"]))


class DomainCompassCliTests(unittest.TestCase):
    @staticmethod
    def _run_main(args: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            rc = domain_compass.main(args)
        return rc, stdout.getvalue(), stderr.getvalue()

    def test_cli_sample_and_list_signatures(self) -> None:
        rc, out, _ = self._run_main(
            ["sample", "--signatures", "queue_congestion,flow_control", "--count", "4", "--seed", "9"]
        )
        self.assertEqual(rc, 0)
        data = json.loads(out)
        self.assertEqual(len(data["candidates"]), 4)
        self.assertTrue(data["cliche_excluded"])
        self.assertEqual(set(data["signature_labels"]), {"queue_congestion", "flow_control"})
        self.assertIn("排队", data["signature_labels"]["queue_congestion"])

        rc_empty, out_empty, _ = self._run_main(["sample", "--signatures", "", "--count", "2", "--seed", "1"])
        self.assertEqual(rc_empty, 0)
        self.assertEqual(len(json.loads(out_empty)["candidates"]), 2)

        rc_list, out_list, _ = self._run_main(["list-signatures"])
        self.assertEqual(rc_list, 0)
        labels = json.loads(out_list)
        self.assertIn("credit_assignment", labels)
        self.assertIn("信用", labels["credit_assignment"])

        rc_before, out_before, _ = self._run_main(
            ["--atlas", str(SKILL_ROOT / "assets" / "domain_atlas.json"), "sample", "--signatures", "flow_control", "--seed", "4"]
        )
        self.assertEqual(rc_before, 0)
        self.assertEqual(len(json.loads(out_before)["candidates"]), 3)

        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(SKILL_ROOT / "scripts" / "domain_compass.py"),
                "sample",
                "--signatures",
                "feedback_delay",
                "--count",
                "3",
                "--seed",
                "5",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(json.loads(proc.stdout)["candidates"]), 3)

    def test_cli_ledger_missing_and_invalid_and_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "does_not_exist.json"
            rc, out, _ = self._run_main(
                ["sample", "--signatures", "explore_exploit", "--ledger", str(missing), "--count", "3"]
            )
            self.assertEqual(rc, 0)
            self.assertEqual(len(json.loads(out)["candidates"]), 3)

            bad = Path(tmp) / "bad.json"
            bad.write_text("{not valid json", encoding="utf-8")
            rc_bad, _, err_bad = self._run_main(
                ["sample", "--ledger", str(bad)]
            )
            self.assertEqual(rc_bad, 1)
            self.assertTrue(err_bad)

            bad_shape = Path(tmp) / "shape.json"
            bad_shape.write_text(json.dumps({"items": []}), encoding="utf-8")
            self.assertEqual(self._run_main(["sample", "--ledger", str(bad_shape)])[0], 1)

            valid = Path(tmp) / "ledger.json"
            valid.write_text(
                json.dumps({"entries": [{"source_domain": "进化生物学"}, {"source_domain": "进化生物学"}]}),
                encoding="utf-8",
            )
            proc = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-X",
                    "utf8",
                    str(SKILL_ROOT / "scripts" / "domain_compass.py"),
                    "sample",
                    "--signatures",
                    "explore_exploit",
                    "--allow-cliche",
                    "--count",
                    "15",
                    "--ledger",
                    str(valid),
                    "--seed",
                    "3",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)

        self.assertEqual(self._run_main(["sample", "--signatures", "unknown_tag"])[0], 1)
        self.assertEqual(self._run_main(["sample", "--count", "0"])[0], 1)
        self.assertEqual(self._run_main(["sample", "--atlas", str(Path("missing_atlas.json"))])[0], 2)
        self.assertEqual(self._run_main(["--help"])[0], 0)

        help_proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(SKILL_ROOT / "scripts" / "domain_compass.py"), "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(help_proc.returncode, 0)


if __name__ == "__main__":
    unittest.main()
