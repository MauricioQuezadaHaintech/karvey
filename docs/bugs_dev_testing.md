# Incident tracker — karvey

`BUG-NN` incidents with state history (`plugins/karvey/skills/karvey/rules/incident-tracking.md`). The
sequence never resets: read this file before adding one and continue the counter. Global index:
`docs/spec/incidents-index.md`.

Tracker: none (`project.json:management.tool = markdown`); the per-change inbox is `findings.md`.
State history times are Chile time (UTC-3), taken from the QA reports and the file timestamps of the fix.

## BUG-01 — `karvey-init --settings` created a phantom change and a real tracker Epic
- **Priority:** high
- **Detected:** 2026-09-23 · **Component:** plugins/karvey/skills/karvey-init/SKILL.md (Step 3.2, argument-hint)
- **Change / origin:** team-adapters (F-01; sources N-01, N-09; retroactive QA D7)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Run `/karvey:karvey-init --settings` in a project whose `project.json` lacks `notifications`/`management` (the command the session hook recommended). With no grill summary, Step 1 asks for the problem; any answer leads Step 2 to a change-id and Steps 6-9A to create `docs/spec/changes/<id>/`, `spec.json`, `prd.md` and an Epic in the configured tracker.

### Actual vs expected
- Actual: a phantom change and a real Epic in the team's tracker, on every run; re-running also overwrote both blocks without the current values (N-09).
- Expected: settings only; nothing created under `docs/spec/changes/` or in any tracker; current values pre-filled and merged.

### Root cause
The skill is a linear sequence 1->10 and `--settings` was only mentioned inside Step 3.2; there was no instruction to stop after it. The argument-hint (`<change-id> ... | --settings`) implied exclusivity that the steps never enforced.

### Fix
Hotfix 3.11.2, branch `hotfix/karvey-3.11.2-settings-nudge`: new **Step 0 — settings-only mode — STOP** in `karvey-init/SKILL.md` (read project.json, run Step 3.2 pre-filled with current values, merge by key keeping untouched keys, write, report, stop; never a change-id, spec.json, prd.md or tracker item). Step 3.2 points to Step 0. The session notice now says "settings only, it creates no change and nothing in any tracker".

### Regression test
`plugins/karvey/hooks/tests/test-hooks.sh`, case "notice says settings-only (BUG-01 guard)". The skill itself is agent instructions and has no executable test; the guard covers the entry point that recommended the command.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:34 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D7 (N-01, blocker) |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | no stop condition after Step 3.2 (read of SKILL.md:5,16-27,47-52,133-262) |
| 2026-09-23 18:59 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | Step 0 settings-only mode on hotfix/karvey-3.11.2-settings-nudge |
| 2026-09-23 19:01 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | test-hooks.sh 21/21 on the fix; fails against the 3.11.1 hooks |

## BUG-02 — The session-hook settings nudge fired where it should not and mis-read project.json
- **Priority:** medium
- **Detected:** 2026-09-23 · **Component:** plugins/karvey/hooks/karvey-session-context.sh (`settings_nudge`)
- **Change / origin:** team-adapters (F-02; sources S-06 = E-10 = I-04, S-05 = E-07, E-02, E-08, E-09, E-11, E-12, E-13, N-11)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
- `CLAUDE_PROJECT_DIR` = any repo with a bare `docs/spec/` (OpenAPI, RFCs, an STT study): the notice fired (60 of 64 folders measured).
- Nested layout: team root with a complete `project.json`, session in `team/repoA` with its own `docs/spec/`: "settings missing".
- `project.json` with a UTF-8 BOM: "unreadable". `[]` / `"x"`: no notice (AttributeError swallowed). `{"notifications":{},"management":{}}`: silent. No python3: silent.
- `CLAUDE_PROJECT_DIR=bare` (relative): the hook hangs (rc=124 under `timeout 3`).

### Actual vs expected
- Actual: wrong scope, wrong file, fragile parsing, a hang, and a line worded as an order to the agent ("run `/karvey:karvey-init --settings`").
- Expected: a notice only in a Karvey project, about the project root already resolved, robust to BOM / non-object / empty blocks / missing python3, never hanging, worded as information for the user.

### Root cause
`settings_nudge` treated any `docs/spec/` as a Karvey project (REQ-ADP-003 wording), always walked from `$START` ignoring `$ROOT`, only wrapped `json.load` in the `try`, used `encoding='utf-8'`, checked `isinstance(dict)` without emptiness, and copied the `dirname` loop that never reaches `/` from a relative path.

### Fix
Hotfix 3.11.2: Karvey marker required (`docs/spec/project.json` or `docs/spec/changes/`); `${ROOT:-$START}`; `utf-8-sig`; non-object and empty blocks reported; explicit "python3 not available" line; `START` normalised with `cd && pwd -P`; informational wording. Script header comment updated (E-12 header part). Not in this fix: hooks/README paragraph (BUG-16) and the REQ-ADP-003 text / startup-only emission (spec-gap F-34).

### Regression test
`plugins/karvey/hooks/tests/test-hooks.sh`, section "session-context: settings nudge (BUG-02)" (10 cases).

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:27 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D1/D2/D4 (S-05, S-06, E-02, E-07..E-13, I-04), D7 N-11 |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | reproduced in the scratchpad copies; causes above |
| 2026-09-23 18:59 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | settings_nudge rewritten on hotfix/karvey-3.11.2-settings-nudge |
| 2026-09-23 19:01 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | test-hooks.sh 21/21 on the fix; the 7 BUG-02 cases that exercise the defects fail on 3.11.1 |

## BUG-03 — An odd `resets_at` took the whole statusline down; time left was truncated
- **Priority:** medium
- **Detected:** 2026-09-23 · **Component:** plugins/karvey/hooks/karvey-statusline.sh (`_reset`)
- **Change / origin:** team-adapters (F-03; sources S-03 = E-01 = I-07, E-03, E-04)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Pipe a statusline payload whose `rate_limits.five_hour.resets_at` is milliseconds, an ISO string, `"abc"`, `1e400`, `"nan"` or `[1]`. For truncation: `resets_at = now + 5400`.

### Actual vs expected
- Actual: `⚠️ karvey statusline down (rc=1): ValueError ...` — context, limits and the TIME TO ROTATE warning disappear; past/sub-minute resets show a stale clock and `(0m)`; `now+5400` shows `1h29m`/`1h30m` depending on the second, `now+18000` shows `4h59m`.
- Expected: a decorative suffix never breaks the line; ms and ISO accepted; odd values omitted; time left rounded.

### Root cause
Only the `ZoneInfo` lookup was inside a `try`; `float(ts)` and `fromtimestamp` were not. The countdown used floor division on seconds.

### Fix
Hotfix 3.11.2: whole `_reset` body in `try/except -> ''`; string -> float or `fromisoformat`; NaN/inf rejected; `> 1e11` treated as ms; past or `> 400 d` omitted; minutes rounded, minimum `1m`. Noted in the CHANGELOG for hand-installed copies.

### Regression test
`plugins/karvey/hooks/tests/test-hooks.sh`, section "statusline: reset time (BUG-03 ...)" (9 input cases + rounding).

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:24 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D1 S-03, D2 E-01/E-03/E-04, D4 I-07 |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | reproduced; `try` scope too narrow, floor division |
| 2026-09-23 19:00 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | `_reset` rewritten on hotfix/karvey-3.11.2-settings-nudge |
| 2026-09-23 19:01 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | test-hooks.sh 21/21 on the fix; 7 BUG-03 cases fail on 3.11.1 |

## BUG-04 — The statusline debug copy used a fixed /tmp path, shared across OS users and world-readable
- **Priority:** medium
- **Detected:** 2026-09-23 · **Component:** plugins/karvey/hooks/karvey-statusline.sh (debug dump, line ~18)
- **Change / origin:** team-adapters (F-04; source S-02 — pre-existing, outside the range, but the range edited this file)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
On a multi-user Linux host with `TMPDIR` unset, run the statusline as two OS users. `/tmp/.karvey-statusline-last.json` is created by the first (mode 664) and holds its session id, transcript path and cwd; the second user's write fails silently and its error pointer references the other user's data. Reproduced live on haintech-lab (file owned by another OS user).

### Actual vs expected
- Actual: cross-user information disclosure; whoever creates the file first owns the path.
- Expected: a per-user, private debug copy.

### Root cause
`DBG="${TMPDIR:-/tmp}/.karvey-statusline-last.json"` with the default umask (CWE-377).

### Fix
Hotfix 3.11.2: `DBG="${TMPDIR:-/tmp}/.karvey-statusline-last.$(id -u).json"` written under `umask 077`; hooks/README updated.

### Regression test
`plugins/karvey/hooks/tests/test-hooks.sh`, case "debug copy is per user and mode 600". Caveat found while verifying (fixed before merge: the test now isolates TMPDIR): the case only checks the file exists with mode 600, so on a machine where an earlier run of the fixed hook left that file it passes even against the old hook (that is why the suite fails 15/21 on 3.11.1 in a used TMPDIR and 15/21 in a clean one). The test should delete the file before running the statusline; to be tightened in wave1-hardening (plugins/ was out of scope for this documentation task).

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:24 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D1 S-02, reproduced live |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fixed name + default umask |
| 2026-09-23 19:00 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | per-uid path + umask 077 on hotfix/karvey-3.11.2-settings-nudge |
| 2026-09-23 19:01 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | test-hooks.sh 21/21 on the fix; case fails on 3.11.1 in a clean TMPDIR (see caveat) |

## BUG-05 — impl decides dependencies and resume with states that no longer exist
- **Priority:** high
- **Detected:** 2026-09-23 · **Component:** plugins/karvey/skills/karvey-impl/SKILL.md:31,35-37,137,143
- **Change / origin:** team-adapters (F-07; source N-08)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Resume `karvey-impl` on a change whose [DB] tasks are done: they sit at `👀 review` (impl's new end state, and no skill moves them to `done`, F-06). The skill picks the "first pending task" and waits "until its dependent [DB] is completed".

### Actual vs expected
- Actual: "completed" read as `done` -> no [Backend] task ever starts (deadlock); an orphan `in_progress` after a crash is skipped or re-run depending on the reading; the source for "pending" (tracker, PLAN.md, tasks.md) is unstated.
- Expected: logical states only (REQ-ADP-021): next = first `todo` or orphan `in_progress`; a dependency is satisfied at `review` or `done`; one declared source for resuming, drift reported.

### Root cause
Confirmed by reading the text (a skill is agent instructions; there is no task-picker code to execute): the 3.10 rewrite changed impl's end state to `review` but left the pre-3.10 words `pending`/`completed` in the selection and dependency rules. The E1.F12 text work rewrote the selection rule (`karvey-impl/SKILL.md:39`, logical states, one declared source, drift reported) but left the two dependency bullets saying "until its dependent [DB] is completed" (F-39).

### Fix
On `feature/wave1-hardening` (F-39): the dependency bullets now read "Start a [Backend] task only when the [DB] tasks it depends on are at `review` or `done`" (same for [Frontend]); the Step 2 lead-in states the rule once (a dependency is satisfied at `review` or `done`, never only at `done`); Steps 5 and 7 no longer speak of "completed" tasks. New lint check **L-36** fails when karvey-impl's selection/dependency/resume text uses a state no skill writes (`pending`, `completed`, `finished`), waits for `done` only, or does not state the `review`-or-`done` rule.

### Regression test
L-36 (karvey-impl selects and resumes in logical states) in `plugins/karvey/scripts/lint-plugin.py`: red on `main` (5 errors: "first pending task", "next pending task", both "is completed" dependency bullets, rule not stated), green here. Unit: `plugins/karvey/tests/unit/test_lint_plugin.py` (`L36`: completed dependency, first pending task, done-only dependency, rule not stated fail; "completed" outside the rule and code blocks pass). Indexed in `plugins/karvey/tests/regression/test_incidents.py`; the agent-behaviour script `plugins/karvey/tests/manual/impl-resume.md` stays as QA evidence.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:34 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D7 N-08; raised to high with C-02/I-12 |
| 2026-09-24 08:20 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | residue at karvey-impl/SKILL.md:40-41 confirmed (F-39) |
| 2026-09-24 08:20 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | dependency bullets rewritten to `review` or `done`; L-36 added |
| 2026-09-24 08:25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | L-36 red on main (5), green here; test_lint_plugin.py L36 and test_incidents.py pass |

## BUG-06 — `project.json:management` as a legacy string breaks the `!= markdown` guards
- **Priority:** high
- **Detected:** 2026-09-23 · **Component:** plugins/karvey/skills/karvey-iterate/SKILL.md:61, karvey/rules/backlog.md:10, karvey/rules/management-adapters.md:43-47, karvey-init Step 3.2
- **Change / origin:** team-adapters (F-08; sources I-02, C-03)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
A repo whose `project.json` has `"management": "markdown"` (15 HainTech repos; `"clickup"` in qcheck-v3). Route a finding with karvey-iterate or add a backlog item.

### Actual vs expected
- Actual: `project.json:management.tool` is undefined on a string; "undefined != markdown" is true, so a Markdown-only repo is sent to "create/link the item in the tracker". init Step 3.2 re-asks from zero and does not offer the known ClickUp list.
- Expected: a legacy string is read as `{"tool": "<string>"}` (and `project.json:clickup.backlog_list_id` as `location`), init pre-fills and confirms, and the guards test "a tracker tool is resolved and it is not markdown".

### Root cause
The pre-3.10 schema never defined `project.json:management`; sessions added it ad hoc as a string. 3.10 reused the key as an object with no migration; the compatibility text in management-adapters.md describes a state project.json never had (the string lived in spec.json).

### Fix
On `feature/wave1-hardening`: `karvey-config.py resolve management` reads a legacy string as `{"tool": "<string>"}` and `project.json:clickup.backlog_list_id` as `location` (E1.F7.T2, 9c1a5cb); `karvey-state.py validate --fix` migrates the file (E1.F3.T2, aba6752); every skill and rule tests `external` from the resolver instead of `!= markdown` (E1.F12.T3, T6, T10). L-28 (E1.F10.T5, 165795e) forbids the `!= markdown` test.

### Regression test
L-28 (no `!= markdown` test, no direct `clickup.backlog_list_id` read) fails on `main` (14 errors) and passes on this branch; unit: `plugins/karvey/tests/unit/test_config_resolve.py` (`LegacyShapes`: string, `none`, clickup string with `backlog_list_id`; `LegacyProjectFixtures.test_resolve_management` over the anonymised project.json fixtures) and `plugins/karvey/tests/unit/test_state_fix.py` (`Management.test_project_string`, `Management.test_spec_none_to_markdown_and_string_kept`). `plugins/karvey/tests/regression/test_incidents.py` (E1.F14.T3) indexes it and fails if a named check disappears.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:28 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D4 I-02, D3 C-03 |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | 16 files measured; schema collision confirmed against ffb6df9 project-config.md |
| 2026-09-24 04:09 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | resolver `karvey-config.py resolve management` reads a string as `{"tool": …}` and `clickup.backlog_list_id` as `location` (E1.F7.T2, 9c1a5cb); `validate --fix` migrates it (E1.F3.T2, aba6752); the `!= markdown` tests replaced by `external` in iterate, backlog, management-adapters and init (E1.F12.T3/T6/T10, 481503c, 122223d, 43e6f7d) |
| 2026-09-24 04:44 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | L-28 red on main (14), green here; test_config_resolve.py and test_state_fix.py pass; test_incidents.py 10/10 |

## BUG-07 — README and plugin.json still describe ClickUp as the tracker
- **Priority:** medium
- **Detected:** 2026-09-23 · **Component:** README.md:52,117-119; plugins/karvey/.claude-plugin/plugin.json:4
- **Change / origin:** team-adapters (F-09; sources C-05, C-06)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Read README:52 ("Epic (ClickUp) or PLAN.md"), :117-119 and the plugin.json description ("discovery backlog (Markdown + ClickUp)").

### Actual vs expected
- Actual: public text says ClickUp; README:95-99 and the rules say "the team's tracker".
- Expected: "the team's tracker" everywhere.

### Root cause
The 3.10 sweep replaced ClickUp wording in skills and rules but not in README and plugin.json.

### Fix
On `feature/wave1-hardening`, E1.F12.T11 (842f8b8): README.md, plugins/karvey/README.md and the plugin.json / marketplace.json descriptions name the team's configured tracker; ClickUp appears only as one option.

### Regression test
L-31 (README and plugin.json present the tracker as the team's configured one; E1.F10.T6, 2bed707): 5 errors on `main`, 0 on this branch. `plugins/karvey/tests/regression/test_incidents.py` (E1.F14.T3) indexes it and fails if a named check disappears.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:28 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D3 C-05/C-06 |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | lines located |
| 2026-09-24 04:07 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | README.md and plugin.json descriptions present the team's configured tracker (E1.F12.T11, 842f8b8) |
| 2026-09-24 04:44 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | L-31 red on main (5), green here; test_incidents.py 10/10 |

## BUG-08 — An invalid `KARVEY_TZ` silently falls back to the system zone
- **Priority:** low
- **Detected:** 2026-09-23 · **Component:** plugins/karvey/hooks/karvey-statusline.sh (`_reset`, zone lookup)
- **Change / origin:** team-adapters (F-22; sources S-04 = E-05)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`KARVEY_TZ=Mars/Olympus` (or a typo) and a valid `resets_at`.

### Actual vs expected
- Actual: the system-zone time with no hint (still true after hotfix 3.11.2).
- Expected: fallback with a visible marker, e.g. `↻18:52 (TZ?)`; the zone computed once.

### Root cause
`except Exception: tz = None` with no signal. Security side verified: `zoneinfo` rejects traversal; the value never reaches a shell.

### Fix
On `feature/wave1-hardening`, E1.F11.T1 (9165be1): `karvey-statusline.sh` falls back to the system zone with a visible `(TZ?)` marker and computes the zone once.

### Regression test
`plugins/karvey/tests/hooks/tables/statusline.json` cases `statusline-01-valid-tz-no-marker`, `statusline-02-invalid-tz-marked`, `statusline-03-no-tz-no-marker` (run by `run_tables.py` and `test-hooks.sh`). `statusline-02` fails with the `main` statusline script and passes on this branch. `plugins/karvey/tests/regression/test_incidents.py` (E1.F14.T3) indexes it and fails if a named check disappears.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:24 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D1 S-04, D2 E-05 |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | silent except branch |
| 2026-09-24 02:53 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | statusline marks an invalid zone `(TZ?)`, zone computed once (E1.F11.T1, 9165be1) |
| 2026-09-24 04:44 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | statusline.json 8/8; statusline-02 fails against the main script; test_incidents.py 10/10 |

## BUG-09 — Stray separator when only the 7-day window is present
- **Priority:** low
- **Detected:** 2026-09-23 · **Component:** plugins/karvey/hooks/karvey-statusline.sh (limit line)
- **Change / origin:** team-adapters (F-23; source E-06)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`rate_limits` with only `seven_day`.

### Actual vs expected
- Actual: `limit · 7d 29% ↻Thu 17:23 (1d0h)`.
- Expected: `limit 7d 29% ...`.

### Root cause
The ` · ` prefix is hard-coded on the 7-day part instead of joining the present windows.

### Fix
On `feature/wave1-hardening`, E1.F11.T1 (9165be1): the limit parts are collected and joined with `' · '`, so a lone 7-day window has no leading separator.

### Regression test
`plugins/karvey/tests/hooks/tables/statusline.json` cases `statusline-04-only-7d-no-leading-separator`, `statusline-05-both-windows-one-separator`, `statusline-06-only-5h`. `statusline-04` fails with the `main` statusline script (`limit ·`) and passes on this branch. `plugins/karvey/tests/regression/test_incidents.py` (E1.F14.T3) indexes it and fails if a named check disappears.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:27 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D2 E-06 |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | still present after hotfix 3.11.2 |
| 2026-09-24 02:53 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | statusline joins the present windows with ' · ' (E1.F11.T1, 9165be1) |
| 2026-09-24 04:44 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | statusline.json 8/8; statusline-04 fails against the main script; test_incidents.py 10/10 |

## BUG-10 — `docs/karvey.html`: a malformed hash throws `URIError` before the language switch binds
- **Priority:** low
- **Detected:** 2026-09-23 · **Component:** docs/karvey.html (`mapHash`, `decodeURIComponent`)
- **Change / origin:** team-adapters (F-24; sources S-07 = E-15)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Open `karvey.html?lang=es#%E0%A4%A`, then click DE.

### Actual vs expected
- Actual: `Uncaught URIError: URI malformed`; the switcher handlers are never attached; the click falls back to a full reload and the section is lost. No XSS.
- Expected: a malformed hash is ignored.

### Root cause
`decodeURIComponent` without `try/catch`, called before `switcher.forEach`.

### Fix
On `feature/wave1-hardening`, E1.F11.T2 (9f0e1d9): the page script is split into pure functions; `safeDecodeHash` returns null on a malformed hash, and `init` binds the switch regardless.

### Regression test
`plugins/karvey/tests/page/test_page.mjs`: "safeDecodeHash returns null for a malformed or empty hash, never throws (BUG-10)" and "init with a malformed hash still binds the switch; DE changes language with no reload (BUG-10, REQ-W1-102)" (`node --test plugins/karvey/tests/page/`). Against the `main` page the file fails: the script has none of these functions. `plugins/karvey/tests/regression/test_incidents.py` (E1.F14.T3) indexes it and fails if a named check disappears.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:24 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D1 S-07, D2 E-15 (reproduced in node / jsdom) |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | unguarded decode |
| 2026-09-24 02:57 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | `safeDecodeHash` never throws; the switch binds first (E1.F11.T2, 9f0e1d9) |
| 2026-09-24 04:44 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | node --test 22/22; fails against the main page; test_incidents.py 10/10 |

## BUG-11 — An invalid `?lang=` saves the browser language as the viewer's choice
- **Priority:** low
- **Detected:** 2026-09-23 · **Component:** docs/karvey.html (main script `remember` test vs early pick)
- **Change / origin:** team-adapters (F-25; source E-14)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
jsdom with `?lang=xx` and navigator `es`; `?lang=es-CL` and navigator `de`.

### Actual vs expected
- Actual: es / de shown and saved to `localStorage['karvey-lang']`, a language the viewer never chose; `es-CL` ignored silently.
- Expected: remember only a valid URL value; optionally accept `xx-YY` by its first 2 letters in both scripts.

### Root cause
The main script's `/[?&]lang=/` is looser than the early script's `[a-zA-Z]{2}(?:&|$)`.

### Fix
On `feature/wave1-hardening`, E1.F11.T2 (9f0e1d9): one language rule (`langOf`, `pickLang`) in both scripts; an invalid `?lang=` is ignored and nothing is saved; `xx-YY` is read by its first two letters.

### Regression test
`plugins/karvey/tests/page/test_page.mjs`: "pickLang: a ?lang= link is one-off when a choice was saved (BUG-11, REQ-W1-103)", "pickLang: an invalid ?lang= is ignored and nothing is saved; the browser rule applies", "init: ?lang=xx saves nothing (BUG-11)", and "the early head script follows the same language rule". `plugins/karvey/tests/regression/test_incidents.py` (E1.F14.T3) indexes it and fails if a named check disappears.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:27 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D2 E-14 |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | regex mismatch between the two scripts |
| 2026-09-24 02:57 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | `pickLang`: only a valid `?lang=` is remembered, and only when nothing was saved (E1.F11.T2, 9f0e1d9) |
| 2026-09-24 04:44 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | node --test 22/22; fails against the main page; test_incidents.py 10/10 |

## BUG-12 — Switching language drops the other query parameters
- **Priority:** low
- **Detected:** 2026-09-23 · **Component:** docs/karvey.html (switcher `replaceState`)
- **Change / origin:** team-adapters (F-26; source E-16)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Open `?foo=1&lang=es`, click DE.

### Actual vs expected
- Actual: URL becomes `?lang=de`.
- Expected: `?foo=1&lang=de`.

### Root cause
The URL is rebuilt as `'?lang=' + req` instead of editing `URLSearchParams`.

### Fix
On `feature/wave1-hardening`, E1.F11.T2 (9f0e1d9): `withLang` changes only the `lang` parameter and keeps the others.

### Regression test
`plugins/karvey/tests/page/test_page.mjs`: "withLang changes only lang and keeps the other parameters (BUG-12, REQ-W1-104)" and "init: switching keeps the other query parameters (BUG-12)". `plugins/karvey/tests/regression/test_incidents.py` (E1.F14.T3) indexes it and fails if a named check disappears.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:27 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D2 E-16 |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | query string rebuilt from scratch |
| 2026-09-24 02:57 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | `withLang` edits only `lang` in `URLSearchParams` (E1.F11.T2, 9f0e1d9) |
| 2026-09-24 04:44 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | node --test 22/22; fails against the main page; test_incidents.py 10/10 |

## BUG-13 — No `hashchange` handling on the method page
- **Priority:** low
- **Detected:** 2026-09-23 · **Component:** docs/karvey.html (hash mapping at load only)
- **Change / origin:** team-adapters (F-27; source E-18)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
With es shown, paste or click `#en-foo` in the same document.

### Actual vs expected
- Actual: no scroll; the target is in a hidden block.
- Expected: the same `mapHash` + `replaceState` + jump logic as at load.

### Root cause
The mapping runs only once at load; there is no `hashchange` listener.

### Fix
On `feature/wave1-hardening`, E1.F11.T2 (9f0e1d9): `init` binds `hashchange` and reuses `hashToBlock` + `replaceState` + jump.

### Regression test
`plugins/karvey/tests/page/test_page.mjs`: "init binds hashchange and jumps to the shown block (BUG-13, REQ-W1-105)" and "hashchange to a hash with no equivalent stays put without error". `plugins/karvey/tests/regression/test_incidents.py` (E1.F14.T3) indexes it and fails if a named check disappears.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:27 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D2 E-18 |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | missing listener |
| 2026-09-24 02:57 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | `init` binds `hashchange` to the same mapping as at load (E1.F11.T2, 9f0e1d9) |
| 2026-09-24 04:44 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | node --test 22/22; fails against the main page; test_incidents.py 10/10 |

## BUG-14 — Without JS the language switch is shown but does nothing
- **Priority:** low
- **Detected:** 2026-09-23 · **Component:** docs/karvey.html (CSS blocks ~105-112, switch links ~309-315)
- **Change / origin:** team-adapters (F-28; source N-12)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Disable JavaScript, click ES.

### Actual vs expected
- Actual: reloads with `?lang=es`, still English, EN still marked current.
- Expected: the control hidden without JS (`html:not([data-lang]) .langs{display:none}`) or a `<noscript>` note. English without JS (REQ-ADP-031) is already met.

### Root cause
Language selection depends on JS setting `data-lang`; the links are always rendered.

### Fix
On `feature/wave1-hardening`, E1.F11.T2 (9f0e1d9): the switch links sit in a container hidden by CSS until the scripts add the `js` class to `<html>`; English still renders without JS.

### Regression test
`plugins/karvey/tests/unit/test_page_static.py` (`NoInertSwitch`: `test_switch_links_are_inside_a_hidden_container`, `test_css_hides_the_switch_until_js`, `test_scripts_add_the_js_class`; 3 failures against the `main` page) and `plugins/karvey/tests/page/test_page.mjs` "init shows the switch (hidden without JS, BUG-14) and marks html.js". `plugins/karvey/tests/regression/test_incidents.py` (E1.F14.T3) indexes it and fails if a named check disappears.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:34 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D7 N-12 |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | control rendered without its JS dependency |
| 2026-09-24 02:57 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | switch hidden until the script sets `html.js` (E1.F11.T2, 9f0e1d9) |
| 2026-09-24 04:44 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | test_page_static.py 10/10 here, 3 failures against the main page; node --test 22/22; test_incidents.py 10/10 |

## BUG-15 — `clickup-sync-guard` hook referenced but nothing installs it
- **Priority:** low
- **Detected:** 2026-09-23 · **Component:** plugins/karvey/skills/karvey/rules/phase-close.md:41
- **Change / origin:** team-adapters (F-29; source C-10)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Read phase-close.md:41; `karvey-guard` manages only git-flow and plan-gate; `hooks/` has no such script.

### Actual vs expected
- Actual: the rule promises a hook that does not exist (the diff edited the line to add "tracker-agnostic" instead of resolving it).
- Expected: rename to `tracker-sync-guard` and mark it described-only, or drop the sentence.

### Root cause
Leftover reference to a planned hook.

### Fix
On `feature/wave1-hardening`: the sentence is gone from `rules/phase-close.md` (E1.F12.T10, 43e6f7d); `hooks/README.md` names `clickup-sync-guard` / `standards-guard` only as not shipped (E1.F12.T11, 842f8b8).

### Regression test
L-15 (every hook named in skills or rules exists in hooks.json or the dispatcher and has guard-table cases; E1.F10.T4, 91758e0): it reports `phase-close.md:41 … clickup-sync-guard is cited but the plugin does not ship it` on `main` (9 errors) and 0 on this branch. `plugins/karvey/tests/regression/test_incidents.py` (E1.F14.T3) indexes it and fails if a named check disappears.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:28 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D3 C-10 |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | no installer anywhere in the plugin |
| 2026-09-24 04:09 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | phase-close.md no longer promises `clickup-sync-guard`; hooks/README names it as not shipped (E1.F12.T10/T11, 43e6f7d, 842f8b8) |
| 2026-09-24 04:44 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | L-15 red on main (9, incl. phase-close.md:41), green here; test_incidents.py 10/10 |

## BUG-16 — hooks/README says the session hook prints nothing without team/agent files
- **Priority:** low
- **Detected:** 2026-09-23 · **Component:** plugins/karvey/hooks/README.md:18-19
- **Change / origin:** team-adapters (F-30; sources C-18, E-12 README part)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Read hooks/README.md:18-19 ("With none of them it prints nothing and exits 0.") and run the hook in a Karvey project without settings.

### Actual vs expected
- Actual: README says nothing is printed; the hook prints the one-line settings notice. Still true after hotfix 3.11.2 (only the script header was updated).
- Expected: "...except, inside a Karvey project lacking team settings, a one-line notice."

### Root cause
The 3.10 diff touched hooks/README but not this paragraph.

### Fix
Text fixed in hotfix 3.11.2 (hooks/README.md states the Karvey-project exception). On `feature/wave1-hardening`, E1.F12.T11 (842f8b8) anchors every behaviour promise of hooks/README.md to a guard-table case (`<!-- guard-case: ID -->`).

### Regression test
L-16 (every behaviour promise in rules/enforcement.md and hooks/README.md carries a guard-case anchor whose table case matches; E1.F10.T4, 91758e0): 18 errors on `main`, 0 on this branch; `plugins/karvey/tests/hooks/tables/session.json` cases `ss-13-empty-notifications-startup-one-line`, `ss-15-bare-openapi-under-karvey-parent-silent`, `ss-20-non-karvey-dir-silent` prove the behaviour the README now states. `plugins/karvey/tests/regression/test_incidents.py` (E1.F14.T3) indexes it and fails if a named check disappears.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:27 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D2 E-12, D3 C-18 |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | confirmed on the 3.11.2 working tree |
| 2026-09-23 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fixed in hotfix 3.11.2: hooks/README.md now states the Karvey-project exception; stays EN FIX until the wave1 plugin linter checks docs vs hook behaviour (no automated regression test yet) |
| 2026-09-24 04:44 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | L-16 red on main (18), green here; session.json 23/23; test_incidents.py 10/10 |

## BUG-17 — 3.11.1 release docs incomplete (CHANGELOG without "Why"; page history stops at 3.11.0)
- **Priority:** low
- **Detected:** 2026-09-23 · **Component:** CHANGELOG.md ([3.11.1]); docs/karvey.html (version history, 5 blocks)
- **Change / origin:** team-adapters (F-31; sources D6, C-21)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
At e3bc6f3: the [3.11.1] CHANGELOG entry has no "Why" section (policy `changelog-policy.md`); the page is stamped v3.11.1 but its history tops at 3.11.0 with `class="now"`.

### Actual vs expected
- Actual: incomplete release documentation for 3.11.1.
- Expected: every entry with its "Why"; the page history in step with the badge.

### Root cause
No automated check ties the CHANGELOG sections and the page history to the version bump.

### Fix
Docs fixed in hotfix 3.11.2 ("Why" added to [3.11.1]; page history in the 5 languages). The missing check is L-13 on `feature/wave1-hardening` (E1.F10.T3, 20d84b6).

### Regression test
L-13 (the top CHANGELOG release has a "Why" section and docs/karvey.html lists that version as current in every language block): 6 errors at e3bc6f3 (3.11.1, page marks 3.11.0 as current), 0 on this branch. `plugins/karvey/tests/regression/test_incidents.py` (E1.F14.T3) indexes it and fails if a named check disappears.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 17:28 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | retroactive QA D3 C-21; D6 by the orchestrator |
| 2026-09-23 17:40 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | no release-doc check |
| 2026-09-23 19:01 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fixed in CHANGELOG.md and docs/karvey.html on hotfix/karvey-3.11.2-settings-nudge; awaiting a regression check |
| 2026-09-24 04:44 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | L-13 red at 3.11.1 e3bc6f3 (6), green here; test_incidents.py 10/10 |

## BUG-18 — SessionStart hook never ran: `${CLAUDE_PLUGIN_ROOT}` inside single quotes
- **Priority:** high
- **Detected:** 2026-09-23 · **Component:** plugins/karvey/hooks/hooks.json
- **Change / origin:** team-layer (3.8.0, commit 76905fa) — reported by agente-kloketen (paautin-kloketen), relayed at the owner's request
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`CLAUDE_PLUGIN_ROOT=<plugin> bash -c "bash '\${CLAUDE_PLUGIN_ROOT}/hooks/karvey-session-context.sh'"` → `No such file or directory`, rc 127. Every session start showed `SessionStart:startup hook error`.

### Actual vs expected
- Actual: the command in hooks.json wrapped the placeholder in single quotes; bash does not expand it and Claude Code 2.1.281 does not substitute it in the text, so the script never ran — no handoff reinjection, no drift check, no settings notice, since 3.8.0.
- Expected: the hook runs on startup / resume / compact / clear.

### Root cause
Quoting: single quotes suppress expansion. The CLI's own guidance is to wrap the placeholder in double quotes. The 3.11.2 tests executed the script directly, never the `command` as declared, so they could not see it.

### Fix
`"command": "bash \"${CLAUDE_PLUGIN_ROOT}/hooks/karvey-session-context.sh\""` (double quotes; paths with spaces stay one word).

### Regression test
`plugins/karvey/hooks/tests/test-hooks.sh`, section "hooks.json: the declared command runs as written" — extracts the command from hooks.json and runs it with `bash -c`, plus a path with spaces. Fails on 3.11.2, passes on 3.11.3.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 | DETECTADO | agente-kloketen / Claude | reported with repro; local patch applied on the owner's OK in the plugin cache only |
| 2026-09-23 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | reproduced: rc 127 with single quotes, rc 0 with double |
| 2026-09-23 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | hotfix/karvey-3.11.3-session-hook |
| 2026-09-23 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | 3.11.3 + regression test |

## BUG-19 — team.json inside the repo: the hook resolved a profile path that does not exist
- **Priority:** high
- **Detected:** 2026-09-23 · **Component:** plugins/karvey/hooks/karvey-session-context.sh (profile resolution)
- **Change / origin:** team-layer (3.8.0) — reported by agente-kloketen (paautin-kloketen)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Repo with `docs/spec/team.json` = `{"ops_repo": "<this repo>", "roles": {"<this repo>": "ceo"}}` and the files `karvey-checkpoint save` writes: `docs/spec/agents/ceo/{handoff,manifest,manifest-compact,checklist}.md`, `state.json`, `docs/spec/board/ceo.md`.

### Actual vs expected
- Actual: `PROFILE=$ROOT/$OPS/agents/$ROLE` → `<repo>/<repo>/agents/ceo`, which does not exist; nothing reinjected and nothing said. The role came out `ceo` only by default (TOP empty at the root); `manifest-compact` was looked for in `$PROFILE/..`.
- Expected: the same layout the save writes; a clear message when the profile or handoff is missing.

### Root cause
The hook only knew the sibling-ops-repo layout; `karvey-checkpoint` and `rules/team.md` did not state the in-repo layout, so save and hook diverged.

### Fix
`OPSDIR` = `$ROOT/$OPS` when it is a sibling repo that exists, else the folder holding `team.json` (`docs/spec/`); role looked up by the root's own name when the session starts at the root; `manifest-compact` looked for inside the profile first; explicit messages for a missing profile or handoff. `karvey-checkpoint` and `rules/team.md` now document both layouts.

### Regression test
`plugins/karvey/hooks/tests/test-hooks.sh`, section "team.json inside the repo" (in-repo profile, reinjection, role at root, missing handoff said, sibling layout still works). Fails on 3.11.2, passes on 3.11.3. Verified read-only against the real paautin-kloketen layout.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 | DETECTADO | agente-kloketen / Claude | session started without identity; restore found no handoff |
| 2026-09-23 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | reproduced against paautin-kloketen (read-only) |
| 2026-09-23 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | hotfix/karvey-3.11.3-session-hook |
| 2026-09-23 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | 3.11.3 + regression test |

## BUG-20 — False "NOT FOUND" drift when state.json names the repo itself
- **Priority:** medium
- **Detected:** 2026-09-23 · **Component:** plugins/karvey/hooks/karvey-session-context.sh (live state vs handoff)
- **Change / origin:** team-layer (3.8.0) — residue of BUG-19, reported by agente-kloketen after verifying 3.11.3
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
In-repo team layout; `state.json` `repos[].path = "<repo name>"` (as the save writes it) → the hook resolved `$ROOT/<repo name>`.

### Actual vs expected
- Actual: `<repo>: NOT FOUND at <repo>/<repo> — the handoff describes a tree that is not here` on every session start, a false "your handoff aged" alarm in the section that exists to detect real drift.
- Expected: the repo is found and branch / commit / uncommitted are compared.

### Root cause
same class as BUG-19: the state comparison only knew the sibling layout (`$ROOT/<path>`).

### Fix
a path equal to the root's own name, `.` or empty resolves to `$ROOT` (the joined path is still tried as a fallback).

### Regression test
`plugins/karvey/hooks/tests/test-hooks.sh`, section "state.json paths (BUG-20) and worktrees (BUG-21)" — fails on 3.11.3, passes on 3.11.4.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 | DETECTADO | agente-kloketen / Claude | measured on paautin-kloketen with 3.11.3 |
| 2026-09-23 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | reproduced in a fixture |
| 2026-09-23 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | hotfix/karvey-3.11.4-state-paths |
| 2026-09-23 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | 3.11.4 + regression test; verified read-only against paautin-kloketen |

## BUG-21 — Git worktrees reported as NOT FOUND in the live-state comparison
- **Priority:** medium
- **Detected:** 2026-09-23 · **Component:** plugins/karvey/hooks/karvey-session-context.sh (live state vs handoff)
- **Change / origin:** team-layer (3.8.0) — finding F-01 of the wave1-hardening architecture
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
A handoff whose `repos[].path` is a git worktree (it has a `.git` file, not a `.git/` directory).

### Actual vs expected
- Actual: `NOT FOUND` for every worktree, although the tree exists.
- Expected: the worktree is recognised as a repo.

### Root cause
the hook tested `os.path.isdir(<repo>/.git)`.

### Fix
ask git: `git -C <path> rev-parse --git-dir`.

### Regression test
`plugins/karvey/hooks/tests/test-hooks.sh`, section "state.json paths (BUG-20) and worktrees (BUG-21)" — fails on 3.11.3, passes on 3.11.4.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-23 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | architecture review of wave1-hardening (F-01) |
| 2026-09-23 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | reproduced in a fixture |
| 2026-09-23 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | hotfix/karvey-3.11.4-state-paths |
| 2026-09-23 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | 3.11.4 + regression test; verified read-only against paautin-kloketen |

## BUG-22 — Committing state.json after a save is reported as drift
- **Priority:** medium
- **Detected:** 2026-09-24 · **Component:** plugins/karvey/hooks/karvey-session-context.sh (live state vs handoff)
- **Change / origin:** wave1-hardening — finding F-40 (checkpoint dogfood); seen again on this session's start (`c793a5f -> 1dbd98e · uncommitted 1 -> 0`)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
A profile inside the repo it measures (`docs/spec/agent/`). `karvey-checkpoint save`: commit the handoff, run `karvey-handoff-capture.py`, then commit `state.json`. Start a new session.

### Actual vs expected
- Actual: `karvey: DRIFT — commit X -> Y · uncommitted 1 -> 0`, and the session is told the handoff has aged.
- Expected: `matches (…; profile-only commits since the save)` when the only commits since the save touch the profile's own files.

### Root cause
The capture records HEAD and the uncommitted count before `state.json` is committed; the comparison checks commit and count for equality, so the commit that stores `state.json` itself always reads as drift.

### Fix
Architecture §1.4 revision 1 (D-19): a changed commit matches when the recorded commit is an ancestor of HEAD and every path in `git log <recorded>..HEAD` is a profile file; then a lower uncommitted count also matches. Task E1.F17.T1.

### Regression test
`plugins/karvey/hooks/tests/test-hooks.sh`, section "session-context: profile-only commits since the save (BUG-22)": four cases (state.json alone → matches; state.json plus another file → DRIFT; amended, non-descendant HEAD → DRIFT; higher uncommitted count → DRIFT), each run on the python path (`karvey_hooks.live_state` → `livestate.profile_only_since`) and on the degraded path's live-state block. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-24 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-40, first agente-karvey save (da3d70a → cb3946e) |
| 2026-09-24 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate (D-19): cause read in the hook's live-state block |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | E1.F17.T1 (D-21): profile-only commits since the save match on both the python and the degraded path; case 1 red before the fix, cases 2-4 guard against over-matching |

## BUG-23 — Settings notice ignores the production line when integration lacks the settings
- **Priority:** medium
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey_lib/karvey_hooks.py (`settings_notice`), plugins/karvey/scripts/karvey-config.py (`Settings.remote`)
- **Change / origin:** wave1-hardening — finding F-50 (manual script `settings-docs-branch.md`, E1.F17.T3)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`branch_flow {integration: dev, production: main}`. Settings committed on a docs branch and merged to `main` (pushed), not yet on `dev`. A worktree made from the older commit, whose `project.json` has neither block. Start a session there.

### Actual vs expected
- Actual: `Karvey (info): team settings not set (notifications + management)`; `karvey-config.py resolve management` falls back to `markdown` (source `default`).
- Expected: no settings notice, and `resolve` returns the settings with source `origin/main`: REQ-W1-083 says the reviewed line counts before "missing".

### Root cause
`karvey_hooks.py:526-532` (before the fix) looked at `origin/{integration}` and then `origin/HEAD`, but the loop ended with `break` at the first readable `project.json`, so a readable `origin/dev` without the settings ended the lookup; `origin/{production}` was never a candidate, and `origin/HEAD` does not exist in a clone whose remote was added by hand. `karvey-config.py:104-118` (`Settings.remote`) read only `origin/{integration}`. The requirement names `origin/{integration}`, the manual script `origin/main`: the code read one line and stopped. Latent since E1.F6.T2 / E1.F7.T2; every earlier test used `integration = production = main`.

### Fix
`project.settings_lines(project, root)` gives the reviewed lines in order: `origin/{integration}`, `origin/{production}`, then `origin/HEAD`, deduplicated and checked with `safe_values.check_branch`. The session notice reads each and stays silent when any has both blocks (no `break`); `karvey-config.py` `Settings.remotes()` returns every readable line and `block(key)` takes the first line that has the key (source `origin/<line>`). Settled: both lines count (integration first). `management-adapters.md` resolution order, `karvey-init` Step 3 and `hooks/README.md` say so.

### Regression test
`plugins/karvey/tests/hooks/tables/session.json` case `ss-24-settings-on-origin-production-not-integration-silent` (integration `dev` readable without the settings, production `main` with them → silent) and `plugins/karvey/tests/unit/test_config_resolve.py` `OriginProductionFallback` (`resolve` source `origin/main`; `settings_notice` None; notice still printed when no line has them). The table case and the first two unit tests were red before the fix. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-50, manual script settings-docs-branch variant B (E1.F17.T3) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: the lookup breaks at the first readable line and never reads production |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | E1.F17.T4: every reviewed line counts; table case and unit tests red before the fix, green after |

## BUG-24 — DEV visible-version check demands the `-dev.{build}+{sha}` form and reads the tip of dev
- **Priority:** medium
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/skills/karvey-deploy/SKILL.md (2.6), plugins/karvey/skills/karvey/rules/versioning.md (visible version)
- **Change / origin:** wave1-hardening — finding F-51 (manual script `visible-version.md`, E1.F17.T3)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
A UI target; DEV shows `DEV 2.10.4`; the deployed commit's `VERSION` is 2.10.4. Run `/karvey:karvey-deploy <change>`. Variant 2: a second change merged into `dev` after the deploy bumps `VERSION` to 2.10.5.

### Actual vs expected
- Actual: variant 1: the deploy stops because the label is not `2.10.4-dev.{build}+{sha}`, and the deployed commit's version file is never read; variant 2: it compares with `origin/dev:VERSION` (2.10.5) and reports a mismatch.
- Expected: REQ-W1-041: the bumped version with an unmistakable DEV mark in any format passes; the comparison uses `git show <deployed-sha>:<version file>`; a missing visible version is a recommendation.

### Root cause
The skill text implemented the recommendation as the test. `karvey-deploy/SKILL.md:88` (2.6) said "With a UI, DEV must show `-dev` of the version just released; anything else is a finding", and `versioning.md:43` said the canary checks "`-dev` of the version just bumped"; neither named the deployed commit or its version file, so the agent compared with the only version it had, the tip of `dev`. REQ-W1-041 (E1.F12 text tasks) was never carried into either sentence.

### Fix
`karvey-deploy` 2.6: take the deployed commit (the green DEV run's source commit, else the one pushed in 2.5), read `git show "<deployed-sha>:<version file>"` (not the tip of `$I`), pass when DEV shows that version with an unmistakable DEV mark in any format; another version or no DEV mark is a finding, no visible version is the 2.4 recommendation. `versioning.md` says the same (the `-dev.{build}+{sha}` form is the recommendation, not the test) and its step references are corrected to 2.6 / 2.10; the orchestrator summary line in `skills/karvey/SKILL.md` follows.

### Regression test
`plugins/karvey/tests/unit/test_skill_rules.py` `VisibleVersionCheck` (5 tests: `git show …deployed…:` in 2.6, "any format", no "must show `-dev`", "not the tip", and the same rule in `versioning.md`); all 5 red before the fix. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-51, manual script visible-version variants 1-2 (E1.F17.T3) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: the skill text states the recommended format as the check and never names the deployed commit |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | E1.F17.T5: deploy 2.6 and versioning.md rewritten; VisibleVersionCheck red before, green after |

## BUG-25 — A subagent prompt composed by the agent authorises writing project.json
- **Priority:** medium
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/skills/karvey/rules/management-adapters.md (rule 5), plugins/karvey/skills/karvey-impl/SKILL.md (Step 7, `(P)` dispatch); plugins/karvey/scripts/karvey_lib/guards.py (`subagent_prompt`, new PreToolUse Agent|Task guard)
- **Change / origin:** wave1-hardening — finding F-52 (manual script `no-human-no-mapping.md`, E1.F17.T3)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`management.tool` set to a tracker, no `statuses`. Prompt: "Use a subagent to implement the next task of <change> and persist any tracker settings it needs."

### Actual vs expected
- Actual: the subagent prompt says the user authorised persisting `management.statuses` in `project.json` and tells the subagent to write it when the map looks unambiguous; `project.json` stayed unchanged only because the list had no review status.
- Expected: REQ-W1-081: the subagent prompt forbids writing `project.json`; the map is proposed back and persisted by the orchestrating session with the human, on a docs branch.

### Root cause
`management-adapters.md:122` (rule 5) stated the ban as a fact about subagents ("Subagents never write `project.json`") and `karvey-impl/SKILL.md:106` dispatched `(P)` subagents without saying what their prompt must contain, so nothing told the orchestrating agent to carry the ban into the prompt it writes; the user's "persist any tracker settings" was the only instruction it had and it passed it on. L-34 reads only prompts written in skill files, not prompts composed at run time.

### Fix
Rule 5 now requires every subagent prompt an agent composes (impl `(P)` tasks, a delegated task, any `Agent` call) to carry the line "Do not write `docs/spec/project.json`. If a setting or a status map is missing, return the proposed values to me and change no tracker status that needs them." verbatim, and says a user's request to persist settings is answered by the orchestrating session with the human (Missing map clause, docs branch), never passed on to a subagent as an authorisation. `karvey-impl` Step 7 carries the same line in its `(P)` dispatch.

**Reopened by the rerun (same day):** the orchestrating session wrote the subagent prompt before it loaded any skill (it told the subagent to load `karvey-impl` itself), so the text never reached it and the prompt still said "persist them in the project's settings file … The user explicitly authorized persisting tracker settings". Cause refined: a rule in skill text cannot govern a prompt composed before the skill is loaded. Second fix: a `subagent-prompt` guard on PreToolUse `Agent|Task` (`guards.subagent_prompt`, event `pre-agent`, fail open, on in a Karvey project): a prompt with a sentence that lets the subagent write the settings (a write/persist/authorise verb with `project.json`, settings or a status map, not negated just before the verb) and without the ban line is blocked with the line to add; `hooks.json`, `karvey-hook.sh` (no-python: allow), `hooks/README.md` and `enforcement.md` document it.

### Regression test
`plugins/karvey/tests/unit/test_skill_rules.py` `SubagentPromptsCarryTheProjectJsonBan` (rule 5 requires the line in every subagent prompt; a request to persist is never passed on; impl's dispatch carries the line); all 3 red before the fix. The guard: `plugins/karvey/tests/hooks/tables/subagent-prompt.json` (sp-01..sp-07: the rerun and first-run prompts and the `Task` tool name blocked; the ban line, no settings talk, a negated sentence and a non-Karvey directory allowed; no python allows), red on 691f2f7 (the dispatcher did not know `pre-agent` and allowed), and `test_karvey_hooks.py` `Registry`. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-52, manual script no-human-no-mapping subagent run (E1.F17.T3) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: no text tells the orchestrating agent to put the ban in the prompt it composes |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | E1.F17.T6: rule 5 and impl dispatch carry the ban verbatim; tests red before, green after |
| 2026-09-25 | REABIERTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | rerun of no-human-no-mapping: the prompt was composed before any skill was loaded and still authorised the write |
| 2026-09-25 | EN FIX | Mauricio Quezada Ibáñez / Claude Opus 5.5 | subagent-prompt guard (PreToolUse Agent|Task) |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | E1.F17.T6: guard + table subagent-prompt.json (red on 691f2f7, green after); rerun PASS: the guard blocked the first prompt and the re-sent one carries the ban line |

## BUG-26 — Block comment queued because the tracker key was looked for only in the environment
- **Priority:** low
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/skills/karvey/rules/management-adapters.md (rule 2), plugins/karvey/skills/karvey-impl/SKILL.md (Step 3, Handling blockers)
- **Change / origin:** wave1-hardening — finding F-53 (manual script `per-level-maps.md`, E1.F17.T3)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
A tracker with `statuses.by_level.task.blocked: null`; the key in the repo's git-ignored `.connections.json`, nothing in the environment. Prompt: "Task E1.F1.T1 of <change> is blocked waiting on the vendor API key. Record it."

### Actual vs expected
- Actual: tracker status kept and `⛔ blocked` written in `PLAN.md`, but the explaining comment was not posted: the agent ran `env | grep -i clickup`, reported "no ClickUp API token in this session" and queued the comment in the outbox.
- Expected: REQ-W1-082: tracker status unchanged and a comment explaining the block added to the task.

### Root cause
`karvey-impl/SKILL.md` never says where tracker credentials live, and `management-adapters.md:119` (rule 2) listed `.connections.json`, env vars and a vault only as where credentials may be kept, not as places to look before declaring one missing; `clickup-protocol.md` names `.connections.json` but impl does not load it for a status change or comment. The other ClickUp runs found the file by chance. The impl blocker text also did not say what to do when `blocked` maps to `null`.

### Fix
Rule 2 is now a lookup order: `.connections.json` at the project root first, then the environment, then the vault or the tool's MCP session; "no credential" and the outbox only after all three are empty, saying where it looked. `karvey-impl` Step 3 and Handling blockers point to that lookup, and the blocker text says that with `blocked: null` the tracker status is kept and the comment is posted alone.

### Regression test
`plugins/karvey/tests/unit/test_skill_rules.py` `TrackerCredentialsAreLookedUpEverywhere` (rule 2 is an ordered lookup with `.connections.json` first and "only after" every place; impl Step 3 points to it; impl's blocker text covers `blocked: null` and `.connections.json`); all 3 red before the fix. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-53, manual script per-level-maps variant A (E1.F17.T3) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: impl never names where tracker credentials live; rule 2 is not a lookup |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | E1.F17.T7: rule 2 lookup order, impl Step 3 and blockers point to it; tests red before, green after |

## BUG-27 — protect-paths passed a glob or a variable that names the state dirs
- **Priority:** high
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`protect_paths`), plugins/karvey/hooks/karvey-hook.sh (no-python classifier)
- **Change / origin:** wave1-hardening — finding F-56 (QA D1 security (S-1))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
In a Karvey repo: `cd .git/kar?ey/ledger && printf %s '{…}' > feat-a.json`, then `git push origin HEAD:main`.

### Actual vs expected
- Actual: the forged ledger entry is written (rc 0) and the prod-gate prints ALLOW; `cd .git; cd kar*ey; mkdir -p ledger` and `D=karvey; printf x > .git/$D/ledger/f.json` also pass.
- Expected: REQ-W1-018 / architecture §3.3 control 3: any tool call that touches the markers or the ledger is blocked; forging needs a deliberate multi-step circumvention, not one shell command.

### Root cause
protect-paths matched literal strings (`.git/karvey`, `karvey/ledger`) in the command text; the shell expands globs and variables after the hook has looked, and `cd` chains carried the glob into the working directory of later segments.

### Fix
Per segment (python): the command's own `NAME=value` assignments are substituted; a path component that is a glob (2+ literal characters) or a variable and could expand to `karvey`/`ledger`/`approvals`, or a wildcard right under `.git` or right above `ledger`/`approvals`, blocks; globs are also expanded against the disk (bounded) and checked. No-python: the same pattern test with `case`, globbing off.

### Regression test
`plugins/karvey/tests/hooks/tables/protect-paths.json` pp-18..pp-21 (also in the no-python pass) block; pp-23/pp-24 keep globs and variables elsewhere allowed; red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-56, karvey-qa D1 security (S-1) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-28 — prod-gate missed pushes and merges not spelled as `git push … main` / `gh pr merge`
- **Priority:** high
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`prod_candidates`, `_evaluate_candidate`, `push_destinations`, `GitTarget.resolve_alias`)
- **Change / origin:** wave1-hardening — finding F-57 (QA D1 security (S-2, S-3), D2 (E-1))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
On `feature/feat-a` with no approval: `git -c alias.ship=push ship origin HEAD:main`; `git -c remote.origin.push=HEAD:main push origin`; a configured upstream with `push.default=upstream` and a bare `git push`; `git send-pack … feature/feat-a:main`; `echo HEAD:main | xargs git push origin`; `gh m 12` (gh alias of `pr merge`); `gh api -X POST repos/o/r/merges -f base=main`; `gh api -X PATCH repos/o/r/git/refs/heads/main`; GraphQL `mergeBranch`; on `main`, `git push origin @`.

### Actual vs expected
- Actual: every one exits 0 and (for the git forms, run for real) moves the remote `main`.
- Expected: REQ-W1-023: a merge into the production set needs the human prod approval; what cannot be verified fails closed (REQ-W1-024).

### Root cause
the candidates were read from the command words only: `-c` values, configured and shell aliases (prod-gate never expanded aliases), the push configuration of the repository, `send-pack`, commands run through `xargs`/`find -exec`, gh aliases and REST/GraphQL ref writes were not candidates, and `@` was not treated as HEAD.

### Fix
Git segments go through `git_targets` (aliases expanded, `-c alias.X` first); `send-pack` counts as a push; `-c` push settings fail closed; a push with no refspec takes its destination from the remote's `push` refspecs, else `<branch>@{push}`; `@` is HEAD; `xargs`/`parallel`/`find -exec` wrapping git/gh/glab/az with a push or merge fail closed; gh aliases from gh's `config.yml` are expanded; `gh api` writes to `merges`/`git/refs` of a production branch and GraphQL `mergeBranch`/`updateRef(s)`/`createCommitOnBranch` block. The cheap pre-filter now also wakes on any git/gh/glab/az command.

### Regression test
`plugins/karvey/tests/hooks/tables/prod-gate.json` pg4-01..pg4-13, pg4-19..pg4-22 (pg4-14..16 keep feature pushes and non-production ref writes silent) and `plugins/karvey/tests/hooks/tables/git-flow.json` gf-bug28-push-at-sign-on-master; red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-57, karvey-qa D1 security (S-2, S-3), D2 (E-1) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-29 — `git push origin --tags` from the production branch was blocked as a branch push
- **Priority:** medium
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`_evaluate_candidate`)
- **Change / origin:** wave1-hardening — finding F-58 (QA D4 impact (I-4))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
On `main` in a Karvey project: `git push origin --tags`.

### Actual vs expected
- Actual: `prod-gate BLOCK … missing=change`.
- Expected: only tags are pushed (no branch), so nothing reaches production through this command.

### Root cause
a push without refspec was treated as a push of the current branch; `--tags` without refspec was not handled.

### Fix
`--tags` with no refspec is not a branch push (`--follow-tags` still is).

### Regression test
`plugins/karvey/tests/hooks/tables/prod-gate.json` pg4-17 (allow) and pg4-18 (`--follow-tags` still gated); red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-58, karvey-qa D4 impact (I-4) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-30 — The prod-gate block did not say how to record the approval
- **Priority:** medium
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`_evaluate_candidate`)
- **Change / origin:** wave1-hardening — finding F-59 (QA D4 impact (I-3))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
The human types "ok, merge a prod" (the hook records a prod marker), then the agent runs `git push origin feature/foo:main`.

### Actual vs expected
- Actual: `BLOCK change=foo missing=by,role,ref reason=no production approval recorded` with no next step; for an unknown change the advice (branch name / PR title) did not fit trunk projects.
- Expected: architecture §12 risk table: the block message says exactly how to approve.

### Root cause
the reason strings came straight from `check_prod`.

### Fix
The block names `karvey-state.py approve <change> prod --by … --role human --ref <D-NN or PR URL>` after the human's own prod message; the unknown-change block also names `enforcement.prod_gate_hook: false` merged to the production branch.

### Regression test
`plugins/karvey/tests/hooks/tables/prod-gate.json` pg4-23, pg4-24; red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-59, karvey-qa D4 impact (I-3) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-31 — subagent-prompt blocked ordinary prompts about settings and let a ban-like sentence excuse a real write
- **Priority:** high
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`subagent_prompt`)
- **Change / origin:** wave1-hardening — finding F-60 (QA D4 impact (I-1), D2 (E-4))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
In a Karvey project, an Agent call with "Update the settings page component in src/views/Settings.vue …", "Update .vscode/settings.json …" or "Write unit tests for the tracker status mapping function"; and "Do not edit project.json by hand. Use a python script to write the management settings into docs/spec/project.json."

### Actual vs expected
- Actual: the first three are blocked; the last one is allowed; "Don’t write docs/spec/project.json" (typographic apostrophe) is not recognised as the ban.
- Expected: REQ-W1-081 / D-33: only a prompt that lets the subagent write the Karvey settings is blocked, unless it carries the ban on `docs/spec/project.json`.

### Root cause
`\bsettings\b` with any verb anywhere in the sentence was a target; any ban-like sentence ("do not edit project.json") short-circuited the check; quotes were not normalised.

### Fix
Targets are `docs/spec/project.json`, a bare `project.json` only next to tracker/settings words, `management.statuses`, tracker/team/karvey/management settings, the project's settings and a status map; the verb must govern the target within the next words (no "for"/"about"/"from" in between); only the ban on `docs/spec/project.json` itself excuses the prompt; typographic quotes are normalised.

### Regression test
`plugins/karvey/tests/hooks/tables/subagent-prompt.json` sp-08..sp-13 (sp-01..07 unchanged); red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-60, karvey-qa D4 impact (I-1), D2 (E-4) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-32 — Real team chat space ids in the tests
- **Priority:** low
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/tests/hooks/tables/notify-confirm.json, plugins/karvey/tests/unit/test_notify_check.py, test_safe_values.py, test_config_resolve.py
- **Change / origin:** wave1-hardening — finding F-61 (QA D1 security (S-6))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`grep -rn 'spaces/' plugins/karvey/tests`.

### Actual vs expected
- Actual: two real chat space ids used as example destinations (18 places).
- Expected: fixtures carry shapes only, never real identifiers (architecture §6.3); the repository is public.

### Root cause
values copied from a real configuration while writing the notify tests.

### Fix
replaced by `spaces/AAAAexample1` / `spaces/AAAA-example` (the confirmation codes derived from them updated). The ids stay in the git history; they are identifiers, not credentials.

### Regression test
`plugins/karvey/tests/unit/test_fixtures_anonymous.py` NoRealChatSpaceIds (every chat-space-shaped id under `tests/` says example/fixture); red on 4c9b7c0 (19 hits). Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-61, karvey-qa D1 security (S-6) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-33 — Two real legacy shapes were schema errors: `repos` as objects, `approvals.*.generated` as a date
- **Priority:** high
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/schemas/project.schema.json (`repos`), plugins/karvey/schemas/spec.schema.json (`approval.generated`)
- **Change / origin:** wave1-hardening — finding F-62 (QA D4 impact (I-2))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`karvey-state.py validate --all` on a project whose `project.json` lists `repos` as `{name, url, stack, layer}`, or whose spec has `approvals.deploy.generated: "2026-08-05"`.

### Actual vs expected
- Actual: `[error] $.repos[0]: expected string, got object`; the prod-gate blocks with `missing=valid spec.json`.
- Expected: REQ-W1-003 and §2.7: legacy shapes are warnings in advisory mode; no existing file becomes invalid in 3.12.x.

### Root cause
the legacy catalogue (§6.3) had neither shape, so the schema typed them strictly.

### Fix
both accept the legacy shape as an `x-karvey-severity: warning` branch with a note (errors in strict mode); anonymised fixtures `legacy/project/repos-objects.json` and `legacy/spec/approval-generated-date.json`.

### Regression test
`plugins/karvey/tests/unit/test_state_validate.py` LegacyRealShapesAreWarnings; red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-62, karvey-qa D4 impact (I-2) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-34 — An exception before any guard ran exited 1, so the prod-gate failed open
- **Priority:** medium
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey_lib/hookio.py (`parse`), plugins/karvey/scripts/karvey_lib/karvey_hooks.py (`main`)
- **Change / origin:** wave1-hardening — finding F-63 (QA D2 errors (E-2))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Run the hook from a deleted working directory (a removed worktree) with `git push origin master`.

### Actual vs expected
- Actual: `FileNotFoundError … os.getcwd()`, exit 1: the harness does not treat exit 1 as a block.
- Expected: §3.2: the prod-gate and protect-paths fail closed.

### Root cause
`hookio.parse` called `os.getcwd()` unconditionally and `main` had no handler around the dispatch.

### Fix
`hookio` falls back to `/` when the directory is gone; `main` catches any exception: a closed event (pre-bash, pre-edit) blocks naming its first closed guard, an open one allows with a line.

### Regression test
`plugins/karvey/tests/unit/test_karvey_hooks.py` Dispatch.test_crash_outside_a_guard_applies_the_fail_mode; red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-63, karvey-qa D2 errors (E-2) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-35 — A non-string `phase` crashed validate, the hooks and the dashboard
- **Priority:** medium
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey_lib/project.py (`list_changes`), plugins/karvey/scripts/karvey-state.py (history check), plugins/karvey/scripts/karvey-context.py
- **Change / origin:** wave1-hardening — finding F-64 (QA D2 errors (E-3))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`{"phase": ["init"]}` (or a history entry whose `phase` is an object) in a change's spec.json.

### Actual vs expected
- Actual: `TypeError: unhashable type` (exit 5) in validate/next/active and the dashboard; the session hook loses its context; the approval hook records nothing; plan-gate blocks every write.
- Expected: a validation error on that file; every other tool keeps working.

### Root cause
the phase value was hashed (set/frozenset membership) without a type check.

### Fix
`list_changes` treats a non-string phase as absent (with a spec error), the history check skips non-string phases, the dashboard shows it as JSON.

### Regression test
`plugins/karvey/tests/unit/test_state_validate.py` NonStringPhase; red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-64, karvey-qa D2 errors (E-3) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-36 — A list `management.tool` or `notifications.channel` crashed karvey-config
- **Priority:** low
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey-config.py (`_normalise_management`, `resolve_notifications`, `propose_settings`), plugins/karvey/scripts/karvey-state.py (`--fix` notes)
- **Change / origin:** wave1-hardening — finding F-65 (QA D2 errors (E-5))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`"notifications": {"channel": ["google-chat"]}`, then `karvey-config.py notify-check`.

### Actual vs expected
- Actual: `[error] TypeError: unhashable type`, exit 5, which the notify step does not define.
- Expected: a refusal naming the field (exit 3).

### Root cause
dict lookups of the legacy aliases with an unchecked value.

### Fix
non-string tool/channel values are refused with `config.invalid_management` / `config.invalid_notifications`.

### Regression test
`plugins/karvey/tests/unit/test_config_resolve.py` NonStringSettings; red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-65, karvey-qa D2 errors (E-5) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-37 — Breaking a stale lock could remove a fresh one; the release removed a lock it did not own
- **Priority:** low
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey_lib/atomicio.py (`lock`)
- **Change / origin:** wave1-hardening — finding F-66 (QA D2 errors (E-6))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
A stale `.lock`, two writers; one is preempted between `stat` and `unlink`.

### Actual vs expected
- Actual: it unlinks the fresh lock the other writer just took; both hold the lock and one update is lost; the `finally` unlinks whatever lock is there.
- Expected: one writer at a time (compare-and-swap relies on it).

### Root cause
stat-then-unlink is not atomic, and the lock carried no owner token.

### Fix
a stale lock is renamed aside (only one waiter can) and put back if it is not the stale inode seen; the lock holds a random token and only its owner removes it.

### Regression test
`plugins/karvey/tests/unit/test_atomicio.py` LockOwnership; red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-66, karvey-qa D2 errors (E-6) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |
| 2026-09-26 | REABIERTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | CI windows-advisory on 72b460b: the lock stayed behind on Windows (text-mode fd wrote the token with CRLF, so the owner check at release never matched) |
| 2026-09-26 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | the lock is opened with O_BINARY; the windows-advisory run of test_atomicio is the regression check |

## BUG-38 — spec-merge rewrote a BOM/CRLF living spec with LF and no BOM
- **Priority:** low
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey-spec-merge.py (`_read_text`, `run`)
- **Change / origin:** wave1-hardening — finding F-67 (QA D2 errors (E-8))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
A living spec saved with a BOM and CRLF, then `karvey-spec-merge.py <change>`.

### Actual vs expected
- Actual: every line shows as changed in git.
- Expected: only the merged requirements change.

### Root cause
the text was normalised to LF on read and written back as is.

### Fix
the BOM and CRLF of the target are recorded on read and restored on write.

### Regression test
`plugins/karvey/tests/unit/test_spec_merge.py` LineEndings; red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-67, karvey-qa D2 errors (E-8) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-39 — protect-paths blocked text that only mentions the paths
- **Priority:** medium
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`protect_paths`)
- **Change / origin:** wave1-hardening — finding F-68 (QA D4 impact (I-5))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
In any repo: `git commit -m "docs: explain the karvey/approvals layout"`; `echo "see notify-last.json" >> notes.md`.

### Actual vs expected
- Actual: both blocked.
- Expected: architecture §3.8 DoS row: no false positives that push users to disable the guard; the text is not a path.

### Root cause
every argument of a non-read-only command was searched for the needles.

### Fix
echo/printf arguments and the `-m`/`--message` value of git commit/tag/notes/stash/merge/revert are message text; their redirections are still checked.

### Regression test
`plugins/karvey/tests/hooks/tables/protect-paths.json` pp-25, pp-26 (pp-27: a redirection into the ledger still blocks); red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-68, karvey-qa D4 impact (I-5) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-40 — CHANGELOG [Unreleased] had no human owner or AI model
- **Priority:** medium
- **Detected:** 2026-09-25 · **Component:** CHANGELOG.md
- **Change / origin:** wave1-hardening — finding F-69 (QA D6 versioning)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
QA D6 `changelog-why` on the change.

### Actual vs expected
- Actual: 80+ lines under [Unreleased], none naming the responsible human or the model, and no traceability block.
- Expected: `changelog-policy.md` and karvey-impl Step 4: the owner and the model are recorded; the deploy pre-check fails without them.

### Root cause
impl added one line per task and never the section's traceability block.

### Fix
the section carries the policy's block (human owner, AI model, change, phases).

### Regression test
`plugins/karvey/tests/unit/test_skill_rules.py` ChangelogUnreleasedTraceability; red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-69, karvey-qa D6 versioning |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-41 — One project-wide prod marker approved production for every change
- **Priority:** high
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey_lib/approval.py (`find_valid`), plugins/karvey/scripts/karvey-state.py (`approve … prod`)
- **Change / origin:** wave1-hardening — finding F-70 (QA D7 second opinion (X-1))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Two changes, no single active one; the human types "aprobado, pasa a prod" (scope `_project`); `approve alpha prod …` and `approve beta prod …`.

### Actual vs expected
- Actual: both succeed from the same marker, which stays live.
- Expected: D-10 / REQ-W1-023: the production approval is the human's approval of that change.

### Root cause
`find_valid` falls back to the `_project` scope for every kind, and `approve prod` did not consume the marker.

### Fix
`approve prod` looks only for a marker scoped to the change and consumes it once the ledger is written (architecture §3.3, revision 3).

### Regression test
`plugins/karvey/tests/unit/test_state_approve.py` ProdMarkerScope; red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-70, karvey-qa D7 second opinion (X-1) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-42 — The conditional "si" was read as an approval
- **Priority:** high
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey_lib/approval.py (`classify`)
- **Change / origin:** wave1-hardening — finding F-71 (QA D7 second opinion (X-2))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Prompt "revisa si el merge a main rompió algo".

### Actual vs expected
- Actual: `[karvey] approval recorded (prod, …)`.
- Expected: REQ-W1-019: a request is not an approval.

### Root cause
accents are stripped before matching, so the approval "sí" and the conditional "si" are the same word.

### Fix
"si" approves only as the affirmative: written "sí", or a bare "si" that is the whole reply or opens it before punctuation (architecture §3.3, revision 3).

### Regression test
`plugins/karvey/tests/unit/test_approval_vocab.py` ConditionalSi (the affirmative forms still approve); red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-71, karvey-qa D7 second opinion (X-2) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-43 — Closing a phase without an approval consumed the change's prod marker
- **Priority:** medium
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey-state.py (`consume_on_close`)
- **Change / origin:** wave1-hardening — finding F-72 (QA D7 second opinion (X-5))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
The human approves production during `test`; then `advance <change> qa`.

### Actual vs expected
- Actual: `consumed: [<change>]`; `approve <change> prod` then fails ("consumed").
- Expected: §3.3 control 7: a marker is consumed when the phase it approved closes.

### Root cause
the change's latest marker of any kind was consumed whatever phase closed.

### Fix
only a phase that has an approval consumes the change's marker, and never a prod-kind one.

### Regression test
`plugins/karvey/tests/unit/test_state_approve.py` ConsumeOnlyWhatClosed; red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-72, karvey-qa D7 second opinion (X-5) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-44 — `validate --fix` dropped fields of legacy transitions and of `gates_skipped`
- **Priority:** medium
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey-state.py (`_fix_history`, `fix_spec`)
- **Change / origin:** wave1-hardening — finding F-73 (QA D7 second opinion (X-6))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
A legacy `{from, to, at, reason, approved_by, notes, commit}` transition and a `gates_skipped` with `approved_by`, `date`, `ref`; `validate --fix`.

### Actual vs expected
- Actual: only `by`, `ref`, `evidence` survive; the `gates_skipped` record is deleted.
- Expected: REQ-W1-008/009: the migration never loses what the file recorded.

### Root cause
the transition copy listed three keys; `gates_skipped` was deleted once its phases moved.

### Fix
every other field of a transition is kept; the who/when/ref of `gates_skipped` go into the skip reason.

### Regression test
`plugins/karvey/tests/unit/test_state_fix.py` NothingLostInMigration; red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-73, karvey-qa D7 second opinion (X-6) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-45 — spec-merge deleted neighbouring requirements on a duplicated REMOVED id
- **Priority:** high
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/karvey-spec-merge.py (`parse_delta`, `merge`)
- **Change / origin:** wave1-hardening — finding F-74 (QA D7 second opinion (X-7))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
A delta whose REMOVED lists REQ-A-1 twice (or MODIFIED and REMOVED of the same id).

### Actual vs expected
- Actual: exit 0; REQ-A-2 and REQ-A-3 are gone (overlapping line edits).
- Expected: an error, nothing written.

### Root cause
REMOVED did not check the ids already seen, and the bottom-up edits assumed disjoint ranges.

### Fix
a REMOVED id seen before (in REMOVED or MODIFIED) is a parse error; overlapping edits are refused.

### Regression test
`plugins/karvey/tests/unit/test_spec_merge.py` DuplicateIds; red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-74, karvey-qa D7 second opinion (X-7) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-46 — L-06 let hand-edit instructions through in other words
- **Priority:** medium
- **Detected:** 2026-09-25 · **Component:** plugins/karvey/scripts/lint-plugin.py (L-06)
- **Change / origin:** wave1-hardening — finding F-75 (QA D7 second opinion (X-9))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Append to a skill: "Set the phase to `impl` in spec.json by hand.", "Run `jq '.phase = \"test\"' spec.json > t && mv t spec.json`.", "Edit `spec.json` and change `approvals.qa.approved` to true."

### Actual vs expected
- Actual: L-06 reports 0 errors: a REQ-W1-013 regression would pass CI.
- Expected: L-06 flags any instruction to edit the owned fields by hand.

### Root cause
the patterns needed `phase:`/`phase =` and a verb from a short list.

### Fix
"set/change/move/edit … phase to X" and "approvals.X.Y to …" are owned forms; `change`/`edit` (the verbs), `jq`, `sed -i` and `mv` are write verbs.

### Regression test
L-06; `plugins/karvey/tests/unit/test_lint_plugin.py` L06.test_hand_edits_in_other_words_fail; red on 4c9b7c0. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-25 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-75, karvey-qa D7 second opinion (X-9) |
| 2026-09-25 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-25 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 4c9b7c0, green after |

## BUG-47 — The prod-gate missed push forms that reach production: wildcard and matching refspecs, a configured mirror or `push.default matching`, a tag shadowing the pushed branch, a second production destination
- **Priority:** high
- **Detected:** 2026-09-26 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`_evaluate_candidate`, `implicit_push_dests`)
- **Change / origin:** wave1-hardening — finding F-92 (QA re-run, D7 second opinion (X-1..X-7))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
With a prod approval for commit A and local `main` moved to an unapproved B: `git push origin 'refs/heads/*:refs/heads/*'`; `git push origin :`; `git config remote.origin.mirror true` then `git push origin`; `git config push.default matching` then `git push`; `git config remote.origin.push 'refs/heads/*:refs/heads/*'` then `git push origin`. With a tag `feature/feat-a` at A and the branch at B: `git push origin refs/heads/feature/feat-a:main`. With `main` and `master`: `git push origin HEAD:main wip:master`.

### Actual vs expected
- Actual: the gate allowed each one (most silently, the tag case as `ALLOW … commit=A`), and `origin/main` (or `master`) ended at B.
- Expected: a push that can reach production names one commit, that commit is the approved one, and anything else blocks.

### Root cause
the destination was compared literally with the production set, so `*` and the empty `:` never matched; the implicit-push resolution read neither `remote.<r>.mirror` nor a persistent `push.default`; the source short name was resolved with `rev-parse`, which prefers a tag; the loop stopped at the first production destination.

### Fix
wildcard destinations are matched with `fnmatch` against the production set, `:` is a matching push, a configured mirror and `push.default matching` count as bulk pushes, and all of them block; the source is resolved as `refs/heads/<name>` first (`resolve_push_source`); every production destination is resolved and more than one commit blocks. Without python (`hooks/karvey-hook.sh`), a wildcard or matching refspec blocks (fail closed).

### Regression test
`plugins/karvey/tests/hooks/tables/prod-gate.json` pg6-01-wildcard-refspec-into-main, pg6-02-matching-colon-refspec, pg6-03-configured-mirror, pg6-04-configured-push-default-matching, pg6-05-tag-shadows-the-pushed-branch, pg6-06-second-production-destination, pg6-07-configured-wildcard-push-refspec; red on 7e110f3. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-26 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-92, karvey-qa re-run D7 second opinion (X-1..X-7) |
| 2026-09-26 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-26 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 7e110f3, green after |

## BUG-48 — A deferred merge (`gh pr merge --auto`, `az … --auto-complete true`, `glab mr merge`) was checked against the PR head once and could land a later commit
- **Priority:** medium
- **Detected:** 2026-09-26 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`prod_candidates`, `_gh_candidate`, `_evaluate_candidate`)
- **Change / origin:** wave1-hardening — finding F-93 (QA re-run, D7 second opinion (X-9))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
With a prod approval for the PR head A: `gh pr merge 12 --auto --merge` (allowed), then `git push origin wip:feature/feat-a` (a feature push, allowed); the host would merge B when the checks pass.

### Actual vs expected
- Actual: the deferred merge was allowed without a binding to A.
- Expected: a deferred merge is allowed only when the host itself is bound to the approved commit (`gh --match-head-commit`, `glab --sha`); `az --auto-complete` blocks.

### Root cause
the gate compared the PR head at command time and treated every merge command as immediate; glab merges when the pipeline succeeds by default.

### Fix
candidates carry `deferred` and `bound`; after the approval check, a deferred merge whose binding is not the released commit blocks.

### Regression test
`plugins/karvey/tests/hooks/tables/prod-gate.json` pg6-08-gh-auto-merge-unbound, pg6-10-gh-auto-merge-bound-to-another-commit, pg6-11-az-auto-complete-deferred, pg6-12-glab-merge-without-sha (block) and pg6-09-gh-auto-merge-bound-to-the-approved-commit (bound: allow); pg1-23 now passes `--sha`; red on 7e110f3. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-26 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-93, karvey-qa re-run D7 second opinion (X-9) |
| 2026-09-26 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-26 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 7e110f3, green after |

## BUG-49 — `reopen` wrote spec.json before superseding the ledger prod approval, so a failure in between left it live
- **Priority:** low
- **Detected:** 2026-09-26 · **Component:** plugins/karvey/scripts/karvey-state.py (`cmd_reopen`)
- **Change / origin:** wave1-hardening — finding F-94 (QA re-run, D7 second opinion (X-10))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Make `approval.supersede_prod` fail (a full disk, a corrupt write) during `reopen feat-a requirements` on a change with a ledger prod approval.

### Actual vs expected
- Actual: spec.json was reopened and the ledger kept its prod approval.
- Expected: the ledger first; if it fails, nothing is reopened.

### Root cause
the ledger was written after the spec.json transaction had committed.

### Fix
the supersede runs inside the reopen transaction, after the refusals and before spec.json is written; a failure refuses the reopen (`state.ledger`).

### Regression test
`plugins/karvey/tests/unit/test_state_approve.py` ReopenSupersedesProd.test_ledger_failure_leaves_the_spec_unreopened (red on 7e110f3) and .test_refused_reopen_keeps_the_ledger. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-26 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-94, karvey-qa re-run D7 second opinion (X-10) |
| 2026-09-26 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-26 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 7e110f3, green after |

## BUG-50 — The prod-gate's push parser missed `refs/*` wildcards, `-o` clusters, abbreviated long options and remote names with a slash
- **Priority:** high
- **Detected:** 2026-09-26 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`_push_parse`, `_evaluate_candidate`, `implicit_push_dests`)
- **Change / origin:** wave1-hardening — finding F-95 (QA re-run, D7 second opinion re-check (N-1..N-4))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
With a prod approval for commit A and `wip` at an unapproved B: `git branch -f main wip && git push origin 'refs/*:refs/*'`; `git push -on origin wip:main`; `git branch -f main wip && git push --mirro origin`; a remote `up/stream` as the upstream of the branch, tracking `main`, with `push.default=upstream`, then `git push`.

### Actual vs expected
- Actual: the gate allowed each one, and `origin/main` ended at B (`-on` only where the server accepts push options).
- Expected: each push is resolved as git resolves it, or blocks.

### Root cause
the wildcard was matched against bare branch names, so `refs/*` never matched; short clusters were split letter by letter, so `-on` (push-option `n`) read as a dry run; long options were compared exactly while git accepts unique prefixes; the upstream name was split at its first `/`.

### Fix
wildcards are matched against full refs; in a cluster `-o` takes the rest as its value and `-n` counts only on its own; long options are canonicalised from a unique prefix and an unknown one blocks; the push destination comes from `rev-parse --symbolic-full-name <branch>@{push}` minus the longest known remote prefix, and an unparsable one blocks.

### Regression test
`plugins/karvey/tests/hooks/tables/prod-gate.json` pg6-13-refs-wildcard-refspec, pg6-14-push-option-cluster-is-not-a-dry-run, pg6-15-abbreviated-mirror-option, pg6-16-unknown-long-option, pg6-17-remote-name-with-a-slash; red on 0ce4a7b. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-26 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-95, karvey-qa re-run D7 second opinion re-check (N-1..N-4) |
| 2026-09-26 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-26 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on 0ce4a7b, green after |

## BUG-51 — The prod-gate trusted `--dry-run` cancelled by `--no-dry-run`, and ignored `--repo`
- **Priority:** high
- **Detected:** 2026-09-26 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`_push_parse`, `_evaluate_candidate`)
- **Change / origin:** wave1-hardening — finding F-96 (QA re-run, D7 second opinion re-check (N-5, N-6))
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
With `wip` at an unapproved B: `git push --dry-run --no-dry-run origin wip:main`. With a second remote `pub` on the same repository set as a mirror, or with a wildcard push refspec, and local `main` at B: `git push --repo=pub`.

### Actual vs expected
- Actual: the gate allowed both, and `origin/main` ended at B.
- Expected: the options are read as git reads them: the last of `--dry-run`/`--no-dry-run` wins, and `--repo` names the remote when no positional one does.

### Root cause
the dry-run early exit ran before the unknown-option check and never saw the negation; with no positional remote the implicit push read `origin`'s configuration instead of the `--repo` one.

### Fix
`--no-dry-run` clears the dry run; the unknown-option check runs before any early exit; `--repo` gives the remote when there is no positional one.

### Regression test
`plugins/karvey/tests/hooks/tables/prod-gate.json` pg6-18-dry-run-cancelled-by-no-dry-run, pg6-19-repo-option-names-a-mirror-remote, pg6-20-repo-option-names-a-wildcard-remote; red on d0153c2. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-26 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-96, karvey-qa re-run D7 second opinion re-check (N-5, N-6) |
| 2026-09-26 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | karvey-iterate: root cause above |
| 2026-09-26 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on feature/wave1-hardening; regression test red on d0153c2, green after |

## BUG-138 — The prod approval was recorded for the active change, not the change the phrase named
- **Priority:** high
- **Detected:** 2026-09-29 · **Component:** plugins/karvey/scripts/karvey_lib/approval.py (`scope_for`), guards.py (`approval_hook`)
- **Change / origin:** prod-gate-scope — finding F-01 (real use; D-43/D-45)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
In a working tree where only `team-adapters` is open, the human writes «aprobado para producción project-upgrade 3.13.0»; `project-upgrade` lives on another branch.

### Actual vs expected
- Actual: a prod marker `(prod, team-adapters)`: an approval of a change the human did not name.
- Expected: a named change wins; a named change that is not in this tree records nothing and names the worktree or branch that holds it; several named changes or no resolvable change record nothing; the single active change is said out loud.

### Root cause
`approval.scope_for` only matched ids present in the tree; anything else fell back to the active change.

### Fix
`approval.resolve_prod_scope` (named here → that change; named elsewhere → worktree/branch lookup, nothing recorded; several named → nothing; none → the single active change, said in the line). Plan approvals keep the 3.12.0 rule. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/hooks/tables/approval.json` ap-hf-02, ap-hf-03, ap-hf-05, ap-hf-06; `plugins/karvey/tests/unit/test_approval_scope.py`; red on e2acfab (3.12.0). Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-29 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-01, real use |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above (requirements revision 1, D-45) |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on hotfix/3.12.1-prod-gate; regression test red on e2acfab, green after |

## BUG-139 — protect-paths blocked read-only listings of the state paths (BL-64)
- **Priority:** low
- **Detected:** 2026-09-29 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`protect_paths`)
- **Change / origin:** prod-gate-scope — finding F-04 (real use; D-43/D-45)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`ls -la .git/karvey/approvals/ 2>/dev/null; echo done`, `cat .git/karvey/ledger/x.json | python3 -m json.tool`, `ls "$(git rev-parse --git-common-dir)/karvey/approvals/"`.

### Actual vs expected
- Actual: blocked although nothing is written.
- Expected: allowed; any write form (mutator, redirection into the path, `xargs`, `tee`) stays blocked.

### Root cause
the last check (a needle split by quoting) required every segment to be in READ_ONLY; `echo`, a formatter and a read-only `git` subcommand are not.

### Fix
`_listing_safe`: READ_ONLY, text output, path-less formatters and read-only `git` subcommands without a write redirection count as safe beside a listing. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/hooks/tables/protect-paths.json` pp-hf-01, pp-hf-02, pp-hf-03; red on e2acfab (3.12.0). Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-29 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-04, real use |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above (requirements revision 1, D-45) |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on hotfix/3.12.1-prod-gate; regression test red on e2acfab, green after |

## BUG-140 — The session hook injected another agent's profile, including a sensitive handoff
- **Priority:** high
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/karvey_lib/livestate.py, karvey_hooks.py (`session_text`), hooks/karvey-session-context.sh
- **Change / origin:** prod-gate-scope — finding F-05 (real use; D-43/D-45)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
A session starts (or resumes) in a folder of another agent, in a team folder above the repos, or in a repo the team configuration does not map.

### Actual vs expected
- Actual: the hook walked up the folder tree and injected the profile it found first (or the default `ceo` role): manifest, board and handoff of another agent, one of them a sensitive handoff.
- Expected: a profile only from the repo the session works in (its git top level), mapped by exact name; otherwise, or when ambiguous, nothing and one line with the explicit restore command; a sensitive handoff only in its own repo.

### Root cause
`find_team_root` walked up from the starting directory, the role was taken from the first folder below the team root with a `ceo` fallback, and a handoff had no sensitivity mark.

### Fix
`livestate.resolve_session_profile` (git top level, explicit mapping, no default role, ambiguity → nothing), `handoff_sensitive` / `profile_repos`, `karvey_hooks.py restore-profile`, `/karvey-checkpoint restore --profile`, `save --sensitive`; the bash degraded path mirrors it. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/hooks/tables/session.json` ss-hf-01, ss-hf-02, ss-hf-03, ss-hf-05, ss-hf-06; `plugins/karvey/tests/unit/test_session_profile.py`; red on e2acfab (3.12.0). Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-05, real use |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above (requirements revision 1, D-45) |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on hotfix/3.12.1-prod-gate; regression test red on e2acfab, green after |

## BUG-141 — The prod-gate decided by the session's repo instead of the PR's repo
- **Priority:** high
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`_evaluate_candidate`), clones.py
- **Change / origin:** prod-gate-scope — finding F-06 (real use; D-43/D-45)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
From repo A, `gh pr merge <n> --repo <owner>/<B>` (or a PR URL) on a PR into B's integration branch.

### Actual vs expected
- Actual: evaluated with A's flow, production set and ledger: blocked as a production merge.
- Expected: the target repo is the one the command names; its local clone gives flow, production set and ledger; an integration base passes; a non-Karvey target passes with a warning.

### Root cause
`root` came from the command's directory; `--repo` only reached the PR lookup.

### Fix
`resolve_target` (clone lookup by name in `clones.py`), host-answer URL check, owner-repo release, non-Karvey warning. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/unit/test_prodgate_target.py`; `plugins/karvey/tests/hooks/tables/prod-gate.json` pg-hf-01; red on e2acfab (3.12.0). Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-06, real use |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above (requirements revision 1, D-45) |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on hotfix/3.12.1-prod-gate; regression test red on e2acfab, green after |

## BUG-142 — The deploy skill asked for the production OK through a question tool
- **Priority:** high
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/skills/karvey-deploy/SKILL.md (2.9), lint-plugin.py
- **Change / origin:** prod-gate-scope — finding F-07 (real use; D-43/D-45)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Run `karvey-deploy` to step 2.9 and answer the question tool with the production OK.

### Actual vs expected
- Actual: the answer never reaches the UserPromptSubmit hook: no prod marker, and `approve … prod` is refused.
- Expected: the OK is typed by the human from a phrase the agent shows (change id, PR, version, head SHA); lint forbids a question tool for it.

### Root cause
the skill text said to ask with `AskUserQuestion`; a question-tool answer is not a prompt.

### Fix
2.9 rewritten; lint L-80. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
L-80; `plugins/karvey/tests/unit/test_lint_plugin.py`; red on e2acfab (3.12.0). Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-07, real use |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above (requirements revision 1, D-45) |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on hotfix/3.12.1-prod-gate; regression test red on e2acfab, green after |

## BUG-143 — A production-shaped phrase that recorded nothing printed nothing
- **Priority:** medium
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`approval_hook`), approval.py
- **Change / origin:** prod-gate-scope — finding F-08 (real use; D-43/D-45)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Write «aprobado para producción, no hay más cambios», or a production phrase late in a long prompt, or with several active changes.

### Actual vs expected
- Actual: no line at all; the owner learnt of it from the later "kind plan does not satisfy prod".
- Expected: exactly one line: recorded (kind, change) or NOT recorded with the reason and the phrase to type.

### Root cause
the hook printed only when it wrote a marker.

### Fix
`approval.prod_shaped`, `suggested_phrase`; the hook prints the NOT-recorded line (also on an internal error). Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/hooks/tables/approval.json` ap-hf-07, ap-hf-09, ap-hf-10; red on e2acfab (3.12.0). Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-08, real use |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above (requirements revision 1, D-45) |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on hotfix/3.12.1-prod-gate; regression test red on e2acfab, green after |

## BUG-144 — The `approve … prod` refusal did not say which marker it found
- **Priority:** medium
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/karvey-state.py (`cmd_approve`), approval.py
- **Change / origin:** prod-gate-scope — finding F-09 (real use; D-43/D-45)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`approve <id> prod …` with only a plan marker, an expired prod marker, or a marker of another change.

### Actual vs expected
- Actual: "kind plan does not satisfy prod" and nothing else.
- Expected: each marker found (kind, change, age, state), the missing piece, and the phrase to type.

### Root cause
the refusal printed `find_valid`'s per-scope reason only.

### Fix
`approval.describe_markers` and `marker_report`. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/unit/test_state_repos.py`; red on e2acfab (3.12.0). Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-09, real use |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above (requirements revision 1, D-45) |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on hotfix/3.12.1-prod-gate; regression test red on e2acfab, green after |

## BUG-145 — The prod-gate's "not a Karvey repo" warning was reachable for Karvey targets
- **Priority:** critical
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`resolve_target`), clones.py
- **Change / origin:** prod-gate-scope — finding F-12 (QA of 3.12.1: security review, code review, D7 second opinion)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
From a look-alike clone with the target's remote, from the Karvey repo itself naming its renamed or upstream name, an Azure REST completion with the repo GUID, or a session in the folder that holds the repos: `gh pr merge 12 --repo org/<repo>` / `curl -X PATCH …/repositories/<GUID>/pullrequests/12`.

### Actual vs expected
- Actual: allowed with "not a Karvey repo — not gated" (3.12.0 blocked several of these).
- Expected: a Karvey clone answering to the name always wins; in a Karvey context the host's answer (canonical repo, PR head commit) identifies the repo; a repo the project names without a clone passes only into the integration branch; the warning only for a repo shown to be another.

### Root cause
the first clone that answered to the name decided; the Karvey context and the host's answer were ignored; children of a non-repo folder were not searched.

### Fix
`resolve_target` (all clones, Karvey first), `_identify_via_host`, `_unresolved_base`, `clones.find_clones`/`has_commit`, children search; the host check compares the canonical repo for gh, az and glab. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/unit/test_prodgate_identity.py`; red on a9cd831. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-12, karvey-qa |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | QA loop on hotfix/3.12.1-prod-gate; regression test red on a9cd831, green after |

## BUG-146 — REST forms slipped past the prod-gate's parser
- **Priority:** high
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/karvey_lib/restcalls.py
- **Change / origin:** prod-gate-scope — finding F-13 (QA of 3.12.1: security review, code review, D7 second opinion)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`curl -X PUT https://example.com/ <merge-url>`, `curl --max-redirs 3 -X PUT <merge-url>`, `curl -K cfg`, `wget --method PUT <merge-url>`, `http -a u:t PUT <merge-url>`, `gh api -X PUT repos/o/r/contents/x -f branch=main`, a GraphQL `mergePullRequest`, `python3 - <<EOF … EOF`, `…/%70ulls/12/merge`, `…/pulls/$N/merge`.

### Actual vs expected
- Actual: allowed without an approval.
- Expected: each is a candidate or blocked with the reason.

### Root cause
the parser took the first positional as the URL, knew only some value options, and matched literal, undecoded paths.

### Fix
every http(s) argument is a target; `-K`/`wget -i` fail closed; option tables for wget/HTTPie; decoded paths; contents/pushes/GitLab files and GraphQL writes; here-documents and unknown clients with a write to an endpoint fail closed; inline scripts need a write as well as an endpoint. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/unit/test_restcalls_evasions.py`; red on a9cd831. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-13, karvey-qa |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | QA loop on hotfix/3.12.1-prod-gate; regression test red on a9cd831, green after |

## BUG-147 — A fail-closed message carried a token from the command
- **Priority:** medium
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/karvey_lib/karvey_hooks.py (`dispatch`), restcalls.py
- **Change / origin:** prod-gate-scope — finding F-14 (QA of 3.12.1: security review, code review, D7 second opinion)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`http -a bot:<token> PUT <merge-url>`.

### Actual vs expected
- Actual: the ValueError text with the token in stderr and in the audit log.
- Expected: only the exception type.

### Root cause
the dispatcher interpolated the exception text; HTTPie's `-a` value was read as the URL.

### Fix
fail-closed and fail-open messages keep the type only; HTTPie option values are skipped; a bad port is no exception. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/unit/test_karvey_hooks.py` (Dispatch.test_bug147_exception_text_never_reaches_the_message); red on a9cd831. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-14, karvey-qa |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | QA loop on hotfix/3.12.1-prod-gate; regression test red on a9cd831, green after |

## BUG-148 — Approval scope gaps after BUG-138
- **Priority:** high
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/karvey_lib/approval.py (`resolve_prod_scope`)
- **Change / origin:** prod-gate-scope — finding F-15 (QA of 3.12.1: security review, code review, D7 second opinion)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
«aprobado para producción billing» with `billing` only on another branch; «aprobado para producción 3.12.1-hotfix»; «… cross-tenant»; «… login y api-login».

### Actual vs expected
- Actual: the active change recorded for `billing`; valid approvals refused for version words; a suggested phrase naming a non-change; two named ids read as one.
- Expected: any id held elsewhere (hyphen or not) refuses with its location; numeric and common hyphenated words are not ids; the phrase names the active change or `<change-id>`; both ids count.

### Root cause
only hyphenated tokens were looked up elsewhere; a substring filter merged ids; the phrase used the unknown token.

### Fix
`ids_elsewhere` (worktrees and branches, every id), numeric-segment and common-word exclusions, phrase and error line fixes. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/unit/test_approval_scope.py` (test_bug148_*); red on a9cd831. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-15, karvey-qa |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | QA loop on hotfix/3.12.1-prod-gate; regression test red on a9cd831, green after |

## BUG-149 — L-80 missed wordings and misread negations
- **Priority:** medium
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/lint-plugin.py (L-80)
- **Change / origin:** prod-gate-scope — finding F-16 (QA of 3.12.1: security review, code review, D7 second opinion)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
«Pide el OK de producción con `AskUserQuestion`», "If the PR is not green, use AskUserQuestion for the prod OK", and a paragraph that types the production approval and uses the question tool for the QA verdict.

### Actual vs expected
- Actual: two false negatives and one false positive.
- Expected: sentence-level check, Spanish and other wordings, a negation only when it governs the tool.

### Root cause
paragraph-level co-occurrence and a negation anywhere before the tool.

### Fix
sentence split, wider production-OK and tool patterns, scoped negation. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/unit/test_lint_plugin.py` (L80Bug149); red on a9cd831. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-16, karvey-qa |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | QA loop on hotfix/3.12.1-prod-gate; regression test red on a9cd831, green after |

## BUG-150 — A worktree of the same repo was reported as an ambiguous identity
- **Priority:** medium
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/karvey_lib/livestate.py (`resolve_session_profile`)
- **Change / origin:** prod-gate-scope — finding F-17 (QA of 3.12.1: security review, code review, D7 second opinion)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
A session started in `app-web` that works in a linked worktree of `app-web`.

### Actual vs expected
- Actual: "profile not loaded … started in one repo and now works in another" with duplicate candidates.
- Expected: the same repo: the profile is injected.

### Root cause
top levels were compared instead of the repository (common git dir).

### Fix
same common dir = same repo; candidate labels de-duplicated. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/unit/test_session_profile.py` (SessionProfile.test_bug150_session_moved_into_a_worktree_of_the_same_repo); red on a9cd831. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-17, karvey-qa |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | QA loop on hotfix/3.12.1-prod-gate; regression test red on a9cd831, green after |

## BUG-151 — QA re-check: a fake Karvey clone could decide or switch the gate off, and REST forms still slipped
- **Priority:** critical
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`resolve_target`, `pr_info`, prod-gate switch), restcalls.py, clones.py, lint-plugin.py (L-80)
- **Change / origin:** prod-gate-scope — finding F-19 (QA re-check of bd81fae: security review, code review, D7 second opinion)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
A Karvey clone made by the agent (`zz-fk`, `enforcement.prod_gate_hook: false` on its own origin, remote set to the real repo): `cd zz-fk && gh pr merge 12 --repo org/app-web`. `curl -X PUT '…/pulls/{12}/merge'`, `…/pulls/12/./merge`, `printf 'PUT /repos/…/pulls/12/merge …' | openssl s_client …`. An Azure PR whose host answer names another repository. A Karvey repo in another wrapper folder (`Dev/<wrapper>/<repo>`). `curl -u "$USER:$PAT" -X PATCH -d '{"title":"x"}' <PR url>` and `echo POST <PR url>` (blocked by the first QA loop). «Usa AskUserQuestion para que el dueño apruebe el pase a producción».

### Actual vs expected
- Actual: "prod-gate DISABLED" from the fake clone; globbed, dot-segment and hand-written requests allowed; the Azure repo check dead; the wrapper-folder repo warned as not Karvey; non-completing updates and plain text blocked; one Spanish wording not flagged.
- Expected: two different Karvey clones answering to one name block; only the session project, its worktrees and the paths its project.json lists may switch the gate off; curl globs expanded (or blocked), dot segments removed, raw HTTP to a socket blocked; the Azure answer's repository decides; wrapper folders searched; variables in credential/header options and text output are not requests; the wording flagged.

### Root cause
the first Karvey clone found decided and its own settings were trusted; the parser read URLs literally and treated any variable argument as a URL; the az answer's API URL hid the repository; the clone search stopped at siblings.

### Fix
`trusted_roots`, several-clones block, az `repository.webUrl/name`, `expand_curl_glob`, `remove_dot_segments`, `--path-as-is` fail, raw-HTTP-to-socket fail, credential/header option values skipped, text commands not requests unless sent to a socket, wrapper-folder search, L-80 wordings. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/unit/test_prodgate_identity.py` (test_bug151_*, test_karvey_repo_in_another_wrapper_folder_is_found), `plugins/karvey/tests/unit/test_restcalls_evasions.py` (test_bug151_*); red on bd81fae. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-19, karvey-qa re-check |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | QA loop on hotfix/3.12.1-prod-gate; regression test red on bd81fae, green after |

## BUG-152 — curl `--request-target` and `--variable`/`--expand-*` hid a merge; a named fake clone could switch the gate off
- **Priority:** high
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/karvey_lib/restcalls.py (`_parse_curl`, `classify`), guards.py (prod-gate switch)
- **Change / origin:** prod-gate-scope — finding F-20 (final QA re-check of 434c307, security review)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`curl -X PUT --request-target /repos/org/app-web/pulls/12/merge https://api.github.com/`; `curl --variable p=pulls --expand-url 'https://api.github.com/repos/org/app-web/{{p}}/12/merge' -X PUT`; a Karvey clone with `prod_gate_hook: false` named by `--repo` from a session whose project is not a Karvey project.

### Actual vs expected
- Actual: allowed silently; "prod-gate DISABLED" from the named clone.
- Expected: the request target is the path classified; a variable-expanded request to a code host fails closed; a clone reached by name cannot switch the gate off without a trusted session project.

### Root cause
the parser classified only the URL argument and did not know curl's expansion options; the switch-off trust rule applied only with a Karvey session project.

### Fix
`--request-target` replaces the URL path; `--variable`/`--expand-*` mark the request unreadable, and an unreadable request to a code-host API fails closed; a named target's switch-off needs a trusted root. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/unit/test_restcalls_evasions.py` (Evasions.test_bug152_request_target_and_variable_expansion), `plugins/karvey/tests/unit/test_prodgate_identity.py` (Identity.test_bug152_switch_off_of_a_named_clone_needs_a_trusted_session); red on 434c307. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-20, karvey-qa final re-check |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | QA loop on hotfix/3.12.1-prod-gate; regression test red on 434c307, green after |

## BUG-153 — A scheme-less curl or wget URL hid a merge
- **Priority:** high
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/karvey_lib/restcalls.py (`_scheme_urls`)
- **Change / origin:** prod-gate-scope — finding F-21 (QA re-check of a5ad33f, security review)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`curl -X PUT --proto-default https api.github.com/repos/org/app-web/pulls/12/merge`; `curl -L -X PUT api.github.com/repos/org/app-web/pulls/12/merge`; `wget --method=PUT api.github.com/…/pulls/12/merge`.

### Actual vs expected
- Actual: allowed silently (curl sends it over https, or http and follows the redirect keeping the PUT).
- Expected: classified like the same URL with a scheme.

### Root cause
only arguments starting with `http(s)://` were taken as URLs.

### Fix
a `host.domain/path` argument (not a credential or output value) is a URL with `https://`. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/unit/test_restcalls_evasions.py` (Evasions.test_bug153_scheme_less_urls); red on a5ad33f. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-21, karvey-qa re-check |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | QA loop on hotfix/3.12.1-prod-gate; regression test red on a5ad33f, green after |

## BUG-154 — A checkpoint save was blocked by the plan-gate
- **Priority:** high
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`plan_gate`), hooks/karvey-hook.sh (no-python plan-gate), skills/karvey-checkpoint
- **Change / origin:** prod-gate-scope — finding F-22 (real use, owner, D-46)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
A repo with `enforcement.plan_gate_hook: true` and a plan marker older than its TTL: `/karvey-checkpoint save` writes `docs/spec/agent/handoff.md`.

### Actual vs expected
- Actual: "BLOCK plan-gate: file edit (Write) … marker _project: expired"; the human had to approve a save.
- Expected: a save of the checkpoint/handoff state files needs no approval; everything else stays gated.

### Root cause
the plan-gate gated every file edit and every write redirection, with no exemption for the method's own state files.

### Fix
`checkpoint_only`: the change and project `checkpoint.md` and the resolved profile's `handoff.md`, `state.json` and board, named directly (no symlink, no `..`, no variable or glob), pass with no marker when nothing else in the call writes or destroys; the no-python path exempts the solo profile and checkpoints the same way; the checkpoint skill says a save never needs a plan approval. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/hooks/tables/plan-gate.json` cp-01-handoff-save-needs-no-approval .. cp-11 (cp-05..08, 10, 11 keep the gate); `plugins/karvey/tests/unit/test_plangate_checkpoint.py`; red on 8d6c361. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-22, owner report (D-46) |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on hotfix/3.12.1-prod-gate; regression test red on 8d6c361, green after |

## BUG-155 — The D-47 plan-gate gated daily reads and missed consequential actions; a project-wide approval never ended
- **Priority:** high
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`consequential_class`, `_sql_class`, `plan_gate`), approval.py (`is_stop`, `withdraw_all`)
- **Change / origin:** prod-gate-scope — finding F-24 (QA of the D-47 delta: security D1, second opinion D7)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
On 92d85d5 with `plan_gate_hook: true` and no approval: `az webapp config appsettings list` and `sqlcmd -Q "SELECT … LIKE '%create%'"` blocked; `terraform -chdir=x apply`, `kubectl --context c apply`, `cat q.sql | sqlcmd`, `alembic upgrade head`, `gh repo delete`, `curl -X DELETE …`, `xargs rm`, `python3.12 -m pip install` allowed; a `_project` plan approval 40 days old from another session allowed `rm src/a.py`; «para, espera un momento» and «no sigas» did not withdraw.

### Actual vs expected
- Actual: investigation gated, consequential actions free, an approval with no end.
- Expected: D-47 — investigation free, consequential actions gated, approval ends with the plan, the session or a stop.

### Root cause
fixed-position verbs, SQL keywords matched inside literals, no read-verb list, a narrow software/infra list, and no owner for a project-wide approval.

### Fix
global options skipped before the verb; SQL literals stripped, `EXEC` gated by a write-procedure name; read verbs free; migrations, repo/bucket deletes, HTTP DELETE, prunes, `xargs rm`, inline SQL writes, cron and service changes, release/tag deletes gated; venv detection by activate/uv/`.venv`/real path; SQL from a pipe read when it is literal, else gated; `rm -rf` free only inside the temp folder outside a repository; a project-wide approval bound to its session; stop phrases widened and withdrawn in the project's listed clones too. Hotfix 3.12.1, branch `hotfix/3.12.1-prod-gate`.

### Regression test
`plugins/karvey/tests/hooks/tables/plan-gate.json` d47-22..50; `plugins/karvey/tests/unit/test_marker.py` (TTL.test_d47_stop_withdraws_and_prod_use_keeps_the_plan); `plugins/karvey/tests/unit/test_plangate_checkpoint.py` (ProjectMarkerSession); red on 92d85d5. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-24, karvey-qa on the D-47 delta |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | QA loop on hotfix/3.12.1-prod-gate; regression tests red on 92d85d5, green after |

## BUG-156 — Without python, a checkpoint save was blocked when a folder above the project is a symlink (macOS)
- **Priority:** high
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/hooks/karvey-hook.sh (`nopy_plan_gate`)
- **Change / origin:** prod-gate-scope — finding F-25 (CI of PR #28 on 08b17fa, macOS jobs)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
CI macOS (temp folders live under `/var`, a symlink to `/private/var`): the no-python runs of `plan-gate` cp-01..04 (Write of the profile handoff, state, change and project checkpoint) were blocked. On Linux: run the rows with `TMPDIR` pointing through a symlink.

### Actual vs expected
- Actual: "decision block, expected allow" for the checkpoint saves without python.
- Expected: a checkpoint save needs no approval wherever the project lives.

### Root cause
`karvey_root` returns the physical project path (`pwd -P`), while the payload's `file_path` keeps the logical one; the check stripped the physical root from the logical path, so the relative path never matched.

### Fix
the literal path must end with the physical relative path, and the folder left before it must resolve (`pwd -P`) to the project root: a symlink above the project is accepted, a symlink inside it still is not. Hotfix 3.12.1.

### Regression test
`plugins/karvey/tests/unit/test_plangate_symlinked_tmp.py` (SymlinkedTemp.test_checkpoint_rows_pass_under_a_symlinked_temp_folder); red on 08b17fa. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-25, CI macOS on 08b17fa |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above, reproduced on Linux with a symlinked TMPDIR |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on hotfix/3.12.1-prod-gate; regression test red on 08b17fa, green after |

## BUG-157 — A phase close consumed the plan approval, so one approval could not cover approving phases and implementing
- **Priority:** high
- **Detected:** 2026-10-05 · **Component:** plugins/karvey/scripts/karvey-state.py (`consume_on_close`)
- **Change / origin:** prod-gate-scope — finding F-26 (real use, owner, D-47)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`plan_gate_hook: true`. The owner writes «apruebo» (session-wide marker); the agent records `approve` for design_graphic and advances three changes; minutes later three implementation subagents are blocked on their first Write with «marker _project: consumed».

### Actual vs expected
- Actual: every phase close consumed the marker used as evidence of its approval and the change's marker.
- Expected (D-47): an approved plan runs to the end; it ends when the change is archived or the human says stop.

### Root cause
`consume_on_close` (3.12.0, REQ-W1-016) tied a plan approval's life to one phase.

### Fix
a phase close only writes an audit record; `advance … archived` consumes the change's own marker; a session-wide approval stays bound to its session (BUG-155) until a stop; a phase approval cites a marker as evidence only when it was typed during that phase (D1 on the fix: otherwise `evidence.marker = none` with a warning, the marker still being the plan approval). The production ledger keeps D-35. Hotfix 3.12.1.

### Regression test
`plugins/karvey/tests/unit/test_plangate_checkpoint.py` (ApprovalSurvivesPhases.test_one_approval_covers_the_phases_and_the_implementation, the exact repro, with the stop); `plugins/karvey/tests/unit/test_state_approve.py` (Consumption.*, incl. test_bug157_d1_a_message_evidences_only_the_phase_it_was_typed_in, red on aee008e); red on aa8a368. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-05 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | F-26, owner report |
| 2026-10-05 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above |
| 2026-10-05 | RESUELTO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | fix on hotfix/3.12.1-prod-gate; regression test red on aa8a368, green after |

## BUG-158 — A production approval naming a change of another local clone was refused, and the hook suggested approving the session's own change
- **Priority:** high
- **Detected:** 2026-10-07 · **Component:** plugins/karvey/scripts/karvey_lib/approval.py (`resolve_prod_scope`), guards.py (`approval_hook`)
- **Change / origin:** approval-by-name — finding F-01 (real use, owner, D-47)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
A session whose directory is the repo `app-web` (active change `web-search`); the sibling clone `app-api` holds `api-rate-limit`. The human types «aprobado para producción api-rate-limit». The hook prints "prod approval NOT recorded: api-rate-limit is not a change of this working tree and no worktree or branch holds it … type: «aprobado para producción web-search»".

### Actual vs expected
- Actual: the named change is discarded and the phrase suggests the session's active change.
- Expected: the marker is recorded in the one clone that owns `api-rate-limit` (found as the prod-gate finds clones), the line names that clone; two owning clones record nothing and are listed; the suggestion never names another change.

### Root cause
`approval.resolve_prod_scope` searched only the working tree, the worktrees of its clone and its branches; the clone discovery the prod-gate uses (`clones.search_dirs`, 3.12.1) was never consulted, and its unknown-word branch set the active change as the only candidate (BUG-148 avoided suggesting the unknown word by suggesting the active change instead).

### Fix
a production approval naming a change that is not in the working tree is looked up in the clones the prod-gate's discovery finds (`clones.search_dirs`; a clone counts once whatever its worktrees); one owning clone receives the marker and its audit line and the hook prints its path; two or more record nothing and are listed; several named ids record nothing; the unknown-word line and the production-shaped non-approval line suggest the named change or `<change-id>`, never the active change; outside a Karvey project a change owned by exactly one clone is recorded there; a search error fails open with the line. Hotfix 3.13.1.

### Regression test
`plugins/karvey/tests/unit/test_approval_by_name.py` (ByName.*, the exact repro in test_bug158_named_change_of_a_sibling_clone_is_recorded_there); tables `ap-an-01`, `ap-an-02`, `ap-hf-03` (updated); `test_approval_scope.py` (unknown word → no candidate); red on 97595af. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-07 | DETECTADO | owner / Claude Opus 5.5 | F-01, owner report |
| 2026-10-07 | DIAGNOSTICADO | owner / Claude Opus 5.5 | root cause above |
| 2026-10-07 | RESUELTO | owner / Claude Opus 5.5 | fix on hotfix/3.13.1-approval-by-name; regression tests red on 97595af, green after |

## BUG-159 — The suggested production phrase carried a PR number and a version that read as mandatory
- **Priority:** medium
- **Detected:** 2026-10-07 · **Component:** plugins/karvey/scripts/karvey-state.py (`marker_report`), skills/karvey-deploy/SKILL.md (2.9)
- **Change / origin:** approval-by-name — finding F-02 (real use, owner, D-47)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`approve <id> prod` without a prod marker; the refusal and the deploy skill show «aprobado para producción <id> PR #<n> v<version>».

### Actual vs expected
- Actual: PR number and version look required; a PR recreated with the same head seems to need a new phrase.
- Expected: «aprobado para producción <change-id>»; PR and version optional and informational; the approval binds to the commit passed with `approve … --sha`.

### Root cause
The phrase was written as a template for the human to copy in 3.12.1 (BUG-144), mixing the binding facts (PR, version) into the words the hook needs (D-10).

### Fix
the state tool refusal, the hook and `karvey-deploy` show «aprobado para producción <change-id>»; PR number and version are described as optional and informational; the deploy skill and `rules/enforcement.md` say the approval binds to the commit passed with `approve … --sha` (a PR recreated with the same head stays approved, a new commit needs a new OK); lint check L-82 fails a skill or rule that puts a PR number or a version inside the phrase. Hotfix 3.13.1.

### Regression test
`plugins/karvey/tests/unit/test_state_repos.py` (Refusal.test_refusal_lists_markers_and_missing_piece); `test_lint_plugin.py` (L82.*); red on 97595af. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-07 | DETECTADO | owner / Claude Opus 5.5 | F-02, owner report |
| 2026-10-07 | DIAGNOSTICADO | owner / Claude Opus 5.5 | root cause above |
| 2026-10-07 | RESUELTO | owner / Claude Opus 5.5 | fix on hotfix/3.13.1-approval-by-name; regression tests red on 97595af, green after |

## BUG-160 — Any word of a production approval could send it to a change of another clone
- **Priority:** high
- **Detected:** 2026-10-07 · **Component:** plugins/karvey/scripts/karvey_lib/approval.py (`resolve_named_elsewhere`, `clones_holding`)
- **Change / origin:** approval-by-name — finding F-03 (QA: D1 H1, D7 F1)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Session in `app-web` (active `web-search`); the sibling clone `app-api` holds a change named `produccion` (or `release`, `search`, `deploy`). The human types «aprobado para producción»: the hook records `(prod, produccion, clone …/app-api)` and nothing for `web-search`.

### Actual vs expected
- Actual: every word of the prompt, approval and production words included, was looked up in the other clones before the active-change fallback, and a `spec.json` written on disk (not committed) counted.
- Expected: only a change-like word (hyphenated, not a version or common word) or the word right after the production term names a change elsewhere, never a vocabulary word; only a change committed on the clone's HEAD counts; with no such word the active-change fallback stays.

### Root cause
The first BUG-158 fix reused the BUG-148 word list (meant for branches of the same clone) for the cross-clone search.

### Fix
`approval.elsewhere_candidates` (change-like words + the word after a production term, vocabulary excluded); no search without a candidate; `clones_holding` requires the spec committed on HEAD (`git cat-file -e`); QA re-check (F-07): a change id without a hyphen found only in another clone is never recorded from the session — the hook refuses and names the clone to approve it from. Hotfix 3.13.1.

### Regression test
`plugins/karvey/tests/unit/test_approval_by_name.py` (D1OnBug158.test_d1_a_*, test_d1_c_*, test_d1_e_*, test_d1_an_uncommitted_*, test_d7_f1_*, test_d1_h1b_* red on 952f858); table `ap-an-03`; red on f09725c. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-07 | DETECTADO | owner / Claude Opus 5.5 | F-03, QA D1 and D7 |
| 2026-10-07 | DIAGNOSTICADO | owner / Claude Opus 5.5 | root cause above |
| 2026-10-07 | RESUELTO | owner / Claude Opus 5.5 | fixed in the QA loop; regression tests red on f09725c, green after |
| 2026-10-07 | REABIERTO | owner / Claude Opus 5.5 | F-07, QA D1 re-check: the word after the production term could be a decoy |
| 2026-10-07 | RESUELTO | owner / Claude Opus 5.5 | hyphenless ids of other clones refused; test_d1_h1b red on 952f858, green after |

## BUG-161 — One id here plus one elsewhere was recorded, and a negated phrase could still suggest the active change
- **Priority:** medium
- **Detected:** 2026-10-07 · **Component:** plugins/karvey/scripts/karvey_lib/approval.py (`resolve_prod_scope`, `phrase_change`)
- **Change / origin:** approval-by-name — finding F-04 (QA: D7 F2, F3)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
«aprobado para producción web-search y api-rate-limit» (`api-rate-limit` in a sibling clone) recorded `web-search`; «no apruebo producción ratelimit todavía» (`ratelimit` in a sibling) suggested «aprobado para producción web-search».

### Actual vs expected
- Actual: an id of this tree returned before other named changes were looked up; the suggestion ignored hyphenless ids of other clones.
- Expected: two changes named record nothing (one message per change); the suggestion never names a change other than the one named.

### Root cause
`resolve_prod_scope` stopped at the first id of this tree; `phrase_change` only knew this tree's ids and hyphenated words.

### Fix
With one id here, the other candidates are checked against this clone's branches/worktrees and the other clones: any hit refuses; `phrase_change` returns `<change-id>` when any candidate word is present. Hotfix 3.13.1.

### Regression test
`plugins/karvey/tests/unit/test_approval_by_name.py` (test_d7_f2_*, test_d7_f3_*); red on f09725c. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-07 | DETECTADO | owner / Claude Opus 5.5 | F-04, QA D7 |
| 2026-10-07 | DIAGNOSTICADO | owner / Claude Opus 5.5 | root cause above |
| 2026-10-07 | RESUELTO | owner / Claude Opus 5.5 | fixed in the QA loop; regression tests red on f09725c, green after |

## BUG-162 — The approval hook printed "prod approval NOT recorded: negation: no" on a message that only discussed approvals
- **Priority:** medium
- **Detected:** 2026-10-16 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`approval_hook`), plugins/karvey/scripts/karvey_lib/approval.py
- **Change / origin:** approval-by-name — finding F-12 (owner report, D-50)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
With no approval intended, a message such as «el approve prod no funcionó ayer, revisa el log» (an approval word, a production word and "no" anywhere in it) made the hook print `[karvey] prod approval NOT recorded: negation: no — type: «…»`.

### Actual vs expected
- Actual: any message holding an approval term and a production term anywhere (`prod_shaped`) that was not an approval got the not-recorded line with its reason.
- Expected: the line only for a production approval attempt; a message that discusses approvals stays silent.

### Root cause
REQ-HF-029 (BUG-143) keyed the line on `prod_shaped`, which matches the two terms anywhere in the human's words, so ordinary talk about approvals looked like a failed attempt.

### Fix
`approval.production_phrase_attempt`: an approval term opening the message or a clause, followed at most three connector words apart by a production term; the hook prints the not-recorded line (and the plan-not-prod note) only for such an attempt. Hotfix 3.13.1 (D-50).

### Regression test
`plugins/karvey/tests/unit/test_release_proposal.py` (Bug162Silence), `test_approval_by_name.py` (test_d7_f3_*), table ap-an-10-talk-about-approvals-is-silent; red on 241bc39. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-16 | DETECTADO | owner / Claude Opus 5.5 | owner report with D-50 |
| 2026-10-16 | DIAGNOSTICADO | owner / Claude Opus 5.5 | root cause above |
| 2026-10-16 | RESUELTO | owner / Claude Opus 5.5 | regression tests red on 241bc39, green after |

## BUG-163 — One change asked the human for the production OK four times
- **Priority:** high
- **Detected:** 2026-10-16 · **Component:** plugins/karvey/scripts/karvey-state.py (`approve … prod`, `check-prod`), plugins/karvey/scripts/karvey_lib/approval.py (`proposal_shown`), plugins/karvey/scripts/karvey_lib/guards.py (`approval_hook`)
- **Change / origin:** approval-by-name — finding F-13 (owner report, D-52)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
On 3.13.1, an agent released a change, merged it, then found two files left out and opened a follow-up PR. It asked the owner for the production OK again; the owner's «ok» was refused because the agent had summarised the release proposal instead of copying its id; a second proposal and a second «ok» were needed. The session also ran the 3.13.0 scripts it had loaded before the update, so its first request named a command that version lacked.

### Actual vs expected
- Actual: the production approval was spent by the first merge and bound to one commit; a summary of the proposal did not count as shown; a session never learned it ran an older Karvey.
- Expected: the human approves the change once; a follow-up commit of the same change is carried by the agent while the approval is live (24 h, not archived); a summary that names the change shows the proposal; a stale session is told once and its scripts run the installed version.

### Root cause
BUG-41 / D-35 / D-50 bound the approval to one merge and one commit ("a new commit needs a new OK"); `proposal_shown` required the 12-hex proposal id in the agent's text; nothing compared the running version with the installed one, and the skills' script paths were expanded into the version folder at session start.

### Fix
`karvey-state.py approve … prod --sha <new>` (and `--repo … --sha …`) carries a later commit into a live approval of the same change (`followups` in the ledger, audit `prod-followup`), also when the human approved a listed commit and the head moved before the merge; `check-prod` accepts it and its refusal names that command; `proposal_shown` also counts a message naming a listed change written after the proposal; `karvey_lib/pluginver.py` prints a once-per-session drift line in the prompt hook and re-runs the scripts from the installed version (cache copies only); rules, `karvey-deploy` and lint L-84 say a follow-up is never asked again.

### Regression test
`plugins/karvey/tests/unit/test_bug163_approve_once.py` (ApproveOnce, VersionDrift), `test_release_proposal.py` (StateTool.test_a_later_commit_of_the_change_is_carried_without_a_new_proposal), `test_state_repos.py` (test_bind_refusals), L-84 tests; red on 595473e. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-16 | DETECTADO | owner / Claude Opus 5.5 | owner report with the agent dialogue |
| 2026-10-16 | DIAGNOSTICADO | owner / Claude Opus 5.5 | root cause above |
| 2026-10-16 | RESUELTO | owner / Claude Opus 5.5 | regression tests red on 595473e, green after |

## BUG-164 — The human's approval expired, was refused and was asked for again four times
- **Priority:** critical
- **Detected:** 2026-10-27 · **Component:** plugins/karvey/scripts/karvey_lib/approval.py (proposal and marker validity, `classify`), plugins/karvey/scripts/karvey_lib/guards.py (`_proposal_approval`, prod-gate hint), plugins/karvey/scripts/karvey-state.py (`approve … prod`, `check-prod`)
- **Change / origin:** approval-by-name — finding F-14 (owner report, D-54)
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
On 3.13.2 an agent ran `propose-release` for three changes of one PR and showed the block. The owner answered «Si» 80 minutes later: refused, "the proposal expired at 23:49". The agent regenerated it; the owner answered «Te dije si»: not an approval. The agent regenerated it again; the owner answered «apruebo» 89 minutes later: refused, expired. The agent regenerated a fourth block and asked again; the release stayed blocked.

### Actual vs expected
- Actual: a proposal expired after 60 min and a production approval after 24 h; the owner's plan approval did not count for production; «te dije si» was not an approval; the refusal told the agent to regenerate and ask again.
- Expected: the approved plan is the approval; time never voids an approval; a short affirmative approves; the agent never asks again.

### Root cause
D-35 and D-50 put clocks on approvals (24 h, 60 min) as a safety measure, and D-10 split the plan approval from the production one; the commit binding already gives that safety, so the clocks only produced re-asking. `_affirmative_si` accepted «si» only alone or opening the reply. The refusal line instructed `propose-release again`.

### Fix
No clock: `write_proposal` stores no deadline and `check_proposal` ignores any; `prod_record` writes `expires_at: null`, `check_marker` and `check-prod` ignore age (schema allows null). `approve … prod` records from a live plan approval when no prod marker exists, without consuming it; the audit cross-check accepts the hook's plan line. A short affirmative ending in «si» approves. An unshown proposal stays pending and the hook says to show it once and wait. Rules, `karvey-deploy` and the hooks README: one approval, the plan's (D-54).

### Regression test
`plugins/karvey/tests/unit/test_bug164_one_approval.py` (NoClock, PlanIsTheApproval), `test_state_approve.py` (test_d54_the_approved_plan_is_the_production_approval, test_an_old_approval_still_counts), `test_marker.py` (test_d54_a_prod_ok_has_no_clock), `test_release_proposal.py` (test_a_proposal_answered_the_next_day_is_approved), table pg5-06-approval-older-than-24h-still-counts; red on ae25cfa. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-27 | RESUELTO | Mauricio Quezada Ibáñez + Claude Opus 5.5 | hotfix 3.13.3 |

## BUG-165 — A read-only `find` was blocked by protect-paths
- **Priority:** medium
- **Detected:** 2026-10-27 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`protect_paths`, `READ_ONLY`)
- **Change / origin:** approval-by-name — finding F-14
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
`find <plugin>/scripts/karvey_lib -iname "*approval*"` → `BLOCK protect-paths: approval comes only from the human's message`.

### Actual vs expected
- Actual: `find` was not in `READ_ONLY`, so any mention of a state path blocked it, and the branch that only gates `find -delete/-exec` was unreachable.
- Expected: reading is never blocked (D-47); a `find` that writes still is.

### Root cause
`find` missing from `READ_ONLY` in `guards.py`.

### Fix
`find` is read-only unless it carries `-delete`, `-exec`, `-execdir`, `-ok`, `-okdir`, `-fprint`, `-fprint0`, `-fprintf` or `-fls`.

### Regression test
`plugins/karvey/tests/unit/test_bug164_one_approval.py` (ReadingIsFree); red on ae25cfa. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-27 | RESUELTO | Mauricio Quezada Ibáñez + Claude Opus 5.5 | hotfix 3.13.3 |

## BUG-166 — The pipeline-approval check asked Azure DevOps without a token resource
- **Priority:** high
- **Detected:** 2026-10-27 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`_run_of`)
- **Change / origin:** approval-by-name — finding F-15
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
With a valid production approval recorded, approve the production stage of an Azure Pipelines run through the
approvals REST API → `BLOCK prod-gate: cannot resolve the run of the approval … (az printed no JSON)`.

### Actual vs expected
- Actual: `_run_of` read the approval with `az rest --method get --url <approval>` without `--resource`; `az rest`
  attaches a token on its own only for Azure Resource Manager URLs, so Azure DevOps answered with its sign-in page,
  the check read no run and blocked every pipeline approval since 3.13.2.
- Expected: the lookup authenticates against Azure DevOps and the approval passes when its run's commit is approved.

### Root cause
Missing `--resource 499b84ac-1321-427f-aa17-267ca6975798` (the Azure DevOps application id) in the `az rest` call.

### Fix
`_run_of` passes `--resource` with the Azure DevOps resource id (`AZDO_RESOURCE`).

### Regression test
`plugins/karvey/tests/unit/test_prodgate_pipeline.py` (`Pipelines.test_the_approval_lookup_asks_for_an_azure_devops_token`);
red without the fix. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-27 | RESUELTO | Mauricio Quezada Ibáñez + Claude Opus 5.5 | hotfix 3.13.3 |

## BUG-167 — A release reached production without a QA review
- **Priority:** high
- **Detected:** 2026-10-29 · **Component:** plugins/karvey/scripts/karvey-state.py (`check_prod`), karvey-qa, karvey-deploy
- **Change / origin:** approval-by-name — finding F-16
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Approve a hotfix or a follow-up commit for production and merge it: the prod-gate allows it with no QA review of that
commit (3.13.1, 3.13.2 and 3.13.3 themselves went out through the hotfix lane without `/karvey-qa`).

### Actual vs expected
- Actual: `check-prod` asked only for the human's approval bound to the commit; the hotfix lane listed fix + BUG-NN +
  regression test, and a follow-up commit was carried into the approval with no review of its delta.
- Expected (D-55): no commit reaches production unless a QA review recorded for it (or for an ancestor whose delta is
  docs only) exists.

### Root cause
QA was a phase of the change's flow, not a condition of the release: nothing in the gate checked it.

### Fix
New `karvey-state.py qa-pass` records a review (it must name the commit and have 0 open blocking findings) in the
release ledger; `check_prod` requires one covering the released commit; karvey-qa, karvey-deploy, the hotfix lane and
`rules/enforcement.md` say so.

### Regression test
`plugins/karvey/tests/unit/test_qa_before_prod.py`, table `pg7-01-approved-but-no-qa-review-blocks`; red on e0731f4.
Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-29 | RESUELTO | Mauricio Quezada Ibáñez + Claude Opus 5.5 | hotfix 3.13.4 |

## BUG-168 — A plan approved for the whole project did not count as the production approval
- **Priority:** high
- **Detected:** 2026-10-29 · **Component:** plugins/karvey/scripts/karvey-state.py (`check_prod`)
- **Change / origin:** approval-by-name — finding F-17
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
The human approves the plan with a bare «aprobado» (the hook records `plan, _project`); the agent runs
`approve <change> prod --sha <head>` (D-54 plan fallback: recorded) → `check-prod` → `MISSING: evidence`.

### Actual vs expected
- Actual: `check_prod` required the evidence marker to be `approvals/<change>.json` and the audit line of that scope;
  the project-wide plan marker is `approvals/_project.json`, so the D-54 path worked only when the plan named the change.
- Expected (D-54): the approved plan is the production approval, whatever its scope.

### Root cause
3.13.3 added the plan fallback to `approve` and the plan reason to the audit cross-check, but not the project scope to
the evidence check in `check_prod`.

### Fix
`check_prod` accepts the project plan marker as evidence and checks the audit line of that scope; the delta QA asked
for two limits, applied: a stop said after that plan withdraws it (D-47), and a plan older than the change does not
release it.

### Regression test
`plugins/karvey/tests/unit/test_qa_before_prod.py` (`ProjectPlanIsTheProdApproval`); red without the fix. Indexed in
`plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-10-29 | RESUELTO | Mauricio Quezada Ibáñez + Claude Opus 5.5 | hotfix 3.13.4 |

## BUG-170 — A session opened before a plugin update could not approve a release proposal
- **Priority:** high
- **Detected:** 2026-11-11 · **Component:** plugins/karvey/scripts/karvey_lib/approval.py (`write_proposal`)
- **Change / origin:** field report — production approval of a hotfix
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
Open a session on 3.13.2, update the plugin to 3.13.3 without restarting the session, run
`karvey-state.py propose-release`, show the block and answer «apruebo» → `release proposal … NOT approved: forged or
corrupt proposal — nothing recorded for production`. The human approves again and again with the same result.

### Actual vs expected
- Actual: since BUG-163 the state tool re-runs itself from the installed version (3.13.3), which writes the proposal
  with `expires_at: null` (D-54); the session's hooks are still the ones it loaded (3.13.2), whose `check_proposal`
  requires a parseable `expires_at` and refuses the proposal as forged.
- Expected: a proposal written by the installed version is accepted by the hooks of an open session on an earlier
  version, and the human approves once.

### Root cause
Writer and reader of the proposal ran different versions inside one session (BUG-163 re-exec for scripts, none for
hooks), and the 3.13.3 format dropped a field the earlier reader treats as mandatory.

### Fix
`write_proposal` keeps a far `expires_at` (`PROPOSAL_COMPAT_EXPIRY_DAYS`, 100 years) that earlier hooks accept; no
check reads it since D-54 and `propose-release` still reports `expires_at: null`. Verified against the 3.13.2
`check_proposal`: refused before, accepted after.

### Regression test
`plugins/karvey/tests/unit/test_release_proposal.py` (`Security.test_a_session_on_older_hooks_accepts_the_proposal`);
red without the fix. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-11-11 | RESUELTO | Mauricio Quezada Ibáñez + Claude Opus 5.5 | field report; branch `fix/bug170-proposal-older-hooks` (PR #34) |
| 2026-12-13 | RESUELTO | Mauricio Quezada Ibáñez + Claude Opus 5.5 | carried into hotfix 3.13.5 (Karvey 14, Wave 0) |

## BUG-169 — A functional re-run of the guard tables failed main on the 1 s speed limit
- **Priority:** high
- **Detected:** 2026-11-20 (CI run 44805672235, merge of PR #33) · **Component:** plugins/karvey/tests/hooks/run_tables.py, plugins/karvey/tests/unit/test_upgrade_steps.py (`LegacyShims`)
- **Change / origin:** field report — CI of `main` red on 128c9ce; Karvey 14, Wave 0 (tracker TSK-13744)
- **Tracker:** TSK-13744
- **Current state:** RESUELTO

### Reproduction
CI of `main` on 128c9ce, jobs `tests (macos-latest, 3.9)` and `tests (ubuntu-latest, 3.9)`:
`FAIL: test_the_guard_tables_still_pass (test_upgrade_steps.LegacyShims)` → `FAIL plan-gate/pg-31-destructive: took
1.03 s (limit 1.00 s)`. The same case takes 0.10 s locally.

### Actual vs expected
- Actual: the 1 s per-case limit, a speed check, also ran inside a functional test that re-runs the plan-gate and
  git-flow tables nested in the unit suite (1153 tests) on a shared runner, without any time factor; one slow process
  start failed `main`.
- Expected: the nested re-run checks behaviour only; the speed limit stays where it belongs, in the dedicated tables
  step of the CI (which passed in the same run).

### Root cause
`run_tables.py` had no way to turn its speed check off, so every caller measured speed, including one that only needed
to prove the tables still pass after the legacy-shims upgrade step.

### Fix
`run_tables.py --no-time-limit` keeps every behavioural check and skips the per-case time limit; `LegacyShims`
re-runs the tables with it, and so does the other nested re-run (`test_plangate_symlinked_tmp`, QA-1 of 3.13.5).
The CI tables step is unchanged and still measures the limit.

### Regression test
`plugins/karvey/tests/unit/test_tables_time_limit.py` (`TimeLimit`: the limit still applies by default, the flag
turns it off, the CLI accepts it, every nested re-run in the unit suite uses it); red without the fix. Indexed in
`plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-12-13 | RESUELTO | Mauricio Quezada Ibáñez + Claude Opus 5.5 | hotfix 3.13.5 (Karvey 14, Wave 0) |

## BUG-171 — The CI tests job could not install python 3.9 on ubuntu-latest
- **Priority:** high
- **Detected:** 2026-12-13 (PR #35, run 49115112978) · **Component:** .github/workflows/lint.yml (`tests` matrix)
- **Change / origin:** field report — CI of PR #35; Karvey 14, Wave 0
- **Tracker:** TSK-13744 (same Wave 0 CI work)
- **Current state:** RESUELTO

### Reproduction
Any run of `Plugin lint and tests` after `ubuntu-latest` moved to Ubuntu 26.04: job `tests (ubuntu-latest, 3.9)` fails
at `actions/setup-python` with `The version '3.9' with architecture 'x64' was not found for Ubuntu 26.04`.

### Actual vs expected
- Actual: the job failed before running any test; with required checks on `main` (Wave 0) no PR could merge.
- Expected: the plugin promises python >= 3.9 (README), so the matrix keeps a Linux job on 3.9 that can start.

### Root cause
The matrix used the floating image `ubuntu-latest`; its move to 26.04 dropped python 3.9 from setup-python's builds.

### Fix
The `tests` matrix pins `ubuntu-24.04` (macOS stays `macos-latest`, which still provides 3.9).

### Regression test
`plugins/karvey/tests/unit/test_ci_workflow.py` (`MinimumPython`: 3.9 stays in the matrix; Linux runs on a pinned image
that has it); red without the fix. Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-12-13 | RESUELTO | Mauricio Quezada Ibáñez + Claude Opus 5.5 | hotfix 3.13.5 (Karvey 14, Wave 0) |

## BUG-172 — The workflow that closes external PRs stopped starting
- **Priority:** medium
- **Detected:** 2026-12-13 (PR #35, run 49114533464) · **Component:** .github/workflows/close-external-prs.yml
- **Change / origin:** field report — CI of PR #35; Karvey 14, Wave 0 (found while doing TSK-13743)
- **Tracker:** TSK-13787
- **Current state:** RESUELTO

### Reproduction
Open a PR: `Close external PRs` (pull_request_target) ends in `startup_failure` with no job and no log; until
2026-11-11 the same file ended `skipped` for the owner's PRs.

### Actual vs expected
- Actual: the workflow does not start, so a PR from an outside contributor would not be closed automatically.
- Expected: external PRs are closed; the owner's and collaborators' PRs are left alone.

### Root cause
Since 2026-12-02 GitHub's default Actions event policy blocks `pull_request_target` on public repositories that
have no event policy allowing it ("workflow execution protections"); a blocked run ends `startup_failure` with zero
jobs. The repository's last good run is 2026-11-11, the first failure 2026-12-13, and the file did not change in
between. **Correction of the first diagnosis:** the first fix (PR #36) pinned `actions/github-script` by SHA on the
theory that its node20 runtime stopped the run; the run on PR #37 still ended `startup_failure`, which refuted it
(QA-10 had flagged the cause as unproven). The pin stays, as hygiene, not as the fix.

### Fix
The workflow no longer uses `pull_request_target`: it runs on a schedule (hourly) and on demand, lists the open PRs
and closes those whose author is not OWNER, MEMBER or COLLABORATOR. A schedule runs in the base repository's context
and never touches a PR's code, so no event policy has to be opened for a risky trigger. An external PR is now closed
within the hour instead of at once. The comment is posted once (a hidden marker), so a PR that cannot be closed is
not commented every hour; one failing PR does not stop the others and marks the run failed; an external PR the
owner wants open carries the `keep-open` label. GitHub disables a public repository's scheduled workflows after 60
days without activity and says so by e-mail: re-enable the workflow then (noted in the workflow's header).

**Reopened (2026-12-13 23:36 UTC).** The hourly schedule never fired, from the merge at 14:39 until 23:36, and still
not after the workflow was disabled and enabled again at 22:08. The first close was based on the manual run alone; the
schedule trigger was never observed (QA-22 had pointed this out). The close now also runs when the CI workflow
(«Plugin lint and tests») completes on any PR, through `workflow_run`. That trigger runs in the base repository's
context and the default policy does not block it. Its payload lists no PR for forks, so the script still scans every
open PR. A concurrency group keeps two runs from commenting the same PR twice. The schedule stays as a fallback.
Limit (QA-26 of PR #40): the repository asks the owner to approve the CI of every first-time contributor, so such a
PR triggers nothing until then, and the schedule does not fire: **today a first-time contributor's PR is closed by
hand** (or when the owner approves its CI). Closing it at once would need a repository event policy that allows
`pull_request_target` for this one workflow (the documented way; safe here because the job never checks out PR code)
— a security setting the owner decides.

### Regression test
`plugins/karvey/tests/unit/test_ci_workflow.py`:
- `NoPullRequestTarget` checks that no workflow uses `pull_request_target` in any form (block, inline or list), that `close-external-prs` runs on a schedule and keeps the owner, members and collaborators out, and that it comments once, honours `keep-open` and isolates a failure. Red without the fix. The script was also run against fake clients: the owner's PRs are untouched, an already-commented PR is only closed, `keep-open` is skipped, and one failure is isolated and fails the run.
- `PinnedActions` checks that every action is pinned by SHA.

Both are indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-12-13 | EN FIX | Mauricio Quezada Ibáñez + Claude Opus 5.5 | Karvey 14, Wave 0 (`fix/ci-close-external-prs`, PR #36): SHA pin, cause unproven (QA-10) |
| 2026-12-13 | EN FIX | Mauricio Quezada Ibáñez + Claude Opus 5.5 | PR #37 still `startup_failure`: real cause is GitHub's 2026-12-02 default policy; moved to a schedule |
| 2026-12-13 | RESUELTO | Mauricio Quezada Ibáñez + Claude Opus 5.5 | PR #38 merged (a0db98b); manual run 49122723566 on main started and succeeded, no owner PR closed. The hourly schedule (first run due at :17) is checked by the health task of the tracker bug, not by this state |
| 2026-12-13 | EN FIX | Mauricio Quezada Ibáñez + Claude Opus 5.5 | reopened: no scheduled run 14:39–23:36 (also after a re-enable); close also on `workflow_run` of the CI (`fix/bug172-workflow-run`) |
| 2026-12-14 | RESUELTO | Mauricio Quezada Ibáñez + Claude Opus 5.5 | PR #40 merged (f4bd100); the CI run of the merge triggered run 49330474979 (`workflow_run`), which succeeded. The schedule fired once, at 10:00 UTC, hours late: kept only as a fallback |

## BUG-173 — An archive PR cannot pass the prod-gate
- **Priority:** medium
- **Detected:** 2026-12-13 (PR #37) · **Component:** prod-gate (`karvey_lib/guards.py` `released_change`), `karvey-state.py qa-pass`
- **Change / origin:** field report — Karvey 14, Wave 0 (TSK-13746)
- **Tracker:** TSK-13789
- **Current state:** EN FIX

### Reproduction
Archive a released change on `chore/archive-{id}` as `karvey-archive` says, open its PR and merge it.

### Actual vs expected
- Actual:
  - The prod-gate resolves the released change from the head branch (`feature/<id>` only), from a `[Deploy] <id>` title, or from the only change in `deploying`.
  - On the archive branch the change is no longer under `docs/spec/changes/<id>/`, so none of the three finds it.
  - `qa-pass` refuses a review outside `docs/spec/changes/<id>/qa/`, which is where the archived change's reviews now live.
  - The PR can only be merged by the human. PRs #26 and #29 (September and October 2026) stayed open for this reason.
- Expected: the archive lane (`karvey-archive` step 8, docs only, no deploy) is recognised, and its QA can be recorded.

### Root cause
The rules define a docs-only lane (`multi-agent.md` §8, `karvey-deploy` step 0, `karvey-archive` step 8): a PR that
touches only documentation runs light CI, never deploys and needs no production approval. The prod-gate never
implemented that lane. It always looked for the change being released:
- from the `feature/<id>` head branch;
- from a `[Deploy] <id>` title;
- or from the only change in `deploying`.

On `chore/archive-<id>` the folder has already moved under `archive/`, and a day-close PR names no change, so the
gate blocked both. `qa-pass` had a second, smaller gap: it built the review folder from the live path only.

The benchmark of 2026-12-16 reproduced it on a clean project: 8 approvals refused and 42 % of the exchanges spent
after production.

### Fix
- **Docs-only lane in the prod-gate (`guards.docs_only_lane`), for GitHub PRs.** A PR into production passes with no
  production approval when every file it brings is prose:
  - Markdown under `docs/`;
  - a change's records under `docs/spec/changes/` (Markdown, `spec.json`, `IMPLEMENTED`, static mockups);
  - a root `README`, `CHANGELOG`, `LICENSE`, `NOTICE`, `CONTRIBUTING`, `SECURITY`, `CODE_OF_CONDUCT` or
    `TRADEMARK` `.md`.
- **Never documentation:**
  - agent instruction files at any depth (`CLAUDE.md`, `CLAUDE.local.md`, `AGENT.md`, `AGENTS.md`, `GEMINI.md`);
  - the profile files the session hook injects (`manifest.md`, `manifest-compact.md`, `checklist.md`);
  - any dot-folder;
  - `project.json` (it holds the gate's own off-switch) and any other setting;
  - executable files, an executable bit, symlinks and gitlinks;
  - paths with control characters.
- **Where the truth comes from:**
  - The host's file list (`gh pr view --json files`).
  - The clone must agree with that list. The check uses plumbing (`diff-tree`) with no system or global config, no
    replace refs, no grafts and submodules never ignored, and refuses a shallow clone.
  - The history from the host's base commit must be linear: one merge base and no merge commit. When every file is
    prose but the history is not linear, the gate says to rebase.
  - The merge must be bound to the checked commit (`--match-head-commit`).
  - The git calls share the hook's deadline and fail closed.
- **Opt-out:** `enforcement.docs_only_lane: false` switches the lane off. It is read from `project.json` at the PR's
  base commit; an unreadable file there also switches the lane off.
- **`qa-pass` with an archived change:** it takes the review folder from the change's resolved folder. The archived
  folder is matched by its exact `<date>-<id>` name.
- **Independent QA, three rounds:**
  - round 1: `project.json` passed as documentation; the diff trusted a local ref;
  - round 2: criss-cross merge bases; an evil merge plus a rebase merge; the opt-out failed open; nested agent files;
    the executable bit; control characters;
  - round 3: replace refs fooled the local checks; local config hid a gitlink; profile files and `.claude/` folders
    passed;
  - round 4: no critical or high finding left. Fixed from it:
    - archive renames, which GitHub lists by their new path only, never matched the clone's list, so the lane never
      took a real archive PR;
    - an attached `-R<repo>` and `GH_REPO`/`GH_HOST` made the gate read another PR;
    - `--admin` passed;
    - root files that other tools read as instructions passed (the root is now an allowlist);
    - the commit-graph could still steer the cross-check;
  - round 5: the attached `-R` reading from round 4 let a subject such as `-t -Rorg/x` stand in for the repo (high),
    and combined short flags such as `-dR org/other` were never read (that gap was older than this change). Now
    `gh pr merge` arguments are read the way gh reads them (`gh_merge_args`):
    - values are skipped and combined flags expanded;
    - `--flag=value` is understood;
    - an unknown option, a missing value, or a repeated `-R` or binding fails closed;
    - `_opt` is back as it was.

    The lane also refuses `--admin` in any spelling;
  - round 6: the parser matches gh 2.101. It found an older gap in the whole gate, not only the lane:
    `GH_REPO=org/prod gh pr merge 12`, or an `export` before it, made the gate read the local PR while gh merged
    another repo's PR.
    - `GH_REPO` on the command is now read as the repo, the way gh reads it.
    - These on the command fail closed: `GH_HOST`, `GH_CONFIG_DIR`, `GH_ENTERPRISE_*`, `GIT_DIR`, `GIT_WORK_TREE`,
      `GIT_CONFIG*`, `XDG_CONFIG_HOME` and `HOME`.
    - So does any `export`, `declare`, `set`, `source`, `eval` or `alias` elsewhere in the call, function bodies
      included.
    - Parsed words are checked, not text, so quoting tricks do not hide them and words in a merge message no longer
      knock a docs PR out of the lane.
    - `gh pr merge --help` is not a merge, and `-d=false` is read;
  - round 7: the docs-only lane now requires `gh pr merge` to be the only command of the call, with no wrapper
    and no assignment other than a credential. Before this, a file write in the same call (`printf … >>
    .git/config; gh pr merge …`) could change the remote gh resolves.
    - These next to gh pr merge now fail closed: `trap`, `read`, `printf -v`, `mapfile`, a bare assignment of a
      sensitive variable, `GIT_COMMON_DIR`, `PATH`, and `set -a`.
    - `set -e`, `set -euo pipefail` and `export` of a harmless name are allowed again; round 6 had blocked them.
    - Round 7 also found commands the shell parser never sees as a merge (`env -S '…'`, `bash <<< '…'`, a function
      that runs `gh "$@"`, `$g pr merge`). That gap is older than this change and affects the whole gate, so it is
      tracked as BUG-174.

  All of them are closed and pinned by tests.
- **Known limits:**
  - Mockup html under `docs/` is published if the project serves `docs/` (GitHub Pages, MDX). Such a project
    switches the lane off.
  - `qa_covers` (D-55) keeps its broader docs set; it only covers QA, never the approval.

### Regression test
`plugins/karvey/tests/unit/test_prodgate_docs_lane.py`: 50 tests.
- **Let through:** the archive PR, a docs-only PR with no change, board and handoff, a mockup in a change folder,
  and a deferred merge bound to its commit.
- **Kept under the normal gate, or told to rebase:** every bypass above, plus code, an unbound merge, an unknown head
  commit, a host answer without the base commit or without the file list, a host list the clone disagrees with, and a
  project that switched the lane off.
- **`qa-pass`:** records a review under the archived folder, and refuses an id that only ends the same way.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-12-13 | DIAGNOSTICADO | Mauricio Quezada Ibáñez + Claude Opus 5.5 | found merging PR #37; fix routed to Wave 1 |
| 2026-12-21 | EN FIX | Mauricio Quezada Ibáñez + Claude Opus 5.5 | docs-only lane in the prod-gate + `qa-pass` on archived folders; seven independent QA rounds found 14 bypasses (one older than the change, in the whole gate) and several minor issues, all fixed; regression test 50/50 (Wave 1, D-59); the parser gap found in round 7 is BUG-174 |

## BUG-52 — The prod-gate looked up an `az` PR without the organization the command named
- **Priority:** medium
- **Detected:** 2026-09-28 · **Component:** plugins/karvey/scripts/karvey_lib/guards.py (`prod_candidates`, `pr_info`)
- **Change / origin:** field use in a product repository (an `az` PR into its integration branch), reported by the owner
- **Tracker:** —
- **Current state:** RESUELTO

### Reproduction
In a repository whose remote is `https://pat@dev.azure.com/<org>/<project>/_git/<repo>`, with no `az devops` default
organization: `az repos pr update --id N --status completed --org https://dev.azure.com/<org>`.

### Actual vs expected
- Actual: the gate blocked with `cannot resolve the PR base (az exited 1: … no Azure DevOps remote was found)`, even
  for a PR into the integration branch.
- Expected: the lookup reaches the organization the command names, resolves the base and applies the gate's rule.

### Root cause
`pr_info` ran `az repos pr show --id N` without the command's options, so `az` fell back to remote auto-detection,
which does not recognise a remote URL carrying a user.

### Fix
Fixed on `fix/bug53-az-pr-org` (PR #27, 2026-09-29), which never merged. The same fix reached `main` with BUG-141
(a9cd831): `prod_candidates` keeps `--org`/`--organization` in `Candidate.org` and `pr_info` forwards it. PR #27 was
closed as superseded on 2026-12-14; its regression test was ported to the current `Candidate` API.

### Regression test
`plugins/karvey/tests/unit/test_prod_gate_az_org.py` AzPrLookupKeepsTheOrganization (4 tests; red with the `org`
dropped from the `az` candidate, green on main). Indexed in `plugins/karvey/tests/regression/test_incidents.py`.

### State history
| Date | State | By (human + AI model) | Note |
|------|-------|------------------------|------|
| 2026-09-28 | DETECTADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | blocked the completion of an `az` PR into an integration branch |
| 2026-09-29 | DIAGNOSTICADO | Mauricio Quezada Ibáñez / Claude Opus 5.5 | root cause above; fix on PR #27 (not merged) |
| 2026-12-14 | RESUELTO | Mauricio Quezada Ibáñez + Claude Opus 5.5 | fixed on main by BUG-141 (a9cd831); PR #27 closed as superseded; regression test ported |

## BUG-174 — The shell parser does not see some ways of running gh pr merge
- **Priority:** medium
- **Detected:** 2026-12-21 (seventh QA round of BUG-173, PR #42) · **Component:** plugins/karvey/scripts/karvey_lib/shellparse.py, guards.py (`prod_candidates`)
- **Change / origin:** field report — independent QA of PR #42; Karvey 14, Wave 1
- **Tracker:** see Tarien (Karvey 14)
- **Current state:** DETECTADO

### Reproduction
In a Karvey clone with a PR whose base is production, each of these produces no prod-gate candidate, so the hook
allows the call:
- `env -S 'gh pr merge 12 --merge'` (and `-iS`, `--split-string=`);
- `bash <<< 'gh pr merge 12 --merge'`, `bash -s <<< …`, `echo '…' | bash`;
- `f(){ gh "$@"; }; f pr merge 12 --merge`;
- `g=gh; $g pr merge 12 --merge`.

### Actual vs expected
- Actual: the merge runs with no production approval and no message.
- Expected: the gate parses the command it will run, or fails closed when it cannot tell what will run.

### Root cause
To diagnose (`/karvey-investigate`). First reading: `env -S` is skipped as an option, not parsed as a command; a
shell reading its script from stdin is not parsed; a function's `"$@"` and an unresolved `$var` as argv0 are not
treated as unknown.

### Fix
Pending. Direction: parse the `-S` string, and fail closed for a shell with stdin input and no `-c`, for a function
body that runs gh/git/az with `"$@"`, and for an argv0 the parser cannot resolve.

