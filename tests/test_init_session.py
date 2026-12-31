import json
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import init_session  # noqa: E402


class InitSessionTests(unittest.TestCase):
    def test_creates_scaffold_and_refuses_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "session"
            rc = init_session.main(
                [
                    "--out",
                    str(out),
                    "--question",
                    "测试问题",
                    "--mode",
                    "quick",
                    "--title",
                    "测试标题",
                    "--decision",
                    "测试决策",
                ]
            )
            self.assertEqual(rc, 0)
            target = out / "expansion.json"
            self.assertTrue(target.exists())
            data = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(data["mode"], "quick")
            self.assertEqual(data["question"], "测试问题")
            self.assertEqual(data["decision"], "测试决策")
            self.assertEqual(data["schema_version"], "1.0")

            rc2 = init_session.main(["--out", str(out), "--question", "另一个问题"])
            self.assertEqual(rc2, 2)
            rc3 = init_session.main(["--out", str(out), "--question", "另一个问题", "--force"])
            self.assertEqual(rc3, 0)
            data2 = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(data2["question"], "另一个问题")

    def test_learning_track_scaffold_and_doctor(self) -> None:
        rc_doc = init_session.main(["--doctor"])
        self.assertEqual(rc_doc, 0)

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "learn_session"
            rc = init_session.main(
                [
                    "--track",
                    "learning",
                    "--out",
                    str(out),
                    "--title",
                    "信息论与探索利用权衡",
                    "--mode",
                    "quick",
                    "--with-workspace",
                ]
            )
            self.assertEqual(rc, 0)
            self.assertTrue((out / "learning_session.json").exists())
            self.assertTrue((out / "article.md").exists())
            self.assertTrue((out / "workspace.json").exists())
            data = json.loads((out / "learning_session.json").read_text(encoding="utf-8"))
            self.assertEqual(data["track"], "learning")
            self.assertEqual(data["title"], "信息论与探索利用权衡")
            self.assertIn("# 信息论与探索利用权衡", (out / "article.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
