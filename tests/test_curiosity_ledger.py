import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import curiosity_ledger  # noqa: E402


def run_main(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = curiosity_ledger.main(argv)
    raw = buf.getvalue()
    payload = json.loads(raw) if raw.strip() else {}
    return code, payload


def base_entry(**overrides):
    entry = {
        "kind": "reading",
        "source_domain": "mycology",
        "title": "菌丝网络中的资源分配机制",
        "doi": "",
        "mechanism": "菌丝通过渗透压梯度调节养分运输",
        "surprise": 4,
        "next_question": "菌丝网络在干旱下如何重分配养分？",
    }
    entry.update(overrides)
    return entry


class PathAndStorageTests(unittest.TestCase):
    def test_default_ledger_path_priority(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env_file = root / "env_ledger.json"
            explicit_file = root / "explicit_ledger.json"
            old_cwd = os.getcwd()
            try:
                os.chdir(root)
                with mock.patch.dict(os.environ, {}, clear=False):
                    os.environ.pop("POLYMATH_LEDGER", None)
                    self.assertEqual(
                        curiosity_ledger.default_ledger_path(),
                        Path(".polymath") / "curiosity_ledger.json",
                    )
                with mock.patch.dict(os.environ, {"POLYMATH_LEDGER": str(env_file)}):
                    self.assertEqual(curiosity_ledger.default_ledger_path(), env_file)
                    saved_env = curiosity_ledger.save_ledger(
                        curiosity_ledger._empty_ledger()
                    )
                    self.assertEqual(saved_env, env_file)
                    self.assertTrue(env_file.exists())

                    code, payload = run_main(["init", "--ledger", str(explicit_file)])
                    self.assertEqual(code, 0)
                    self.assertTrue(payload["initialized"])
                    self.assertTrue(explicit_file.exists())
                    self.assertEqual(env_file.read_text(encoding="utf-8").count("entries"), 1)
            finally:
                os.chdir(old_cwd)

    def test_missing_ledger_returns_empty_without_creating_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "nested" / "ledger.json"
            ledger = curiosity_ledger.load_ledger(target)
            self.assertEqual(ledger["schema_version"], "2.0")
            self.assertEqual(ledger["entries"], [])
            self.assertFalse(target.exists())

    def test_atomic_save_and_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "a" / "b" / "curiosity_ledger.json"
            ledger = curiosity_ledger._empty_ledger()
            updated, added, dups = curiosity_ledger.append_entry(ledger, base_entry())
            self.assertTrue(added)
            self.assertEqual(dups, [])
            returned = curiosity_ledger.save_ledger(updated, target)
            self.assertEqual(returned, target)
            self.assertTrue(target.exists())
            leftovers = [p for p in target.parent.iterdir() if p.suffix == ".tmp"]
            self.assertEqual(leftovers, [])

            loaded = curiosity_ledger.load_ledger(target)
            self.assertEqual(len(loaded["entries"]), 1)
            e = loaded["entries"][0]
            self.assertEqual(e["source_domain"], "mycology")
            self.assertEqual(e["status"], "read")
            self.assertEqual(e["access"], "abstract")
            self.assertEqual(e["surprise"], 4)
            self.assertTrue(e["id"])
            self.assertTrue(e["timestamp"])

            saved_again, added_again, _ = curiosity_ledger.append_entry(
                loaded, base_entry(title="完全不同的另一篇标题")
            )
            self.assertTrue(added_again)
            self.assertNotEqual(
                saved_again["entries"][-1]["id"], saved_again["entries"][0]["id"]
            )

    def test_corrupt_or_invalid_structure_raises_value_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "broken.json"
            for content in ("{not valid json", "[1, 2, 3]", '{"entries": "oops"}', "{}"):
                target.write_text(content, encoding="utf-8")
                with self.assertRaises(ValueError):
                    curiosity_ledger.load_ledger(target)


class DedupAndValidationTests(unittest.TestCase):
    def test_normalize_doi(self):
        self.assertEqual(
            curiosity_ledger.normalize_doi("  HTTPS://DOI.ORG/10.1000/ABCDef "),
            "10.1000/abcdef",
        )
        self.assertEqual(
            curiosity_ledger.normalize_doi("doi: 10.1000/XYZ"), "10.1000/xyz"
        )
        self.assertEqual(
            curiosity_ledger.normalize_doi("http://dx.doi.org/10.1/A"), "10.1/a"
        )
        self.assertEqual(curiosity_ledger.normalize_doi(""), "")

    def test_exact_doi_and_arxiv_dedup_and_allow_repeat(self):
        ledger = curiosity_ledger._empty_ledger()
        first, added, _ = curiosity_ledger.append_entry(
            ledger, base_entry(doi="https://doi.org/10.1234/Funghi")
        )
        self.assertTrue(added)
        second, added_again, dups = curiosity_ledger.append_entry(
            first, base_entry(doi="doi:10.1234/funghi", title="另一标题")
        )
        self.assertFalse(added_again)
        self.assertEqual(second, first)
        self.assertEqual(len(second["entries"]), 1)
        self.assertEqual(dups[0]["reason"], "doi")
        self.assertEqual(dups[0]["similarity"], 1.0)

        repeated, added_third, _ = curiosity_ledger.append_entry(
            second, base_entry(doi="10.1234/FUNGHI"), allow_repeat=True
        )
        self.assertTrue(added_third)
        self.assertEqual(len(repeated["entries"]), 2)
        self.assertNotEqual(
            repeated["entries"][0]["id"], repeated["entries"][1]["id"]
        )

        arxiv_ledger = curiosity_ledger._empty_ledger()
        arxiv_ledger, _, _ = curiosity_ledger.append_entry(
            arxiv_ledger,
            base_entry(doi="", url="https://arxiv.org/abs/2301.12345v1", title="预印本"),
        )
        _, arxiv_added, arxiv_dups = curiosity_ledger.append_entry(
            arxiv_ledger, base_entry(doi="arXiv:2301.12345", title="换个名字")
        )
        self.assertFalse(arxiv_added)
        self.assertEqual(arxiv_dups[0]["reason"], "arxiv")

    def test_chinese_fuzzy_title_and_mechanism_duplicates(self):
        ledger = curiosity_ledger._empty_ledger()
        ledger, _, _ = curiosity_ledger.append_entry(
            ledger,
            base_entry(
                title="菌丝网络如何调节森林养分分配",
                mechanism="菌丝网络通过渗透压梯度调节养分运输",
            ),
        )
        fuzzy = curiosity_ledger.find_duplicates(
            ledger, title="菌丝网络怎样调节森林养分分配", threshold=0.55
        )
        self.assertTrue(fuzzy)
        self.assertEqual(fuzzy[0]["reason"], "title")
        self.assertGreaterEqual(fuzzy[0]["similarity"], 0.55)

        updated, added, dups = curiosity_ledger.append_entry(
            ledger,
            base_entry(
                title="菌丝网络怎样调节森林养分分配",
                mechanism="完全不同的机制描述文字",
            ),
        )
        self.assertTrue(added)
        self.assertTrue(any(d["reason"] == "title" for d in dups))
        self.assertEqual(len(updated["entries"]), 2)

        mech_hits = curiosity_ledger.find_duplicates(
            ledger, mechanism="菌丝网络借助渗透压梯度调节养分运输", threshold=0.55
        )
        self.assertTrue(any(d["reason"] == "mechanism" for d in mech_hits))

        clean = curiosity_ledger.find_duplicates(
            ledger, title="拜占庭容错与分布式共识协议", mechanism="Raft 日志复制", threshold=0.55
        )
        self.assertEqual(clean, [])

    def test_entry_validation(self):
        ledger = curiosity_ledger._empty_ledger()
        for bad in (
            {"surprise": 0},
            {"surprise": 6},
            {"surprise": "3"},
            {"kind": "unknown"},
            {"source_domain": "   "},
            {"access": "none"},
            {"status": "bogus"},
        ):
            with self.assertRaises(ValueError):
                curiosity_ledger.append_entry(ledger, base_entry(**bad))

        bridge, added, _ = curiosity_ledger.append_entry(
            ledger,
            base_entry(kind="bridge", access="none", status=None, source_domain="真菌学"),
        )
        self.assertTrue(added)
        self.assertEqual(bridge["entries"][0]["status"], "plausible")
        self.assertEqual(bridge["entries"][0]["source_domain"], "真菌学")


class FrontierSummaryTests(unittest.TestCase):
    def test_open_questions_dedup_recent_five(self):
        ledger = curiosity_ledger._empty_ledger()
        questions = ["Q1", "Q2", "", "Q3", "Q2", "Q4", "Q5", "Q6", "Q7"]
        for i, q in enumerate(questions):
            ledger, added, _ = curiosity_ledger.append_entry(
                ledger,
                base_entry(
                    doi=f"10.9999/q{i}",
                    title=f"标题{i}",
                    next_question=q,
                ),
            )
            self.assertTrue(added)
        summary = curiosity_ledger.frontier_summary(ledger)
        self.assertEqual(summary["open_questions"], ["Q7", "Q6", "Q5", "Q4", "Q2"])

    def test_underexplored_domains_and_repeat_candidates(self):
        atlas = [
            {"id": "mycology", "name_zh": "真菌学", "family": "biology", "tags": ["network"]},
            {"id": "mycology2", "name_zh": "地衣学", "family": "biology", "tags": ["network"]},
            {"id": "ceramics", "name_zh": "陶瓷工艺", "family": "materials", "tags": ["kiln"]},
            {"id": "music", "name_zh": "音乐理论", "family": "art", "tags": ["harmony"]},
            {"id": "myrmecology", "name_zh": "蚁学", "family": "biology", "tags": ["colony"]},
        ]
        ledger = curiosity_ledger._empty_ledger()
        # mycology seen 3 times -> excluded even though tags match
        for i in range(3):
            ledger, _, _ = curiosity_ledger.append_entry(
                ledger,
                base_entry(
                    doi=f"10.1/myc{i}",
                    title=f"真菌{i}",
                    mechanism=f"机制路径{i}",
                ),
            )
        # music seen once with repeated normalized mechanism -> repeat candidate
        for i in range(2):
            ledger, _, _ = curiosity_ledger.append_entry(
                ledger,
                base_entry(
                    kind="insight",
                    source_domain="music",
                    doi=f"10.1/mus{i}",
                    title=f"音乐{i}",
                    mechanism="  张力释放  " if i == 0 else "张力释放",
                    next_question="",
                ),
            )

        summary = curiosity_ledger.frontier_summary(ledger, count=5)
        self.assertEqual(summary["underexplored_domains"], [])
        self.assertEqual(summary["total_entries"], 5)
        self.assertEqual(summary["domain_counts"]["mycology"], 3)
        self.assertEqual(summary["by_kind"]["reading"], 3)
        self.assertEqual(summary["by_kind"]["insight"], 2)
        self.assertEqual(summary["repeat_candidates"][0]["source_domain"], "music")
        self.assertEqual(summary["repeat_candidates"][0]["count"], 2)

        recommended = curiosity_ledger.frontier_summary(
            ledger, atlas=atlas, target_signatures=["network"], count=3
        )["underexplored_domains"]
        ids = [d["id"] for d in recommended]
        self.assertEqual(ids[0], "mycology2")
        self.assertNotIn("mycology", ids)
        self.assertEqual(len(ids), 3)
        self.assertIn("ceramics", ids)
        self.assertIn("myrmecology", ids)

        only_far = curiosity_ledger.frontier_summary(
            ledger, atlas=atlas, target_signatures=["network"], count=2
        )["underexplored_domains"]
        self.assertEqual(len(only_far), 2)

    def test_find_duplicates_kind_filter(self):
        ledger = curiosity_ledger._empty_ledger()
        ledger, _, _ = curiosity_ledger.append_entry(
            ledger, base_entry(kind="reading", title="菌丝网络养分分配机制")
        )
        hits_other_kind = curiosity_ledger.find_duplicates(
            ledger, kind="bridge", title="菌丝网络养分分配机制"
        )
        self.assertEqual(hits_other_kind, [])


class CliTests(unittest.TestCase):
    def test_cli_full_flow_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger_path = root / "sub" / "ledger.json"
            atlas_path = root / "atlas.json"
            atlas_path.write_text(
                json.dumps(
                    {
                        "domains": [
                            {
                                "id": "ceramics",
                                "name_zh": "陶瓷工艺",
                                "family": "materials",
                                "tags": ["thermo"],
                            },
                            {
                                "id": "mycology",
                                "name_zh": "真菌学",
                                "family": "biology",
                                "tags": ["network"],
                            },
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            code, out = run_main(["init", "--ledger", str(ledger_path)])
            self.assertEqual(code, 0)
            self.assertTrue(out["initialized"])
            self.assertTrue(ledger_path.exists())

            # init is idempotent and must not overwrite non-empty ledger
            code, add_out = run_main(
                [
                    "--ledger",
                    str(ledger_path),
                    "add",
                    "--kind",
                    "reading",
                    "--source-domain",
                    "mycology",
                    "--source-family",
                    "biology",
                    "--title",
                    "菌丝网络中的资源分配机制",
                    "--doi",
                    "https://doi.org/10.5555/ABC",
                    "--signatures",
                    "network,thermo",
                    "--surprise",
                    "5",
                    "--next-question",
                    "干旱下菌丝如何重分配碳？",
                ]
            )
            self.assertEqual(code, 0)
            self.assertTrue(add_out["added"])
            self.assertFalse(add_out["duplicate_exact"])

            code, init_again = run_main(["init", "--ledger", str(ledger_path)])
            self.assertEqual(code, 0)
            self.assertFalse(init_again["initialized"])
            self.assertEqual(init_again["total_entries"], 1)
            self.assertEqual(
                len(curiosity_ledger.load_ledger(ledger_path)["entries"]), 1
            )

            # exact duplicate rejected with exit code 0 and --ledger after subcommand
            code, dup_add = run_main(
                [
                    "add",
                    "--ledger",
                    str(ledger_path),
                    "--kind",
                    "bridge",
                    "--source-domain",
                    "ceramics",
                    "--doi",
                    "10.5555/abc",
                    "--access",
                    "none",
                ]
            )
            self.assertEqual(code, 0)
            self.assertFalse(dup_add["added"])
            self.assertTrue(dup_add["duplicate_exact"])

            code, chk = run_main(
                [
                    "check",
                    "--ledger",
                    str(ledger_path),
                    "--doi",
                    "https://doi.org/10.5555/ABC",
                    "--source-domain",
                    "mycology",
                ]
            )
            self.assertEqual(code, 0)
            self.assertTrue(chk["duplicate_exact"])
            self.assertEqual(chk["domain_seen_count"], 1)
            self.assertEqual(len(chk["duplicates"]), 1)

            code, chk_miss = run_main(
                ["--ledger", str(ledger_path), "check", "--title", "拜占庭共识"]
            )
            self.assertEqual(code, 0)
            self.assertFalse(chk_miss["duplicate_exact"])
            self.assertEqual(chk_miss["domain_seen_count"], 0)

            code, frontier = run_main(
                [
                    "frontier",
                    "--ledger",
                    str(ledger_path),
                    "--atlas",
                    str(atlas_path),
                    "--target-signatures",
                    "network",
                    "--count",
                    "5",
                ]
            )
            self.assertEqual(code, 0)
            self.assertEqual(frontier["total_entries"], 1)
            self.assertEqual(
                frontier["open_questions"], ["干旱下菌丝如何重分配碳？"]
            )
            under_ids = [d["id"] for d in frontier["underexplored_domains"]]
            self.assertNotIn("mycology", under_ids)
            self.assertIn("ceramics", under_ids)

            code, stats = run_main(["stats", "--ledger", str(ledger_path)])
            self.assertEqual(code, 0)
            self.assertEqual(stats["total_entries"], 1)
            self.assertEqual(stats["by_kind"]["reading"], 1)
            self.assertEqual(len(stats["recent_entries"]), 1)
            self.assertEqual(stats["recent_entries"][0]["source_domain"], "mycology")

            # parameter validation errors -> exit code 1
            for extra in (
                ["--surprise", "0"],
                ["--surprise", "9"],
                ["--surprise", "not_an_int"],
                ["--access", "invalid"],
            ):
                code, err = run_main(
                    [
                        "add",
                        "--ledger",
                        str(ledger_path),
                        "--kind",
                        "reading",
                        "--source-domain",
                        "mycology",
                        *extra,
                    ]
                )
                self.assertEqual(code, 1, msg=str(extra))
                self.assertIn("error", err)

            code, _ = run_main(["add", "--ledger", str(ledger_path), "--kind", "reading"])
            self.assertEqual(code, 1)  # missing --source-domain

            # corrupt ledger -> exit code 1
            corrupt = root / "corrupt.json"
            corrupt.write_text("{broken", encoding="utf-8")
            code, _ = run_main(["stats", "--ledger", str(corrupt)])
            self.assertEqual(code, 1)

            # I/O failures -> exit code 2
            code, _ = run_main(["stats", "--ledger", str(root)])  # directory as ledger file
            self.assertEqual(code, 2)
            code, _ = run_main(
                [
                    "frontier",
                    "--ledger",
                    str(ledger_path),
                    "--atlas",
                    str(root / "missing_atlas.json"),
                ]
            )
            self.assertEqual(code, 2)

    def test_cli_default_path_env_and_cwd_and_subprocess(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_cwd = os.getcwd()
            try:
                os.chdir(root)
                clean_env = {k: v for k, v in os.environ.items() if k != "POLYMATH_LEDGER"}
                script = SKILL_ROOT / "scripts" / "curiosity_ledger.py"

                proc = subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        "-X",
                        "utf8",
                        str(script),
                        "add",
                        "--kind",
                        "insight",
                        "--source-domain",
                        "真菌学",
                        "--title",
                        "菌根共生的碳交换",
                        "--next-question",
                        "碳交换是否受氮限制？",
                    ],
                    cwd=str(root),
                    env=clean_env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                )
                self.assertEqual(proc.returncode, 0, msg=proc.stderr)
                out = json.loads(proc.stdout)
                self.assertTrue(out["added"])
                default_file = root / ".polymath" / "curiosity_ledger.json"
                self.assertTrue(default_file.exists())

                proc_stats = subprocess.run(
                    [sys.executable, "-B", "-X", "utf8", str(script), "stats"],
                    cwd=str(root),
                    env=clean_env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                )
                self.assertEqual(proc_stats.returncode, 0)
                self.assertEqual(json.loads(proc_stats.stdout)["total_entries"], 1)

                env_ledger = root / "env_only.json"
                with mock.patch.dict(
                    os.environ, {"POLYMATH_LEDGER": str(env_ledger)}, clear=False
                ):
                    code, out_env = run_main(
                        [
                            "add",
                            "--kind",
                            "insight",
                            "--source-domain",
                            "ceramics",
                            "--title",
                            "窑变与控温",
                        ]
                    )
                    self.assertEqual(code, 0)
                    self.assertTrue(out_env["added"])
                    self.assertTrue(env_ledger.exists())
                    self.assertEqual(
                        len(curiosity_ledger.load_ledger(env_ledger)["entries"]), 1
                    )
                    # --ledger overrides POLYMATH_LEDGER
                    override_ledger = root / "override.json"
                    code, _ = run_main(
                        [
                            "--ledger",
                            str(override_ledger),
                            "init",
                        ]
                    )
                    self.assertEqual(code, 0)
                    self.assertTrue(override_ledger.exists())
            finally:
                os.chdir(old_cwd)



    def test_reading_by_access_separates_bridge_source_access(self) -> None:
        led = curiosity_ledger.load_ledger(None)
        led, _, _ = curiosity_ledger.append_entry(led, {
            "kind": "reading", "source_domain": "kiln", "access": "abstract",
            "mechanism": " kiln source abstract mechanism",
        })
        led, _, _ = curiosity_ledger.append_entry(led, {
            "kind": "bridge", "source_domain": "kiln", "access": "full_text",
            "mechanism": "bridge mapping one", "doi": "",
        })
        s = curiosity_ledger.frontier_summary(led)
        self.assertEqual(s["reading_by_access"]["abstract"], 1)
        self.assertEqual(s["reading_by_access"]["full_text"], 0)
        self.assertEqual(s["by_access"]["full_text"], 1)

if __name__ == "__main__":
    unittest.main()
