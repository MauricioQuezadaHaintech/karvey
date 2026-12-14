# Board — agente-karvey

**Source of truth: the owner's task tracker** (D-56). Project «Dev Sprints Método Karvey», board «Karvey 14 (3.13.5 → 4.x)», Epic **TSK-13734**. Every task lives there with owner, estimate, priority and explanation; time is logged per work block. This file only orients a cold session — if it disagrees with the tracker, the tracker wins.

## Open wave: Wave 0 · 3.13.5 (feature TSK-13735, sprint «Ola 0», 13–19 Dec)

| tracker | priority | task | state (2026-12-14) | note |
|---|---|---|---|---|
| TSK-13741 | high | Organize Karvey 14 in the tracker + record D-56 | done | |
| TSK-13744 | high | BUG-169: CI of `main` red (time limit in nested table runs) | done | 3.13.5 |
| TSK-13785 | high | BUG-171: no python 3.9 on ubuntu-latest (26.04) | done | 3.13.5 |
| TSK-13742 | high | PR #34 (BUG-170) → shipped in 3.13.5 (PR #35) | done | |
| TSK-13750 | high | Release 3.13.5 | done | installed in both accounts |
| TSK-13743 | high | Required CI checks on `main` (admins included) | done | 6 checks, enforce_admins |
| TSK-13787 | normal | BUG-172: close-external-prs stopped starting | done | `workflow_run` on the CI (PR #40); the schedule is a late fallback |
| TSK-13746 | normal | Archive the released changes (PR #37) | done | |
| TSK-13791 | normal | Archive team-adapters as a legacy record (D-57, PR #39) | done | |
| TSK-13748 | normal | Pause wave3/mockup/living-docs | done | |
| TSK-13747 | normal | Branch hygiene | done | main clone aligned with `origin/main`; PR #27 closed as superseded (BUG-52 fixed by BUG-141) |
| TSK-13749 | high | Baseline benchmark | prepared | `~/Dev/karvey-benchmark` (tag `baseline-app`, local only); **the run needs the owner in the session** |

## Waiting on the owner
- **Run the benchmark baseline** (TSK-13749) together: questions and approvals are part of what is measured. Wave 1 waits on it.
- **First-time contributors' PRs (QA-26):** close by hand (A, recommended) or allow `pull_request_target` for that workflow only (B).

## Next (Wave 1, backlog)
TSK-13789 BUG-173 (an archive PR cannot pass the prod-gate) · TSK-13784 low QA findings (QA-3, 6, 7, 9, 11, 16, 17, 24 follow-ups, QA-26 open: owner chooses manual close (A) or an event policy (B)) · Waves 1–5 (TSK-13736..13740), each "waiting on" the previous one.
