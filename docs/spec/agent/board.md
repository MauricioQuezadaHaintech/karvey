# Board — agente-karvey

**Source of truth: the owner's task tracker** (D-56). Project «Dev Sprints Método Karvey», board «Karvey 14 (3.13.5 → 4.x)», Epic **TSK-13734**. Every task lives there with owner, estimate, priority and explanation; time is logged per work block. This file only orients a cold session — if it disagrees with the tracker, the tracker wins.

## Open wave: Wave 0 · 3.13.5 (feature TSK-13735, sprint «Ola 0», 13–19 Dec)

| tracker | priority | task | state (2026-12-13 22:05 UTC) | note |
|---|---|---|---|---|
| TSK-13741 | high | Organize Karvey 14 in the tracker + record D-56 | done | |
| TSK-13744 | high | BUG-169: CI of `main` red (time limit in nested table runs) | done | 3.13.5 |
| TSK-13785 | high | BUG-171: no python 3.9 on ubuntu-latest (26.04) | done | 3.13.5 |
| TSK-13742 | high | PR #34 (BUG-170) → shipped in 3.13.5 (PR #35) | done | |
| TSK-13750 | high | Release 3.13.5 | done | bfcebe5, installed in both accounts |
| TSK-13743 | high | Required CI checks on `main` (admins included) | done | 6 checks, enforce_admins |
| TSK-13787 | normal | BUG-172: close-external-prs stopped starting | done | real cause: GitHub blocks pull_request_target since 2026-12-02; schedule (PR #38) |
| TSK-13746 | normal | Archive approval-by-name, project-upgrade (+ wave1-hardening, prod-gate-scope); PRs #26/#29 | done | PR #37, merged by the owner (BUG-173) |
| TSK-13748 | normal | Pause wave3/mockup/living-docs | done | |
| TSK-13747 | normal | Branch hygiene | almost | only the main clone's `main` (fb0cf9e, another session's uncommitted files) |
| TSK-13749 | high | Baseline benchmark | prepared | `~/Dev/karvey-benchmark` (tag `baseline-app`, local only); **the run needs the owner in the session** |

## Waiting on the owner
- **Run the benchmark baseline** (TSK-13749) together: questions and approvals are part of what is measured.
- **team-adapters**: archive it as a legacy record (gates never approved or skipped, retroactive QA never approved) or another exit.

## Next (Wave 1, backlog)
TSK-13789 BUG-173 (an archive PR cannot pass the prod-gate) · TSK-13784 low QA findings (QA-3, 6, 7, 9, 11, 16, 17, 24-follow-ups) · Waves 1–5 (TSK-13736..13740), each "waiting on" the previous one.
