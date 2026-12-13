# Benchmark — baseline and per-release runs

The fixed reference app, the fixed request and the measurement protocol live in a separate repository,
`karvey-benchmark` (`BENCHMARK.md`; every run starts at its tag `baseline-app`). Each Karvey release that claims to
make the method lighter or better is measured on that same work and compared with the baseline row.

| Date | Karvey | Tokens in / out | Hours | Questions | Approvals | Gates | Defects after "done" | Tests (edge cases) | Result |
|---|---|---|---|---|---|---|---|---|---|
| — | 3.13.5 (baseline) | pending | pending | pending | pending | pending | pending | pending | pending |

## Notes per run

- **Baseline (3.13.5).** The plan named 3.13.4; 3.13.5 replaced it on 2026-12-13 with fixes only (BUG-169 and 171 in CI,
  BUG-170 in how a release proposal from older hooks is read), no change of method, so the run measures the same method. The run needs the owner in the session, because questions and
  approvals are part of what is measured; it is scheduled, not yet run.
