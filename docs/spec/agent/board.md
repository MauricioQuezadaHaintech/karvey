# Board — agente-karvey

The owner's task tracker is the source of truth for open work (rule of 2026-11-30: every task lives there with owner, time, priority and explanation). This board mirrors it for a cold session.

| id | priority | task | state | updated | note |
|---|---|---|---|---|---|
| B-14 | high | **Karvey 14 plan** (`docs/spec/plans/karvey-14.md`): Waves 0–5, 3.13.5 → 4.x | registered; **owner approval pending** (to be given in the new session) | 2026-12-13 | tracker Epic TSK-13734; waves TSK-13735..13740; review of the source document TSK-13733 |
| B-15 | high | Wave 0 · PR #34 (BUG-170): rebase on main, fix the `[Unreleased]` owner line (`> 👤 Human owner: …`), QA + `qa-pass`, merge | todo | 2026-12-13 | PR opened by another session (11-11) at the owner's request; CONFLICTING; take it over and tell that session |
| B-16 | high | Wave 0 · require CI checks on `main` (lint, page, tests; admins included) | todo (needs plan approval: repo settings) | 2026-12-13 | today `main` requires no checks and no reviews |
| B-17 | high | Wave 0 · CI of `main` red on 128c9ce: `pg-31-destructive` took 1.03 s > 1.00 s on Python 3.9 (macOS + ubuntu) | todo — record as BUG-NN (flaky time limit) | 2026-12-13 | `test_upgrade_steps.LegacyShims.test_the_guard_tables_still_pass` |
| B-18 | medium | Wave 0 · repo order: archive approval-by-name + project-upgrade; PRs #26 (MERGEABLE) and #29 (CONFLICTING); remove merged worktrees hf2..hf5, project-upgrade; take fb0cf9e off local `main` | todo | 2026-12-13 | PR #27 belongs to another session: do not touch |
| B-19 | medium | Wave 0 · baseline: repo `karvey-benchmark` with a fixed test change (DB + API + front), run on 3.13.4, record tokens/hours/questions/approvals | todo | 2026-12-13 | before merging any wave |
| B-20 | medium | mockup-conformance: close the half-done merge (154 staged files) with a commit on its own branch, then pause | todo | 2026-12-13 | Wave 5 re-evaluates it |
| B-21 | info | wave2 → Wave 1 base; wave3 S-1/S-2 → Wave 2, rest paused; living-docs paused | decided in the plan | 2026-12-13 | |
| B-06 | low | Method page in it / ja / fr / ko — last | moved to Wave 5 | 2026-12-13 | |
