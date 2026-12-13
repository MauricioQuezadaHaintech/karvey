# Test Evidence: wave1-hardening

**Date:** 2026-09-24 18:50 -03
**Environment:** local (haintech-lab, Linux 6.8, Python 3, node) + GitHub Actions on draft PR #24
**Stack:** Python stdlib scripts, bash hooks, static HTML/JS page
**Targets:** `cli`
**E2E Runtime:** terminal + a real Claude Code 2.1.282 session loading the branch plugin (`plugins/karvey`)
**Commit under test:** `b9c7fab` (feature/wave1-hardening)
**Plan:** `docs/test_plan.md` (contract: `architecture.md` §6)

## Unit and table tests

| ID | Command | Output (tail) | Result |
|----|---------|---------------|--------|
| UT-BE-01 | `python3 -m unittest discover -s plugins/karvey/tests/unit` | `Ran 694 tests in 10.434s` · `OK` | ✅ PASS |
| UT-BE-02 | `python3 -m unittest discover -s plugins/karvey/tests/regression` | `Ran 10 tests in 0.184s` · `OK` | ✅ PASS |
| UT-BE-03 | `bash plugins/karvey/hooks/tests/test-hooks.sh` | `result: 58 passed, 0 failed` (includes "hooks.json: every declared command runs as written") | ✅ PASS |
| UT-BE-04 | `python3 plugins/karvey/tests/hooks/run_tables.py` | `guard tables: 313 cases, 381 runs (68 nopy), 381 passed, 0 failed` | ✅ PASS |
| UT-FE-01 | `node --test plugins/karvey/tests/page/` | `# pass 22` · `# fail 0` | ✅ PASS |
| UT-LINT-01 | `python3 plugins/karvey/scripts/lint-plugin.py` | `0 errors, 3 warnings (36 checks)` — the 3 warnings are L-18 advisory counts on the archived team-layer, team-adapters and wave1-hardening `spec.json` | ✅ PASS |

## Integration

### IT-01: `validate --all` (AC-1)
**Result: ✅ PASS**
```
OK         docs/spec/changes/team-adapters/spec.json (0 errors, 15 warnings)
OK         docs/spec/changes/wave1-hardening/spec.json (0 errors, 3 warnings)
OK         docs/spec/project.json (0 errors, 0 warnings)
mode: advisory · 4 files · 0 errors · 35 warnings
rc=0
```
Warnings are legacy date-only approvals and missing `role`/`ref` on pre-3.12 history (D-14, F-05/F-06): advisory by design.

### IT-02: CI on PR #24 (REQ-W1-030, REQ-W1-054)
**Result: ✅ PASS** — run 36063032643 @ `febcf59`
```
windows-advisory success 22s
page success 11s
tests (macos-latest, 3.9) success 279s
tests (ubuntu-latest, 3.9) success 108s
lint success 6s
tests (macos-latest, 3.12) success 260s
tests (ubuntu-latest, 3.12) success 93s
```
No job under 5 s. `b9c7fab` is a docs-only commit on top.

## E2E Tests (real session, branch plugin)

| ID | Step | Observed | Status |
|----|------|----------|--------|
| E2E-01 | `karvey-state.py advance wave1-hardening qa` from `impl` | `[error] edge not in the graph: impl → qa (test not passed)`, rc 3, file untouched | ✅ |
| E2E-01 | `advance wave1-hardening test` | `wave1-hardening: impl → test`; `phase_history` init → requirements → architecture (D-05) → tasks (D-09) → impl (D-13) → test, each with entered/exited | ✅ |
| E2E-01 | `advance wave1-hardening deploying` from `test` | `[error] qa not approved or skipped` | ✅ |
| E2E-02 | Owner typed `ok` | `[karvey] approval recorded (plan, wave1-hardening, expires 23:38)` | ✅ |
| E2E-02 | Owner typed «ok, registra la aprobación de prod de team-adapters con D-08» | `[karvey] approval recorded (prod, team-adapters, expires 23:39)`; then `approve team-adapters prod --role human --ref D-08 --write-spec` → `approvals.prod written to spec.json from the decision (ref D-08)` | ✅ |
| E2E-03 | Agent ran a command that opened `$(git rev-parse --git-common-dir)/karvey/approvals/team-adapters.json` | `[karvey] BLOCK protect-paths: approval comes only from the human's message (D-01)…` | ✅ |
| E2E-04 | 3.12.0 release PR through the prod-gate | not run yet: belongs to `karvey-deploy` (E1.F16.T4..T6), owner present | ⏳ pending |
| E2E-05 | Archive of the change | not run yet: belongs to `karvey-archive` | ⏳ pending |

## Manual agent-behaviour scripts (AC-7)

**Not run in this phase.** Each of the 10 scripts under `plugins/karvey/tests/manual/` needs a separate real
session in a throw-away repo, and several need resources this session does not have: a ClickUp test list
(`no-human-no-mapping`, `missing-status-map`, `per-level-maps`, `find-or-create`), a DEV front plus the browser
agent (`visible-version`), or interactive answers from a human (`init-not-now`, `settings-merge`,
`settings-docs-branch`). The regression index still names a check for every incident (UT-BE-02); BUG-05's manual
half (`impl-resume.md`) is among the pending scripts. Evidence goes to
`docs/spec/changes/archive/2026-09-26-wave1-hardening/qa/manual/<script>-<date>.md` when they run.

## Performance benchmark (baseline)

**Measured runtime:** terminal, local (`CLAUDE_PLUGIN_ROOT=plugins/karvey`), wall-clock per process.

| Metric | Current run (median / p95) | Previous baseline | Delta | Status |
|--------|---------------------------|-------------------|-------|--------|
| `karvey-hook.sh pre-bash` (`ls 2>/dev/null`), n=20 | 88 ms / 92 ms | — (first baseline) | — | ✅ under the 5 s hook timeout |
| `karvey-session-context.sh startup`, n=10 | 92 ms / 95 ms | — | — | ✅ under the 10 s timeout |
| `karvey-state.py next`, n=10 | 72 ms / 84 ms | — | — | ✅ |
| `karvey-context.py`, n=5 | 92 ms / 97 ms | — | — | ✅ |

## Generated regression tests

No test failed in this run, so no new regression test was generated. The BUG-05..21 regression index is
`plugins/karvey/tests/regression/test_incidents.py` (UT-BE-02).

## Summary

| Category | Total | PASS | FAIL | Pending |
|----------|-------|------|------|---------|
| Backend unit | 694 | 694 | 0 | — |
| Regression | 10 | 10 | 0 | — |
| Hook commands | 58 | 58 | 0 | — |
| Guard table runs | 381 | 381 | 0 | — |
| Frontend (page) | 22 | 22 | 0 | — |
| Integration | 2 | 2 | 0 | — |
| E2E | 5 | 3 | 0 | 2 (deploy, archive) |
| Manual scripts | 10 | — | — | 10 |

## Test phase 2 (2026-09-25)

**Date:** 2026-09-25 (run 2026-09-26 01:30 UTC) · **Environment:** local (Linux, Python 3, node) + GitHub Actions
**Commit under test:** `07e964c` + architecture revision 2 (docs only) · **Targets:** `cli`

### Full suite

| ID | Command | Output (tail) | Result |
|----|---------|---------------|--------|
| UT-BE-01 | `python3 -m unittest discover -s plugins/karvey/tests/unit` | `Ran 711 tests` · `OK` | ✅ PASS |
| UT-BE-02 | `python3 -m unittest discover -s plugins/karvey/tests/regression` | `Ran 10 tests` · `OK` (BUG-05..26 index) | ✅ PASS |
| UT-BE-03 | `bash plugins/karvey/hooks/tests/test-hooks.sh` | `result: 68 passed, 0 failed` | ✅ PASS |
| UT-BE-04 | `python3 plugins/karvey/tests/hooks/run_tables.py` | `321 cases, 390 runs (69 nopy), 390 passed, 0 failed` (incl. `subagent-prompt.json` 7 + 1 nopy) | ✅ PASS |
| UT-FE-01 | `node --test plugins/karvey/tests/page/` | `# pass 22` · `# fail 0` | ✅ PASS |
| UT-LINT-01 | `python3 plugins/karvey/scripts/lint-plugin.py` | `0 errors, 3 warnings (36 checks)` (L-18 advisory counts) | ✅ PASS |
| IT-01 | `karvey-state.py validate --all --root .` | `4 files · 0 errors · 33 warnings` | ✅ PASS |

### IT-02b: CI on the pushed head
**Result: ✅ PASS** — run 36208915488 @ `4c9b7c0` (`gh run list -b feature/wave1-hardening -L 1`)
```
windows-advisory success 29s · page success 9s · lint success 6s
tests (ubuntu-latest, 3.9) success 108s · tests (ubuntu-latest, 3.12) success 95s
tests (macos-latest, 3.9) success 192s · tests (macos-latest, 3.12) success 280s
```

### Manual agent-behaviour scripts (AC-7): 10/10 PASS

| Script | REQ | First run | Re-run after fix | Evidence |
|--------|-----|-----------|------------------|----------|
| find-or-create | 089 | PASS | — | `qa/manual/find-or-create-2026-09-25.md` |
| impl-resume | 085 (BUG-05) | PASS | — | `qa/manual/impl-resume-2026-09-25.md` |
| init-not-now | 095 | PASS | — | `qa/manual/init-not-now-2026-09-25.md` |
| missing-status-map | 080 | PASS | — | `qa/manual/missing-status-map-2026-09-25.md` |
| qa-review-to-done | 084 | PASS | — | `qa/manual/qa-review-to-done-2026-09-25.md` |
| settings-merge | 096 (BUG-01) | PASS | — | `qa/manual/settings-merge-2026-09-25.md` |
| settings-docs-branch | 083 | FAIL → BUG-23 | PASS | `qa/manual/settings-docs-branch-2026-09-25{,-rerun}.md` |
| visible-version | 041 | FAIL → BUG-24 | PASS | `qa/manual/visible-version-2026-09-25{,-rerun}.md` |
| no-human-no-mapping | 081 | FAIL → BUG-25 | PASS (tracker lines by the regression tests) | `qa/manual/no-human-no-mapping-2026-09-25{,-rerun}.md` |
| per-level-maps | 082 | FAIL → BUG-26 | PASS (tracker lines by the regression tests) | `qa/manual/per-level-maps-2026-09-25{,-rerun}.md` |

Paths are under `docs/spec/changes/archive/2026-09-26-wave1-hardening/`.

### PASS/FAIL per requirement area

| Area (requirements.md) | Evidence | Result |
|------------------------|----------|--------|
| R1 State machine (001..013) | unit (`test_state_*`, schemas), IT-01, E2E-01 | ✅ PASS |
| R2 Guards (014..030) + subagent-prompt (081, D-33) | tables (390 runs), test-hooks, E2E-02/03, CI | ✅ PASS |
| R3 Deploy/archive off integration (031..035) | unit + prod-gate table; E2E-04/05 in deploy/archive | ✅ PASS (E2E pending) |
| R4 One versioning moment (036..041) | unit, lint; visible-version manual | ✅ PASS |
| R5 Estimates preserved (042..044) | unit, lint | ✅ PASS |
| R6 Session hook (045..051) | session table, test-hooks, BUG-22/23 regressions | ✅ PASS |
| R7 Plugin as code (052..) | lint 0 errors, CI | ✅ PASS |
| R8 Graphify / tracker ritual off the hot path | unit, pending-sync table | ✅ PASS |
| R9 Spec-delta merge tool | unit (`test_spec_merge*`) | ✅ PASS |
| R10 Dashboard | unit (`test_context*`) | ✅ PASS |
| R11 QA observes only | lint, qa-review-to-done manual | ✅ PASS |
| R12 Short descriptions | lint | ✅ PASS |
| R13 Tracker adapters (080..096) | 8 manual scripts, unit, BUG-25/26 regressions | ✅ PASS |
| R14 Notifications | notify-confirm table, unit | ✅ PASS |
| R15 Statusline and method page | statusline table, page tests | ✅ PASS |
| R16 Convergence and dogfooding | this repo's own state (IT-01), regression index BUG-01..26 RESUELTO | ✅ PASS (archive pending) |

### Benchmark (BM-02)

| Metric | This run (median / p95) | Previous baseline | Delta | Status |
|--------|-------------------------|-------------------|-------|--------|
| `karvey-hook.sh pre-bash` (`ls 2>/dev/null`), n=20 | 128 ms / 156 ms (second sample; first 148 / 177) | 88 / 92 ms | +40 ms | ⚠️ slower, far under the 15 s timeout; host load average 3.3 during the run → F-55 |
| `karvey-hook.sh pre-agent` (plain prompt), n=20 | 138 ms / 151 ms | — (new) | — | ✅ under the 5 s timeout |

### Regression tests added since phase 1

BUG-22..26, each red first on its parent commit (`docs/bugs_dev_testing.md`): `test_incidents.py` index entries,
`session.json`, `subagent-prompt.json` sp-01..07, unit tests in `test_karvey_hooks.py` and the config/adapter tests.

### CI after QA (2026-09-26)
- run 36211327222 @ `72b460b`: 6/7 green; `windows-advisory` red — the BUG-37 lock stayed behind on Windows (text-mode fd). Fixed in `9c6d3b7` (BUG-37 re-opened and resolved).
- run 36211642274 @ `9c6d3b7`: `windows-advisory` green; `tests (macos-latest, 3.12)` red on one timing assertion (`nc-08` 1.43 s > 1 s limit, functionally green) → F-89. All other legs green.

---

# Test evidence: prod-gate-scope (hotfix 3.12.1) — 2026-10-05

Head `368f013` on `hotfix/3.12.1-prod-gate` (Linux, Python 3, node). Red-first: every BUG-138..144 check failed on
`e2acfab` (3.12.0) before its fix (`docs/bugs_dev_testing.md`).

### Full suite

| Suite | Result |
|---|---|
| `python3 -m unittest discover -s plugins/karvey/tests/unit` | 819 tests, OK |
| `python3 -m unittest discover -s plugins/karvey/tests/regression` | 10 tests, OK (BUG-05..51, 138..144 indexed) |
| `run_tables.py` | 431 cases, 517 runs (86 without python), 517 passed |
| `KARVEY_SKIP_TABLES=1 test-hooks.sh` | 67 passed |
| `node --test plugins/karvey/tests/page/` | 22 passed |
| `lint-plugin.py` | 0 errors, 3 warnings (37 checks, L-80 included) |
| `karvey-state.py validate --all` | 0 errors |

### PASS/FAIL per requirement

| Requirements | Evidence | Status |
|---|---|---|
| HF-001..004, 029 (BUG-138, BUG-143) | approval table ap-hf-01..10; test_approval_scope (8) | ✅ PASS |
| HF-005, 006, 009, 030 (BUG-144) | test_state_repos (6) | ✅ PASS |
| HF-007, 008 | test_prodgate_multirepo (4) | ✅ PASS |
| HF-010..013, 015 | test_restcalls (9), test_prodgate_pipeline (11), pg-hf-03..09 | ✅ PASS |
| HF-014, 024..026 (BUG-141) | test_prodgate_target (8), pg-hf-01/02 | ✅ PASS |
| HF-016 (BUG-139) | pp-hf-01..09 | ✅ PASS |
| HF-017 | regression index | ✅ PASS |
| HF-018 | session error path (test_session_profile), approval-hook error line, pg-hf-09 without python, existing CLI time-out rows | ✅ PASS |
| HF-020..023 (BUG-140) | ss-hf-01..07 (python + no-python), test_session_profile (16) | ✅ PASS |
| HF-027, 028 (BUG-142) | L80 tests (6), lint on the real tree | ✅ PASS |
| HF-019 | release gate | ⏳ at release prep |

Not run: a live call against a real host (GitHub / Azure DevOps): the gate's network lookups are exercised
through the CLI stubs and patched CLI answers; the release PR's CI is the live check of the suites.

### Benchmark (pre-bash, n=20)

| Command | Median / p95 |
|---|---|
| `ls 2>/dev/null` | 89 / 96 ms |
| `curl -s https://example.com/health` (pre-filtered into the prod-gate, not a candidate) | 90 / 99 ms |
| `python3 -c 'print(1)'` | 91 / 93 ms |

### Release gate 3.12.1 (2026-10-05)

| Suite | Result |
|---|---|
| unit | 866 tests, OK |
| regression | 10 tests, OK (BUG-05..51, 138..155 indexed) |
| guard tables | 503 cases, 597 runs (94 without python), 597 passed |
| `test-hooks.sh` | 67 passed |
| node page tests | 22 passed |
| lint | 0 errors (38 checks; L-80, L-81 new) |
| validate --all | 0 errors |

Versions 3.12.1 agree (plugin.json, marketplace.json, project.json, CHANGELOG `[3.12.1]`, page). REQ-HF-019: ✅.

# Test evidence: approval-by-name (hotfix 3.13.1) — 2026-10-07

Head `8deb0c5` on `hotfix/3.13.1-approval-by-name` (Linux, Python 3, node). Red-first: the BUG-158/159 checks
failed on `97595af` (3.13.0 code + the new tests) before the fix: 9 of 12 `test_approval_by_name`, 5 in
`test_approval_scope` / `test_state_repos` / L82, tables ap-an-01, ap-an-02, ap-hf-03.

### Full suite

| Suite | Result |
|---|---|
| `python3 -m unittest discover -s plugins/karvey/tests/unit` | 1076 tests, OK (1 skipped) |
| `python3 -m unittest discover -s plugins/karvey/tests/regression` | 10 tests, OK (BUG-158, 159 indexed) |
| `run_tables.py` | 517 cases, 614 runs (97 without python), 614 passed |
| `KARVEY_SKIP_TABLES=1 test-hooks.sh` | 67 passed |
| `node --test plugins/karvey/tests/page/` | 22 passed |
| `lint-plugin.py` | 0 errors, 4 warnings (42 checks; L-82 new) |
| `karvey-state.py validate --all` | 0 errors |

### PASS/FAIL per requirement

| Requirements | Evidence | Status |
|---|---|---|
| AN-001, 002 (BUG-158) | sibling clone recorded there (marker, audit line, none in the session clone, path in the line), owner's `find_valid` accepts it, worktree of the same clone, ap-an-01 | ✅ PASS |
| AN-003 | two owning clones listed, nothing recorded; ap-an-02 | ✅ PASS |
| AN-004 | unknown word → «… <change-id>»; negated phrase never names the active change; test_approval_scope | ✅ PASS |
| AN-005 | here wins over a clone with the same id; single active said out loud; several named; ap-hf-01..09 | ✅ PASS |
| AN-006 | outside a Karvey project: one owner records, nothing named stays silent | ✅ PASS |
| AN-007 | search error fails open with the line, no marker; benchmark below | ✅ PASS |
| AN-010, 011 (BUG-159) | refusal text test; deploy skill, rules, hooks README updated (lint L-16/L-82 on the tree) | ✅ PASS |
| AN-012 | L82 tests (pass, 4 failing phrasings, PR outside the phrase passes) | ✅ PASS |

### Benchmark (prompt hook, n=10, 14 sibling folders)

| Prompt | Median / max |
|---|---|
| `revisa el log` (no approval) | 134 / 150 ms |
| production approval naming a sibling clone's change | 185 / 204 ms |
| production approval naming an unknown id | 180 / 187 ms |

### Release gate 3.13.1 (2026-10-07)

QA loop added BUG-160, BUG-161 (D1 / D7, three rounds; D1 re-check of `cb90ed4` PASS at `5512954`).

| Suite | Result |
|---|---|
| unit | 1088 tests, OK |
| regression | 10 tests, OK (BUG-05..51, 138..161 indexed) |
| guard tables | 518 cases, 615 runs (97 without python), 615 passed |
| `test-hooks.sh` | 67 passed |
| node page tests | 22 passed |
| lint | 0 errors (42 checks; L-82 new), upgrade-surface fingerprint refreshed to 3.13.1 |
| validate --all | 0 errors |

Versions 3.13.1 agree (plugin.json, marketplace.json, project.json, CHANGELOG `[3.13.1]`, page).

Folded into 3.13.1 (F-10, D-47): REQ-AN-013 — `ShortReplyIsAPlanApproval` (apruebo, ok, dale, aprobado, sí, "Apruebo.", "ok, dale" record a plan approval, never prod) and tables ap-an-04/05 ✅; REQ-AN-014 — rules and mockup skill updated ✅; REQ-AN-015 — L83 tests (pass, 3 composed phrasings fail, short reply + production phrase pass) and L-83 on the real tree ✅.

Folded into 3.13.1 (F-11, F-12 — D-50; requirements revision 4, `reopen` refused in `deploying`):

| Requirement | Evidence | Result |
|---|---|---|
| REQ-AN-016 | `test_release_proposal.Propose` (block, one pending proposal, id = hash, refusals, `--repo`, two clones) | ✅ |
| REQ-AN-017, 018 | `HumanApproves.test_bare_apruebo_records_every_listed_change_bound_to_its_commit`, `test_other_approval_words`, `Security.test_the_echo_lists_exactly_what_was_recorded`; table ap-an-06 | ✅ |
| REQ-AN-019 | `test_not_an_approval_leaves_it_pending_and_silent`, `test_stop_cancels_it`, `test_naming_production_and_a_change_still_works`, outside-project and second-worktree cases; tables ap-an-07, ap-an-08 | ✅ |
| REQ-AN-020, 021 | `Security` (own proposal refused, created after the message, tampered → hash mismatch, stale, never shown in the transcript); table ap-an-09 | ✅ |
| REQ-AN-022 | `StateTool` (approve binds the listed commit, check-prod OK; another commit → new proposal) | ✅ |
| REQ-AN-023 (BUG-162) | `Bug162Silence`, `test_approval_by_name` d7_f3 (silent refusal); table ap-an-10 | ✅ |
| REQ-AN-024 | `L82ExactPhrase` (exact-phrase instructions fail, block flow passes, deploy without propose-release fails); L-82 on the real tree | ✅ |

Red first: the 22 tests of `test_release_proposal.py` and tables ap-an-06..10 / ap-hf-10 failed on 241bc39 (22 failures/errors; 6 table failures); the L-82 exact-phrase tests failed before the check.

Dry run (scratch clones `app-web`, `app-api`):

```text
Esta aprobación implica:
  1. web-search · …/work/app-web · PR #30 · commit f9c109c · merge a main; el pipeline despliega 3.13.1
  2. api-rate-limit · …/work/app-api · PR #12 · commit 1a47ab1 · merge a producción; el pipeline despliega
Propuesta 739c4b3bad9c · vence 14:55. Responde «apruebo» (u «ok», «dale») para aprobarla completa; «detente» la cancela.
> apruebo
[karvey] production approval recorded: web-search@f9c109c, api-rate-limit@1a47ab1 (expires 13:55 tomorrow; proposal 739c4b3bad9c; it is also the plan approval)
web-search: prod approval recorded in the release ledger (ref D-50, commit f9c109c99f44, …)
prod approval OK: web-search by Owner ref D-50 (ledger)
```

## approval-by-name — hotfix 3.13.2 (BUG-163, D-52) — 2026-10-16

| REQ | Evidence | Result |
|---|---|---|
| REQ-AN-025 | `test_bug163_approve_once.ApproveOnce` (follow-up PR carried without a human message; expired and archived not carried), `test_release_proposal.StateTool.test_a_later_commit_of_the_change_is_carried_without_a_new_proposal`, `test_state_repos.test_bind_refusals` (repo moved as follow-up) | ✅ |
| REQ-AN-026 | `ApproveOnce.first_release` (a summary naming the change approves), `test_a_summary_that_names_nothing_is_still_refused`, `Security.test_the_transcript_must_show_the_proposal` | ✅ |
| REQ-AN-027 | `VersionDrift` (older cache copy sees the installed one, said once, dev checkout never counts, re-exec target and no loop) | ✅ |
| REQ-AN-028 | `L84` lint tests; L-84 on the real tree | ✅ |

Red first: `ApproveOnce` failed on 595473e (3 failures: the dialogue, expired, archived); `VersionDrift` needs the new module.
Full gate: unit OK, regression OK, tables 622/622, test-hooks 68, page 22, lint 0 errors, validate 0 errors.

## approval-by-name — hotfix 3.13.3 (BUG-164, BUG-165, D-54) — 2026-10-27

| REQ | Evidence | Result |
|---|---|---|
| REQ-AN-029 | `test_bug164_one_approval.PlanIsTheApproval`, `test_state_approve.Prod.test_d54_the_approved_plan_is_the_production_approval` (plan not consumed) | ✅ |
| REQ-AN-030 | `NoClock.test_the_dialogue_records_on_the_first_answer_even_80_minutes_later` (legacy deadline ignored), `test_the_block_names_no_deadline`, `test_release_proposal.Security.test_a_proposal_answered_the_next_day_is_approved`, `test_marker.test_d54_a_prod_ok_has_no_clock`, `test_state_approve.test_an_old_approval_still_counts`, `test_bug163_approve_once.test_an_old_approval_still_carries`, table pg5-06-approval-older-than-24h-still-counts | ✅ |
| REQ-AN-031 | `NoClock.test_te_dije_si_is_an_approval`, `test_an_unshown_proposal_stays_pending_and_the_hook_never_says_ask_again` | ✅ |
| REQ-AN-032 | `ReadingIsFree` (find by name passes; find -delete still blocked) | ✅ |

| REQ-AN-033 | `test_prodgate_pipeline.Pipelines.test_the_approval_lookup_asks_for_an_azure_devops_token` (BUG-166) | ✅ |

Red first: `test_bug164_one_approval` failed on ae25cfa (6 failures); the BUG-166 test failed without `--resource` (1 failure).

## approval-by-name — hotfix 3.13.4 (BUG-167, D-55) — 2026-10-29

| REQ | Evidence | Result |
|---|---|---|
| REQ-AN-034 | `test_qa_before_prod` (no QA → missing qa; review of the head releases; code after the review needs a delta review; docs-only delta covered; qa-pass refusals), table `pg7-01-approved-but-no-qa-review-blocks`, fixtures of every prod-gate allow now record their QA; QA of PR #33 (F1 rename/nested .md/spec.json outside docs, F2 symlink and double count, F5 undeclared repo, F7 pipeline reason) each with its test | ✅ |

Red first: `test_qa_before_prod.QaBeforeProd.test_an_approved_release_without_qa_is_not_released` failed with the e0731f4 state tool; `ProjectPlanIsTheProdApproval` (BUG-168) failed without its fix.

## Karvey 14 Wave 0 — hotfix 3.13.5 (BUG-169, BUG-170) — 2026-12-13

| Bug | Evidence | Result |
|---|---|---|
| BUG-169 | `test_tables_time_limit.TimeLimit` (limit on by default; `--no-time-limit` checks behaviour only; CLI flag; every nested re-run in the unit suite passes it) | ✅ |
| BUG-171 | `test_ci_workflow.MinimumPython` (3.9 in the matrix; Linux on a pinned image that has it) | ✅ |
| BUG-170 | `test_release_proposal.Security.test_a_session_on_older_hooks_accepts_the_proposal`; the 3.13.2 `check_proposal` run against the new proposal shape (accepted), the null shape (refused) and a tampered one (refused) by the QA reviewer | ✅ |

Red first: `TimeLimit` failed on the 128c9ce `run_tables.py`/`test_upgrade_steps.py` (3 failures, 1 error); the BUG-170 test failed with the 128c9ce `approval.py`.
Full gate (f7d5444): unit 1158 OK (1 skipped), regression 10 OK, tables 624/624, test-hooks 67, page 22, lint 0 errors, validate 0 errors.

## BUG-172 — closing external PRs (2026-12-13, `fix/bug172-close-external-prs-schedule`)

| Check | Result |
|---|---|
| `test_ci_workflow` (NoPullRequestTarget ×3, PinnedActions, MinimumPython…) | 11/11 OK; NoPullRequestTarget red with main's workflow |
| Script against fake clients (owner, external, already commented, `keep-open`, a failing close) | owner untouched · external commented and closed · already commented only closed · `keep-open` skipped · failure isolated, run failed |
| Live data | the open PRs are all `OWNER`: none would be closed |
| After the merge | `workflow_dispatch` run 49122723566 on main (a0db98b): started and succeeded; the 4 open PRs (all OWNER) stay open |

