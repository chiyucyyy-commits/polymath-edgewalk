# Contributing to polymath-edgewalk

Thank you for helping improve `polymath-edgewalk` (通识探微 · 跨域格致)!

## Core Principles

1. **Zero external runtime dependencies**: all scripts in `scripts/` must run on Python 3.10+ standard library only.
2. **Mechanize before prose**: prefer deterministic validator rules, tests, or CLI helpers over adding long instructions to `SKILL.md`.
3. **No silent regressions**: every change must pass unit tests, self-tests, benchmark discrimination, and non-regression checks.
4. **License & provenance hygiene**: only contribute original code or MIT-compatible work with clear attribution; never copy code with unknown or incompatible licenses.
5. **Portability & privacy**: never commit local absolute paths, credentials, API keys, downloaded third-party papers, or `__pycache__`.

## Verification Checklist Before Opening a PR

```bash
python -B -X utf8 scripts/init_session.py --doctor
python -B -X utf8 -m unittest discover -s tests -v
python -B -X utf8 scripts/validate_exploration.py --self-test
python -B -X utf8 scripts/validate_expansion.py --self-test
python -B -X utf8 scripts/validate_learning.py --self-test
python -B -X utf8 scripts/eval_benchmark.py --self-test
python -B -X utf8 scripts/build_release.py --out dist/polymath-edgewalk.zip
```

If proposing a workflow or rubric evolution, include the `evolve_skill.py propose` / `verify-gate` evidence showing non-negative benchmark delta on paired tasks.
