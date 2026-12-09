# Propuesta: un agente orquestador como motor de Feature Board

Análisis de solo lectura. No se ha cambiado código. Abreviaturas:

- **FB**: `workflow-board/plugins/feature-board/skills/feature-board/scripts/feature-board.py` en 698d8a0.
- **WF**: `project-workflow-skills/plugins/project-workflow/skills/feature-flow/scripts/workflow.py` en 33d0993.
- **MF**: `feature-flow/assets/workflow.json` (contrato 8), en la misma revisión.
- **FF**: `feature-flow/SKILL.md`. **IMPL**: `feature-implementer/SKILL.md`. **VAL**: `feature-validator/SKILL.md`.

## 0. Resumen

La premisa es correcta, pero con un matiz. El runner no falla porque sea determinista. Falla porque **mezcla dos cosas**: los guardarraíles (que deben ser deterministas) y la secuenciación (que no puede prever los imprevistos). Prueba de ello es que el board ya ha ido añadiendo agentes alrededor del runner para tapar huecos: el diagnosticador (FB:4400-4437), el integrador (FB:4477-4493) y el Operador. Son tres agentes con contextos y límites distintos, y ninguno puede decidir el flujo.

Recomendación: un único **orquestador por feature**, compartido por el modo sesión y el tablero. El tablero queda como almacén de estado, interfaz de aprobaciones, supervisor de ejecutores e integrador determinista. La CLI queda como verificador. Se migra por fases, empezando por usar el orquestador solo cuando el runner se detiene (fase 2), lo que ya resuelve el caso real con poco riesgo.

## 1. Diagnóstico

### 1.1 El caso real, punto por punto

| Imprevisto (modo sesión) | Qué hace hoy el tablero | Dónde |
|---|---|---|
| Faltan los navegadores de Playwright; el orquestador pide permiso, instala y relanza el implementer | El implementer tiene prohibido instalar navegadores y debe salir `blocked`. En el tablero, la respuesta del usuario vuelve a una sesión nueva del mismo rol, que sigue teniendo esa prohibición. Nadie con permiso para instalar actúa, salvo el Operador en *Acceso total* y a mano | IMPL:68; FB:3187-3191; FB:798-828 |
| Backend Docker caído | `integration-ensure` reintenta una vez solo si la causa es `slow_start`. Con cualquier otra causa queda `Blocked` a la espera de que `health` responda | FB:4670-4691; WF:2280-2286 |
| Distinguir un test que ya fallaba en el commit base | No existe la noción de baseline. Cualquier exit ≠0 de `init.sh` es `fail`. `verify-handoff` exige el gate completo y fresco, también en fases parciales. VAL:54 permite aceptar con un fallo previo demostrado, pero la CLI lo hace imposible: **las dos reglas se contradicen en los dos modos** | WF:2677-2682; WF:2493-2515; VAL:54 |
| Cerrar con una verificación manual imposible y dejarla en el documento de pendientes | No hay estado "diferido". Un hallazgo abierto bloquea `policy --review` y `close`. Además, `verification-plan.json` exige un `command` por escenario, así que no se pueden declarar escenarios solo manuales | WF:2759; WF:1867; WF:2530-2536 |
| Excluir del commit carpetas sin seguimiento ajenas a la feature | `git add --all` incluye todo lo no ignorado en el commit de la etapa | FB:4581; FB:3897; FB:3998 |
| Reintentar un comando de shell que falló | `timeout` y `crash` tienen 0 reintentos. El timeout del gate se clasifica como `environment` ("fix the host") y pasa a `needs_user` sin diagnóstico | FB:104-106; FB:3423-3424; WF:2502-2513 |
| Pasar a un subagente una decisión concreta | La tarea de cada paso es un texto fijo del manifiesto. Si falta algo, el rol solo puede bloquear y preguntar, o devolver `revise` | MF:629-1683 |

### 1.2 Inventario de paradas recuperables

**R** = lo resolvería un orquestador. **G** = debe seguir siendo un guardarraíl.

**Entorno y dependencias**

| Punto | Disparador → efecto | |
|---|---|---|
| FB:3553-3554 + KNOWN_ERRORS FB:85-98 | El preflight falla porque falta una herramienta o un servicio → `needs_user`, sin diagnóstico (FB:3165-3168) | R: pedir permiso, instalar o arrancar y reintentar |
| FB:4642-4691 | `integration-ensure` no queda `ready` → `Blocked` con un blocker estructurado | R: leer `log_tail`, reintentar con más plazo, lanzar un mecánico |
| WF:2365-2370 | `--version` ilegible → herramienta `outdated` ("desconocida") | R: falso negativo verificable |
| WF:2426-2434 | La huella del entorno incluye inodo, mtime y ctime de cada ejecutable. Un `brew upgrade` invalida toda la evidencia | G para el sellado; R para el grano, que es demasiado fino |
| WF:2480-2486 | Si hay `## Services`/`## Integration`, el gate nunca reutiliza resultados | R: coste de tiempo |
| FB:3245-3251, FB:3226 | Migración pendiente o `resume_close` de otra feature → no arranca | R: lanzar `workflow-migrate` (hoy lo hace el Operador) |

**Tests y verificación**

| Punto | Disparador → efecto | |
|---|---|---|
| WF:2677-2682 | `verify-handoff` (incluido `--partial`) exige que pase `init.sh` entero | R: fallos previos o ajenos bloquean una fase |
| MF:707-718 | El gate estático falla 2 veces → `Blocked` | R: clasificar si el fallo es previo |
| WF:2493-2513 | El deadline es total para todas las órdenes; un timeout se trata como "entorno" | R: distinguir timeout de entorno y ampliar el plazo |

**Estados intermedios y resultados**

| Punto | Disparador → efecto | |
|---|---|---|
| FB:1498-1503 | La acción no tiene paso para el estado del índice → error | R |
| FB:4207-4216, FB:3586-3588 | Outcome no admitido por el rol o por el paso → error y diagnóstico | R: preguntar al rol o reencaminar |
| FB:3604-3639 | Falta `handoff_id` o es inválido → un turno de corrección → `ContractError` | G el sellado; R la recuperación |
| FB:3671-3678 | Un blocker sin Impediment/Owner/Resume o hallazgos sin ID → error, no pregunta | R |
| FB:4605-4607 | "Executor did not produce a new candidate" → error | R: a veces es legítimo, por ejemplo una revalidación sin cambios |

**Reintentos y diagnóstico**

| Punto | Disparador → efecto | |
|---|---|---|
| FB:71, FB:3139-3144 | 2 diagnósticos seguidos o la misma firma de error → `needs_user` | R: cambiar de estrategia |
| FB:4424-4429 | El diagnosticador no arregla → `needs_user` (error, no pregunta) | R |

**Bucles y escalado**

| Punto | Disparador → efecto | |
|---|---|---|
| MF:714/724/739/1003/1052 | Límites `static` 2, `phases` 20, `amendments` 3, `repairs` 3, `polish` 3 → `Blocked`. Al contestar se repite el paso con el contador previo: no abre rondas nuevas | R: el usuario decide otra ronda |
| FB:3705-3710, FB:3747-3750 | `functional_limit`/`visual_limit` → `escalated`. **Bug**: `next_job` no tiene acción para ese estado (FB:3181, FB:3192), `rollback` no lo admite (FB:2277, FB:2419) y `act` no lo limpia (FB:3103-3104). Solo sale por `recover_item` | R + corregir ya |

**Git**

| Punto | Disparador → efecto | |
|---|---|---|
| FB:4477-4493 | El integrador devuelve una pregunta → `merge --abort` + error `needs_user`, no una pregunta con opciones | R |
| FB:4039-4051 | Las ramas paralelas chocan → `reset --hard` y "Reintentar" | R |
| FB:4812-4827 | La base avanza durante la integración, el checkout está sucio o falla el `push` → error | R: reintentar o preguntar |

**Artefactos**

| Punto | Disparador → efecto | |
|---|---|---|
| FB:4581 | Lo no rastreado entra en el commit | R: staging por lista explícita |
| FB:3998-4004 | Una rama toca ficheros fuera de `paths` → toda la ronda paralela falla | G la regla; R revertir lo sobrante |

### 1.3 Por qué no basta con más parches

- El manifiesto tiene **22 pasos** (MF:629-1683, unas 1 050 de sus 1 714 líneas). Muchos son variantes de contexto del mismo trabajo: `resume`/`resume-repair`, `fix-static`/`-repair`/`-adjust`/`-look`, `revalidate`/`-adjust`. Cada imprevisto nuevo multiplica estados.
- Cada salida rara acaba en uno de cinco destinos fijos (`contract`, `escalated`, `blocked`, `error`, `paused`; FB:3399-3431). Por eso, para un humano o un agente, "recuperar" consiste en reconstruir a mano el checkpoint (`recover`, FB:2368-2401).
- Las paradas que exigen criterio llegan al usuario como error, no como pregunta: diagnosticador e integrador (FB:4424-4429, FB:4487-4493).

## 2. Qué conservar como determinista

| Guardarraíl | Dónde vive hoy | En el rediseño |
|---|---|---|
| Rutas protegidas (`docs/specs/` solo en el cierre) | MF:201; FB:4583-4585, FB:3999-4001; WF:839 (`check-role`) | Igual. Lo comprueba el tablero en cada checkpoint y cada commit, sea quien sea el motor |
| Contrato y su aprobación (`revision --confirm/--amend`, digest) | WF:1638-1663 | Igual. El orquestador no puede confirmar un contrato: lo hace la acción del usuario en la web o el modo de autonomía fijado |
| Ledger de hallazgos y handoff sellado | WF:930-952, WF:1037-1147; FB:3604-3752 | Igual. Ningún paso cuenta como hecho sin `handoff verify` |
| Evidencia del gate sellada al árbol y al entorno | WF:2399-2434, WF:2673-2714 | Igual, con dos cambios: baseline de fallos previos y una huella más gruesa (§3.4) |
| Candidato aprobado = candidato que se integra | WF:2717-2733, WF:2742-2767; FB:4554-4565 | Igual |
| Cierre atómico, con journal y reanudable | WF:1846-1982; FB:4499-4517, FB:4524-4532 | Igual, y solo lo ejecuta el tablero (o la CLI en sesión) |
| Integración: squash, CAS sobre la base, `--ff-only`, push según la política | FB:4775-4847 | Igual. El orquestador lo **pide** y no ejecuta Git de entrega |
| Estado: CAS, journal, leases, huérfanos, recuperación | FB:1848-1985, FB:2151-2262, FB:2295-2430 | Igual, y además guarda el checkpoint del orquestador |
| Integración propiedad del tablero (`integration-stop` solo con `WORKFLOW_BOARD_ENV_OWNER`) | WF:2289-2322 | Igual |
| Read guard y aislamiento del worktree | `read_guard.py`; FB:864-975 | Igual para los roles. Se amplía con un guard de órdenes para el orquestador (§4) |
| Límites de reparación | MF `handoffs` (functional/visual 3) | Pasan a ser **presupuestos**: al agotarse se pregunta al usuario en vez de dejar `escalated` |

Pasa al agente: el orden de los roles, qué paso sigue a cada outcome, los reintentos, la clasificación de fallos, cuándo y qué preguntar, el texto concreto de cada encargo, la división en partes paralelas y la reacción ante entorno, conflictos y artefactos.

La CLI deja de ser el motor y queda como **herramienta y verificador**: `select`, `check-role`, `handoff verify`, `gate --status`, `check-evidence` y `policy --review` dicen si una transición es válida. No eligen la siguiente.

## 3. Rediseño propuesto

### 3.1 Arquitectura

```
Tablero (web + servidor)                  Worktree de la feature
├─ StateStore (CAS, journal, leases)      ├─ Orquestador (1 sesión del ejecutor, por turnos)
├─ Aprobaciones y preguntas (web)  ◄────► │    ├─ board role start …  → sesión de rol (adaptador actual)
├─ Supervisor de ejecutores               │    ├─ workflow.py check-role / handoff verify / gate --status
│  (cuota, pausa, timeouts, métricas)     │    └─ board ask / approve-request / decide / close-request
├─ Guardarraíles en cada checkpoint        └─ Roles: planner, prototyper, implementer, validators, mecánico
└─ Cierre + integración deterministas
```

- **Un orquestador por feature y por worktree.** Es una sesión del ejecutor configurado. No lee código ni ejecuta builds (FF:48 sigue vigente). Puede ejecutar la CLI, consultar el estado y hacer **operaciones de entorno** (instalar, arrancar servicios, reintentar órdenes) dentro de los límites del §4.
- **Los roles se lanzan con el adaptador actual del tablero** (`execute`/`attempt`, FB:829-975), no con subagentes nativos del ejecutor. Así se conservan la independencia de los validadores (sesión nueva), el read guard, los perfiles de modelo, las métricas, los avatares y el soporte de Codex y OpenCode. En modo sesión, el mismo puerto se implementa con subagentes nativos.
- **El diagnosticador, el integrador y las preguntas** se unifican en el orquestador. El mecánico pasa a ser un rol más que el orquestador puede lanzar para un fallo con causa en el worktree.
- **El Operador** sigue siendo de tablero: incidencias de la máquina, migraciones y recuperación de varias features. No orquesta features.

### 3.2 Comunicación tablero ↔ orquestador

**Ejecución por turnos y dirigida por eventos.** El orquestador no se queda vivo esperando: los roles duran más que el límite de cualquier orden de shell, y las pausas de cuota o del usuario y los reinicios lo romperían. Cada turno funciona así:

1. El tablero reanuda la sesión del orquestador con un **evento**: `start`, `role_finished{role, outcome, handoff_id}`, `answer{question_id, text}`, `approval{gate, decision, feedback}`, `base_moved`, `resumed_after_pause`, `integration_failed`…
2. El orquestador verifica con la CLI y decide. Emite órdenes con la CLI del tablero:
   - `board role start <role> --task-file … [--fresh]`: asíncrona, devuelve un `run_id`;
   - `board ask --question … --option … [--recommended N]`;
   - `board approve-request <gate>`: el tablero ejecuta los `checks` del gate y solo lo muestra si pasan;
   - `board decide --kind … --reason … --evidence …`;
   - `board close-request`.
3. Termina el turno con un estado de espera declarado: `waiting_role`, `waiting_user`, `waiting_approval`, `waiting_close` o `done`. Si no declara ninguno, el tablero lo trata como error del orquestador y lo reanuda una vez con el problema.

El tablero valida cada orden contra los guardarraíles antes de ejecutarla:

- el rol es conocido;
- el gate pide sus checks;
- un `close-request` exige aprobación vigente y candidato igual al aprobado.

Así, un orquestador equivocado puede perder tiempo, pero no saltarse una aprobación ni tocar `docs/specs/`.

**Estado persistido para reanudar.** El snapshot del ítem guarda el `session_id` del orquestador, el último evento entregado y la espera declarada. Ante un reinicio, el tablero reentrega el evento pendiente (idempotente por `event_id`). Si la sesión se perdió o creció demasiado, abre una nueva con `workflow.py brief <id>` (§5).

**Preguntas y aprobaciones web.** Se reutiliza lo existente: `answer`, `approve` y `revise` (FB:5157). Las preguntas del orquestador usan el mismo formato que las de los roles (pregunta en español y de 2 a 4 opciones con la recomendada primero). En modo sesión, `board ask` se mapea a `AskUserQuestion` / `request_user_input` / `question` (FF:12-14).

**Observabilidad.** Se mantiene el `agent.jsonl` de cada sesión y se añade el del orquestador, con sus decisiones como líneas de la pestaña *Agente*. La pestaña *Historial* muestra las decisiones del registro (§5) junto a los nodos.

### 3.3 Qué pasa con `workflow.json`

Se reduce a **contrato de verificación + presentación**. No se elimina.

| Sección | Destino |
|---|---|
| `items`, `cli`, `git`, `protected`, `edits`, `close`, `checks`, `handoffs`, `artifacts`, `try`, `models`, `autonomy` | Se queda: son invariantes, verificación o presentación |
| `nodes`, `repair`, `review` | Se quedan para dibujar. El nodo de una tarjeta lo dice el rol lanzado (`roles.*.node`) o el evento |
| `roles` | Se queda: skill, perfil, `fresh`, `deny_read`, `preflight` y `result`. `task_suffix` pasa a plantilla base del encargo |
| `rules` | Se queda: reglas para todos los roles |
| `actions`, `steps`, `parallel` (≈1 050 líneas) | **Salen del contrato.** Se sustituyen por una guía de flujo en prosa (`references/orchestrator.md`) y por invariantes nuevos |
| — (nuevo) `invariants` | Requisitos declarativos que el tablero comprueba en las órdenes del orquestador. Ejemplos: `implementer` solo tras `design` aprobado; `approve-request implementation` solo con `accept` funcional y visual vigentes; un validador siempre en `fresh`; presupuesto de reparaciones por categoría |
| — (nuevo) `budgets` | Máximos por feature: lanzamientos de rol, minutos de agente, tokens y diagnósticos. Al agotarse uno, se pregunta al usuario |

Esto sube el contrato a **9**. El runner actual se queda leyendo el contrato 8 mientras dure la migración.

### 3.4 Cambios en la CLI (sirven a los dos modos)

1. **Baseline de fallos previos.** `gate --baseline <commit>` repite las órdenes que fallaron en un worktree temporal del commit base y guarda en la evidencia `baseline_failures` (orden, firma y salida resumida) sellados con el árbol base. `verify-handoff` acepta un candidato cuyos fallos son exactamente un subconjunto de los de la baseline, siempre que pasen los escenarios de la feature. Esto resuelve la contradicción entre VAL:54 y WF:2677-2682 sin dejar la clasificación al criterio del agente.
2. **Verificaciones diferidas.** El ledger gana el estado `deferred`, con:
   - `approval` (quién y cuándo, siempre una respuesta del usuario o una política explícita);
   - `pending_doc` (ruta del documento de pendientes del proyecto, declarada en `ENVIRONMENT.md` o `AGENTS.md`);
   - la línea añadida.

   `policy --review` y `close` aceptan los `deferred` y la revisión final los muestra. `verification-plan.json` admite `mode: manual` sin `command`, y esas filas no forman parte de la evidencia sellada.
3. **Timeout distinto de entorno** (WF:2502-2513), con `--timeout` por orden y por suite.
4. **Huella del entorno más gruesa** (WF:2426-2434): versión y ruta resuelta, sin inodo ni ctime.
5. **Staging explícito.** `workflow.py stage-plan <id>` devuelve los ficheros de la feature (cambios en rutas tocadas por el plan y la carpeta de la feature) y los ajenos (no rastreados fuera de alcance). El tablero solo hace staging de lo primero; lo segundo, si queda, lo decide el orquestador o el usuario (sustituye a `git add --all`, FB:4581).
6. **`decide` y `brief`** para el registro de decisiones y la reanudación (§5).

### 3.5 Paralelismo

- Una feature = un worktree = un orquestador. Los huecos de **Tareas simultáneas** y la cola FIFO siguen como están; el orquestador ocupa el hueco igual que hoy la etapa.
- La integración en la rama base sigue serializada en el tablero. Las colisiones de rebase o merge llegan al orquestador de la feature como evento `integration_conflict`, con los ficheros afectados. El orquestador lanza un integrador (rol) o pregunta.
- Las ramas paralelas dentro de una feature (`each`/`branches`) las decide el orquestador. Es su planificación, no el manifiesto. El tablero mantiene `seal`/`join` deterministas (rutas por parte, `union` de ficheros de solo añadido).
- La cuota es común: el supervisor pausa también al orquestador. Las reanudaciones tras la pausa llegan como evento.

## 4. Límites de autonomía

| Decisión | El orquestador solo | Escala al usuario |
|---|---|---|
| Reintentar una orden, un rol o un `integration-ensure` | Sí, dentro del presupuesto | Al agotar el presupuesto o si la firma del error se repite 2 veces |
| Clasificar un fallo como previo | Sí, **solo con la prueba de `gate --baseline`** | Si no se puede ejecutar la baseline |
| Arrancar o reiniciar servicios declarados en `ENVIRONMENT.md` | Sí | Si necesita credenciales o el host |
| Instalar dependencias locales al proyecto declaradas en `ENVIRONMENT.md` (por ejemplo `npx playwright install`, `npm ci`) | Sí, y lo anota | — |
| Instalar en el sistema (`brew`, `apt`, `sudo`, globales, navegadores fuera del proyecto) o descargar binarios | No | Siempre, con la orden exacta y su tamaño u origen |
| Cambio del delta que conserva el comportamiento | Sí, a través del planner (`revision --amend`), como hoy (FF:92) | — |
| Cambio del delta que altera el comportamiento | No | Nueva aprobación de la propuesta (gate `design`) |
| Otra ronda de reparación al agotar el presupuesto | No | Sí: otra ronda, replanificar o dejar pendiente |
| Cerrar con verificaciones manuales pendientes | No | Sí, siempre (`deferred` exige una respuesta del usuario). En modo automático la feature queda a la espera |
| Excluir del commit ficheros ajenos | Sí, si están fuera del alcance de la feature y sin seguimiento | Si están en el alcance o el plan los menciona |
| Borrar ficheros o ramas, o `reset` | No | Siempre |
| Commit, squash, integración y push | No: los ejecuta el tablero según `git` y `--push` | Push solo con la política del proyecto (sin cambios) |
| Tocar `docs/specs/` | Nunca. Solo el cierre | — |

Cumplimiento determinista: el orquestador corre con un **guard de órdenes** (el mismo mecanismo de hook que `read_guard.py`), que bloquea las órdenes de sistema (lista equivalente a `SYSTEM_COMMANDS`, FB:226-228), `git commit/push/reset/rebase/merge/checkout`, y escrituras en `docs/specs/` y fuera del worktree. Una orden bloqueada solo se ejecuta tras un `board ask` respondido que la cite literalmente. El tablero emite un token de un solo uso que el hook acepta. Así, "pedir permiso para instalar" no depende de que el modelo obedezca.

## 5. Riesgos y contrapartidas

| Riesgo | Mitigación |
|---|---|
| **Coste en tokens**: una sesión más por feature, que se reenvía en cada turno | No lee código, solo JSON de la CLI y eventos. Los turnos son cortos y cacheados. Perfil de modelo propio (`roles.orchestrator.profile`). `budgets` por feature. Medirlo con `feature-board.py metrics` frente al runner antes de cambiar el valor por defecto (fase 3) |
| **No determinismo**: dos ejecuciones pueden tomar caminos distintos | Lo que importa (contrato, evidencia, ledger, candidato aprobado, cierre) sigue sellado y verificado. Varía el camino, no el criterio de aceptación. La guía de flujo fija el camino normal; el agente solo se desvía ante un imprevisto y lo deja registrado |
| **Auditabilidad** | `decisions.jsonl` en la carpeta de la feature, escrito solo por `workflow.py decide` (bajo lock y con sello, como el ledger). Cada entrada lleva `{at, kind, trigger, options_considered, choice, evidence, approval?}`. Un resumen se añade a `progress.md` bajo `## Decisiones del orquestador` y se archiva con la feature. La revisión final las muestra |
| **Reproducibilidad** | Se fijan al empezar el modo de autonomía, la versión de la guía de flujo, el perfil del orquestador y las versiones de skills y tablero (ya existe `state.versions`; conviene registrar lo que ejecutó cada turno, no solo lo del registro: H-C8 de la auditoría del 08-12) |
| **Contexto del orquestador en features largas** | Orquestador **renovable**: `workflow.py brief <id>` produce un resumen con el estado, el ledger, las últimas decisiones, la espera y los eventos pendientes. El tablero abre una sesión nueva tras cada gate o al superar un umbral de tokens, como ya hace con el planner a los cuatro usos (FB, `fresh` tras 4) |
| **Un orquestador que "arregla" demasiado** (por ejemplo, edita código) | Regla FF:48, guard de órdenes y comprobación del tablero: cualquier cambio de código entre dos lanzamientos de rol que no venga de un rol invalida el candidato y obliga a una nueva validación |
| **Dependencia de un ejecutor concreto** | Los roles van por el adaptador común. El orquestador solo necesita shell y reanudación de sesión, que ya usan los tres ejecutores (`--resume`, `exec resume`, `--session`) |

## 6. Plan de migración

**Fase 0 — Huecos de la CLI y del tablero (independiente del orquestador).** §3.4 puntos 1-5 y el bug de `escalated`. Beneficia ya al modo sesión y al runner, y es requisito para que el orquestador no tenga que improvisar donde hace falta prueba.

**Fase 1 — Orquestador compartido en modo sesión.**
- Extraer de FF:68-105 una guía `references/orchestrator.md` con el flujo normal, la tabla del §4 y la tabla de imprevistos (§1.1) con la respuesta esperada a cada uno.
- Definir los **puertos**:

  | Puerto | En sesión | En tablero |
  |---|---|---|
  | `launch_role` | Subagente nativo | `board role start` |
  | `ask_user` | Diálogo | `board ask` |
  | `request_approval` | Diálogo | `board approve-request` |
  | `record_decision` | `workflow.py decide` | Ídem |
  | `close` | `close` de la CLI + Git del orquestador | `board close-request` |

- Añadir `decide` y `brief` a la CLI.
- El modo sesión pasa a usar la guía sin cambiar su comportamiento.

**Fase 2 — Orquestador como gestor de excepciones del runner.** El runner sigue siendo el motor. Cuando una etapa termina en `blocked`, `needs_user`, `escalated`, `contract` o `conflict`, o el diagnosticador se rinde, el tablero lanza el orquestador con el evento y el checkpoint, en vez del diagnosticador o del integrador. Puede:
- reintentar desde el checkpoint (con `recover`, FB:2368-2401, que ya tiene CAS);
- preguntar al usuario;
- lanzar un rol de reparación;
- registrar decisiones.

Esto cubre el caso real (Docker, Playwright, fallo previo, timeout) con poco cambio: se reutiliza la API de recuperación y el runner conserva la ruta feliz. Se miden el coste y la tasa de recuperación.

**Fase 3 — Motor de agente opcional.** API de órdenes y eventos (§3.2), `invariants` y `budgets` en el contrato 9, y un selector **Motor: runner | agente** junto a Autonomía, fijado por tarea como el modo. La guía de flujo pasa a ser la única definición del camino normal en los dos modos.

**Fase 4 — Agente por defecto y retirada del runner.** Cuando las métricas de la fase 3 lo justifiquen: `actions`/`steps`/`parallel` salen del manifiesto, y `Flow`, `chain`, `apply`, `fan_out` y el diagnosticador se eliminan de FB. Se conservan `StateStore`, el supervisor, `seal`/`join`, `check`, el cierre y la integración. Se mantiene durante una versión la lectura del contrato 8 para las tareas en curso (como hoy `handoff migrate`).

En todas las fases, feature-flow en sesión y el tablero comparten la guía, los puertos y la CLI. La diferencia queda en quién implementa cada puerto.

## 7. Recomendación

Adoptar la premisa: **el agente orquesta y la CLI y el tablero verifican**. Hacerlo en este orden:

1. Fase 0 ya, porque corrige contradicciones que hoy bloquean también el modo sesión.
2. Fase 1 y fase 2 juntas: con poco riesgo resuelven el caso que motivó el cambio, y dan métricas reales de coste.
3. Fases 3 y 4 solo si la fase 2 confirma que el orquestador recupera la mayoría de las paradas con un coste aceptable.

No conviene sustituir el runner de golpe. Los guardarraíles están entrelazados con la secuenciación en FB (`advance`, `chain` y `apply` hacen las dos cosas), y separarlos es la parte cara. La fase 2 permite hacerlo con el sistema funcionando.

## 8. Decisiones que necesito

1. **Cómo lanza roles el orquestador en el tablero**: con el adaptador del tablero (recomendado: conserva independencia, read guard, métricas y los tres ejecutores) o con subagentes nativos del ejecutor.
2. **Instalaciones locales al proyecto declaradas en `ENVIRONMENT.md`** (por ejemplo `npx playwright install`): automáticas con registro (recomendado) o siempre con pregunta.
3. **Fallos previos demostrados con `gate --baseline`**: aceptar sin preguntar y mostrarlo en la revisión final (recomendado), o preguntar cada vez.
4. **Documento de pendientes del proyecto**: dónde se declara su ruta (`ENVIRONMENT.md`, `AGENTS.md` u otro) y si en modo automático una verificación diferida debe parar la feature (recomendado) o cerrarse sola.
5. **Alcance de ejecutores para el motor de agente**: los tres desde la fase 3, o Claude primero.
6. **Perfil de modelo del orquestador** y presupuesto por feature (lanzamientos de rol, minutos y tokens) a partir del cual pregunta.
7. **Destino del runner**: retirarlo en la fase 4 (recomendado) o mantenerlo como motor alternativo indefinidamente.
