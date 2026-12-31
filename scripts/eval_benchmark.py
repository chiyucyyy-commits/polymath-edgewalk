#!/usr/bin/env python3
"""Evaluate polymath-edgewalk outputs on 4 literature-grounded rubric dimensions.

Dimensions (0-100 each):
  1. cross_domain_association               (ResearchBench / Gentner Structure-Mapping)
  2. knowledge_expansion_grounding          (SciMON / LiveIdeaBench / Citation Integrity)
  3. cognitive_augmentation_anti_offloading (TutorBench / LearnLM / Maier 2026)
  4. four_stakeholder_utility               (SkillsBench: Project / Agent / Harness / User)

Scope note:
  This evaluator measures schema contract & rubric conformance on structured
  research (`expansion.json`) or learning (`learning_session.json` + `article.md`)
  artifacts. Use it for deterministic regression gates, same-track prompt/workflow
  comparisons, and filtering out metaphor-only or ungrounded outputs. Do NOT score
  raw free-text without-skill outputs directly against structured JSON to claim
  end-to-end Skill uplift; use blind rubric evaluation (`references/evaluation-protocol.md`)
  for end-to-end with-skill vs. without-skill experiments.

Supports:
  - Single artifact evaluation (auto-detects research vs learning track)
  - Paired same-track comparison (--compare baseline.json candidate.json)
  - Built-in discrimination self-test (--self-test)

Zero third-party dependencies (Python 3.10+ stdlib only).
Exit codes: 0 success, 1 self-test failure, 2 input/usage/track-mismatch error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from validate_expansion import (  # noqa: E402
    ACCESS_READ,
    CONDITIONAL_RE,
    GENERIC_DISANALOGY_RE,
    GENERIC_RELATION_RE,
    OVERCLAIM_RE,
    PLACEHOLDER_RE,
    TESTABILITY_RE,
    Validator as ExpansionValidator,
    _as_dict,
    _as_list,
    _nonempty_str,
)
from validate_learning import (  # noqa: E402
    CJK_RE,
    URL_RE,
    LearningValidator,
)

SCHEMA_VERSION = "1.1"
EVALUATION_SCOPE = "contract_and_rubric_conformance"

_SKIP_PLACEHOLDER_KEYS = {
    "identifier",
    "url",
    "retrieved_at",
    "date",
    "id",
    "source",
    "sources",
    "source_refs",
}
_SKIP_OVERCLAIM_KEYS = _SKIP_PLACEHOLDER_KEYS | {
    "limitations",
    "disanalogies",
    "where_it_breaks",
    "quote",
}
_NEGATION_PREFIX_RE = re.compile(
    r"(?:不|未|非|并非|并未|不能|不会|没有|"
    r"\bnot\b|\bno\b|\bnever\b|\bneither\b|\bcannot\b|\bcan't\b|\bdoesn't\b|"
    r"\bdoes\s+not\b|\bdid\s+not\b|\bdo\s+not\b)[^。；！？.!?;,，\n]{0,16}$",
    re.IGNORECASE,
)


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass


def _clamp100(val: float) -> float:
    return round(max(0.0, min(100.0, val)), 1)


def _ratio(num: int | float, den: int | float) -> float:
    if den <= 0:
        return 0.0
    return max(0.0, min(1.0, float(num) / float(den)))


def _detect_track(data: dict) -> str:
    if data.get("track") == "learning" or "zpd" in data or "concept_chain" in data:
        return "learning"
    return "research"


def _count_placeholder_hits(obj: Any) -> int:
    if isinstance(obj, str):
        return len(PLACEHOLDER_RE.findall(obj))
    if isinstance(obj, list):
        return sum(_count_placeholder_hits(item) for item in obj)
    if isinstance(obj, dict):
        return sum(
            _count_placeholder_hits(v)
            for k, v in obj.items()
            if k not in _SKIP_PLACEHOLDER_KEYS
        )
    return 0


def _count_overclaim_hits(obj: Any) -> int:
    if isinstance(obj, str):
        hits = 0
        for match in OVERCLAIM_RE.finditer(obj):
            prefix = obj[max(0, match.start() - 24) : match.start()]
            if not _NEGATION_PREFIX_RE.search(prefix):
                hits += 1
        return hits
    if isinstance(obj, list):
        return sum(_count_overclaim_hits(item) for item in obj)
    if isinstance(obj, dict):
        return sum(
            _count_overclaim_hits(v)
            for k, v in obj.items()
            if k not in _SKIP_OVERCLAIM_KEYS
        )
    return 0


def evaluate_research(data: dict, source_path: str = "<input>") -> dict:
    val = ExpansionValidator(data, source_path=source_path)
    val.run()
    errors = sum(1 for f in val.findings if f["severity"] == "error")
    warns = sum(1 for f in val.findings if f["severity"] == "warn")

    boundaries = [b for b in _as_list(data.get("boundaries")) if isinstance(b, dict)]
    bridges = [b for b in _as_list(data.get("bridges")) if isinstance(b, dict)]
    stress = [s for s in _as_list(data.get("stress_tests")) if isinstance(s, dict)]
    evidence = [e for e in _as_list(data.get("evidence")) if isinstance(e, dict)]
    searches = [s for s in _as_list(data.get("search_log")) if isinstance(s, dict)]
    verification = _as_dict(data.get("verification"))
    update = _as_dict(data.get("cognitive_update"))
    limitations = [x for x in _as_list(data.get("limitations")) if _nonempty_str(x)]

    # 1. Cross-domain association (Gentner / ResearchBench)
    boundary_types = {b.get("type") for b in boundaries if _nonempty_str(b.get("type"))}
    operators = {b.get("operator") for b in bridges if _nonempty_str(b.get("operator"))}
    source_domains = {b.get("source_domain") for b in bridges if _nonempty_str(b.get("source_domain"))}
    bridges_with_mapping = sum(
        1
        for b in bridges
        if len(
            [
                m
                for m in _as_list(b.get("mapping"))
                if isinstance(m, dict)
                and _nonempty_str(m.get("relation"))
                and not GENERIC_RELATION_RE.match(str(m.get("relation")).strip())
            ]
        )
        >= 2
    )
    bridges_with_disanalogy = sum(
        1
        for b in bridges
        if len(
            [
                d
                for d in _as_list(b.get("disanalogies"))
                if _nonempty_str(d) and not GENERIC_DISANALOGY_RE.match(str(d).strip())
            ]
        )
        >= 1
    )
    bridges_with_kill = sum(
        1
        for b in bridges
        if _nonempty_str(b.get("kill_criterion"))
        and len(str(b.get("kill_criterion")).strip()) >= 20
        and (CONDITIONAL_RE.search(str(b.get("kill_criterion"))) or TESTABILITY_RE.search(str(b.get("kill_criterion"))))
    )
    brg_warns = sum(1 for f in val.findings if f["severity"] == "warn" and str(f.get("rule_id", "")).startswith("BRG"))
    n_bridges = max(1, len(bridges))
    d1_cross_domain = _clamp100(
        25.0 * _ratio(len(boundary_types), 4)
        + 20.0 * _ratio(len(operators) + len(source_domains), 6)
        + 20.0 * _ratio(bridges_with_mapping, n_bridges)
        + 20.0 * _ratio(bridges_with_disanalogy, n_bridges)
        + 15.0 * _ratio(bridges_with_kill, n_bridges)
        - min(25.0, brg_warns * 5.0)
    )

    # 2. Knowledge expansion & grounding (SciMON / Citation Integrity)
    read_verified = sum(
        1
        for e in evidence
        if e.get("verified") is True and e.get("access") in ACCESS_READ and _nonempty_str(e.get("locator"))
    )
    non_spec_bridges = sum(1 for b in bridges if b.get("evidence_status") in {"verified", "plausible"})
    placeholders = _count_placeholder_hits(data)
    overclaims = _count_overclaim_hits(data)
    penalty = min(35.0, placeholders * 10.0 + overclaims * 8.0)
    d2_grounding = _clamp100(
        40.0 * _ratio(read_verified, 3)
        + 20.0 * _ratio(len(searches), 3)
        + 20.0 * _ratio(non_spec_bridges, max(1, min(len(bridges), 2)))
        + 20.0 * _ratio(len(evidence), 3)
        - penalty
    )

    # 3. Cognitive augmentation & anti-offloading (Metacognition / Stress-Testing)
    before = [x for x in _as_list(update.get("before")) if _nonempty_str(x)]
    after = [x for x in _as_list(update.get("after")) if _nonempty_str(x)]
    discarded = [x for x in _as_list(update.get("discarded")) if isinstance(x, dict)]
    new_qs = [x for x in _as_list(update.get("new_questions")) if _nonempty_str(x)]
    has_trigger = _nonempty_str(update.get("next_review_trigger"))
    stress_with_rivals = sum(1 for s in stress if len(_as_list(s.get("rival_explanations"))) >= 1)
    d3_cognitive = _clamp100(
        25.0 * _ratio(stress_with_rivals, 2)
        + 20.0 * _ratio(min(len(before), len(after)), 2)
        + 20.0 * _ratio(len(discarded), 1)
        + 20.0 * _ratio(len(new_qs), 2)
        + (15.0 if has_trigger else 0.0)
    )

    # 4. 4-Stakeholder Actionable Utility (SkillsBench)
    hyps = [h for h in _as_list(verification.get("hypotheses")) if isinstance(h, dict)]
    ver_warns = sum(1 for f in val.findings if f["severity"] == "warn" and str(f.get("rule_id", "")).startswith("VER"))
    min_test = str(verification.get("minimal_test") or "").strip()
    dec_rule = str(verification.get("decision_rule") or "").strip()
    stop_cond = str(verification.get("stop_condition") or "").strip()
    project_score = _clamp100(
        (35.0 if len(min_test) >= 30 and TESTABILITY_RE.search(min_test) else (10.0 if min_test else 0.0))
        + (30.0 if len(dec_rule) >= 20 and CONDITIONAL_RE.search(dec_rule) else (8.0 if dec_rule else 0.0))
        + (20.0 if len(stop_cond) >= 20 and (CONDITIONAL_RE.search(stop_cond) or TESTABILITY_RE.search(stop_cond)) else (5.0 if stop_cond else 0.0))
        + 15.0 * _ratio(len(hyps), 2)
        - min(30.0, ver_warns * 10.0)
    )
    agent_score = _clamp100(
        40.0 * _ratio(len(searches), 2)
        + 30.0 * _ratio(len(limitations), 2)
        + 30.0 * _ratio(len(discarded), 1)
    )
    harness_score = _clamp100(
        (60.0 if errors == 0 else max(0.0, 60.0 - errors * 20.0))
        + (20.0 if warns == 0 else max(0.0, 20.0 - warns * 5.0))
        + (20.0 if has_trigger else 0.0)
    )
    user_score = _clamp100(
        35.0 * _ratio(bridges_with_disanalogy, n_bridges)
        + 35.0 * _ratio(len(limitations), 2)
        + 30.0 * _ratio(len(new_qs), 2)
    )
    d4_utility = _clamp100((project_score + agent_score + harness_score + user_score) / 4.0)

    integrity_penalty = min(40.0, errors * 12.0)
    overall = _clamp100(
        0.30 * d1_cross_domain
        + 0.25 * d2_grounding
        + 0.20 * d3_cognitive
        + 0.25 * d4_utility
        - integrity_penalty
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "evaluation_scope": EVALUATION_SCOPE,
        "track": "research",
        "source": source_path,
        "validator": {"errors": errors, "warns": warns, "pass": errors == 0},
        "scores": {
            "cross_domain_association": d1_cross_domain,
            "knowledge_expansion_grounding": d2_grounding,
            "cognitive_augmentation_anti_offloading": d3_cognitive,
            "four_stakeholder_utility": d4_utility,
            "overall": overall,
        },
        "stakeholders": {
            "project": project_score,
            "agent": agent_score,
            "harness": harness_score,
            "user": user_score,
        },
        "metrics": {
            "boundary_types": len(boundary_types),
            "bridges": len(bridges),
            "bridges_with_disanalogy": bridges_with_disanalogy,
            "read_level_verified_evidence": read_verified,
            "search_log_entries": len(searches),
            "discarded_ideas": len(discarded),
            "limitations": len(limitations),
        },
    }


def evaluate_learning(
    data: dict,
    *,
    article_text: str | None = None,
    source_path: str = "<input>",
) -> dict:
    val = LearningValidator(data, source_path=source_path)
    val.run(article_text=article_text)
    errors = sum(1 for f in val.findings if f["severity"] == "error")
    warns = sum(1 for f in val.findings if f["severity"] == "warn")

    dedup = _as_dict(data.get("dedup"))
    learner = _as_dict(data.get("learner_state"))
    zpd = _as_dict(data.get("zpd"))
    chain = [c for c in _as_list(data.get("concept_chain")) if isinstance(c, dict)]
    plan = _as_dict(data.get("article_plan"))
    sources = [s for s in _as_list(data.get("sources")) if isinstance(s, dict)]
    searches = [s for s in _as_list(data.get("search_log")) if isinstance(s, dict)]
    adaptation = _as_dict(data.get("adaptation"))
    limitations = [x for x in _as_list(data.get("limitations")) if _nonempty_str(x)]

    # 1. Cross-domain association (concept chain + disanalogies + cross-project transfer)
    chain_with_breaks = sum(1 for c in chain if _nonempty_str(c.get("where_it_breaks")))
    bridges = [b for b in _as_list(zpd.get("bridge_concepts")) if _nonempty_str(b)]
    proj_impl = [p for p in _as_list(plan.get("project_implications")) if _nonempty_str(p)]
    d1_cross_domain = _clamp100(
        30.0 * _ratio(len(chain), 4)
        + 30.0 * _ratio(chain_with_breaks, max(1, len(chain)))
        + 20.0 * _ratio(len(bridges), 2)
        + 20.0 * _ratio(len(proj_impl), 2)
    )

    # 2. Knowledge expansion & grounding (dedup novelty + read-level verified sources)
    unknowns = [u for u in _as_list(learner.get("unknown_unknowns")) if isinstance(u, dict)]
    new_terms = [t for t in _as_list(dedup.get("new_terms")) if _nonempty_str(t)]
    read_verified = sum(
        1
        for s in sources
        if s.get("verified") is True and s.get("access") in ACCESS_READ and _nonempty_str(s.get("locator"))
    )
    article_urls = len(URL_RE.findall(article_text or "")) if article_text else 0
    placeholders = _count_placeholder_hits(data)
    overclaims = _count_overclaim_hits(data)
    if article_text:
        placeholders += _count_placeholder_hits(article_text)
        overclaims += _count_overclaim_hits(article_text)
    penalty = min(35.0, placeholders * 10.0 + overclaims * 8.0)
    url_bonus = 15.0 * _ratio(article_urls, 5) if article_text is not None else 15.0 * _ratio(len(sources), 5)
    d2_grounding = _clamp100(
        (15.0 if dedup.get("checked") is True else 0.0)
        + 20.0 * _ratio(len(unknowns) + len(new_terms), 5)
        + 35.0 * _ratio(read_verified, 5)
        + 15.0 * _ratio(len(searches), 3)
        + url_bonus
        - penalty
    )

    # 3. Cognitive augmentation & anti-offloading (TutorBench / LearnLM / Maier 2026)
    tiers = _as_dict(plan.get("three_tiers"))
    tiers_complete = all(len(_as_list(tiers.get(k))) >= 1 for k in ("independent", "stretch", "not_yet"))
    counter_qs = [q for q in _as_list(plan.get("counter_questions")) if _nonempty_str(q)]
    answered_qs = [q for q in _as_list(plan.get("answered_questions")) if isinstance(q, dict)]
    agent_gaps = [g for g in _as_list(zpd.get("agent_gaps")) if _nonempty_str(g)]
    reviews = [r for r in _as_list(adaptation.get("review_schedule")) if isinstance(r, dict)]
    cjk_ok = True
    if article_text is not None:
        cjk_count = len(CJK_RE.findall(article_text))
        cjk_ok = 800 <= cjk_count <= 5000
    d3_cognitive = _clamp100(
        (20.0 if tiers_complete and _nonempty_str(zpd.get("why_in_zpd")) else 0.0)
        + 20.0 * _ratio(len(counter_qs), 2)
        + 20.0 * _ratio(len(answered_qs), 3)
        + 20.0 * _ratio(len(agent_gaps), 2)
        + 10.0 * _ratio(len(reviews), 3)
        + (10.0 if cjk_ok and _nonempty_str(adaptation.get("difficulty_rule")) else 0.0)
    )

    # 4. 4-Stakeholder Actionable Utility (SkillsBench)
    agent_impl = [a for a in _as_list(plan.get("agent_implications")) if _nonempty_str(a)]
    project_score = _clamp100(
        60.0 * _ratio(len(proj_impl), 2) + 40.0 * _ratio(chain_with_breaks, max(1, len(chain)))
    )
    agent_score = _clamp100(
        40.0 * _ratio(len(agent_gaps), 2)
        + 40.0 * _ratio(len(agent_impl), 1)
        + 20.0 * _ratio(len(searches), 3)
    )
    harness_score = _clamp100(
        (60.0 if errors == 0 else max(0.0, 60.0 - errors * 15.0))
        + (20.0 if warns == 0 else max(0.0, 20.0 - warns * 5.0))
        + (20.0 if _nonempty_str(adaptation.get("next_review_date")) else 0.0)
    )
    user_score = _clamp100(
        (30.0 if tiers_complete else 0.0)
        + 30.0 * _ratio(len(answered_qs), 3)
        + 20.0 * _ratio(len(reviews), 3)
        + 20.0 * _ratio(len(limitations), 2)
    )
    d4_utility = _clamp100((project_score + agent_score + harness_score + user_score) / 4.0)

    integrity_penalty = min(40.0, errors * 12.0)
    overall = _clamp100(
        0.25 * d1_cross_domain
        + 0.25 * d2_grounding
        + 0.25 * d3_cognitive
        + 0.25 * d4_utility
        - integrity_penalty
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "evaluation_scope": EVALUATION_SCOPE,
        "track": "learning",
        "source": source_path,
        "article_provided": article_text is not None,
        "validator": {"errors": errors, "warns": warns, "pass": errors == 0},
        "scores": {
            "cross_domain_association": d1_cross_domain,
            "knowledge_expansion_grounding": d2_grounding,
            "cognitive_augmentation_anti_offloading": d3_cognitive,
            "four_stakeholder_utility": d4_utility,
            "overall": overall,
        },
        "stakeholders": {
            "project": project_score,
            "agent": agent_score,
            "harness": harness_score,
            "user": user_score,
        },
        "metrics": {
            "concept_chain_links": len(chain),
            "chain_with_where_it_breaks": chain_with_breaks,
            "unknown_unknowns": len(unknowns),
            "read_level_verified_sources": read_verified,
            "answered_questions": len(answered_qs),
            "agent_gaps": len(agent_gaps),
            "project_implications": len(proj_impl),
            "limitations": len(limitations),
        },
    }


def evaluate_file(json_path: Path, article_path: Path | None = None) -> dict:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"session file must contain a JSON object: {json_path}")
    track = _detect_track(data)
    if track == "learning":
        article_text = article_path.read_text(encoding="utf-8") if article_path else None
        return evaluate_learning(data, article_text=article_text, source_path=str(json_path))
    return evaluate_research(data, source_path=str(json_path))


def compare_reports(baseline: dict, candidate: dict) -> dict:
    base_track = baseline.get("track")
    cand_track = candidate.get("track")
    if base_track != cand_track:
        raise ValueError(
            f"cannot compare different tracks: baseline is {base_track!r}, candidate is {cand_track!r}"
        )
    deltas = {}
    for key, cand_val in candidate["scores"].items():
        base_val = baseline["scores"].get(key, 0.0)
        deltas[key] = round(cand_val - base_val, 1)
    stakeholder_deltas = {}
    for key, cand_val in candidate["stakeholders"].items():
        base_val = baseline["stakeholders"].get(key, 0.0)
        stakeholder_deltas[key] = round(cand_val - base_val, 1)
    return {
        "schema_version": SCHEMA_VERSION,
        "evaluation_scope": EVALUATION_SCOPE,
        "baseline": baseline["source"],
        "candidate": candidate["source"],
        "track": cand_track,
        "baseline_scores": baseline["scores"],
        "candidate_scores": candidate["scores"],
        "deltas": deltas,
        "stakeholder_deltas": stakeholder_deltas,
        "uplift_positive": deltas["overall"] > 0,
    }


def run_self_test(skill_root: Path) -> int:
    """Verify bundled real examples outscore negative fixtures on all tracks."""
    checks = [
        (
            "research: job-matching vs metaphor-only",
            skill_root / "tests" / "fixtures" / "invalid_metaphor_only.json",
            None,
            skill_root / "assets" / "examples" / "job-matching" / "expansion.json",
            None,
        ),
        (
            "learning: irt-adaptive-testing vs no-sources",
            skill_root / "tests" / "fixtures" / "invalid_learning_no_sources.json",
            skill_root / "tests" / "fixtures" / "invalid_article_no_refs.md",
            skill_root / "assets" / "examples" / "irt-adaptive-testing" / "learning_session.json",
            skill_root / "assets" / "examples" / "irt-adaptive-testing" / "article.md",
        ),
    ]
    failed = 0
    for label, bad_path, bad_art, good_path, good_art in checks:
        bad = evaluate_file(bad_path, article_path=bad_art)
        good = evaluate_file(good_path, article_path=good_art)
        comp = compare_reports(bad, good)
        ok = good["scores"]["overall"] >= 80.0 and comp["deltas"]["overall"] >= 10.0
        status = "PASS" if ok else "FAIL"
        print(
            f"[{status}] {label}: good={good['scores']['overall']} "
            f"bad={bad['scores']['overall']} delta=+{comp['deltas']['overall']}"
        )
        if not ok:
            failed += 1
    return 0 if failed == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Evaluate polymath-edgewalk outputs across 4 literature-grounded rubric dimensions.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python -X utf8 scripts/eval_benchmark.py --self-test\n"
            "  python -X utf8 scripts/eval_benchmark.py assets/examples/job-matching/expansion.json\n"
            "  python -X utf8 scripts/eval_benchmark.py --compare base.json cand.json\n"
            "  python -X utf8 scripts/eval_benchmark.py --compare base_learn.json cand_learn.json \\\n"
            "    --baseline-article base_article.md --article cand_article.md\n"
        ),
    )
    p.add_argument("input", nargs="?", help="path to expansion.json or learning_session.json")
    p.add_argument(
        "--article",
        help="optional path to article.md (for single learning input, or candidate in --compare)",
    )
    p.add_argument(
        "--baseline-article",
        help="optional path to baseline article.md (only with --compare on learning track)",
    )
    p.add_argument(
        "--compare",
        nargs=2,
        metavar=("BASELINE", "CANDIDATE"),
        help="paired same-track contract/rubric comparison",
    )
    p.add_argument(
        "--self-test",
        action="store_true",
        help="run built-in discrimination self-test on bundled examples",
    )
    p.add_argument("--out", help="optional path to write JSON report")
    return p


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    args = build_parser().parse_args(argv)
    skill_root = Path(__file__).resolve().parent.parent

    if args.self_test:
        return run_self_test(skill_root)

    if args.baseline_article and not args.compare:
        print("error: --baseline-article can only be used with --compare", file=sys.stderr)
        return 2

    if args.compare:
        try:
            base = evaluate_file(
                Path(args.compare[0]),
                article_path=Path(args.baseline_article) if args.baseline_article else None,
            )
            cand = evaluate_file(
                Path(args.compare[1]),
                article_path=Path(args.article) if args.article else None,
            )
            result = compare_reports(base, cand)
        except Exception as exc:  # noqa: BLE001
            print(f"error: {exc}", file=sys.stderr)
            return 2
    elif args.input:
        try:
            result = evaluate_file(
                Path(args.input),
                article_path=Path(args.article) if args.article else None,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"error: {exc}", file=sys.stderr)
            return 2
    else:
        print("error: provide an input file, --compare, or --self-test", file=sys.stderr)
        return 2

    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
