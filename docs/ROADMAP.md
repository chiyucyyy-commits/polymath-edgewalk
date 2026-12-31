# polymath-edgewalk Roadmap

## North-Star Metrics

1. **Non-Obvious Transfer Rate**: share of transfer bridges drawn from non-cliché, cross-family, previously unseen (`seen_count == 0`) far domains with explicit disanalogies and native-concept checks.
2. **Fresh Verified Knowledge**: every run delivers at least 1 recent paper synthesis (last 24 months preferred, or explicit search-window disclosure) with 100% real DOIs/URLs and strict provenance stratification (`full_text` / `excerpt` / `abstract` / `metadata`).
3. **Cross-Session Continuity**: near-zero duplicate readings or repeated mechanism bridges across ledger-backed sessions, with steady follow-through on recorded `open_questions`.
4. **Actionable Falsifiability**: every `solve` bridge specifies falsification criteria and a sample-size-compatible minimal discriminative experiment.

## Milestones

| Phase | Goal | Status |
|---|---|---|
| v1.x | Dual-track research/learning JSON contracts, deterministic validators, offline unit tests | Completed |
| v2.0 | Rebuild around `solve` / `roam` / `weave`, 90-domain / 33-signature atlas, 4-source `paper_harvest.py`, persistent `curiosity_ledger.py`, lightweight `validate_exploration.py`, allowlist packaging & sync | Completed |
| v2.1 (Planned) | Explicit frontier digest generator (input: research themes + ledger → candidate recent papers & unconstrained far-domain draw); multi-session ledger merge utility; optional local embedding backend for semantic dedup (zero-dep default preserved) | Planned |
| v2.2 (Planned) | Public Literature-Based Discovery (LBD / Swanson ABC) & analogical retrieval benchmark harness; expanded English worked examples | Planned |

## Known Scope Boundaries

- `domain_compass.py` computes `distance_score` as a tag-Jaccard complement proxy rather than a dense embedding distance; users may pass custom domains or extend `assets/domain_atlas.json` (validated by unit tests).
- `curiosity_ledger.py` uses atomic single-writer writes (`os.replace`); concurrent sessions should write to separate session ledgers and merge afterward.
- Abstract and full-text availability depends on upstream APIs (OpenAlex, Europe PMC, Crossref, arXiv) and publisher OA policies; when paywalled or rate-limited, the protocol degrades transparently rather than extrapolating.
