import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import build_release  # noqa: E402
import sync_copies  # noqa: E402


class PackagingSyncTests(unittest.TestCase):
    def test_build_release_allowlist_and_zip_prefix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "dist" / "polymath-edgewalk.zip"
            report = build_release.build_zip(SKILL_ROOT, out)
            self.assertTrue(out.is_file())
            self.assertGreater(report["file_count"], 30)
            with zipfile.ZipFile(out) as zf:
                names = zf.namelist()
            self.assertTrue(all(n.startswith("polymath-edgewalk/") for n in names))
            self.assertIn("polymath-edgewalk/SKILL.md", names)
            self.assertFalse(any("evals/" in n or "co-creation/" in n or "__pycache__" in n for n in names))
            self.assertTrue(any(n.endswith("scripts/domain_compass.py") for n in names))

    def test_sync_manifest_removes_only_stale_managed_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "deployed"
            unmanaged = target / "notes" / "user_keep.txt"
            unmanaged.parent.mkdir(parents=True)
            unmanaged.write_text("keep me", encoding="utf-8")

            r1 = sync_copies.sync_to_target(SKILL_ROOT, target)
            self.assertTrue(r1["ok"], r1)
            self.assertTrue((target / "SKILL.md").is_file())

            stale = target / "scripts" / "obsolete_old_script.py"
            stale.write_text("# old", encoding="utf-8")
            manifest_path = target / sync_copies.MANIFEST_NAME
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["files"].append("scripts/obsolete_old_script.py")
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

            r2 = sync_copies.sync_to_target(SKILL_ROOT, target)
            self.assertTrue(r2["ok"], r2)
            self.assertFalse(stale.exists())
            self.assertIn("scripts/obsolete_old_script.py", r2["removed_stale"])
            self.assertTrue(unmanaged.is_file())

            with self.assertRaises(ValueError):
                sync_copies.sync_to_target(SKILL_ROOT, SKILL_ROOT)


if __name__ == "__main__":
    unittest.main()
