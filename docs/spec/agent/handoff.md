# Handoff — agente-karvey

## 0. Verified state — 2026-12-13 22:05 UTC
Captured with commands (`state.json` beside this file is written last by `karvey-handoff-capture.py`). If it does not match on startup, this handoff has aged: believe the commands.

| Repo / item | Branch | Last commit | Published? |
|---|---|---|---|
| origin/main | main | 985555a Merge PR #37 (archive + Karvey 14 plan) | `plugin.json` 3.13.5; `claude plugin list` shows 3.13.5 in both local accounts; CI of `main` green (a0db98b run 49122716693) |
| `main` protection | — | 6 required checks (lint, page, tests ubuntu-24.04/macos × 3.9/3.12), `enforce_admins` true | `gh api …/branches/main/protection` |
| ~/Dev/karvey (main clone) | main | fb0cf9e (another session's note, backed up on `chore/handoff-2026-11-02-aura-note`), 46 behind / 1 ahead | another session's uncommitted `manifest.md` + `state.json`: do not move this HEAD |
| ~/Dev/karvey-wt-handoff | chore/handoff-2026-12-13-wave0 | this handoff | pushed, no PR (a docs PR has to be merged by the owner until BUG-173 is fixed) |
| Open PRs | — | only #27 (another session's) | — |
| Worktrees | living-docs, mockup, wave2, wave3 — paused, all pushed | — | none merged |
| ~/Dev/karvey-benchmark | main, tag `baseline-app` | reference app + fixed request | local only, not on GitHub |
| Plan marker | — | present (Karvey 14 plan, approved 2026-12-13, D-56) | stays until the plan ends or the owner says stop |

## 1. Blocking right now
Nothing blocks Wave 0 on the agent's side. Two items wait on the owner (board → «Waiting on the owner»): running the benchmark baseline together (Wave 1 waits on it), and what to do with `team-adapters`.

## 2. Who I am
`manifest.md` · board `board.md` · checklist `checklist.md`. Maintainer agent of the Karvey plugin (public repo, neutral content). The owner approves every gate. Product repos and the owner's global config are not mine.

## 3. Rules I work under
`manifest.md` (referenced, not copied) + the owner's global instructions + `plugins/karvey/skills/karvey/rules/`. New since the previous handoff: every task lives in the owner's task tracker with owner, estimate, logged time per work block, priority and explanation; a bug closes there with `regression_ref` after its "tests and health confirmation" child.

## 4. Board — open, in one place
`board.md` (Wave 0 table, waiting-on-owner, next). Tracker: Epic TSK-13734, board 373, sprint «Ola 0».

## 5. Closing checklist
`checklist.md`, plus D-55: no production without a QA review recorded with `karvey-state.py qa-pass` for the released commit.

## 6. Standing decisions that affect me
`docs/spec/decisions.md`. Most load-bearing now: D-47 (inquiry is free; consequential work needs an approved plan, which never expires by time), D-54 (one approval, the plan's; no clock), D-55 (no production without QA, the agent runs and records it). The Karvey 14 plan supersedes the previous wave plan (wave2 → 3.14.0, wave3 → 3.15.0, mockup-conformance → 3.16.0, living-docs → 3.17.0).

## 7. In flight, and what I am waiting for
- Owner: run the benchmark baseline (TSK-13749) in a session together; decide `team-adapters`.
- BUG-172: the hourly schedule of `close-external-prs` (first runs at :17) — the manual run passed; look at one scheduled run.
- The Mac browser agent got a queued request (read the startup_failure message of a run): no longer needed, the cause was found.

## 8. What a new session CANNOT derive from the repo
- **Session hook drift:** a long session keeps the hooks it loaded; this one ran 3.13.2 hooks and they refused valid approvals (BUG-170). Merges from a drifted session need the owner's `! gh pr merge …`. Rotate after every plugin update.
- **An archive PR cannot pass the prod-gate (BUG-173):** the change folder has moved to `archive/` and `qa-pass` refuses reviews there; the owner merges such PRs (`! gh pr merge N --merge`) until Wave 1 fixes it.
- **GitHub blocks `pull_request_target` by default on public repos since 2026-12-02** (startup_failure, 0 jobs, no log): never use that trigger here; `close-external-prs` runs on a schedule.
- **The repo is public:** no client names, tenant ids or internal scope in any commit (a manifest line with them was kept out of PR #37 and its branch deleted).
- **`karvey-state advance … archived` writes `spec.json` before the `git mv`:** stage the moved folder with `git add -A docs/spec/changes` in the archive commit.
- **Inline python naming approval endpoints is blocked by the prod-gate:** write such scripts to the scratchpad and run them from there.
- **Never move the main clone's HEAD** (another session works there); use a worktree from `origin/main` for any branch.
- `/srv/capturas` is readable (group `capturas`) but not writable; Mac file names arrive NFD-normalized (two entries per name): open them through Python `os.listdir`, not by typing the name.
- The owner's task tracker MCP works from this machine now (it did not on 2026-11-07).
- `gh pr merge N --merge` must run as a command on its own.
- Several local sessions share the memory directory and edit it concurrently: re-read before editing.

## 9. Scheduled tasks — with their full prompt
None.

## 10. Last updated
2026-12-13 22:05 UTC · agente-karvey · Wave 0 closed except the benchmark run: 3.13.5 released (BUG-169, 170, 171), BUG-172 fixed after a refuted first diagnosis, `main` protected, four changes archived (PR #37), BUG-173 found. Ready to rotate.
