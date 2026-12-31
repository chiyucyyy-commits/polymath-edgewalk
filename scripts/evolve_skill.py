#!/usr/bin/env python3
"""Closed-loop self-learning and self-evolution engine for polymath-edgewalk.

Turns completed research/learning sessions into structured episodic memory,
detects recurring agent gaps / failure modes / weak benchmark dimensions,
and generates auditable, regression-gated evolution proposals.

Design principles (grounded in Reflexion, ExpeL, and SkillsBench findings):
  - Evidence-backed & idempotent: lessons come from real session JSONs +
    benchmark scores, deduplicated by content SHA-256 fingerprint.
  - Human/gate-in-the-loop: never silently mutates SKILL.md; emits structured
    proposals and enforces overall + per-dimension/stakeholder non-regression.
  - Zero third-party dependencies (Python 3.10+ stdlib only).

Subcommands:
  ingest       extract lessons from a session JSON into evolution_memory.json
  propose      synthesize concrete skill/workflow evolution proposals from memory
  verify-gate  check that a candidate evaluation does not regress vs baseline

Exit codes: 0 success / gate pass, 1 gate fail, 2 input/parse/usage error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from eval_benchmark import compare_reports, evaluate_file  # noqa: E402
from validate_expansion import _as_dict, _as_list, _nonempty_str  # noqa: E402

SCHEMA_VERSION = "1.1"


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass


def _empty_memory() -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "updated_at": date.today().isoformat(),
        "runs": [],
        "agent_gaps": [],
        "agent_implications": [],
        "failure_modes": [],
        "validated_patterns": [],
        "misconceptions": [],
    }


def load_memory(path: Path) -> dict:
    if not path.exists():
        return _empty_memory()
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"memory file must contain a JSON object: {path}")
    base = _empty_memory()
    base.update(data)
    base["schema_version"] = SCHEMA_VERSION
    return base


def _source_label(session_path: Path) -> str:
    """Return a portable `parent/filename` provenance label without local home paths."""
    resolved = session_path.resolve()
    parent_name = resolved.parent.name
    if parent_name and parent_name not in {".", "/"}:
        return f"{parent_name}/{resolved.name}"
    return resolved.name


def _session_fingerprint(session_bytes: bytes, article_bytes: bytes | None = None) -> str:
    digest = hashlib.sha256()
    digest.update(session_bytes)
    if article_bytes is not None:
        digest.update(b"\x00ARTICLE\x00")
        digest.update(article_bytes)
    return digest.hexdigest()[:16]


def _append_unique(
    items: list[dict],
    entry: dict,
    key_field: str,
    *,
    run_fp: str = "",
) -> None:
    val = str(entry.get(key_field, "")).strip()
    if not val:
        return
    for existing in items:
        if str(existing.get(key_field, "")).strip().lower() == val.lower():
            seen_fps = list(existing.get("run_fingerprints") or [])
            sources = set(existing.get("sources") or [])
            sources.update(entry.get("sources") or [])
            existing["sources"] = sorted(sources)
            existing["last_seen"] = entry.get("last_seen", date.today().isoformat())
            if not run_fp or run_fp not in seen_fps:
                if run_fp:
                    seen_fps.append(run_fp)
                    existing["run_fingerprints"] = seen_fps
                existing["count"] = int(existing.get("count", 1)) + 1
            return
    entry.setdefault("count", 1)
    if run_fp:
        entry["run_fingerprints"] = [run_fp]
    items.append(entry)


def ingest_session(
    memory: dict,
    session_path: Path,
    *,
    article_path: Path | None = None,
) -> dict:
    session_bytes = session_path.read_bytes()
    article_bytes = article_path.read_bytes() if article_path else None
    fingerprint = _session_fingerprint(session_bytes, article_bytes)

    if any(
        isinstance(r, dict) and r.get("fingerprint") == fingerprint
        for r in _as_list(memory.get("runs"))
    ):
        return memory

    raw = json.loads(session_bytes.decode("utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"session file must contain a JSON object: {session_path}")

    eval_report = evaluate_file(session_path, article_path=article_path)
    track = eval_report["track"]
    today = date.today().isoformat()
    src_label = _source_label(session_path)

    run_record = {
        "fingerprint": fingerprint,
        "date": str(raw.get("date") or today),
        "ingested_at": today,
        "source": src_label,
        "track": track,
        "title": str(raw.get("title") or raw.get("question") or src_label),
        "validator_pass": eval_report["validator"]["pass"],
        "scores": eval_report["scores"],
        "stakeholders": eval_report["stakeholders"],
    }
    memory["runs"].append(run_record)
    memory["updated_at"] = today

    if track == "learning":
        zpd = _as_dict(raw.get("zpd"))
        plan = _as_dict(raw.get("article_plan"))
        learner = _as_dict(raw.get("learner_state"))
        for gap in _as_list(zpd.get("agent_gaps")):
            if _nonempty_str(gap):
                _append_unique(
                    memory["agent_gaps"],
                    {"text": gap.strip(), "track": track, "last_seen": today, "sources": [src_label]},
                    "text",
                    run_fp=fingerprint,
                )
        for impl in _as_list(plan.get("agent_implications")):
            if _nonempty_str(impl):
                _append_unique(
                    memory["agent_implications"],
                    {"text": impl.strip(), "track": track, "last_seen": today, "sources": [src_label]},
                    "text",
                    run_fp=fingerprint,
                )
        for mis in _as_list(learner.get("misconceptions")):
            text = mis.get("text") if isinstance(mis, dict) else str(mis)
            if _nonempty_str(text):
                _append_unique(
                    memory["misconceptions"],
                    {"text": text.strip(), "track": track, "last_seen": today, "sources": [src_label]},
                    "text",
                    run_fp=fingerprint,
                )
        if eval_report["scores"]["overall"] >= 85.0:
            for link in _as_list(raw.get("concept_chain")):
                if isinstance(link, dict) and _nonempty_str(link.get("link")) and _nonempty_str(link.get("where_it_breaks")):
                    _append_unique(
                        memory["validated_patterns"],
                        {
                            "pattern": f"{link.get('from', '')}->{link.get('to', '')}: {link['link']}",
                            "boundary": link["where_it_breaks"],
                            "track": track,
                            "last_seen": today,
                            "sources": [src_label],
                        },
                        "pattern",
                        run_fp=fingerprint,
                    )
    else:
        frame = _as_dict(raw.get("frame"))
        for ku in _as_list(frame.get("known_unknowns")):
            if _nonempty_str(ku):
                _append_unique(
                    memory["agent_gaps"],
                    {"text": str(ku).strip(), "track": track, "last_seen": today, "sources": [src_label]},
                    "text",
                    run_fp=fingerprint,
                )
        for st in _as_list(raw.get("stress_tests")):
            if isinstance(st, dict) and st.get("verdict") in {"revise", "drop"}:
                reason = str(st.get("reason") or "").strip()
                br_id = str(st.get("bridge_id") or "").strip()
                if reason:
                    _append_unique(
                        memory["agent_implications"],
                        {
                            "text": f"Stress-test {st.get('verdict')} ({br_id}): {reason}",
                            "track": track,
                            "last_seen": today,
                            "sources": [src_label],
                        },
                        "text",
                        run_fp=fingerprint,
                    )
        update = _as_dict(raw.get("cognitive_update"))
        for disc in _as_list(update.get("discarded")):
            if isinstance(disc, dict) and _nonempty_str(disc.get("idea")):
                _append_unique(
                    memory["failure_modes"],
                    {
                        "text": f"{disc['idea']} — {disc.get('reason', '')}".strip(" —"),
                        "track": track,
                        "last_seen": today,
                        "sources": [src_label],
                    },
                    "text",
                    run_fp=fingerprint,
                )
        if eval_report["scores"]["overall"] >= 80.0:
            for br in _as_list(raw.get("bridges")):
                if (
                    isinstance(br, dict)
                    and br.get("evidence_status") in {"verified", "plausible"}
                    and _nonempty_str(br.get("source_claim"))
                ):
                    dis = [d for d in _as_list(br.get("disanalogies")) if _nonempty_str(d)]
                    _append_unique(
                        memory["validated_patterns"],
                        {
                            "pattern": f"[{br.get('operator', '')}] {br.get('source_domain', '')} -> {br.get('target_domain', '')}",
                            "boundary": dis[0] if dis else "",
                            "track": track,
                            "last_seen": today,
                            "sources": [src_label],
                        },
                        "pattern",
                        run_fp=fingerprint,
                    )

    for lim in _as_list(raw.get("limitations")):
        if _nonempty_str(lim):
            _append_unique(
                memory["failure_modes"],
                {"text": lim.strip(), "track": track, "last_seen": today, "sources": [src_label]},
                "text",
                run_fp=fingerprint,
            )

    return memory


def generate_proposals(memory: dict, min_score_threshold: float = 80.0) -> dict:
    runs = _as_list(memory.get("runs"))
    proposals: list[dict] = []

    # 1. Detect weak benchmark dimensions across runs
    dim_totals: dict[str, list[float]] = {}
    for run in runs:
        for k, v in _as_dict(run.get("scores")).items():
            if k == "overall":
                continue
            dim_totals.setdefault(k, []).append(float(v))

    dim_averages = {
        k: round(sum(vs) / len(vs), 1) for k, vs in dim_totals.items() if vs
    }
    for dim, avg in sorted(dim_averages.items(), key=lambda kv: kv[1]):
        if avg < min_score_threshold:
            proposals.append(
                {
                    "id": f"EVO-DIM-{dim.upper()[:12]}",
                    "priority": "P1",
                    "category": "rubric_or_workflow_gap",
                    "target_dimension": dim,
                    "evidence": f"Mean score across {len(dim_totals[dim])} run(s) is {avg} (< {min_score_threshold}).",
                    "action": f"Tighten SKILL.md checklist and validator rules covering `{dim}` and add a regression fixture.",
                    "verification_gate": "Re-run evolve_skill.py verify-gate and require non-negative overall and per-dimension deltas with 0 test regressions.",
                }
            )

    # 2. Recurring agent_gaps -> checklist / reference additions
    gaps = sorted(_as_list(memory.get("agent_gaps")), key=lambda x: -int(x.get("count", 1)))
    for idx, gap in enumerate(gaps[:5], start=1):
        proposals.append(
            {
                "id": f"EVO-GAP-{idx}",
                "priority": "P1" if int(gap.get("count", 1)) >= 2 else "P2",
                "category": "agent_blindspot",
                "evidence": f"Observed across {gap.get('count', 1)} distinct session(s) in {gap.get('sources', [])}: {gap.get('text', '')}",
                "action": "Add an explicit pre-flight retrieval check or reference note so future agent runs do not repeat this gap.",
                "verification_gate": "Verify next run resolves gap in search_log/sources without increasing error count.",
            }
        )

    # 3. Actionable agent_implications -> script/workflow automation
    for idx, impl in enumerate(_as_list(memory.get("agent_implications"))[:5], start=1):
        proposals.append(
            {
                "id": f"EVO-WORKFLOW-{idx}",
                "priority": "P2",
                "category": "workflow_automation",
                "evidence": f"From {impl.get('sources', [])}: {impl.get('text', '')}",
                "action": "Mechanize this lesson into scripts/ or validator rules rather than adding prose to SKILL.md.",
                "verification_gate": "Add unit test + confirm scix-skill-lint 0 error / 0 warn.",
            }
        )

    # 4. Promote high-scoring validated cross-domain patterns
    patterns = _as_list(memory.get("validated_patterns"))
    if patterns:
        proposals.append(
            {
                "id": "EVO-PATTERNS-LIB",
                "priority": "P2",
                "category": "pattern_library_promotion",
                "evidence": f"{len(patterns)} high-scoring cross-domain pattern(s) with explicit boundaries collected.",
                "action": "Curate top validated patterns (with their disanalogies) into assets/examples/ or a reusable pattern catalog.",
                "verification_gate": "Each promoted pattern must retain at least 1 explicit boundary/disanalogy and verified source.",
            }
        )

    track_counts = Counter(r.get("track", "unknown") for r in runs)
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": date.today().isoformat(),
        "total_runs": len(runs),
        "tracks": dict(track_counts),
        "dimension_averages": dim_averages,
        "proposals": proposals,
    }


def render_proposals_md(report: dict) -> str:
    lines = [
        "# Skill Self-Evolution Proposals (`polymath-edgewalk`)",
        "",
        f"- Generated: `{report['generated_at']}`",
        f"- Ingested Runs: `{report['total_runs']}` ({report['tracks']})",
        "",
        "## Dimension Averages",
        "",
        "| Dimension | Mean Score |",
        "|---|---:|",
    ]
    for dim, avg in report["dimension_averages"].items():
        lines.append(f"| `{dim}` | {avg} |")
    lines.extend(["", "## Evolution Proposals", ""])
    if not report["proposals"]:
        lines.append("- No regressions or recurring gaps detected above threshold.")
    else:
        for p in report["proposals"]:
            lines.extend(
                [
                    f"### [{p['priority']}] {p['id']} ({p['category']})",
                    f"- **Evidence**: {p['evidence']}",
                    f"- **Proposed Action**: {p['action']}",
                    f"- **Verification Gate**: {p['verification_gate']}",
                    "",
                ]
            )
    return "\n".join(lines).rstrip() + "\n"


def verify_evolution_gate(
    baseline_path: Path,
    candidate_path: Path,
    *,
    baseline_article_path: Path | None = None,
    article_path: Path | None = None,
    min_delta: float = 0.0,
    max_dim_drop: float = 0.0,
) -> dict:
    base = evaluate_file(baseline_path, article_path=baseline_article_path)
    cand = evaluate_file(candidate_path, article_path=article_path)
    comp = compare_reports(base, cand)

    tol = abs(max_dim_drop)
    regressed_dimensions = {
        k: v for k, v in comp["deltas"].items() if k != "overall" and v < -tol
    }
    regressed_stakeholders = {
        k: v for k, v in comp["stakeholder_deltas"].items() if v < -tol
    }
    passed = (
        cand["validator"]["pass"]
        and comp["deltas"]["overall"] >= min_delta
        and not regressed_dimensions
        and not regressed_stakeholders
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "gate_pass": passed,
        "min_delta": min_delta,
        "max_dim_drop": tol,
        "candidate_validator_pass": cand["validator"]["pass"],
        "regressed_dimensions": regressed_dimensions,
        "regressed_stakeholders": regressed_stakeholders,
        "comparison": comp,
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Closed-loop self-learning and self-evolution engine for polymath-edgewalk.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python -X utf8 scripts/evolve_skill.py ingest --memory evo.json --session assets/examples/irt-adaptive-testing/learning_session.json --article assets/examples/irt-adaptive-testing/article.md\n"
            "  python -X utf8 scripts/evolve_skill.py propose --memory evo.json --md proposals.md\n"
            "  python -X utf8 scripts/evolve_skill.py verify-gate --baseline old.json --candidate new.json --max-dim-drop 0.0\n"
        ),
    )
    sub = p.add_subparsers(dest="command", required=True)

    ing = sub.add_parser("ingest", help="ingest a completed session into evolution memory (idempotent)")
    ing.add_argument("--memory", required=True, help="path to evolution_memory.json (created if missing)")
    ing.add_argument("--session", required=True, help="path to expansion.json or learning_session.json")
    ing.add_argument("--article", help="optional path to article.md (learning track)")
    ing.add_argument("--quiet", action="store_true")

    prop = sub.add_parser("propose", help="generate evidence-backed evolution proposals from memory")
    prop.add_argument("--memory", required=True, help="path to evolution_memory.json")
    prop.add_argument("--threshold", type=float, default=80.0, help="dimension score threshold (default: 80.0)")
    prop.add_argument("--out", help="write JSON proposals to this path")
    prop.add_argument("--md", help="write Markdown proposals to this path")
    prop.add_argument("--quiet", action="store_true")

    gate = sub.add_parser("verify-gate", help="verify candidate does not regress vs baseline")
    gate.add_argument("--baseline", required=True, help="baseline session JSON")
    gate.add_argument("--candidate", required=True, help="candidate session JSON")
    gate.add_argument("--baseline-article", help="optional baseline article.md (learning track)")
    gate.add_argument("--article", help="optional candidate article.md (learning track)")
    gate.add_argument("--min-delta", type=float, default=0.0, help="minimum overall score delta (default: 0.0)")
    gate.add_argument(
        "--max-dim-drop",
        type=float,
        default=0.0,
        help="maximum allowed drop on any individual dimension or stakeholder (default: 0.0)",
    )
    gate.add_argument("--out", help="optional path to write gate JSON")

    return p


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    args = build_parser().parse_args(argv)

    if args.command == "ingest":
        mem_path = Path(args.memory)
        sess_path = Path(args.session)
        art_path = Path(args.article) if args.article else None
        if not sess_path.exists():
            print(f"error: session not found: {sess_path}", file=sys.stderr)
            return 2
        if art_path and not art_path.exists():
            print(f"error: article not found: {art_path}", file=sys.stderr)
            return 2
        try:
            mem = load_memory(mem_path)
            before_runs = len(mem["runs"])
            updated = ingest_session(mem, sess_path, article_path=art_path)
            duplicate_skipped = len(updated["runs"]) == before_runs
            mem_path.parent.mkdir(parents=True, exist_ok=True)
            mem_path.write_text(
                json.dumps(updated, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        except Exception as exc:  # noqa: BLE001
            print(f"error: {exc}", file=sys.stderr)
            return 2
        if not args.quiet:
            print(
                json.dumps(
                    {
                        "ok": True,
                        "memory": str(mem_path),
                        "runs": len(updated["runs"]),
                        "duplicate_skipped": duplicate_skipped,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        return 0

    if args.command == "propose":
        mem_path = Path(args.memory)
        if not mem_path.exists():
            print(f"error: memory not found: {mem_path}", file=sys.stderr)
            return 2
        try:
            mem = load_memory(mem_path)
            report = generate_proposals(mem, min_score_threshold=args.threshold)
            payload = json.dumps(report, ensure_ascii=False, indent=2)
            if args.out:
                out_path = Path(args.out)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(payload + "\n", encoding="utf-8")
            if args.md:
                md_path = Path(args.md)
                md_path.parent.mkdir(parents=True, exist_ok=True)
                md_path.write_text(render_proposals_md(report), encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            print(f"error: {exc}", file=sys.stderr)
            return 2
        if not args.quiet:
            print(payload)
        return 0

    if args.command == "verify-gate":
        base_path = Path(args.baseline)
        cand_path = Path(args.candidate)
        base_art = Path(args.baseline_article) if args.baseline_article else None
        cand_art = Path(args.article) if args.article else None
        if not base_path.exists() or not cand_path.exists():
            print("error: baseline or candidate file not found", file=sys.stderr)
            return 2
        if base_art and not base_art.exists():
            print(f"error: baseline article not found: {base_art}", file=sys.stderr)
            return 2
        if cand_art and not cand_art.exists():
            print(f"error: candidate article not found: {cand_art}", file=sys.stderr)
            return 2
        try:
            result = verify_evolution_gate(
                base_path,
                cand_path,
                baseline_article_path=base_art,
                article_path=cand_art,
                min_delta=args.min_delta,
                max_dim_drop=args.max_dim_drop,
            )
            payload = json.dumps(result, ensure_ascii=False, indent=2)
            if args.out:
                out_path = Path(args.out)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(payload + "\n", encoding="utf-8")
        except Exception as exc:  # noqa: BLE001
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(payload)
        return 0 if result["gate_pass"] else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
