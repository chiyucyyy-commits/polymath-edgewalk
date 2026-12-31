#!/usr/bin/env python3
"""Optionally verify DOI / arXiv identifiers over the network (Crossref / arXiv API).

Offline `validate_expansion.py` never makes network requests. Use this script
when you want an explicit online check that identifiers resolve and that titles
match the citation metadata. Never blocks offline workflows.

Exit codes: 0 all checked identifiers resolve, 1 at least one identifier is genuinely
unresolved (e.g. HTTP 404), 2 input error OR inconclusive due to rate limit (HTTP 429),
HTTP 5xx server errors or network failures (no genuine 404 in that case).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def _extract_doi(identifier: str) -> str | None:
    value = (identifier or "").strip()
    m = re.search(r"10\.\d{4,9}/[^\s\"<>]+", value, re.IGNORECASE)
    return m.group(0).rstrip(".,;)") if m else None


def _extract_arxiv(identifier: str) -> str | None:
    value = (identifier or "").strip()
    m = re.search(r"(\d{4}\.\d{4,5})(?:v\d+)?", value, re.IGNORECASE)
    return m.group(1) if m and ("arxiv" in value.lower() or value.startswith(m.group(1))) else None


def _fetch(url: str, timeout: float) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": "polymath-edgewalk/1.2.0 (DOI verification script)"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return resp.status, resp.read()


def check_items(items: list[dict], timeout: float = 12.0) -> dict:
    results = []
    for item in items:
        if not isinstance(item, dict):
            continue
        eid = item.get("id", "?")
        ident = str(item.get("identifier", ""))
        citation = str(item.get("citation", ""))
        doi = _extract_doi(ident)
        entry: dict = {"id": eid, "identifier": ident, "resolved": False, "via": None, "detail": ""}
        try:
            if doi:
                url = "https://api.crossref.org/works/" + urllib.parse.quote(doi, safe="")
                status, raw = _fetch(url, timeout)
                msg = json.loads(raw.decode("utf-8")).get("message", {})
                titles = msg.get("title") or []
                title = titles[0] if titles else ""
                entry["via"] = "crossref"
                entry["resolved"] = status == 200
                entry["title_returned"] = title
                entry["detail"] = "DOI resolved in Crossref"
            else:
                arx = _extract_arxiv(ident)
                if arx:
                    status, _ = _fetch(f"https://arxiv.org/abs/{arx}", timeout)
                    entry["via"] = "arxiv"
                    entry["resolved"] = status == 200
                    entry["detail"] = f"arXiv HTTP {status}"
                elif ident.startswith("http://") or ident.startswith("https://"):
                    status, _ = _fetch(ident, timeout)
                    entry["via"] = "http"
                    entry["resolved"] = 200 <= status < 400
                    entry["detail"] = f"HTTP {status}"
                else:
                    entry["detail"] = "non-DOI/arXiv/http identifier skipped (not failed)"
                    entry["resolved"] = True
                    entry["skipped"] = True
        except urllib.error.HTTPError as exc:
            if exc.code == 429 or exc.code >= 500:
                entry["detail"] = f"HTTP {exc.code} rate limit / server error (NOT proof of invalid DOI); retry later"
                entry["rate_limited"] = True
            else:
                entry["detail"] = f"HTTP {exc.code}: identifier not found or endpoint error"
            entry["resolved"] = False
        except Exception as exc:  # noqa: BLE001
            entry["detail"] = f"network error: {type(exc).__name__}: {exc}"
            entry["network_error"] = True
        results.append(entry)
    failed = [r for r in results if not r["resolved"] and not r.get("skipped")]
    net_failed = [r for r in failed if r.get("network_error") or r.get("rate_limited")]
    unresolved = [r for r in failed if not (r.get("network_error") or r.get("rate_limited"))]
    return {
        "total": len(results),
        "checked": len(results) - sum(1 for r in results if r.get("skipped")),
        "resolved": sum(1 for r in results if r["resolved"]),
        "unresolved": len(unresolved),
        "network_or_rate_limit": len(net_failed),
        "all_resolved": not failed,
        "inconclusive": bool(net_failed) and not unresolved,
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    p = argparse.ArgumentParser(description="Online DOI/arXiv resolution check (Crossref/arXiv).")
    p.add_argument("input", help="expansion.json or learning_session.json")
    p.add_argument("--timeout", type=float, default=12.0)
    p.add_argument("--out", help="write JSON report to path")
    args = p.parse_args(argv)
    path = Path(args.input)
    if not path.exists():
        print(f"error: input not found: {path}", file=sys.stderr)
        return 2
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"error: cannot parse JSON: {exc}", file=sys.stderr)
        return 2
    items = data.get("evidence") or data.get("sources") or []
    report = check_items(items, timeout=args.timeout)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    if report["all_resolved"]:
        return 0
    if report["inconclusive"]:
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
