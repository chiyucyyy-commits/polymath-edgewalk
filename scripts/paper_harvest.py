#!/usr/bin/env python3
"""Search papers, retrieve open full text or abstracts, and label reading levels honestly.

Sources: openalex, europepmc, crossref, arxiv. Standard library only.
Search exits 0 on success, 1 on invalid arguments, 2 on network/rate-limit failures.
Fulltext exits 0 on success, 1 on validation/no-text failures, 2 on network/rate-limit failures.
"""

from __future__ import annotations

import argparse
import html
from html.parser import HTMLParser
import json
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

SOURCES = ("openalex", "europepmc", "crossref", "arxiv")
USER_AGENT = "polymath-edgewalk/2.0 (+https://example.org/polymath-edgewalk)"
DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"<>]+", re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")
ARXIV_ID_RE = re.compile(r"(\d{4}\.\d{4,5})(?:v\d+)?", re.IGNORECASE)


class _ParserError(Exception):
    pass


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise _ParserError(message)


def _localname(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _collapse_ws(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _first_text(value: object) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str) and item.strip():
                return item.strip()
    return ""


def normalize_doi(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    match = DOI_RE.search(text)
    if match:
        text = match.group(0)
    else:
        text = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)", "", text, flags=re.IGNORECASE)
    return text.rstrip(".,;").lower()


def normalize_arxiv_id(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    text = re.sub(r"^(?:https?://arxiv\.org/(?:abs|pdf)/|arxiv:)", "", text, flags=re.IGNORECASE)
    match = ARXIV_ID_RE.search(text)
    if match:
        return match.group(1)
    return re.sub(r"v\d+$", "", text.strip("/").rsplit("/", 1)[-1])


def normalize_pmcid(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    match = re.search(r"PMC\d+", text, re.IGNORECASE)
    if match:
        return match.group(0).upper()
    if text.isdigit():
        return "PMC" + text
    return ""


def normalize_pmid(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    match = re.search(r"(\d{4,10})(?:/)?(?:[?#].*)?$", text)
    return match.group(1) if match else ""


def openalex_abstract(inv_index: dict | None) -> str:
    if not isinstance(inv_index, dict) or not inv_index:
        return ""
    positions: dict[int, str] = {}
    for word, idxs in inv_index.items():
        if not isinstance(word, str) or not isinstance(idxs, list):
            continue
        for idx in idxs:
            if isinstance(idx, int) and idx >= 0:
                positions[idx] = word
    if not positions:
        return ""
    return " ".join(positions[pos] for pos in sorted(positions))


def clean_jats(text: str | None) -> str:
    if not text or not isinstance(text, str):
        return ""
    spaced = re.sub(r"</(?:jats:)?(?:p|sec|title|disp-quote)>\s*<(?:jats:)?(?:p|sec)", " </p><", text, flags=re.IGNORECASE)
    stripped = TAG_RE.sub(" ", spaced)
    return _collapse_ws(html.unescape(stripped))


def _year_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 1000 <= value <= 3000 else None
    if isinstance(value, str):
        m = re.match(r"\s*(\d{4})", value)
        if m:
            y = int(m.group(1))
            return y if 1000 <= y <= 3000 else None
    return None


def _date_parts_iso(obj: dict) -> tuple[int | None, str]:
    for key in ("published-print", "published-online", "issued", "published", "created"):
        val = obj.get(key)
        if isinstance(val, dict) and isinstance(val.get("date-parts"), list) and val["date-parts"]:
            parts = val["date-parts"][0]
            if isinstance(parts, list) and parts:
                year = _year_int(parts[0])
                if year:
                    month = parts[1] if len(parts) > 1 and isinstance(parts[1], int) else 1
                    day = parts[2] if len(parts) > 2 and isinstance(parts[2], int) else 1
                    month = min(max(month, 1), 12)
                    day = min(max(day, 1), 31)
                    return year, f"{year:04d}-{month:02d}-{day:02d}"
    return None, ""


def _authors_from_list(raw_list: object) -> list[str]:
    if not isinstance(raw_list, list):
        return []
    names: list[str] = []
    for item in raw_list:
        if isinstance(item, str):
            name = item.strip()
        elif isinstance(item, dict):
            if isinstance(item.get("author"), dict) and isinstance(item["author"].get("display_name"), str):
                name = item["author"]["display_name"].strip()
            elif isinstance(item.get("display_name"), str):
                name = item["display_name"].strip()
            elif isinstance(item.get("fullName"), str):
                name = item["fullName"].strip()
            elif isinstance(item.get("name"), str):
                name = item["name"].strip()
            else:
                given = str(item.get("given") or "").strip()
                family = str(item.get("family") or "").strip()
                name = f"{given} {family}".strip()
        else:
            name = ""
        if name:
            names.append(name)
        if len(names) >= 6:
            break
    return names


def _venue_from(raw: dict) -> str:
    venue = _first_text(raw.get("venue")) or _first_text(raw.get("container-title"))
    if venue:
        return venue
    primary = raw.get("primary_location")
    if isinstance(primary, dict) and isinstance(primary.get("source"), dict):
        v = _first_text(primary["source"].get("display_name"))
        if v:
            return v
    host = raw.get("host_venue")
    if isinstance(host, dict):
        v = _first_text(host.get("display_name"))
        if v:
            return v
    jinfo = raw.get("journalInfo")
    if isinstance(jinfo, dict) and isinstance(jinfo.get("journal"), dict):
        v = _first_text(jinfo["journal"].get("title"))
        if v:
            return v
    return ""


def normalize_record(raw: dict, source: str) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    src = source or str(raw.get("source") or "")

    title = _first_text(raw.get("display_name")) or _first_text(raw.get("title")) or _first_text(raw.get("name"))

    authors: list[str] = []
    if isinstance(raw.get("authorships"), list):
        authors = _authors_from_list(raw["authorships"])
    if not authors and isinstance(raw.get("author"), list):
        authors = _authors_from_list(raw["author"])
    if not authors and isinstance(raw.get("authorList"), dict):
        authors = _authors_from_list(raw["authorList"].get("author"))
    if not authors:
        authors = _authors_from_list(raw.get("authors"))
    if not authors and isinstance(raw.get("authorString"), str):
        parts = [p.strip() for p in re.split(r"[,;]", raw["authorString"]) if p.strip()]
        authors = parts[:6]

    year = _year_int(raw.get("year")) or _year_int(raw.get("publication_year")) or _year_int(raw.get("pubYear"))
    published = ""
    for key in ("publication_date", "firstPublicationDate", "firstIndexDate"):
        val = raw.get(key)
        if isinstance(val, str) and re.match(r"^\d{4}-\d{2}-\d{2}", val):
            published = val[:10]
            year = year or _year_int(val)
            break
    if not published and isinstance(raw.get("published"), str):
        val = raw["published"].strip()
        if re.match(r"^\d{4}-\d{2}-\d{2}", val):
            published = val[:10]
            year = year or _year_int(val)
    if year is None or not published:
        dp_year, dp_iso = _date_parts_iso(raw)
        year = year or dp_year
        published = published or dp_iso

    doi = normalize_doi(raw.get("doi") or raw.get("DOI"))
    ids = raw.get("ids") if isinstance(raw.get("ids"), dict) else {}
    if not doi and ids.get("doi"):
        doi = normalize_doi(ids["doi"])

    arxiv_id = normalize_arxiv_id(raw.get("arxiv_id"))
    if not arxiv_id and isinstance(raw.get("id"), str) and "arxiv.org" in raw["id"]:
        arxiv_id = normalize_arxiv_id(raw["id"])

    pmcid = normalize_pmcid(raw.get("pmcid"))
    if not pmcid:
        pmcid = normalize_pmcid(ids.get("pmcid"))
    pmid = normalize_pmid(raw.get("pmid"))
    if not pmid:
        pmid = normalize_pmid(ids.get("pmid"))

    abstract = ""
    raw_abs = raw.get("abstract")
    if isinstance(raw_abs, str) and raw_abs.strip():
        abstract = clean_jats(raw_abs) if "<" in raw_abs else _collapse_ws(raw_abs)
    if not abstract:
        abstract = clean_jats(raw.get("abstractText")) if isinstance(raw.get("abstractText"), str) else ""
    if not abstract and isinstance(raw.get("summary"), str):
        abstract = _collapse_ws(raw["summary"])
    if not abstract and raw.get("abstract_inverted_index"):
        abstract = openalex_abstract(raw.get("abstract_inverted_index"))

    is_oa = raw.get("is_oa")
    if not isinstance(is_oa, bool):
        oa_flag = raw.get("isOpenAccess")
        if isinstance(oa_flag, bool):
            is_oa = oa_flag
        elif isinstance(oa_flag, str):
            is_oa = oa_flag.strip().upper() in ("Y", "YES", "TRUE", "1")
        else:
            oa_info = raw.get("open_access")
            if isinstance(oa_info, dict) and isinstance(oa_info.get("is_oa"), bool):
                is_oa = oa_info["is_oa"]
            elif isinstance(raw.get("open_access"), bool):
                is_oa = raw["open_access"]
            else:
                is_oa = src == "arxiv"

    oa_url = _first_text(raw.get("oa_url"))
    if not oa_url and isinstance(raw.get("best_oa_location"), dict):
        oa_url = _first_text(raw["best_oa_location"].get("pdf_url")) or _first_text(raw["best_oa_location"].get("landing_page_url"))
    if not oa_url and isinstance(raw.get("open_access"), dict):
        oa_url = _first_text(raw["open_access"].get("oa_url"))
    ft_list = raw.get("fullTextUrlList")
    if not oa_url and isinstance(ft_list, dict) and isinstance(ft_list.get("fullTextUrl"), list):
        urls = [u for u in ft_list["fullTextUrl"] if isinstance(u, dict) and isinstance(u.get("url"), str)]
        pdfs = [u["url"] for u in urls if str(u.get("documentStyle", "")).lower() == "pdf"]
        htmls = [u["url"] for u in urls if str(u.get("documentStyle", "")).lower() in ("html", "full text")]
        if pdfs:
            oa_url = pdfs[0]
        elif htmls:
            oa_url = htmls[0]
        elif urls:
            oa_url = urls[0]["url"]
    links = raw.get("link")
    if not oa_url and isinstance(links, list):
        for link in links:
            if isinstance(link, dict) and isinstance(link.get("URL"), str) and "pdf" in str(link.get("content-type", "")).lower():
                oa_url = link["URL"]
                if not isinstance(raw.get("is_oa"), bool) and not isinstance(raw.get("isOpenAccess"), str):
                    is_oa = True
                break
    if is_oa and not oa_url and arxiv_id:
        oa_url = f"https://arxiv.org/pdf/{arxiv_id}"

    url = _first_text(raw.get("url"))
    if not url and isinstance(raw.get("id"), str) and raw["id"].startswith("http") and "arxiv.org" in raw["id"]:
        url = raw["id"]
    if not url and isinstance(raw.get("primary_location"), dict):
        url = _first_text(raw["primary_location"].get("landing_page_url"))
    if not url and doi:
        url = f"https://doi.org/{doi}"
    if not url and isinstance(raw.get("id"), str):
        url = raw["id"]
    if not url and pmcid:
        url = f"https://europepmc.org/articles/{pmcid}"

    return {
        "source": src,
        "title": title,
        "authors": authors[:6],
        "year": year,
        "venue": _venue_from(raw),
        "doi": doi,
        "arxiv_id": arxiv_id,
        "pmcid": pmcid,
        "pmid": pmid,
        "url": url,
        "oa_url": oa_url,
        "is_oa": bool(is_oa),
        "abstract": abstract,
        "published": published,
    }


def parse_openalex(payload: dict) -> list[dict]:
    if not isinstance(payload, dict):
        return []
    results = payload.get("results")
    if isinstance(results, list):
        return [normalize_record(item, "openalex") for item in results if isinstance(item, dict)]
    if "display_name" in payload or "abstract_inverted_index" in payload:
        return [normalize_record(payload, "openalex")]
    return []


def parse_europepmc_search(payload: dict) -> list[dict]:
    if not isinstance(payload, dict):
        return []
    rlist = payload.get("resultList")
    results = rlist.get("result") if isinstance(rlist, dict) else None
    if not isinstance(results, list):
        return []
    return [normalize_record(item, "europepmc") for item in results if isinstance(item, dict)]


def parse_crossref(payload: dict) -> list[dict]:
    if not isinstance(payload, dict):
        return []
    msg = payload.get("message")
    items = msg.get("items") if isinstance(msg, dict) else payload.get("items")
    if not isinstance(items, list):
        return []
    return [normalize_record(item, "crossref") for item in items if isinstance(item, dict)]


def parse_arxiv(xml_text: str | bytes) -> list[dict]:
    if isinstance(xml_text, bytes):
        xml_text = xml_text.decode("utf-8", errors="replace")
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    records: list[dict] = []
    for entry in root.iter():
        if _localname(entry.tag) != "entry":
            continue
        title = ""
        summary = ""
        published = ""
        entry_id = ""
        doi = ""
        journal_ref = ""
        authors: list[str] = []
        pdf_url = ""
        alt_url = ""
        for child in list(entry):
            tag = _localname(child.tag)
            text = _collapse_ws("".join(child.itertext()))
            if tag == "title":
                title = text
            elif tag == "summary":
                summary = text
            elif tag == "published":
                published = text[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", text) else ""
            elif tag == "id":
                entry_id = (child.text or "").strip()
            elif tag == "doi":
                doi = normalize_doi(text)
            elif tag == "journal_ref":
                journal_ref = text
            elif tag == "author":
                for sub in child.iter():
                    if _localname(sub.tag) == "name" and (sub.text or "").strip() and len(authors) < 6:
                        authors.append(sub.text.strip())
                        break
            elif tag == "link":
                href = child.attrib.get("href", "")
                if child.attrib.get("title") == "pdf" or "pdf" in child.attrib.get("type", ""):
                    pdf_url = href
                elif child.attrib.get("rel", "alternate") == "alternate" and not alt_url:
                    alt_url = href

        arxiv_id = normalize_arxiv_id(entry_id)
        oa_url = pdf_url or (f"https://arxiv.org/pdf/{arxiv_id}" if arxiv_id else "")
        year = _year_int(published)
        records.append(
            {
                "source": "arxiv",
                "title": title,
                "authors": authors[:6],
                "year": year,
                "venue": journal_ref,
                "doi": doi,
                "arxiv_id": arxiv_id,
                "pmcid": "",
                "pmid": "",
                "url": alt_url or entry_id or (f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else ""),
                "oa_url": oa_url,
                "is_oa": True,
                "abstract": summary,
                "published": published,
            }
        )
    return records


def _node_text(elem: ET.Element) -> str:
    return _collapse_ws("".join(elem.itertext()))


def _xml_has_tag(xml_text: str | bytes, tag_name: str) -> bool:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return False
    return any(_localname(el.tag) == tag_name for el in root.iter())


def xml_to_readable(xml_text: str | bytes) -> str:
    if isinstance(xml_text, bytes):
        xml_text = xml_text.decode("utf-8", errors="replace")
    if not xml_text or not xml_text.strip():
        return ""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return clean_jats(xml_text)

    blocks: list[str] = []
    skip_tags = {"ref-list", "refs", "references", "table-wrap"}

    def collect_paragraphs(elem: ET.Element) -> None:
        for child in list(elem):
            tag = _localname(child.tag)
            if tag in skip_tags or tag == "sec":
                continue
            if tag == "p":
                txt = _node_text(child)
                if txt:
                    blocks.append(txt)
            else:
                collect_paragraphs(child)

    def walk_section(sec: ET.Element) -> None:
        for child in list(sec):
            if _localname(child.tag) == "title":
                txt = _node_text(child)
                if txt:
                    blocks.append(txt)
                break
        for child in list(sec):
            tag = _localname(child.tag)
            if tag == "title" or tag in skip_tags:
                continue
            if tag == "p":
                txt = _node_text(child)
                if txt:
                    blocks.append(txt)
            elif tag == "sec":
                walk_section(child)
            else:
                collect_paragraphs(child)

    body = None
    for el in root.iter():
        if _localname(el.tag) == "body":
            body = el
            break

    if body is not None:
        article_title = ""
        for el in root.iter():
            if _localname(el.tag) == "article-title":
                article_title = _node_text(el)
                break
        if article_title:
            blocks.append(article_title)
        walk_section(body)
        if blocks:
            return "\n\n".join(blocks)

    abstracts: list[str] = []
    for el in root.iter():
        tag = _localname(el.tag)
        if tag in ("abstract", "summary"):
            txt = _node_text(el)
            if txt:
                abstracts.append(txt)
        elif tag == "p" and not abstracts:
            txt = _node_text(el)
            if txt:
                abstracts.append(txt)
    if abstracts:
        return "\n\n".join(abstracts)
    return _collapse_ws("".join(root.itertext()))


class _ReadableHTMLParser(HTMLParser):
    SKIP_TAGS = {"script", "style", "noscript", "nav", "header", "footer", "aside", "svg", "form", "button", "iframe"}
    BLOCK_TAGS = {"p", "h1", "h2", "h3", "h4"}

    def __init__(self, scope: str) -> None:
        super().__init__(convert_charrefs=True)
        self.scope = scope
        self.skip_depth = 0
        self.scope_depth = 0
        self.in_scope = scope == "body"
        self.active_tag: str | None = None
        self.buf: list[str] = []
        self.blocks: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        tag = tag.lower()
        if tag in self.SKIP_TAGS:
            self.skip_depth += 1
            return
        if self.scope in ("article", "main") and tag == self.scope:
            self.scope_depth += 1
            self.in_scope = True
        if self.skip_depth or not self.in_scope:
            return
        if tag in self.BLOCK_TAGS and self.active_tag is None:
            self.active_tag = tag
            self.buf = []
        elif tag == "br" and self.active_tag is not None:
            self.buf.append(" ")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self.SKIP_TAGS:
            if self.skip_depth > 0:
                self.skip_depth -= 1
            return
        if self.active_tag == tag:
            text = _collapse_ws("".join(self.buf))
            if text and (tag.startswith("h") or len(text) >= 20):
                self.blocks.append((self.active_tag, text))
            self.active_tag = None
            self.buf = []
        if self.scope in ("article", "main") and tag == self.scope and self.scope_depth > 0:
            self.scope_depth -= 1
            if self.scope_depth == 0:
                self.in_scope = False

    def handle_data(self, data: str) -> None:
        if self.skip_depth or not self.in_scope or self.active_tag is None:
            return
        self.buf.append(data)


def html_to_readable(html_text: str) -> str:
    low = html_text[:200000].lower()
    scope = "article" if re.search(r"<article", low) else ("main" if re.search(r"<main", low) else "body")
    parser = _ReadableHTMLParser(scope)
    parser.feed(html_text)
    parser.close()
    blocks = parser.blocks
    if scope == "body" and len(blocks) < 2:
        alt = _ReadableHTMLParser("article")
        alt.feed(html_text)
        alt.close()
        if len(alt.blocks) > len(blocks):
            blocks = alt.blocks
    return "\n\n".join(txt for _, txt in blocks).strip()


def _http_get(url: str, timeout: float) -> tuple[int, bytes]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json, application/xml, text/xml, text/html, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        status = getattr(resp, "status", None)
        if not isinstance(status, int):
            getcode = getattr(resp, "getcode", None)
            status = getcode() if callable(getcode) and isinstance(getcode(), int) else 200
        data = resp.read()
    if isinstance(data, str):
        data = data.encode("utf-8")
    return status, data


def _build_search_url(source: str, query: str, limit: int, from_year: int | None, to_year: int | None, sort: str) -> str:
    fetch_n = min(200, max(limit, limit * 2))
    if source == "openalex":
        params: list[tuple[str, str]] = [("search", query), ("per-page", str(fetch_n))]
        filters = []
        if from_year is not None:
            filters.append(f"from_publication_date:{from_year}-01-01")
        if to_year is not None:
            filters.append(f"to_publication_date:{to_year}-12-31")
        if filters:
            params.append(("filter", ",".join(filters)))
        if sort == "date":
            params.append(("sort", "publication_date:desc"))
        return "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    if source == "europepmc":
        q = query
        if (from_year is not None or to_year is not None) and "FIRST_PDATE" not in query.upper():
            lo = f"{from_year}-01-01" if from_year is not None else "1800-01-01"
            hi = f"{to_year}-12-31" if to_year is not None else "2100-12-31"
            q = f"{q} AND FIRST_PDATE:[{lo} TO {hi}]"
        params = [("query", q), ("format", "json"), ("pageSize", str(min(1000, fetch_n)))]
        if sort == "date":
            params.append(("sort", "P_PDATE_D desc"))
        return "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(params)
    if source == "crossref":
        params = [("query", query), ("rows", str(fetch_n))]
        filters = []
        if from_year is not None:
            filters.append(f"from-pub-date:{from_year}-01-01")
        if to_year is not None:
            filters.append(f"until-pub-date:{to_year}-12-31")
        if filters:
            params.append(("filter", ",".join(filters)))
        if sort == "date":
            params.append(("sort", "published"))
            params.append(("order", "desc"))
        return "https://api.crossref.org/works?" + urllib.parse.urlencode(params)
    params = [
        ("search_query", f"all:{query}"),
        ("start", "0"),
        ("max_results", str(fetch_n)),
        ("sortBy", "submittedDate" if sort == "date" else "relevance"),
        ("sortOrder", "descending"),
    ]
    return "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(params)


def _parse_source_payload(source: str, data: bytes):
    text = data.decode("utf-8", errors="replace")
    if source == "arxiv":
        return parse_arxiv(text)
    payload = json.loads(text)
    if source == "openalex":
        return parse_openalex(payload)
    if source == "europepmc":
        return parse_europepmc_search(payload)
    return parse_crossref(payload)


def _load_ledger_dois(ledger_path: str | None) -> set[str]:
    if not ledger_path:
        return set()
    p = Path(ledger_path)
    if not p.exists() or not p.is_file():
        return set()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return set()
    dois: set[str] = set()
    for entry in entries:
        if isinstance(entry, dict):
            d = normalize_doi(entry.get("doi"))
            if d:
                dois.add(d)
    return dois


def _records_from_input_json(payload: object, default_source: str) -> list[dict]:
    if isinstance(payload, str) and payload.lstrip().startswith("<"):
        return parse_arxiv(payload)
    if isinstance(payload, list):
        out = []
        for item in payload:
            if isinstance(item, dict):
                src = item.get("source") if item.get("source") in SOURCES else default_source
                out.append(normalize_record(item, src))
        return out
    if isinstance(payload, dict):
        if isinstance(payload.get("results"), list):
            return parse_openalex(payload)
        if isinstance(payload.get("resultList"), dict):
            return parse_europepmc_search(payload)
        if isinstance(payload.get("message"), dict):
            return parse_crossref(payload)
        if isinstance(payload.get("items"), list):
            items = [x for x in payload["items"] if isinstance(x, dict)]
            looks_crossref = bool(items) and all("DOI" in x or "container-title" in x for x in items) and all("source" not in x for x in items)
            if looks_crossref:
                return parse_crossref({"message": {"items": items}})
            return [normalize_record(item, item.get("source") if item.get("source") in SOURCES else default_source) for item in items]
        return [normalize_record(payload, default_source)]
    return []


def _filter_records(records: list[dict], from_year: int | None, to_year: int | None, exclude_seen: bool, seen_dois: set[str], limit: int) -> list[dict]:
    filtered = []
    for rec in records:
        r = dict(rec)
        doi = r.get("doi") or ""
        r["already_in_ledger"] = bool(doi and doi in seen_dois)
        if r.get("pmcid"):
            r["access_hint"] = "pmcid_fulltext_available"
        elif r.get("abstract"):
            r["access_hint"] = "abstract_in_result"
        elif r.get("oa_url"):
            r["access_hint"] = "oa_url_unverified"
        else:
            r["access_hint"] = "metadata_only"
        y = r.get("year")
        if from_year is not None and (y is None or y < from_year):
            continue
        if to_year is not None and (y is None or y > to_year):
            continue
        if exclude_seen and r["already_in_ledger"]:
            continue
        filtered.append(r)
        if len(filtered) >= limit:
            break
    return filtered


def _search_note(source: str, offline: bool) -> str:
    if source == "europepmc":
        base = "EuropePMC search results often omit abstracts; use `fulltext --pmcid <PMCID>` (or `--doi`) to retrieve open full text and verify reading level."
    elif source == "arxiv":
        base = "arXiv records provide abstracts and open PDF links; use fulltext with DOI/PMCID or the PDF to read beyond metadata."
    else:
        base = "is_oa/oa_url mark open-access candidates; presence of an abstract does not mean full text was read (use fulltext to fetch)."
    return ("Offline --input-json input normalized. " if offline else "") + base


def _build_parser() -> argparse.ArgumentParser:
    parser = _ArgumentParser(prog="paper_harvest.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", parser_class=_ArgumentParser)

    s = sub.add_parser("search", help="Search papers from a supported source.")
    s.add_argument("--query", required=True)
    s.add_argument("--source", choices=list(SOURCES), default="openalex")
    s.add_argument("--limit", type=int, default=8)
    s.add_argument("--from-year", type=int, default=None)
    s.add_argument("--to-year", type=int, default=None)
    s.add_argument("--sort", choices=("relevance", "date"), default="relevance")
    s.add_argument("--ledger", default=None)
    s.add_argument("--exclude-seen", action="store_true")
    s.add_argument("--timeout", type=int, default=20)
    s.add_argument("--input-json", default=None)

    f = sub.add_parser("fulltext", help="Fetch full text XML or abstract and save readable text.")
    f.add_argument("--pmcid", default=None)
    f.add_argument("--doi", default=None)
    f.add_argument("--out", required=True)
    f.add_argument("--force", action="store_true")
    f.add_argument("--timeout", type=int, default=30)
    f.add_argument("--input-xml", default=None)
    f.add_argument("--url", default=None, help="Fetch an open-access HTML page directly (for non-PMC OA or XML HTTP 500 fallback)")
    f.add_argument("--access", choices=["full_text", "excerpt"], default="excerpt", help="Read-level label for HTML extraction (default excerpt; pass full_text only after verifying full article coverage)")
    f.add_argument("--ledger", default=None)
    return parser


def _run_search(args: argparse.Namespace) -> int:
    query = (args.query or "").strip()
    if not query:
        print("search --query must be non-empty", file=sys.stderr)
        return 1
    if args.limit < 1 or args.limit > 50:
        print("search --limit must be between 1 and 50", file=sys.stderr)
        return 1
    if args.from_year is not None and args.to_year is not None and args.from_year > args.to_year:
        print("search --from-year cannot be greater than --to-year", file=sys.stderr)
        return 1
    if args.timeout <= 0:
        print("search --timeout must be positive", file=sys.stderr)
        return 1

    seen_dois = _load_ledger_dois(args.ledger)
    offline = bool(args.input_json)

    try:
        if offline:
            in_path = Path(args.input_json)
            raw_text = in_path.read_text(encoding="utf-8")
            if raw_text.lstrip().startswith("<"):
                records = parse_arxiv(raw_text)
            else:
                records = _records_from_input_json(json.loads(raw_text), args.source)
        else:
            url = _build_search_url(args.source, query, args.limit, args.from_year, args.to_year, args.sort)
            _status, data = _http_get(url, args.timeout)
            records = _parse_source_payload(args.source, data)
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            print(f"HTTP 429 rate limit / 限流 from {args.source}; retry later or use --input-json offline input.", file=sys.stderr)
        else:
            print(f"HTTP {exc.code} error from {args.source} search: {exc.reason}", file=sys.stderr)
        return 2
    except (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError, OSError) as exc:
        if isinstance(exc, FileNotFoundError) and offline:
            print(f"--input-json file not found: {args.input_json}", file=sys.stderr)
            return 1
        print(f"Network/IO error during {args.source} search: {exc}", file=sys.stderr)
        return 2
    except (ValueError, ET.ParseError) as exc:
        print(f"Failed to decode search input/results: {exc}", file=sys.stderr)
        return 1 if offline else 2

    items = _filter_records(records, args.from_year, args.to_year, args.exclude_seen and bool(args.ledger), seen_dois, args.limit)
    result = {
        "source": args.source,
        "query": query,
        "count": len(items),
        "items": items,
        "note": _search_note(args.source, offline),
    }
    _emit_json(result)
    return 0


def _emit_json(obj: dict) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (ValueError, OSError):
            pass
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")


def _write_text_out(out_path: Path, text: str) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8")


def _xml_ids(xml_text: str) -> tuple[str, str]:
    pmcid = ""
    doi = ""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return pmcid, doi
    for el in root.iter():
        if _localname(el.tag) == "article-id":
            kind = (el.attrib.get("pub-id-type") or "").lower()
            val = (el.text or "").strip()
            if kind == "pmcid" and not pmcid:
                pmcid = normalize_pmcid(val)
            elif kind == "doi" and not doi:
                doi = normalize_doi(val)
    return pmcid, doi


def _fulltext_offline(args: argparse.Namespace, out_path: Path, pmcid: str, doi: str) -> int:
    in_path = Path(args.input_xml)
    if not in_path.exists() or not in_path.is_file():
        print(f"--input-xml file not found: {args.input_xml}", file=sys.stderr)
        return 1
    try:
        raw_text = in_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"Failed to read --input-xml: {exc}", file=sys.stderr)
        return 1

    if in_path.suffix.lower() == ".json":
        try:
            work = json.loads(raw_text)
        except ValueError as exc:
            print(f"Invalid offline OpenAlex JSON: {exc}", file=sys.stderr)
            return 1
        if not isinstance(work, dict):
            print("Offline OpenAlex JSON must be an object", file=sys.stderr)
            return 1
        norm = normalize_record(work, "openalex")
        abstract = norm["abstract"]
        doi = doi or norm["doi"]
        pmcid = pmcid or norm["pmcid"]
        if not abstract or not abstract.strip():
            print("Offline OpenAlex JSON yielded only metadata (no abstract); nothing readable written.", file=sys.stderr)
            return 1
        text = _collapse_ws(abstract)
        _write_text_out(out_path, text)
        _emit_json(
            {
                "access": "abstract",
                "out": str(out_path),
                "char_count": len(text),
                "pmcid": pmcid,
                "doi": doi,
                "source": "offline",
                "verified_text": True,
                "caveat": "Offline JSON abstract only; label reading level as abstract, not full text.",
            }
        )
        return 0

    stripped = raw_text.lstrip()
    is_html = in_path.suffix.lower() in (".html", ".htm") or (bool(re.search(r"<html", stripped[:500], re.I)) and "article" not in stripped[:200].lower())
    if is_html:
        text = html_to_readable(raw_text)
        if not text:
            print("Offline HTML yielded no readable article paragraphs; nothing written.", file=sys.stderr)
            return 1
        _write_text_out(out_path, text)
        _emit_json(
            {
                "access": args.access,
                "out": str(out_path),
                "char_count": len(text),
                "pmcid": pmcid,
                "doi": doi,
                "source": "offline_html",
                "verified_text": True,
                "caveat": "Converted from HTML paragraphs/headings; tables, captions and equations may be flattened. Use access=excerpt unless you verified full coverage.",
            }
        )
        return 0
    is_xml = stripped.startswith("<")
    has_body = False
    if is_xml:
        has_body = _xml_has_tag(raw_text, "body") and _xml_has_tag(raw_text, "article")
        x_pmcid, x_doi = _xml_ids(raw_text)
        pmcid = pmcid or x_pmcid
        doi = doi or x_doi
        text = xml_to_readable(raw_text)
        access = "full_text" if has_body else "abstract"
        caveat = (
            "Offline XML parsed with body sections; label reading level as full_text (check tables/figures in original source)."
            if access == "full_text"
            else "Offline XML had no article body; only abstract/summary text saved."
        )
    else:
        text = raw_text.strip()
        access = "full_text" if text else ""
        caveat = "Offline plain-text input saved as full_text."

    if not text or not text.strip():
        print("Offline input contained no readable text; nothing written.", file=sys.stderr)
        return 1

    text = text.strip()
    _write_text_out(out_path, text)
    _emit_json(
        {
            "access": access,
            "out": str(out_path),
            "char_count": len(text),
            "pmcid": pmcid,
            "doi": doi,
            "source": "offline",
            "verified_text": True,
            "caveat": caveat,
        }
    )
    return 0


def _run_fulltext(args: argparse.Namespace) -> int:
    pmcid = normalize_pmcid(args.pmcid)
    doi = normalize_doi(args.doi)
    if not pmcid and not doi and not args.input_xml and not args.url:
        print("fulltext requires --pmcid, --doi or --url (or offline --input-xml)", file=sys.stderr)
        return 1
    if args.timeout <= 0:
        print("fulltext --timeout must be positive", file=sys.stderr)
        return 1

    out_path = Path(args.out)
    if out_path.exists():
        if not args.force:
            print(f"Output file already exists (use --force to overwrite): {out_path}", file=sys.stderr)
            return 1
        if out_path.is_dir():
            print(f"--out is an existing directory: {out_path}", file=sys.stderr)
            return 1

    if args.input_xml and (args.input_xml.lower().endswith((".html", ".htm")) or not args.url):
        try:
            return _fulltext_offline(args, out_path, pmcid, doi)
        except OSError as exc:
            print(f"Failed to write --out: {exc}", file=sys.stderr)
            return 1

    try:
        if args.url:
            try:
                _st, html_data = _http_get(args.url, args.timeout)
            except urllib.error.HTTPError as exc:
                print(f"HTTP {exc.code} fetching HTML URL: {exc.reason}", file=sys.stderr)
                return 2
            html_text_raw = html_data.decode("utf-8", errors="replace")
            html_clean = html_to_readable(html_text_raw)
            if not html_clean:
                print(f"HTML URL yielded no readable article paragraphs: {args.url}", file=sys.stderr)
                return 1
            _write_text_out(out_path, html_clean)
            _emit_json(
                {
                    "access": args.access,
                    "out": str(out_path),
                    "char_count": len(html_clean),
                    "pmcid": pmcid,
                    "doi": doi,
                    "source": "html_url",
                    "verified_text": True,
                    "url": args.url,
                    "caveat": "Converted from HTML paragraphs/headings; tables/figures may be incomplete. Default label is excerpt; pass --access full_text only after confirming the saved text covers the full article.",
                }
            )
            return 0

        if pmcid:
            url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{urllib.parse.quote(pmcid, safe='')}/fullTextXML"
            try:
                _status, data = _http_get(url, args.timeout)
            except urllib.error.HTTPError as exc:
                if exc.code != 404:
                    if exc.code == 429:
                        print(f"HTTP 429 rate limit / 限流 fetching Europe PMC fullTextXML for {pmcid}", file=sys.stderr)
                        return 2
                    print(f"HTTP {exc.code} fetching Europe PMC fullTextXML: {exc.reason}", file=sys.stderr)
                    return 2
            else:
                xml_text = data.decode("utf-8", errors="replace")
                if _xml_has_tag(xml_text, "article") and _xml_has_tag(xml_text, "body"):
                    text = xml_to_readable(xml_text)
                    if text.strip():
                        _write_text_out(out_path, text)
                        x_pmcid, x_doi = _xml_ids(xml_text)
                        _emit_json(
                            {
                                "access": "full_text",
                                "out": str(out_path),
                                "char_count": len(text),
                                "pmcid": pmcid or x_pmcid,
                                "doi": doi or x_doi,
                                "source": "europepmc_xml",
                                "verified_text": True,
                                "caveat": "Retrieved JATS full text from Europe PMC; verify tables/figures against original PDF before citing.",
                            }
                        )
                        return 0

        if doi:
            url = "https://api.openalex.org/works/https://doi.org/" + urllib.parse.quote(doi, safe="/")
            _status, data = _http_get(url, args.timeout)
            work = json.loads(data.decode("utf-8", errors="replace"))
            abstract = ""
            work_pmcid = ""
            if isinstance(work, dict):
                abstract = openalex_abstract(work.get("abstract_inverted_index"))
                if not abstract and isinstance(work.get("abstract"), str):
                    abstract = clean_jats(work["abstract"])
                ids = work.get("ids") if isinstance(work.get("ids"), dict) else {}
                work_pmcid = normalize_pmcid(ids.get("pmcid")) or normalize_pmcid(work.get("pmcid"))

            candidate_pmcids: list[str] = []
            for cand in (work_pmcid,):
                if cand and cand not in candidate_pmcids:
                    candidate_pmcids.append(cand)
            if not candidate_pmcids:
                search_url = (
                    "https://www.ebi.ac.uk/europepmc/webservices/rest/search?query="
                    + urllib.parse.quote(f'DOI:"{doi}"')
                    + "&format=json&pageSize=3"
                )
                try:
                    _s, search_data = _http_get(search_url, args.timeout)
                    s_payload = json.loads(search_data.decode("utf-8", errors="replace"))
                    results = (s_payload.get("resultList") or {}).get("result") or [] if isinstance(s_payload, dict) else []
                    for item in results:
                        cand = normalize_pmcid(item.get("pmcid")) if isinstance(item, dict) else ""
                        if cand and cand not in candidate_pmcids:
                            candidate_pmcids.append(cand)
                except Exception:  # noqa: BLE001 - DOI lookup is best-effort fallback to abstract
                    candidate_pmcids = []

            for cand_pmcid in candidate_pmcids:
                xml_url = f"https://www.ebi.ac.uk/europepmc/webservices/rest/{urllib.parse.quote(cand_pmcid, safe='')}/fullTextXML"
                try:
                    _st, xml_data = _http_get(xml_url, args.timeout)
                except Exception:  # noqa: BLE001 - continue to abstract fallback on candidate fetch failure
                    continue
                cand_xml = xml_data.decode("utf-8", errors="replace")
                if _xml_has_tag(cand_xml, "article") and _xml_has_tag(cand_xml, "body"):
                    cand_text = xml_to_readable(cand_xml)
                    if cand_text.strip():
                        _write_text_out(out_path, cand_text)
                        _xp, _xd = _xml_ids(cand_xml)
                        _emit_json(
                            {
                                "access": "full_text",
                                "out": str(out_path),
                                "char_count": len(cand_text),
                                "pmcid": cand_pmcid or _xp,
                                "doi": doi or _xd,
                                "source": "europepmc_xml",
                                "verified_text": True,
                                "caveat": "Resolved PMCID from DOI via OpenAlex/Europe PMC and fetched JATS full text; verify tables/figures against original PDF.",
                            }
                        )
                        return 0

            if abstract and abstract.strip():
                text = abstract.strip()
                _write_text_out(out_path, text)
                _emit_json(
                    {
                        "access": "abstract",
                        "out": str(out_path),
                        "char_count": len(text),
                        "pmcid": pmcid or work_pmcid or (candidate_pmcids[0] if candidate_pmcids else ""),
                        "doi": doi,
                        "source": "openalex_abstract",
                        "verified_text": True,
                        "caveat": "Only the abstract was retrieved (no open full text XML available); label reading level as abstract.",
                    }
                )
                return 0
            print(f"Only metadata verified for DOI {doi}: OpenAlex has no abstract and no usable PMC full text; nothing written.", file=sys.stderr)
            return 1

        print(f"No open full text XML available for {pmcid} and no --doi fallback supplied; nothing written (not labelling metadata as full text).", file=sys.stderr)
        return 1
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            print(f"HTTP 429 rate limit / 限流 fetching OpenAlex work for DOI {doi}", file=sys.stderr)
        else:
            print(f"HTTP {exc.code} fetching fulltext/abstract: {exc.reason}", file=sys.stderr)
        return 2
    except (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError, OSError) as exc:
        print(f"Network/IO error fetching fulltext/abstract: {exc}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"Failed to parse OpenAlex JSON response: {exc}", file=sys.stderr)
        return 2


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except _ParserError as exc:
        print(f"Argument error: {exc}", file=sys.stderr)
        return 1
    except SystemExit as exc:
        return int(exc.code or 0)

    if args.command == "search":
        return _run_search(args)
    if args.command == "fulltext":
        return _run_fulltext(args)
    print("A subcommand (search or fulltext) is required.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
