# team-adapters — archived as a legacy record (D-57)

- **Released:** 3.10.0 (PR #17, 2026-09-22), 3.11.0 (PR #18), 3.11.1 (PR #19); production OK recorded retroactively
  as D-08.
- **Why "legacy":** the change predates the phase state machine. Its `spec.json` stays exactly as it was:
  - `phase: qa`;
  - mockup, design_graphic, architecture and infra neither approved nor skipped;
  - the retroactive QA (`qa/REVISION_PR_17-19_20260923.md`) generated but never approved.

  No approval or skip was recorded at archive, because those are the owner's decisions and he made none for this
  change.
- **Findings:** the remaining eight were all `emergent` and routed to the backlog (BL-07, BL-10, BL-38..43). The 17
  bugs of the retroactive QA were fixed in hotfixes 3.11.2–3.11.4 and in wave1-hardening.
- **Living spec:** its requirements (REQ-TEAM-*) were already merged into `docs/spec/specs/method/spec.md`. The
  wave1-hardening release then modified REQ-TEAM-002, 010d, 014b and 015 there.
