# Propuesta: endurecer la comunicación entre agentes, Workflow Board y la CLI

Fecha: 2026-12-08. Parte de [auditoria-fiabilidad-bebuna-2026-12-08.md](auditoria-fiabilidad-bebuna-2026-12-08.md), cuyos IDs (H-…) se citan aquí.

Revisiones analizadas: workflow-board 108bfe7 y project-workflow-skills 64e2c47 (lo que hay desplegado).

Abreviaturas:
- **FB**: `feature-board.py`.
- **WF**: `feature-flow/scripts/workflow.py`.
- **MF**: `feature-flow/assets/workflow.json`.

Prototipos desechables en `/private/tmp/claude-501/s/634335500375/scratchpad/proto/`.

## 1. Diagnóstico de diseño: por qué los parches no bastan

Los hallazgos de la auditoría son síntomas de cinco decisiones de diseño. Mientras se mantengan, cada parche cierra un caso y deja abierto el siguiente.

| # | Decisión actual | Hallazgos que produce | Evidencia en el código |
|---|---|---|---|
| D1 | **El contrato vive en dos sitios.** La regla de hallazgos, bloqueos y `Verified` está implementada dos veces, en el tablero (`record_handoff`) y en el workflow (`record_session_handoff`), con almacenes distintos (estado del tablero frente a `workflow-policy.json`). En modo tablero la del workflow no se ejecuta. | H-C1, H-C2 | FB:2715-2773 frente a WF:893-929; WF:810 solo registra si existe `workflow-policy.json` |
| D2 | **La entrega es prosa que se valida a posteriori.** El resultado son cinco strings (`outcome`, `summary`, `subject`, `details`, `options`). Hallazgos, cierres y bloqueos se extraen con regex del markdown de `details` cuando la sesión ya terminó. Si falla, se pierde la ronda entera y el motivo no vuelve al agente. | H-C1, H-C2, H-C3 | `ROLE_FIELDS` FB:88; regex FB:2735-2756; `next_job` descarta el feedback, FB:2395-2402 |
| D3 | **El estado de ejecución es un JSON mutable sin dueño ni versión.** `running` es un campo que se limpia al final de `run()`, fuera de un `finally`. `write_json` usa un `.tmp` fijo y no tiene lock entre procesos. El hilo de `run()` trabaja sobre una copia en memoria mientras `act`, `pause` y los temporizadores leen y guardan por su cuenta. Las lecturas toleran todo (`read_json` → `None`) y los campos opcionales se leen como obligatorios. | H-B1, H-B2, H-C4, H-C8, H-O1, H-O2 | FB:1521-1531, 2484-2560, 3349-3369; WF:2083-2095 |
| D4 | **El adaptador de CLI deduce el resultado de texto libre.** Mira primero el stderr y después el stream; el código de salida pesa más que el resultado válido; los errores se clasifican con regex sobre mensajes. | H-C5, H-C6 | FB:336-398, 70-90 |
| D5 | **El backend no tiene dueño.** Lo arranca el preflight, lo usa cualquier rol, cualquiera lo para (agentes incluidos) y lo poda el tablero según una heurística global. La salud se certifica en un solo momento y la evidencia la exige otra vez en vivo (`verify_record` → `verification_input` → `environment()`). | H-D1…H-D9 | WF:1782-1890, 2055-2064, 2129-2138; FB:3612-3645 |

A esto se suma un problema transversal: **el Operador no tiene operaciones del tablero a su altura** (D6: H-O1, H-O2). Su única salida para un estado inconsistente es reiniciar el servicio como root (H-S1).

### Reproducciones nuevas que sostienen el diagnóstico

1. **La escritura concurrente del estado corrompe el fichero (D3).** `proto/current_write.py` reproduce la semántica de `write_json` (FB:1528) con dos procesos que escriben el mismo estado. En 3 de 3 ejecuciones el fichero final no es JSON válido, por ejemplo `{"workflow": 14, "tablero": 9}}`. Con ese fichero, `read_json` devuelve `None` y la tarjeta **desaparece** del tablero (`states()` la omite y `load()` responde «is not on the board»).

   Dentro del proceso del tablero el lock `saving` evita que dos escrituras se mezclen. El riesgo llega cuando escribe un segundo proceso: el Operador, una recuperación manual o un segundo tablero. Aun dentro del proceso quedan las **actualizaciones perdidas**: `run()` guarda su copia en memoria, que es anterior a lo que hayan guardado `pause` o `act` mientras tanto.
2. **El modelo propuesto aguanta los casos de la auditoría.** `proto/test_ledger.py`, salida real:

   ```
   1 KeyError: error failed KeyError: 'passed'
   2 tras SIGKILL+reconcile: error interrupted
   3 doble ejecución: ya hay una ejecución viva
   4 CAS obsoleto: rev 2 != esperado 0
   5 concurrencia: n = 500 rev = 500 journal = 500
   6a accept sin cierre: {'accepted': False, 'problems': ["faltan cierres: ['EXP-VAL-01']"]}
   6b accept con cierre: {'accepted': True}
   ```

## 2. Principios del diseño

1. **Un solo dueño por dato.**
   - El workflow es dueño del *contrato de entrega* (esquema, hallazgos, cierres, evidencia).
   - El tablero es dueño de la *ejecución* (máquina de estados, intentos, procesos, backend).
   - La CLI de agente solo transporta.
2. **Validar en el momento de producir, no después.** El agente recibe el rechazo dentro de su sesión y lo corrige allí.
3. **Lectores tolerantes con lo antiguo; escritores estrictos con lo nuevo.** Todo dato lleva `schema` o `contract`, y cada lector sabe actualizar las versiones anteriores.
4. **Nada queda en un estado intermedio sin un responsable vivo.** Todo `running` lleva un lease con pid y latido. Lo que no tiene un lease vivo se reconcilia.
5. **Toda transición es atómica, versionada y queda en el diario:**
   - compare-and-swap sobre `rev`;
   - el diario (append-only) se escribe antes que el snapshot.
6. **Los fallos de comunicación terminan en un diagnóstico recuperable que conserva el trabajo.** Ninguna ausencia de dato equivale a una aceptación.
7. **El menor privilegio es un límite del sistema, no del prompt.**

## 3. Alternativas y recomendación

### 3.1 Cómo entrega el agente (D1, D2)

| Opción | Descripción | A favor | En contra |
|---|---|---|---|
| A. Comprobar antes el formato en prosa | Darle al agente el formato y ejecutar la regex en `check-role`. | Cambio pequeño. | La entrega sigue siendo texto: el agente no sabe qué IDs tiene que cerrar si no se los dan, y la regla sigue duplicada. |
| B. Resultado estructurado en la respuesta final | Ampliar el esquema JSON (`verified[]`, `findings[]`, `blocker{}`). | Tipado, y lo valida el esquema de codex o Claude. | Llega cuando la sesión ya terminó, así que un rechazo cuesta una ronda. Opencode no tiene esquema. Los modelos ya devuelven listas donde se esperan strings (`string_fields`, FB:281). |
| **C. Entrega mediante una orden de la CLI del workflow (recomendada)** | Dentro de su sesión, el agente ejecuta `workflow.py handoff submit <id> --role … --outcome … --input handoff.json`. Esa orden valida contra el **ledger de hallazgos** y la evidencia, responde `accepted:false` con problemas concretos o graba una entrega sellada (hash del candidato + `handoff_id`). La respuesta final solo repite `handoff_id` y el resumen. | La validación ocurre antes de cerrar la sesión y el agente se corrige en el mismo turno. Funciona igual con codex, Claude y opencode. Una sola implementación del contrato. Se puede probar sin un modelo. | Añade un paso al agente, mitigado por la skill y por el prompt generado. El tablero tiene que comprobar el sello. |

**Recomendación: C, con B como cinturón.** El esquema de la respuesta final pasa a exigir `handoff_id`. Si falta o no coincide con una entrega sellada, el tablero no aplica la transición: reanuda **la misma sesión** con el problema exacto, con un único turno de corrección (el patrón que ya se usa para el subject, FB:2573-2596). Si vuelve a fallar, la etapa pasa a `error` con un diagnóstico recuperable. Nunca se interpreta como aceptación.

### 3.2 Estado de ejecución (D3)

| Opción | A favor | En contra |
|---|---|---|
| a. Mantener el JSON único y poner `try/finally` y `.get` | Coste mínimo. | No resuelve las actualizaciones perdidas, la corrupción, el compare-and-swap ni las ejecuciones huérfanas tras un SIGKILL. |
| **b. Snapshot + diario append-only + `rev` con compare-and-swap + lease (recomendada)** | Lo valida el prototipo. Sin dependencias. Permite auditar, hacer rollback por `rev` y reconciliar. | Hay que migrar las lecturas al nuevo almacén. |
| c. SQLite | Transacciones reales. | Las tareas y los artefactos viven en `.git/project-workflow-board`; supone otra dependencia operativa y otra herramienta para el Operador. Se puede adoptar más adelante sin cambiar la API de b. |

### 3.3 Backend (D5)

| Opción | A favor | En contra |
|---|---|---|
| a. Que cada rol lo arranque y lo pare | Simple. | Es lo que falla hoy. |
| **b. El tablero es su dueño y lo cede a cada etapa (recomendada)** | Un único ciclo de vida, readiness con reintento y estado observable. | Exige un contrato de `## Integration` algo más rico (lo detalla el §4.4). |

## 4. Diseño propuesto

### 4.1 Contrato de entrega v8 (dueño: el workflow)

**Ledger de hallazgos.** Vive en `docs/features/<id>/handoff-ledger.json` (WF lo escribe con `atomic_write` bajo `flock`) y sustituye a `findings` del estado del tablero y de `workflow-policy.json`. El tablero solo lo lee. Formato:

```json
{"schema": 1, "findings": {"functional:EXP-VAL-01": {"id": "EXP-VAL-01", "category": "functional",
  "state": "open", "opened": {"handoff": "h-17", "candidate": "<tree>"}, "evidence": "…"}},
 "handoffs": [{"id": "h-18", "role": "validator", "outcome": "accept", "candidate": "<tree>",
   "verified": [{"id": "EXP-VAL-01", "evidence": "…"}], "evidence_record": "<sha256>", "at": 0}]}
```

**Entrada para el agente.**
- Orden nueva: `workflow.py handoff brief <id> --role R` devuelve JSON con los hallazgos abiertos de su categoría, los IDs de criterio exigidos, el formato esperado por outcome y el candidato actual.
- El tablero la incluye en el prompt como `{handoff_brief}` y deja de usar `{code_findings}` en prosa (MF `steps.revalidate.task`).
- La skill del validador deja una única sección normativa: se elimina la contradicción entre `SKILL.md:102` y `:110`.

**Entrega.** `workflow.py handoff submit <id> --role R --outcome O --input <json>` valida, según el rol y el outcome:

| Rol/outcome | Exige |
|---|---|
| validator/visual `accept` | `verified[]` cubre exactamente los hallazgos abiertos de su categoría, cada uno con evidencia no vacía; un registro de verificación vigente para el candidato; cada criterio presente. |
| validator/visual `revise`/`polish` | `findings[]` con IDs únicos y evidencia; incrementa el contador y señala la escalada. |
| `block` | `blocker{impediment, owner, resume_when}` con los tres campos. |
| implementer `implemented`/`phase` | Evidencia vigente; `progress.md` con entrada; `feature.md` sin cambios. |
| cualquiera | El candidato (`code_tree`) no ha cambiado entre el registro de evidencia y el envío. |

Responde `{"accepted": false, "problems": [...]}` (exit 2) o `{"accepted": true, "handoff_id": "h-18", "seal": "<sha256 del registro>"}`. Además genera `validation.md` y `visual-review.md` desde los datos estructurados, de modo que el markdown deja de ser la fuente de verdad.

**Respuesta final.** El esquema añade `handoff_id` como string obligatorio. Al recibirla, el tablero ejecuta `handoff verify <id> --handoff h-18 --candidate <tree>` (que lee el ledger y recalcula el sello) y solo entonces aplica `step.on[outcome]`.

**Rechazo.** Si `handoff verify` falla o falta `handoff_id`, el tablero reanuda la sesión con el texto de `problems` (un turno). Si persiste, la etapa pasa a `error`, `reason=contract`, con los problemas visibles en la tarjeta y en `/recovery`. El trabajo y el worktree se conservan.

**Feedback de reintento.** `retry`, `answer` y `recover` guardan la instrucción en `checkpoint.note`, y `chain` la añade al prompt (FB:2692 ya lo hace con `note`), corrigiendo H-C3. La instrucción queda en el diario con su autor.

**Compatibilidad:**
- `contract` sube a 8 en MF.
- Al abrir una tarea con `contract < 8`, el tablero ejecuta `handoff migrate <id>`, que importa `state.findings` y `workflow-policy.json.findings` al ledger, en la etapa en que esté.
- Durante una versión, `handoff submit` acepta también un `--input` en markdown y extrae `- Finding:` y `- Verified:` con la regex actual. Así, un agente con una skill antigua puede entregar, y el rechazo le dice exactamente qué IDs faltan.
- El tablero mantiene la regex de FB:2749-2756 como comprobación redundante hasta la fase 4.

### 4.2 Registro de intentos (dueño: el workflow)

`verification-attempts.json` pasa a ser `verification-attempts.jsonl`, con estas reglas:
- Una línea por evento, `{"schema":2, "attempt":"<uuid>", "actor", "event": "started"|"finished", "outcome": "passed"|"failed"|"cancelled"|"interrupted", "started", "ended", "error"}`.
- Se escribe `started` al empezar, con append + `fsync` bajo `flock`.
- `finished` se escribe en un `finally` que captura `BaseException`. SIGTERM y SIGINT se convierten en `SystemExit` y en `cancelled`.
- Un `started` sin `finished` se lee como `interrupted`.
- Lector único `attempts(ident)` en WF. Normaliza el formato antiguo: sin `passed` → `interrupted`, `passed: true/false` → `passed`/`failed`.
- El tablero deja de leer ese fichero directamente (FB:2746-2748) y llama a `workflow.py attempts <id> --since <t>`.

Con esto H-B1 y H-C4 desaparecen por diseño: el campo opcional ya no existe y las escrituras concurrentes no se pisan.

### 4.3 Modelo de ejecución del tablero (dueño: el tablero)

**Máquina de estados explícita** por tarea, con las fases `idle → queued → starting → running → (handing_off) → idle | error | blocked | paused | escalated` y las transiciones declaradas en una tabla. Cualquier otra transición es un error de programación que se registra.

**Almacén** (prototipo `proto/ledger.py`):
- `state.json` es un snapshot con `rev`; `journal.jsonl` es el diario de eventos.
- Cada cambio pasa por `transition(expect_rev, change, event)` bajo `flock`: se escribe el diario con `fsync` y después se reemplaza el snapshot con un temporal único.
- Se prohíbe `save(state)` con una copia en memoria: `run()` relee y aplica deltas.
- Al leer, si el snapshot no se puede interpretar, se reconstruye desde el diario. Una tarjeta nunca desaparece.

**Lease:**
- `running` siempre va acompañado de `lease{pid, pgid, boot_id, started, beat, ttl}`.
- El hilo de la etapa renueva `beat`. Un callback de `stream()` lo hace con cada línea del agente y, en silencio, como mínimo cada 30 s.

**Invariante «nunca `running` sin proceso»:**
1. **Al terminar.** `run()` se estructura como `try: … except BaseException → finish(outcome=failed, error=traceback resumido) finally: assert phase != running`. El `done_callback` del Future comprueba la invariante y, si la ve violada, la registra y reconcilia.
2. **Vigilante.** Un hilo, cada 30 s, recorre las tareas en `running` cuyo lease no está vivo (pid ausente, `boot_id` distinto o latido caducado) y sin Future activo, y las pasa a `error`, `reason=orphaned`, con el checkpoint intacto. Sustituye a la reparación que hoy solo se hace al reiniciar (`recover()`, FB:1646).
3. **Al arrancar.** `recover()` usa la misma reconciliación.

**Intentos de etapa.** Cada `run` abre `attempts[]` en el estado, con `outcome` ∈ {passed, failed, cancelled, interrupted, contract_rejected} y la causa. `state.versions` se reescribe en cada intento con las versiones *ejecutadas* (H-C8).

**Pausa.** `pause` es una transición más: si no hay lease vivo, pasa directamente a `paused` y nunca se queda en «Pausando» (H-O1).

### 4.4 Adaptador de CLI (dueño: el tablero, `board-agents.py`/`execute`)

Pasa a ser una capa con un tipo de resultado único:

```
AgentRun = {session, result | None, exit, events_ok, failure: None | {kind, retryable, resume_same_session, message}}
```

**Orden de evidencia.**
1. Resultado válido en el canal estructurado: `--output-last-message` o `structured_output`.
2. Eventos estructurados del stream: `turn.failed`, `error`, `result.is_error`.
3. Código de salida.
4. stderr, solo como texto de diagnóstico.

Un resultado válido gana siempre, aunque el exit sea distinto de cero o llegue tarde; se registra como `exit_anomaly` (H-C6).

**Clasificación por tipo**, a partir de los campos estructurados y no de regex sobre stderr, y con política explícita:

| kind | Cómo se detecta | Política |
|---|---|---|
| `quota` | `turn.failed` con un código o mensaje de límite; `rate_limits` | Pausa con `until`; reanuda la misma sesión |
| `approval_required` | Evento de petición de aprobación en el stream, **no** el aviso de stderr | Sesión nueva con `approval_policy=never`; una vez |
| `network` | Errores de conexión o websocket sin `turn.completed` | Reintenta la misma sesión con backoff, hasta 3 veces |
| `session_lost` | `thread not found` | Sesión nueva desde el checkpoint |
| `timeout` | Plazo vencido sin resultado | `error` recuperable; conserva el checkpoint |
| `bad_result` | Resultado que no cumple el esquema | Reanuda la misma sesión una vez con el error del esquema |
| `crash` | exit ≠ 0 sin resultado ni evento | `error` recuperable |

**Avisos conocidos de stderr.** Un filtro reconoce avisos como «configured to ask a human for approval» y los anota como ruido, sin clasificar el fallo por ellos (H-C5).

**Pruebas del adaptador.** Se prueba con **ejecutores falsos**: un script `fake-codex`, otro `fake-claude` y otro `fake-opencode`, que reproducen las trazas reales de los transcripts de Bebuna (ya existe el embrión en el scratchpad de la auditoría).

### 4.5 Ciclo de vida del backend aislado

**Propiedad.** El tablero es dueño de un `Environment` por worktree, con estados `absent → starting → ready → degraded → stopping → absent` registrados en el estado de la tarea. Los agentes **no** pueden pararlo:
- el contrato de roles y BOARD_RULES lo prohíben;
- `worktree-integration.sh stop` exige `WORKFLOW_BOARD_ENV_OWNER=1`, que solo pasa el tablero;
- el read-guard o el hook de herramientas bloquea `stop` y `compose down` desde las sesiones.

**Contrato de `## Integration` v2** (ENVIRONMENT.md):
- campos `start`, `health`, `stop`;
- `start_timeout` total (por defecto 600 s);
- `health_interval`, `health_failures` (por defecto 2);
- `logs` (orden para mostrar la cola del log);
- `project` (nombre de proyecto Compose derivado del worktree).

**Readiness:**
- `start` se ejecuta en su propio grupo de procesos, con un único plazo total, y se le aplica `killpg` al vencer, junto con todo su árbol, para que no queden huérfanos con el `flock` (H-D2, H-D3).
- `health` se sondea hasta que pasa o vence el plazo.
- El backend solo se declara caído tras N fallos seguidos (H-D9).

**Cesión a cada etapa.** Antes de cada rol, el tablero hace `ensure_ready`, que arranca si hace falta. El rol recibe `{environment: ready, since, url}`. La evidencia registra `environment_key` y la salud *en el momento de verificar*. `verify_record` deja de exigir que el backend siga vivo cuando el tablero comprueba la entrega (H-D6): la validez de la evidencia depende del candidato y del entorno con que se generó, no del estado actual.

**Diagnóstico.** Si no queda listo, la tarea pasa a `blocked` con un `blocker` estructurado:
- `impediment`: «backend de integración no responde», con la cola de `start.log`, el exit de `start` y el tiempo transcurrido;
- `owner`: «host/ENVIRONMENT.md»;
- `resume_when`: «`health` exit 0».

El tablero reintenta solo una vez si la causa es `slow_start` (el plazo venció pero `start` seguía vivo).

**Poda segura** (H-D5). Solo se podan proyectos que cumplen las tres condiciones:
- su worktree está retirado o no existe;
- llevan más de 10 minutos sin contenedores;
- el `project` tiene el prefijo del tablero.

Nunca se tocan redes de terceros.

**Aislamiento:**
- puertos asignados por el tablero con reserva (fichero de lease por puerto) para cerrar la ventana TOCTOU;
- `down -v --remove-orphans` al retirar el worktree;
- estado fuera de `/tmp`, en `.git/project-workflow-board/env/<id>` (H-D7, H-D8).

**Bebuna** (cliente de referencia): adaptar `worktree-integration.sh` al contrato v2:
- `flock -w`;
- no recrear tomcat ni web si ya están sanos;
- `stop` por nombre de proyecto.

### 4.6 Operaciones de recuperación y límites del Operador

**API nueva del tablero** (también como herramienta del Operador):

| Operación | Efecto | Guardas |
|---|---|---|
| `GET /features/<id>/recovery` | `{phase, liveness: live\|stale\|none, lease, stage, checkpoint{step, at}, candidate, last_attempts, quarantine, blocker, rev}` | Solo lectura |
| `POST /features/<id>/recover` `{expect_rev, expect_stage, expect_candidate, instruction, quarantine: [attempt_ids]}` | Snapshot (`rev`) → mueve a `quarantine/` los registros incompletos sin borrarlos → reanuda desde el checkpoint con `instruction` para el siguiente rol → devuelve `{transition_rev, run_id}` | 409 si cambian `rev`, etapa o candidato; 409 si el lease está vivo; nunca salta validaciones independientes ni aprobaciones (`policy.skip_nodes` sin cambios) |
| `POST /features/<id>/release` `{expect_rev}` | Libera un `running` sin lease vivo → `error/orphaned` | 409 si el lease está vivo |
| `POST /features/<id>/rollback` `{to_rev}` | Restaura el snapshot y deja el evento en el diario; no toca Git ni worktrees | Solo con la tarea en `idle`, `error` o `blocked` |

**Verificación posterior.** El Operador llama a `/recovery` tras `/recover` y exige que `rev > transition_rev` y que `phase` sea `running` con un lease vivo o un estado final distinto del inicial. Su informe dice qué se recuperó, qué quedó en cuarentena y qué queda pendiente.

**Impedimento externo.** El Operador devuelve `blocker{impediment, owner, resume_when}` comprobable y no reintenta en bucle.

**Límites (requisito del diseño):**
- **Nivel `full`.** Se sustituye por `board` + brokers. El Operador conserva la instalación de dependencias a través de `workflow-board-install` (ver VM más abajo), pero nunca reinicia el servicio, nunca usa `sudo` fuera de los brokers, nunca lee secretos del entorno del servicio y nunca edita los JSON del estado: para todo eso tiene la API.
- **`bot_access` (FB:668).** Se añaden reglas de sistema, no solo de prompt.

**VM** (fase 0, fuera del código). El Operador **sigue pudiendo instalar dependencias**: lo que cambia es que el privilegio pasa por órdenes acotadas en lugar de `ALL`.

Uso real de `sudo` por la cuenta `workflow-board` en 14 días, según el journal:

| Orden | Veces |
|---|---|
| `/bin/bash` | 31 |
| `systemctl` | 11 |
| `workflow-board-install` | 9 |
| `nft` / `iptables` | 13 |
| `systemd-run` | 2 |
| sueltas (`sed`, `tee`, `docker`, `python3`, `node`…) | — |

`/usr/local/sbin/workflow-board-install` ya existe y está bien acotado: nombres Debian validados, solo fuentes oficiales, sin `--remove` ni recomendados y con un entorno limpio.

Propuesta:
- **`sudoers`.** Se sustituye `workflow-board ALL=(root) NOPASSWD: NOSETENV: ALL` por una lista de *brokers* por ruta exacta, cada uno un script root-owned, sin argumentos libres y con registro propio.
- **Brokers:**

  | Broker | Hace | Lo usa hoy |
  |---|---|---|
  | `workflow-board-install <paquetes…>` | Instala paquetes Debian (ya existe) | Herramientas de `## Required` |
  | `workflow-board-docker restart` | Reinicia el motor Docker | `systemctl restart docker` |
  | `workflow-board-net apply` | Aplica la regla nft versionada que permite el tráfico entre contenedores de un bridge | `nft`/`iptables` manuales |
  | `workflow-board-diag` | Lectura de `journalctl -u workflow-board*`, `systemctl status`, `ss` y `dmesg`, con los secretos filtrados | `journalctl`, `systemctl show`, `ss` |

- **Fuera de sudo:**
  - el reinicio del servicio del tablero, que pasa a la API de recuperación (§4.6);
  - `systemd-run`, `bash`, `python3` y `tee` como root.
- **Necesidades nuevas.** Si el Operador necesita algo que no cubre ningún broker (instalar fuera de Debian, como node, JDK o un binario), devuelve un `blocker{impediment, owner: "administrador de la VM", resume_when}` con la orden exacta. El administrador decide si se convierte en broker. Así la instalación sigue siendo autónoma en el caso común (`apt`) y el resto pasa por una persona.
- **Riesgo residual que se acepta.** Instalar un paquete Debian ejecuta sus scripts como root. Es aceptable con fuentes oficiales; se puede endurecer con una lista de paquetes permitidos por proyecto, derivada de ENVIRONMENT.md.

Resto de medidas de seguridad en la VM:
- sacar a la cuenta del grupo `docker` o usar Docker rootless;
- rotar el token del tablero y la contraseña del catálogo, que quedaron en el journal;
- prohibir secretos en la línea de órdenes (pasarlos por fichero o stdin);
- `LogFilterPatterns` o `sudo` con `log_input` desactivado;
- regla nft persistente para el tráfico entre contenedores de un bridge.

## 5. Matriz de cobertura: cada hallazgo y qué lo impide por diseño

| Hallazgo | Mecanismo que lo impide |
|---|---|
| H-B1 `KeyError passed` | §4.2: lector único y normalizado; `outcome` obligatorio; el tablero no lee el fichero |
| H-B2 `running` sin proceso | §4.3: `except BaseException`/`finally`, lease, vigilante y reconciliación |
| H-C1/H-C2 `Verified` | §4.1: `handoff brief` con los IDs, `handoff submit` dentro de la sesión, una sola implementación |
| H-C3 feedback perdido | §4.1: la instrucción va al checkpoint y al prompt; §4.6 `recover.instruction` |
| H-C4 intentos sin resultado y carreras | §4.2: JSONL con `flock` y `started`/`finished` |
| H-C5 stderr frente al stream | §4.4: orden de evidencia y clasificación por tipo |
| H-C6 exit ≠ 0 con resultado | §4.4: el resultado válido gana |
| H-C8 versiones | §4.3: versiones por intento |
| H-D1 el agente para el backend | §4.5: propiedad, variable del dueño, hook |
| H-D2/H-D3/H-D4 arranque lento, lock heredado | §4.5: grupo de procesos, plazo total, `killpg`, reintento `slow_start` |
| H-D5 poda | §4.5: poda con tres condiciones |
| H-D6 salud puntual | §4.5: `ensure_ready` por etapa; evidencia sin exigir el backend vivo |
| H-D7/H-D8/H-D9 | §4.5: `down -v`, estado fuera de `/tmp`, N fallos de `health` |
| H-O1/H-O2 | §4.6: `/recovery`, `/recover`, `/release`, `/rollback` con compare-and-swap |
| H-S1 | §4.6: sudoers, rotación de secretos, Operador sin `full` |

## 6. Plan por fases

Cada fase se publica sola, con tests y un despliegue `-dev.N`. La versión la fija el plan activo del usuario, no este documento.

| Fase | Repositorio | Contenido | Pruebas de regresión |
|---|---|---|---|
| 0. Seguridad | VM | sudoers con brokers (install, docker, net, diag), rotación de secretos, regla nft persistente | `sudo -l` como `workflow-board` lista solo los brokers; el Operador instala un paquete Debian que falta en ENVIRONMENT.md y la etapa continúa; una instalación fuera de Debian termina en `blocker` con la orden exacta |
| 1. Almacén y ejecución | workflow-board | Almacén con `rev` y diario, `transition`, lease, `run()` con `BaseException`/`finally`, vigilante, `recover()` compartido, `pause` sin colgarse, versiones por intento | Excepción arbitraria → `error`; SIGKILL del ejecutor → `interrupted` antes de N s; dos escritores → sin pérdidas; snapshot corrupto → se reconstruye desde el diario; pausa sobre una huérfana |
| 2. Intentos | project-workflow-skills | `verification-attempts.jsonl`, lector `attempts`, señales → `cancelled`, migración del formato antiguo | Registros antiguos, parciales y cancelados; KeyboardInterrupt y SystemExit; dos `verify-handoff` simultáneos |
| 3. Adaptador de CLI | workflow-board | `AgentRun`, orden de evidencia, clasificación, filtro de avisos, ejecutores falsos | Cuota con aviso de aprobación; resultado con exit 1; salida tardía; red; sesión perdida; `bad_result` con reanudación |
| 4. Contrato v8 | ambos (workflow primero) | Ledger, `handoff brief/submit/verify/migrate`, skills y MF (`{handoff_brief}`, `handoff_id`), validator `SKILL.md` unificado, rechazo con reanudación, feedback en `retry` | `accept` sin cierre → `accepted:false` en la sesión; corrección en el mismo turno; `handoff_id` falso → reanudación y después `error/contract`; migración de una tarea `contract 7` a mitad de revalidación |
| 5. Backend | ambos + Bebuna | Integration v2, `Environment` del tablero, `ensure_ready`, poda segura, reserva de puertos, bloqueo de `stop` por agentes | Arranque lento de 75 s con plazo de 180 s → `ready`; agente que ejecuta `stop` → bloqueado; dos worktrees simultáneos; poda que no toca un worktree vivo; VM reiniciada → `stop` sigue funcionando |
| 6. Recuperación | workflow-board (+ prompt del Operador) | `/recovery`, `/recover`, `/release`, `/rollback`, herramientas del Operador, verificación posterior | Escenarios del §7 |

**Orden y dependencias:**
- La fase 1 es la base: el compare-and-swap de la 6 y el estado del backend de la 5 la necesitan.
- La 2 y la 3 son independientes entre sí.
- La 4 necesita la 2 (evidencia y intentos).
- La 6 necesita la 1 y aprovecha la 4.

**Migración de tareas ya iniciadas:**
- **Fase 1.** Al cargar un estado sin `rev`, se crea `rev=1` y un diario con un evento `migrated`. Un `running` antiguo sin lease se reconcilia como hoy (pasa a `error`).
- **Fase 2.** El lector normaliza el JSON antiguo y la primera escritura lo convierte a JSONL, conservando el original como `.v1`.
- **Fase 4.** `handoff migrate` al abrir la tarea; la regex en prosa se sigue aceptando durante una versión.
- **Fase 5.** Si ENVIRONMENT.md no tiene los campos v2, se aplican los valores por defecto y la poda usa el prefijo del proyecto.

Ninguna migración requiere editar los JSON a mano ni parar las tareas en curso: se aplican al siguiente acceso, con el lock tomado.

## 7. Escenarios de aceptación ejecutables (casos Bebuna)

Van en `workflow-board/scripts/test-feature-board.py`, sobre un repo git desechable, con `fake-codex` y un `worktree-integration.sh` falso que admite retrasos y caídas. Cada escenario arranca un tablero real sobre un puerto efímero y solo usa la API HTTP. Ningún test edita JSON.

**E1. Recordatorios: la entrega no deja `running`**
- **Dado:**
  - una tarea `contract 7` en `implementation:approve`;
  - un `verification-attempts.json` antiguo con un intento sin `passed`;
  - `fake-codex` que entrega `implemented` con evidencia válida.
- **Cuando** el tablero registra la entrega.
- **Entonces:**
  - el intento se lee como `interrupted`;
  - la etapa avanza a validación;
  - no queda ninguna fase `running` sin lease en ningún instante (el test sondea `/recovery` cada 100 ms);
  - el worktree y el HEAD se conservan.

**E2. Recordatorios: fallo inesperado y recuperación por el Operador**
- **Dado** que se inyecta una excepción arbitraria (`TypeError`) en el registro de la entrega.
- **Cuando** termina la etapa.
- **Entonces:**
  - `/recovery` devuelve `phase=error`, `liveness=none` y el checkpoint de la etapa;
  - el Operador falso llama a `/recover` con el `rev`, la etapa y el candidato esperados, `quarantine=[intento incompleto]` e `instruction="revalida tras la implementación"`;
  - `/recovery` muestra `rev` mayor, `running` con un lease vivo y luego una revalidación **independiente** (sesión de validador nueva);
  - la tarea llega a `done`;
  - `quarantine/` conserva el registro.

**E3. Recordatorios: ejecución viva**
- **Dado** que `fake-codex` sigue vivo, durmiendo.
- **Cuando** se llama a `/recover` o a `/release`.
- **Entonces:** 409, no se lanza un segundo proceso y `rev` no cambia.

**E4. Recordatorios: huérfana tras SIGKILL**
- **Dado** que se mata con SIGKILL el grupo de procesos del ejecutor y el hilo de la etapa.
- **Cuando** pasa el vigilante.
- **Entonces:**
  - en menos de 60 s la tarea queda en `error/orphaned`, sin reiniciar el servicio;
  - `/recover` la reanuda desde el checkpoint.

**E5. Exportaciones: el cierre del hallazgo se exige dentro de la sesión**
- **Dado** el hallazgo abierto `functional:EXP-VAL-01` en el ledger y `fake-codex`, que actúa como validador:
  - primero ejecuta `handoff submit` con `accept` sin `verified`;
  - lee `accepted:false` con «faltan cierres: [EXP-VAL-01]»;
  - vuelve a enviar con `verified=[{EXP-VAL-01, …}]`.
- **Cuando** termina la sesión con `handoff_id`.
- **Entonces:**
  - el prompt contenía `EXP-VAL-01` en `{handoff_brief}`;
  - la transición se aplica a la primera, sin perder ninguna ronda;
  - el hallazgo queda `closed` con su evidencia.

**E6. Exportaciones: validador que ignora el contrato**
- **Dado** `fake-codex`, que responde `accept` sin `handoff_id`.
- **Cuando** termina la sesión.
- **Entonces:**
  - el tablero reanuda la misma sesión con el problema exacto (comprobado en el stdin del falso);
  - si persiste: `error/contract`, con el trabajo conservado y nunca `accept`;
  - después, `/recover` con `instruction` hace que la instrucción aparezca en el prompt siguiente.

**E7. Exportaciones: backend parado entre etapas**
- **Dado** que el implementador falso intenta ejecutar `worktree-integration.sh stop`.
- **Entonces:**
  - la orden se rechaza (sin variable del dueño o bloqueada por el hook);
  - si se fuerza la caída, `ensure_ready` lo arranca antes del validador;
  - con un arranque de 75 s y un plazo de 180 s queda `ready`;
  - con un fallo permanente: `blocked`, con `impediment`, `owner`, `resume_when` y la cola de `start.log`.

**E8. Compare-and-swap y rollback**
- `/recover` con un `expect_candidate` obsoleto → 409 sin cambios.
- `/rollback` a `rev` previo → el snapshot coincide byte a byte; Git y los worktrees siguen intactos.

**E9. Adaptador de CLI.** Ejecutando `fake-codex`:
- con el aviso de aprobación en stderr y `turn.failed` de cuota → `paused` (cuota), misma sesión;
- con un resultado válido y exit 1 → se acepta, con `exit_anomaly` anotado.

## 8. Conclusión

- **Parche frente a diseño.** Los parches de la auditoría (`.get`, `finally`, feedback) se reabsorben en las fases 1, 2 y 4 como efectos del nuevo modelo, no como arreglos sueltos.
- **Cambio de contrato.** El cambio que evita que el problema se repita es:
  - una sola implementación del contrato, en el workflow, validada **dentro** de la sesión por la CLI del workflow;
  - un estado de ejecución transaccional, con lease y reconciliación continua;
  - un adaptador de CLI que confía primero en los datos estructurados;
  - un backend con un único dueño;
  - operaciones de recuperación con compare-and-swap que hacen innecesarios tanto la edición manual de JSON como el reinicio como root.
- **Prioridad.** Recomiendo empezar por la fase 0 (seguridad, sin código) y la fase 1, que elimina la clase de fallo más cara: tarjetas en `running` sin proceso.

**Incertidumbres que conviene confirmar en la implementación:**
- si `codex exec` emite un evento estructurado para la petición de aprobación (si no lo emite, `approval_required` se deduce por descarte en el adaptador);
- el comportamiento de `--output-schema` con objetos anidados en `codex exec resume` (no afecta a la opción C, que solo exige `handoff_id`);
- el coste en tokens de un turno de corrección frente a una ronda perdida, que hay que medir con las métricas existentes.
