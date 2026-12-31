#!/usr/bin/env python3
"""Build a clean polymath-edgewalk release ZIP from an explicit allowlist."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT_FILES = [
    "SKILL.md",
    "README.md",
    "README.zh-CN.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "LICENSE",
    "test-prompts.json",
    ".github/workflows/ci.yml",
]
INCLUDE_DIRS = ("scripts", "references", "assets", "tests")
SKIP_PARTS = {"__pycache__", ".pytest_cache", "_scratch", "output", ".polymath"}


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass


def collect_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for rel in ROOT_FILES:
        p = root / rel
        if not p.is_file():
            raise FileNotFoundError(f"missing required release file: {rel}")
        files.append(p)
    for d in INCLUDE_DIRS:
        base = root / d
        if not base.is_dir():
            raise FileNotFoundError(f"missing release directory: {d}")
        for p in sorted(base.rglob("*")):
            if not p.is_file():
                continue
            if set(p.relative_to(root).parts) & SKIP_PARTS:
                continue
            if p.suffix.lower() in (".pyc", ".pyo"):
                continue
            files.append(p)
    return sorted(set(files), key=lambda p: p.relative_to(root).as_posix())


def build_zip(root: Path, out: Path) -> dict:
    files = collect_files(root)
    out.parent.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, str] = {}
    tmp = out.with_suffix(out.suffix + ".tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in files:
            rel = p.relative_to(root).as_posix()
            arc = f"polymath-edgewalk/{rel}"
            data = p.read_bytes()
            manifest[arc] = hashlib.sha256(data).hexdigest()
            zf.writestr(arc, data)
    tmp.replace(out)
    sha256 = hashlib.sha256(out.read_bytes()).hexdigest()
    report = {
        "ok": True,
        "zip": str(out.resolve()),
        "file_count": len(files),
        "size_bytes": out.stat().st_size,
        "sha256": sha256,
        "files": manifest,
    }
    manifest_path = out.with_suffix(out.suffix + ".manifest.json")
    manifest_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    p = argparse.ArgumentParser(description="构建只含 Skill 白名单资产的 polymath-edgewalk.zip")
    p.add_argument("--root", default=str(Path(__file__).resolve().parents[1]), help="Skill 根目录（默认脚本上级目录）")
    p.add_argument("--out", required=True, help="输出 zip 路径")
    args = p.parse_args(argv)
    try:
        report = build_zip(Path(args.root).resolve(), Path(args.out))
    except (OSError, FileNotFoundError) as exc:
        print(f"error: build failed: {exc}", file=sys.stderr)
        return 2
    summary = {k: report[k] for k in ("ok", "zip", "file_count", "size_bytes", "sha256")}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
