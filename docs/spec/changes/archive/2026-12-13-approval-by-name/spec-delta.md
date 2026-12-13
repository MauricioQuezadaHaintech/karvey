# Spec Delta: approval-by-name

Against the living spec `docs/spec/specs/method/spec.md` (capability `method`). Scenarios are in
`requirements.md`. The 3.12.1 requirements this change amends (REQ-HF-001..004, 018, 029) reach the living spec
through `prod-gate-scope`'s spec-delta; they are cited as *amends* and the amendment is ADDED, so the merge order
of the two changes does not matter.

Summary: **ADDED 32** (REQ-AN-001..007, REQ-AN-010..034; revisions for 3.13.2–3.13.4: REQ-AN-025..034 (D-52, D-54, D-55), added at archive (QA-18 of PR #37); revision 3, D-47: REQ-AN-013..015; revision 4, D-50: REQ-AN-016..024; REQ-AN-010, 011, 014 annotated by revision 4) · **MODIFIED 0** · **REMOVED 0**.

## ADDED Requirements

### ADDED by `approval-by-name` (3.13.1)

Traced to `docs/spec/changes/approval-by-name/prd.md`.

### A production approval is recorded in the clone that owns the named change (F-01, BUG-158)
- **REQ-AN-001** — WHEN a production approval names a change id that is not in the working tree, the approval hook SHALL look for it in the clones found by the prod-gate's clone discovery, counting a clone once whatever number of its worktrees hold it; only a change-like word or the word right after the production term (never a vocabulary word) names a change elsewhere, and only a change committed on that clone's HEAD counts. *(Traces: O-1, S-1, AC-1 · F-01 · BUG-158 · D-47 · amends REQ-HF-002)*
- **REQ-AN-002** — WHEN exactly one clone owns it, the approval hook SHALL write the production marker and its audit line in that clone, none in the working tree's clone, and print the owning clone's path. *(Traces: O-1, S-1, AC-1 · F-01 · BUG-158 · D-34, D-47)*
- **REQ-AN-003** — IF two or more clones own it, THEN the approval hook SHALL record nothing and list every owning clone. *(Traces: O-1, AC-2 · F-01 · BUG-158)*
- **REQ-AN-004** — The suggested phrase SHALL name the change the prompt named (or `<change-id>`), never the active change nor another change. *(Traces: O-2, AC-3 · F-01 · BUG-158 · amends REQ-HF-029)*
- **REQ-AN-005** — The working tree keeps precedence for an id it holds; with no change named the single active change is used, said out loud; several named (one here and one elsewhere included) record nothing; a branch-only id keeps its message. *(Traces: O-1, AC-4 · amends REQ-HF-001..004)*
- **REQ-AN-006** — Outside a Karvey project, a production approval naming a change owned by exactly one discovered clone is recorded there; two or more owners print the not-recorded line; otherwise silent. *(Traces: O-1, S-1 · F-01 · BUG-158)*
- **REQ-AN-007** — The clone search runs only for a production approval whose named id is not in the working tree, uses the bounded discovery, and fails open with the not-recorded line. *(Traces: O-1 · amends REQ-HF-018)*

### The phrase asks only for what counts (F-02, BUG-159)
- **REQ-AN-010** — The hook, the state tool refusal and `karvey-deploy` show «aprobado para producción <change-id>» with no PR number and no version. *(Traces: O-3, S-2, AC-5 · F-02 · BUG-159 · D-10)*
- **REQ-AN-011** — The rules, the hooks README and `karvey-deploy` state that only the approval word, the production word and the change id are required, PR and version are informational, and the approval binds to the commit passed with `approve … prod --sha`. *(Traces: O-3, S-2 · F-02 · BUG-159 · D-10, D-35)*
- **REQ-AN-012** — Lint check L-82 fails a skill or rule that shows the production phrase with a PR number or a version inside it. *(Traces: O-3, S-2, AC-5 · F-02 · BUG-159)*

### A plan or gate approval is a short reply (F-10)
- **REQ-AN-013** — A short approval reply («apruebo», «ok», «dale», «aprobado», «sí») to what the agent presented records a plan approval, never a production one. *(Traces: F-10 · D-01, D-47)*
- **REQ-AN-014** — Rules and skills never instruct the agent to give the human a composed sentence to approve a plan or gate; only the production OK has a phrase. *(Traces: F-10 · D-47)*
- **REQ-AN-015** — Lint check L-83 fails a skill or rule that gives the human a composed approval phrase other than the production phrase. *(Traces: F-10 · D-47)*

### Production approval by a listed proposal (F-11, F-12 — D-50)
- **REQ-AN-016** — `karvey-state.py propose-release` writes one pending, hash-identified, 60-min proposal (changes across clones · PR · commit · effect) and prints the «Esta aprobación implica:» block. *(Traces: F-11 · D-50)*
- **REQ-AN-017** — The human's next own approval word records a prod marker for every listed change, in its clone, bound to its listed commit (24 h). *(Traces: F-11 · D-50 · D-35)*
- **REQ-AN-018** — The hook echoes exactly what it recorded: `production approval recorded: <id>@<sha7>, …`. *(Traces: F-11 · D-50)*
- **REQ-AN-019** — A non-approval leaves it pending and silent; a stop cancels it; naming production + a change keeps the D-10 path. *(Traces: F-11 · D-50)*
- **REQ-AN-020** — The agent can only propose; only the prompt hook records. *(Traces: F-11 · D-50 · D-01)*
- **REQ-AN-021** — Tampered (hash), late, stale, foreign or unshown proposals record nothing for production. *(Traces: F-11 · D-50)*
- **REQ-AN-022** — `approve … prod` binds the listed commit; `check-prod` refuses a mismatch. *(Traces: F-11 · D-50 · D-35)*
- **REQ-AN-023** — Talk about approvals is silent; only an approval attempt gets a not-recorded line. *(Traces: F-12 · BUG-162)*
- **REQ-AN-024** — Deploy skill and rules show the block and ask for a plain approval; L-82 forbids instructing the exact phrase. *(Traces: F-11 · D-50)*

### A change is approved once; follow-up commits are carried (F-13 — BUG-163, D-52, 3.13.2)

- **REQ-AN-025** — A follow-up commit is carried, not asked again. WHILE a change's production approval is complete, unexpired (24 h) and the change is not archived, WHEN the agent runs `approve <id> prod --sha <new head>` (or `--repo <r> --sha <new head>`) for another commit of that change, the state tool SHALL move the approval to that commit without a new marker, keep the move in `followups` (`from`, `to`, `at`, `by`, `repo`) and write an audit line `prod-followup`; `check-prod` SHALL accept the new commit. An expired approval, an archived change or a `reopen` SHALL still need the human (D-35, D-36). *(Traces: F-13 · BUG-163 · D-52 · D-35)*
- **REQ-AN-026** — A summary that names the change shows the proposal. The proposal-shown check SHALL count the agent's text that carries the proposal id, or that names a change the proposal lists in a message written after the proposal was created (5 s clock grain). A message naming neither SHALL still refuse the approval. *(Traces: F-13 · BUG-163 · D-50)*
- **REQ-AN-027** — A session told when it runs an older Karvey. WHEN the prompt hook runs from a cached Karvey older than the installed one, it SHALL say so once per session and installed version; WHEN a Karvey script starts from an older cached copy, it SHALL re-run itself from the installed version (never from a development checkout, never twice). *(Traces: F-13 · BUG-163)*
- **REQ-AN-028** — Rules never ask twice; lint L-84. The rules and `karvey-deploy` SHALL say the production OK is of the change and that a follow-up commit is carried by the agent; lint check L-84 SHALL fail a skill or rule saying a new commit needs a new OK, approval or proposal. *(Traces: F-13 · BUG-163 · L-84)*

### One approval, the plan's; no clock (F-14, F-15 — BUG-164, BUG-165, BUG-166, D-54, 3.13.3)

- **REQ-AN-029** — The approved plan is the production approval. WHEN `approve <id> prod` finds no production marker but a live plan approval of that change or of the project, it SHALL record the production approval from it (bound to `--sha`, evidence = the plan marker) and SHALL NOT consume the plan approval; `check-prod` SHALL accept it when the approval hook's audit line of that plan marker exists. *(Traces: F-14 · BUG-164 · D-54 (supersedes the plan ≠ production split of D-10))*
- **REQ-AN-030** — No clock on an approval. A release proposal SHALL stay approvable until it is approved, cancelled or replaced (no deadline in its block); a production approval SHALL stay valid until its change is archived or reopened; a legacy `expires_at` SHALL be ignored. This supersedes the 24 h of REQ-AN-025 and D-35 and the 60 min of REQ-AN-017. *(Traces: F-14 · BUG-164 · D-54)*
- **REQ-AN-031** — An answer is never lost. A short affirmative (up to three words before «si»: «te dije si») SHALL approve. A proposal refused only because the agent never showed it SHALL stay pending; the hook line SHALL tell the agent to show that block once and wait, never to regenerate it or to ask in other words. *(Traces: F-14 · BUG-164)*
- **REQ-AN-032** — Reading is never blocked (BUG-165). protect-paths SHALL treat `find` as read-only unless it carries a writing action (`-delete`, `-exec`, `-execdir`, `-ok`, `-okdir`, `-fprint*`, `-fls`). *(Traces: F-14 · BUG-165 · D-47)*
- **REQ-AN-033** — The pipeline-approval lookup authenticates (BUG-166). WHEN the prod-gate resolves the run of an Azure Pipelines approval it SHALL call `az rest` with `--resource 499b84ac-1321-427f-aa17-267ca6975798`, so Azure DevOps answers with JSON instead of its sign-in page. *(Traces: F-15 · BUG-166 · REQ-HF-012)*

### No production without QA (F-16 — BUG-167, D-55, 3.13.4)

- **REQ-AN-034** — The released commit is covered by a QA review. `check-prod` SHALL refuse a release (missing `qa`) unless the release ledger holds a QA review recorded with `qa-pass` for the released commit, or for an ancestor of it whose delta touches only `docs/**` or a `*.md` at the repo root (renames counted as delete + add). `qa-pass` SHALL refuse a review outside `docs/spec/changes/<id>/qa/` (symlinks included), one that does not name the commit, one with other than exactly one count line, a `--repo` the change does not declare, and one with open blocking findings. Carrying or binding a production approval SHALL NOT ask for QA. The refusal SHALL name the `qa-pass` command and say the human is not asked. *(Traces: F-16 · BUG-167 · D-55)*
