# Changelog

All notable changes to `polymath-edgewalk` (通识探微 · 跨域格致, formerly `cognitive-boundary-expansion`) are documented here.

## [2.0.0] - 2026-12-31

### Changed
- **New Core Identity (Cross-Domain Inquiry & Epistemic Gain)**: rebuilt around delivering verifiable new knowledge in every conversation—non-obvious cross-domain mechanisms, frontier domain exploration, critical reading of recent scholarship, and persistent curiosity tracking. Description no longer excludes pure paper-reading or open-ended exploration requests.
- **Three Modes (`solve` / `roam` / `weave`)**: research briefings and ZPD-6 tutoring are now optional scaffolds rather than mandatory templates. ZPD questioning never blocks knowledge delivery unless the user explicitly asks to be quizzed first.
- **Compact Default Output**: default briefs target 1,500–3,500 Chinese characters instead of the multi-thousand-word ZPD templates; new lightweight validator `validate_exploration.py` checks structure and read-level honesty.

### Added
- **`scripts/curiosity_ledger.py`**: persistent cross-session curiosity ledger with DOI/arXiv exact deduplication, CJK bigram fuzzy deduplication, `open_questions` and `frontier` recommendations, atomic JSON writes, and strict separation of DOI-bearing `reading` entries from mechanism-focused `bridge` entries.
- **`scripts/domain_compass.py` + `assets/domain_atlas.json`**: 90 real domains across 29 families and 33 abstract structural signatures; default hard exclusion of cliché sources, 0.05 weight for `near_cs` domains, ledger-frequency downweighting, colloquial ban-word mapping, `list-domains` and seeded reproducible sampling.
- **`scripts/paper_harvest.py`**: 4-source literature search (OpenAlex with abstract reconstruction, Europe PMC, Crossref with JATS cleaning, arXiv) with ledger `--exclude-seen`, plus `fulltext` fetching of Europe PMC open-access XML into readable local text with honest `full_text`/`abstract` reporting. Offline `--input-json` / `--input-xml` modes and exit code `2` for rate limits/network failures.
- **New Protocol References**: `surprise-engine.md`, `deep-reading-protocol.md`, `curiosity-ledger-spec.md`, `cli-cookbook.md`, `assets/exploration_brief.template.md`, `test-prompts.json`.
- **Project Engineering Scripts**: `scripts/build_release.py` (allowlist ZIP builder with SHA-256 manifest) and `scripts/sync_copies.py` (manifest-aware multi-target sync with per-target doctor verification). Established `polymath-edgewalk` as a standalone repository whose root is the canonical skill package.

## [1.2.0] - 2026-12-25

### Changed
- **Lightweight Briefing First (`SKILL.md` rewritten)**: research track now defaults to a 1–2 page Markdown decision brief instead of full JSON scaffolding; full `expansion.json` / `learning_session.json` contracts are reserved for archiving, regression evaluation or explicit user requests.
- **Anti-Padding Waiver for Bridge Count**: `standard`/`deep` sessions with fewer bridges than the default quota pass with `BRG015` warn (not error) when ≥1 bridge and a ≥30-char `why_fewer_bridges` explanation are provided.
- **Honest Self-Evolution Framing**: `references/self-evolution-protocol.md` and `SKILL.md` now describe `evolve_skill.py` as a review/notes digest plus contract-regression gate that does NOT rewrite prompts or prove end-to-end improvement.
- **Learning Track Retrieval Practice**: `assets/article.template.md` and `references/zpd-protocol.md` fold answers inside `<details>` blocks and recommend turn-by-turn questioning before revealing explanations.

### Added
- **Two-Sided Evidence Tags (`supports`)**: `evidence[].supports` accepts `source | target | both | context`. Tagged `verified` bridges must cite ≥1 read-level source-side and ≥1 read-level target-side item; source-only bridges should be `plausible`. Untagged `verified` bridges get `BRG016` warn (`BRG007` error when tags show missing side).
- **Vague Disanalogy Warning (`BRG017`)** and **New-Term Waiver (`DEDUP004` / `LRN007`)**: `no_new_terms_reason` (≥20 chars) allows 0 new terms with warn instead of forcing invented jargon.
- **Online DOI/arXiv Verification (`scripts/verify_dois.py`)**: queries Crossref/arXiv on demand; distinguishes HTTP 429 rate limits / network failures (exit 2, `inconclusive: true`) from genuinely unresolved identifiers (exit 1).
- **Pre-Registered Blind A/B Evaluation**: 3-task, 6-generator, 3-independent-judge blind test of v1.2.0 lightweight briefings vs. no-skill baselines recorded in the co-creation `blind_eval/` folder (mean paired rubric delta +1.11 on 1–5 scale; limitations and prompt-templated scoring overlap explicitly disclosed).

### Fixed
- **Honest Example Labeling**: `assets/examples/job-matching/expansion.json` BR1 had two psychometric source-side references and was over-labeled `verified`; downgraded to `plausible` with explicit `supports: "source"` tags.

## [1.1.1] - 2026-12-25

### Changed
- **Renamed Skill & Research Track Code**: renamed `cognitive-boundary-expansion` to `polymath-edgewalk`（博学者的边界漫步）and updated the research track code from `CBE-5` to `EDGE-5` (`ZPD-6` unchanged).
- **Clarified Benchmark Evaluation Scope**: documented in `eval_benchmark.py`, `SKILL.md`, and `references/external-benchmarks.md` that `eval_benchmark.py` measures schema contract & rubric conformance for same-track comparisons, whereas end-to-end `without-skill` vs. `with-skill` uplift requires blind human/judge evaluation per `references/evaluation-protocol.md`.

### Fixed
- **Idempotent Self-Evolution Ingestion & Non-Colliding Provenance (`scripts/evolve_skill.py`)**: `ingest` now records a content SHA-256 fingerprint and `parent/filename` source label so re-ingesting an identical session is a safe no-op and sessions across folders no longer collide on `learning_session.json`.
- **Per-Dimension Non-Regression Gate & Exit Codes (`scripts/evolve_skill.py`)**: `verify-gate` now enforces per-dimension and per-stakeholder non-regression (`--max-dim-drop`, default `0.0`), supports `--baseline-article`, rejects cross-track comparisons, and exits with code `2` on malformed JSON or I/O errors instead of conflating crashes with gate failures (`1`).
- **Symmetric & Track-Safe Comparison (`scripts/eval_benchmark.py`)**: `--compare` now rejects cross-track comparisons (`ValueError` / exit `2`), adds `--baseline-article` for symmetric learning-track evaluation, and ignores negated disclaimers when counting overclaim hits.
- **Literature Citation Accuracy (`references/external-benchmarks.md`)**: separated Barcaui (2025, *Social Sciences & Humanities Open*, $n=85$ RCT) from Zhu et al. (2026, *Frontiers in Psychology*, dependent vs. autonomous offloading), separated Gentner (1983) structure-mapping from HeurekaBench (ICLR, AI co-scientist critic loops), and removed an unverified reference.

## [1.1.0] - 2026-12-25

### Added
- **4-Dimension Literature-Grounded Benchmark (`scripts/eval_benchmark.py`)**: evaluates Cross-Domain Association, Knowledge Expansion & Grounding, Cognitive Augmentation (Anti-Offloading / ZPD), and 4-Stakeholder Utility (Project, Agent, Harness, User), with `--compare` mode and `--self-test`.
- **Closed-Loop Self-Evolution Engine (`scripts/evolve_skill.py`)**: `ingest`, `propose`, and `verify-gate` subcommands backed by `references/self-evolution-protocol.md`.
- **External Benchmarks Reference (`references/external-benchmarks.md`)**: maps the dual-track design to ResearchBench, DiscoveryBench, LiveIdeaBench, SciMON, TutorBench, LearnLM, Maier et al. (2026), and SkillsBench.
- **Bullet-List Ledger Parsing & CJK Bigram Fuzzy Deduplication** in `scripts/learning_ledger.py`.
- **Zero-Dependency Adaptive Spaced-Repetition Scheduler** (`scripts/learning_ledger.py review`).
- **Learning-Track Scaffolding & Offline Diagnostics** (`scripts/init_session.py --track learning` and `--doctor`).
- **Open-Source Repository Structure**: `README.md`, `README.zh-CN.md`, `LICENSE` (MIT), `CONTRIBUTING.md`, `CHANGELOG.md`, and `.github/workflows/ci.yml`.

### Fixed
- Scrubbed hardcoded local absolute paths from `references/learning-ledger-schema.md` for full cross-machine portability.

## [1.0.0] - 2026-12-24

### Added
- Initial dual-track release (`EDGE-5`, originally `CBE-5`, research track and `ZPD-6` learning track) with Bohrium CLI probe, deterministic validators, report renderer, two real-world examples, and 14 unit tests.
