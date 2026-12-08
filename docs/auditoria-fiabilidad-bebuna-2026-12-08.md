# Auditoría de fiabilidad: Project Workflow, Workflow Board y CLIs (Bebuna, 2026-12-07/08)

Auditoría de solo lectura. No se ha modificado el tablero activo, sus tareas ni el despliegue. Abreviaturas usadas en el documento:

- **FB:** `workflow-board/plugins/feature-board/skills/feature-board/scripts/feature-board.py` en 108bfe7.
- **WF:** `project-workflow-skills/plugins/project-workflow/skills/feature-flow/workflow.py` en 64e2c47.

Reproducciones en `/private/tmp/claude-501/s/540887442162/scratchpad/repro/`. El scratchpad es temporal: copia aquí lo que quieras conservar.

## 0. Revisiones que intervinieron

| Componente | Exportaciones | Recordatorios |
|---|---|---|
| Tablero | 108bfe7 (0.20.2) | `state.versions` dice ec30d0d (0.20.0), pero las métricas muestran 108bfe7 desde el reinicio de 19:00:40Z |
| Workflow | 64e2c47 (0.20.2) | `state.versions` dice 4986725 (0.20.1); desde 19:00:40Z, 64e2c47 |
| CLI | codex (`codex exec` / `codex exec resume`) | codex |

Lo desplegado en la VM coincide con el HEAD local (los ficheros `DEPLOYED_COMMIT`). Con `diff` he comprobado que `record_handoff`, `Board.run` y `verify_handoff` son idénticos en ec30d0d/4986725 y en HEAD, así que los defectos están en ambas revisiones. Además, `state.versions` se fija al registrar la tarea y no refleja lo que se ejecutó de verdad (H-C8).

## 1. Cronologías (UTC)

### Exportaciones

| Hora | Evento | Fuente |
|---|---|---|
| 12-07 ~23:28:58 | La verificación falla: «verification environment is unavailable». Antes, el implementador había ejecutado dos veces `worktree-integration.sh stop` y `health` devolvía exit 1. | transcript 20261207-232941, board.log |
| 23:56:11 | Reinicio del servicio por el Operador (sudo systemd-run); el revalidate en curso termina con exit -15. | journal, métricas |
| 12-08 00:00:21 | El validador entrega `accept` con pruebas en verde y el tablero lo rechaza: «Falta comprobar el cierre del hallazgo EXP-VAL-01». | estado, repair_log |
| 01:40:48 | Mismo rechazo. El reintento recibió un prompt idéntico al anterior. | ídem |
| 01:46:40 | Mismo rechazo (tercera vez). | ídem |
| 01:57:34 | Recuperación manual: se guarda `.before-recovery-…bak` y se reanuda la etapa con la instrucción explícita. | .bak |
| 02:01:52 | Revalidate n.º 4 con un bloque `## Verified Findings`: pasan las validaciones funcional y visual y la tarea se integra (`done`). | transcript 020152 |

### Recordatorios

| Hora | Evento | Fuente |
|---|---|---|
| 12-07 22:20:36 | `verify-handoff` termina con exit 130 (KeyboardInterrupt) y deja un intento sin `passed`. | transcript, verification-attempts |
| ~22:23 | El implementador termina con evidencia válida. `record_handoff` lanza `KeyError: 'passed'`, la excepción no se captura y la tarjeta queda en `running`, sin `error` ni log. | estado, reproducción |
| 23:00:35 / 23:55:36 | El Operador (nivel `full`) lanza como root scripts que esperan, ejecutan `systemctl restart`, reabren Bebuna y llaman a `/retry`. | journal |
| 23:56:12 | Al arrancar el servicio, `recover()` pasa `running` a `error` y el reintento sigue adelante. Llevaba unos 93 minutos colgada. | journal, FB:1646-1667 |
| 12-08 01:42:03 | Segundo intento sin `passed` (exit 130). | verification-attempts |
| ~01:45 | Se vuelve a colgar en `running` durante unos 13 minutos. | estado |
| 01:58:23 | Recuperación manual: copia de seguridad del estado y de los intentos, se apartan los registros incompletos, se conservan el worktree y los commits y se reanuda la etapa. | .bak (modo 644 frente al 600 del tablero) |
| 02:26 | Revalidación independiente, integración y `done`. | estado |

La recuperación de las 01:57–01:58 no la hizo el Operador. Su última sesión (014252) termina con «No cambié archivos» y después no hay más sudo en el journal. Lo más probable es que la hicieran una persona o una sesión externa por ssh. Es una inferencia con confianza alta.

**Repeticiones en otras tareas:**

- Rechazo por `Verified`: Exportaciones (3 veces) y Cuenta y ajustes (BUILD-001, 12-07 20:57:11).
- Intentos sin `passed`: solo Recordatorios (2).
- Reinicios con sesión nueva atribuidos a una aprobación: Recordatorios, Familia y Perfil del bebé.
- «Servicios parados» en board.log: 5 tareas.

## 2. Matriz de hallazgos

| ID | Prio | Hallazgo | Evidencia | Componente | Ruta |
|---|---|---|---|---|---|
| H-B1 | P0 | El lector accede a `attempt["passed"]` como clave obligatoria y lanza `KeyError` con registros antiguos, parciales o cancelados. | Reproducido en ec30d0d y HEAD | Tablero | FB:2747-2748 (ec30d0d: 2712-2713) |
| H-B2 | P0 | `Board.run` solo captura Workflow, OS, Subprocess y ValueError. La limpieza de `running` no está en `finally` y la excepción se queda en el Future sin registrarse. Resultado: `running` en disco sin proceso. | Reproducido; estado de la VM | Tablero (ciclo de ejecución) | FB:2534, 2550-2561, 2331; `record_handoff` :2767 |
| H-S1 | P0 | `workflow-board` tiene `(root) NOPASSWD: ALL`. Los agentes lo usaron: `systemctl restart docker` y `nft` el 6 de diciembre, y `systemd-run` como root el 7. El token del tablero quedó en el journal. | sudoers, journal | VM / Operador | /etc/sudoers.d |
| H-C1 | P1 | El contrato `Verified` se comprueba solo después de la sesión, en `record_handoff`. `check-role` no lo comprueba en modo board porque no hay `workflow-policy.json`, y `verify-handoff` no revisa `details`. | 3+1 rechazos | Workflow + tablero | FB:2749-2756; WF:921-926 |
| H-C2 | P1 | El agente no recibe la lista de hallazgos abiertos. `revalidate` inyecta `{code_findings}` en prosa y la skill del validador se contradice: `SKILL.md:102` no pide `Verified` y `:110` lo pide de forma ambigua. | transcripts | Workflow (skill y manifiesto) | workflow.json `steps.revalidate.task`; FB:2840-2841; feature-validator/SKILL.md:102,110 |
| H-C3 | P1 | `retry` descarta el `feedback`: el motivo del rechazo y la instrucción del Operador no llegan al agente. | Reproducido | Tablero | FB:2395-2402 |
| H-C4 | P1 | `verify-handoff` escribe en `finally` un intento sin resultado cuando hay una BaseException, y reescribe el fichero entero, de modo que dos ejecuciones simultáneas pierden intentos. | exit 130 en transcripts | Workflow | WF:2083-2095 |
| H-C5 | P1 | `stream()` da prioridad al stderr sobre el `turn.failed` del stream. Así, la cuota agotada se clasificó como «necesita aprobación»: no se pausó y se descartó la sesión. | Reproducido con codex falso; 00:11:03 | Adaptador CLI | board-agents/FB:396-397, 70-72 |
| H-D1 | P1 | Los agentes pueden parar el backend aislado (`worktree-integration.sh stop`) y dejan sin servicio al rol siguiente. | transcript 232941 | Workflow (contrato de roles) | feature-flow agents / references |
| H-D2 | P1 | Si `start` es síncrono, se mata a los 60 s y devuelve False sin aprovechar los 120 s de espera. El `prepare` real tarda más de 60 s. | R1b | Workflow | WF:1782-1800 |
| H-D3 | P1 | Los hijos huérfanos heredan el `flock`, de modo que el `prepare` siguiente sale con `exit 0` sin hacer nada y vuelve a aparecer «Servicios parados». | R1c | Bebuna + workflow | worktree-integration.sh:24-87 |
| H-D4 | P1 | Una compilación en segundo plano de más de 120 s acaba en «Servicios parados» sin reintento ni cola del log. | board.log:62,63,73,81,99 | Workflow + tablero | WF:1964; FB:82-84 |
| H-D5 | P1 | `prune_networks` borra redes de Compose sin contenedores, incluida la de un worktree que está arrancando. | R4/R4b: 2 de 6 `up` fallan | Tablero | FB:3612-3645 |
| H-O1 | P1 | No existe una operación para liberar una ejecución huérfana ni para apartar registros. `retry` exige `error`/`paused`, y la pausa sobre una tarjeta huérfana se queda en «Pausando». El Operador recurrió a reiniciar el servicio. | bot 225556 | Tablero | FB:2397 |
| H-O2 | P1 | Ninguna operación comprueba antes de actuar que la etapa y el candidato son los esperados. | Inventario de la API | Tablero | board-server.py, FB |
| H-C6 | P2 | Una respuesta válida con exit distinto de cero se descarta (`recover()` solo actúa tras un timeout). | Reproducido | Adaptador CLI | FB:383 |
| H-D6 | P2 | El preflight certifica la salud en un único momento. Si luego cae, se le pide al agente «Run gate --preflight», algo que no puede hacer. | board.log:100 | Workflow | WF:2062-2064 |
| H-D7 | P2 | `down` sin `-v` deja volúmenes huérfanos, y una ruta de worktree recreada reutiliza el volumen de BD. | `docker volume ls` | Bebuna + tablero | FB:3612 |
| H-D8 | P2 | El estado de Compose vive en `/tmp`. Tras el reinicio de la VM (12-07 12:27), `stop` sale con 0 sin parar nada. | VM | Bebuna | worktree-integration.sh |
| H-C8 | P2 | `state.versions` no refleja la revisión que se ejecutó. | Métricas frente al estado | Tablero | registro de tareas |
| H-D9 | P3 | Un `health` lento da un falso negativo, y entonces se paran tomcat y web aunque estén sanos. También: ventana TOCTOU en la elección de puertos y `docker desktop start` en Linux. | Código | Bebuna / workflow | — |

## 3. Reproducciones

| Caso | Dónde | Resultado observado |
|---|---|---|
| Intento sin `passed` (antiguo, parcial, cancelado) | Fixture con el código real de ec30d0d y de HEAD | `KeyError: 'passed'`, sin capturar por `run()`. En disco: `running='design:approve'`, `error=None` (igual que en la VM). |
| `retry` con feedback | Fixture | `('design:approve', '', True)`: la instrucción se pierde. |
| Aprobación en stderr y cuota en el stream | codex falso con `stream`/`execute` de HEAD | Se clasifica como aprobación, se usa una sesión nueva y no hay pausa por cuota. |
| Resultado válido y exit 1 | codex falso | El resultado se descarta. |
| Arranque lento (30 s frente a 10 s de espera) | `environment()` real con un script como el de Bebuna, en la VM (proyecto desechable) | `services_down` a los 12 s; 30 s después está sano. |
| `start` síncrono de 75 s | ídem | Fallo a los 60,0 s; el hijo queda huérfano. |
| Lock retenido | ídem | Fallo sin ninguna entrada nueva en `start.log`. |
| Parada entre etapas | ídem | La comprobación siguiente da `services_down`. |
| Dos worktrees a la vez | ídem | Puertos, proyectos y redes distintos; sin colisión. |
| Poda concurrente | ídem | 2 de 6 `compose up`: «network … not found». |

Lo contrastado con la VM son los estados, el journal, los transcripts, board.log, sudoers, `docker volume`/`network`, nft y el reinicio. Solo con fixtures o análisis estático:

- el ciclo completo del tablero con un ejecutor falso (no se ha ejecutado);
- la conservación de los worktrees y el rollback en la recuperación;
- el comportamiento real del binario de codex con `approval_policy=never`.

Además, la relación entre cada transcript y su ejecución se ha deducido por mtime.

## 4. Propuesta de corrección (en orden)

### Workflow Board

1. **Parche inmediato (H-B1, H-B2):**
   - `attempt.get("passed")`, y tratar como no superados los intentos sin resultado del turno actual.
   - En `run()`, `try/except Exception/finally`: guardar `error` con el traceback, limpiar siempre `running` y disparar `auto_diagnosis`.
   - `except Exception` también en `record_handoff`.
   - Tests: fixtures con registros antiguos, parciales y cancelados; `run` con KeyError/TypeError que termina en `error`, nunca en `running`.
2. **Vigilante de huérfanas:** periódicamente, si una tarjeta está en `running` sin Future vivo ni pid, pasarla a `error` («ejecución huérfana») sin esperar al reinicio. Test: matar el ejecutor a mitad de la ejecución.
3. **`retry` con feedback (H-C3):** pasar el `feedback` al `checkpoint.note` y, ante un rechazo de contrato, reanudar la misma sesión con el mensaje exacto (un único turno de corrección, como ya se hace con el subject en FB:2581).
4. **Adaptador CLI (H-C5, H-C6):**
   - Preferir `turn.failed` estructurado al stderr y filtrar el aviso de aprobación.
   - Aceptar un resultado válido aunque el exit sea distinto de cero.
   - Usar `fresh` solo ante un rechazo de aprobación real.
5. **Operaciones de recuperación (H-O1, H-O2):**
   - `GET /features/<id>/recovery` → `live | stale | error | blocked`, con la etapa, el checkpoint, el candidato, el pid y el último evento.
   - `POST /features/<id>/recover` con `expect_stage`, `expect_candidate`, `expect_running` e `instruction`. Devuelve 409 si algo no coincide o si hay un proceso vivo. Si no: snapshot, `quarantine[]` de los registros incompletos y relanzamiento desde el checkpoint con la instrucción. Devuelve el `transition_id`.
   - `POST /features/<id>/rollback?snapshot=…` (opcional).
   - No pueden saltarse validaciones independientes ni aprobaciones.
6. **Backend (H-D5, H-D4):**
   - Limitar `prune_networks` a los proyectos de worktrees retirados con más de 10 min de antigüedad.
   - Un KNOWN_ERROR `slow-service` con un reintento automático.
   - Volver a pasar el preflight en cada reintento.
   - Registrar quién paró el backend.
7. Actualizar `state.versions` en cada ejecución (H-C8).

### Project Workflow

1. **Cierre de hallazgos (H-C1, H-C2).** Opción recomendada: **entrega estructurada por ID**.
   - Un placeholder `{open_findings}` con las líneas exactas esperadas y un campo opcional `verified: [{id, evidence}]` en la respuesta.
   - `check-role --outcome accept` valida los IDs abiertos también en modo board, para que el agente lo compruebe antes de responder.
   - Unificar `SKILL.md:102` y `:110`.
   - **Compatibilidad:** el tablero sigue aceptando la regex actual de `- Verified:`. Las tareas ya iniciadas reciben `{open_findings}` en su próximo prompt sin migración.
   - Comprobar antes de tiempo el formato en prosa no basta, porque el agente seguiría sin saber qué IDs debe cerrar.
2. **Intentos (H-C4):**
   - Guardar `outcome ∈ {passed, failed, cancelled, interrupted}`, con `started` y `ended`.
   - Escribir el intento al empezar, bajo un lock de fichero, y escrituras atómicas.
   - SIGTERM → SystemExit para que el `finally` se ejecute.
   - Tests: KeyboardInterrupt y SystemExit, y dos `verify-handoff` concurrentes.
3. **Entorno (H-D1, H-D2, H-D6):**
   - `start` en su propio grupo de procesos, con un único timeout total configurable y `killpg` al vencer.
   - Diagnóstico que incluya el tiempo transcurrido, el exit de `start` y la cola de `start.log`.
   - Dos `health` fallidos seguidos antes de declarar el backend caído.
   - Que `verification_input` intente arrancar una vez.
   - Prohibir en el contrato de roles que los agentes ejecuten `stop` de `## Integration`.

### Bebuna (configuración del proyecto)

- `flock -w`.
- No parar tomcat y web si ya están sanos.
- `down -v --remove-orphans`.
- Estado fuera de `/tmp`.
- `stop` por nombre de proyecto.

### VM

- Sudoers mínimo: solo `workflow-board-install`.
- Prohibir al Operador reiniciar el servicio.
- Rotar el token del tablero que quedó en el journal y la contraseña del catálogo.
- Regla nft persistente para el tráfico entre contenedores de un mismo bridge.

**Compatibilidad con tareas ya iniciadas:** todos los lectores toleran el formato antiguo (`.get`, regex en prosa) y los registros sin `outcome` se interpretan como `interrupted`. Las tareas en curso no necesitan migración.

## 5. Escenarios de aceptación (sin tocar JSON a mano)

Se implementan en `scripts/test-feature-board.py` con un repo git desechable, un ejecutor falso y un `worktree-integration.sh` falso.

1. **Recordatorios.**
   - **Dado** una tarea en `implementation` con un intento del turno actual sin `passed`, y un implementador falso que entrega evidencia válida,
   - **cuando** el tablero registra el handoff,
   - **entonces**:
     - la tarjeta pasa a `error` («registro de verificación incompleto»), nunca se queda en `running`;
     - `GET /recovery` devuelve `stale=false`, `error`;
     - `POST /recover` con la etapa y el candidato esperados y la instrucción «revalida» crea un snapshot, aparta el intento en `quarantine[]`, conserva el worktree y el HEAD y lanza un único proceso;
     - la revalidación independiente se ejecuta y la tarea llega a `done`.
2. **Recordatorios, ejecución viva.** Igual que el anterior, pero con el proceso falso aún vivo: `POST /recover` → 409 y no se lanza un segundo proceso.
3. **Recordatorios, ejecución huérfana.** Se mata el ejecutor y la tarjeta queda en `running`: el vigilante la pasa a `error` en menos de N s, sin reiniciar el servicio.
4. **Exportaciones.**
   - **Dado** un hallazgo abierto EXP-VAL-01 y un validador falso que solo cumple si el prompt contiene `{open_findings}` con EXP-VAL-01,
   - **cuando** se revalida,
   - **entonces** el prompt lista el ID, `check-role` rechaza un `accept` sin él antes de terminar la sesión, la sesión se corrige en un turno y la tarea se integra.
   - **Variante:** el validador falso ignora el formato. Se produce un rechazo, `recover` con instrucción hace que la instrucción aparezca en el prompt siguiente y la tarea pasa.
5. **Conflicto.** `POST /recover` con un `expect_candidate` obsoleto → 409 sin cambios.
6. **Impedimento externo.** Si el backend no arranca, el Operador devuelve `{impedimento, responsable, condición: "health exit 0"}` y no reintenta en bucle.
7. **Rollback.** `POST /rollback` restaura el snapshot y verifica que el estado coincide byte a byte.
8. **Backend.**
   - Un `start` de 75 s con un timeout total de 180 s queda sano.
   - Un `stop` ejecutado por un agente se rechaza o se detecta y se arranca de nuevo.
   - La poda no borra la red de un worktree vivo.

## 6. Conclusión

**Parche inmediato** (tablero, unas pocas líneas): `.get("passed")`, limpieza en `finally` con `except Exception`, el feedback en `retry`, prioridad del error estructurado sobre stderr, la poda de redes acotada y el timeout de `start`. Con esto se evitan las tarjetas que quedan en `running` sin proceso y las rondas perdidas por un motivo que no llega al agente.

**Cambio de contrato** entre el tablero, el workflow y la CLI:

- hallazgos abiertos entregados por ID y validados por `check-role` antes de responder;
- un `outcome` explícito por intento;
- operaciones de recuperación con compare-and-swap de la etapa y el candidato;
- un contrato de roles que prohíba parar el backend compartido, más una readiness con reintento.

Esto exige cambiar a la vez el manifiesto, las skills y la API.

**Seguridad (urgente y fuera del código):** quitar `NOPASSWD: ALL` y rotar el token y la contraseña. Mientras no se haga, el Operador en nivel `full` es root en la VM.
