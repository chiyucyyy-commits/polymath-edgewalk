#!/usr/bin/env python3
"""Offline unit tests for scripts/paper_harvest.py (no network access)."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest import mock

SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import paper_harvest  # noqa: E402

ATOM_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <title>ArXiv Query: all:edgewalk</title>
  <entry>
    <id>http://arxiv.org/abs/2508.08617v2</id>
    <updated>2025-08-08T10:00:00Z</updated>
    <published>2025-08-06T12:34:56Z</published>
    <title>Edge Walk    Curiosity</title>
    <summary>  We study\n  edge walking   across graphs.  </summary>
    <author><name>Alice Zhang</name></author>
    <author><name>Bob Li</name></author>
    <author><name>Carol Wu</name></author>
    <author><name>Dan Xu</name></author>
    <author><name>Eve Sun</name></author>
    <author><name>Fay Guo</name></author>
    <author><name>Grace He</name></author>
    <link rel="alternate" type="text/html" href="http://arxiv.org/abs/2508.08617v2"/>
    <link title="pdf" rel="related" type="application/pdf" href="http://arxiv.org/pdf/2508.08617v2"/>
    <arxiv:doi>10.1000/ArXiv.DOI</arxiv:doi>
    <arxiv:journal_ref>Journal of Walks 12 (2025)</arxiv:journal_ref>
  </entry>
  <entry>
    <id>https://arxiv.org/abs/2401.00001v1</id>
    <published>2024-01-01T00:00:00Z</published>
    <title>Older Walk</title>
    <summary>Earlier summary.</summary>
    <author><name>Alan Doe</name></author>
  </entry>
</feed>
"""

JATS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<article xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:mml="http://www.w3.org/1998/Math/MathML">
  <front>
    <article-meta>
      <article-id pub-id-type="doi">10.1234/Offline.XML</article-id>
      <article-id pub-id-type="pmcid">PMC7654321</article-id>
      <title-group><article-title>Walking Graphs Study</article-title></title-group>
    </article-meta>
  </front>
  <body>
    <sec>
      <title>Methods</title>
      <p>We evaluated <bold>128</bold> patients and observed a 42.5% improvement in recall.</p>
      <p>Baseline accuracy stayed at 0.61 before calibration.</p>
      <table-wrap>
        <label>Table 1</label>
        <caption><p>NoiseTable 999999 888888</p></caption>
        <table><tr><td>999999</td></tr></table>
      </table-wrap>
      <sec>
        <title>Statistical details</title>
        <p>The p-value satisfies <inline-formula><mml:math><mml:mi>p</mml:mi><mml:mo>&lt;</mml:mo><mml:mn>0.001</mml:mn></mml:math></inline-formula> across folds.</p>
      </sec>
    </sec>
    <sec>
      <title>Results</title>
      <p>Final F1 reached 0.873 on the held-out benchmark of 512 cases.</p>
    </sec>
  </body>
  <back>
    <ref-list>
      <ref id="b1"><mixed-citation>RefNoiseShouldNeverAppear 777777</mixed-citation></ref>
    </ref-list>
  </back>
</article>
"""


class FakeResponse:
    def __init__(self, data: bytes | str, status: int = 200) -> None:
        self.data = data.encode("utf-8") if isinstance(data, str) else data
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self) -> bytes:
        return self.data

    def getcode(self) -> int:
        return self.status


class PaperHarvestTests(unittest.TestCase):
    def setUp(self) -> None:
        self._guard = mock.patch("urllib.request.urlopen", side_effect=AssertionError("network forbidden in unit tests"))
        self.urlopen_mock = self._guard.start()
        self.addCleanup(self._guard.stop)

    def run_main(self, argv: list[str]) -> tuple[int, str, str]:
        out_buf, err_buf = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
            rc = paper_harvest.main(argv)
        return rc, out_buf.getvalue(), err_buf.getvalue()

    def test_openalex_abstract_restores_order(self) -> None:
        inv = {"2025": [5], "present": [1], "42": [2], "results": [3], "in": [4], "We": [0]}
        self.assertEqual(paper_harvest.openalex_abstract(inv), "We present 42 results in 2025")
        self.assertEqual(paper_harvest.openalex_abstract({}), "")
        self.assertEqual(paper_harvest.openalex_abstract(None), "")

    def test_clean_jats_removes_tags_and_unescapes(self) -> None:
        raw = '<jats:p>A &amp; <jats:italic>B</jats:italic></jats:p><jats:p title="x">C</jats:p>'
        self.assertEqual(paper_harvest.clean_jats(raw), "A & B C")
        self.assertEqual(paper_harvest.clean_jats(None), "")

    def test_normalize_openalex_record_fields(self) -> None:
        raw = {
            "id": "https://openalex.org/W123",
            "display_name": "OpenAlex Paper",
            "publication_year": 2024,
            "publication_date": "2024-03-09",
            "doi": "https://doi.org/10.5555/AbC",
            "authorships": [{"author": {"display_name": f"Author {i}"}} for i in range(8)],
            "primary_location": {"source": {"display_name": "Nature AI"}, "landing_page_url": "https://example.org/paper"},
            "open_access": {"is_oa": True, "oa_url": "https://example.org/paper.pdf"},
            "best_oa_location": {"pdf_url": "https://example.org/best.pdf"},
            "ids": {
                "doi": "https://doi.org/10.5555/AbC",
                "pmcid": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11223344/",
                "pmid": "https://pubmed.ncbi.nlm.nih.gov/38123456/",
            },
            "abstract_inverted_index": {"Graphs": [0], "walk": [1], "well": [2]},
        }
        rec = paper_harvest.normalize_record(raw, "openalex")
        self.assertEqual(rec["source"], "openalex")
        self.assertEqual(rec["title"], "OpenAlex Paper")
        self.assertEqual(rec["authors"], [f"Author {i}" for i in range(6)])
        self.assertEqual(rec["year"], 2024)
        self.assertEqual(rec["venue"], "Nature AI")
        self.assertEqual(rec["doi"], "10.5555/abc")
        self.assertEqual(rec["pmcid"], "PMC11223344")
        self.assertEqual(rec["pmid"], "38123456")
        self.assertEqual(rec["oa_url"], "https://example.org/best.pdf")
        self.assertTrue(rec["is_oa"])
        self.assertEqual(rec["abstract"], "Graphs walk well")
        self.assertEqual(rec["published"], "2024-03-09")
        self.assertIsInstance(rec["url"], str) and self.assertTrue(rec["url"])

    def test_parse_europepmc_search_fields(self) -> None:
        payload = {
            "resultList": {
                "result": [
                    {
                        "id": "38123456",
                        "pmid": "38123456",
                        "pmcid": "pmc1234567",
                        "doi": "https://doi.org/10.1000/EPMC",
                        "title": "EPMC Paper",
                        "authorString": "Smith J, Doe A, Lee K, Park M, Ito T, Rossi G, Chen X.",
                        "pubYear": "2023",
                        "firstPublicationDate": "2023-05-12",
                        "journalInfo": {"journal": {"title": "BMC Bioinformatics"}},
                        "isOpenAccess": "Y",
                        "fullTextUrlList": {
                            "fullTextUrl": [
                                {"documentStyle": "html", "url": "https://europepmc.org/articles/PMC1234567"},
                                {"documentStyle": "pdf", "url": "https://europepmc.org/articles/PMC1234567?pdf=render"},
                            ]
                        },
                    }
                ]
            }
        }
        items = paper_harvest.parse_europepmc_search(payload)
        self.assertEqual(len(items), 1)
        r = items[0]
        self.assertEqual(r["source"], "europepmc")
        self.assertEqual(r["authors"], ["Smith J", "Doe A", "Lee K", "Park M", "Ito T", "Rossi G"])
        self.assertEqual(r["year"], 2023)
        self.assertEqual(r["venue"], "BMC Bioinformatics")
        self.assertEqual(r["doi"], "10.1000/epmc")
        self.assertEqual(r["pmcid"], "PMC1234567")
        self.assertEqual(r["pmid"], "38123456")
        self.assertTrue(r["is_oa"])
        self.assertEqual(r["oa_url"], "https://europepmc.org/articles/PMC1234567?pdf=render")
        self.assertEqual(r["abstract"], "")
        self.assertEqual(r["published"], "2023-05-12")

    def test_parse_crossref_jats_and_dates(self) -> None:
        payload = {
            "message": {
                "items": [
                    {
                        "DOI": "10.1000/CrossRef.ABC",
                        "title": ["Crossref Paper"],
                        "author": [
                            {"given": "Jane", "family": "Doe"},
                            {"given": "John", "family": "Smith"},
                        ],
                        "issued": {"date-parts": [[2022, 11, 5]]},
                        "container-title": ["ACM Computing Surveys"],
                        "URL": "https://doi.org/10.1000/crossref.abc",
                        "abstract": "<jats:p>We study <jats:italic>graphs</jats:italic> &amp; walks.</jats:p>",
                        "link": [{"URL": "https://dl.acm.org/doi/pdf/10.1000/x", "content-type": "application/pdf"}],
                    }
                ]
            }
        }
        items = paper_harvest.parse_crossref(payload)
        self.assertEqual(len(items), 1)
        r = items[0]
        self.assertEqual(r["source"], "crossref")
        self.assertEqual(r["title"], "Crossref Paper")
        self.assertEqual(r["authors"], ["Jane Doe", "John Smith"])
        self.assertEqual(r["year"], 2022)
        self.assertEqual(r["published"], "2022-11-05")
        self.assertEqual(r["venue"], "ACM Computing Surveys")
        self.assertEqual(r["doi"], "10.1000/crossref.abc")
        self.assertEqual(r["abstract"], "We study graphs & walks.")
        self.assertTrue(r["is_oa"])

    def test_parse_arxiv_atom_xml(self) -> None:
        items = paper_harvest.parse_arxiv(ATOM_XML)
        self.assertEqual(len(items), 2)
        r = items[0]
        self.assertEqual(r["source"], "arxiv")
        self.assertEqual(r["title"], "Edge Walk Curiosity")
        self.assertEqual(r["abstract"], "We study edge walking across graphs.")
        self.assertEqual(r["authors"], ["Alice Zhang", "Bob Li", "Carol Wu", "Dan Xu", "Eve Sun", "Fay Guo"])
        self.assertEqual(r["year"], 2025)
        self.assertEqual(r["published"], "2025-08-06")
        self.assertEqual(r["arxiv_id"], "2508.08617")
        self.assertEqual(r["doi"], "10.1000/arxiv.doi")
        self.assertTrue(r["is_oa"])
        self.assertIn("pdf", r["oa_url"])
        self.assertEqual(r["venue"], "Journal of Walks 12 (2025)")
        self.assertEqual(items[1]["arxiv_id"], "2401.00001")
        self.assertEqual(items[1]["doi"], "")

    def test_input_json_openalex_year_limit_and_no_network(self) -> None:
        works = []
        for yr in (2019, 2021, 2023, 2024, 2025):
            works.append(
                {
                    "display_name": f"Paper {yr}",
                    "publication_year": yr,
                    "doi": f"https://doi.org/10.1000/w{yr}",
                    "abstract_inverted_index": {"Year": [0], str(yr): [1]},
                }
            )
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "oa.json"
            src.write_text(json.dumps({"results": works}), encoding="utf-8")
            rc, out, err = self.run_main(
                [
                    "search",
                    "--query",
                    "graph walks",
                    "--source",
                    "openalex",
                    "--input-json",
                    str(src),
                    "--from-year",
                    "2021",
                    "--to-year",
                    "2024",
                    "--limit",
                    "2",
                ]
            )
            self.assertEqual(rc, 0, err)
            data = json.loads(out)
            self.assertEqual(data["source"], "openalex")
            self.assertEqual(data["query"], "graph walks")
            self.assertEqual(data["count"], 2)
            self.assertEqual(len(data["items"]), 2)
            self.assertIsInstance(data["note"], str) and data["note"]
            self.assertTrue(all(2021 <= it["year"] <= 2024 for it in data["items"]))
            self.assertTrue(all(it["already_in_ledger"] is False for it in data["items"]))
        self.urlopen_mock.assert_not_called()

    def test_input_json_unified_list_autodetect(self) -> None:
        unified = [
            {
                "source": "crossref",
                "title": "Unified A",
                "authors": ["A"],
                "year": 2024,
                "venue": "V",
                "doi": "https://doi.org/10.1000/UA",
                "arxiv_id": "",
                "pmcid": "",
                "pmid": "",
                "url": "https://doi.org/10.1000/ua",
                "oa_url": "",
                "is_oa": False,
                "abstract": "abs a",
                "published": "2024-01-01",
            },
            {
                "source": "openalex",
                "title": "Unified B",
                "authors": ["B"],
                "year": 2018,
                "venue": "V",
                "doi": "10.1000/ub",
                "arxiv_id": "",
                "pmcid": "",
                "pmid": "",
                "url": "",
                "oa_url": "",
                "is_oa": False,
                "abstract": "abs b",
                "published": "2018-01-01",
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "list.json"
            src.write_text(json.dumps(unified), encoding="utf-8")
            rc, out, err = self.run_main(
                ["search", "--query", "walk", "--input-json", str(src), "--from-year", "2020", "--limit", "5"]
            )
            self.assertEqual(rc, 0, err)
            data = json.loads(out)
            self.assertEqual(data["count"], 1)
            self.assertEqual(data["items"][0]["title"], "Unified A")
            self.assertEqual(data["items"][0]["doi"], "10.1000/ua")
            self.assertEqual(data["items"][0]["source"], "crossref")
        self.urlopen_mock.assert_not_called()

    def test_ledger_marking_and_exclude_seen(self) -> None:
        raw_items = [
            {"title": "Seen", "doi": "https://doi.org/10.1/ABC", "publication_year": 2024},
            {"title": "Fresh", "doi": "10.1/fresh", "publication_year": 2024},
            {"title": "NoDOI", "doi": "", "publication_year": 2024},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Path(tmp) / "ledger.json"
            ledger.write_text(json.dumps({"entries": [{"doi": "10.1/abc"}, {"doi": "10.9999/other"}]}), encoding="utf-8")
            inp = Path(tmp) / "in.json"
            inp.write_text(json.dumps(raw_items), encoding="utf-8")

            rc, out, err = self.run_main(["search", "--query", "q", "--input-json", str(inp), "--ledger", str(ledger)])
            self.assertEqual(rc, 0, err)
            items = json.loads(out)["items"]
            self.assertEqual([x["already_in_ledger"] for x in items], [True, False, False])

            rc2, out2, err2 = self.run_main(
                ["search", "--query", "q", "--input-json", str(inp), "--ledger", str(ledger), "--exclude-seen"]
            )
            self.assertEqual(rc2, 0, err2)
            items2 = json.loads(out2)["items"]
            self.assertEqual([x["title"] for x in items2], ["Fresh", "NoDOI"])

            missing_ledger = Path(tmp) / "nonexistent_ledger.json"
            rc3, out3, _ = self.run_main(
                ["search", "--query", "q", "--input-json", str(inp), "--ledger", str(missing_ledger), "--exclude-seen"]
            )
            self.assertEqual(rc3, 0)
            self.assertEqual(json.loads(out3)["count"], 3)
        self.urlopen_mock.assert_not_called()

    def test_online_search_urls_and_parsing_all_sources(self) -> None:
        cases = [
            ("openalex", json.dumps({"results": [{"display_name": "OA Hit", "publication_year": 2024, "doi": "10.1/a"}]})),
            ("europepmc", json.dumps({"resultList": {"result": [{"title": "EP Hit", "pubYear": "2023", "doi": "10.1/b"}]}})),
            ("crossref", json.dumps({"message": {"items": [{"title": ["CR Hit"], "DOI": "10.1/c", "issued": {"date-parts": [[2022]]}}]}})),
            ("arxiv", ATOM_XML),
        ]
        for source, body in cases:
            with self.subTest(source=source):
                self.urlopen_mock.reset_mock()
                self.urlopen_mock.side_effect = None
                self.urlopen_mock.return_value = FakeResponse(body)
                rc, out, err = self.run_main(
                    ["search", "--query", "graph walk", "--source", source, "--from-year", "2020", "--to-year", "2024", "--sort", "date", "--limit", "4"]
                )
                self.assertEqual(rc, 0, err)
                data = json.loads(out)
                self.assertEqual(data["source"], source)
                self.assertEqual(data["count"], len(data["items"]))
                self.assertGreater(data["count"], 0)
                req = self.urlopen_mock.call_args.args[0]
                parsed = urllib.parse.urlparse(req.full_url)
                qs = urllib.parse.parse_qs(parsed.query)
                headers = {k.lower(): v for k, v in req.header_items()}
                self.assertIn("polymath-edgewalk/2.0", headers["user-agent"])
                self.assertNotIn("@", headers["user-agent"])
                self.assertEqual(self.urlopen_mock.call_args.kwargs.get("timeout"), 20)

                if source == "openalex":
                    self.assertEqual(parsed.netloc, "api.openalex.org")
                    self.assertEqual(qs["per-page"], ["8"])
                    self.assertEqual(qs["filter"], ["from_publication_date:2020-01-01,to_publication_date:2024-12-31"])
                    self.assertEqual(qs["sort"], ["publication_date:desc"])
                elif source == "europepmc":
                    self.assertIn("ebi.ac.uk", parsed.netloc)
                    self.assertIn("FIRST_PDATE:[2020-01-01 TO 2024-12-31]", qs["query"][0])
                    self.assertIn("format", qs)
                    self.assertIn("abstract", data["note"].lower())
                    self.assertIn("--pmcid", data["note"])
                elif source == "crossref":
                    self.assertEqual(parsed.netloc, "api.crossref.org")
                    self.assertEqual(qs["filter"], ["from-pub-date:2020-01-01,until-pub-date:2024-12-31"])
                    self.assertEqual(qs["sort"], ["published"])
                else:
                    self.assertEqual(parsed.netloc, "export.arxiv.org")
                    self.assertEqual(qs["search_query"], ["all:graph walk"])
                    self.assertEqual(qs["sortBy"], ["submittedDate"])
                    self.assertEqual(qs["sortOrder"], ["descending"])

    def test_search_network_errors_exit_2_without_stdout(self) -> None:
        errors = [
            urllib.error.HTTPError("https://x", 429, "Too Many Requests", hdrs=None, fp=None),
            urllib.error.HTTPError("https://x", 503, "Service Unavailable", hdrs=None, fp=None),
            urllib.error.URLError("connection timed out"),
            TimeoutError("timed out"),
        ]
        for exc in errors:
            with self.subTest(exc=exc):
                self.urlopen_mock.side_effect = exc
                rc, out, err = self.run_main(["search", "--query", "test", "--timeout", "3"])
                self.assertEqual(rc, 2)
                self.assertEqual(out, "")
                self.assertTrue(err.strip())
                if isinstance(exc, urllib.error.HTTPError) and exc.code == 429:
                    self.assertTrue("429" in err and ("rate limit" in err.lower() or "限流" in err))

    def test_xml_to_readable_sections_math_and_noise_filtering(self) -> None:
        text = paper_harvest.xml_to_readable(JATS_XML)
        self.assertIn("Walking Graphs Study", text)
        self.assertIn("Methods", text)
        self.assertIn("Statistical details", text)
        self.assertIn("Results", text)
        self.assertIn("128", text)
        self.assertIn("42.5%", text)
        self.assertIn("0.873", text)
        self.assertIn("0.001", text)
        self.assertNotIn("RefNoiseShouldNeverAppear", text)
        self.assertNotIn("999999", text)

    def test_fulltext_offline_xml_produces_full_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            xml_file = Path(tmp) / "article.xml"
            xml_file.write_text(JATS_XML, encoding="utf-8")
            out_file = Path(tmp) / "nested" / "read.txt"
            rc, out, err = self.run_main(
                ["fulltext", "--input-xml", str(xml_file), "--out", str(out_file)]
            )
            self.assertEqual(rc, 0, err)
            info = json.loads(out)
            self.assertEqual(info["access"], "full_text")
            self.assertEqual(info["source"], "offline")
            self.assertTrue(info["out"].endswith("read.txt"))
            self.assertTrue(info["caveat"])
            written = out_file.read_text(encoding="utf-8")
            self.assertEqual(info["char_count"], len(written))
            self.assertIn("Methods", written)
            self.assertIn("Results", written)
            self.assertIn("42.5%", written)
            self.assertIn("0.873", written)
            self.assertEqual(info["doi"], "10.1234/offline.xml")
            self.assertEqual(info["pmcid"], "PMC7654321")
        self.urlopen_mock.assert_not_called()

    def test_fulltext_offline_json_abstract_only(self) -> None:
        inv = {"Abstract": [0], "says": [1], "37": [2], "things": [3]}
        work = {
            "doi": "https://doi.org/10.2000/Abstr",
            "ids": {"pmcid": "PMC5555555"},
            "abstract_inverted_index": inv,
        }
        with tempfile.TemporaryDirectory() as tmp:
            jf = Path(tmp) / "work.json"
            jf.write_text(json.dumps(work), encoding="utf-8")
            out_file = Path(tmp) / "abstract.txt"
            rc, out, err = self.run_main(["fulltext", "--doi", "10.2000/abstr", "--input-xml", str(jf), "--out", str(out_file)])
            self.assertEqual(rc, 0, err)
            info = json.loads(out)
            self.assertEqual(info["access"], "abstract")
            self.assertEqual(info["doi"], "10.2000/abstr")
            self.assertEqual(info["pmcid"], "PMC5555555")
            self.assertEqual(out_file.read_text(encoding="utf-8"), "Abstract says 37 things")
            self.assertEqual(info["char_count"], len("Abstract says 37 things"))
        self.urlopen_mock.assert_not_called()

    def test_fulltext_metadata_only_json_and_online_exit_1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            jf = Path(tmp) / "meta.json"
            jf.write_text(json.dumps({"display_name": "Only Meta", "doi": "https://doi.org/10.1/meta"}), encoding="utf-8")
            out_off = Path(tmp) / "off.txt"
            rc, out, err = self.run_main(["fulltext", "--input-xml", str(jf), "--doi", "10.1/meta", "--out", str(out_off)])
            self.assertEqual(rc, 1)
            self.assertEqual(out, "")
            self.assertTrue(err.strip())
            self.assertFalse(out_off.exists())

            out_on = Path(tmp) / "on.txt"
            self.urlopen_mock.side_effect = None
            self.urlopen_mock.return_value = FakeResponse(json.dumps({"id": "W1", "display_name": "Only Meta", "abstract_inverted_index": {}}))
            rc2, out2, err2 = self.run_main(["fulltext", "--doi", "10.1/meta", "--out", str(out_on)])
            self.assertEqual(rc2, 1)
            self.assertEqual(out2, "")
            self.assertIn("metadata", err2.lower())
            self.assertFalse(out_on.exists())

    def test_fulltext_refuses_overwrite_unless_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            xml_file = Path(tmp) / "a.xml"
            xml_file.write_text(JATS_XML, encoding="utf-8")
            out_file = Path(tmp) / "out.txt"
            out_file.write_text("KEEP ME", encoding="utf-8")

            rc, out, err = self.run_main(["fulltext", "--pmcid", "PMC7654321", "--input-xml", str(xml_file), "--out", str(out_file)])
            self.assertEqual(rc, 1)
            self.assertEqual(out, "")
            self.assertTrue(err)
            self.assertEqual(out_file.read_text(encoding="utf-8"), "KEEP ME")
            self.urlopen_mock.assert_not_called()

            rc2, out2, err2 = self.run_main(
                ["fulltext", "--pmcid", "PMC7654321", "--input-xml", str(xml_file), "--out", str(out_file), "--force"]
            )
            self.assertEqual(rc2, 0, err2)
            self.assertIn("Methods", out_file.read_text(encoding="utf-8"))

            # Online fulltext must also check overwrite before any network request.
            self.urlopen_mock.reset_mock()
            self.urlopen_mock.side_effect = AssertionError("should not call network when refusing overwrite")
            rc3, _, _ = self.run_main(["fulltext", "--pmcid", "PMC7654321", "--out", str(out_file)])
            self.assertEqual(rc3, 1)
            self.urlopen_mock.assert_not_called()

    def test_fulltext_plain_text_offline_and_ledger_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            txt = Path(tmp) / "saved.txt"
            txt.write_text("Plain saved body text with 314 items.", encoding="utf-8")
            out_file = Path(tmp) / "out" / "saved_read.txt"
            ledger = Path(tmp) / "ledger.json"
            ledger_original = '{"entries":[{"doi":"10.1/keep"}]}'
            ledger.write_text(ledger_original, encoding="utf-8")

            rc, out, err = self.run_main(
                ["fulltext", "--doi", "10.1/x", "--input-xml", str(txt), "--out", str(out_file), "--ledger", str(ledger)]
            )
            self.assertEqual(rc, 0, err)
            info = json.loads(out)
            self.assertEqual(info["access"], "full_text")
            self.assertEqual(out_file.read_text(encoding="utf-8"), "Plain saved body text with 314 items.")
            self.assertEqual(ledger.read_text(encoding="utf-8"), ledger_original)
        self.urlopen_mock.assert_not_called()

    def test_fulltext_online_pmc_xml_and_doi_fallbacks(self) -> None:
        openalex_work = json.dumps(
            {
                "id": "W9",
                "doi": "https://doi.org/10.3000/fb",
                "abstract_inverted_index": {"Fallback": [0], "abstract": [1], "text": [2]},
            }
        )

        def fake_fetcher(xml_response):
            def side_effect(req, timeout=30):
                url = req.full_url
                if "europepmc" in url:
                    if isinstance(xml_response, Exception):
                        raise xml_response
                    return FakeResponse(xml_response)
                if "api.openalex.org" in url:
                    return FakeResponse(openalex_work)
                raise AssertionError(f"unexpected url {url}")
            return side_effect

        with tempfile.TemporaryDirectory() as tmp:
            # 1) Direct PMC XML success
            out1 = Path(tmp) / "pmc.txt"
            self.urlopen_mock.side_effect = fake_fetcher(JATS_XML)
            rc, out, err = self.run_main(["fulltext", "--pmcid", "pmc7654321", "--out", str(out1)])
            self.assertEqual(rc, 0, err)
            info = json.loads(out)
            self.assertEqual(info["access"], "full_text")
            self.assertEqual(info["source"], "europepmc_xml")
            self.assertIn("42.5%", out1.read_text(encoding="utf-8"))

            # 2) PMC 404 falls back to DOI abstract
            out2 = Path(tmp) / "fallback.txt"
            self.urlopen_mock.side_effect = fake_fetcher(
                urllib.error.HTTPError("https://x", 404, "Not Found", hdrs=None, fp=None)
            )
            rc2, out2s, err2 = self.run_main(
                ["fulltext", "--pmcid", "PMC0000000", "--doi", "https://doi.org/10.3000/FB", "--out", str(out2)]
            )
            self.assertEqual(rc2, 0, err2)
            info2 = json.loads(out2s)
            self.assertEqual(info2["access"], "abstract")
            self.assertEqual(info2["source"], "openalex_abstract")
            self.assertEqual(out2.read_text(encoding="utf-8"), "Fallback abstract text")
            self.assertEqual(info2["char_count"], len("Fallback abstract text"))

            # 3) PMC 200 non-article XML falls back to DOI abstract
            out3 = Path(tmp) / "nonarticle.txt"
            self.urlopen_mock.side_effect = fake_fetcher("<response><message>No full text</message></response>")
            rc3, out3s, err3 = self.run_main(["fulltext", "--pmcid", "PMC0000000", "--doi", "10.3000/fb", "--out", str(out3)])
            self.assertEqual(rc3, 0, err3)
            self.assertEqual(json.loads(out3s)["access"], "abstract")

            # 4) Only PMCID and 404 -> exit 1, no file, honest message
            out4 = Path(tmp) / "none.txt"
            self.urlopen_mock.side_effect = fake_fetcher(
                urllib.error.HTTPError("https://x", 404, "Not Found", hdrs=None, fp=None)
            )
            rc4, out4s, err4 = self.run_main(["fulltext", "--pmcid", "PMC0000000", "--out", str(out4)])
            self.assertEqual(rc4, 1)
            self.assertEqual(out4s, "")
            self.assertTrue(err4.strip())
            self.assertFalse(out4.exists())

    def test_main_invalid_arguments_return_1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_file = str(Path(tmp) / "x.txt")
            cases = [
                [],
                ["search"],
                ["search", "--query", ""],
                ["search", "--query", "   "],
                ["search", "--query", "ok", "--from-year", "2025", "--to-year", "2020"],
                ["search", "--query", "ok", "--limit", "0"],
                ["search", "--query", "ok", "--limit", "51"],
                ["search", "--query", "ok", "--source", "unknown"],
                ["search", "--query", "ok", "--sort", "weird"],
                ["fulltext", "--out", out_file],
                ["fulltext", "--pmcid", "PMC123"],
                ["fulltext", "--doi", "   ", "--out", out_file],
            ]
            for argv in cases:
                with self.subTest(argv=argv):
                    rc, out, err = self.run_main(argv)
                    self.assertEqual(rc, 1, f"argv={argv} stderr={err}")
                    self.assertEqual(out, "")
        self.urlopen_mock.assert_not_called()

    def test_access_hint_classification(self) -> None:
        import io, contextlib
        rows = [
            {"doi": "10.1/a", "title": "A", "year": 2025, "pmcid": "PMC1", "abstract": "abs"},
            {"doi": "10.1/b", "title": "B", "year": 2025, "abstract": "has abstract"},
            {"doi": "10.1/c", "title": "C", "year": 2025, "oa_url": "https://example.org/c.pdf"},
            {"doi": "10.1/d", "title": "D", "year": 2025},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "rows.json"
            fixture.write_text(json.dumps(rows), encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = paper_harvest.main(["search", "--query", "hint test", "--input-json", str(fixture)])
            self.assertEqual(rc, 0)
        hints = [x["access_hint"] for x in json.loads(buf.getvalue())["items"]]
        self.assertEqual(hints, ["pmcid_fulltext_available", "abstract_in_result", "oa_url_unverified", "metadata_only"])
    def test_fulltext_doi_resolves_pmcid_and_fetches_xml(self) -> None:
        import json as _json
        with tempfile.TemporaryDirectory() as tmp:
            out_a = Path(tmp) / "via_openalex_pmcid.txt"
            oa_with_pmc = {"id": "W10", "abstract_inverted_index": {"Only": [0]}, "ids": {"pmcid": "PMC7654321"}}

            def route_oa_xml(req, timeout=30):
                u = req.full_url
                if "api.openalex.org" in u:
                    return FakeResponse(_json.dumps(oa_with_pmc))
                if "fullTextXML" in u:
                    return FakeResponse(JATS_XML)
                raise AssertionError(u)

            self.urlopen_mock.side_effect = route_oa_xml
            rc, out, err = self.run_main(["fulltext", "--doi", "10.1234/offline.xml", "--out", str(out_a)])
            self.assertEqual(rc, 0, err)
            info = json.loads(out)
            self.assertEqual(info["access"], "full_text")
            self.assertEqual(info["source"], "europepmc_xml")
            self.assertIn("42.5%", out_a.read_text(encoding="utf-8"))

            out_b = Path(tmp) / "via_epmc_search.txt"
            oa_no_pmc = {"id": "W11", "abstract_inverted_index": {"Abs": [0]}}
            epmc_search = {"resultList": {"result": [{"pmcid": "PMC7654321"}]}}

            def route_epmc_search(req, timeout=30):
                u = req.full_url
                if "api.openalex.org" in u:
                    return FakeResponse(_json.dumps(oa_no_pmc))
                if "fullTextXML" in u:
                    return FakeResponse(JATS_XML)
                if "europepmc" in u and "search" in u:
                    return FakeResponse(_json.dumps(epmc_search))
                raise AssertionError(u)

            self.urlopen_mock.side_effect = route_epmc_search
            rc2, out2, err2 = self.run_main(["fulltext", "--doi", "10.1234/offline.xml", "--out", str(out_b)])
            self.assertEqual(rc2, 0, err2)
            info2 = json.loads(out2)
            self.assertEqual(info2["access"], "full_text")
            self.assertEqual(info2["pmcid"], "PMC7654321")


    def test_html_to_readable_and_url_modes(self) -> None:
        page = (
            "<html><head><title>T</title><style>bad</style><script>evil()</script></head>"
            "<body><nav>Home Menu</nav><article><h1>Sample Study Title</h1>"
            "<h2>Methods</h2><p>We measured <b>128</b> samples over three weeks.</p>"
            "<h2>Results</h2><p>The efficiency improved by 42.5 percent under load.</p></article>"
            "<footer>Copyright footer text</footer></body></html>"
        )
        clean = paper_harvest.html_to_readable(page)
        self.assertIn("Sample Study Title", clean)
        self.assertIn("Methods", clean)
        self.assertIn("128", clean)
        self.assertIn("42.5", clean)
        self.assertNotIn("evil", clean)
        self.assertNotIn("Home Menu", clean)
        self.assertNotIn("Copyright footer", clean)

        with tempfile.TemporaryDirectory() as tmp:
            out_url = Path(tmp) / "url.txt"
            self.urlopen_mock.side_effect = None
            self.urlopen_mock.return_value = FakeResponse(page)
            rc, out, err = self.run_main(["fulltext", "--url", "https://example.org/a", "--out", str(out_url)])
            self.assertEqual(rc, 0, err)
            self.assertEqual(json.loads(out)["access"], "excerpt")
            self.assertIn("42.5", out_url.read_text(encoding="utf-8"))

            out_full = Path(tmp) / "url_full.txt"
            rc2, out2, err2 = self.run_main(["fulltext", "--url", "https://example.org/a", "--access", "full_text", "--out", str(out_full)])
            self.assertEqual(rc2, 0, err2)
            self.assertEqual(json.loads(out2)["access"], "full_text")

            html_file = Path(tmp) / "local.html"
            html_file.write_text(page, encoding="utf-8")
            out_off = Path(tmp) / "off_html.txt"
            rc3, out3, err3 = self.run_main(["fulltext", "--input-xml", str(html_file), "--out", str(out_off)])
            self.assertEqual(rc3, 0, err3)
            self.assertEqual(json.loads(out3)["source"], "offline_html")
            self.assertIn("Methods", out_off.read_text(encoding="utf-8"))

            nav_only = Path(tmp) / "nav.html"
            nav_only.write_text("<html><body><nav><p>Only menu item text here</p></nav></body></html>", encoding="utf-8")
            out_empty = Path(tmp) / "should_not_exist.txt"
            rc4, out4, _ = self.run_main(["fulltext", "--input-xml", str(nav_only), "--out", str(out_empty)])
            self.assertEqual(rc4, 1)
            self.assertFalse(out_empty.exists())



if __name__ == "__main__":
    unittest.main()
