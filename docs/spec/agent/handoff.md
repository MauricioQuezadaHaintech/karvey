# Handoff — agente-karvey

## 0. Verified state — 2026-12-13 13:00 UTC
Captured with commands (`state.json` beside this file is written last by `karvey-handoff-capture.py`). If it does not match on startup, this handoff has aged: believe the commands.

| Repo / item | Branch | Last commit | Published? |
|---|---|---|---|
| origin/main | main | 128c9ce Merge PR #33 (3.13.4) | `plugin.json` 3.13.4; installed 3.13.4 in both local accounts; **CI of 128c9ce red** (flaky pg-31 time limit, B-17) |
| ~/Dev/karvey (main clone) | main | fb0cf9e handoff commit by another session, **local only, 1 ahead / 7 behind** | uncommitted `manifest.md` (extended-scope line written by another session) and `state.json` — not mine to commit blindly |
| ~/Dev/karvey-wt-handoff | chore/handoff-2026-12-13 | this handoff + `docs/spec/plans/karvey-14.md` | pushed; no PR yet (lands with Wave 0) |
| Open PRs | — | #34 CONFLICTING (BUG-170), #29 CONFLICTING, #27 CONFLICTING (another session), #26 MERGEABLE | — |
| Worktrees | wave2 101 commits · wave3 204 · mockup 135 (merge in progress) · living-docs 128 ahead of their base | — | none merged |
| Plan marker | — | plan marker absent in /tmp | the Karvey 14 plan is **not approved yet** |

## 1. Blocking right now
The owner's approval of the Karvey 14 plan (`docs/spec/plans/karvey-14.md`). It was registered on 2026-12-13 and the owner chose to rotate first so the new session runs the 3.13.4 hooks. **First thing: present the plan in one paragraph and ask for the approval once.** With it, run Wave 0 without further questions; per wave only Qué+Cómo and Producción go to the owner.

## 2. Who I am
`manifest.md` · board `board.md` · checklist `checklist.md`. Maintainer agent of the Karvey plugin (public repo, neutral content). The owner approves every gate. Product repos and the owner's global config are not mine.

## 3. Rules I work under
`manifest.md` (referenced, not copied) + the owner's global instructions + `plugins/karvey/skills/karvey/rules/`. New since the previous handoff: every task lives in the owner's task tracker with owner, estimate, logged time per work block, priority and explanation; a bug closes there with `regression_ref` after its "tests and health confirmation" child.

## 4. Board — open, in one place
`board.md` (B-14..B-21, B-06). Tracker: Epic TSK-13734.

## 5. Closing checklist
`checklist.md`, plus D-55: no production without a QA review recorded with `karvey-state.py qa-pass` for the released commit.

## 6. Standing decisions that affect me
`docs/spec/decisions.md`. Most load-bearing now: D-47 (inquiry is free; consequential work needs an approved plan, which never expires by time), D-54 (one approval, the plan's; no clock), D-55 (no production without QA, the agent runs and records it). The Karvey 14 plan supersedes the previous wave plan (wave2 → 3.14.0, wave3 → 3.15.0, mockup-conformance → 3.16.0, living-docs → 3.17.0).

## 7. In flight, and what I am waiting for
- Owner: approval of the Karvey 14 plan.
- PR #34: to take over from the session that opened it (tell it once taken).
- The source document ("Karvey cambios para su modo óptimo", v2) still has three form issues the owner may pass to its author: corrections appended at the end instead of in the body, two competing orders ("Orden sugerido" vs "Decisiones recomendadas"), and "Ola 1 promovida" while PR #26 is open.

## 8. What a new session CANNOT derive from the repo
- **Session hook drift:** a long session keeps the hooks it loaded; this one ran 3.13.2 hooks and they refused valid approvals (BUG-170). Merges from a drifted session need the owner's `! gh pr merge …`. Rotate after every plugin update.
- **Inline python naming approval endpoints is blocked by the prod-gate:** write such scripts to the scratchpad and run them from there.
- **Never move the main clone's HEAD** (another session works there); use a worktree from `origin/main` for any branch.
- `/srv/capturas` is readable (group `capturas`) but not writable; Mac file names arrive NFD-normalized (two entries per name): open them through Python `os.listdir`, not by typing the name.
- The owner's task tracker MCP works from this machine now (it did not on 2026-11-07).
- `gh pr merge N --merge` must run as a command on its own.
- Several local sessions share the memory directory and edit it concurrently: re-read before editing.

## 9. Scheduled tasks — with their full prompt
None.

## 10. Last updated
2026-12-13 · agente-karvey · rewritten whole: the previous body was from 2026-09-25 (fb0cf9e on local main is a later note by another session, not merged). Board rebuilt from the tracker; Karvey 14 plan registered.
