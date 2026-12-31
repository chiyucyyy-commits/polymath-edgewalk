#!/usr/bin/env python3
"""Validate a polymath-edgewalk research-track (EDGE-5) session JSON.

The validator is intentionally offline and deterministic. It checks structure,
minimum evidence, bridge completeness, stress-test coverage and obvious
metaphor-only / placeholder failures. It does not judge whether a bridge is
scientifically true; that remains a human or literature-verification task.

Exit codes:
  0  no finding at or above --fail-on
  1  at least one finding at or above --fail-on
  2  input could not be read or parsed
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"

BOUNDARY_TYPES = {
    "disciplinary",
    "scale",
    "mechanistic",
    "methodological",
    "conceptual",
    "population",
    "stakeholder",
    "temporal",
}

OPERATORS = {
    "mechanism_transplant",
    "formal_isomorphism",
    "scale_shift",
    "constraint_inversion",
    "boundary_object",
    "negative_transfer",
    "design_principle",
    "institutional_analogy",
}

EVIDENCE_STATUS = {"verified", "plausible", "speculative"}
ACCESS_READ = {"full_text", "abstract", "excerpt", "secondary", "webpage"}
ACCESS_ALL = ACCESS_READ | {"metadata"}
SOURCE_TYPES = {
    "journal_article",
    "preprint",
    "book",
    "report",
    "dataset",
    "web",
    "expert_input",
}
VERDICTS = {"keep", "revise", "drop"}
PRIORITIES = {"P1", "P2", "P3"}
SCORE_KEYS = (
    "evidence",
    "mapping_specificity",
    "falsifiability",
    "novelty",
    "feasibility",
)
SCORE_WEIGHTS = {
    "evidence": 0.25,
    "mapping_specificity": 0.25,
    "falsifiability": 0.20,
    "novelty": 0.15,
    "feasibility": 0.15,
}

MODES = {
    "quick": {
        "min_assumptions": 2,
        "min_boundaries": 2,
        "min_boundary_types": 2,
        "min_bridges": 1,
        "min_mapping": 2,
        "min_stress": 1,
        "min_rivals": 1,
        "min_hypotheses": 1,
        "min_evidence": 0,
        "min_discarded": 0,
        "min_searches": 0,
        "min_limitations": 1,
    },
    "standard": {
        "min_assumptions": 3,
        "min_boundaries": 4,
        "min_boundary_types": 3,
        "min_bridges": 3,
        "min_mapping": 3,
        "min_stress": 2,
        "min_rivals": 2,
        "min_hypotheses": 2,
        "min_evidence": 3,
        "min_discarded": 1,
        "min_searches": 2,
        "min_limitations": 2,
    },
    "deep": {
        "min_assumptions": 4,
        "min_boundaries": 5,
        "min_boundary_types": 4,
        "min_bridges": 5,
        "min_mapping": 3,
        "min_stress": 4,
        "min_rivals": 2,
        "min_hypotheses": 3,
        "min_evidence": 6,
        "min_discarded": 2,
        "min_searches": 4,
        "min_limitations": 3,
    },
}

PLACEHOLDER_RE = re.compile(
    r"\b(TODO|TBD|FIXME|PLACEHOLDER|LOREM\s+IPSUM)\b|待补|待填|待完善|占位",
    re.IGNORECASE,
)
GENERIC_EVIDENCE_RE = re.compile(
    r"^(无|没有|none|n/?a|not\s+stated|未说明|未提供|不详)[。.!！]?$",
    re.IGNORECASE,
)
OVERCLAIM_RE = re.compile(
    r"首创|填补空白|颠覆性|革命性|显著提升|世界领先|first\s+ever|revolutionary|groundbreaking|proves?\s+that",
    re.IGNORECASE,
)
TESTABILITY_RE = re.compile(
    r"如果|若|当|相比|高于|低于|增加|减少|下降|上升|提升|降低|概率|比例|差异|相关|"
    r"p\s*<|%|百分点|倍|阈值|分组|对照|"
    r"\bif\b|\bwhen\b|\bthan\b|increase|decrease|higher|lower|predict|probability|"
    r"rate|ratio|difference|correlat|threshold|compare|%|p\s*<",
    re.IGNORECASE,
)
CONDITIONAL_RE = re.compile(
    r"如果|若|当|否则|只有|除非|达到|低于|高于|"
    r"\bif\b|\bthen\b|\belse\b|otherwise|unless|when",
    re.IGNORECASE,
)
GENERIC_RELATION_RE = re.compile(
    r"^(same|similar|like|对应|类似|相同|相似|等价)[。.!！]?$",
    re.IGNORECASE,
)
GENERIC_DISANALOGY_RE = re.compile(
    r"^(无|没有|none|n/?a|not\s+applicable|不适用)[。.!！]?$",
    re.IGNORECASE,
)
VAGUE_DISANALOGY_RE = re.compile(
    r"^(两个|两个的)?(领域|学科|背景|场景|应用场景|环境|对象)(背景|之间)?(是|很)?(不同|不一样|不同但类似)[。.!！]?$|"
    r"^(领域不同|学科不同|背景不同|场景不同|应用场景不同|环境不同|对象不同|不完全相同|并不完全相同|"
    r"存在差异|存在一定差异|各有特点|有所不同|二者有别|两者不同)(，?但类似|但相似)?[。.!！]?$",
    re.IGNORECASE,
)
SUPPORTS_VALUES = {"source", "target", "both", "context"}

IDENTIFIER_PATTERNS = [
    re.compile(r"^doi:10\.\d{4,9}/\S+$", re.IGNORECASE),
    re.compile(r"^10\.\d{4,9}/\S+$"),
    re.compile(r"^https?://(dx\.)?doi\.org/10\.\d{4,9}/\S+$", re.IGNORECASE),
    re.compile(r"^arXiv:\d{4}\.\d{4,5}(v\d+)?$", re.IGNORECASE),
    re.compile(r"^\d{4}\.\d{4,5}(v\d+)?$"),
    re.compile(r"^https?://arxiv\.org/(abs|pdf)/\S+$", re.IGNORECASE),
    re.compile(r"^https?://\S+$", re.IGNORECASE),
    re.compile(r"^isbn:[\d\-Xx]{10,17}$", re.IGNORECASE),
    re.compile(r"^pmid:\d+$", re.IGNORECASE),
    re.compile(r"^(expert|internal|dataset):\S+$", re.IGNORECASE),
]


def _nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _as_list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _as_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def is_valid_identifier(value: str) -> bool:
    if not _nonempty_str(value):
        return False
    value = value.strip()
    return any(p.match(value) for p in IDENTIFIER_PATTERNS)


def weighted_score(scores: dict) -> float:
    total = 0.0
    for key, weight in SCORE_WEIGHTS.items():
        value = scores.get(key)
        if not isinstance(value, (int, float)):
            return 0.0
        total += float(value) * weight
    return round(total, 2)


class Validator:
    def __init__(self, data: Any, source_path: str = "<input>"):
        self.data = data if isinstance(data, dict) else {}
        self.source_path = source_path
        self.findings: list[dict] = []
        self.evidence_by_id: dict[str, dict] = {}
        self.bridge_by_id: dict[str, dict] = {}
        self.bridge_scores: list[dict] = []
        self.mode = "standard"
        self.cfg = MODES["standard"]
        self._placeholder_paths: set[str] = set()

    # ------------------------------------------------------------------
    # findings
    # ------------------------------------------------------------------
    def add(
        self,
        rule_id: str,
        severity: str,
        path: str,
        message: str,
        suggestion: str = "",
    ) -> None:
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
    # top-level
    # ------------------------------------------------------------------
    def run(self) -> dict:
        if not isinstance(self.data, dict):
            self.error(
                "SCH000",
                "$",
                "Top-level JSON value must be an object.",
                "Start from assets/expansion.template.json.",
            )
            return self.report()

        self.check_schema()
        self.check_placeholders(self.data, "$")
        self.check_frame()
        self.check_evidence()
        self.check_boundaries()
        self.check_bridges()
        self.check_stress_tests()
        self.check_verification()
        self.check_update()
        self.check_limitations()
        self.check_search_log()
        self.check_global()
        return self.report()

    def check_schema(self) -> None:
        version = self.data.get("schema_version")
        if version != SCHEMA_VERSION:
            self.error(
                "SCH001",
                "$.schema_version",
                f"schema_version must be {SCHEMA_VERSION!r}; got {version!r}.",
                f"Set schema_version to {SCHEMA_VERSION!r}.",
            )

        mode = self.data.get("mode")
        if mode not in MODES:
            self.error(
                "SCH002",
                "$.mode",
                f"mode must be one of {sorted(MODES)}; got {mode!r}.",
                "Use quick, standard or deep.",
            )
        else:
            self.mode = mode
            self.cfg = MODES[mode]

        language = self.data.get("language")
        if language not in {"zh", "en"}:
            self.warn(
                "SCH003",
                "$.language",
                f"language should be 'zh' or 'en'; got {language!r}.",
                "Set language to 'zh' or 'en' for report rendering.",
            )

        if not _nonempty_str(self.data.get("title")):
            self.warn(
                "SCH004",
                "$.title",
                "title is empty.",
                "Give the session a short descriptive title.",
            )

        if not _nonempty_str(self.data.get("question")):
            self.error(
                "FRM001",
                "$.question",
                "question is required.",
                "Paste the research question, claim or problem statement.",
            )

        if not _nonempty_str(self.data.get("decision")):
            self.error(
                "FRM002",
                "$.decision",
                "decision is required: what should this expansion inform?",
                "Write the concrete decision, e.g. which experiment to run next.",
            )

        if not _nonempty_str(self.data.get("summary")):
            self.error(
                "SUM001",
                "$.summary",
                "summary is required.",
                "Write 3-5 evidence-bounded sentences: what changed, what is best supported, what to do next.",
            )
        else:
            summary = str(self.data["summary"]).strip()
            if len(summary) < 40:
                self.warn(
                    "SUM002",
                    "$.summary",
                    "summary is shorter than 40 characters.",
                    "State the frame change, the strongest bridge and the next check.",
                )
            if len(summary) > 1500:
                self.warn(
                    "SUM003",
                    "$.summary",
                    "summary is longer than 1500 characters.",
                    "Move detail to the body; keep the summary to 3-5 sentences.",
                )
            if OVERCLAIM_RE.search(summary):
                self.warn(
                    "SUM004",
                    "$.summary",
                    "summary contains overclaiming language.",
                    "Replace with a claim at the strength of the evidence.",
                )

        constraints = self.data.get("constraints")
        if not isinstance(constraints, list):
            self.warn(
                "SCH005",
                "$.constraints",
                "constraints should be a list of strings.",
                "List time, data, ethics or resource constraints; use [] if none.",
            )

    def check_placeholders(self, value: Any, path: str) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key in {"identifier", "url", "source_refs", "retrieved_at", "date", "id"}:
                    continue
                self.check_placeholders(child, f"{path}.{key}")
        elif isinstance(value, list):
            for idx, child in enumerate(value):
                self.check_placeholders(child, f"{path}[{idx}]")
        elif isinstance(value, str) and PLACEHOLDER_RE.search(value):
            self._placeholder_paths.add(path)
            self.error(
                "GEN001",
                path,
                "placeholder text found in a required field.",
                "Fill the field with real content or remove the item.",
            )

    # ------------------------------------------------------------------
    # frame
    # ------------------------------------------------------------------
    def check_frame(self) -> None:
        frame = self.data.get("frame")
        if not isinstance(frame, dict):
            self.error(
                "FRM003",
                "$.frame",
                "frame must be an object.",
                "Extract assumptions, scale, evidence standard and success criterion.",
            )
            return

        for key in ("restated_question", "current_frame", "evidence_standard", "success_criterion"):
            if not _nonempty_str(frame.get(key)):
                self.error(
                    "FRM004",
                    f"$.frame.{key}",
                    f"frame.{key} is required.",
                    "Fill this field from the user's question or mark it as an explicit assumption.",
                )

        disciplines = _as_list(frame.get("disciplines"))
        if not disciplines or not all(_nonempty_str(x) for x in disciplines):
            self.error(
                "FRM005",
                "$.frame.disciplines",
                "frame.disciplines must contain at least one non-empty discipline.",
                "Name the current discipline(s) or paradigm(s).",
            )

        assumptions = _as_list(frame.get("assumptions"))
        if len(assumptions) < self.cfg["min_assumptions"]:
            self.error(
                "FRM006",
                "$.frame.assumptions",
                f"{self.mode} mode needs at least {self.cfg['min_assumptions']} assumptions; got {len(assumptions)}.",
                "List the explicit and unexamined premises the current frame depends on.",
            )

        seen_ids: set[str] = set()
        for idx, item in enumerate(assumptions):
            p = f"$.frame.assumptions[{idx}]"
            if not isinstance(item, dict):
                self.error("FRM007", p, "assumption must be an object.", "Use {id,text,status,evidence}.")
                continue
            aid = item.get("id")
            if not _nonempty_str(aid):
                self.error("FRM007", p + ".id", "assumption id is required.", "Use A1, A2, ...")
            elif aid in seen_ids:
                self.error("FRM007", p + ".id", f"duplicate assumption id {aid!r}.", "Use unique ids.")
            else:
                seen_ids.add(aid)
            if not _nonempty_str(item.get("text")):
                self.error("FRM007", p + ".text", "assumption text is required.", "State the premise in one sentence.")
            status = item.get("status")
            if status not in {"stated", "inferred", "unexamined"}:
                self.error(
                    "FRM008",
                    p + ".status",
                    f"status must be stated/inferred/unexamined; got {status!r}.",
                    "Label the assumption honestly.",
                )
            evidence = item.get("evidence")
            if status == "stated" and not _nonempty_str(evidence):
                self.error(
                    "FRM009",
                    p + ".evidence",
                    "a 'stated' assumption needs a quote from the input.",
                    "Paste the phrase that states it, or relabel it as inferred.",
                )
            elif status == "stated" and GENERIC_EVIDENCE_RE.match(str(evidence).strip()):
                self.error(
                    "FRM009",
                    p + ".evidence",
                    "a 'stated' assumption cannot cite 'not stated' as evidence.",
                    "Paste the phrase or relabel it as inferred/unexamined.",
                )
            elif not _nonempty_str(evidence):
                self.warn(
                    "FRM010",
                    p + ".evidence",
                    "assumption has no evidence/quote.",
                    "Write 'not stated' for unexamined premises or quote the input.",
                )

        scale = frame.get("scale")
        if not isinstance(scale, dict):
            self.warn(
                "FRM011",
                "$.frame.scale",
                "frame.scale should be an object with time/space/organization.",
                "Describe the current time, spatial and organizational scale.",
            )
        else:
            for key in ("time", "space", "organization"):
                if not _nonempty_str(scale.get(key)):
                    self.warn(
                        "FRM011",
                        f"$.frame.scale.{key}",
                        f"scale.{key} is empty.",
                        "State the scale explicitly; 'not specified' is acceptable.",
                    )

        unknowns = frame.get("known_unknowns")
        if not isinstance(unknowns, list):
            self.warn(
                "FRM012",
                "$.frame.known_unknowns",
                "known_unknowns should be a list.",
                "List what the current frame does not know; use [] if none.",
            )
        elif not unknowns and self.mode != "quick":
            self.warn(
                "FRM012",
                "$.frame.known_unknowns",
                "known_unknowns is empty.",
                "Name at least one gap that matters for the decision.",
            )

    # ------------------------------------------------------------------
    # evidence
    # ------------------------------------------------------------------
    def check_evidence(self) -> None:
        evidence = self.data.get("evidence")
        if not isinstance(evidence, list):
            self.error(
                "EVD001",
                "$.evidence",
                "evidence must be a list.",
                "Add one item per source claim with identifier, locator and access level.",
            )
            return

        if len(evidence) < self.cfg["min_evidence"]:
            self.error(
                "EVD000",
                "$.evidence",
                f"{self.mode} mode needs at least {self.cfg['min_evidence']} evidence items; got {len(evidence)}.",
                "Retrieve sources for the source mechanisms; do not rely on model memory.",
            )

        for idx, item in enumerate(evidence):
            p = f"$.evidence[{idx}]"
            if not isinstance(item, dict):
                self.error("EVD001", p, "evidence item must be an object.", "Use the schema in assets/expansion.template.json.")
                continue

            eid = item.get("id")
            if not _nonempty_str(eid):
                self.error("EVD001", p + ".id", "evidence id is required.", "Use E1, E2, ...")
            elif eid in self.evidence_by_id:
                self.error("EVD001", p + ".id", f"duplicate evidence id {eid!r}.", "Use unique ids.")
            else:
                self.evidence_by_id[eid] = item

            supports = item.get("supports")
            if supports is not None and supports not in SUPPORTS_VALUES:
                self.error(
                    "EVD008",
                    p + ".supports",
                    f"supports must be one of {sorted(SUPPORTS_VALUES)}; got {supports!r}.",
                    "Use 'source' (supports source mechanism), 'target' (supports target-domain relevance), 'both' or 'context'.",
                )
            for key in ("claim", "citation", "identifier", "locator", "access", "source_type"):
                if not _nonempty_str(item.get(key)):
                    self.error(
                        "EVD002",
                        f"{p}.{key}",
                        f"evidence.{key} is required.",
                        "Fill the field; if unknown, mark verified=false and explain in limitations.",
                    )

            if item.get("source_type") not in SOURCE_TYPES:
                self.error(
                    "EVD003",
                    p + ".source_type",
                    f"source_type must be one of {sorted(SOURCE_TYPES)}; got {item.get('source_type')!r}.",
                    "Use journal_article, preprint, book, report, dataset, web or expert_input.",
                )

            access = item.get("access")
            if access not in ACCESS_ALL:
                self.error(
                    "EVD003",
                    p + ".access",
                    f"access must be one of {sorted(ACCESS_ALL)}; got {access!r}.",
                    "Record how much of the source you actually read.",
                )

            verified = item.get("verified")
            if not isinstance(verified, bool):
                self.error(
                    "EVD003",
                    p + ".verified",
                    "verified must be a boolean.",
                    "Set true only when the identifier resolves and the claim is supported at the recorded access level.",
                )
                verified = False

            identifier = str(item.get("identifier", "")).strip()
            if verified:
                if not identifier or not _nonempty_str(item.get("locator")):
                    self.error(
                        "EVD002",
                        p,
                        "a verified evidence item needs both identifier and locator.",
                        "Record the DOI/arXiv/URL and the page/section/abstract where the claim appears.",
                    )
                if identifier and not is_valid_identifier(identifier):
                    self.error(
                        "EVD003",
                        p + ".identifier",
                        f"identifier {identifier!r} does not look like a DOI, arXiv id, URL, ISBN, PMID or expert/internal key.",
                        "Use e.g. doi:10.xxxx/..., arXiv:..., https://..., or expert:<name>.",
                    )
                if access == "metadata":
                    self.error(
                        "EVD002",
                        p + ".access",
                        "metadata-only access cannot verify a claim.",
                        "Set verified=false, or read the abstract/excerpt/full text and record that access level.",
                    )
                if access == "secondary" and not _nonempty_str(item.get("quote")):
                    self.error(
                        "EVD005",
                        p + ".quote",
                        "secondary evidence needs a quote from the secondary source.",
                        "Paste the sentence that states the claim.",
                    )
                if not _nonempty_str(item.get("quote")):
                    self.warn(
                        "EVD005",
                        p + ".quote",
                        "verified evidence has no supporting quote.",
                        "Paste the shortest sentence that supports the claim; it makes re-checking fast.",
                    )
            else:
                if not identifier:
                    self.warn(
                        "EVD004",
                        p + ".identifier",
                        "unverified evidence has no identifier.",
                        "Add a URL/DOI if available, or mark it as expert_input/speculative.",
                    )

            retrieved = item.get("retrieved_at")
            if not _nonempty_str(retrieved) or not re.match(r"^\d{4}-\d{2}-\d{2}$", str(retrieved)):
                self.warn(
                    "EVD006",
                    p + ".retrieved_at",
                    "retrieved_at should be YYYY-MM-DD.",
                    "Record the date the source was retrieved.",
                )
            else:
                try:
                    date.fromisoformat(str(retrieved))
                except ValueError:
                    self.warn(
                        "EVD006",
                        p + ".retrieved_at",
                        "retrieved_at is not a valid calendar date.",
                        "Use YYYY-MM-DD.",
                    )

            for key in ("claim", "citation", "locator", "quote"):
                value = item.get(key)
                if isinstance(value, str) and PLACEHOLDER_RE.search(value):
                    self.error(
                        "EVD007",
                        f"{p}.{key}",
                        "placeholder text found in evidence.",
                        "Fill with the actual claim/citation/locator/quote.",
                    )

    # ------------------------------------------------------------------
    # boundaries
    # ------------------------------------------------------------------
    def check_boundaries(self) -> None:
        boundaries = self.data.get("boundaries")
        if not isinstance(boundaries, list):
            self.error(
                "BND001",
                "$.boundaries",
                "boundaries must be a list.",
                "Diagnose at least the minimum number of boundaries for the selected mode.",
            )
            return

        if len(boundaries) < self.cfg["min_boundaries"]:
            self.error(
                "BND001",
                "$.boundaries",
                f"{self.mode} mode needs at least {self.cfg['min_boundaries']} boundaries; got {len(boundaries)}.",
                "Use the taxonomy in references/boundary-taxonomy.md.",
            )

        seen_ids: set[str] = set()
        types: set[str] = set()
        evidence_texts: list[str] = []
        severities: list[str] = []

        for idx, item in enumerate(boundaries):
            p = f"$.boundaries[{idx}]"
            if not isinstance(item, dict):
                self.error("BND002", p, "boundary must be an object.", "Use {id,type,severity,evidence,why_it_bounds,crossing_gain,crossing_risk}.")
                continue

            bid = item.get("id")
            if not _nonempty_str(bid):
                self.error("BND002", p + ".id", "boundary id is required.", "Use B1, B2, ...")
            elif bid in seen_ids:
                self.error("BND002", p + ".id", f"duplicate boundary id {bid!r}.", "Use unique ids.")
            else:
                seen_ids.add(bid)

            btype = item.get("type")
            if btype not in BOUNDARY_TYPES:
                self.error(
                    "BND002",
                    p + ".type",
                    f"boundary type must be one of {sorted(BOUNDARY_TYPES)}; got {btype!r}.",
                    "Use one of the eight taxonomy types.",
                )
            else:
                types.add(btype)

            severity = item.get("severity")
            if severity not in {"blocking", "material", "minor"}:
                self.error(
                    "BND004",
                    p + ".severity",
                    f"severity must be blocking/material/minor; got {severity!r}.",
                    "Use blocking for boundaries that can change the decision.",
                )
            else:
                severities.append(severity)

            evidence = item.get("evidence")
            if not _nonempty_str(evidence) or GENERIC_EVIDENCE_RE.match(str(evidence).strip()):
                self.error(
                    "BND003",
                    p + ".evidence",
                    "boundary needs a concrete quote or phrase from the input/frame.",
                    "Paste the phrase that reveals the boundary; do not write 'not stated'.",
                )
            else:
                evidence_texts.append(str(evidence).strip())
                if len(str(evidence).strip()) < 6:
                    self.warn(
                        "BND003",
                        p + ".evidence",
                        "boundary evidence is very short.",
                        "Quote enough text to let a reader locate the boundary.",
                    )

            for key in ("why_it_bounds", "crossing_gain", "crossing_risk"):
                if not _nonempty_str(item.get(key)):
                    self.error(
                        "BND005",
                        f"{p}.{key}",
                        f"boundary.{key} is required.",
                        "Explain why the boundary constrains the frame, what crossing buys, and what it risks.",
                    )

        if len(types) < self.cfg["min_boundary_types"]:
            self.error(
                "BND004",
                "$.boundaries",
                f"{self.mode} mode needs at least {self.cfg['min_boundary_types']} distinct boundary types; got {len(types)}.",
                "Do not list several boundaries of the same type; cover different constraints.",
            )

        if severities and all(s == "minor" for s in severities):
            self.warn(
                "BND006",
                "$.boundaries",
                "all boundaries are marked minor.",
                "Check whether at least one boundary can change the decision; if not, the question may not need expansion.",
            )

        if len(evidence_texts) >= 3 and len(set(evidence_texts)) == 1:
            self.warn(
                "BND007",
                "$.boundaries",
                "all boundaries cite the same evidence text.",
                "Each boundary should point to a distinct phrase or premise.",
            )

    # ------------------------------------------------------------------
    # bridges
    # ------------------------------------------------------------------
    def check_bridges(self) -> None:
        bridges = self.data.get("bridges")
        if not isinstance(bridges, list):
            self.error(
                "BRG001",
                "$.bridges",
                "bridges must be a list.",
                "Generate bridge cards from the diagnosed boundaries.",
            )
            return

        why_fewer = str(self.data.get("why_fewer_bridges", "")).strip()
        if len(bridges) < self.cfg["min_bridges"]:
            if len(bridges) >= 1 and len(why_fewer) >= 30:
                self.warn(
                    "BRG015",
                    "$.why_fewer_bridges",
                    f"fewer bridges than {self.mode} default ({len(bridges)} < {self.cfg['min_bridges']}) with explicit justification.",
                    "Confirm the other candidates were dropped by stress tests or native-concept checks, not for convenience.",
                )
            else:
                self.error(
                    "BRG001",
                    "$.bridges",
                    f"{self.mode} mode needs at least {self.cfg['min_bridges']} bridges (or >=1 with a >=30-char why_fewer_bridges); got {len(bridges)}.",
                    "Prefer 1-2 strong bridges plus why_fewer_bridges over padding weak ones.",
                )
        if len(bridges) > 10:
            self.warn(
                "BRG014",
                "$.bridges",
                f"{len(bridges)} bridges is a lot; check for padding.",
                "Keep the 3-6 strongest and record the rest as discarded or new questions.",
            )

        seen_ids: set[str] = set()
        all_scores: list[tuple] = []
        priorities: list[str] = []
        statuses: list[str] = []

        for idx, item in enumerate(bridges):
            p = f"$.bridges[{idx}]"
            if not isinstance(item, dict):
                self.error("BRG002", p, "bridge must be an object.", "Use the bridge-card fields from assets/expansion.template.json.")
                continue

            bid = item.get("id")
            if not _nonempty_str(bid):
                self.error("BRG002", p + ".id", "bridge id is required.", "Use BR1, BR2, ...")
            elif bid in seen_ids:
                self.error("BRG002", p + ".id", f"duplicate bridge id {bid!r}.", "Use unique ids.")
            else:
                seen_ids.add(bid)
                self.bridge_by_id[bid] = item

            for key in (
                "title",
                "source_domain",
                "target_domain",
                "source_claim",
                "native_concept_check",
                "transferable_prediction",
                "kill_criterion",
            ):
                if not _nonempty_str(item.get(key)):
                    self.error(
                        "BRG002",
                        f"{p}.{key}",
                        f"bridge.{key} is required.",
                        "Fill every bridge-card field; an empty field means the bridge is not ready.",
                    )

            operator = item.get("operator")
            if operator not in OPERATORS:
                self.error(
                    "BRG002",
                    p + ".operator",
                    f"operator must be one of {sorted(OPERATORS)}; got {operator!r}.",
                    "Use the operator names from references/bridge-operators.md.",
                )

            if (
                _nonempty_str(item.get("source_domain"))
                and _nonempty_str(item.get("target_domain"))
                and item.get("source_domain").strip().lower() == item.get("target_domain").strip().lower()
            ):
                self.warn(
                    "BRG013",
                    p,
                    "source_domain and target_domain are the same.",
                    "A bridge should cross a real domain boundary; if not, relabel it as a within-domain transfer.",
                )

            refs = _as_list(item.get("source_refs"))
            ref_items: list[dict] = []
            for ref in refs:
                if not _nonempty_str(ref):
                    self.warn("BRG008", p + ".source_refs", "empty evidence reference.", "Remove it or use an evidence id.")
                    continue
                ev = self.evidence_by_id.get(ref)
                if ev is None:
                    self.error(
                        "EVD004",
                        p + ".source_refs",
                        f"unknown evidence id {ref!r}.",
                        "Add the evidence item or fix the reference.",
                    )
                else:
                    ref_items.append(ev)

            read_verified = [
                ev
                for ev in ref_items
                if ev.get("verified") is True and ev.get("access") in ACCESS_READ
            ]
            tagged_count = sum(1 for ev in ref_items if ev.get("supports") in SUPPORTS_VALUES)
            has_side_tags = tagged_count > 0
            all_tagged = tagged_count == len(ref_items) and len(ref_items) > 0
            source_verified = [
                ev for ev in read_verified if ev.get("supports") in ("source", "both")
            ]
            target_verified = [
                ev for ev in read_verified if ev.get("supports") in ("target", "both")
            ]

            status = item.get("evidence_status")
            if status not in EVIDENCE_STATUS:
                self.error(
                    "BRG002",
                    p + ".evidence_status",
                    f"evidence_status must be one of {sorted(EVIDENCE_STATUS)}; got {status!r}.",
                    "verified = source + target support; plausible = source verified, transfer inferred; speculative = source/mapping unverified.",
                )
            else:
                statuses.append(status)
                if status == "verified":
                    if has_side_tags and not all_tagged:
                        self.warn(
                            "BRG016",
                            p + ".source_refs",
                            f"only {tagged_count}/{len(ref_items)} evidence items carry a valid supports tag; untagged items do not count as source/target proof.",
                            "Tag every cited evidence item with supports='source'/'target'/'both' (or 'context'), or omit tags on all of them.",
                        )
                    if all_tagged or has_side_tags:
                        if len(source_verified) < 1 or len(target_verified) < 1:
                            self.error(
                                "BRG007",
                                p,
                                f"a 'verified' bridge with supports tags needs >=1 read-level source/both and >=1 target/both evidence (got source={len(source_verified)}, target={len(target_verified)}); untagged and context tags do not count.",
                                "Add target-domain evidence tagged supports='target'/'both' and source evidence tagged supports='source'/'both', or lower evidence_status to 'plausible'.",
                            )
                    elif len(read_verified) < 2:
                        self.error(
                            "BRG007",
                            p,
                            "a 'verified' bridge needs at least two read-level verified evidence items (source mechanism + target relevance).",
                            "Lower the status to 'plausible', or tag evidence supports='source' and supports='target'.",
                        )
                    else:
                        self.warn(
                            "BRG016",
                            p + ".source_refs",
                            "verified bridge evidence has no supports side tags; cannot confirm target-side support.",
                            "Tag evidence items with supports='source' and supports='target' (or downgrade to plausible).",
                        )
                elif status == "plausible" and len(read_verified) < 1:
                    self.error(
                        "BRG007",
                        p,
                        "a 'plausible' bridge needs at least one read-level verified source for the source mechanism.",
                        "Retrieve the source, or mark the bridge 'speculative'.",
                    )
                elif status == "speculative" and not refs:
                    self.warn(
                        "BRG008",
                        p + ".source_refs",
                        "speculative bridge has no source reference.",
                        "Name the source field/mechanism you are speculating from, even if unverified.",
                    )
                elif status == "speculative" and read_verified:
                    self.info(
                        "BRG008",
                        p,
                        "bridge is marked speculative but has read-level evidence.",
                        "Consider 'plausible' if the source mechanism is verified; keep 'speculative' if the mapping is the weak part.",
                    )

            mapping = _as_list(item.get("mapping"))
            if len(mapping) < self.cfg["min_mapping"]:
                self.error(
                    "BRG003",
                    p + ".mapping",
                    f"{self.mode} mode needs at least {self.cfg['min_mapping']} mapping pairs; got {len(mapping)}.",
                    "Map concrete entities/relations, not just a mood.",
                )
            for midx, pair in enumerate(mapping):
                mp = f"{p}.mapping[{midx}]"
                if not isinstance(pair, dict):
                    self.error("BRG003", mp, "mapping item must be an object.", "Use {source,target,relation}.")
                    continue
                for key in ("source", "target", "relation"):
                    if not _nonempty_str(pair.get(key)):
                        self.error("BRG003", f"{mp}.{key}", f"mapping.{key} is required.", "State the source element, target element and relation.")
                relation = str(pair.get("relation", "")).strip()
                if relation and GENERIC_RELATION_RE.match(relation):
                    self.warn(
                        "BRG010",
                        mp + ".relation",
                        "mapping relation is generic ('similar'/'same').",
                        "State the structural relation, e.g. 'same role in the causal graph' or 'inverse constraint'.",
                    )

            disanalogies = _as_list(item.get("disanalogies"))
            if len(disanalogies) < 1:
                self.error(
                    "BRG004",
                    p + ".disanalogies",
                    "at least one disanalogy is required.",
                    "State where the mapping breaks; a bridge without a disanalogy is a metaphor.",
                )
            else:
                cleaned = [str(x).strip() for x in disanalogies if _nonempty_str(x)]
                if not cleaned:
                    self.error("BRG004", p + ".disanalogies", "disanalogies are empty.", "Write at least one specific mismatch.")
                else:
                    if any(GENERIC_DISANALOGY_RE.match(x) for x in cleaned):
                        self.error(
                            "BRG004",
                            p + ".disanalogies",
                            "disanalogy cannot be 'none'/'not applicable'.",
                            "Name the scope condition or mechanism that does not transfer.",
                        )
                    if sum(len(x) for x in cleaned) < 20:
                        self.warn(
                            "BRG009",
                            p + ".disanalogies",
                            "disanalogies are very short; metaphor-only risk.",
                            "Explain the concrete mismatch, not just 'not identical'.",
                        )
                    if any(VAGUE_DISANALOGY_RE.match(x) for x in cleaned):
                        self.warn(
                            "BRG017",
                            p + ".disanalogies",
                            "disanalogy only states that domains/backgrounds differ, without naming a mechanism or scope condition.",
                            "Name the specific mechanism, incentive, data scale or boundary condition that fails to transfer.",
                        )

            prediction = str(item.get("transferable_prediction", "")).strip()
            if prediction and len(prediction) < 20:
                self.warn(
                    "BRG009",
                    p + ".transferable_prediction",
                    "prediction is very short.",
                    "State an observable, discriminating prediction.",
                )
            if prediction and not TESTABILITY_RE.search(prediction):
                self.warn(
                    "BRG009",
                    p + ".transferable_prediction",
                    "prediction has no obvious testability cue (comparison, direction, probability, threshold).",
                    "Rewrite as a comparison or threshold that could fail.",
                )

            native = str(item.get("native_concept_check", "")).strip()
            if native and (GENERIC_EVIDENCE_RE.match(native) or len(native) < 10):
                self.warn(
                    "BRG011",
                    p + ".native_concept_check",
                    "native_concept_check is too vague.",
                    "Record which target-field searches you ran and what native concept exists, or state that none was found.",
                )

            scores = item.get("scores")
            if not isinstance(scores, dict):
                self.error("BRG010", p + ".scores", "scores must be an object.", "Use the five 1-5 scores.")
                scores = {}
            clean_scores: dict[str, float] = {}
            for key in SCORE_KEYS:
                value = scores.get(key)
                if not isinstance(value, (int, float)) or isinstance(value, bool) or not (1 <= float(value) <= 5):
                    self.error(
                        "BRG010",
                        f"{p}.scores.{key}",
                        f"score must be a number between 1 and 5; got {value!r}.",
                        "Use integers 1-5; see references/rubric.md for anchors.",
                    )
                else:
                    clean_scores[key] = float(value)
            if len(clean_scores) == len(SCORE_KEYS):
                ws = weighted_score(clean_scores)
                all_scores.append(tuple(sorted(clean_scores.items())))
                self.bridge_scores.append(
                    {
                        "id": bid,
                        "title": item.get("title", ""),
                        "priority": item.get("priority", ""),
                        "evidence_status": status,
                        "weighted_score": ws,
                    }
                )
            else:
                ws = 0.0

            priority = item.get("priority")
            if priority not in PRIORITIES:
                self.error(
                    "BRG002",
                    p + ".priority",
                    f"priority must be one of {sorted(PRIORITIES)}; got {priority!r}.",
                    "Use P1 (test next), P2 (keep warm), P3 (park).",
                )
            else:
                priorities.append(priority)
                if priority == "P1" and ws and ws < 3.5:
                    self.warn(
                        "BRG012",
                        p + ".priority",
                        f"P1 bridge has weighted score {ws} (<3.5).",
                        "Lower the priority or strengthen evidence/falsifiability.",
                    )
                if priority == "P3" and ws and ws >= 4.5:
                    self.info(
                        "BRG012",
                        p + ".priority",
                        f"P3 bridge has weighted score {ws} (>=4.5).",
                        "Check whether it deserves P1/P2.",
                    )

            kill = str(item.get("kill_criterion", "")).strip()
            if kill and len(kill) < 15:
                self.warn(
                    "BRG009",
                    p + ".kill_criterion",
                    "kill criterion is very short.",
                    "State the observation that would make you drop the bridge.",
                )
            if kill and not CONDITIONAL_RE.search(kill):
                self.warn(
                    "BRG009",
                    p + ".kill_criterion",
                    "kill criterion has no obvious condition.",
                    "Use 'if ... then drop' or a threshold.",
                )

        if statuses and all(s == "speculative" for s in statuses):
            self.error(
                "SYS001",
                "$.bridges",
                "all bridges are speculative.",
                "Retrieve at least one source mechanism and raise at least one bridge to plausible; otherwise the expansion is unsupported.",
            )
        elif self.mode != "quick" and not any(s in {"verified", "plausible"} for s in statuses):
            self.error(
                "SYS001",
                "$.bridges",
                "no evidence-backed bridge.",
                "Add at least one plausible/verified bridge with a read-level source.",
            )

        if len(priorities) >= 2 and all(p == "P1" for p in priorities):
            self.warn(
                "SYS003",
                "$.bridges",
                "every bridge is P1.",
                "Prioritize: not every bridge can be tested next.",
            )

        if len(all_scores) >= 2 and len(set(all_scores)) == 1:
            self.warn(
                "SYS002",
                "$.bridges",
                "all bridges have identical score vectors.",
                "Score each bridge independently; identical scores suggest rubber-stamping.",
            )

        if all_scores and all(all(v == 5.0 for _, v in row) for row in all_scores):
            self.warn(
                "SYS004",
                "$.bridges",
                "every score is 5.",
                "Use the full scale; overconfidence weakens prioritization.",
            )

    # ------------------------------------------------------------------
    # stress tests
    # ------------------------------------------------------------------
    def check_stress_tests(self) -> None:
        tests = self.data.get("stress_tests")
        if not isinstance(tests, list):
            self.error(
                "STR001",
                "$.stress_tests",
                "stress_tests must be a list.",
                "Stress-test at least the P1 bridges.",
            )
            return

        if len(tests) < self.cfg["min_stress"]:
            self.error(
                "STR001",
                "$.stress_tests",
                f"{self.mode} mode needs at least {self.cfg['min_stress']} stress tests; got {len(tests)}.",
                "Add rival explanations, negative-transfer checks and a verdict.",
            )

        covered: set[str] = set()
        verdicts: list[str] = []
        for idx, item in enumerate(tests):
            p = f"$.stress_tests[{idx}]"
            if not isinstance(item, dict):
                self.error("STR002", p, "stress test must be an object.", "Use {bridge_id,rival_explanations,negative_transfer_check,red_team_questions,verdict,reason}.")
                continue

            bid = item.get("bridge_id")
            if not _nonempty_str(bid) or bid not in self.bridge_by_id:
                self.error(
                    "STR002",
                    p + ".bridge_id",
                    f"stress test references unknown bridge {bid!r}.",
                    "Use a bridge id from $.bridges.",
                )
            else:
                covered.add(bid)

            rivals = _as_list(item.get("rival_explanations"))
            if len(rivals) < self.cfg["min_rivals"]:
                self.error(
                    "STR003",
                    p + ".rival_explanations",
                    f"{self.mode} mode needs at least {self.cfg['min_rivals']} rival explanations; got {len(rivals)}.",
                    "Name at least one alternative explanation or mechanism.",
                )
            if any(not _nonempty_str(x) for x in rivals):
                self.warn("STR003", p + ".rival_explanations", "empty rival explanation.", "Remove it or fill it.")

            if not _nonempty_str(item.get("negative_transfer_check")):
                self.error(
                    "STR003",
                    p + ".negative_transfer_check",
                    "negative_transfer_check is required.",
                    "Ask what failed in the source field and what the target analogue would be.",
                )

            questions = _as_list(item.get("red_team_questions"))
            if not questions:
                self.error(
                    "STR003",
                    p + ".red_team_questions",
                    "at least one red-team question is required.",
                    "Ask what would make this bridge a metaphor or a duplicate.",
                )

            verdict = item.get("verdict")
            if verdict not in VERDICTS:
                self.error(
                    "STR003",
                    p + ".verdict",
                    f"verdict must be keep/revise/drop; got {verdict!r}.",
                    "Record the outcome of the stress test.",
                )
            else:
                verdicts.append(verdict)

            reason = item.get("reason")
            if not _nonempty_str(reason):
                self.error("STR003", p + ".reason", "reason is required.", "Explain the verdict.")
            elif len(str(reason).strip()) < 20:
                self.warn("STR003", p + ".reason", "reason is very short.", "State the decisive consideration.")

        p1_ids = {
            b.get("id")
            for b in _as_list(self.data.get("bridges"))
            if isinstance(b, dict) and b.get("priority") == "P1" and _nonempty_str(b.get("id"))
        }
        missing_p1 = sorted(p1_ids - covered)
        if missing_p1:
            self.error(
                "STR002",
                "$.stress_tests",
                f"P1 bridges not stress-tested: {', '.join(missing_p1)}.",
                "Add a stress test for every P1 bridge.",
            )

        if len(verdicts) >= 2 and all(v == "keep" for v in verdicts):
            self.info(
                "STR004",
                "$.stress_tests",
                "no bridge was revised or dropped.",
                "Confirm this is a genuine result, not rubber-stamping; record any near-miss in discarded.",
            )

    # ------------------------------------------------------------------
    # verification
    # ------------------------------------------------------------------
    def check_verification(self) -> None:
        v = self.data.get("verification")
        if not isinstance(v, dict):
            self.error(
                "VER001",
                "$.verification",
                "verification must be an object.",
                "End with one minimal discriminating test, not a list of vague next steps.",
            )
            return

        for key in ("discriminating_question", "minimal_test", "decision_rule", "cost_estimate", "stop_condition"):
            if not _nonempty_str(v.get(key)):
                self.error(
                    "VER001",
                    f"$.verification.{key}",
                    f"verification.{key} is required.",
                    "Fill this field; the output must end in a testable next step.",
                )

        data_sources = _as_list(v.get("data_or_sources"))
        if not data_sources or not all(_nonempty_str(x) for x in data_sources):
            self.error(
                "VER002",
                "$.verification.data_or_sources",
                "data_or_sources must be a non-empty list of strings.",
                "Name the dataset, literature search or small study that can run the test.",
            )

        hypotheses = _as_list(v.get("hypotheses"))
        if len(hypotheses) < self.cfg["min_hypotheses"]:
            self.error(
                "VER002",
                "$.verification.hypotheses",
                f"{self.mode} mode needs at least {self.cfg['min_hypotheses']} hypotheses; got {len(hypotheses)}.",
                "Write competing hypotheses so the test can discriminate.",
            )

        seen: set[str] = set()
        observations: list[str] = []
        for idx, h in enumerate(hypotheses):
            p = f"$.verification.hypotheses[{idx}]"
            if not isinstance(h, dict):
                self.error("VER002", p, "hypothesis must be an object.", "Use {id,statement,predicted_observation,if_true_action}.")
                continue
            hid = h.get("id")
            if not _nonempty_str(hid):
                self.error("VER002", p + ".id", "hypothesis id is required.", "Use H1, H2, ...")
            elif hid in seen:
                self.error("VER002", p + ".id", f"duplicate hypothesis id {hid!r}.", "Use unique ids.")
            else:
                seen.add(hid)
            for key in ("statement", "predicted_observation", "if_true_action"):
                if not _nonempty_str(h.get(key)):
                    self.error("VER002", f"{p}.{key}", f"hypothesis.{key} is required.", "Fill the hypothesis row.")
            obs = str(h.get("predicted_observation", "")).strip()
            if obs:
                observations.append(obs)

        if len(observations) >= 2 and len(set(observations)) == 1:
            self.warn(
                "VER003",
                "$.verification.hypotheses",
                "competing hypotheses predict the same observation.",
                "Make the predictions differ, or the test cannot discriminate.",
            )

        rule = str(v.get("decision_rule", "")).strip()
        if rule and not CONDITIONAL_RE.search(rule):
            self.warn(
                "VER003",
                "$.verification.decision_rule",
                "decision rule has no obvious if/then/otherwise structure.",
                "Write 'if X then pursue; if not X then drop'.",
            )

    # ------------------------------------------------------------------
    # cognitive update
    # ------------------------------------------------------------------
    def check_update(self) -> None:
        u = self.data.get("cognitive_update")
        if not isinstance(u, dict):
            self.error(
                "UPD001",
                "$.cognitive_update",
                "cognitive_update must be an object.",
                "Record what changed, what was discarded, and when to re-run.",
            )
            return

        for key in ("before", "after"):
            values = _as_list(u.get(key))
            if not values or not all(_nonempty_str(x) for x in values):
                self.error(
                    "UPD001",
                    f"$.cognitive_update.{key}",
                    f"cognitive_update.{key} must be a non-empty list of strings.",
                    "State the frame before and after the expansion.",
                )

        before = {str(x).strip() for x in _as_list(u.get("before")) if _nonempty_str(x)}
        after = {str(x).strip() for x in _as_list(u.get("after")) if _nonempty_str(x)}
        if before and after and before == after:
            self.warn(
                "UPD001",
                "$.cognitive_update",
                "before and after are identical.",
                "If nothing changed, say so explicitly and explain why the expansion was unnecessary.",
            )

        discarded = _as_list(u.get("discarded"))
        if len(discarded) < self.cfg["min_discarded"]:
            self.warn(
                "UPD002",
                "$.cognitive_update.discarded",
                f"{self.mode} mode expects at least {self.cfg['min_discarded']} discarded idea(s); got {len(discarded)}.",
                "Record what looked attractive but failed the stress test; do not invent a discard.",
            )
        for idx, item in enumerate(discarded):
            p = f"$.cognitive_update.discarded[{idx}]"
            if not isinstance(item, dict):
                self.error("UPD002", p, "discarded item must be an object.", "Use {idea,reason}.")
                continue
            if not _nonempty_str(item.get("idea")) or not _nonempty_str(item.get("reason")):
                self.error("UPD002", p, "discarded item needs idea and reason.", "State what was dropped and why.")
            elif len(str(item.get("reason")).strip()) < 10:
                self.warn("UPD002", p + ".reason", "discard reason is very short.", "State the failed test or mismatch.")

        questions = _as_list(u.get("new_questions"))
        if not questions:
            self.warn(
                "UPD003",
                "$.cognitive_update.new_questions",
                "no new questions recorded.",
                "List 1-3 questions opened by the expansion.",
            )

        if not _nonempty_str(u.get("next_review_trigger")):
            self.error(
                "UPD003",
                "$.cognitive_update.next_review_trigger",
                "next_review_trigger is required.",
                "Name the event that should trigger a re-run, e.g. new outcome labels or a failed replication.",
            )

    # ------------------------------------------------------------------
    # limitations
    # ------------------------------------------------------------------
    def check_limitations(self) -> None:
        limitations = self.data.get("limitations")
        if not isinstance(limitations, list) or len(limitations) < self.cfg["min_limitations"]:
            self.error(
                "LIM001",
                "$.limitations",
                f"{self.mode} mode needs at least {self.cfg['min_limitations']} limitation(s).",
                "State what this expansion did not cover or could not verify.",
            )
            return
        if not all(_nonempty_str(x) for x in limitations):
            self.error("LIM001", "$.limitations", "limitation entries must be non-empty strings.", "Remove empty entries.")
        if any(GENERIC_EVIDENCE_RE.match(str(x).strip()) for x in limitations):
            self.warn(
                "LIM002",
                "$.limitations",
                "limitation entry is generic ('none').",
                "Name a concrete limitation, even if the conclusion is robust.",
            )

    # ------------------------------------------------------------------
    # search log
    # ------------------------------------------------------------------
    def check_search_log(self) -> None:
        log = self.data.get("search_log")
        if not isinstance(log, list):
            if self.mode != "quick":
                self.warn(
                    "SRC001",
                    "$.search_log",
                    "search_log is missing.",
                    "Record the queries/tools used to retrieve the evidence; this makes the expansion reproducible.",
                )
            return

        if len(log) < self.cfg["min_searches"]:
            self.warn(
                "SRC001",
                "$.search_log",
                f"{self.mode} mode expects at least {self.cfg['min_searches']} search log entries; got {len(log)}.",
                "Add the queries you actually ran (query, tool, date, what it returned).",
            )

        for idx, item in enumerate(log):
            p = f"$.search_log[{idx}]"
            if not isinstance(item, dict):
                self.warn("SRC002", p, "search log item should be an object.", "Use {query,tool,date,result}.")
                continue
            for key in ("query", "tool", "date"):
                if not _nonempty_str(item.get(key)):
                    self.warn("SRC002", f"{p}.{key}", f"search_log.{key} is empty.", "Record the query, tool and date.")
            if _nonempty_str(item.get("date")) and not re.match(r"^\d{4}-\d{2}-\d{2}$", str(item["date"])):
                self.warn("SRC002", p + ".date", "search_log.date should be YYYY-MM-DD.", "Use an ISO date.")

    # ------------------------------------------------------------------
    # global checks
    # ------------------------------------------------------------------
    def check_global(self) -> None:
        if not _nonempty_str(self.data.get("title")):
            pass  # already warned

        # A standard/deep report without any plausible/verified bridge is not useful.
        bridges = _as_list(self.data.get("bridges"))
        if bridges and self.mode != "quick":
            statuses = [b.get("evidence_status") for b in bridges if isinstance(b, dict)]
            if statuses and not any(s in {"verified", "plausible"} for s in statuses):
                # SYS001 is emitted in check_bridges; avoid duplicate.
                pass

        # If there is evidence but no search log, note it once.
        if _as_list(self.data.get("evidence")) and not _as_list(self.data.get("search_log")):
            if self.mode != "quick":
                self.info(
                    "SRC003",
                    "$.search_log",
                    "evidence exists but no search queries were logged.",
                    "Add a short search_log so a reader can reproduce the retrieval.",
                )

    # ------------------------------------------------------------------
    # report
    # ------------------------------------------------------------------
    def report(self) -> dict:
        # dedupe identical findings
        unique: dict[tuple, dict] = {}
        for f in self.findings:
            key = (f["rule_id"], f["severity"], f["path"], f["message"])
            unique.setdefault(key, f)
        findings = sorted(
            unique.values(),
            key=lambda f: (
                {"error": 0, "warn": 1, "info": 2}.get(f["severity"], 3),
                f["path"],
                f["rule_id"],
            ),
        )
        counts = {"error": 0, "warn": 0, "info": 0}
        for f in findings:
            counts[f["severity"]] = counts.get(f["severity"], 0) + 1

        return {
            "tool": "validate_expansion",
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
                "assumptions": len(_as_list(_as_dict(self.data.get("frame")).get("assumptions"))),
                "boundaries": len(_as_list(self.data.get("boundaries"))),
                "boundary_types": len(
                    {
                        b.get("type")
                        for b in _as_list(self.data.get("boundaries"))
                        if isinstance(b, dict) and b.get("type")
                    }
                ),
                "bridges": len(_as_list(self.data.get("bridges"))),
                "stress_tests": len(_as_list(self.data.get("stress_tests"))),
                "evidence": len(_as_list(self.data.get("evidence"))),
                "search_log": len(_as_list(self.data.get("search_log"))),
            },
            "bridge_scores": sorted(
                self.bridge_scores,
                key=lambda x: (-float(x.get("weighted_score") or 0), str(x.get("id"))),
            ),
            "findings": findings,
        }


# ----------------------------------------------------------------------
# rendering
# ----------------------------------------------------------------------
def render_markdown(report: dict) -> str:
    s = report["summary"]
    lines: list[str] = []
    lines.append("# 博学者的边界漫步（EDGE-5）自检报告")
    lines.append("")
    lines.append(f"- 输入：`{report['input']}`")
    lines.append(f"- 模式：`{report['mode']}`")
    lines.append(
        f"- 结果：**{s['verdict'].upper()}** — error {s['errors']} / warn {s['warnings']} / info {s['infos']}"
    )
    lines.append("")
    lines.append("## 统计")
    lines.append("")
    stats = report["stats"]
    lines.append("| 项目 | 数量 |")
    lines.append("|---|---:|")
    for key, label in [
        ("assumptions", "假设"),
        ("boundaries", "边界"),
        ("boundary_types", "边界类型"),
        ("bridges", "跨域桥"),
        ("stress_tests", "压力测试"),
        ("evidence", "证据条目"),
        ("search_log", "检索记录"),
    ]:
        lines.append(f"| {label} | {stats.get(key, 0)} |")
    lines.append("")

    if report.get("bridge_scores"):
        lines.append("## 桥接卡加权分")
        lines.append("")
        lines.append("| ID | 标题 | 优先级 | 证据状态 | 加权分 |")
        lines.append("|---|---|---|---|---:|")
        for row in report["bridge_scores"]:
            lines.append(
                f"| {row.get('id', '')} | {row.get('title', '')} | {row.get('priority', '')} | "
                f"{row.get('evidence_status', '')} | {row.get('weighted_score', 0)} |"
            )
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
        "本报告只检查结构、证据台账、桥接卡完整性与明显的隐喻式/占位式失败；"
        "它不判断桥接在科学上是否成立。成立与否仍需按 `references/rubric.md` 做人工或独立评审。"
    )
    lines.append("")
    return "\n".join(lines)


# ----------------------------------------------------------------------
# self-test
# ----------------------------------------------------------------------
def _selftest(script_path: Path) -> int:
    fixtures = script_path.resolve().parent.parent / "tests" / "fixtures"
    cases = [
        ("valid_standard.json", 0),
        ("invalid_metaphor_only.json", 1),
        ("invalid_verified_no_evidence.json", 1),
        ("invalid_bad_identifier.json", 1),
    ]
    failures = 0
    for name, expected_errors in cases:
        path = fixtures / name
        if not path.exists():
            print(f"[SKIP] {name}: fixture not found at {path}")
            failures += 1
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            print(f"[FAIL] {name}: cannot parse: {exc}")
            failures += 1
            continue
        report = Validator(data, str(path)).run()
        actual = report["summary"]["errors"]
        ok = (actual == 0) if expected_errors == 0 else (actual > 0)
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: errors={actual} (expected {'0' if expected_errors == 0 else '>0'})")
        if not ok:
            failures += 1
    if failures:
        print(f"self-test failed: {failures} case(s)")
        return 1
    print("self-test passed: all fixtures behaved as expected")
    return 0


# ----------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Validate a polymath-edgewalk research-track (EDGE-5) session JSON.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python -X utf8 scripts/validate_expansion.py session/expansion.json\n"
            "  python -X utf8 scripts/validate_expansion.py session/expansion.json --out session/validation.json --md session/validation.md\n"
            "  python -X utf8 scripts/validate_expansion.py --self-test\n"
        ),
    )
    p.add_argument("input", nargs="?", help="path to expansion.json")
    p.add_argument("--out", help="write the JSON validation report to this path")
    p.add_argument("--md", help="write the Markdown validation report to this path")
    p.add_argument(
        "--fail-on",
        choices=["error", "warn", "never"],
        default="error",
        help="exit nonzero when a finding at or above this severity exists (default: error)",
    )
    p.add_argument("--quiet", action="store_true", help="do not print the Markdown report to stdout")
    p.add_argument("--self-test", action="store_true", help="run the built-in fixture checks and exit")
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

    report = Validator(data, str(path)).run()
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
    sev_rank = {"error": 0, "warn": 1, "info": 2}
    worst = min((sev_rank[f["severity"]] for f in report["findings"]), default=99)
    return 1 if worst <= threshold else 0


if __name__ == "__main__":
    raise SystemExit(main())
