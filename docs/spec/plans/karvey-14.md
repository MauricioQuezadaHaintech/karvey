# Karvey 14: plan de modificación

13-12-2026 · Basado en «Karvey cambios para su modo óptimo» (v2) y en el estado real del repo (main 128c9ce, 3.13.4).

## Cómo leer este plan

«Karvey 14» es la serie que parte en 3.14.0 y termina en 4.x. Reemplaza el plan anterior de olas (wave2 → 3.14.0, wave3 → 3.15.0, mockup-conformance → 3.16.0, living-docs → 3.17.0).

Reglas que valen para todas las olas:

- **Primero se mide.** Antes de cambiar nada, se corre un cambio de prueba fijo con 3.13.4. Cada ola se vuelve a medir contra esa línea base: tokens, horas y preguntas al humano.
- **Una ola abierta a la vez.** Cada ola es un change Karvey con su release, su QA registrada con `qa-pass` (D-55) y su OK de producción.
- **Se aprovecha lo hecho.** wave2 y wave3 tienen más de 300 commits fuera de main; se aprovechan, no se rehacen.
- **Núcleo chico.** Lo que no se usa en casi todos los cambios va a extensiones.
- **Repo público neutral.** Sin nombres internos: las herramientas y sistemas internos se nombran de forma genérica.
- **Seguimiento.** El plan es un Epic en el tracker del dueño, cada ola una feature con sus tareas, estimaciones y tiempo registrado (ver «Seguimiento en el tracker» al final).

## Metas (se miden al cerrar cada ola, comparando con la línea base)

| Medida | Meta al llegar a 4.0.0 |
|---|---|
| Tokens por cambio de prueba | −50 % |
| Preguntas al humano fuera de los gates | 2 o menos |
| Aprobaciones del humano | 3 (2 si una sola persona tiene todos los roles) |
| Instrucciones cargadas por fase | ≤ 15 mil palabras (hoy unas 67 mil en total) |
| Bugs de aprobaciones/hooks por release | tendencia a 0 |
| Tareas que pasan la revisión al primer o segundo intento | ≥ 80 % |

## Ola 0: Base y línea base (3.13.5)

Se deja la casa limpia y se fija el punto de comparación.

1. **PR #34 (BUG-170).** Se rebasa sobre main, se corrige la línea del CHANGELOG, pasa por QA con `qa-pass` y se mergea. Después se instala el plugin en las dos cuentas.
2. **Protección de `main`.** Los checks de CI (lint, page y tests) pasan a ser obligatorios, también para admins.
3. **Ordenar el repo:**
   - archivar los changes approval-by-name (D-51, D-53, D-54, D-55) y project-upgrade (D-49);
   - cerrar los PRs de documentación #26 y #29;
   - borrar los worktrees y ramas ya mergeados (project-upgrade, hf2 a hf5);
   - sacar de main el commit local fb0cf9e.
4. **Dejar las ramas en pausa ordenadas:**
   - en mockup-conformance, cerrar el merge a medio hacer con un commit en su propia rama;
   - wave3, mockup-conformance y living-docs quedan en pausa.
5. **Cambio de prueba fijo.**
   - Repo aparte `karvey-benchmark`, con una app de referencia: un CRUD chico con BD, API y front, siempre con el mismo enunciado.
   - El cambio de prueba toca dos capas y tiene front, así que pasa por el mockup.
   - Se corre con 3.13.4 y se registran tokens, horas, preguntas y aprobaciones en `docs/spec/benchmark/baseline.md`.

## Ola 1: Estructura (3.14.0, advisory)

La base es wave2, con estos ajustes:

1. **Mergear wave2 tal como está:**
   - carriles por tamaño;
   - los 3 gates fusionados (Qué, Cómo y Producción);
   - test-first con trazabilidad;
   - seguridad determinista en QA;
   - scripts del release-gate;
   - canary con umbrales;
   - manifiesto por cambio (R-08).
2. **Gates por rol.** En `project.json` se define qué rol aprueba cada gate. Si un mismo humano tiene varios roles, sus gates se fusionan: quien está solo aprueba dos veces (Qué+Cómo, y Producción). Cada gate es una sola pregunta: aprobar y seguir, aprobar y parar, o pedir cambios.
3. **Release agrupado sobre el manifiesto.** El release es un conjunto de cambios, y cada uno conserva su manifiesto. Las pruebas de integración y el gate de producción son del release. En modo trunk, un release puede tener un solo cambio.
4. **CHANGELOG y versión desde los commits:**
   - formato convencional del mensaje de commit;
   - el humano responsable y el modelo van como trailers;
   - el test que hoy exige escribir el CHANGELOG a mano se reemplaza por uno que valida los trailers.
5. **Checks de PR como plantilla.** Un pipeline verifica versión, CHANGELOG y formato de commits, junto con una protección de ramas. `karvey-init` la instala en cada proyecto nuevo y `karvey-upgrade` en los que ya existen.
6. Medir contra la línea base.

## Ola 2: Dieta de contexto y núcleo (3.15.0)

De wave3 se toman solo S-1 y S-2; el resto queda para la Ola 5.

1. **Medición y presupuesto de contexto por fase:**
   - un `_core.md` corto;
   - listas cerradas de lo que carga cada fase;
   - `impl` no carga deploy, versionado ni tracker;
   - deploy e init se dividen en núcleo más referencias.
2. **Núcleo y extensiones.**
   - El plugin núcleo queda con 19 skills.
   - El plugin `karvey-extensions` lleva las otras 14 (design-graphic, infra, team, decisions, standards, diagram, docs, devex, retro, scrape, benchmark-models, import, health, guard).
   - `karvey-infra` y `karvey-design-graphic` corren solo cuando el cambio las necesita.
3. **Política de riesgo en `project.json`.**
   - Lo rutinario y reversible no se pregunta: un key value en el vault de dev, una variable de entorno, una migración en dev.
   - Solo se pregunta lo irreversible, lo que toca producción, lo que cuesta dinero o lo que da acceso a terceros.
   - Se entrega con una plantilla de permisos en `settings.json`.
4. **Secretos impuestos, no solo escritos.** Una regla de permisos deniega leer o imprimir valores del vault, y un hook lo verifica. El agente crea la entrada; el valor lo pone el pipeline o un humano.
5. **Graphify como consulta opcional.** Se expone como herramienta de búsqueda y se regenera solo al archivar. Sin Graphify, el respaldo es `modules.md` más grep.
6. Medir.

## Ola 3: Construcción bien hecha (3.16.0)

Ataca la causa del «las tareas no quedan bien hechas».

1. **Arquitectura (fase 5):**
   - mapa de módulos vivo (`docs/spec/modules.md`);
   - cada requerimiento se asigna a un módulo existente; un módulo nuevo necesita justificación y aprobación del humano;
   - inventario de reutilización;
   - modelo de datos del cambio (`data-model.md`).
2. **Tareas (fase 7):**
   - las piezas comunes se construyen primero;
   - cada tarea dice qué debe usar y qué no debe crear;
   - cada tarea trae sus pruebas de aceptación y su paquete mínimo (la tarea, el estándar de su capa y la lista de reutilización).
3. **Implementación (fase 8): un director con ejecutores desechables.**
   - Un subagente nuevo por tarea, solo con su paquete.
   - Ante una duda, el ejecutor devuelve la tarea al director.
   - Hay paralelismo solo entre tareas independientes, con un worktree por subagente.
4. **Revisión obligatoria por tarea.** La hace `karvey-second-opinion` con otro modelo o, si no hay, con el mismo modelo en contexto limpio. Nunca se salta.
5. **Límite de 3 intentos por tarea.** Al llegar al límite, la tarea se detiene y escala al humano.
6. **Hooks de calidad:**
   - Stop: no deja cerrar sin checklist, tests, revisión y commit; tiene salida por el límite de intentos;
   - duplicación (tipo jscpd) como gate de test;
   - bloqueo de módulos que no están en el mapa;
   - un empujón para consultar el grafo.
7. **Git automático.**
   - Pull al abrir la sesión y antes de cada tarea.
   - Commit convencional al cerrar cada tarea, con su ID.
   - Push a la rama del cambio. Dev y main siguen por PR.
8. **Del modelo a scripts:**
   - el checklist, el estado de las tareas y el tracker los actualiza un script cuando la tarea pasa sus tests;
   - una sola fuente de verdad para las tareas, el tracker: `PLAN.md` y `tasks.md` dejan de ser registros paralelos.
9. Medir.

## Ola 4: Piloto automático y cierre (4.0.0, por defecto bloqueante)

1. **Piloto automático por defecto en todo el pipeline:**
   - al cerrar una fase, la siguiente parte sola y solo se detiene en los gates por rol;
   - al abrir sesión, retoma sin pedirlo;
   - el humano describe el cambio con sus palabras y el método lo clasifica en un carril;
   - no hay modo guiado.
2. **El mockup como loop explícito con el humano.** Esa es la aprobación del Qué.
3. **Bloqueo por fase en vez de aprobaciones por frase.**
   - Se simplifican los hooks de approval, plan-gate y los parsers del prod-gate.
   - Se retira el shim `plan-gate.sh`.
   - El control de producción queda en los checks del repo y en el gate por release.
4. **Cierre de cambios:**
   - el alcance se congela con el Cómo;
   - lo nuevo va al backlog como cambio futuro;
   - los bugs tienen severidad y solo los bloqueantes impiden cerrar;
   - un cambio abierto a la vez por línea de trabajo;
   - el cambio se archiva solo cuando pasan sus pruebas de aceptación y la QA.
5. **QA como revisión de conjunto del release.** Usa herramientas deterministas (Semgrep, dependencias, secretos), el golden path convertido en reglas, y un revisor que cita archivo y línea. Un punto sin evidencia cuenta como no evaluado.
6. **Equipo:**
   - el modelo director-ejecutores reemplaza la capa de pares;
   - los especialistas (contable, legal, diseño) quedan como subagentes de una página;
   - no hay agente CEO.
7. **Migración.** `karvey-upgrade` lleva los proyectos de 3.x a 4.0, con dry-run. Se documenta qué se rompe y qué pasa con los cambios en curso.
8. Medir contra las metas. Si no se cumplen, 4.0.0 no sale como bloqueante y queda advisory.

## Ola 5: Extensiones (4.1.x en adelante)

Cada punto es un cambio propio, en el orden en que haga falta:

- **Gestión por dominios:** tareas, portafolio, personas y presupuesto, con un adaptador de herramienta propia sobre MCP existente. La configuración de la herramienta propia vive fuera del repo público.
- **Estándares:** secciones nuevas en todo estándar (módulos, datos, aceptación, reglas verificables, seguridad, presupuestos, riesgo) y plantillas por tipo de proyecto (juegos, micro-SaaS, web, negocio, móvil, APIs).
- **Carril de exploración:** prototipo rápido sin specs ni gates.
- **Arranque en proyectos existentes:** generar el mapa de módulos y el modelo de datos inicial.
- **Retorno desde producción:** las alertas entran solas al backlog como bugs.
- **Modelo por rol:** qué modelo dirige, cuál ejecuta y cuál revisa, integrando herramientas existentes.
- **Modo organización opt-in:** dueños por torre, contratos, reserva de módulos y tren de releases.
- **El resto de wave3:** página del sponsor, Q-NN y riesgos, design system, WBS, portafolio, WSJF, portabilidad y la página en 4 idiomas.
- **mockup-conformance y living-docs:** se reevalúan contra el núcleo nuevo; se integran o se descartan.

## Qué pasa con las ramas actuales

| Rama | Destino |
|---|---|
| wave2-structural | Base de la Ola 1 (3.14.0) |
| wave3-optimization | S-1 y S-2 pasan a la Ola 2; el resto queda en pausa hasta la Ola 5 |
| mockup-conformance | Merge cerrado en su rama; en pausa hasta la Ola 5 |
| living-docs | En pausa hasta la Ola 5 |
| fix/bug170 (PR #34) | Ola 0 |
| fix/bug53 (PR #27) | Es de otra sesión; no se toca |

## Aprobaciones del humano

- **Este plan completo:** una aprobación cubre la Ola 0 y el trabajo interno de cada ola.
- **Por ola**, dos momentos:
  - Qué+Cómo, al presentar la arquitectura y las tareas de la ola;
  - Producción, el merge del release a main.
- **Fuera de eso**, solo se pregunta lo que el plan no lista o lo que toque datos o producción de terceros.

## Riesgos

- **Rebase de wave2 sobre main.** Está 22 commits atrás, y hubo hotfixes de aprobación en ese tramo. Puede haber conflictos en `guards.py` y `karvey-state.py`.
- **Revisión por tarea con otro modelo.** Sube el costo de tokens; la medición dice si compensa.
- **Ruptura en 4.0.0.** Los proyectos con cambios en curso necesitan migración probada en dry-run sobre un proyecto real antes de publicar.

## Aprobación

Aprobado por Mauricio Quezada Ibáñez el 13-12-2026 (D-56): «si, tienes que registrarlo en tarien con sus epicas y todo, organizalo para que uses tarien como herramienta de project management».

## Seguimiento en el tracker

Proyecto «Dev Sprints Método Karvey», tablero «Karvey 14 (3.13.5 → 4.x)». Un sprint por ola; las olas futuras esperan en el backlog, cada una «espera a» la anterior.

| Ola | Feature | Tareas |
|---|---|---|
| Epic | TSK-13734 | revisión del documento fuente TSK-13733 (cerrada) |
| 0 · 3.13.5 | TSK-13735 (sprint «Ola 0») | 13741 tracker + D-56 · 13742 PR #34 · 13743 protección de main · bug 13744 CI pg-31 · 13746 archivar changes + PRs #26/#29 · 13747 higiene de ramas · 13748 ramas en pausa · 13749 línea base · 13750 release |
| 1 · 3.14.0 | TSK-13736 | 13751–13756 |
| 2 · 3.15.0 | TSK-13737 | 13757–13762 |
| 3 · 3.16.0 | TSK-13738 | 13763–13769 |
| 4 · 4.0.0 | TSK-13739 | 13770–13775 |
| 5 · 4.1.x | TSK-13740 | 13776–13782 (relacionada con TSK-3561) |
