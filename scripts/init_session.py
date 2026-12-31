#!/usr/bin/env python3
"""Create a new polymath-edgewalk session directory or run diagnostics.

Supports both tracks:
  - research (EDGE-5): creates `expansion.json`
  - learning (ZPD-6): creates `learning_session.json`, `article.md`, and optional `workspace.json`
And `--doctor` for a one-command offline health check of the skill installation.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import date
from pathlib import Path

SCHEMA_VERSION = "1.0"
MODES = {"quick", "standard", "deep"}
TRACKS = {"research", "learning"}


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass


def run_doctor(skill_root: Path) -> dict:
    """Inspect local skill integrity and runtime prerequisites (offline, read-only)."""
    required_files = [
        "SKILL.md",
        "assets/expansion.template.json",
        "assets/learning_session.template.json",
        "assets/article.template.md",
        "assets/workspace.template.json",
        "scripts/validate_expansion.py",
        "scripts/validate_learning.py",
        "scripts/render_report.py",
        "scripts/learning_ledger.py",
        "scripts/knowledge_probe.py",
        "scripts/eval_benchmark.py",
        "scripts/evolve_skill.py",
        "assets/domain_atlas.json",
        "scripts/curiosity_ledger.py",
        "scripts/domain_compass.py",
        "scripts/paper_harvest.py",
        "scripts/validate_exploration.py",
    ]
    missing = [rel for rel in required_files if not (skill_root / rel).exists()]
    py_ok = sys.version_info >= (3, 10)
    bohr_path = shutil.which("bohr")
    ok = py_ok and not missing
    return {
        "schema_version": SCHEMA_VERSION,
        "ok": ok,
        "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "python_supported": py_ok,
        "skill_root": str(skill_root),
        "missing_files": missing,
        "bohr_cli_detected": bool(bohr_path),
        "notes": (
            ["All required skill assets and scripts are present."]
            if ok
            else [f"Missing files: {missing}" if missing else "Python 3.10+ is required."]
        ),
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Create a polymath-edgewalk session scaffold (research or learning) or run --doctor.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python -X utf8 scripts/init_session.py --doctor\n"
            "  python -X utf8 scripts/init_session.py --out session --question \"...\" --mode standard\n"
            "  python -X utf8 scripts/init_session.py --track learning --out session --title \"...\" --mode standard\n"
        ),
    )
    p.add_argument("--doctor", action="store_true", help="run offline skill installation health check and exit")
    p.add_argument("--track", choices=sorted(TRACKS), default="research", help="research (default) or learning")
    p.add_argument("--out", help="output directory for the session")
    p.add_argument("--question", default="", help="research question, claim or problem statement (required for research track)")
    p.add_argument("--mode", choices=sorted(MODES), default="standard", help="quick, standard or deep (default: standard)")
    p.add_argument("--language", choices=["zh", "en"], default="zh", help="output language (default: zh)")
    p.add_argument("--title", default="", help="optional session/article title")
    p.add_argument("--decision", default="", help="optional (research): what decision this expansion should inform")
    p.add_argument("--project-context", default="", help="optional (learning): brief project/learning context")
    p.add_argument("--with-workspace", action="store_true", help="optional (learning): also create workspace.json")
    p.add_argument("--force", action="store_true", help="overwrite existing session files")
    return p


def _init_research(args: argparse.Namespace, skill_root: Path) -> int:
    if not args.question.strip():
        print("error: --question is required for --track research", file=sys.stderr)
        return 2
    template_path = skill_root / "assets" / "expansion.template.json"
    if not template_path.exists():
        print(f"error: template not found: {template_path}", file=sys.stderr)
        return 2
    try:
        data = json.loads(template_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot read template: {exc}", file=sys.stderr)
        return 2

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "expansion.json"
    if target.exists() and not args.force:
        print(f"error: {target} already exists; use --force to overwrite", file=sys.stderr)
        return 2

    data["schema_version"] = SCHEMA_VERSION
    data["mode"] = args.mode
    data["language"] = args.language
    data["date"] = date.today().isoformat()
    data["question"] = args.question.strip()
    data["title"] = args.title.strip() or "博学者的边界漫步"
    if args.decision.strip():
        data["decision"] = args.decision.strip()

    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"created: {target}")
    print("")
    print("Next steps:")
    print(f"  1. Fill the scaffold in {target}")
    print(f"  2. Validate: python -X utf8 scripts/validate_expansion.py {target} --out {out_dir / 'validation.json'} --md {out_dir / 'validation.md'}")
    print(f"  3. Render:   python -X utf8 scripts/render_report.py {target} --out {out_dir / 'report.md'} --validation {out_dir / 'validation.json'}")
    return 0


def _init_learning(args: argparse.Namespace, skill_root: Path) -> int:
    session_tpl = skill_root / "assets" / "learning_session.template.json"
    article_tpl = skill_root / "assets" / "article.template.md"
    workspace_tpl = skill_root / "assets" / "workspace.template.json"
    for p in (session_tpl, article_tpl):
        if not p.exists():
            print(f"error: template not found: {p}", file=sys.stderr)
            return 2

    try:
        data = json.loads(session_tpl.read_text(encoding="utf-8"))
        article_text = article_tpl.read_text(encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot read template: {exc}", file=sys.stderr)
        return 2

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    session_target = out_dir / "learning_session.json"
    article_target = out_dir / "article.md"
    workspace_target = out_dir / "workspace.json"

    targets = [session_target, article_target]
    if args.with_workspace:
        targets.append(workspace_target)
    for t in targets:
        if t.exists() and not args.force:
            print(f"error: {t} already exists; use --force to overwrite", file=sys.stderr)
            return 2

    today = date.today().isoformat()
    title = args.title.strip() or args.question.strip() or "认知拓展文章"
    data["schema_version"] = SCHEMA_VERSION
    data["track"] = "learning"
    data["mode"] = args.mode
    data["language"] = args.language
    data["date"] = today
    data["title"] = title
    if args.project_context.strip():
        data["project_context"] = args.project_context.strip()

    session_target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rendered_article = article_text.replace("{{title}}", title).replace("{{date}}", today)
    article_target.write_text(rendered_article, encoding="utf-8")
    created = [session_target, article_target]
    if args.with_workspace and workspace_tpl.exists():
        workspace_target.write_text(workspace_tpl.read_text(encoding="utf-8"), encoding="utf-8")
        created.append(workspace_target)

    for c in created:
        print(f"created: {c}")
    print("")
    print("Next steps:")
    print(f"  1. Probe Bohrium: python -X utf8 scripts/knowledge_probe.py --out {out_dir / 'bohr_probe.json'}")
    print(f"  2. Scan ledger:   python -X utf8 scripts/learning_ledger.py scan --root <archive_dir> --out {out_dir / 'learning_state.json'}")
    print(f"  3. Validate:      python -X utf8 scripts/validate_learning.py {session_target} --article {article_target} --out {out_dir / 'validation.json'} --md {out_dir / 'validation.md'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    args = build_parser().parse_args(argv)
    skill_root = Path(__file__).resolve().parent.parent

    if args.doctor:
        report = run_doctor(skill_root)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["ok"] else 1

    if not args.out:
        print("error: --out is required unless --doctor is set", file=sys.stderr)
        return 2

    if args.track == "learning":
        return _init_learning(args, skill_root)
    return _init_research(args, skill_root)


if __name__ == "__main__":
    raise SystemExit(main())
