# Modelos por rol en Workflow Board · 12 de diciembre de 2026

## Resultado

En la tarea de Codex observada, el orquestador usó Luna y los cinco roles delegados usaron Terra con esfuerzo medio. El modelo mostrado en la tarjeta corresponde al orquestador. El operador del chat se configura por separado y las 17 sesiones observadas de ese operador con Codex usaron Sol.

## Alcance y fuentes

- Tras sincronizar ambos repositorios, Project Workflow 0.32.0 (`440a3fa`) y Workflow Board 0.30.0 (`3325a74` más la actualización de specs `52861b3`). VM101 tenía desplegados `c8ff039` y `5ba0bc5`. El manifiesto local y el de la VM coinciden en perfiles y asignaciones. El proceso de tablero observado usaba Codex sin `--models`.
- Se cruzaron las sesiones de los eventos del orquestador de ambos proyectos con los registros de los ejecutores. Se localizaron las 49 sesiones raíz referenciadas en las métricas de 14 tareas con orquestador nativo. Dos sesiones de Codex pertenecen a una tarea y 47 de Claude a 13 tareas de distintas revisiones. Se excluyeron los flujos anteriores que lanzaban directamente cada rol. Las 21 sesiones del operador se analizaron aparte.
- En Codex se filtraron los registros de consumo por el identificador del propio hilo y se cruzó el turno con su esfuerzo. El contexto heredado puede contener el modelo del padre. En Claude se cruzaron los metadatos de subagente con el modelo y esfuerzo de las respuestas, excluyendo mensajes sintéticos. Se cuentan archivos de sesión por rol, no tareas independientes ni rondas de reparación. No se incluyen conversaciones ni identificadores personales.
- Se generaron las definiciones de los cinco subagentes para los tres ejecutores sin iniciar tareas. Pasaron las pruebas del Board `test_TECH_executors_receive_the_model_and_effort` y `test_EJE_001_a_real_turn_runs_the_orchestrator_with_its_roles_and_resumes_its_session`.

## Configuración y ejecución observada

| Rol | Perfil | Codex · modelo y esfuerzo | Sesiones Codex | Claude Code · modelo y esfuerzo | Sesiones Claude |
|---|---|---|---:|---|---:|
| Orquestador | light | gpt-6-luna · medium | 2 | claude-haiku-5-5 · medium | 47 |
| Planificador de delta y plan | standard | gpt-6.1-terra · medium | 1 | claude-sonnet-5-5 · medium | 38 |
| Prototipista | visual | gpt-6.1-terra · medium | 1 | claude-sonnet-5-5 · high | 19 |
| Implementador, incluidas reparaciones | standard | gpt-6.1-terra · medium | 1 | claude-sonnet-5-5 · medium | 49 |
| Validador funcional | standard | gpt-6.1-terra · medium | 1 | claude-sonnet-5-5 · medium | 32 |
| Validador visual | visual | gpt-6.1-terra · medium | 2 | claude-sonnet-5-5 · high | 31 |

Los alias de Claude del manifiesto son `haiku` y `sonnet`. Las versiones concretas de la tabla son las que respondieron en la muestra. **OpenCode** no tiene entradas en estos perfiles. El Board deja la elección a su configuración y no hay evidencia de ejecución de OpenCode en esta muestra. Fuera del Board, feature-flow utiliza los subagentes del entorno y permite recurrir a un agente general. Esta tabla no se extiende a esas sesiones.

**Operador.** El chat del tablero, incluida la ruta que tramita propuestas, llama a `execute` sin pasar un perfil. En el historial del operador, 17 sesiones de Codex usaron `gpt-6.2-sol` sin esfuerzo explícito registrado. En Claude hubo tres sesiones de `claude-opus-5-5` y una de `claude-sonnet-5-5`, todas con esfuerzo medio. No se verificó una sesión específica de la nueva conversación de propuestas. El modelo predeterminado del ejecutor puede cambiar.

## Hallazgos

1. **La tarjeta puede inducir a error.** `Board.turn` asigna `model_view` una vez por turno a partir del orquestador. `Board.refresh_log` cambia el avatar según el rol, pero no actualiza ese campo. La métrica de fin de turno también identifica al orquestador. En la VM, leer solo esas métricas atribuiría a Luna o Haiku trabajo que realizaron Terra o Sonnet.
2. **No hay selección específica para el plan.** La [guía de feature-flow](../plugins/project-workflow/skills/feature-flow/SKILL.md) pide un modelo más potente para el plan cuando hay perfiles. El [manifiesto](../plugins/project-workflow/skills/feature-flow/assets/workflow.json) ofrece una sola definición de `planner`, siempre `standard`. El Board no distingue la elaboración del delta de la del plan al elegir modelo.
3. **Tres perfiles no tienen roles asignados.** `strong` define Sol u Opus con esfuerzo medio. `repair` coincide con `standard`. `visual-light` indica Terra bajo o Sonnet medio. Ninguno se selecciona automáticamente ante una reparación, una revisión parcial o un cambio de riesgo. Modificar solo esos perfiles no altera los roles actuales.
4. **El alcance de los cambios de configuración es amplio.** Cambiar `standard` afecta a planificador, implementador y validador funcional. Cambiar `visual` afecta a prototipista y validador visual. Los seis roles declaran perfil explícito, de modo que cambiar solo el predeterminado no los mueve. En una reanudación, el orquestador conserva el nombre del perfil guardado y resuelve su modelo con la configuración cargada. El operador sigue otro camino.
5. **Mismo modelo no significa misma sesión.** Los validadores tienen hilos distintos al del implementador. La muestra no permite concluir que usar la misma familia provoque devoluciones, ni que otro modelo las reduzca.

Fuentes de implementación en Workflow Board, en `plugins/feature-board/skills/feature-board/scripts/feature-board.py`: `Manifest.model`, `Manifest.override_models`, `agent_definitions`, `Board.turn`, `Board.refresh_log`, `Board.snapshot` y `Bot.turn`. En `assets/board.html`, `chip` presenta el modelo de la tarjeta y la actividad del rol.

## Consumo de la tarea de propuestas del tablero

Se analizaron los registros de consumo de `proponer-features-desde-tablero` en Codex 0.174.0. Las cifras excluyen la entrada servida desde caché. Los registros de consumo no equivalen a llamadas de herramienta, validaciones ni reparaciones.

| Rol | Registros | Entrada sin caché | Salida |
|---|---:|---:|---:|
| Orquestador | 125 | 172.980 | 32.767 |
| Planificador | 16 | 72.576 | 8.059 |
| Prototipista | 6 | 30.366 | 5.969 |
| Implementador | 367 | 370.073 | 74.386 |
| Validador funcional | 108 | 385.073 | 13.379 |
| Validador visual | 108 | 289.469 | 16.594 |
| Total | 730 | 1.320.537 | 151.154 |

El implementador produjo el 49,2 % de la salida. Los dos validadores consumieron juntos 674.542 tokens de entrada sin caché. La tarea tuvo una devolución funcional y cuatro visuales. Es una sola tarea anterior al despliegue de la medición visual previa. Estas cifras no representan precios ni permiten comparar la eficacia de Codex y Claude.

## Orden recomendado

1. Mostrar por separado el perfil configurado del rol activo y el modelo observado cuando haya evidencia del ejecutor. Registrar por lanzamiento rol, fase, modelo, esfuerzo, reanudación y categoría de reparación. Mantener el operador separado.
2. Establecer una línea base después de desplegar las mejoras ya publicadas de verificación y geometría. Medir aceptación inicial por categoría, rondas después de una entrega, tiempo activo, tokens sin caché y regresiones. Separar ajustes, rediseños y cambios de contrato.
3. Si persiste la recurrencia, ensayar un perfil específico del implementador en reparaciones repetidas. Mantener constantes el resto de roles y comparar tareas similares. Probar por separado la selección de `strong` para planes complejos y resolver la discrepancia con la guía.
4. Hacer explícita la elección del operador si se quiere controlar su consumo. No hay datos suficientes para recomendar una sustitución global de modelo.

Esta auditoría no cambia perfiles ni despliegues.
