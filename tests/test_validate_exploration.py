import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import validate_exploration  # noqa: E402


def make_brief() -> str:
    return (
        "# 边界漫步猎知简报\n"
        + "这是一段用于达到长度门槛的正文说明。" * 35
        + "\n## 桥接卡\n- 结构映射：源域工艺阀门 → 目标系统入口限速；余热缓冲 → 消息积压。\n"
        "- 断裂点：材料批次可以回炉，实时计数事件不可重复累加。\n"
        "- 本土概念：目标系统已有背压与限流，增量是把限流点前移到入口。\n"
        "- 意外点：淘汰了蚁群和演化老梗，源域来自传统工艺温度控制。\n"
        "- 可证伪预测与放弃条件：若回放延迟下降不足 20% 则放弃。\n"
        "## 新文研读卡\n"
        f"来源：Example ({date.today().year - 1})，DOI: 10.1000/test.42，读级 abstract，证据 plausible。\n"
        "## 台账与下一跳\n台账已写入 1 条新 reading（新增 1 条），bridge 未重复填 DOI。\n"
    )


class ValidateExplorationTests(unittest.TestCase):
    def test_valid_brief_passes_and_self_test(self) -> None:
        report = validate_exploration.validate_text(make_brief())
        self.assertTrue(report["ok"], report["errors"])
        self.assertTrue(validate_exploration.self_test()["ok"])

    def test_missing_core_parts_fail(self) -> None:
        text = make_brief().replace("断裂点：", "难点：").replace("本土概念：", "背景：")
        report = validate_exploration.validate_text(text)
        rules = {e["rule"] for e in report["errors"]}
        self.assertIn("EXP103", rules)
        self.assertIn("EXP104", rules)
        self.assertFalse(report["ok"])

    def test_metadata_cannot_be_verified_and_roam_mode(self) -> None:
        text = (
            make_brief()
            .replace("读级 abstract", "读级 metadata")
            .replace("本土概念：", "背景：")
            + "\nverified: true metadata\n"
        )
        report = validate_exploration.validate_text(text, mode="solve")
        rules = {e["rule"] for e in report["errors"]}
        self.assertIn("EXP110", rules)
        self.assertIn("EXP104", rules)
        roam_only = make_brief().replace("本土概念：", "意外回响：")
        r_roam = validate_exploration.validate_text(roam_only, mode="roam")
        self.assertNotIn("EXP104", [e["rule"] for e in r_roam["errors"]])

    def test_cli_exit_codes_and_out(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            brief = Path(tmp) / "brief.md"
            out = Path(tmp) / "report.json"
            brief.write_text(make_brief(), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(SKILL_ROOT / "scripts" / "validate_exploration.py"),
                 str(brief), "--out", str(out)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(json.loads(out.read_text(encoding="utf-8"))["ok"])
            rc_missing = validate_exploration.main([str(Path(tmp) / "missing.md")])
            self.assertEqual(rc_missing, 2)


if __name__ == "__main__":
    unittest.main()
