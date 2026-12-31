#!/usr/bin/env python3
"""Scan, check and append to cognitive-expansion learning archives.

Supported archive formats (best effort, no third-party dependencies):
  - Markdown tables with columns such as 日期 / 标题 / 核心概念 / 档位 / 延伸线
  - Bullet-list ledger entries under headings such as `## 2026-12-21 ｜ 第 1 篇`
    with fields like `- 标题：...`, `- 核心概念：...`, `- 档位：...`, `- 延伸线：...`
  - bullet lists under headings containing 下一 / 候选 / 延伸线

Subcommands:
  scan   read one or more index/ledger files and emit a JSON learning state
  check  compare a proposed title/concepts against the state and report overlaps
         (exact, substring, Latin term, and CJK bigram Jaccard fuzzy similarity)
  append append one row to the main Markdown table of an index (with --dry-run)
  review compute adaptive spaced-repetition next review schedule and difficulty
         adjustment from a learner rating (again / hard / good / easy)

Exit codes:
  0 success / no duplicate
  1 duplicate found (check only) or append failed
  2 input or usage error
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"

HEADER_DATE = ("日期", "date")
HEADER_TITLE = ("标题", "title")
HEADER_CONCEPTS = ("核心概念", "概念", "concepts", "concept")
HEADER_LEVEL = ("档位", "难度", "level")
HEADER_EXTENSION = ("延伸线", "留下的延伸线", "extension")
HEADER_PROJECT = ("项目", "project")
HEADER_FILE = ("原文件", "文章文件", "file")

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
LATIN_TERM_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9\-]{1,}\b")
PUNCT_RE = re.compile(r"[\s，。；、：:,.!?！？\"'“”‘’（）()\[\]【】《》<>/\\|_\-—–]+")
DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
BULLET_KV_RE = re.compile(r"^[-*·]\s*\*{0,2}([^：:]+?)\*{0,2}\s*[：:]\s*(.+)$")

DEFAULT_FUZZY_THRESHOLD = 0.45

RATING_CONFIG = {
    "again": {"stability_mult": 0.45, "diff_delta": 1.2, "level_delta": -1, "min_days": 1},
    "hard": {"stability_mult": 1.15, "diff_delta": 0.4, "level_delta": 0, "min_days": 2},
    "good": {"stability_mult": 2.2, "diff_delta": -0.2, "level_delta": 1, "min_days": 4},
    "easy": {"stability_mult": 3.1, "diff_delta": -0.6, "level_delta": 1, "min_days": 7},
}


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass


def _read_text(path: Path) -> str:
    with path.open("r", encoding="utf-8", newline="") as f:
        return f.read()


def _split_cells(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip() for c in line.split("|")]


def _is_separator(cells: list[str]) -> bool:
    return bool(cells) and all(re.fullmatch(r":?-{2,}:?", c.strip()) for c in cells if c.strip())


def _find_col(header: list[str], names: tuple[str, ...]) -> int | None:
    for idx, cell in enumerate(header):
        low = cell.lower()
        for name in names:
            if name.lower() in low:
                return idx
    return None


def _cell(row: list[str], idx: int | None) -> str:
    if idx is None or idx >= len(row):
        return ""
    return row[idx].strip()


def _split_concepts(text: str) -> list[str]:
    if not text:
        return []
    parts = [p.strip() for p in re.split(r"[；;]", text) if p.strip()]
    if len(parts) <= 1:
        parts = [p.strip() for p in re.split(r"[、]", text) if p.strip()]
    return parts


def _extract_terms(text: str) -> list[str]:
    terms: list[str] = []
    for match in LATIN_TERM_RE.findall(text or ""):
        if len(match) >= 2:
            terms.append(match)
    return terms


def _label_for(path: Path) -> str:
    if path.is_file():
        return path.parent.name or path.stem
    return path.name


def _resolve_index(root: Path) -> Path | None:
    if root.is_file():
        return root
    for name in ("index.md", "ledger.md", "README.md"):
        candidate = root / name
        if candidate.exists():
            return candidate
    return None


def _parse_bullet_entries(lines: list[str], source: str, label: str) -> list[dict]:
    """Parse heading + bullet-field ledger entries (e.g. `## 2026-12-21 | ...`)."""
    entries: list[dict] = []
    sections: list[tuple[str, list[str]]] = []
    current_heading = ""
    current_body: list[str] = []

    for raw in lines:
        stripped = raw.strip()
        if re.match(r"^#{2,4}\s+", stripped):
            if current_heading:
                sections.append((current_heading, current_body))
            current_heading = stripped.lstrip("#").strip()
            current_body = []
        elif current_heading:
            current_body.append(stripped)
    if current_heading:
        sections.append((current_heading, current_body))

    for heading, body in sections:
        fields: dict[str, str] = {}
        for line in body:
            m = BULLET_KV_RE.match(line)
            if not m:
                continue
            key = m.group(1).strip().lower()
            val = m.group(2).strip()
            if any(k in key for k in HEADER_TITLE):
                fields["title"] = val
            elif any(k in key for k in HEADER_CONCEPTS):
                fields["concepts"] = val
            elif any(k in key for k in HEADER_DATE):
                fields["date"] = val
            elif any(k in key for k in HEADER_LEVEL):
                fields["level"] = val
            elif any(k in key for k in HEADER_EXTENSION):
                fields["extension"] = val
            elif any(k in key for k in HEADER_PROJECT):
                fields["project"] = val
            elif any(k in key for k in HEADER_FILE):
                fields["source_file"] = val

        if not fields.get("title") and not fields.get("concepts"):
            continue
        date_match = DATE_RE.search(fields.get("date", "") or heading)
        entry_date = date_match.group(1) if date_match else ""
        title = fields.get("title", "") or heading
        concepts_raw = fields.get("concepts", "")
        concepts = _split_concepts(concepts_raw)
        entries.append(
            {
                "source": source,
                "root_label": label,
                "date": entry_date,
                "project": fields.get("project") or label,
                "title": title,
                "concepts_raw": concepts_raw,
                "concepts": concepts,
                "terms": sorted(set(_extract_terms(title + " " + concepts_raw))),
                "level": fields.get("level", ""),
                "extension": _split_concepts(fields.get("extension", "")),
                "source_file": fields.get("source_file", ""),
            }
        )
    return entries


def parse_markdown(text: str, source: str, label: str) -> dict:
    lines = text.splitlines()
    articles: list[dict] = []
    next_candidates: list[str] = []
    levels: list[str] = []

    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("|"):
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i].strip())
                i += 1
            if len(table_lines) >= 2:
                header = _split_cells(table_lines[0])
                sep = _split_cells(table_lines[1])
                if _is_separator(sep):
                    idx_date = _find_col(header, HEADER_DATE)
                    idx_title = _find_col(header, HEADER_TITLE)
                    idx_concepts = _find_col(header, HEADER_CONCEPTS)
                    idx_level = _find_col(header, HEADER_LEVEL)
                    idx_ext = _find_col(header, HEADER_EXTENSION)
                    idx_project = _find_col(header, HEADER_PROJECT)
                    idx_file = _find_col(header, HEADER_FILE)
                    if idx_title is not None or idx_concepts is not None:
                        for row_line in table_lines[2:]:
                            row = _split_cells(row_line)
                            title = _cell(row, idx_title)
                            concepts_raw = _cell(row, idx_concepts)
                            if not title and not concepts_raw:
                                continue
                            concepts = _split_concepts(concepts_raw)
                            articles.append(
                                {
                                    "source": source,
                                    "root_label": label,
                                    "date": _cell(row, idx_date),
                                    "project": _cell(row, idx_project) or label,
                                    "title": title,
                                    "concepts_raw": concepts_raw,
                                    "concepts": concepts,
                                    "terms": sorted(set(_extract_terms(title + " " + concepts_raw))),
                                    "level": _cell(row, idx_level),
                                    "extension": _split_concepts(_cell(row, idx_ext)),
                                    "source_file": _cell(row, idx_file),
                                }
                            )
            continue
        i += 1

    # Also support heading + bullet-field ledgers (e.g. ledger.md)
    seen_titles = {_normalize(a.get("title", "")) for a in articles if a.get("title")}
    for entry in _parse_bullet_entries(lines, source, label):
        norm_title = _normalize(entry.get("title", ""))
        if norm_title and norm_title in seen_titles:
            continue
        if norm_title:
            seen_titles.add(norm_title)
        articles.append(entry)

    # bullets under headings containing 下一 / 候选 / 延伸线
    current_heading = ""
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#"):
            current_heading = stripped.lstrip("#").strip()
            continue
        if stripped.startswith(("-", "*", "·")) and any(k in current_heading for k in ("下一", "候选", "延伸")):
            item = stripped.lstrip("-*·").strip()
            if item:
                next_candidates.append(item)

    # difficulty trajectory bullets
    in_levels = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#"):
            in_levels = "难度轨迹" in stripped or "难度" in stripped and "档" in stripped
            continue
        if in_levels and stripped.startswith(("-", "*")):
            item = stripped.lstrip("-*").strip()
            if item:
                levels.append(item)

    return {
        "source": source,
        "label": label,
        "articles": articles,
        "next_candidates": next_candidates,
        "levels": levels,
    }


def build_state(roots: list[Path]) -> dict:
    root_infos: list[dict] = []
    all_articles: list[dict] = []
    all_next: list[str] = []
    all_levels: list[str] = []

    for root in roots:
        index = _resolve_index(root)
        if index is None:
            root_infos.append(
                {
                    "path": str(root),
                    "label": _label_for(root),
                    "index": None,
                    "kind": "missing",
                }
            )
            continue
        text = _read_text(index)
        label = _label_for(root)
        parsed = parse_markdown(text, str(index), label)
        root_infos.append(
            {
                "path": str(root),
                "label": label,
                "index": str(index),
                "kind": "markdown_archive",
                "articles": len(parsed["articles"]),
                "next_candidates": len(parsed["next_candidates"]),
            }
        )
        all_articles.extend(parsed["articles"])
        all_next.extend(parsed["next_candidates"])
        all_levels.extend(parsed["levels"])

    # de-duplicate next candidates while preserving order
    seen_next: set[str] = set()
    unique_next: list[str] = []
    for item in all_next:
        if item not in seen_next:
            seen_next.add(item)
            unique_next.append(item)

    covered_topics = []
    covered_terms: set[str] = set()
    for article in all_articles:
        if article.get("title"):
            covered_topics.append(article["title"])
        if article.get("concepts_raw"):
            covered_topics.append(article["concepts_raw"])
        covered_terms.update(article.get("terms") or [])

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": date.today().isoformat(),
        "roots": root_infos,
        "articles": all_articles,
        "covered_topics": covered_topics,
        "covered_terms": sorted(covered_terms),
        "next_candidates": unique_next,
        "levels": all_levels,
        "stats": {
            "roots": len(root_infos),
            "articles": len(all_articles),
            "next_candidates": len(unique_next),
            "levels": len(all_levels),
        },
    }


def _normalize(text: str) -> str:
    return PUNCT_RE.sub("", (text or "").lower())


def _cjk_bigrams(text: str) -> set[str]:
    """Extract CJK character bigrams and lowercase Latin tokens for fuzzy matching."""
    chars = CJK_RE.findall(text or "")
    tokens: set[str] = set()
    for idx in range(len(chars) - 1):
        tokens.add(chars[idx] + chars[idx + 1])
    for term in LATIN_TERM_RE.findall(text or ""):
        tokens.add(term.lower())
    return tokens


def _jaccard_similarity(a: str, b: str) -> float:
    sa = _cjk_bigrams(a)
    sb = _cjk_bigrams(b)
    if len(sa) < 2 or len(sb) < 2:
        return 0.0
    union = sa | sb
    if not union:
        return 0.0
    return len(sa & sb) / len(union)


def check_duplicate(
    state: dict,
    title: str,
    concepts: list[str],
    fuzzy_threshold: float = DEFAULT_FUZZY_THRESHOLD,
) -> dict:
    matches: list[dict] = []
    candidate_texts = [("title", title)] + [("concept", c) for c in concepts if c.strip()]
    for article in state.get("articles", []):
        haystacks = [
            ("title", article.get("title", "")),
            ("concepts", article.get("concepts_raw", "")),
            ("concepts", "；".join(article.get("concepts") or [])),
        ]
        for kind, needle in candidate_texts:
            n = _normalize(needle)
            if not n:
                continue
            for field, hay in haystacks:
                h = _normalize(hay)
                if not h:
                    continue
                if n == h:
                    matches.append(
                        {
                            "type": kind,
                            "value": needle,
                            "match_field": field,
                            "matched_text": hay,
                            "article": article.get("title", ""),
                            "source": article.get("source", ""),
                            "similarity": "exact",
                            "score": 1.0,
                        }
                    )
                elif len(n) >= 4 and (n in h or h in n):
                    matches.append(
                        {
                            "type": kind,
                            "value": needle,
                            "match_field": field,
                            "matched_text": hay,
                            "article": article.get("title", ""),
                            "source": article.get("source", ""),
                            "similarity": "substring",
                            "score": round(min(len(n), len(h)) / max(len(n), len(h)), 3),
                        }
                    )
                else:
                    score = _jaccard_similarity(needle, hay)
                    if score >= fuzzy_threshold:
                        matches.append(
                            {
                                "type": kind,
                                "value": needle,
                                "match_field": field,
                                "matched_text": hay,
                                "article": article.get("title", ""),
                                "source": article.get("source", ""),
                                "similarity": "fuzzy_bigram",
                                "score": round(score, 3),
                            }
                        )
        # term-level overlap (Latin abbreviations)
        for term in _extract_terms(title + " " + " ".join(concepts)):
            if term.lower() in {t.lower() for t in article.get("terms") or []}:
                matches.append(
                    {
                        "type": "term",
                        "value": term,
                        "match_field": "terms",
                        "matched_text": term,
                        "article": article.get("title", ""),
                        "source": article.get("source", ""),
                        "similarity": "term",
                        "score": 1.0,
                    }
                )

    # de-duplicate matches
    unique: list[dict] = []
    seen: set[tuple] = set()
    for m in matches:
        key = (m["type"], m["value"], m["article"], m["similarity"])
        if key not in seen:
            seen.add(key)
            unique.append(m)

    return {
        "checked": True,
        "duplicate": bool(unique),
        "fuzzy_threshold": fuzzy_threshold,
        "matches": unique,
        "suggestion": (
            "发现重叠：换一个未覆盖的角度/概念，或在 session 中明确标为 extension/revisit_with_new_angle。"
            if unique
            else "未发现重叠；可以继续，但请记录检索范围与关键词。"
        ),
    }


def compute_review_schedule(
    *,
    rating: str,
    stability_days: float = 1.0,
    difficulty: float = 5.0,
    target_retention: float = 0.9,
    review_date: str | None = None,
) -> dict:
    """Zero-dependency adaptive spaced-repetition interval calculator.

    Uses an exponential stability-update rule bounded to [1, 180] days and
    difficulty in [1.0, 10.0], inspired by modern memory-stability schedulers
    without requiring third-party libraries.
    """
    cfg = RATING_CONFIG[rating]
    base_date = date.fromisoformat(review_date) if review_date else date.today()
    clamped_diff = max(1.0, min(10.0, float(difficulty) + cfg["diff_delta"]))
    clamped_ret = max(0.7, min(0.97, float(target_retention)))
    # Higher difficulty slows stability growth; higher target retention shortens intervals.
    diff_factor = max(0.55, 1.35 - 0.08 * clamped_diff)
    ret_factor = math.log(clamped_ret) / math.log(0.9)
    raw_stability = max(1.0, float(stability_days)) * cfg["stability_mult"] * diff_factor
    new_stability = max(float(cfg["min_days"]), min(180.0, raw_stability))
    first_interval = max(1, int(round(new_stability * ret_factor)))
    second_interval = max(first_interval + 2, int(round(first_interval * 2.4)))
    third_interval = max(second_interval + 5, int(round(second_interval * 2.5)))

    next_date = (base_date + timedelta(days=first_interval)).isoformat()
    return {
        "schema_version": SCHEMA_VERSION,
        "review_date": base_date.isoformat(),
        "rating": rating,
        "stability_days": round(new_stability, 2),
        "difficulty": round(clamped_diff, 2),
        "target_retention": round(clamped_ret, 3),
        "recommended_level_delta": cfg["level_delta"],
        "next_review_date": next_date,
        "review_schedule": [
            {"after_days": first_interval, "due_date": next_date, "stage": "recall"},
            {
                "after_days": second_interval,
                "due_date": (base_date + timedelta(days=second_interval)).isoformat(),
                "stage": "transfer",
            },
            {
                "after_days": third_interval,
                "due_date": (base_date + timedelta(days=third_interval)).isoformat(),
                "stage": "synthesis",
            },
        ],
    }


def append_row(
    index_path: Path,
    *,
    row_date: str,
    title: str,
    concepts: str,
    level: str,
    extension: str,
    project: str,
    source_file: str,
    dry_run: bool,
) -> dict:
    text = _read_text(index_path)
    lines = text.splitlines()
    newline = "\r\n" if "\r\n" in text else "\n"

    header_idx = None
    header: list[str] = []
    for i, line in enumerate(lines):
        if line.strip().startswith("|"):
            cells = _split_cells(line)
            if _find_col(cells, HEADER_TITLE) is not None and _find_col(cells, HEADER_DATE) is not None:
                header_idx = i
                header = cells
                break
    if header_idx is None:
        return {"ok": False, "error": "no Markdown table with 日期/标题 columns found"}

    # find the last row of this table
    last_row_idx = header_idx + 1
    while last_row_idx < len(lines) and lines[last_row_idx].strip().startswith("|"):
        last_row_idx += 1
    last_row_idx -= 1

    values: list[str] = []
    for cell in header:
        low = cell.lower()
        if any(n in low for n in HEADER_DATE):
            values.append(row_date)
        elif any(n in low for n in HEADER_TITLE):
            values.append(title)
        elif any(n in low for n in HEADER_CONCEPTS):
            values.append(concepts)
        elif any(n in low for n in HEADER_LEVEL):
            values.append(level)
        elif any(n in low for n in HEADER_EXTENSION):
            values.append(extension)
        elif any(n in low for n in HEADER_PROJECT):
            values.append(project)
        elif any(n in low for n in HEADER_FILE):
            values.append(source_file)
        else:
            values.append("—")
    new_row = "| " + " | ".join(v.replace("|", "\\|").replace("\n", " ") for v in values) + " |"

    result = {
        "ok": True,
        "index": str(index_path),
        "insert_after_line": last_row_idx + 1,
        "row": new_row,
        "dry_run": dry_run,
    }
    if dry_run:
        return result

    lines.insert(last_row_idx + 1, new_row)
    with index_path.open("w", encoding="utf-8", newline="") as f:
        f.write(newline.join(lines) + (newline if text.endswith(("\n", "\r")) else ""))
    return result


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Scan, check and append cognitive-expansion learning archives.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python -X utf8 scripts/learning_ledger.py scan --root docs/每日认知拓展 --out learning_state.json\n"
            "  python -X utf8 scripts/learning_ledger.py check --state learning_state.json --title \"...\" --concepts \"...\" --out dedup.json\n"
            "  python -X utf8 scripts/learning_ledger.py append --index docs/每日认知拓展/index.md --date 2026-12-24 --title \"...\" --concepts \"...\" --level 6 --extension \"...\" --dry-run\n"
        ),
    )
    sub = p.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="scan archive index/ledger files into a JSON state")
    scan.add_argument("--root", action="append", required=True, help="archive directory or index/ledger Markdown file (repeatable)")
    scan.add_argument("--out", help="write the state JSON to this path")
    scan.add_argument("--quiet", action="store_true", help="do not print the JSON state")

    check = sub.add_parser("check", help="check a proposed title/concepts for overlap with the archive")
    check.add_argument("--state", required=True, help="path to the state JSON produced by scan")
    check.add_argument("--title", default="", help="proposed article title")
    check.add_argument("--concepts", default="", help="semicolon/comma-separated proposed concepts")
    check.add_argument(
        "--threshold",
        type=float,
        default=DEFAULT_FUZZY_THRESHOLD,
        help=f"CJK bigram Jaccard threshold in (0, 1] (default: {DEFAULT_FUZZY_THRESHOLD})",
    )
    check.add_argument("--out", help="write the dedup JSON to this path")
    check.add_argument("--allow-duplicate", action="store_true", help="return 0 even if a duplicate is found")
    check.add_argument("--quiet", action="store_true", help="do not print the dedup JSON")

    append = sub.add_parser("append", help="append one row to the main Markdown table of an index")
    append.add_argument("--index", required=True, help="path to the index Markdown file")
    append.add_argument("--date", default=date.today().isoformat())
    append.add_argument("--title", required=True)
    append.add_argument("--concepts", required=True)
    append.add_argument("--level", default="")
    append.add_argument("--extension", default="")
    append.add_argument("--project", default="")
    append.add_argument("--source-file", default="")
    append.add_argument("--dry-run", action="store_true", help="show the row without writing the file")

    review = sub.add_parser("review", help="compute adaptive spaced-repetition review schedule")
    review.add_argument("--rating", choices=sorted(RATING_CONFIG), required=True, help="learner recall rating")
    review.add_argument("--stability", type=float, default=1.0, help="current memory stability in days (default: 1.0)")
    review.add_argument("--difficulty", type=float, default=5.0, help="item difficulty in [1, 10] (default: 5.0)")
    review.add_argument("--retention", type=float, default=0.9, help="target retention in [0.7, 0.97] (default: 0.9)")
    review.add_argument("--date", default="", help="review date YYYY-MM-DD (default: today)")
    review.add_argument("--out", help="write the review schedule JSON to this path")
    review.add_argument("--quiet", action="store_true", help="do not print the JSON")

    return p


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    args = build_parser().parse_args(argv)

    if args.command == "scan":
        roots = [Path(r) for r in args.root]
        state = build_state(roots)
        payload = json.dumps(state, ensure_ascii=False, indent=2)
        if args.out:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(payload + "\n", encoding="utf-8")
        if not args.quiet:
            print(payload)
        return 0

    if args.command == "check":
        state_path = Path(args.state)
        if not state_path.exists():
            print(f"error: state not found: {state_path}", file=sys.stderr)
            return 2
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            print(f"error: cannot parse state JSON: {exc}", file=sys.stderr)
            return 2
        concepts = [c.strip() for c in re.split(r"[；;,，]", args.concepts) if c.strip()]
        result = check_duplicate(state, args.title, concepts, fuzzy_threshold=args.threshold)
        payload = json.dumps(result, ensure_ascii=False, indent=2)
        if args.out:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(payload + "\n", encoding="utf-8")
        if not args.quiet:
            print(payload)
        if result["duplicate"] and not args.allow_duplicate:
            return 1
        return 0

    if args.command == "append":
        index_path = Path(args.index)
        if not index_path.exists():
            print(f"error: index not found: {index_path}", file=sys.stderr)
            return 2
        try:
            result = append_row(
                index_path,
                row_date=args.date,
                title=args.title,
                concepts=args.concepts,
                level=args.level,
                extension=args.extension,
                project=args.project,
                source_file=args.source_file,
                dry_run=args.dry_run,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok") else 1

    if args.command == "review":
        try:
            result = compute_review_schedule(
                rating=args.rating,
                stability_days=args.stability,
                difficulty=args.difficulty,
                target_retention=args.retention,
                review_date=args.date or None,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"error: {exc}", file=sys.stderr)
            return 2
        payload = json.dumps(result, ensure_ascii=False, indent=2)
        if args.out:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(payload + "\n", encoding="utf-8")
        if not args.quiet:
            print(payload)
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
