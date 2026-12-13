# Board — agente-karvey

**Source of truth: the owner's task tracker** (D-56). Project «Dev Sprints Método Karvey», board «Karvey 14 (3.13.5 → 4.x)», Epic **TSK-13734**. Every task lives there with owner, estimate, priority and explanation; time is logged per work block. This file only orients a cold session — if it disagrees with the tracker, the tracker wins.

## Open wave: Wave 0 · 3.13.5 (feature TSK-13735, sprint «Ola 0», 13–19 Dec)

| tracker | priority | task | state (2026-12-13) | note |
|---|---|---|---|---|
| TSK-13741 | high | Organize Karvey 14 in the tracker + record D-56 | in progress | this session |
| TSK-13744 | high | Bug: CI of `main` red, `pg-31-destructive` 1.03 s > 1.00 s on Python 3.9 | todo | BUG-NN to assign in `docs/bugs_dev_testing.md`; blocks TSK-13743 |
| TSK-13742 | high | PR #34 (BUG-170): rebase, `[Unreleased]` owner line, QA `qa-pass`, merge, install | todo | PR opened by another session; tell it once taken |
| TSK-13743 | high | Require CI checks on `main` (admins included) | todo | waits on TSK-13744 |
| TSK-13746 | normal | Archive approval-by-name + project-upgrade; PRs #26 and #29 | todo | PR #27 is another session's: do not touch |
| TSK-13747 | normal | Branch hygiene: worktrees hf2..hf5, project-upgrade; fb0cf9e off local `main` | todo | the main clone is used by another session |
| TSK-13748 | normal | mockup-conformance: close the half-done merge on its branch; pause wave3/mockup/living-docs | todo | |
| TSK-13749 | high | Baseline: `karvey-benchmark` repo, fixed test change, run on 3.13.4 | todo | Wave 1 waits on it |
| TSK-13750 | high | Release 3.13.5 (QA, prod OK covered by the plan, merge, install verified) | todo | waits on 13742, 13743, 13744 |

Waves 1–5 (TSK-13736..13740) wait in the backlog, each "waiting on" the previous one.
