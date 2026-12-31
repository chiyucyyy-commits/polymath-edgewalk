#!/usr/bin/env python3
"""Cross-session curiosity ledger and anti-repetition memory for polymath-edgewalk.

The model itself has no cross-session memory; continuity comes from the JSON file
maintained here. Standard library only.

Ledger path resolution:
  explicit path / --ledger > POLYMATH_LEDGER env var > .polymath/curiosity_ledger.json

Exit codes:
  0 success (including check with duplicates and add rejected as exact duplicate)
  1 usage / data validation error (including corrupt ledger JSON)
  2 I/O read/write failure
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "2.0"
ENV_LEDGER = "POLYMATH_LEDGER"
DEFAULT_RELATIVE_PATH = Path(".polymath") / "curiosity_ledger.json"

KINDS = ("reading", "bridge", "insight")
ACCESS_TYPES = ("full_text", "excerpt", "abstract", "metadata", "none")
STATUSES = ("speculative", "plausible", "tested", "rejected", "read")
EXACT_REASONS = ("doi", "arxiv")
DEFAULT_THRESHOLD = 0.55
MAX_DOMAIN_COUNT = 3

_DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)+", re.IGNORECASE)
_ARXIV_NEW_RE = re.compile(r"(\d{4}\.\d{4,5})(?:v\d+)?", re.IGNORECASE)
_ARXIV_OLD_RE = re.compile(r"([a-z-]+(?:\.[a-z]{2})?/\d{7})(?:v\d+)?", re.IGNORECASE)
_WS_RE = re.compile(r"\s+")


class _UsageError(Exception):
    pass


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise _UsageError(message)


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _empty_ledger() -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "updated_at": _utc_now_iso(),
        "entries": [],
    }


def default_ledger_path() -> Path:
    env_value = os.environ.get(ENV_LEDGER, "").strip()
    if env_value:
        return Path(env_value)
    return DEFAULT_RELATIVE_PATH


def _resolve_path(path: str | os.PathLike[str] | None) -> Path:
    if path is not None:
        return Path(path)
    return default_ledger_path()


def _validate_ledger_structure(data: Any) -> None:
    if not isinstance(data, dict):
        raise ValueError("ledger root must be a JSON object")
    entries = data.get("entries")
    if not isinstance(entries, list):
        raise ValueError("ledger 'entries' must be a list")
    for item in entries:
        if not isinstance(item, dict):
            raise ValueError("each ledger entry must be a JSON object")


def load_ledger(path: str | os.PathLike[str] | None = None) -> dict:
    target = _resolve_path(path)
    if not target.exists():
        return _empty_ledger()
    try:
        raw = target.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"ledger is not valid UTF-8: {target}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in ledger {target}: {exc}") from exc
    _validate_ledger_structure(data)
    return data


def save_ledger(ledger: dict, path: str | os.PathLike[str] | None = None) -> Path:
    if not isinstance(ledger, dict):
        raise ValueError("ledger must be a dict")
    target = _resolve_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(ledger)
    payload["schema_version"] = SCHEMA_VERSION
    payload["updated_at"] = _utc_now_iso()
    payload.setdefault("entries", [])
    _validate_ledger_structure(payload)

    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp_name, target)
    except BaseException:
        if os.path.exists(tmp_name):
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
        raise
    return target


def normalize_doi(doi: str) -> str:
    if not doi:
        return ""
    text = str(doi).strip().lower()
    previous = None
    while text and text != previous:
        previous = text
        text = _DOI_PREFIX_RE.sub("", text).strip()
    return text.rstrip("/")


def _extract_arxiv_id(text: str) -> str:
    if not text:
        return ""
    raw = str(text).strip().lower()
    is_explicit = (
        "arxiv" in raw
        or raw.startswith("arxiv:")
        or "/" in raw
        or bool(re.fullmatch(r"\d{4}\.\d{4,5}(?:v\d+)?", raw))
    )
    if not is_explicit:
        return ""
    m_old = _ARXIV_OLD_RE.search(raw)
    if m_old and ("arxiv" in raw or re.fullmatch(r"[a-z.-]+(?:\.[a-z]{2})?/\d{7}(?:v\d+)?", raw)):
        return m_old.group(1)
    m_new = _ARXIV_NEW_RE.search(raw)
    if m_new:
        return m_new.group(1)
    return ""


def _bigrams(text: str) -> set[str]:
    cleaned = "".join(ch for ch in text.lower() if ch.isalnum())
    if not cleaned:
        return set()
    if len(cleaned) == 1:
        return {cleaned}
    return {cleaned[i : i + 2] for i in range(len(cleaned) - 1)}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def normalize_mechanism(mechanism: str) -> str:
    return _WS_RE.sub(" ", str(mechanism or "").strip().lower())


def find_duplicates(
    ledger: dict,
    *,
    kind: str | None = None,
    doi: str = "",
    title: str = "",
    mechanism: str = "",
    source_domain: str = "",
    threshold: float = DEFAULT_THRESHOLD,
) -> list[dict]:
    if not (0 < float(threshold) <= 1.0):
        raise ValueError("threshold must be in (0, 1]")
    entries = ledger.get("entries", []) if isinstance(ledger, dict) else []
    query_doi = normalize_doi(doi)
    query_arxiv = _extract_arxiv_id(doi)
    query_title = str(title or "").strip()
    query_mech = str(mechanism or "").strip()
    title_grams = _bigrams(query_title) if query_title else set()
    mech_grams = _bigrams(query_mech) if query_mech else set()

    results: list[dict] = []
    for e in entries:
        if not isinstance(e, dict):
            continue
        if kind and e.get("kind") != kind:
            continue
        reasons: list[tuple[str, float]] = []
        entry_doi = normalize_doi(str(e.get("doi") or ""))
        if query_doi and entry_doi and query_doi == entry_doi:
            reasons.append(("doi", 1.0))
        elif query_arxiv:
            entry_arxiv = _extract_arxiv_id(str(e.get("doi") or "")) or _extract_arxiv_id(
                str(e.get("url") or "")
            )
            if entry_arxiv and entry_arxiv == query_arxiv:
                reasons.append(("arxiv", 1.0))

        best_fuzzy: tuple[str, float] | None = None
        if title_grams:
            sim_t = _jaccard(title_grams, _bigrams(str(e.get("title") or "")))
            if sim_t >= threshold:
                best_fuzzy = ("title", sim_t)
        if mech_grams:
            sim_m = _jaccard(mech_grams, _bigrams(str(e.get("mechanism") or "")))
            if sim_m >= threshold and (best_fuzzy is None or sim_m > best_fuzzy[1]):
                best_fuzzy = ("mechanism", sim_m)
        if best_fuzzy is not None:
            reasons.append(best_fuzzy)

        if reasons:
            exact = [r for r in reasons if r[0] in EXACT_REASONS]
            chosen = exact[0] if exact else max(reasons, key=lambda r: r[1])
            results.append(
                {"entry": e, "reason": chosen[0], "similarity": round(float(chosen[1]), 4)}
            )
    return results


def _validate_surprise(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("surprise must be an integer between 1 and 5")
    if not (1 <= value <= 5):
        raise ValueError("surprise must be between 1 and 5")
    return value


def _normalize_entry_input(entry: dict, existing_ids: set[str]) -> dict:
    if not isinstance(entry, dict):
        raise ValueError("entry must be a dict")
    kind = str(entry.get("kind") or "").strip()
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {list(KINDS)}")
    source_domain = str(entry.get("source_domain") or "").strip()
    if not source_domain:
        raise ValueError("source_domain is required and must be non-empty")

    access = str(entry.get("access") or "abstract").strip()
    if access not in ACCESS_TYPES:
        raise ValueError(f"access must be one of {list(ACCESS_TYPES)}")
    if access == "none" and kind != "bridge":
        raise ValueError("access 'none' is only allowed for kind='bridge'")

    status = str(entry.get("status") or "").strip()
    if not status:
        status = "read" if kind == "reading" else "plausible"
    if status not in STATUSES:
        raise ValueError(f"status must be one of {list(STATUSES)}")

    surprise = _validate_surprise(entry.get("surprise", 3))

    raw_sigs = entry.get("signatures") or []
    if isinstance(raw_sigs, str):
        signatures = [s.strip() for s in raw_sigs.split(",") if s.strip()]
    elif isinstance(raw_sigs, list):
        signatures = [str(s).strip() for s in raw_sigs if str(s).strip()]
    else:
        raise ValueError("signatures must be a list of strings")

    now_iso = _utc_now_iso()
    base_hash = hashlib.sha256(
        f"{now_iso}|{kind}|{source_domain}|{entry.get('title', '')}|{os.urandom(4).hex()}".encode("utf-8")
    ).hexdigest()[:10]
    candidate_id = str(entry.get("id") or "").strip()
    if not candidate_id or candidate_id in existing_ids:
        candidate_id = f"{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{base_hash}"
    suffix = 1
    unique_id = candidate_id
    while unique_id in existing_ids:
        unique_id = f"{candidate_id}-{suffix}"
        suffix += 1

    return {
        "id": unique_id,
        "timestamp": str(entry.get("timestamp") or now_iso),
        "kind": kind,
        "source_domain": source_domain,
        "source_family": str(entry.get("source_family") or ""),
        "target_context": str(entry.get("target_context") or ""),
        "signatures": signatures,
        "title": str(entry.get("title") or ""),
        "doi": normalize_doi(str(entry.get("doi") or "")),
        "url": str(entry.get("url") or ""),
        "access": access,
        "mechanism": str(entry.get("mechanism") or ""),
        "disanalogy": str(entry.get("disanalogy") or ""),
        "native_concept": str(entry.get("native_concept") or ""),
        "surprise": surprise,
        "status": status,
        "next_question": str(entry.get("next_question") or ""),
    }


def append_entry(
    ledger: dict, entry: dict, allow_repeat: bool = False
) -> tuple[dict, bool, list[dict]]:
    if not isinstance(ledger, dict):
        raise ValueError("ledger must be a dict")
    existing_entries = list(ledger.get("entries") or [])
    existing_ids = {str(e.get("id")) for e in existing_entries if isinstance(e, dict)}

    normalized = _normalize_entry_input(entry, existing_ids)
    duplicates = find_duplicates(
        {"entries": existing_entries},
        doi=normalized["doi"],
        title=normalized["title"],
        mechanism=normalized["mechanism"],
        source_domain=normalized["source_domain"],
    )
    has_exact = any(d["reason"] in EXACT_REASONS for d in duplicates)
    if has_exact and not allow_repeat:
        return ledger, False, duplicates

    updated = dict(ledger)
    updated["schema_version"] = SCHEMA_VERSION
    updated["updated_at"] = _utc_now_iso()
    updated["entries"] = existing_entries + [normalized]
    return updated, True, duplicates


def _split_csv(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return [str(part).strip() for part in value if str(part).strip()]


def frontier_summary(
    ledger: dict,
    atlas: Any = None,
    target_signatures: Any = None,
    count: int = 5,
) -> dict:
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("count must be a positive integer")
    entries = [e for e in (ledger.get("entries") or []) if isinstance(e, dict)]

    by_kind: Counter[str] = Counter()
    by_access: Counter[str] = Counter()
    reading_by_access: Counter[str] = Counter()
    by_status: Counter[str] = Counter()
    domain_counter: Counter[str] = Counter()
    questions: list[str] = []
    seen_questions: set[str] = set()
    pair_counter: Counter[tuple[str, str]] = Counter()

    for e in entries:
        kind = str(e.get("kind") or "")
        access = str(e.get("access") or "")
        status = str(e.get("status") or "")
        if kind:
            by_kind[kind] += 1
        if access:
            by_access[access] += 1
            if kind == "reading":
                reading_by_access[access] += 1
        if status:
            by_status[status] += 1
        sd = str(e.get("source_domain") or "").strip()
        if sd:
            domain_counter[sd] += 1
        mech_norm = normalize_mechanism(str(e.get("mechanism") or ""))
        if sd and mech_norm:
            pair_counter[(sd, mech_norm)] += 1

    for e in reversed(entries):
        q = str(e.get("next_question") or "").strip()
        if q and q not in seen_questions:
            seen_questions.add(q)
            questions.append(q)
            if len(questions) >= 5:
                break

    domain_counts_top = dict(
        sorted(domain_counter.items(), key=lambda kv: (-kv[1], kv[0]))[:20]
    )
    by_kind_out = {k: by_kind.get(k, 0) for k in KINDS}
    for k, v in sorted(by_kind.items()):
        by_kind_out.setdefault(k, v)
    by_access_out = {k: by_access.get(k, 0) for k in ACCESS_TYPES}
    reading_by_access_out = {k: reading_by_access.get(k, 0) for k in ACCESS_TYPES}
    by_status_out = {k: by_status.get(k, 0) for k in STATUSES}

    underexplored: list[dict] = []
    if atlas is not None:
        domains = atlas.get("domains", []) if isinstance(atlas, dict) else atlas
        if not isinstance(domains, list):
            raise ValueError("atlas must be a list of domain dicts (or {'domains': [...]})")
        targets = set(_split_csv(target_signatures))
        primary: list[dict] = []
        far_unseen: list[dict] = []
        far_seen_few: list[dict] = []
        for d in domains:
            if not isinstance(d, dict):
                continue
            did = str(d.get("id") or "").strip()
            name_zh = str(d.get("name_zh") or "").strip()
            labels = {x for x in (did, name_zh) if x}
            seen_count = sum(
                1 for e in entries if str(e.get("source_domain") or "").strip() in labels
            )
            if seen_count >= MAX_DOMAIN_COUNT:
                continue
            tags = {str(t) for t in (d.get("tags") or [])}
            overlap = bool(tags & targets) if targets else False
            item = dict(d)
            if overlap and seen_count == 0:
                primary.append(item)
            elif not overlap:
                if seen_count == 0:
                    far_unseen.append(item)
                else:
                    far_seen_few.append(item)
        pool = primary + far_unseen + far_seen_few
        seen_ids: set[str] = set()
        for item in pool:
            key = str(item.get("id") or item.get("name_zh") or id(item))
            if key in seen_ids:
                continue
            seen_ids.add(key)
            underexplored.append(item)
            if len(underexplored) >= count:
                break

    repeat_candidates = [
        {"source_domain": sd, "mechanism": mech, "count": n}
        for (sd, mech), n in sorted(
            pair_counter.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1])
        )
        if n >= 2
    ]

    return {
        "total_entries": len(entries),
        "by_kind": by_kind_out,
        "by_access": by_access_out,
        "reading_by_access": reading_by_access_out,
        "by_status": by_status_out,
        "domain_counts": domain_counts_top,
        "open_questions": questions,
        "underexplored_domains": underexplored,
        "repeat_candidates": repeat_candidates,
    }


def build_parser() -> argparse.ArgumentParser:
    ledger_parent = argparse.ArgumentParser(add_help=False)
    ledger_parent.add_argument(
        "--ledger",
        default=argparse.SUPPRESS,
        help="path to curiosity ledger JSON (overrides POLYMATH_LEDGER)",
    )

    parser = _ArgumentParser(
        prog="curiosity_ledger.py",
        description="Cross-session curiosity ledger and anti-repetition memory",
        parents=[ledger_parent],
    )
    sub = parser.add_subparsers(dest="command", required=True, parser_class=_ArgumentParser)

    sub.add_parser("init", parents=[ledger_parent], help="create empty ledger if absent")

    p_add = sub.add_parser("add", parents=[ledger_parent], help="append one entry")
    p_add.add_argument("--kind", required=True, choices=list(KINDS))
    p_add.add_argument("--source-domain", required=True)
    p_add.add_argument("--source-family", default="")
    p_add.add_argument("--target-context", default="")
    p_add.add_argument("--signatures", default="", help="comma-separated signature tags")
    p_add.add_argument("--title", default="")
    p_add.add_argument("--doi", default="")
    p_add.add_argument("--url", default="")
    p_add.add_argument("--access", default="abstract", choices=list(ACCESS_TYPES))
    p_add.add_argument("--mechanism", default="")
    p_add.add_argument("--disanalogy", default="")
    p_add.add_argument("--native-concept", default="")
    p_add.add_argument("--surprise", type=int, default=3)
    p_add.add_argument("--status", default=None, choices=list(STATUSES))
    p_add.add_argument("--next-question", default="")
    p_add.add_argument("--allow-repeat", action="store_true")

    p_check = sub.add_parser("check", parents=[ledger_parent], help="check for duplicates")
    p_check.add_argument("--kind", default=None, choices=list(KINDS))
    p_check.add_argument("--title", default="")
    p_check.add_argument("--doi", default="")
    p_check.add_argument("--mechanism", default="")
    p_check.add_argument("--source-domain", default="")
    p_check.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)

    p_frontier = sub.add_parser(
        "frontier", parents=[ledger_parent], help="frontier summary and unexplored domains"
    )
    p_frontier.add_argument("--atlas", default="", help="JSON file with {'domains': [...]}")
    p_frontier.add_argument("--target-signatures", default="", help="comma-separated tags")
    p_frontier.add_argument("--count", type=int, default=5)

    sub.add_parser("stats", parents=[ledger_parent], help="basic counts and recent entries")
    return parser


def _ledger_path_from_args(args: argparse.Namespace) -> Path | None:
    raw = getattr(args, "ledger", None)
    return Path(raw) if raw else None


def _emit(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _recent_summary(ledger: dict, limit: int = 5) -> list[dict]:
    entries = [e for e in (ledger.get("entries") or []) if isinstance(e, dict)]
    fields = (
        "id",
        "timestamp",
        "kind",
        "title",
        "doi",
        "source_domain",
        "access",
        "status",
        "next_question",
    )
    return [{k: e.get(k, "") for k in fields} for e in reversed(entries[-limit:])]


def _cmd_init(args: argparse.Namespace) -> int:
    path_arg = _ledger_path_from_args(args)
    target = _resolve_path(path_arg)
    if target.exists():
        ledger = load_ledger(target)
        _emit(
            {
                "initialized": False,
                "already_existed": True,
                "ledger": str(target),
                "total_entries": len(ledger["entries"]),
            }
        )
        return 0
    ledger = _empty_ledger()
    saved = save_ledger(ledger, target)
    _emit(
        {
            "initialized": True,
            "already_existed": False,
            "ledger": str(saved),
            "total_entries": 0,
        }
    )
    return 0


def _cmd_add(args: argparse.Namespace) -> int:
    path_arg = _ledger_path_from_args(args)
    target = _resolve_path(path_arg)
    ledger = load_ledger(target)
    entry_input = {
        "kind": args.kind,
        "source_domain": args.source_domain,
        "source_family": args.source_family,
        "target_context": args.target_context,
        "signatures": _split_csv(args.signatures),
        "title": args.title,
        "doi": args.doi,
        "url": args.url,
        "access": args.access,
        "mechanism": args.mechanism,
        "disanalogy": args.disanalogy,
        "native_concept": args.native_concept,
        "surprise": args.surprise,
        "next_question": args.next_question,
    }
    if args.status is not None:
        entry_input["status"] = args.status

    updated, added, duplicates = append_entry(ledger, entry_input, allow_repeat=args.allow_repeat)
    has_exact = any(d["reason"] in EXACT_REASONS for d in duplicates)
    if not added:
        _emit(
            {
                "added": False,
                "duplicate_exact": bool(has_exact),
                "duplicates": duplicates,
            }
        )
        return 0

    save_ledger(updated, target)
    _emit(
        {
            "added": True,
            "duplicate_exact": False,
            "entry": updated["entries"][-1],
            "duplicates": duplicates,
        }
    )
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    ledger = load_ledger(_ledger_path_from_args(args))
    duplicates = find_duplicates(
        ledger,
        kind=args.kind,
        doi=args.doi,
        title=args.title,
        mechanism=args.mechanism,
        source_domain=args.source_domain,
        threshold=args.threshold,
    )
    sd = (args.source_domain or "").strip()
    domain_seen_count = (
        sum(1 for e in ledger["entries"] if str(e.get("source_domain") or "") == sd)
        if sd
        else 0
    )
    _emit(
        {
            "duplicate_exact": any(d["reason"] in EXACT_REASONS for d in duplicates),
            "duplicates": duplicates,
            "domain_seen_count": domain_seen_count,
        }
    )
    return 0


def _cmd_frontier(args: argparse.Namespace) -> int:
    if args.count < 1:
        raise ValueError("--count must be >= 1")
    ledger = load_ledger(_ledger_path_from_args(args))
    atlas = None
    if args.atlas:
        atlas_path = Path(args.atlas)
        try:
            raw_atlas = atlas_path.read_text(encoding="utf-8")
            atlas_data = json.loads(raw_atlas)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid atlas JSON {atlas_path}: {exc}") from exc
        if isinstance(atlas_data, dict):
            atlas = atlas_data.get("domains")
        elif isinstance(atlas_data, list):
            atlas = atlas_data
        else:
            raise ValueError("atlas JSON must be an object with 'domains' or a list")
        if not isinstance(atlas, list):
            raise ValueError("atlas JSON must contain a 'domains' list")

    summary = frontier_summary(
        ledger,
        atlas=atlas,
        target_signatures=_split_csv(args.target_signatures),
        count=args.count,
    )
    _emit(summary)
    return 0


def _cmd_stats(args: argparse.Namespace) -> int:
    ledger = load_ledger(_ledger_path_from_args(args))
    summary = frontier_summary(ledger)
    _emit(
        {
            "ledger": str(_resolve_path(_ledger_path_from_args(args))),
            "total_entries": summary["total_entries"],
            "by_kind": summary["by_kind"],
            "by_access": summary["by_access"],
            "reading_by_access": summary["reading_by_access"],
            "by_status": summary["by_status"],
            "domain_counts": summary["domain_counts"],
            "open_questions": summary["open_questions"],
            "recent_entries": _recent_summary(ledger, 5),
        }
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    try:
        args = build_parser().parse_args(argv)
        handlers = {
            "init": _cmd_init,
            "add": _cmd_add,
            "check": _cmd_check,
            "frontier": _cmd_frontier,
            "stats": _cmd_stats,
        }
        return handlers[args.command](args)
    except _UsageError as exc:
        _emit({"ok": False, "error": str(exc)})
        return 1
    except ValueError as exc:
        _emit({"ok": False, "error": str(exc)})
        return 1
    except OSError as exc:
        _emit({"ok": False, "error": f"I/O error: {exc}"})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
