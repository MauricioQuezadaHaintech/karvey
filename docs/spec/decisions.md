# Decision log — Karvey Method

Registry of `D-NN` (business owner) and `C-NN` (whoever directs the work) decisions, per
`plugins/karvey/skills/karvey-decisions/SKILL.md`. Numbers are assigned once, never reused, never
renumbered. A decision is immutable: a later decision supersedes it and cites it; the superseded body is
corrected, not annotated at the end.

> **Location.** The decisions skill says `{ops_repo}/decisions/` (one file per period) and
> `rules/multi-agent.md:24` says `docs/decisiones.md` (panel finding H-33). This repo has no separate ops
> repo (`project.json` has no `ops_repo`, so it defaults to `spec_repo` = `karvey`), and this single file is
> the log until the path is unified (R-24, Wave 3). `wave1-hardening` REQ-W1-059 fixes the two texts to
> agree.
>
> **Scanned before numbering:** `docs/spec/**` and the whole repo for `D-[0-9]` entries — no earlier
> decision log exists, so the D series starts at D-01. No C-NN has been recorded.

| ID | Date | Series | Title | Cited by | Status |
|----|------|--------|-------|----------|--------|
| D-01 | 2026-09-23 | D | The plan-approval marker is created by a prompt hook when the human approves; the agent never creates it | wave1-hardening | in force |
| D-02 | 2026-09-23 | D | `prod-gate` is ON by default and can be switched off per project | wave1-hardening | in force |
| D-03 | 2026-09-23 | D | The prod approval lives in a D-NN, in the PR and in `spec.json` at archive — never as a commit on dev/integration | wave1-hardening | in force |
| D-04 | 2026-09-23 | D | 3.12.0 is built with Karvey on itself; `team-adapters` converges inside `wave1-hardening` | wave1-hardening, team-adapters | in force |

---

## D-01 — The plan-approval marker is created by a prompt hook, never by the agent

- **What:** the marker that lets the plan-gate hook allow modifications is created by a hook that runs
  when the **human submits a prompt** (`UserPromptSubmit`) and recognises an approval in it; the agent
  never creates, renews or touches the marker.
- **Who / when:** Mauricio Quezada Ibáñez (owner), 2026-09-23, in the session that opened `wave1-hardening`, answering a structured question (AskUserQuestion) on the panel's Wave 1 decisions (`docs/spec/reviews/2026-09-23-panel-review.md` §4, §6).
  - **Question:** «¿Quién crea el marcador de plan aprobado (/tmp/claude-plan-approved-*)? Hoy lo crea el propio agente con touch, así que la compuerta se aprueba sola.»
  - **His answer, verbatim:** «Un hook de prompt (Recomendado)», then «ok» to the Wave 1 plan that listed it.
- **Why:** a marker the gated agent can create does not gate anything (panel H-11, R-02: "un marcador que
  crea el mismo agente no controla nada"). Moving creation to a hook on the human's own message makes the
  approval an act of the human, observable and testable.
- **Consequence outside this repo:** the owner's global `~/.claude/CLAUDE.md` today tells the agent to run
  `touch /tmp/claude-plan-approved-mauricio-haintech` after approval. That rule must change. The change is
  **shown to him as a diff before editing** and is **not part of this repo** or of any PR of this change.
- **What it does NOT say:**
  - It does not decide the approval vocabulary, the marker's TTL or its scope (project / change) — those
    are requirements of `wave1-hardening` (REQ-W1-016..019), not of this decision.
  - It does not forbid the human from creating the marker himself outside the agent session.
  - It does not make plan-gate mandatory: plan-gate stays opt-in per project (`enforcement.plan_gate_hook`);
    only `prod-gate` changes its default (D-02).
  - It does not authorise editing `~/.claude/CLAUDE.md` without that diff being approved.

## D-02 — `prod-gate` is ON by default, switchable off per project

- **What:** the new `prod-gate` hook (blocks a merge to the production branch unless the change records a
  human production approval) is **enabled by default** when Karvey's hooks are present, and a project can
  switch it off explicitly in `project.json`.
- **Who / when:** Mauricio Quezada Ibáñez (owner), 2026-09-23, in the session that opened `wave1-hardening`, answering a structured question (AskUserQuestion) on the panel's Wave 1 decisions (`docs/spec/reviews/2026-09-23-panel-review.md` §4, §6).
  - **Question:** «¿El nuevo prod-gate (bloquea el merge a producción sin approvals.prod registrado) viene activado o es opt-in?»
  - **His answer, verbatim:** «Activado por defecto (Recomendado)», then «ok» to the Wave 1 plan that listed it.
- **Why:** the production gate is the one gate the method declares never delegable (`rules/multi-agent.md`,
  `rules/deploy-workflow.md`), and it exists only in prose (H-15). An opt-in guard for the one
  non-negotiable gate would leave it unguarded in most projects.
- **What it does NOT say:**
  - It does not turn `git-flow` or `plan-gate` on by default — they remain opt-in (`rules/enforcement.md`).
  - It does not say how the off switch is named; `wave1-hardening` specifies it (REQ-W1-027).
  - It does not let an agent switch it off: switching it off is a committed `project.json` change, reviewed
    like any other.
  - It does not decide per-change release manifests (R-08, Wave 2): in Wave 1 the check is per change-id.

## D-03 — Where the production approval is recorded

- **What:** the human's production OK is recorded (1) as a `D-NN` in this decision log, (2) in the PR (body
  or approval), and (3) copied into the change's `spec.json:approvals.prod` **at archive**, on the archive
  branch. It is **never** recorded by a commit on the integration (`dev`) or production branch.
- **Who / when:** Mauricio Quezada Ibáñez (owner), 2026-09-23, in the session that opened `wave1-hardening`, answering a structured question (AskUserQuestion) on the panel's Wave 1 decisions (`docs/spec/reviews/2026-09-23-panel-review.md` §4, §6).
  - **Question:** «¿Dónde queda registrada la aprobación de prod, sin obligar a commitear en dev?»
  - **His answer, verbatim:** «D-NN + PR + spec.json al archivar (Recomendado)», then «ok» to the Wave 1 plan that listed it.
- **Why:** `karvey-deploy` today tells the agent to commit `approvals.prod` on the branch that goes to
  master, which is `dev` (H-18), forcing a violation of "never commit on dev" every cycle. Keeping the copy
  in `spec.json` (AG's variant of R-03) keeps `spec.json` self-contained.
- **What it does NOT say:**
  - It does not make the PR approval sufficient on its own: the D-NN is still required.
  - It does not decide release-per-change (R-08); with several changes in one release, each one's
    approval is still recorded per change.
  - It does not apply retroactively: the `approvals.prod.ref` already written in `team-adapters` and
    `team-layer` stays as history.

## D-04 — Dogfooding: 3.12.0 is built with Karvey on itself

- **What:** Karvey 3.12.0 (Wave 1) is built **through the Karvey method on this repo**, as the change
  `wave1-hardening`. `team-layer` is already archived; `team-adapters` (released without `approvals.qa`,
  QA NOT APPROVED) **converges inside `wave1-hardening`**: its open bugs (BUG-05..BUG-17) and its spec-gaps
  are resolved and its REQ-ADP-* amended there, instead of reopening a separate cycle.
- **Who / when:** Mauricio Quezada Ibáñez (owner), 2026-09-23, in the session that opened `wave1-hardening`, answering a structured question (AskUserQuestion) on the panel's Wave 1 decisions (`docs/spec/reviews/2026-09-23-panel-review.md` §4, §6).
  - **Question:** «¿Karvey 3.12.0 se hace obligatoriamente con Karvey sobre sí mismo (dogfooding)? Eso exige cerrar primero los changes team-layer y team-adapters.»
  - **His answer, verbatim:** «Sí, con el método completo (Recomendado)», then «ok» to the Wave 1 plan that listed it.
- **Why:** the method's own repo skipped its gates (H-22). The Wave 1 changes (state machine, guards) are
  exactly what makes skipping visible, so building them under the method is both the test and the fix.
- **What it does NOT say:**
  - It does not introduce lanes (R-09 is Wave 2). The phases this change does not need (mockup,
    design_graphic) are recorded as skipped in `spec.json` as this change's own workaround.
  - It does not archive `team-adapters` now; it converges when `wave1-hardening` converges.
  - It does not require a cross-model second opinion; if none is available, QA says so (as in the
    team-adapters review).

## D-05 — Requirements of `wave1-hardening` approved

- **What:** the 109 EARS requirements REQ-W1-001..109 in `docs/spec/changes/wave1-hardening/requirements.md` are approved; the change advances to architecture.
- **Who / when:** Mauricio Quezada Ibáñez (owner), 2026-09-23, structured question at the requirements gate.
  - **Question:** «¿Apruebas los requisitos de wave1-hardening (109 EARS en docs/spec/changes/wave1-hardening/requirements.md) para pasar a arquitectura?»
  - **His answer, verbatim:** «Apruebo»
- **What it does NOT say:** it does not approve architecture, tasks or prod; it does not bring H-04/H-05/H-06/H-21/H-35 into Wave 1 (they stay in Wave 2).

## D-06 — Rotation threshold: 8 hours (Q-01)

- **What:** the statusline raises TIME TO ROTATE at 8 h of session (`KARVEY_ROTATE_HOURS` default stays 8).
- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-23.
  - **Question:** «Umbral de horas del statusline para avisar 'HORA DE ROTAR' (Q-01; lo necesita la fase tasks).»
  - **His answer, verbatim:** «8 horas (Recomendado)»
- **What it does NOT say:** it does not change the context thresholds (100k yellow / 150k red).

## D-07 — Defaults that make the requirements testable

- **What:** plan-approval marker expires after **120 min**; a change is **stalled** after **7 days** without a phase change; estimates are **recalibrated** when a work type deviates by more than **±30 %** in each of the last **3** changes. All three configurable in `project.json`.
- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-23.
  - **Question:** «Valores por defecto que hacen testeables los requisitos: el marcador de aprobación vence a los 120 min; un change queda 'estancado' tras 7 días sin cambio de fase; se recalibra la estimación si un tipo de trabajo se desvía >±30% en los últimos 3 changes. ¿Los acepto?»
  - **His answer, verbatim:** «Sí, los tres (Recomendado)»
- **What it does NOT say:** they are initial values, not fixed rules; a project may override them.

## D-08 — Retroactive record of the prod approval of `team-adapters` (3.10.0 → 3.11.1)

- **What:** `team-adapters` reached `main` (prod of this repo) in PR #17 (3.10.0), #18 (3.11.0) and #19 (3.11.1) without a D-NN. This entry records, **retroactively**, the owner's words that authorised those merges. It does **not** approve QA: the retroactive QA (`docs/spec/changes/team-adapters/qa/REVISION_PR_17-19_20260923.md`) is NOT approved and stays so until `wave1-hardening` converges.
- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-22/23, in the session that built the change.
  - PR #17 (3.10.0): «perfecto, luego commit,push, merge (lo que corresponda) y actualizas en local, le avisas a todos los agentes que actualicen el plugin»
  - PR #18 (3.11.0) and PR #19 (3.11.1): merged under that same standing instruction, after the owner's requests «el html tiene que estar consecuentemente en inglés y con un swich a español, portugues, aleman, chino» and «agrega que descubra el idioma del explorador y lo seleccione, si no está en la lista, inglés.» — no separate prod word was given for these two; recorded as such, not upgraded.
- **Answer that created this entry:** «D-NN retroactivo citando tus mensajes (Recomendado)»
- **What it does NOT say:** it does not make the missing `approvals.qa` acceptable; it does not back-fill `team-layer` (that change keeps its `gates_skipped`, reported as warnings).

## D-09 — Architecture of `wave1-hardening` approved

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-23. **Question:** «¿Apruebas la arquitectura de wave1-hardening para pasar a tareas?» **Answer, verbatim:** «Apruebo»
- **Includes the architect's recommended defaults** stated at the gate: legacy phase map only with `--accept-proposed`; script name `karvey-spec-merge.py`; keep `karvey-config.py`; multi-repo prod-gate gap documented for 3.12.0; `node --test` without npm in CI; `git push origin dev` from a feature branch allowed. Branch protection on `main` is a human task at deploy.
- **What it does NOT say:** it does not approve tasks or prod.

## D-10 — A prod approval needs an approval word AND a production word in the human's own prompt

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-23. **Answer, verbatim:** «Sí, ambas palabras (Recomendado)»
- **What:** the approval hook records a prod approval only when the human's prompt contains both (e.g. «ok, merge a prod»); a bare «ok» is not a prod approval.

## D-11 — Compatibility with the owner's personal plan hooks: `KARVEY_COMPAT_MARKER`

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-23. **Answer, verbatim:** «KARVEY_COMPAT_MARKER (Recomendado)»
- **What:** an env var in his `~/.claude/settings.json` makes Karvey's approval hook also write his legacy marker `/tmp/claude-plan-approved-*`, so his `require-plan*.sh` keep working after the CLAUDE.md change (D-01). The diff to his settings is shown to him before editing; it is not part of this repo.

## D-12 — `infra` phase skipped for `wave1-hardening`

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-24. **Answer, verbatim:** «Omitida, con motivo (Recomendado)»
- **What:** `skipped.infra = "no cloud; the CI workflow is built as tasks E1.F13"`.

## D-13 — Tasks of `wave1-hardening` approved

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-24. **Question:** «¿Apruebas las tareas de wave1-hardening (73 tareas) para pasar a implementación?» **Answer, verbatim:** «Apruebo»
- **What it does NOT say:** it does not approve QA or prod; the five `[human]` tasks stay his.

## D-14 — Pre-3.12 approvals: team-adapters gets a real prod phrase; team-layer stays recorded history

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-24. **Question:** «Aprobaciones anteriores a 3.12.0 (team-layer archivado y team-adapters) … ¿Cómo las tratamos? (F-35)» **Answer, verbatim:** «Escribo la frase de prod ahora»
- **What:** E1.F15.T2 runs: the owner types a prod-approval phrase (approval word + production word, D-10) for `team-adapters` in a session that loads the 3.12 plugin, and the approval hook records it. `team-layer` (archived, merged without a human prod record) is reported as a **warning** with its reason — never back-filled.
- **What it does NOT say:** it does not make pre-3.12 data errors silent in general; only archived changes whose approvals predate 3.12.0 are downgraded to warnings.

## D-15 — The integration branch is not "production" when it differs from it (F-12)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-24. **Answer, verbatim:** «Sí, excluir integración (Recomendado)»
- **What:** prod-gate removes `branch_flow.integration` from the production set when it differs from `branch_flow.production`; `main`/`master` and the remote default (when it is not the integration branch) stay protected even if renamed.

## D-16 — Close the notification-confirmation gap in Wave 1 (F-15)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-24. **Answer, verbatim:** «Cerrarlo ahora (Recomendado)»
- **What:** `karvey-config.py notify-check --confirm` counts only when backed by a human-written confirmation captured by the UserPromptSubmit hook, like the approval markers; the agent cannot confirm a changed destination by itself.

## D-18 — Statusline context lights by percent of the window

- **What:** the statusline turns amber at **30 %** of the context window and red with TIME TO ROTATE at **50 %** (`defaults.json:context_pct`, env `KARVEY_ROTATE_CTX_{YELLOW,RED}_PCT`). The token pair (`context_tokens`, 100k/150k) stays only as the fallback when the window size is unknown. Resolves F-33 and records F-41.
- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-24. **Request, verbatim:** «aprovecha de cambiar los colores y alerta del statusline: al 30% del ctx amarillo, 50% rojo rotar»
- **What it does NOT say:** it does not change `rotation_hours` (D-06) nor `team.json:rotation.context_threshold`; on a 1M window red now fires at 500k (was 150k), on a 200k window at 100k.

## D-17 — Minor implementation decisions accepted

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-24. **Answer, verbatim:** «Sí, todas (Recomendado)»
- **What:** protect-paths blocks editing the plugin from a session that loads it from the same working copy (F-09; dogfood with another copy); a prompt line over 200 characters records no approval (F-11); the diagnostic `selftest` guard stays (F-08); low findings F-26..F-33 go to the Wave 2 backlog.


## D-19 — Test-phase findings routed (F-47, F-48, F-49)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-24. **Answer, verbatim:** «Apruebo, avanza» — to the agent's proposal after the test phase: F-47 → run the 10 manual agent-behaviour scripts with the owner as a `[human]` task before QA, headless (`claude -p`) where the script allows it; F-49 → E1.F16.T2 becomes `[human]`, working from `architecture.md` §7.3, with `settings.json` `env.KARVEY_COMPAT_MARKER = "/tmp/claude-plan-approved-mauricio-haintech"` (option a); F-48 was left to the owner without a recommendation, and is resolved under this approval as below.
- **What:** F-48 — a retroactive `approve … prod --write-spec` passes `--date` with the day prod actually happened; the recording time goes to the ledger. The `team-adapters` record written on 2026-09-24 is corrected at that change's archive (`--date 2026-09-22…`), not rewritten now.
- **What it does NOT say:** it does not accept the manual scripts as pending into QA; it does not apply anything under `~/.claude/` (D-01, D-11).

## D-20 — Project upgrade plan offered once per version, per clone (`project-upgrade`)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-25. **Request, verbatim:** «entonces agrega un lo que sea para upgrade, cada vez que alguien actualiza, que le pregunte si quiere refrescar su proyecto con un plan de actualización, no del plugin, sino del proyecto con las recomendaciones y revisiones nuevas.» **Answers, verbatim:** release «Justo después de 3.12.0 (Recomendado)»; who is asked «A cada persona, por clon (Recomendado)».
- **What:** new change `project-upgrade`: after a plugin update, the first session in a Karvey project asks once whether to build a project upgrade plan; the plan is computed from the project's state, shown dry-run first, and only the picked steps are applied on a branch through one PR. Seen-version lives in `<git-common-dir>/karvey/`, never committed. Ships in the release right after 3.12.0.
- **What it does NOT say:** it does not upgrade the plugin, re-run gates of changes in flight, or write under `~/.claude/` (D-01, D-11); 3.12.0 does not wait for it.

## D-21 — project-upgrade requirements approved; standing instruction to finish every wave

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-25. **Answer, verbatim:** «si, tu /goal es terminar todas las olas sin parar, a menos que tengas un bloqueante» — to the question «¿Apruebas los requisitos, incluida la regla de REQ-UP-005?».
- **What:** (1) `project-upgrade` requirements REQ-UP-001..032 approved as written, **including REQ-UP-005** (no offer when the plan is empty). (2) Standing instruction: the agent advances every wave's non-production gates without stopping, recording each approval with `ref: D-21` and this verbatim text, and stops only on a blocker.
- **What it does NOT say:** it is not a production approval — every merge to `main` still needs the owner's own approval word **and** production word (D-10, D-03), which is a blocker by definition. It does not decide the open Wave 2 owner questions (panel §6): an open owner decision is a blocker. It does not authorize writing under `~/.claude/` (D-01, D-11) nor editing another session's change while that session is active.

## D-22 — Wave 2: three merged human gates per feature (panel §6.1)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-25. **Answer, verbatim:** «3 fusionados (Recomendado)» — to «Ola 2 (panel §6.1): ¿cuántos gates humanos por feature?»
- **What:** three human gates per feature — (1) requirements + mockup + design, (2) architecture + infra + tasks, (3) qa + prod — with `--granular-gates` keeping the seven for whoever wants them.
- **What it does NOT say:** the production approval still needs D-10's words; merging gates does not merge their artifacts.

## D-23 — Wave 2: judges advisory, intra-model accepted (panel §6.2, JU-01 / R-11)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-25. **Answer, verbatim:** «Advisory, intra-modelo ok (Recomendado)»
- **What:** judges start advisory until 4–6 measured changes; they run at requirements, architecture and qa; a declared intra-model judge is accepted. (The token / US$ cap first stated here is superseded by D-30: no cap, measure only.)
- **What it does NOT say:** it does not use client projects' API keys (manifest); moving to blocking is a later decision.

## D-24 — Wave 2 versioning: 3.13 opt-in, 4.0 when defaults turn blocking (panel §6.3)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-25. **Answer, verbatim:** «3.13 opt-in → 4.0 bloqueante (Recomendado)»
- **What:** Wave 2 ships as 3.13.0 in advisory / opt-in mode; 4.0.0 is the release where the defaults become blocking (mandatory spec schema, merged gates, blocking manifest).

## D-25 — `patch` lane is the official path for a small bug (panel §6.4)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-25. **Answer, verbatim:** «Sí, patch oficial (Recomendado)»
- **What:** a `patch` lane — BUG-NN + finding + fix + regression test, without requirements/architecture — is the method's official path for a small bug. The agent prepares the diff to the owner's global `CLAUDE.md`; the owner applies it (D-01, D-11).

## D-26 — Release per change: `Karvey-Change` trailer required, trunk recommended (panel §6.7)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-25. **Answer, verbatim:** «Trailer + trunk recomendado (Recomendado)»
- **What:** every commit of a change carries `Karvey-Change: <change-id>`; where a `dev` integration branch exists, integration is by PR; trunk (feature → PR → main) is the mode the method recommends.

## D-27 — Graphify optional, `knowledge_sync: none` by default (panel §6.8)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-25. **Answer, verbatim:** «Opcional, knowledge_sync: none (Recomendado)»
- **What:** graphify stays an integration; by default no project is required to keep `graphify-out/`; repos that use it declare it in `project.json`.

## D-28 — Manual scripts of wave1 (E1.F17.T3) run against a throw-away tracker sandbox

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-25. **Answer, verbatim:** «Crea lista sandbox en ClickUp (Recomendado)» — option text: create a throw-away sandbox list in the owner's tracker, run the scripts headless (`claude -p`), delete it at the end; `visible-version` read-only against a DEV front.
- **What:** the agent runs the 10 manual scripts itself under D-19's headless clause; the sandbox list is deleted after the run.

## D-29 — Objective criterion of the `patch` lane (Wave 2)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-25. **Answer, verbatim:** «≤ 3 archivos, sin schema/API (Recomendado)»
- **What:** a bug goes through the `patch` lane (D-25) when its fix touches ≤ 3 code files and changes no DB schema, no API contract, no permissions and no Security Tier ≥ 3 surface; otherwise it goes through the standard lane.

## D-30 — Judge budget: no cap, measure only (supersedes the cap in D-23)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-25. **Answer, verbatim:** «Sin tope, solo medir»
- **What:** judge cost (tokens and US$) is recorded per gate and per change; no cap cuts a judge run. Supersedes D-23's "token / US$ cap per change in `project.json`".

## D-31 — Wave 3 client report: one HTML page per change for the sponsor (R-19 / R-25)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-25. **Answer, verbatim:** «HTML por change al sponsor (Recomendado)»
- **What:** one page per change (scope, state, cost, risks), published when each gate closes, addressed to the stakeholder declared in `project.json`.

## D-32 — Wave 3 portfolio: the whole organisation; Claude Code only (R-28 / R-30)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-25. **Answer, verbatim:** «HainTech completo, solo Claude Code (Recomendado)»
- **What:** one portfolio over every Karvey repo of the organisation; R-30 stays a portability guide without official support for other runtimes.

## D-33 — Keep the `subagent-prompt` guard added for BUG-25 (wave1, outside the approved architecture)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-25. **Answer, verbatim:** «Mantenerlo (Recomendado)» — to: keep the new `subagent-prompt` guard (blocks, in a Karvey project, an Agent/Task call whose prompt lets the subagent write `project.json` without the ban line; allows the call when python is missing)?
- **What:** the guard ships in 3.12.0; `architecture.md` gets revision 2 describing it, and QA reviews it.

## D-34 — Prod-gate verifies the approval hook's audit record (F-76)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-26. **Answer, verbatim:** «Registro de auditoría del hook (Recomendado)»
- **What:** the prod-gate accepts a prod approval only when its marker has the matching audit-log line written by the `UserPromptSubmit` approval hook (prompt hash, session, time). The D-NN is still written at archive (BL-47).

## D-35 — Prod approval bound to the approved head SHA, valid 24 h (F-77)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-26. **Answer, verbatim:** «SHA aprobado + vence en 24 h (Recomendado)»
- **What:** the release ledger stores the head SHA shown when the owner approved; at merge time the prod-gate refuses when the released SHA differs or 24 h have passed. A new commit needs a new OK.

## D-36 — A reopen invalidates the prod approval (F-79)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-26. **Answer, verbatim:** «Sí, reopen lo invalida (Recomendado)»
- **What:** `reopen` marks the ledger's prod approval as superseded; the owner gives it again after the rework.

## D-37 — Release manifest: one prod OK for the whole manifest, bound and consumed once (F-61, Wave 2)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-26. **Answer, verbatim:** «Manifiesto con OK único, atado (Recomendado)»
- **What:** only on the release-manifest path, one production approval covers every change the manifest (and the PR body) lists; it is consumed once and bound to the reviewed head SHA with a 24 h expiry (D-35). Every other production path stays one approval per change (BUG-41).

## D-38 — New change `living-docs`: instruction capture, living component sheets, README kept current

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-26. **Request, verbatim:** «tengo un problema con la documentación que debemos resolver con karvey: he estado desarrollando y los agentes avanzan en lo suyo pero dejan de anotar indicaciones como requerimientos, modificaciones a los reqs, nuevos detalles, etc. tambien falta la documentación de la base de datos, los componentes de backend y frontend así como la infra, es decir, arma documentos pero faltan fichas teécnicas de componentes, entiendo que en el código quedan pero he visto varias falls por no tener documeentada la estructura de datos en un no-sql por ejemplo. como lo podemos resolver?» and «ademas de actualizar el readme de cada repo, eso es vital».
- **What:** a new change `living-docs` (its own worktree, in parallel; implementation after `wave3-optimization`'s implementation to avoid conflicting edits) with three parts: (1) the owner's instructions during an active change are captured verbatim by a prompt hook and must each be classified (requirement revision, finding, or no spec impact with reason) before a phase closes; (2) living technical sheets per component (data store incl. NoSQL document schemas checked against real dev documents read-only, backend, frontend, infra) mapped to code paths, updated in the same commit as the code, merged at archive; (3) each repo's README kept current, checked when setup, commands, env vars or components change. Reaches existing projects through `project-upgrade` steps.

## D-39 — Production approval of wave1-hardening (3.12.0)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-26 14:35 UTC. **Answer, verbatim:** «ok, merge a prod wave1-hardening 3.12.0» (recorded by the approval hook; audit prompt hash `4b9ca779…`).
- **What:** 3.12.0 released through PR #24, merge commit `e2acfab`; the approval is bound to the reviewed head `f6666d2` (D-35). CI on `main` (run 36249074745) green.

## D-43 — Hotfix 3.12.1 of the prod-gate before the rest of the release chain

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-29. **Answers, verbatim:** «Sí, 3.12.1 primero (Recomendado)» and, on REST calls and commands outside a repo, «Sí, el gate los cubre (Recomendado)».
- **What:** (1) a prod approval is bound to the change its phrase names, and refused when that change does not exist where the hook runs (never the "active" change); (2) an approval recorded in the repo that owns a change covers the `[Deploy] <id>` PRs of the repos the change declares in `spec.json:repos`; (3) the BLOCK message says how to resolve each case; (4) the prod-gate recognises REST calls that complete a PR or approve a production pipeline, and commands run outside a repo that target a Karvey repo, and requires the same SHA-bound approval; what it cannot resolve it blocks with the reason.

## D-44 — `mockup-conformance` is implemented before `living-docs`

- **Who / when:** Mauricio Quezada Ibáñez, 2026-09-29. **Answer, verbatim:** «Sí, mockup primero (Recomendado)»
- **What:** the implementation order becomes mockup-conformance, then living-docs (supersedes that part of D-40).

## D-45 — Hotfix 3.12.1 scope widened; REST to non-Karvey repos warns; prod OK only as typed text

- **Who / when:** Mauricio Quezada Ibáñez, 2026-10-05. **Answers, verbatim:** «Sí, con REST no-Karvey con aviso (Recomendado)» and, on how the agent asks for the production OK, «Texto libre con frase sugerida (Recomendado)».
- **What:** (1) the hotfix requirements are approved as widened with the defects found in use: the session hook resolves the agent profile by the starting directory / folder tree (another agent's profile, including a sensitive handoff, was injected), the prod-gate decides by the session's cwd instead of the PR's repo (`--repo` / PR URL) and blocked a merge into the integration branch, an approval answered through a question tool never reaches the prompt hook while the deploy skill asks for it that way, a phrase with approval and production words but no change id prints nothing, and the approve error does not say which marker it found; (2) a production REST call that targets a repo that is not a Karvey repo passes with a warning line; (3) the agent asks for the production OK by showing the exact phrase (change id + PR + version) for the owner to type; a question tool is never used for the production OK.

## D-46 — QA of the 3.12.1 hotfix approved with requirements revision 2

- **Who / when:** Mauricio Quezada Ibáñez, 2026-10-05. **Answer, verbatim:** «Sí, apruebo con los 3 (Recomendado)»
- **What:** QA of `prod-gate-scope` approved, confirming: (1) requirements revision 2 (REQ-HF-014, REQ-HF-026 stricter: a local Karvey clone wins over look-alikes; near a Karvey project the host's answer about the PR's repo decides and a failed lookup blocks; a Karvey repo with no local clone passes only into its integration branch); (2) a production phrase that names no change but carries an unknown hyphenated word records nothing, and the hook says what to type; (3) the gate can be switched off only from the session's own project, its worktrees and the paths its `project.json` lists.

## D-47 — Approval model: investigation is free; an approved plan runs to the end without asking

- **Who / when:** Mauricio Quezada Ibáñez, 2026-10-05. **Request, verbatim:** «lo que queremos evitar es que se hagan cambios que no estén planificados, esto implica que si hay plan se ejecute pero eso para cosas de proyecto, no para tonterias del dia a dia o para un checkpoint sve o esas cosas.... a veces me pide autorización para buscar algo en el repositorio, está mal [...] toda actividad indagatoria está permitida, toda actividad dentro del plan aprobado está autorizada, no importa qué tan profunda sea. [...] el humano debe estar para deciciones importantes» and «ojo que indagar a veces ejecuta querys en base de datos o bash con python, tiene que crear scripts ---> libre total. Qué no puede hacer sin un plan: borra archivos importantes, borrar datos de base de datos, cambiar, eliminar, software, hacer pr a master, etc. todo eso con un plan, pero el plan se aprueba y se ejecuta sin preguntar a menos que el humano pida detenerlo... lo que no puede pasar es que te apruebe un plan y se ponga a pregutnar por cada cosa que tiene que hacer dentro del plan.»
- **What:** (1) investigation is never gated and never asks: reads, searches, read-only DB queries, bash/python, creating and running scratch scripts; (2) only consequential actions need an approved plan: deleting important files, deleting or modifying data in a database, installing/changing/removing software, PR/merge to production, deploy, infrastructure, history rewrites; (3) an approved plan authorises everything it lists, at any depth, until the plan is finished or the human says stop — no time-based expiry, no re-asking inside the plan; (4) housekeeping (checkpoint, handoff, board, notes, scratch) never needs approval; (5) when the plan the human approves names the production step and the approval message names production, that message is also the production OK (D-10) — no second question; (6) agents do not re-explain pending work or re-ask a given approval. The owner's personal hook and global instructions are aligned by a diff the owner applies (D-01, D-11).

## D-48 — Production approval of prod-gate-scope (3.12.1)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-10-06 (marker 17:38:18 UTC). **Words, verbatim:** «aprobado para producción prod-gate-scope PR #28 v3.12.1»
- **What:** production OK for `prod-gate-scope` (hotfix 3.12.1), recorded by the approval hook from the typed prompt and in the release ledger, bound to the PR #28 head `19abd0d3b01eb748e13ab215aaed080789782391` with a 24 h expiry (D-35). PR #28 merged into the production branch as `415826e794976356586d5e7f428755f6b04eae05`; CI on that commit green (run 37505128788); the installed plugin reports 3.12.1.

## D-49 — Production approval of project-upgrade (3.13.0)

- **Who / when:** Mauricio Quezada Ibáñez, 2026-10-07 14:56 UTC. **Words, verbatim:** «aprobado para producción project-upgrade PR #25 v3.13.0» (recorded by the approval hook from the typed prompt; audit prompt hash `9c3f7954…`; written here at archive, 2026-12-13, from the approval hook's audit log).
- **What:** production OK for `project-upgrade` (3.13.0), bound to head `e56c133`; released through PR #25, merge commit `f1cf2f8`; CI on `main` (run 37640993332) green.

## D-50 — Production approval by a listed proposal and a bare «apruebo»; one approval covers every listed change

- **Who / when:** Mauricio Quezada Ibáñez, 2026-10-16. **Request, verbatim:** «es demasiado restrictuvo el tema de la aprobación [...] Esto es absurdo de verad, creo que es mejor que con un apruebo pida confirmación de los temas que está aprobando, pero no poner exactamente la palabra precisa.. además que si hay 2 grupos y apruebo todo, me pide ir uno por uno, eso retrasa todo, hace cada cosa mas burocrática sin sentido. si apruebo un plan o varios planes los estoy aprobando, por qué ir uno por uno, es un paso totalmente innecesario. Me aprece bien recordar o confirmar, por ejepmlo después de un apruebo o antes idealmente un mensaje del tipo "esta aprobación implica: 1, 2, 3 4" indicando lo que va a pasar después de la aprobación, eso recordría al humano para que sea conciente de qué está aprobando pero no detiene como está ahora.»
- **What:** (1) before asking, the agent shows «Esta aprobación implica:» with every change, PR, head commit and effect it will carry out, recorded as a pending proposal through the state tool; (2) the human's next own message with any approval word («apruebo», «ok», «dale», «aprobado») approves that whole proposal — no exact phrase, no PR number, no version; (3) one approval covers every change listed (several changes or groups at once); (4) unchanged safety: the agent can only propose, the approval is recorded by the prompt hook from the human's message, the hook echoes what it recorded (change@commit list), each change stays bound to its listed commit for 24 h and a new commit needs a new proposal. Supersedes the exact-phrase parts of D-10, D-45 and the one-change-per-approval rule (BUG-41) for proposals; D-37's manifest approval becomes a special case of it.

## D-54 — One approval, the plan's; nothing the human approved expires by time

- **Who / when:** Mauricio Quezada Ibáñez, 2026-10-27. **Request, verbatim:** «quiero que entiendas que una herramienta que se usa como mecanismo de control para el orden, no puede convertirse en un problema que retrasa el avance. me explico? en el campo se dice No pongas la carreta delante de los bueyes» · «lo que no te entiendo es por qué tiene ttl... si me pasa un plan, y lo miro al otro día para decir que lo apruebo, es porque lo apruebo, para qué darle vuelta al tiempo que ha pasado» · «el único objetivo es que exista un plan y se apruebe» · «pero se está convirtiendo en tortura» · «karvey debe ser un bálsamo para construir sistemas, me tiene que recordar las pruebas, me tiene que guiar, registrar por mí, etc. pero no entorpecer el camino pidiendo aprobaciones una y otra y otra y otra vez»
- **What:** (1) the human's approved plan is the production approval: when the plan includes a release, the agent records it in the release ledger for the human (`approve <change> prod --sha <head>`, the plan marker as evidence, its audit line as proof) and never asks a second question; a release proposal is only for a release no approved plan covers; (2) no clock on any approval: a release proposal stays approvable until it is approved, cancelled or replaced; a production approval lasts until the change is archived (the 24 h of D-35 and the 60 min of D-50 are removed; legacy `expires_at` values are ignored); (3) the safety that stays is the one that does not slow the human down: the agent cannot approve (only the prompt hook records, from the human's own message), the approval is bound to commits and follow-ups are carried (D-52), «detente» withdraws it, a `reopen` supersedes it; (4) a short affirmative («te dije sí») approves; an unshown proposal stays pending instead of being regenerated; (5) reading is never blocked: `find` without a writing action is read-only for protect-paths. Supersedes the time limits of D-35 and D-50 and the plan ≠ production split of D-10 (BUG-164, BUG-165).

## D-55 — No production without QA: every release commit is covered by a QA review

- **Who / when:** Mauricio Quezada Ibáñez, 2026-10-29. **Request, verbatim:** «pero asegúrate que un pr esté cubierto por un proceso qa, no podemos pasar a prod sin un proceso de qa. el pr de prod debe obligadamente tener un proceso de qa»
- **What:** (1) the prod-gate releases a commit only when a QA review covers it: `karvey-state.py qa-pass <change> --sha <head> --review <qa/REVISION_PR_*.md>` records a `/karvey-qa` review that names that commit and has no open blocking finding; (2) a later commit is covered by an earlier review only when the delta touches docs alone (`docs/**` or a `*.md` at the repo root; a rename counts as delete + add); code after the review needs a delta review; (3) hotfixes too, with a QA in hotfix scope (Dimensions 1, 2, 4, 6 plus the regression test); (4) QA is the agent's work, never a new question to the human: it runs inside the approved plan (D-54) and only its result is checked. Carrying or binding a production approval (D-52) does not ask for QA; releasing does (BUG-167).


## D-56 — Karvey 14 plan approved; the owner's task tracker is the project-management tool of the plugin

- **Who / when:** Mauricio Quezada Ibáñez, 2026-12-13 13:06 UTC, answering the request to approve `docs/spec/plans/karvey-14.md`. **Approval, verbatim:** «si, tienes que registrarlo en tarien con sus epicas y todo, organizalo para que uses tarien como herramienta de project management»
- **What:** (1) the Karvey 14 plan (Waves 0–5, 3.13.5 → 4.x) is approved as written: the approval covers Wave 0 in full and the internal work of every wave (D-47, D-54); per wave only the Qué+Cómo gate and Production go back to the owner; (2) the owner's task tracker is where the plugin's work is planned and followed: one board for the plan, the plan's Epic, one feature per wave, a task per plan item with owner, estimate, priority and explanation, one sprint per wave (only one wave open at a time), waves chained by "waiting on", the plugin's bugs registered as tracker bugs under the Epic with their BUG-NN, time logged per work block; (3) `docs/spec/agent/board.md` becomes a pointer to the tracker plus what a cold session needs, not a second list. Tracker keys live in the plan's "Tracking" section.

## D-57 — `team-adapters` archived as a legacy record

- **Who / when:** Mauricio Quezada Ibáñez, 2026-12-13. **Answer, verbatim:** «avanza». It replied to the agent's
  recommendation: archive `team-adapters` as a legacy record, stating that its gates and its retroactive QA were
  never approved.
- **What:** the change folder moves to `docs/spec/changes/archive/2026-12-13-team-adapters/` with `IMPLEMENTED` and
  a `LEGACY.md` note. Its `spec.json` is left untouched: no approval, skip or phase is recorded after the fact. It
  shipped in 3.10.0–3.11.1 (D-08).

## D-58 — The benchmark runs with a simulated owner

- **Who / when:** Mauricio Quezada Ibáñez, 2026-12-16. **Answer, verbatim:** «si». It replied to the proposal to run the
  baseline with a simulated owner, a second model under a fixed answering policy, because the owner would not be in
  the session.
- **What:** every benchmark run, the baseline included, is driven by `karvey-benchmark/harness/` (driver, fixed owner
  policy, fixed reviewer list), so the runs are comparable. The owner's own time and friction are not measured; one
  run with the owner present may later calibrate that gap.

## D-59 — Wave 1 (3.14.0) Qué+Cómo approved, BUG-173 first

- **Who / when:** Mauricio Quezada Ibáñez, 2026-12-21. **Answer, verbatim:** «avanza». It replied to the agent's
  Wave 1 proposal of 2026-12-19.
- **What:** Wave 1 runs in this order:
  1. BUG-173, so archive and docs-only PRs can pass the prod-gate.
  2. Cut the approvals that only hand off between phases (init, impl→test, test→QA, archive), inside the gates by role.
  3. Merge wave2-structural with the plan's adjustments (grouped release, CHANGELOG from commits, PR checks template).
  4. Fix the low QA findings of Wave 0 (TSK-13784).
  5. Measure with the same benchmark harness.
- **Goal:** the benchmark again, with no archive deadlock, fewer than 11 approvals and no drop in quality.
- **Production:** only the Production gate goes back to the owner (D-56).
- **Tracker:** sprint «Ola 1 · 3.14.0» (feature TSK-13736).
