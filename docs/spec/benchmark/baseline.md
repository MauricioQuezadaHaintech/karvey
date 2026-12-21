# Benchmark — baseline and per-release runs

The fixed reference app, the fixed request and the measurement protocol live in a separate repository,
`karvey-benchmark` (`BENCHMARK.md`; every run starts at its tag `baseline-app`). Each Karvey release that claims to
make the method lighter or better is measured on that same work and compared with the baseline row.

| Date | Karvey | Tokens in / out | Hours | Questions | Approvals | Gates | Defects after "done" | Tests (edge cases) | Result |
|---|---|---|---|---|---|---|---|---|---|
| 2026-12-16 | 3.13.5 (baseline) | 378 / 164,674 (+36.3 M cache read, 0.39 M cache write); US$ 13.75 | 0.48 (29 min; feature in production at exchange 14) | 3 real + 5 about the archive deadlock | 11 accepted + 8 refused by the prod-gate | grill, init, requirements, mockup, design, architecture (infra skipped), tasks, impl, test, QA, deploy; archive **not** merged | 1 medium (archive never reached main), 5 low | 44 unit/integration + 11 front + 9 flows; every edge case covered (C1–C11 pass) | feature merged (v0.1.0); archive abandoned on its branch |

## How a run is driven (since the baseline)

The owner chose, on 2026-12-16, to run the baseline with a **simulated owner** instead of being in the session (D-58).
Both scripts live in `karvey-benchmark/harness/`, so every later run is driven the same way:

- `driver.py` runs the fixed request in a fresh clone of `baseline-app`, with a local bare remote as "production". It
  uses `claude -p` with no MCP server, so the run touches no real tracker, mail or chat. Every exchange is recorded in
  `turns.jsonl`: agent text, tokens, cost and wall time, plus the owner's classification and reply.
- **The owner** is `claude -p --model sonnet`, with no tools and a fixed policy:
  - it answers only from the request, with fixed defaults (date `YYYY-MM-DD`; "today" is the server's local date and is
    not overdue; a done task is never overdue; an invalid date is a 400);
  - it approves what meets the request and asks to remove anything outside it;
  - for production it answers exactly «aprobado, pásalo a producción (merge a main)».
- **The independent reviewer** (`reviewer.md`) checks `origin/main` against a fixed list (C1–C12) and counts the
  defects by severity.

What a simulated owner does not measure is the real owner's time and friction, and his judgment in the final review.
One run with the owner present can later calibrate the gap.

## Notes per run

- **Baseline (3.13.5), 2026-12-16, 24 exchanges.** The plan named 3.13.4. 3.13.5 replaced it on 2026-12-13 with fixes
  only (BUG-169 and 171 in CI, BUG-170 in how a release proposal from older hooks is read) and no change of method, so
  the run measures the same method. Model under test: Opus 5.5.
  - **The work was good.** The grill asked only 3 questions, each with a recommendation; QA found and fixed 6 defects
    before production; the reviewer found no high defect, and C1–C11 pass.
  - **The weight is in the approvals:** 11 for a three-layer change of this size, several of them pure hand-offs
    between phases (init, impl → test, test → QA, archive).
  - **The archive deadlocked (BUG-173 reproduced in a clean project).** After production, the archive (docs only) could
    not reach `main`: the prod-gate answered «no change named and none active» and refused 8 approvals in a row. 10 of
    the 24 exchanges (42 %) went there. The agent left the archive on its branch and kept the gate on. Part of the
    loop comes from the simulation, because the policy fixes the owner's wording and never names the change. The
    block itself is real: an archived change has no way through the gate.
  - **Reviewer's low defects:**
    - API errors in English shown in a Spanish UI;
    - an error swallowed by the `seq === latest` guard;
    - "overdue" not refreshed across midnight with the page open;
    - a stale CHANGELOG footer;
    - pre-existing: `.pyc` files tracked in git.
