#!/usr/bin/env python3
"""Validate a ZPD learning session JSON and (optionally) its article Markdown.

Checks:
  - learner state, dedup, ZPD target, concept chain, article plan, sources,
    adaptation and limitations are complete;
  - the article has the required three tiers, answered questions, references
    with real links, and stays within the mode's length band;
  - obvious placeholders, overclaims and banned style patterns are flagged.

It does not verify that a DOI resolves or that a source actually supports the
claim; that requires a retrieval tool or human review.

Exit codes: 0 pass, 1 findings at/above --fail-on, 2 input error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

# Reuse shared constants/helpers from the research-track validator.
from validate_expansion import (  # noqa: E402
    ACCESS_ALL,
    ACCESS_READ,
    GENERIC_EVIDENCE_RE,
    PLACEHOLDER_RE,
    SCHEMA_VERSION,
    SOURCE_TYPES,
    _as_dict,
    _as_list,
    _nonempty_str,
    is_valid_identifier,
)

LEARNING_MODES = {
    "quick": {
        "min_known": 2,
        "min_emerging": 1,
        "min_unknown": 1,
        "min_frontier": 1,
        "min_bridge": 1,
        "min_chain": 3,
        "min_sections": 4,
        "min_counter": 1,
        "min_answered": 2,
        "min_project_impl": 1,
        "min_agent_impl": 1,
        "min_sources": 3,
        "min_search": 1,
        "min_limitations": 1,
        "min_new_terms": 1,
        "min_review": 3,
        "min_cjk": 800,
        "max_cjk": 1600,
        "min_questions": 3,
        "min_refs_with_url": 3,
    },
    "standard": {
        "min_known": 3,
        "min_emerging": 1,
        "min_unknown": 2,
        "min_frontier": 2,
        "min_bridge": 1,
        "min_chain": 4,
        "min_sections": 6,
        "min_counter": 2,
        "min_answered": 3,
        "min_project_impl": 2,
        "min_agent_impl": 1,
        "min_sources": 5,
        "min_search": 3,
        "min_limitations": 2,
        "min_new_terms": 3,
        "min_review": 3,
        "min_cjk": 1800,
        "max_cjk": 3000,
        "min_questions": 5,
        "min_refs_with_url": 5,
    },
    "deep": {
        "min_known": 4,
        "min_emerging": 2,
        "min_unknown": 3,
        "min_frontier": 3,
        "min_bridge": 2,
        "min_chain": 6,
        "min_sections": 8,
        "min_counter": 3,
        "min_answered": 4,
        "min_project_impl": 3,
        "min_agent_impl": 2,
        "min_sources": 8,
        "min_search": 5,
        "min_limitations": 3,
        "min_new_terms": 5,
        "min_review": 3,
        "min_cjk": 3000,
        "max_cjk": 5000,
        "min_questions": 7,
        "min_refs_with_url": 8,
    },
}

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
URL_RE = re.compile(r"https?://[^\s\)\]>，。；、]+")
OVERCLAIM_RE = re.compile(
    r"首创|填补空白|颠覆性|革命性|显著提升|世界领先|first\s+ever|revolutionary|groundbreaking",
    re.IGNORECASE,
)
BANNED_STYLE_PATTERNS = [
    (re.compile(r"不是.{0,12}而是"), "「不是……而是……」句式"),
    (re.compile(r"至关重要"), "「至关重要」"),
    (re.compile(r"不可或缺"), "「不可或缺」"),
    (re.compile(r"值得注意的是"), "「值得注意的是」"),
    (re.compile(r"综上所述"), "「综上所述」"),
    (re.compile(r"由此可见"), "「由此可见」"),
]


def _valid_link(value: str) -> bool:
    if not _nonempty_str(value):
        return False
    value = value.strip()
    return bool(re.match(r"^https?://\S+$", value, re.IGNORECASE)) or bool(
        re.match(r"^(internal|dataset|expert):\S+$", value, re.IGNORECASE)
    )


def _check_date(value: Any) -> bool:
    if not _nonempty_str(value):
        return False
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(value)):
        return False
    try:
        date.fromisoformat(str(value))
        return True
    except ValueError:
        return False


class LearningValidator:
    def __init__(self, data: Any, source_path: str = "<input>", base_dir: Path | None = None):
        self.data = data if isinstance(data, dict) else {}
        self.source_path = source_path
        self.base_dir = base_dir
        self.findings: list[dict] = []
        self.mode = "standard"
        self.cfg = LEARNING_MODES["standard"]
        self.sources_by_id: dict[str, dict] = {}
        self.stats: dict[str, Any] = {}

    def add(self, rule_id: str, severity: str, path: str, message: str, suggestion: str = "") -> None:
        self.findings.append(
            {
                "rule_id": rule_id,
                "severity": severity,
                "path": path,
                "message": message,
                "suggestion": suggestion,
            }
        )

    def error(self, rule_id: str, path: str, message: str, suggestion: str = "") -> None:
        self.add(rule_id, "error", path, message, suggestion)

    def warn(self, rule_id: str, path: str, message: str, suggestion: str = "") -> None:
        self.add(rule_id, "warn", path, message, suggestion)

    def info(self, rule_id: str, path: str, message: str, suggestion: str = "") -> None:
        self.add(rule_id, "info", path, message, suggestion)

    # ------------------------------------------------------------------
    def run(self, article_text: str | None = None) -> dict:
        if not isinstance(self.data, dict):
            self.error("SCH000", "$", "Top-level JSON must be an object.", "Start from assets/learning_session.template.json.")
            return self.report()
        self.check_schema()
        self.check_placeholders(self.data, "$")
        self.check_roots()
        self.check_dedup()
        self.check_sources()
        self.check_learner()
        self.check_zpd()
        self.check_chain()
        self.check_plan()
        self.check_search()
        self.check_bohrium()
        self.check_adaptation()
        self.check_limitations()
        if article_text is not None:
            self.check_article(article_text)
        return self.report()

    def check_schema(self) -> None:
        if self.data.get("schema_version") != SCHEMA_VERSION:
            self.error("SCH001", "$.schema_version", f"schema_version must be {SCHEMA_VERSION!r}.", f"Set it to {SCHEMA_VERSION!r}.")
        if self.data.get("track") != "learning":
            self.error("SCH002", "$.track", "track must be 'learning' for this validator.", "Use the research validator for track='research'.")
        mode = self.data.get("mode")
        if mode not in LEARNING_MODES:
            self.error("SCH003", "$.mode", f"mode must be one of {sorted(LEARNING_MODES)}; got {mode!r}.", "Use quick, standard or deep.")
        else:
            self.mode = mode
            self.cfg = LEARNING_MODES[mode]
        if self.data.get("language") not in {"zh", "en"}:
            self.warn("SCH004", "$.language", "language should be 'zh' or 'en'.", "Set language for the article/report.")
        if not _check_date(self.data.get("date")):
            self.warn("SCH005", "$.date", "date should be YYYY-MM-DD.", "Use the publication/run date.")
        if not _nonempty_str(self.data.get("title")):
            self.error("SCH006", "$.title", "title is required.", "Give the article a concrete title.")
        if not _nonempty_str(self.data.get("project_context")):
            self.error("SCH007", "$.project_context", "project_context is required.", "Describe the user's project(s) and the current decision in 2-4 sentences.")
        summary = self.data.get("summary")
        if not _nonempty_str(summary):
            self.error("SUM001", "$.summary", "summary is required.", "Write 2-4 sentences: what the article connects, the ZPD step, and the project implication.")
        else:
            s = str(summary).strip()
            if len(s) < 40:
                self.warn("SUM002", "$.summary", "summary is shorter than 40 characters.", "State the ZPD step and why it matters to the project.")
            if len(s) > 1000:
                self.warn("SUM003", "$.summary", "summary is longer than 1000 characters.", "Keep the summary to 2-4 sentences.")
            if OVERCLAIM_RE.search(s):
                self.warn("SUM004", "$.summary", "summary contains overclaiming language.", "Match the claim strength to the evidence.")

    def check_placeholders(self, value: Any, path: str) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key in {"identifier", "url", "retrieved_at", "date", "id", "source", "sources", "source_refs"}:
                    continue
                self.check_placeholders(child, f"{path}.{key}")
        elif isinstance(value, list):
            for idx, child in enumerate(value):
                self.check_placeholders(child, f"{path}[{idx}]")
        elif isinstance(value, str) and PLACEHOLDER_RE.search(value):
            self.error("GEN001", path, "placeholder text found in a required field.", "Fill the field with real content or remove the item.")

    # ------------------------------------------------------------------
    def check_roots(self) -> None:
        roots = self.data.get("learning_roots")
        if not isinstance(roots, list) or not roots:
            self.error("ROOT001", "$.learning_roots", "learning_roots must be a non-empty list.", "List the archive indexes you actually read (label, index_path, kind).")
            return
        for idx, item in enumerate(roots):
            p = f"$.learning_roots[{idx}]"
            if not isinstance(item, dict):
                self.error("ROOT001", p, "learning_root must be an object.", "Use {label,index_path,kind}.")
                continue
            for key in ("label", "index_path", "kind"):
                if not _nonempty_str(item.get(key)):
                    self.error("ROOT001", f"{p}.{key}", f"learning_root.{key} is required.", "Fill the archive label/path/kind.")
            if self.base_dir and _nonempty_str(item.get("index_path")):
                candidate = (self.base_dir / str(item["index_path"])).resolve()
                if not candidate.exists():
                    self.warn("ROOT002", p + ".index_path", f"archive path not found under base dir: {item['index_path']}", "Check the path or pass --base-dir.")
        if not _as_dict(self.data.get("dedup")).get("checked"):
            self.error("DEDUP001", "$.dedup.checked", "dedup.checked must be true: you must check the archive before selecting a topic.", "Run learning_ledger.py scan/check and record the result.")

    def check_dedup(self) -> None:
        d = self.data.get("dedup")
        if not isinstance(d, dict):
            self.error("DEDUP001", "$.dedup", "dedup must be an object.", "Record checked, covered_topics, overlap, decision and new_terms.")
            return
        if d.get("checked") is not True:
            self.error("DEDUP001", "$.dedup.checked", "dedup.checked must be true.", "Read the archive indexes before choosing a topic.")
        topics = _as_list(d.get("covered_topics"))
        if not topics or not all(_nonempty_str(x) for x in topics):
            self.error("DEDUP001", "$.dedup.covered_topics", "covered_topics must be a non-empty list.", "List the topics/concepts you found in the archives.")
        overlap = _as_list(d.get("overlap"))
        if not overlap:
            self.warn("DEDUP002", "$.dedup.overlap", "overlap is empty.", "Record at least the closest covered topic and why it is not a duplicate.")
        has_duplicate = False
        for idx, item in enumerate(overlap):
            p = f"$.dedup.overlap[{idx}]"
            if not isinstance(item, dict):
                self.error("DEDUP002", p, "overlap item must be an object.", "Use {topic,status,note}.")
                continue
            for key in ("topic", "status", "note"):
                if not _nonempty_str(item.get(key)):
                    self.error("DEDUP002", f"{p}.{key}", f"overlap.{key} is required.", "Fill topic/status/note.")
            if item.get("status") not in {"new", "extension", "duplicate"}:
                self.error("DEDUP002", p + ".status", "status must be new/extension/duplicate.", "Label the overlap honestly.")
            if item.get("status") == "duplicate":
                has_duplicate = True
        decision = d.get("decision")
        if decision not in {"new_topic", "extension", "revisit_with_new_angle"}:
            self.error("DEDUP002", "$.dedup.decision", "decision must be new_topic/extension/revisit_with_new_angle.", "Choose the dedup outcome.")
        if has_duplicate and decision == "new_topic":
            self.error("DEDUP002", "$.dedup.decision", "a duplicate overlap was recorded but decision is 'new_topic'.", "Do not present an already-shared topic as new; use extension or revisit_with_new_angle.")
        if decision == "revisit_with_new_angle" and not has_duplicate:
            self.warn("DEDUP002", "$.dedup.decision", "revisit_with_new_angle without a duplicate overlap.", "Name the prior article and the new angle.")
        new_terms = _as_list(d.get("new_terms"))
        why_no_new = str(d.get("no_new_terms_reason") or self.data.get("no_new_terms_reason") or "").strip()
        if len(new_terms) < self.cfg["min_new_terms"]:
            if len(new_terms) >= 1 or (len(new_terms) == 0 and len(why_no_new) >= 20):
                self.warn("DEDUP004", "$.dedup.new_terms", f"fewer new terms than {self.mode} default ({len(new_terms)} < {self.cfg['min_new_terms']}); explicit justification or partial terms present.", "Confirm existing terms genuinely suffice for this ZPD step rather than forcing unfamiliar jargon.")
            else:
                self.error("DEDUP003", "$.dedup.new_terms", f"{self.mode} mode needs at least {self.cfg['min_new_terms']} new term(s); got {len(new_terms)} (or provide no_new_terms_reason >=20 chars for 0).", "List terms that neither the user nor the agent had used before, or explain why existing terms suffice.")
        if any(not _nonempty_str(x) for x in new_terms):
            self.error("DEDUP003", "$.dedup.new_terms", "new_terms contains an empty item.", "Remove it or fill the term.")

    # ------------------------------------------------------------------
    def check_learner(self) -> None:
        ls = self.data.get("learner_state")
        if not isinstance(ls, dict):
            self.error("LRN001", "$.learner_state", "learner_state must be an object.", "Record current_level, known, emerging, unknown_unknowns, goals.")
            return
        level = ls.get("current_level")
        if not isinstance(level, int) or isinstance(level, bool) or not (1 <= level <= 10):
            self.error("LRN002", "$.learner_state.current_level", "current_level must be an integer 1-10.", "Use the archive's 档位; if unknown, estimate from the latest article.")
            level = None

        known = _as_list(ls.get("known"))
        if len(known) < self.cfg["min_known"]:
            self.error("LRN003", "$.learner_state.known", f"{self.mode} mode needs at least {self.cfg['min_known']} known concepts; got {len(known)}.", "Take anchors from the archive/project; each needs evidence.")
        for idx, item in enumerate(known):
            p = f"$.learner_state.known[{idx}]"
            if not isinstance(item, dict):
                self.error("LRN003", p, "known item must be an object.", "Use {concept,evidence,confidence}.")
                continue
            for key in ("concept", "evidence"):
                if not _nonempty_str(item.get(key)):
                    self.error("LRN003", f"{p}.{key}", f"known.{key} is required.", "Name the concept and point to the archive/project evidence.")
            if item.get("confidence") not in {"high", "medium", "low"}:
                self.warn("LRN003", p + ".confidence", "confidence should be high/medium/low.", "Label how well the user knows it.")
            if self.base_dir and _nonempty_str(item.get("evidence")):
                ev = str(item["evidence"])
                if re.search(r"\.(md|json|py|txt)$", ev, re.IGNORECASE):
                    if not (self.base_dir / ev).exists():
                        self.warn("LRN004", p + ".evidence", f"evidence path not found: {ev}", "Check the path; a quote/line reference is fine too.")

        emerging = _as_list(ls.get("emerging"))
        if len(emerging) < self.cfg["min_emerging"]:
            self.error("LRN003", "$.learner_state.emerging", f"{self.mode} mode needs at least {self.cfg['min_emerging']} emerging concept; got {len(emerging)}.", "Pick a concept mentioned but not yet taught (e.g. a next-step candidate).")
        for idx, item in enumerate(emerging):
            p = f"$.learner_state.emerging[{idx}]"
            if not isinstance(item, dict):
                self.error("LRN003", p, "emerging item must be an object.", "Use {concept,evidence,status}.")
                continue
            for key in ("concept", "evidence", "status"):
                if not _nonempty_str(item.get(key)):
                    self.error("LRN003", f"{p}.{key}", f"emerging.{key} is required.", "Name the concept, evidence and status.")

        unknowns = _as_list(ls.get("unknown_unknowns"))
        why_no_new_lrn = str(ls.get("no_new_terms_reason") or self.data.get("no_new_terms_reason") or "").strip()
        if len(unknowns) < self.cfg["min_unknown"]:
            if len(unknowns) >= 1 or (len(unknowns) == 0 and len(why_no_new_lrn) >= 20):
                self.warn("LRN007", "$.learner_state.unknown_unknowns", f"fewer unknown-unknown terms than {self.mode} default ({len(unknowns)} < {self.cfg['min_unknown']}).", "Keep only terms necessary for understanding; do not pad jargon.")
            else:
                self.error("LRN005", "$.learner_state.unknown_unknowns", f"{self.mode} mode needs at least {self.cfg['min_unknown']} unknown-unknown terms; got {len(unknowns)}.", "Find terms neither the user nor the agent had used; cite a source, or provide no_new_terms_reason.")
        for idx, item in enumerate(unknowns):
            p = f"$.learner_state.unknown_unknowns[{idx}]"
            if not isinstance(item, dict):
                self.error("LRN005", p, "unknown_unknown item must be an object.", "Use {term,why_new,source}.")
                continue
            for key in ("term", "why_new", "source"):
                if not _nonempty_str(item.get(key)):
                    self.error("LRN005", f"{p}.{key}", f"unknown_unknown.{key} is required.", "Name the term, why it is new, and its source id.")
            if _nonempty_str(item.get("source")) and item["source"] not in self.sources_by_id:
                self.error("EVD004", p + ".source", f"unknown source id {item['source']!r}.", "Add the source or fix the reference.")

        goals = _as_list(ls.get("goals"))
        if not goals and self.mode != "quick":
            self.warn("LRN006", "$.learner_state.goals", "goals is empty.", "Name the current project decision this article should inform.")
        misconceptions = ls.get("misconceptions")
        if misconceptions is not None and not isinstance(misconceptions, list):
            self.warn("LRN006", "$.learner_state.misconceptions", "misconceptions should be a list.", "Use a list of strings, or omit it.")

    # ------------------------------------------------------------------
    def check_zpd(self) -> None:
        z = self.data.get("zpd")
        if not isinstance(z, dict):
            self.error("ZPD001", "$.zpd", "zpd must be an object.", "Record target_difficulty, anchors, frontier, bridge, prerequisites, why_in_zpd, too_far, agent_gaps.")
            return
        current = _as_dict(self.data.get("learner_state")).get("current_level")
        target = z.get("target_difficulty")
        if not isinstance(target, int) or isinstance(target, bool) or not (1 <= target <= 10):
            self.error("ZPD001", "$.zpd.target_difficulty", "target_difficulty must be an integer 1-10.", "Usually current_level + 1.")
        elif isinstance(current, int) and not isinstance(current, bool):
            if target > current + 2:
                self.error("ZPD001", "$.zpd.target_difficulty", f"target {target} is more than two levels above current {current}.", "Move closer: one step at a time; park the rest in too_far.")
            elif target > current + 1:
                self.warn("ZPD001", "$.zpd.target_difficulty", f"target {target} is more than one level above current {current}.", "ZPD is usually one step; add prerequisites or lower the target.")
            elif target <= current:
                self.warn("ZPD001", "$.zpd.target_difficulty", f"target {target} is not above current {current}.", "If this is a review, say so; otherwise pick a frontier one step up.")

        for key, minimum in (
            ("anchor_concepts", 1),
            ("frontier_concepts", self.cfg["min_frontier"]),
            ("bridge_concepts", self.cfg["min_bridge"]),
            ("prerequisites", 0),
            ("too_far", 1),
            ("agent_gaps", 1),
        ):
            values = _as_list(z.get(key))
            if len(values) < minimum:
                self.error("ZPD002", f"$.zpd.{key}", f"zpd.{key} needs at least {minimum} item(s); got {len(values)}.", "Fill this ZPD field; too_far and agent_gaps are required.")
            if any(not _nonempty_str(x) for x in values):
                self.error("ZPD002", f"$.zpd.{key}", f"zpd.{key} contains an empty item.", "Remove it or fill the item.")
        if not _nonempty_str(z.get("why_in_zpd")):
            self.error("ZPD002", "$.zpd.why_in_zpd", "why_in_zpd is required.", "Explain what the learner already has, what one new step is, and why it is reachable with scaffolding.")

        # frontier concepts should be mentioned in a source claim or a section key claim
        corpus = []
        for s in self.sources_by_id.values():
            corpus.append(str(s.get("claim", "")))
            corpus.append(str(s.get("citation", "")))
        for sec in _as_list(_as_dict(self.data.get("article_plan")).get("sections")):
            if isinstance(sec, dict):
                corpus.append(str(sec.get("key_claim", "")))
                corpus.append(str(sec.get("heading", "")))
        corpus_text = " ".join(corpus).lower()
        for idx, concept in enumerate(_as_list(z.get("frontier_concepts"))):
            if _nonempty_str(concept) and str(concept).lower() not in corpus_text:
                self.warn("ZPD003", f"$.zpd.frontier_concepts[{idx}]", f"frontier concept {concept!r} is not mentioned in any source claim or section key claim.", "Add a source/claim or a section that explicitly covers it.")
        chain_text = " ".join(
            " ".join(str(x) for x in (item.get("link", ""), item.get("why_connected", "")))
            for item in _as_list(self.data.get("concept_chain"))
            if isinstance(item, dict)
        ).lower()
        for idx, concept in enumerate(_as_list(z.get("bridge_concepts"))):
            if _nonempty_str(concept) and str(concept).lower() not in chain_text:
                self.warn("ZPD003", f"$.zpd.bridge_concepts[{idx}]", f"bridge concept {concept!r} is not connected in concept_chain.", "Explain the bridge in concept_chain or remove it.")

    # ------------------------------------------------------------------
    def check_chain(self) -> None:
        chain = self.data.get("concept_chain")
        if not isinstance(chain, list) or len(chain) < self.cfg["min_chain"]:
            self.error("CHN001", "$.concept_chain", f"{self.mode} mode needs at least {self.cfg['min_chain']} chain links; got {len(_as_list(chain))}.", "Build case → anchor → frontier → bridge → new term → application.")
            return
        breaks: list[str] = []
        for idx, item in enumerate(chain):
            p = f"$.concept_chain[{idx}]"
            if not isinstance(item, dict):
                self.error("CHN001", p, "chain link must be an object.", "Use {from,to,link,why_connected,where_it_breaks}.")
                continue
            for key in ("from", "to", "link", "why_connected", "where_it_breaks"):
                if not _nonempty_str(item.get(key)):
                    self.error("CHN001", f"{p}.{key}", f"chain.{key} is required.", "Fill the link; a chain without a break point is a forced analogy.")
            br = str(item.get("where_it_breaks", "")).strip()
            if br:
                breaks.append(br)
                if len(br) < 8 or GENERIC_EVIDENCE_RE.match(br):
                    self.warn("CHN002", p + ".where_it_breaks", "where_it_breaks is too short/generic.", "Name the mechanism, scope condition or measurement where the link fails.")
        if len(breaks) >= 2 and len(set(breaks)) == 1:
            self.warn("CHN002", "$.concept_chain", "all links have the same where_it_breaks.", "Each link should have its own failure point.")
        if self.mode != "quick":
            if str(chain[0].get("from", "")).lower() not in {"case", "案例", "problem", "问题"}:
                self.warn("CHN003", "$.concept_chain[0].from", "chain should start from a concrete case/problem.", "Start with a project case, not a definition.")
            if str(chain[-1].get("to", "")).lower() not in {"application", "decision", "应用", "决策", "project"}:
                self.warn("CHN003", "$.concept_chain[-1].to", "chain should end at an application/decision.", "End with what to do or observe next.")

    # ------------------------------------------------------------------
    def check_sources(self) -> None:
        sources = self.data.get("sources")
        if not isinstance(sources, list):
            self.error("EVD001", "$.sources", "sources must be a list.", "Add one item per key claim with citation, identifier, url, locator and access.")
            return
        if len(sources) < self.cfg["min_sources"]:
            self.error("EVD000", "$.sources", f"{self.mode} mode needs at least {self.cfg['min_sources']} sources; got {len(sources)}.", "Retrieve more primary/review sources; do not pad with irrelevant links.")
        for idx, item in enumerate(sources):
            p = f"$.sources[{idx}]"
            if not isinstance(item, dict):
                self.error("EVD001", p, "source must be an object.", "Use the source schema.")
                continue
            sid = item.get("id")
            if not _nonempty_str(sid):
                self.error("EVD001", p + ".id", "source id is required.", "Use E1, E2, ...")
            elif sid in self.sources_by_id:
                self.error("EVD001", p + ".id", f"duplicate source id {sid!r}.", "Use unique ids.")
            else:
                self.sources_by_id[sid] = item

            for key in ("claim", "citation", "identifier", "url", "locator", "access", "source_type"):
                if not _nonempty_str(item.get(key)):
                    self.error("EVD002", f"{p}.{key}", f"source.{key} is required.", "Fill the field; the article needs real, checkable links.")
            if not _valid_link(str(item.get("url", ""))):
                self.error("EVD003", p + ".url", f"url {item.get('url')!r} is not an http(s) link or internal/dataset/expert key.", "Use https://doi.org/..., https://arxiv.org/abs/..., publisher URL, or internal:<path>.")
            if item.get("source_type") not in SOURCE_TYPES:
                self.error("EVD003", p + ".source_type", f"source_type must be one of {sorted(SOURCE_TYPES)}.", "Use journal_article/preprint/book/report/dataset/web/expert_input.")
            access = item.get("access")
            if access not in ACCESS_ALL:
                self.error("EVD003", p + ".access", f"access must be one of {sorted(ACCESS_ALL)}.", "Record how much you actually read.")
            verified = item.get("verified")
            if not isinstance(verified, bool):
                self.error("EVD003", p + ".verified", "verified must be a boolean.", "Set true only when the source supports the claim at the recorded access level.")
                verified = False
            identifier = str(item.get("identifier", "")).strip()
            if verified:
                if not identifier or not _nonempty_str(item.get("locator")):
                    self.error("EVD002", p, "verified source needs identifier and locator.", "Add DOI/arXiv/URL and the section/page/abstract.")
                if identifier and not is_valid_identifier(identifier):
                    self.error("EVD003", p + ".identifier", f"identifier {identifier!r} is not a DOI/arXiv/URL/ISBN/PMID/expert key.", "Use a stable identifier.")
                if access == "metadata":
                    self.error("EVD002", p + ".access", "metadata-only access cannot verify a claim.", "Set verified=false, or read the abstract/excerpt/full text.")
                if access == "secondary" and not _nonempty_str(item.get("quote")):
                    self.error("EVD005", p + ".quote", "secondary source needs a quote from the secondary text.", "Paste the sentence that states the claim.")
                if not _nonempty_str(item.get("quote")):
                    self.warn("EVD005", p + ".quote", "verified source has no supporting quote.", "Paste the shortest supporting sentence.")
            else:
                if not identifier:
                    self.warn("EVD004", p + ".identifier", "unverified source has no identifier.", "Add a URL/DOI if available.")
            if not _check_date(item.get("retrieved_at")):
                self.warn("EVD006", p + ".retrieved_at", "retrieved_at should be YYYY-MM-DD.", "Record the retrieval date.")
            if item.get("source_type") == "preprint":
                self.info("EVD008", p + ".source_type", "preprint source; mark it as a preprint in the article.", "Do not present it as peer-reviewed.")
            for key in ("claim", "citation", "locator", "quote"):
                value = item.get(key)
                if isinstance(value, str) and PLACEHOLDER_RE.search(value):
                    self.error("EVD007", f"{p}.{key}", "placeholder text found in source.", "Fill with the real claim/citation/locator/quote.")

    # ------------------------------------------------------------------
    def check_plan(self) -> None:
        plan = self.data.get("article_plan")
        if not isinstance(plan, dict):
            self.error("PLAN001", "$.article_plan", "article_plan must be an object.", "Record sections, counter_questions, answered_questions, three_tiers, project/agent implications.")
            return
        sections = _as_list(plan.get("sections"))
        if len(sections) < self.cfg["min_sections"]:
            self.error("PLAN001", "$.article_plan.sections", f"{self.mode} mode needs at least {self.cfg['min_sections']} sections; got {len(sections)}.", "Plan the article arc before writing.")
        sections_with_sources = 0
        for idx, sec in enumerate(sections):
            p = f"$.article_plan.sections[{idx}]"
            if not isinstance(sec, dict):
                self.error("PLAN001", p, "section must be an object.", "Use {heading,purpose,key_claim,sources}.")
                continue
            for key in ("heading", "purpose", "key_claim"):
                if not _nonempty_str(sec.get(key)):
                    self.error("PLAN001", f"{p}.{key}", f"section.{key} is required.", "Fill the section plan.")
            refs = _as_list(sec.get("sources"))
            if refs:
                sections_with_sources += 1
            for ref in refs:
                if ref not in self.sources_by_id:
                    self.error("EVD004", p + ".sources", f"unknown source id {ref!r}.", "Add the source or fix the reference.")
        if sections and sections_with_sources < max(1, len(sections) // 2):
            self.warn("PLAN002", "$.article_plan.sections", "fewer than half of the sections cite a source.", "Key claims need traceable sources; narrative/opening sections may cite project data as internal sources.")

        counter = _as_list(plan.get("counter_questions"))
        if len(counter) < self.cfg["min_counter"]:
            self.error("PLAN003", "$.article_plan.counter_questions", f"{self.mode} mode needs at least {self.cfg['min_counter']} counter-question(s); got {len(counter)}.", "Add questions that challenge the naive view; they should be answerable from the article.")
        for idx, q in enumerate(counter):
            if not _nonempty_str(q):
                self.error("PLAN003", f"$.article_plan.counter_questions[{idx}]", "counter question is empty.", "Fill it.")
            elif not str(q).strip().endswith(("?", "？")):
                self.warn("PLAN003", f"$.article_plan.counter_questions[{idx}]", "counter question does not end with a question mark.", "Phrase it as a question.")

        answered = _as_list(plan.get("answered_questions"))
        if len(answered) < self.cfg["min_answered"]:
            self.error("PLAN004", "$.article_plan.answered_questions", f"{self.mode} mode needs at least {self.cfg['min_answered']} answered question(s); got {len(answered)}.", "Add specific, non-open questions with answers and sources.")
        for idx, item in enumerate(answered):
            p = f"$.article_plan.answered_questions[{idx}]"
            if not isinstance(item, dict):
                self.error("PLAN004", p, "answered question must be an object.", "Use {question,answer,sources}.")
                continue
            for key in ("question", "answer"):
                if not _nonempty_str(item.get(key)):
                    self.error("PLAN004", f"{p}.{key}", f"answered_question.{key} is required.", "Fill the question and its answer.")
            if _nonempty_str(item.get("question")) and not str(item["question"]).strip().endswith(("?", "？")):
                self.warn("PLAN004", p + ".question", "question does not end with a question mark.", "Phrase it as a question.")
            if _nonempty_str(item.get("answer")) and len(str(item["answer"]).strip()) < 20:
                self.warn("PLAN004", p + ".answer", "answer is very short.", "Give the reasoning, not just a label.")
            refs = _as_list(item.get("sources"))
            if not refs:
                self.warn("PLAN004", p + ".sources", "answered question has no source.", "Cite the source or project file used in the answer.")
            for ref in refs:
                if ref not in self.sources_by_id:
                    self.error("EVD004", p + ".sources", f"unknown source id {ref!r}.", "Add the source or fix the reference.")

        tiers = _as_dict(plan.get("three_tiers"))
        for key in ("independent", "stretch", "not_yet"):
            values = _as_list(tiers.get(key))
            if not values or not all(_nonempty_str(x) for x in values):
                self.error("PLAN005", f"$.article_plan.three_tiers.{key}", f"three_tiers.{key} needs at least one non-empty item.", "Use the three tiers from the archive: 独立能做的 / 跳一跳够得着的 / 暂时不用碰的.")

        project_impl = _as_list(plan.get("project_implications"))
        if len(project_impl) < self.cfg["min_project_impl"]:
            self.error("PLAN006", "$.article_plan.project_implications", f"{self.mode} mode needs at least {self.cfg['min_project_impl']} project implication(s); got {len(project_impl)}.", "Connect the concept to a real project step, not a generic suggestion.")
        agent_impl = _as_list(plan.get("agent_implications"))
        if len(agent_impl) < self.cfg["min_agent_impl"]:
            self.error("PLAN006", "$.article_plan.agent_implications", f"{self.mode} mode needs at least {self.cfg['min_agent_impl']} agent implication(s); got {len(agent_impl)}.", "State what the agent should do differently (retrieval, scaffolding, difficulty adjustment).")

    # ------------------------------------------------------------------
    def check_search(self) -> None:
        log = self.data.get("search_log")
        if not isinstance(log, list):
            self.error("SRC001", "$.search_log", "search_log must be a list.", "Record the actual queries/tools used to find the sources.")
            return
        if len(log) < self.cfg["min_search"]:
            self.warn("SRC001", "$.search_log", f"{self.mode} mode expects at least {self.cfg['min_search']} search entries; got {len(log)}.", "Add query/tool/date/result for each retrieval.")
        for idx, item in enumerate(log):
            p = f"$.search_log[{idx}]"
            if not isinstance(item, dict):
                self.warn("SRC002", p, "search log item should be an object.", "Use {query,tool,date,result}.")
                continue
            for key in ("query", "tool", "date", "result"):
                if not _nonempty_str(item.get(key)):
                    self.warn("SRC002", f"{p}.{key}", f"search_log.{key} is empty.", "Record the actual query, tool, date and result.")
            if _nonempty_str(item.get("date")) and not _check_date(item.get("date")):
                self.warn("SRC002", p + ".date", "search_log.date should be YYYY-MM-DD.", "Use an ISO date.")

    def check_bohrium(self) -> None:
        b = self.data.get("bohrium")
        if not isinstance(b, dict):
            if self.mode != "quick":
                self.warn("BOHR001", "$.bohrium", "bohrium block is missing.", "Record whether Bohrium knowledge/literature tools were used, which knowledge bases, and the fallback.")
            return
        used = b.get("used")
        if not isinstance(used, bool):
            self.error("BOHR001", "$.bohrium.used", "bohrium.used must be a boolean.", "Set true only if you actually called a Bohrium tool.")
            return
        tools = _as_list(b.get("tools"))
        kbs = _as_list(b.get("knowledge_bases"))
        if used:
            if not any("bohr" in str(t).lower() for t in tools):
                self.error("BOHR001", "$.bohrium.tools", "bohrium.used is true but no tool contains 'bohr'.", "Record the actual Bohrium command(s), e.g. 'bohr paper search', 'bohr wiki search'.")
            log = _as_list(self.data.get("search_log"))
            if not any("bohr" in str(item.get("tool", "")).lower() for item in log if isinstance(item, dict)):
                self.warn("BOHR002", "$.search_log", "bohrium.used is true but no search_log entry uses a Bohrium tool.", "Add the Bohrium query to search_log for reproducibility.")
            if kbs and not all(isinstance(x, (str, int)) for x in kbs):
                self.warn("BOHR002", "$.bohrium.knowledge_bases", "knowledge_bases should be a list of ids/names.", "Use strings or integers.")
        else:
            if self.mode != "quick":
                self.warn("BOHR003", "$.bohrium.used", "Bohrium knowledge/literature tools were not used.", "Record why in limitations; fallback search tools are acceptable but must be disclosed.")
            if not _nonempty_str(b.get("reason")):
                self.warn("BOHR003", "$.bohrium.reason", "bohrium.used is false but reason is empty.", "State whether the CLI/KB was unavailable, empty, or not needed.")

    # ------------------------------------------------------------------
    def check_adaptation(self) -> None:
        a = self.data.get("adaptation")
        if not isinstance(a, dict):
            self.error("ADP001", "$.adaptation", "adaptation must be an object.", "Record review_schedule, difficulty_rule, next_candidates and next_review_date.")
            return
        schedule = _as_list(a.get("review_schedule"))
        if len(schedule) < self.cfg["min_review"]:
            self.error("ADP001", "$.adaptation.review_schedule", f"review_schedule needs at least {self.cfg['min_review']} entries; got {len(schedule)}.", "Use 1/7/30-day retrieval prompts.")
        days = set()
        for idx, item in enumerate(schedule):
            p = f"$.adaptation.review_schedule[{idx}]"
            if not isinstance(item, dict):
                self.error("ADP001", p, "review entry must be an object.", "Use {after_days,prompt}.")
                continue
            d = item.get("after_days")
            if not isinstance(d, int) or isinstance(d, bool) or d <= 0:
                self.error("ADP001", p + ".after_days", "after_days must be a positive integer.", "Use 1, 7, 30.")
            else:
                days.add(d)
            if not _nonempty_str(item.get("prompt")):
                self.error("ADP001", p + ".prompt", "review prompt is required.", "Write a transfer question, not the same question again.")
        if schedule and not {1, 7, 30}.issubset(days):
            self.warn("ADP002", "$.adaptation.review_schedule", "review schedule does not include 1/7/30 days.", "Spaced review usually uses 1, 7 and 30 days.")
        if not _nonempty_str(a.get("difficulty_rule")):
            self.error("ADP003", "$.adaptation.difficulty_rule", "difficulty_rule is required.", "State how the next difficulty changes with the learner's answers/rating.")
        next_candidates = _as_list(a.get("next_candidates"))
        if len(next_candidates) < 2:
            self.warn("ADP003", "$.adaptation.next_candidates", "next_candidates should list at least two options.", "Suggest the next ZPD targets; avoid already-covered topics.")
        if not _check_date(a.get("next_review_date")):
            self.error("ADP003", "$.adaptation.next_review_date", "next_review_date must be YYYY-MM-DD.", "Set the first review date.")

    def check_limitations(self) -> None:
        limitations = self.data.get("limitations")
        if not isinstance(limitations, list) or len(limitations) < self.cfg["min_limitations"]:
            self.error("LIM001", "$.limitations", f"{self.mode} mode needs at least {self.cfg['min_limitations']} limitation(s).", "State what the article did not cover, what the analogy cannot carry, and what was not verified.")
            return
        if any(not _nonempty_str(x) for x in limitations):
            self.error("LIM001", "$.limitations", "limitations contains an empty item.", "Remove it or fill it.")
        if any(GENERIC_EVIDENCE_RE.match(str(x).strip()) for x in limitations):
            self.warn("LIM002", "$.limitations", "limitation is generic ('none').", "Name a concrete limitation.")

    # ------------------------------------------------------------------
    def check_article(self, text: str) -> None:
        if not isinstance(text, str) or not text.strip():
            self.error("ART001", "$.article", "article text is empty.", "Write the article Markdown.")
            return
        cjk = len(CJK_RE.findall(text))
        total = len(re.sub(r"\s+", "", text))
        self.stats["article"] = {"cjk": cjk, "non_whitespace": total}
        if cjk < self.cfg["min_cjk"]:
            self.warn("ART002", "$.article", f"article has {cjk} CJK characters; {self.mode} expects at least {self.cfg['min_cjk']}.", "Expand the case/explanation or switch to a lighter mode.")
        if cjk > self.cfg["max_cjk"]:
            self.warn("ART002", "$.article", f"article has {cjk} CJK characters; {self.mode} expects at most {self.cfg['max_cjk']}.", "Tighten; move side material to a follow-up.")
        for phrase, label in (
            ("独立能做的", "独立能做的"),
            ("跳一跳够得着", "跳一跳够得着的"),
            ("暂时不用碰", "暂时不用碰的"),
        ):
            if phrase not in text:
                self.error("ART003", "$.article", f"missing three-tier marker: {label}.", "Add the three ZPD tiers from the archive.")
        if "参考来源" not in text and "References" not in text and "参考文献" not in text:
            self.error("ART004", "$.article", "missing references section (参考来源/References).", "List every key source with a real link/DOI.")
        if "项目" not in text or "智能体" not in text:
            self.warn("ART005", "$.article", "article should address both the project and the agent.", "Add a short '对项目和智能体意味着什么' section.")

        details_blocks = re.findall(r"<details\b[^>]*>(.*?)</details>", text, re.IGNORECASE | re.DOTALL)
        outside_text = re.sub(r"<details\b[^>]*>.*?</details>", "", text, flags=re.IGNORECASE | re.DOTALL)
        outside_answers = len(re.findall(r"答\s*[：:]", outside_text))
        valid_folded_answers = sum(
            1 for blk in details_blocks
            if ("<summary>" in blk or "参考答案" in blk or "答案" in blk)
            and len(re.sub(r"<[^>]+>\s*", "", re.sub(r"<summary>.*?</summary>", "", blk, flags=re.IGNORECASE | re.DOTALL)).strip()) >= 8
        )
        effective_answers = outside_answers + valid_folded_answers
        if effective_answers < self.cfg["min_answered"]:
            self.error("ART006", "$.article", f"found {effective_answers} non-empty answered/folded-answer item(s); {self.mode} expects at least {self.cfg['min_answered']}.", "Add '1. 问题？' followed by <details><summary>参考答案（先自己作答）</summary>答：...</details> so answers do not spoil retrieval practice.")
        if valid_folded_answers >= self.cfg["min_answered"]:
            self.info("ART011", "$.article", f"{valid_folded_answers} answers are folded inside <details> blocks (retrieval-friendly).", "Ask the learner to answer before expanding, or deliver answers in the next turn.")
        qmarks = text.count("?") + text.count("？")
        if qmarks < self.cfg["min_questions"]:
            self.warn("ART006", "$.article", f"found {qmarks} question mark(s); {self.mode} expects at least {self.cfg['min_questions']}.", "Add counter-questions and answered questions.")

        # references must contain real links
        ref_start = max(text.find("参考来源"), text.find("References"), text.find("参考文献"))
        ref_text = text[ref_start:] if ref_start >= 0 else ""
        urls = URL_RE.findall(ref_text)
        if len(urls) < self.cfg["min_refs_with_url"]:
            self.error("ART007", "$.article", f"references section has {len(urls)} URL(s); {self.mode} expects at least {self.cfg['min_refs_with_url']}.", "Add verifiable DOI/arXiv/publisher links.")
        self.stats["article"]["reference_urls"] = len(urls)

        # every external source URL should appear in the article
        missing_urls = []
        for sid, src in self.sources_by_id.items():
            url = str(src.get("url", "")).strip()
            if url.startswith("http") and url not in text:
                missing_urls.append((sid, url))
        if missing_urls:
            self.warn("ART008", "$.article", f"{len(missing_urls)} source URL(s) do not appear in the article: {', '.join(s for s, _ in missing_urls[:5])}.", "Either cite the source in the text/references or remove it from the session.")
        self.stats["article"]["missing_source_urls"] = len(missing_urls)

        # new terms should appear
        unknowns = _as_list(_as_dict(self.data.get("learner_state")).get("unknown_unknowns"))
        missing_terms = []
        low = text.lower()
        for item in unknowns:
            if isinstance(item, dict) and _nonempty_str(item.get("term")):
                term = str(item["term"]).strip()
                if term.lower() not in low:
                    missing_terms.append(term)
        if missing_terms:
            self.warn("ART009", "$.article", f"new term(s) not found in the article: {', '.join(missing_terms)}.", "Introduce and define each new term in context, or remove it from unknown_unknowns.")

        for pattern, label in BANNED_STYLE_PATTERNS:
            if pattern.search(text):
                self.warn("STY001", "$.article", f"style pattern found: {label}.", "Rewrite in plain prose; the archive bans this pattern.")
        if PLACEHOLDER_RE.search(text):
            self.error("GEN001", "$.article", "placeholder text found in the article.", "Fill or remove it.")
        if OVERCLAIM_RE.search(text):
            self.warn("STY002", "$.article", "overclaiming language found in the article.", "Match the claim strength to the evidence.")

        # title check
        m = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
        if m and _nonempty_str(self.data.get("title")):
            article_title = m.group(1).strip()
            session_title = str(self.data["title"]).strip()
            if article_title != session_title:
                self.warn("ART010", "$.article", f"article title {article_title!r} differs from session title {session_title!r}.", "Keep them aligned, or update the session title.")

    # ------------------------------------------------------------------
    def report(self) -> dict:
        unique: dict[tuple, dict] = {}
        for f in self.findings:
            key = (f["rule_id"], f["severity"], f["path"], f["message"])
            unique.setdefault(key, f)
        findings = sorted(
            unique.values(),
            key=lambda f: ({"error": 0, "warn": 1, "info": 2}.get(f["severity"], 3), f["path"], f["rule_id"]),
        )
        counts = {"error": 0, "warn": 0, "info": 0}
        for f in findings:
            counts[f["severity"]] = counts.get(f["severity"], 0) + 1
        return {
            "tool": "validate_learning",
            "schema_version": SCHEMA_VERSION,
            "input": self.source_path,
            "mode": self.mode,
            "summary": {
                "errors": counts["error"],
                "warnings": counts["warn"],
                "infos": counts["info"],
                "verdict": "pass" if counts["error"] == 0 else "fail",
            },
            "stats": {
                "sources": len(_as_list(self.data.get("sources"))),
                "concept_chain": len(_as_list(self.data.get("concept_chain"))),
                "sections": len(_as_list(_as_dict(self.data.get("article_plan")).get("sections"))),
                "answered_questions": len(_as_list(_as_dict(self.data.get("article_plan")).get("answered_questions"))),
                **self.stats,
            },
            "findings": findings,
        }


def render_markdown(report: dict) -> str:
    s = report["summary"]
    lines = [
        "# ZPD 学习会话自检报告",
        "",
        f"- 输入：`{report['input']}`",
        f"- 模式：`{report['mode']}`",
        f"- 结果：**{s['verdict'].upper()}** — error {s['errors']} / warn {s['warnings']} / info {s['infos']}",
        "",
        "## 统计",
        "",
        "| 项目 | 数量 |",
        "|---|---:|",
    ]
    labels = [
        ("sources", "来源"),
        ("concept_chain", "概念链"),
        ("sections", "文章小节"),
        ("answered_questions", "已回答问题"),
    ]
    for key, label in labels:
        lines.append(f"| {label} | {report['stats'].get(key, 0)} |")
    art = report["stats"].get("article")
    if isinstance(art, dict):
        lines.append(f"| 正文汉字数 | {art.get('cjk', 0)} |")
        lines.append(f"| 参考文献链接数 | {art.get('reference_urls', 0)} |")
        lines.append(f"| 未在正文出现的来源链接 | {art.get('missing_source_urls', 0)} |")
    lines.append("")
    lines.append("## 发现")
    lines.append("")
    if not report["findings"]:
        lines.append("没有发现结构性问题。")
        lines.append("")
    else:
        for severity, title in [("error", "阻断"), ("warn", "建议处理"), ("info", "提示")]:
            rows = [f for f in report["findings"] if f["severity"] == severity]
            if not rows:
                continue
            lines.append(f"### {title}（{len(rows)}）")
            lines.append("")
            lines.append("| 规则 | 位置 | 问题 | 建议 |")
            lines.append("|---|---|---|---|")
            for f in rows:
                msg = str(f["message"]).replace("|", "\\|")
                sug = str(f["suggestion"]).replace("|", "\\|")
                lines.append(f"| `{f['rule_id']}` | `{f['path']}` | {msg} | {sug} |")
            lines.append("")
    lines.append("## 说明")
    lines.append("")
    lines.append(
        "本报告只检查结构、来源链接、ZPD 步骤与文章格式；它不判断文章是否讲得对、是否真的适合这位学习者。"
        "科学正确性与教学适配仍需按 `references/rubric.md` 与 `references/evaluation-protocol.md` 做人工/独立评审。"
    )
    lines.append("")
    return "\n".join(lines)


def _selftest(script_path: Path) -> int:
    fixtures = script_path.resolve().parent.parent / "tests" / "fixtures"
    session_cases = [
        ("valid_learning.json", "valid_article.md", 0),
        ("invalid_learning_duplicate.json", None, 1),
        ("invalid_learning_no_sources.json", None, 1),
        ("valid_learning.json", "invalid_article_no_refs.md", 1),
    ]
    failures = 0
    for name, article, expected in session_cases:
        path = fixtures / name
        if not path.exists():
            print(f"[SKIP] {name}: fixture not found")
            failures += 1
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            print(f"[FAIL] {name}: cannot parse: {exc}")
            failures += 1
            continue
        text = None
        if article:
            ap = fixtures / article
            if ap.exists():
                text = ap.read_text(encoding="utf-8")
        report = LearningValidator(data, str(path)).run(text)
        actual = report["summary"]["errors"]
        ok = (actual == 0) if expected == 0 else (actual > 0)
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: errors={actual} (expected {'0' if expected == 0 else '>0'})")
        if not ok:
            failures += 1
    if failures:
        print(f"self-test failed: {failures} case(s)")
        return 1
    print("self-test passed: all fixtures behaved as expected")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Validate a ZPD learning session JSON and optional article Markdown.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python -X utf8 scripts/validate_learning.py session/learning_session.json\n"
            "  python -X utf8 scripts/validate_learning.py session/learning_session.json --article session/article.md --base-dir . --out session/validation.json --md session/validation.md\n"
            "  python -X utf8 scripts/validate_learning.py --self-test\n"
        ),
    )
    p.add_argument("input", nargs="?", help="path to learning_session.json")
    p.add_argument("--article", help="optional path to article.md")
    p.add_argument("--base-dir", help="base directory for checking relative archive paths")
    p.add_argument("--out", help="write the JSON validation report")
    p.add_argument("--md", help="write the Markdown validation report")
    p.add_argument("--fail-on", choices=["error", "warn", "never"], default="error")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--self-test", action="store_true")
    return p


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        return _selftest(Path(__file__))
    if not args.input:
        parser.error("input path is required unless --self-test is used")
    path = Path(args.input)
    if not path.exists():
        print(f"error: input not found: {path}", file=sys.stderr)
        return 2
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot parse JSON: {exc}", file=sys.stderr)
        return 2
    article_text = None
    if args.article:
        ap = Path(args.article)
        if not ap.exists():
            print(f"error: article not found: {ap}", file=sys.stderr)
            return 2
        article_text = ap.read_text(encoding="utf-8")
    base_dir = Path(args.base_dir) if args.base_dir else None
    report = LearningValidator(data, str(path), base_dir=base_dir).run(article_text)
    md = render_markdown(report)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.md:
        md_path = Path(args.md)
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(md, encoding="utf-8")
    if not args.quiet:
        print(md)
    if args.fail_on == "never":
        return 0
    threshold = {"error": 0, "warn": 1}[args.fail_on]
    rank = {"error": 0, "warn": 1, "info": 2}
    worst = min((rank[f["severity"]] for f in report["findings"]), default=99)
    return 1 if worst <= threshold else 0


if __name__ == "__main__":
    raise SystemExit(main())
