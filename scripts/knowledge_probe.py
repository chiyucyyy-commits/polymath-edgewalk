#!/usr/bin/env python3
"""Probe the local Bohrium CLI and knowledge/literature capabilities.

The probe is read-only: it runs `bohr auth status`, `bohr kb list`, and
`--help` on selected subcommands. It never prints credentials and never
uploads or modifies anything.

Use it before a learning run so the agent knows whether it can use:
  - bohr kb search (a specific knowledge base)
  - bohr paper search (academic papers)
  - bohr wiki search (SciencePedia terms)
  - bohr lkm search (claims/questions/reasoning graphs)
and which fallback tools it needs otherwise.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"

COMMANDS = {
    "paper_search": ["paper", "search", "--help"],
    "kb_list": ["kb", "list", "--help"],
    "kb_search": ["kb", "search", "--help"],
    "wiki_search": ["wiki", "search", "--help"],
    "lkm_search": ["lkm", "search", "--help"],
    "pdf_parse": ["pdf", "parse", "--help"],
}


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass


def _run(cmd: list[str], timeout: int = 15) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except Exception as exc:  # noqa: BLE001
        return 1, "", str(exc)


def _parse_json(text: str) -> Any:
    text = (text or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:  # noqa: BLE001
        # Some commands print a leading line before JSON; try the first '{'
        start = text.find("{")
        if start >= 0:
            try:
                return json.loads(text[start:])
            except Exception:  # noqa: BLE001
                return None
    return None


def probe(probe_kb: bool = True) -> dict:
    bohr_path = shutil.which("bohr")
    result: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": date.today().isoformat(),
        "bohr": {
            "available": bool(bohr_path),
            "path": bohr_path,
            "logged_in": None,
            "auth_method": None,
            "host": None,
        },
        "commands": {},
        "knowledge_bases": [],
        "fallback_tools": ["paper_search", "web_search", "web_fetch"],
        "recommendation": "",
        "notes": [],
    }
    if not bohr_path:
        result["recommendation"] = "bohr CLI not found; use paper_search / web_search / web_fetch and mark Bohrium usage as false."
        result["notes"].append("Install and sign in to the Bohrium CLI to use bohr kb/paper/wiki/lkm.")
        return result

    # On Windows the CLI is often installed as a .CMD shim. CreateProcess cannot
    # execute a .CMD directly, so route those calls through cmd /c. On POSIX,
    # invoke the resolved path directly.
    def _bohr(args: list[str]) -> tuple[int, str, str]:
        if os.name == "nt" and str(bohr_path).lower().endswith((".cmd", ".bat")):
            return _run(["cmd", "/c", str(bohr_path), *args])
        return _run([str(bohr_path), *args])

    code, out, err = _bohr(["auth", "status", "-o", "json"])
    parsed = _parse_json(out)
    if isinstance(parsed, dict) and parsed.get("ok"):
        data = parsed.get("data") or {}
        result["bohr"]["logged_in"] = bool(data.get("logged_in"))
        result["bohr"]["auth_method"] = data.get("auth_method")
        result["bohr"]["host"] = data.get("host")
    else:
        result["notes"].append("bohr auth status did not return ok; check login state.")

    for name, cmd in COMMANDS.items():
        rc, _out, _err = _bohr(cmd)
        result["commands"][name] = rc == 0

    if probe_kb:
        code, out, err = _bohr(["kb", "list", "-o", "json"])
        parsed = _parse_json(out)
        if isinstance(parsed, dict) and parsed.get("ok"):
            items = (parsed.get("data") or {}).get("items") or []
            for item in items:
                if isinstance(item, dict):
                    result["knowledge_bases"].append(
                        {
                            "id": item.get("id") or item.get("kb_id") or item.get("knowledge_base_id"),
                            "name": item.get("name") or item.get("title") or "",
                            "raw_keys": sorted(item.keys()),
                        }
                    )
            if not items:
                result["notes"].append("No Bohrium knowledge bases found; use paper/wiki/lkm search or create a KB first.")
        else:
            result["notes"].append("bohr kb list did not return ok; KB integration may be unavailable.")

    available_cmds = [k for k, v in result["commands"].items() if v]
    if result["bohr"]["logged_in"] and available_cmds:
        result["recommendation"] = (
            "Bohrium CLI is available and logged in. Prefer bohr paper search / bohr wiki search / "
            "bohr lkm search; use bohr kb search when a knowledge base id is configured."
        )
    elif not result["bohr"]["logged_in"]:
        result["recommendation"] = "bohr CLI is present but not logged in; use fallback tools or sign in first."
    else:
        result["recommendation"] = "bohr CLI is present but selected commands failed --help; verify the installation."
    result["notes"].append(f"available_commands={available_cmds}")
    return result


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Probe the local Bohrium CLI and knowledge/literature capabilities (read-only).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Example:\n  python -X utf8 scripts/knowledge_probe.py --out bohr_probe.json\n",
    )
    p.add_argument("--out", help="write the probe JSON to this path")
    p.add_argument("--no-kb", action="store_true", help="skip bohr kb list")
    p.add_argument("--require-bohr", action="store_true", help="exit 1 if bohr is unavailable or not logged in")
    p.add_argument("--quiet", action="store_true", help="do not print the JSON")
    return p


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    args = build_parser().parse_args(argv)
    result = probe(probe_kb=not args.no_kb)
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload + "\n", encoding="utf-8")
    if not args.quiet:
        print(payload)
    if args.require_bohr and (not result["bohr"]["available"] or not result["bohr"]["logged_in"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
