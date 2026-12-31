#!/usr/bin/env python3
"""Sync allowlisted skill files to deployment targets with manifest and doctor check."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_release import collect_files  # noqa: E402

MANIFEST_NAME = ".sync-manifest.json"


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass


def sha256_b64_file(path: Path) -> str:
    return base64.b64encode(hashlib.sha256(path.read_bytes()).digest()).decode("ascii")


def sync_to_target(source_root: Path, target: Path) -> dict:
    source_root = source_root.resolve()
    target = target.resolve()
    if target == source_root:
        raise ValueError("target must not be the canonical source directory itself")
    files = collect_files(source_root)
    new_relpaths: list[str] = []
    expected_hashes: dict[str, str] = {}
    target.mkdir(parents=True, exist_ok=True)

    manifest_path = target / MANIFEST_NAME
    old_managed: list[str] = []
    if manifest_path.is_file():
        try:
            old_data = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(old_data, dict) and isinstance(old_data.get("files"), list):
                old_managed = [str(x) for x in old_data["files"]]
        except (OSError, ValueError):
            old_managed = []

    for src in files:
        rel = src.relative_to(source_root).as_posix()
        dst = target / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(dst.name + f".tmp-{os.getpid()}")
        shutil.copyfile(src, tmp)
        tmp.replace(dst)
        new_relpaths.append(rel)
        expected_hashes[rel] = sha256_b64_file(dst)

    removed_stale: list[str] = []
    new_set = set(new_relpaths)
    for rel in old_managed:
        if rel in new_set:
            continue
        stale = target / rel
        try:
            if stale.is_file():
                stale.unlink()
                removed_stale.append(rel)
        except OSError as exc:
            raise OSError(f"cannot remove stale managed file {stale}: {exc}") from exc

    manifest_path.write_text(
        json.dumps({"source": str(source_root), "files": new_relpaths, "sha256": expected_hashes}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    mismatches = [rel for rel in new_relpaths if not (target / rel).is_file() or sha256_b64_file(target / rel) != expected_hashes[rel]]
    proc = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(target / "scripts" / "init_session.py"), "--doctor"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    doctor_ok = proc.returncode == 0
    try:
        doctor_detail = json.loads(proc.stdout)
        doctor_ok = doctor_ok and bool(doctor_detail.get("ok"))
    except ValueError:
        doctor_detail = {"raw": proc.stdout[-500:], "stderr": proc.stderr[-500:]}

    return {
        "target": str(target),
        "ok": not mismatches and doctor_ok,
        "synced_files": len(new_relpaths),
        "removed_stale": removed_stale,
        "sha256_mismatches": mismatches,
        "doctor_ok": doctor_ok,
        "doctor": doctor_detail,
    }


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    p = argparse.ArgumentParser(description="把白名单 Skill 文件同步到目标目录并跑 doctor 回读校验")
    p.add_argument("--source", default=str(Path(__file__).resolve().parents[1]), help="源 Skill 根目录")
    p.add_argument("--target", action="append", required=True, help="目标目录（可重复多次）")
    args = p.parse_args(argv)
    source = Path(args.source).resolve()
    results = []
    exit_code = 0
    for t in args.target:
        try:
            r = sync_to_target(source, Path(t))
        except (OSError, ValueError) as exc:
            r = {"target": str(t), "ok": False, "error": str(exc)}
        results.append(r)
        if not r.get("ok"):
            exit_code = 1
    print(json.dumps({"ok": exit_code == 0, "results": results}, ensure_ascii=False, indent=2))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
