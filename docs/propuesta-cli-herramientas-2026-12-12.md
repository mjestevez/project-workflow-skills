# Propuesta: la CLI como caja de herramientas, el agente como cabeza

Análisis de solo lectura sobre `main` en 12460a9 (skills) y la rama principal de project-workflow-board. Parte de la auditoría de Codex sobre el caso `sesion-persistente-portal` y de la propuesta del 2026-12-09 (`propuesta-orquestador-agente-2026-12-09.md`). Abreviaturas: **WF** = `feature-flow/scripts/workflow.py`, **FB** = `feature-board/scripts/feature-board.py`, **MF** = `feature-flow/assets/workflow.json` (contrato 10).

## 0. Resumen

La tesis se sostiene. Todos los costes que mide la auditoría salen de reglas que la CLI aplica igual a cualquier tarea:

- dos suites repetidas sobre un árbol ya probado (8 min 55 s);
- otra validación funcional completa tras un cambio solo de CSS;
- la matriz visual entera regenerada para comprobar dos hallazgos;
- trabajo de diagnóstico en el entorno.

El agente no podía saltarse ninguna de esas reglas, aunque viera que no aportaban nada.

Hay un matiz. No toda la lógica de la CLI es flujo, y no conviene borrarla toda. Una parte es **integridad de datos**: escritura atómica, sellos, locks y el journal del cierre. Esas reglas no deciden nada. Solo impiden que una herramienta escriba algo corrupto. La regla, tal como quedó en 0.30.0, es:

> La CLI **calcula, ejecuta y registra hechos**, y sale con 0 aunque esos hechos sean malos: lo que encuentra va en `problems` y `warnings`. Solo falla (exit 1) con una entrada que no puede procesar: un JSON roto, una ruta fuera del repositorio, un delta ilegible o un journal que ya no cuadra con los ficheros. Nunca rechaza un paso, nunca obliga a uno y nunca decide qué toca después, qué hay que repetir, cuándo una evidencia ya no vale ni cuántas vueltas se permiten. **Tampoco protege las aprobaciones rechazando**: las registra tal como se dieron e informa de la discrepancia.

Con esa regla, la integridad deja de basarse en que la CLI obligue a todo y pasa a basarse en la **trazabilidad**. Cada resultado queda ligado al árbol en el que se produjo. Cuando el orquestador reutiliza una evidencia en un árbol distinto, lo registra con `decide` y la revisión final lo muestra junto al diff.

## 1. Dónde está hoy la lógica

### 1.1 workflow.py (3760 líneas)

| Clase | Líneas aprox. | Qué es |
|---|---|---|
| Herramienta | ~2550 (68 %) | Parsers de delta, spec, tests y prototipo, contexto y code map, ejecución del gate, volcados, scaffold, migrate, attempts, stage-plan |
| Invariante | ~430 (11 %) | Escritura atómica, sellos y locks, journal y cierre, `revision` ligada al hash, aprobación ligada al candidato, propiedad del backend |
| **Política de flujo** | ~560 (15 %) | Lo que hay que sacar (§1.3) |
| Cableado argparse | ~200 (5 %) | — |

La parte que hay que reescribir es pequeña, pero es la que obliga a los roles a hacer el trabajo dos veces.

### 1.2 Tablero

La propuesta del 2026-12-09 ya se ha cumplido en lo que toca a los roles. El runner (`Flow`, `chain`, `apply`, `fan_out`, el diagnosticador) ya no existe, y el orquestador decide el orden de los roles, las reparaciones y cuándo preguntar. Pero el tablero sigue tomando decisiones en cuatro sitios:

- **Tras la aprobación final**:
  - `follow_base`, `needs_revalidation` y `reverify` (FB:3697-3753, 4023-4040) deciden si se revalida y por qué, y pueden cerrar sin agentes;
  - `integrate` (FB:4334-4356) vuelve a lanzar la aprobación si la base se movió.
- **Errores**: `run_stage` (FB:3314-3330) deja la tarea en `error` y espera a que el usuario pulse Reintentar. `retry_known_error` (FB:3045-3065) reintenta él solo.
- **Presupuestos**: `check_budget` (FB:3565) pregunta directamente al usuario, saltándose al orquestador.
- **Entorno**: `start_environment` (FB:4193-4237) se bloquea con un texto fijo.

### 1.3 Mecanismos de política, por impacto

| # | Mecanismo | Dónde | Efecto en el caso del portal |
|---|---|---|---|
| 1 | **Caducidad por igualdad exacta.** `verify_record` compara árbol, entorno, revisión, plan, prototipo, resultados y volcados. Cualquier diferencia significa «stale». `code_tree()` solo excluye `docs/features`. Lo usan `check-role`, `handoff submit/verify`, `next_step`, `check-evidence` y `close` | WF:3305-3315, 2665-2672 | El cambio de CSS invalidó la aceptación funcional (`h-8`) |
| 2 | **`fresh=True` forzado** en `verify-handoff`, para el gate estático y el completo, ignorando la caché por árbol. Además borra antes la evidencia previa | WF:3281, 3289, 3258 | El validador repite la suite del implementador sobre el mismo árbol (4:28 + 4:27) |
| 3 | **Volcado visual completo en cada aceptación.** Borra todos los JSON y exige que el inventario coincida exactamente | WF:3024-3034, 3270-3272, 3312 | El repaso focal de la skill se pierde al sellar |
| 4 | **Límite de reparaciones** (`escalated` cuando hay más de 3) | WF:1336-1339, 996; MF:706-707 | Corta el flujo sin que lo decida el orquestador |
| 5 | **Secuencia de roles en la CLI**: `next_step`, `SELECTION`, `ROLE_STATUS` | WF:961-1016, 80, 919 | Repite la guía del orquestador y puede contradecirla |
| 6 | **Reglas de aceptación en `submit`**: cerrar todos los hallazgos, una línea por escenario, cero hallazgos visuales, y vuelve a ejecutar `check-role` | WF:1286-1323, 1104-1115 | Rígidas aunque correctas en el caso típico |
| 7 | **Baseline como pase**, sobre un parser incompleto. No reconoce `FAIL:`/`ERROR:` de unittest, y los escenarios `gate` se emparejan por subcadena | WF:2870, 2807-2813, 3266 | Hizo falta un adaptador en `BASH_ENV` |
| 8 | **Precondiciones de `close` y `policy --review`** | WF:2118-2127, 3367, 3320 | Hizo falta otra suite solo para satisfacer el cierre |
| 9 | **Contradicción en las skills.** El implementador «deja el gate a los validadores» (implementer:33) y a la vez debe ejecutar `verify-handoff` tras cada reparación (implementer:99). Al validador se le promete reutilizar el gate (validator:52), pero `verify-handoff` lo vuelve a ejecutar (validator:114) | skills | Ningún agente puede resolverlo |

## 2. Qué se queda mecánico

> **Actualizado en 0.30.0.** Esta tabla era la propuesta inicial. Por decisión del usuario, las filas de aprobación (`revision --confirm`, aprobación final ligada al token, `handoff defer` con aprobación, `docs/specs/` solo en el cierre y el tope de presupuesto) ya no bloquean. Ahora son hechos informados (ver fase 5). Solo se mantienen como errores el sello, la escritura atómica, los locks, el journal del cierre y que el árbol no cambie durante una verificación (que pasa a ser la causa del intento).

| Invariante | Dónde | Por qué |
|---|---|---|
| Sello del handoff y del ledger, escritura atómica bajo lock | WF:1269, 1340-1354 | Garantiza que lo registrado es lo que se registró. **El lock sale de la carpeta de la feature** (§4, fase 0) |
| `revision --confirm` ligada al hash de `feature.md` | WF:1900-1925 | El contrato que se implementa es el que el usuario aprobó |
| Aprobación final ligada al token exacto del candidato | WF:3371; FB:3664-3672, 4083-4092 | Lo que se integra es lo que el usuario vio |
| Cierre atómico, journal, reanudación, specs solo desde el delta | WF:2187-2248 | Un cierre interrumpido no deja specs a medias |
| `handoff defer` solo con aprobación registrada | WF:1399-1419 | Aplazar una verificación es decisión del usuario |
| Rutas protegidas, read guard, Git propiedad del tablero, CAS, leases, worktrees, integración squash + `--ff-only` | FB (ver la propuesta de 12-09 §2) | Aislamiento y entrega |
| Run lock por checkout y por dispositivo compartido | WF:2700-2753 | Recurso físico, no decisión |
| Comprobar que el árbol no cambió *mientras* corría una verificación | WF:3297 | Sin eso, el resultado no describe ningún árbol |
| Topes duros de presupuesto (tokens y minutos) | MF:233-238 | Protección de coste. La pregunta al usuario la hace el orquestador |

Todo lo demás pasa a ser un informe.

## 3. Cómo queda cada pieza

### 3.1 Herramientas que informan en vez de juzgar

| Hoy | Después |
|---|---|
| `verify_record` → «stale» | `evidence <id> [--actor X]`: por cada registro, las claves que difieren del estado actual y `git diff --stat <árbol registrado> <árbol actual>` clasificado por rutas (código, tests, estilos, plantillas, config, docs). Sin veredicto |
| `verify-handoff` con `fresh=True` | `verify-handoff` usa la caché del gate para el mismo árbol y entorno, y `--fresh` lo decide quien llama. El registro guarda el **hash del resultado** que reutiliza, así que el validador puede citar la ejecución del implementador sin repetirla |
| Volcado completo y borrado | `dump <id> [--frames F,…] [--sizes S,…]` regenera solo lo pedido. El inventario guarda por estado y tamaño el hash de PNG y JSON y el árbol que lo produjo. `dump-status` dice qué fotogramas se produjeron en otro árbol |
| `escalated` | `repair_counts` en `brief` y `handoff submit`. Lo decide el orquestador según la guía |
| `select`/`brief` con `next` | `select`/`brief` informan de qué artefactos hay, en qué estado y con qué evidencia. El siguiente paso es del orquestador |
| `status` con matriz `ROLE_STATUS` | `status` valida que el valor exista en el enum y escribe de forma atómica |
| `check-role`, `check-tests <id>`, `check-evidence` con exit 2 | Devuelven cada comprobación con `ok` y `detail`, y salen con 0 |
| `handoff submit` con reglas de aceptación | Acepta y sella si el formato es válido, y devuelve `gaps`: hallazgos abiertos no citados, escenarios sin criterio y candidato distinto del de la evidencia. Rechaza solo si el formato es inválido |
| `handoff verify` | Rechaza solo si el sello no cuadra. Devuelve `latest`, `candidate_matches` y `since_ok` |
| Baseline como pase | `gate --baseline` devuelve `failures`, `baseline_failures` y `new_failures` y conserva el exit del candidato. El parser reconoce unittest |
| Precondiciones de `close` | `close --check` informa de todo. `--apply` exige solo los invariantes: aprobación del candidato exacto, journal limpio y delta válido |

### 3.2 La política se muda a la guía del orquestador y a las skills

La guía del orquestador (`orchestrator.md`) gana una sección de **reutilización de evidencias**, que decide el orquestador y registra con `decide --kind reuse`:

- **Quién ejecuta las pruebas.** El implementador pasa la suite una vez por candidato entregado. El validador juzga a partir de ese resultado (lo cita por hash) y solo pide o ejecuta una reproducción focal si tiene una duda concreta. Así se resuelve la contradicción del punto 9.
- **Cambio de árbol tras una aceptación.** El orquestador lee `evidence`. Si el diff solo toca presentación (las rutas que declara el `ENVIRONMENT.md` del proyecto, p. ej. `*.css`) y el gate no las consume, conserva la aceptación funcional. Si toca lógica, tests, plantillas, dependencias, contrato o rutas sin clasificar, relanza al validador para lo afectado.
- **Visual.** Repasar solo los estados y tamaños de los hallazgos y los afectados por el diff. Ampliar cuando cambie algo compartido, como la navegación. Antes de entregar, el implementador hace capturas focales de todas las superficies que cambió. En el portal se limitó al formulario de error, y una captura de la navegación autenticada habría adelantado el hallazgo del botón al 200 % sin necesidad de la matriz.
- **Tamaño de la tarea.** El orquestador elige la profundidad: un ajuste pequeño puede ir de delta corto a implementador y un validador, sin prototipo ni ronda visual si no cambia nada visible. Una feature grande sigue el camino completo. La decisión se registra y el usuario la ve en la aprobación de la propuesta.
- **Reparaciones.** Tras tres rondas sobre el mismo hallazgo, preguntar al usuario. Es una pauta de la guía, no un bloqueo de la CLI. La auditoría recomienda *mantener por ahora* los límites de reparación y medir primero. Aquí el número no cambia y solo pasa a decidirlo el orquestador. Ver la decisión 6.
- **Recuperaciones.** Cada intento fallido de `verify-handoff` y cada adaptación del entorno tienen su `decide`. En el portal no quedó ninguno, y la normalización de `unittest` no se pudo reproducir en otra sesión. `brief` y `close --check` informan de los intentos fallidos sin decisión asociada.

Las skills de los roles se alinean con esto en el mismo cambio (implementer:33/99, validator:52/114, visual:73/89).

### 3.3 El tablero emite hechos y deja decidir al orquestador

Hay que seguir el patrón que ya usa `request_gate`: el tablero comprueba, y si algo falla devuelve una `Correction` o un evento al orquestador, en vez de decidir.

- `follow_base` y `needs_revalidation`: hacen la actualización mecánica y emiten `base_moved` con base vieja y nueva, ficheros propios y ajenos, intersección, conflictos y resultado de `gate --static`. Desaparecen `reapprove` y el cierre sin agentes.
- `reverify`: pasa a ser una herramienta que el orquestador invoca. `record_candidate` sigue siendo mecánico.
- `integrate`: si la base se movió, rechaza por CAS y emite `base_moved`.
- `run_stage`: un error de turno lanza un turno `retry` del orquestador con el error. Al usuario se le pregunta solo si el orquestador lo pide.
- `check_budget` y `start_environment`: informan al orquestador. El tope duro de presupuesto sigue cortando.
- `checkpoint`: mantiene el rechazo, pero lo devuelve como `Correction`.
- Revalidar cuando se mueve la base sigue la **misma regla de reutilización** del §3.2, también cuando la base cambia entradas compartidas (dependencias, configuración, `init.sh`). Sesión y tablero leen el mismo `evidence`.

### 3.4 Manifiesto

- `handoffs.functional_limit` y `visual_limit` salen del manifiesto y pasan a la guía.
- `nodes` y `edges` dejan de ser máquina de estados y quedan como **mapa** para pintar el tablero (ya es su uso real, FB:3126, 2604).
- `checks.design`/`implementation` se quedan como comprobaciones del tablero en las aprobaciones, que son invariantes de lo que el usuario ve.
- Contrato **11**, con su paso en `workflow-migrate`.

## 4. Plan por fases

Cada fase es un commit en `main`, con `scripts/test-workflow.py` y los tests del tablero en verde.

**Fase 0 — Defectos de herramienta (sin cambio de flujo).**
1. El parser reconoce `FAIL:`/`ERROR:` de unittest con el ID `mod.Clase.test`.
2. El lock del ledger pasa a `.git/` (como el run lock), sale del inventario de cierre y de `stage-plan`, y usa `msvcrt` en Windows.
3. La clave de caché del gate incluye la baseline pedida, y la clave de entorno incluye el hash del contenido de `BASH_ENV`, no solo su ruta.
4. Preflight corto: el intérprete, Bash, Git y la ruta del workflow, ejecutados de verdad desde el ejecutor real, no un `exit 0`.
5. Cada intento registra la causa del fallo (hoy solo guarda `ValueError`) y los tiempos de candidato, baseline, escenarios y volcado por separado, además de cuántas veces corrieron el candidato y la baseline.
6. La baseline solo se ejecuta cuando hay fallos identificados, y se conserva el exit del candidato. Un fallo sin identificar nunca pasa por la baseline. Un escenario obligatorio cuyo test falla también en la baseline se informa como bloqueante (`blocking_scenarios`), no como fallo conocido.
7. Cada ejecución guarda su lista de fallos conocidos, y el informe marca los tests que entran y salen entre ejecuciones del mismo árbol como posibles tests inestables. En el portal fueron 14 frente a 15, con la integración lineal del Board como diferencia.

**Fase 1 — Informes en vez de veredictos (CLI).** Todo el §3.1. Para no romper el tablero a medias, las salidas añaden campos, los comandos que juzgan aceptan `--report` (informe con exit 0) y su veredicto se mantiene por defecto hasta la fase 3. *Hecho en 0.27.0*:
  - `verify-handoff` reutiliza el gate del mismo árbol (`--fresh` para repetirlo) y guarda el sello del resultado;
  - `evidence`;
  - `--keep-dumps` y un inventario por fotograma con PNG, JSON y árbol;
  - `--report`;
  - `unexplained_failures` en `brief`.

  Quedan para la fase 2, porque cambian lo que los roles reciben:
  - la aceptación con huecos en `handoff submit`;
  - quitar `next` y `escalated`;
  - `status` sin matriz;
  - la baseline sin convertir en pase.

  El emparejamiento de escenarios `gate` por subcadena se mantiene: el ID del requisito va dentro del nombre del test.

**Fase 2 — Política en la guía y las skills.** Todo el §3.2. Los roles y el orquestador de sesión usan `--report`, `evidence` y `decide --kind reuse`. *Hecho en 0.28.0*:
  - `select`/`brief` devuelven `state` en vez de `next`;
  - sin `escalated` ni límites en el manifiesto;
  - `status` sin matriz de origen;
  - el comando `reuse` (el orquestador traslada una verificación a otro árbol o host con su motivo; nunca a otro contrato, plan, prototipo o volcado);
  - la guía con Profundidad, Reutilización de evidencias y Reparaciones;
  - las skills alineadas.

  Se mantienen deliberadamente:
  - las comprobaciones de completitud de `handoff submit` (son el formato del informe del rol);
  - la baseline como pase cuando explica todos los fallos, que es la decisión 3 de la propuesta del 12-09: un hecho comprobable, visible en la revisión final.

**Fase 3 — Tablero.** Todo el §3.3, y el tablero pasa a `--report`. Después, el informe es el comportamiento por defecto. *Hecho en feature-board 0.25.0* (en `develop` del tablero):
  - `base_moved` lleva hechos (`conflicts`, `brought`, `shared`, `static`) y el tablero ya no revalida ni cierra sin agentes;
  - un backend caído va primero al orquestador (evento `environment`);
  - un error de turno da al orquestador un turno `retry` antes de esperar a la persona, salvo cuota, ejecutor, conflicto, commits de un agente o una corrección fallida;
  - los rechazos del checkpoint que otro rol puede arreglar vuelven como `correction`.

  Se mantienen:
  - el corte del presupuesto (tope duro de coste);
  - `reapprove`, que aplica la aprobación que la persona ya dio.

  El tablero no necesita `--report`: ya no consume veredictos de la CLI para decidir, solo las comprobaciones de puerta.

**Fase 4 — Limpieza.**
- Quitar `--report` (ya por defecto), `next_step`, `SELECTION`, `ROLE_STATUS`, `checked_role` como veredicto, `escalated` y `verify_record` como juez.
- Contrato 11 y migración.

*Hecho en 0.29.0*, con lo que la limpieza dejó claro:
- Retirados `next_step`, `escalated` y los límites del manifiesto (fase 2), la revalidación propia del tablero y `verify-candidate`.
- `gate` reutiliza también en proyectos con servicios. Era otra regla general: ahora el resultado nombra los servicios y el validador decide si usa `--fresh`.
- **Se quedan como veredicto por defecto** `check-role`, `check-tests <id>`, `check-evidence`, `handoff verify` y `close`. Tras las fases 1-3 ya no deciden el camino: comprueban invariantes que fijó la persona (evidencia ligada al candidato que aprueba, informe completo del rol, contrato aprobado), y el tablero los usa en sus puertas. Volver el informe el comportamiento por defecto haría pasar esas puertas en falso. El orquestador los consulta con `--report`, y con `reuse` decide cuándo una evidencia sigue valiendo.
- `ROLE_STATUS` queda reducido a quién declara cada estado (invariante). `SELECTION` queda como el orden en que `select` lista las features: no elige rol.
- **Sin contrato 11.** Solo se retiraron campos opcionales que nadie lee: el tablero acepta el manifiesto igual y no hay nada que migrar en las features abiertas.

**Fase 5 — Ninguna imposición.** *Hecho en 0.30.0* (y en el tablero, en `develop`). Tras la fase 4 seguían bloqueando `check-role`, `check-tests <id>`, `check-evidence`, `handoff submit/verify`, `close`, `policy`, `revision`, `status`, `reuse` y `verify-handoff`. Ahora todos devuelven `problems` con exit 0:
- `handoff submit` registra siempre el handoff tal como lo da el rol y sella sus `problems`. Una fase intermedia del implementador ya no necesita verificación: pasa los tests focales de lo que tocó, y la suite completa corre una vez sobre el candidato final.
- `verify-handoff` devuelve `passed: false` con la causa y los pasos. La verificación visual ya no ejecuta el volcado: registra los que dejó el validador visual (el comando vive en `ENVIRONMENT.md`, no en `verification-plan.json`) y sus hallazgos medidos.
- Las aprobaciones se registran tal como se dieron, con la discrepancia en `problems`: `revision --confirm` con otro digest, `--amend` sin aprobación previa, `policy --approve` con otro token, `close` sin aprobación del candidato actual o con otra revisión, `handoff defer` sin aprobación, un cambio de modo de autonomía, `integration-stop` fuera del tablero y un cambio en `docs/specs/` fuera del cierre.
- `reuse` traslada también un cambio de contrato, plan, prototipo, escenarios o volcados, con un aviso.
- El tablero ya no se para al agotar el presupuesto: se lo dice al orquestador, que pregunta al usuario. Muestra los `problems` de `check-evidence` en la revisión final.
- `--report` se acepta sin efecto.

### Criterios de aceptación (sobre un caso equivalente al portal)

- Cada candidato funcional entregado tiene **una** ejecución de suite (del implementador) y **cero** del validador. Cada escenario conserva su prueba y su veredicto.
- Un polish que solo toca `portal.css` se cierra con **cero relanzamientos funcionales**: queda un `decide --kind reuse` con el diff, y la revisión final lo muestra.
- El repaso visual del polish regenera solo los fotogramas afectados. El cierre liga cada fotograma a su árbol.
- Si se toca un test o un fichero de lógica después de la aceptación, el orquestador relanza al validador. `evidence` lo hace evidente y la guía lo exige.
- La suite unittest del tablero en Windows da resultados sin adaptador. Un fallo nuevo sigue bloqueando.
- Un fallo sin identificar nunca pasa por la baseline, y un escenario obligatorio que también falla en la baseline sigue bloqueando.
- El registro muestra cuántas veces corrieron el candidato y la baseline, y cuánto tardó cada uno.
- El cierre no crea ni versiona ningún `.lock`. Dos escrituras concurrentes del ledger conservan ambas.
- `grep` en WF no encuentra `next_step`, `escalated`, `fresh=True` forzado ni `ROLE_STATUS`.

## 5. Riesgos

- **Más confianza en el agente.** Un orquestador descuidado puede reutilizar una evidencia que no debía. Lo mitigan:
  - la clasificación de rutas, que es un hecho de la CLI y no del agente;
  - el registro obligatorio con `decide`;
  - la revisión final, que muestra cada reutilización con su diff.
- **Coste de migración.** El tablero y la CLI cambian a la vez. `--report` permite hacerlo por fases sin romper features abiertas.
- **El sello no es una firma.** El hash detecta cambios y referencias obsoletas, pero se puede calcular, y no lleva identidad protegida. La garantía depende de que el ejecutor y el canal de registro sean de confianza. Es así también hoy, y esta propuesta no lo empeora.
- **Variabilidad entre ejecutores.** Codex, Claude Code y OpenCode pueden aplicar la guía de forma distinta. Hay que medir los intentos y las reutilizaciones por ejecutor (fase 0, punto 5).

## 6. Decisiones que necesito

1. **La frontera.** ¿Aceptas que los invariantes del §2 sigan bloqueando, o quieres que también se conviertan en informes? *Decidido (0.30.0): también son informes; solo fallan las entradas ilegibles.*
2. **Quién ejecuta las pruebas.** El implementador una vez y el validador juzga sobre su resultado (recomendado, como propone la auditoría). La alternativa es que el validador ejecute y el implementador no.
3. **Rutas de presentación.** ¿Se declaran por proyecto en `ENVIRONMENT.md` (recomendado), o el orquestador las juzga en cada caso sin lista?
4. **Profundidad por tamaño.** ¿El orquestador puede saltarse prototipo o ronda visual en tareas pequeñas sin preguntar (lo verías en la aprobación de la propuesta), o lo pregunta siempre?
5. **Orden.** Fase 0 primero y por separado (recomendado, beneficia ya), o todo junto.
6. **Límites de reparación.** Pasarlos a la guía con el mismo número (recomendado), o mantenerlos en la CLI mientras se mide, como sugiere la auditoría.

## 7. Fuera de alcance

- Hallazgos del propio caso del portal, que corresponden al repo del tablero:
  - el test GET/SSE ya se hizo determinista en el caso;
  - queda pendiente la reapertura manual con el mismo perfil;
  - queda omitido un test exclusivo de Linux.
- Bajar los presupuestos del manifiesto (40 lanzamientos, 720 min, 40 M tokens). La auditoría no ve que limitaran el caso, y reducirlos solo adelantaría la escalada.
- `build-brief`, `spec-baseline`, `harness-starter`, `test-prune` y `workflow-migrate` siguen fuera del camino normal. `harness-starter` solo cambia en lo que la fase 0 pide al preflight.
