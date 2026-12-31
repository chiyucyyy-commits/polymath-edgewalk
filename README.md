# polymath-edgewalk (Scholarly Boundary-Crossing & Cross-Domain Inquiry)

> **Delivering genuine epistemic gain in every conversation—uncovering non-obvious cross-domain mechanisms, exploring unfamiliar disciplines, critically reading recent scholarship, and transferring structural insights across fields.**

English | [简体中文](README.zh-CN.md)

`polymath-edgewalk` is an Agent Skills (`SKILL.md`) package for cross-domain mechanism transfer, critical reading of recent literature, and persistent frontier exploration. Maintained as a standalone repository whose root is the canonical skill package, it runs on Python 3.10+ standard library with zero third-party runtime dependencies.

## Architecture (v2.0)

Version 2.0 centers on **high-density epistemic gain** through three operational pillars:

- **Three Inquiry Modes**: `solve` (far-domain problem solving), `roam` (frontier domain exploration & critical reading), and `weave` (structural synthesis across disparate topics). Zero-friction delivery returns complete knowledge in a single turn; Socratic ZPD tutoring is opt-in.
- **Surprise Engine**: 33 relational-invariant signatures and a 90-domain / 29-family atlas (`assets/domain_atlas.json`). `domain_compass.py` enforces high-prior cliché suppression (excluding overused analogies such as evolution, ant swarms, market supply/demand, immunity, and ecological niches by default), CS-adjacency downweighting, ledger-frequency decay, and dual-track sampling (signature-guided + unconstrained far-domain draws).
- **Evidence-Anchored Recent Reading**: `paper_harvest.py` queries OpenAlex, Europe PMC, Crossref, and arXiv, filters out ledger-seen DOIs (`--exclude-seen`), and extracts open-access full text or abstracts with strict provenance stratification (`full_text` / `excerpt` / `abstract` / `metadata`). Recent scholarship (last 24 months preferred) is separated from foundational classics.
- **Persistent Epistemic Frontier**: `curiosity_ledger.py` tracks readings, transfer bridges, source-domain coverage, surprise ratings (1–5), disanalogies, verification statuses, and open `next_question` hooks for continuous cross-session inquiry.
- **Lightweight Deliverables & Validation**: Outputs concise Markdown briefs optionally checked by `validate_exploration.py`, while retaining v1 JSON validators for archival and regression suites.

## Installation

`polymath-edgewalk` follows the open [Agent Skills](https://agentskills.io) `SKILL.md` standard and works across Claude Code, Codex, GitHub Copilot, Cursor, Kimi Code, and Bohrium:

```bash
# Option 1: Clone directly into your agent's skills directory
git clone https://github.com/chiyucyyy-commits/polymath-edgewalk.git ~/.agents/skills/polymath-edgewalk
# Or for Claude Code / GitHub Copilot project-level skills:
# .claude/skills/polymath-edgewalk  |  .github/skills/polymath-edgewalk

# Option 2: Sync from a local checkout using the built-in manifest-aware sync script
python -B -X utf8 scripts/sync_copies.py --source . --target "<target-skill-dir>"
```

## Quick Self-Check

```bash
python -B -X utf8 scripts/init_session.py --doctor
python -B -X utf8 -m unittest discover -s tests
python -B -X utf8 scripts/validate_exploration.py --self-test
```

## Core Tooling

| Script | Responsibility |
|---|---|
| `curiosity_ledger.py` | Persistent exploration ledger (`init`, `add`, `check`, `frontier`, `stats`) with exact DOI/arXiv and bigram fuzzy dedup, atomic writes |
| `domain_compass.py` | Reproducible dual-track far-domain sampling (`list-signatures`, `list-domains`, `sample`) |
| `paper_harvest.py` | 4-source literature harvesting and open-access full-text/abstract extraction; offline `--input-json` / `--input-xml` modes |
| `validate_exploration.py` | Structural and provenance-consistency validator for v2 Markdown briefs |
| `validate_expansion.py`, `validate_learning.py` | Deterministic validators for v1 JSON contracts |
| `eval_benchmark.py`, `evolve_skill.py` | Contract-conformance rubric scoring and non-regression gate |
| `verify_dois.py` | Online DOI/arXiv existence verification distinguishing HTTP 429 from invalid IDs |
| `build_release.py`, `sync_copies.py` | Allowlist release bundler and manifest-tracked multi-target sync with per-target doctor checks |

## Packaging & Sync

```bash
python -B -X utf8 scripts/build_release.py --out dist/polymath-edgewalk.zip
python -B -X utf8 scripts/sync_copies.py --source . --target "<target-skill-dir>"
```

## Security, Privacy & Methodological Scope

- **Zero External Dependencies**: All scripts run strictly on Python 3.10+ standard library—no third-party `pip`/`npm` supply-chain surface.
- **Strict Workspace Isolation**: Runtime ledgers (`.polymath/curiosity_ledger.json`) and downloaded papers are written exclusively to the user's active working directory (never into the skill installation folder), and no script scans external user directories, `.env`, or credential stores.
- **Honest Validation Boundaries**: Automated validators verify structural completeness and provenance alignment; scientific validity of a cross-domain transfer must be tested via a minimal discriminative experiment. Cross-session continuity is carried entirely by the curiosity ledger file, and literature access degrades transparently according to publisher availability and API rate limits.

See `SKILL.md` and `references/` for full protocols.
