# Auditoría de Project Workflow y Workflow Board · 12 de diciembre de 2026

## Decisión recomendada

Priorizar la evidencia de ejecución y la geometría antes de entregar. Mantener el juicio independiente de ambos validadores. Medir por separado envíos, rondas de trabajo y defectos. Hay errores reales de implementación, pruebas que no demuestran el criterio y devoluciones repetidas sin trabajo intermedio.

## Alcance y método

Tras fetch y pull --ff-only, skills c8ff039 (0.31.0), Board 3f659c4, estándares 3c8e6e3 y Bebuna 3d01103. Lectura por el alias SSH workflow-board, hostname workflow-board. Los DEPLOYED_COMMIT indican c8ff039 y 5ba0bc5. La diferencia del Board local afecta al índice, la propuesta y la versión declarada del flujo. El código ejecutable del Board coincide. Las tareas históricas abarcan versiones distintas. No se puede atribuir su tasa a 0.31.0 ni comparar modelos o periodos sin controlar tamaño, riesgo y modo de autonomía.

Se seleccionaron los estados de tarea de ambos proyectos en checkout/.git/project-workflow-board con stage=done. Para cada ID se tomó repair_counts del handoff-ledger.json de docs/features, también en archive, y en su ausencia se contaron revise y polish de repair_log. No sumar ambas fuentes ni incluir copias en worktrees. Se contrastaron los hallazgos, las secuencias de entregas y el código. Se excluyeron los archivos históricos sin estado local del Board y se analizó aparte la tarea abierta. No se reconstruyeron conversaciones privadas ni se relanzaron tareas de producción.

| Grupo | Cerradas | Con devolución | Funcionales | Visuales | Con dos o más envíos de vuelta |
|---|---:|---:|---:|---:|---:|
| Bebuna, prefijo rediseno- | 14 | 14 | 30 | 15 | 12 |
| Resto de Bebuna y Board | 13 | 5 | 2 | 3 | 0 |
| Total | 27 | 19 | 32 | 18 | 12 |

En 10 tareas se repite la categoría funcional y en 5 la visual. Hay solapamiento. Ocho tareas no registran devoluciones. El denominador visual incluye tareas sin revisión visual, por lo que 18/27 no mide la probabilidad de suspenderla. El prefijo identifica un conjunto histórico de cambios amplios, sin demostrar causalidad.

**50 envíos registrados, 48 tras agrupar dos duplicados observables.** En privacidad y restauración aparecen dos revise consecutivos por tarea con idéntico contenido de findings, distinto candidato y sin implemented intermedio. No hay evidencia de dos reparaciones en cada par. En registros antiguos puede haber más duplicados. Tampoco todos los retornos son de la entrega inicial. Cuenta y ajustes incluye una revisión tras actualizar la base y bloqueo prenatal registra cuatro aceptaciones antes de la devolución.

## Hallazgos y acciones por prioridad

### 1. Una prueba declarada puede contar como ejecutada

En feature-flow/scripts/workflow.py, verification_plan, plan_problems y run_verification (líneas 3093–3141 y 3486 y siguientes) comprueban que los nombres de mode=gate existen y que no figuran entre los fallos conocidos. El éxito del comando general se transmite al escenario. Un ID, clase o fichero puede corresponder a pruebas omitidas o a una selección parcial. check-tests acredita nombres y asociación con requisitos, sin comprobar las aserciones.

Reproducción ejecutada desde project-workflow-skills, en el repositorio temporal de WorkflowTest. El init.sh del fixture devuelve 0 sin ejecutar la prueba. El resultado fue EX-001-run=0 y EX-001-gate=0 aunque la prueba declarada siempre falla si se ejecuta. Demuestra la posibilidad actual, sin afirmar que este mecanismo causara los fallos históricos.

```sh
python3 -B - <<'PY'
import runpy,json
t=runpy.run_path('scripts/test-workflow.py')['WorkflowTest']()
t.setUp()
try:
 t.handoff_ready()
 p=t.root/'tests/test_run.py'
 p.parent.mkdir()
 p.write_text('def test_EX_001_runs():\n    assert False\n')
 f=t.folder/'verification-plan.json'
 d=json.loads(f.read_text())
 r=dict(d['scenarios'][0],id='EX-001-gate',mode='gate',tests=['EX-001'])
 del r['command']
 d['scenarios'].append(r)
 f.write_text(json.dumps(d))
 print(t.run_cli('verify-handoff','example','--actor','implementer')['results'])
finally:
 t.doCleanups()
PY
```

**Corrección propuesta.** Hacer que el adaptador de cada suite publique casos ejecutados, omitidos y fallidos por entorno junto al resultado reutilizable. Para escenarios de riesgo, resolver el selector contra casos aprobados del mismo candidato y entorno. Si falta esa prueba de ejecución, identificar el escenario como pendiente y ejecutar solo el caso necesario o explicar la limitación. No duplicar la suite. Probar selección vacía, skip, filtro por motor, fallo conocido y reutilización válida. El ejemplo anterior debe quedar pendiente o fallar.

### 2. El implementador puede reparar el síntoma sin demostrar el recorrido

- Comidas llegó históricamente con TS6133 y TS18048 y seis fallos en dos motores. Un doble interceptaba la navegación y otro dejaba pasar el reintento automático. Separar errores de producto, de compilación y de preparación de datos. La versión actual ya exige verify-handoff al final y pruebas focalizadas por fase (feature-implementer/SKILL.md, pasos de implementación y verificación). Comprobar su resultado antes de derivar al validador.
- Familia acumuló cinco revise. Varias rondas se concentran en recibos y reconciliación live. Exigir una reproducción que controle orden de respuestas y estado persistido tras recuperación. Una segunda aparición debe aportar una hipótesis distinta y evidencia que la discrimine. Repetir hasta que pase oculta la inestabilidad.
- Copias recibió dos veces COP-VAL-01. Añadir una fecha al fixture no garantiza que la interfaz la procese y presente. Privacidad dejó combinaciones de permisos sin prueba y restauración dejó el recibo 404. Pedir por riesgo la entrada usada, el dato que diferencia los casos y la aserción observable. Verificar que cambiar el dato rompe la comprobación cuando corresponda.
- Estadísticas falló con el periodo efectivo de la API. Catálogo tuvo una devolución funcional después de la visual. Incluir un ejemplo real del contrato y recorrer la transición afectada cuando se toca navegación, estado o datos, aunque se esté corrigiendo presentación.

La regla de no releer tras editar (feature-implementer/SKILL.md, línea 48) dificulta revisar el resultado conjunto de varias ediciones. Permitir revisar el diff consolidado y los consumidores afectados si cambia una interfaz o se repite el defecto. Mantener el contexto acotado y la división por fases.

### 3. La primera medición visual llega tarde

Caso directo en 0.31.0, proponer-features-desde-tablero, fuera de las 27 cerradas. Cinco candidatos visuales distintos, cuatro polish y un accept. El funcional devolvió una vez por pérdida de la sesión del operador y falta de pruebas de continuación y registro ante error. Tras la reparación hubo cinco accept funcionales. El registro visual acabó con los hallazgos cerrados. Eso no equivale al cierre de la tarea.

| Ronda visual | Evidencia del ledger | Comprobación que conviene adelantar |
|---|---|---|
| 1 | Orden incorrecto, panel de 1240 px en ventana de 960 px, solapamiento y panel cerrado presente | Orden, límites y exclusión de elementos ocultos |
| 2 | Solapamientos en decisión con texto ampliado | Alturas y flujo del panel con contenido largo |
| 3 | Truncamiento en decisión y confirmación con texto ampliado | Volver a medir truncamiento junto al solapamiento |
| 4 | Solapamiento en confirmación con texto ampliado | Todos los estados del contenedor compartido |

El implementador trabaja con un esquema textual. El validador visual escribe screens.json y posee los dumps y capturas (ENVIRONMENT.md del Board y feature-visual-validator/SKILL.md). La revisión inicial ya exige exhaustividad. Los defectos posteriores pueden ser nuevos o quedar expuestos al corregir otro. No hay base para acusar al validador de omitirlos.

**Cambio propuesto.** Preparar los estados y tamaños al planificar. Automatizar la medición sin entregar capturas al implementador. Devolver una lista compacta con estado, tamaño, data-id, medida y límite. Cuando se toque un contenedor, comprobar todos sus estados frente a desbordamiento, truncamiento, orden y solapamiento en la misma pasada. Reutilizar el dump idéntico en la revisión independiente de legibilidad y fidelidad. Si falta el navegador, declarar la medición pendiente. No penalizar tareas sin interfaz.

### 4. Board y flujo cuentan cosas distintas

El Board expone repair_log de su estado (feature-board.py:2512) y board.html:1007,1069 construye la pestaña con esa lista. El flujo mantiene su propio ledger. La fuente antigua suma 43 y la combinación da 50. Las diferencias de una devolución afectan a cerrar-sesion-rojo, privacidad, correcciones UI, bloqueo prenatal, restauración, notificaciones y recorte. En la tarea abierta el estado consultado tenía repair_counts vacío y el ledger acumulaba cinco. Un panel vacío puede inducir a error.

- Publicar una proyección del ledger al guardar una entrega y al cerrar, conservando el histórico cuando desaparezca el worktree. Usar repair_log solo como alternativa. Evitar leer repositorios por tarjeta en cada refresco.
- En handoff_submit (workflow.py:1354–1375) cada revise/polish incrementa el contador incluso si incluye problems. Conservar todos los eventos, distinguir envío inválido, reenvío, reparación efectiva y regresión tras actualizar base. Agrupar por última entrega del implementador, categoría e IDs con evidencia normalizada. Un cambio de hash por sí solo no demuestra trabajo de reparación.
- El orquestador ya prevé consulta tras tres rondas por categoría o la recurrencia de un hallazgo (orchestrator.md:55). Mostrar la decisión que autorizó continuar. Cuatro polish con IDs distintos justifican revisar el seguimiento por componente y tamaño. El conteo solo no demuestra que faltara autorización.
- Separar en la cronología reintentos por cuota, interrupciones, integración, cambios de base y revisiones. En correcciones UI se registró cuota durante cierre. No asignar ese tiempo al implementador. Conservar el control de Git del Board, la serialización de integración y la revisión de cambios compartidos.

## Revisión transversal de las doce skills

Las propuestas siguientes señalan dónde introducir cada mejora. Las de preparación y mantenimiento son preventivas. Los datos no permiten atribuir a esas skills las devoluciones observadas.

| Skill | Riesgo o coste | Intervención verificable |
|---|---|---|
| build-brief | Ambigüedad sobre dispositivos y perfiles soportados | Recoger la matriz mínima del producto una vez y referenciarla desde los deltas |
| harness-starter | Confundir éxito de init.sh con cobertura completa | Generar un ejemplo de informe de casos ejecutados y comprobar que detecta un filtro vacío |
| spec-baseline | Perder invariantes existentes al resumir requisitos | Vincular permisos, recuperación y navegación con pruebas de referencia que se puedan localizar |
| feature-propose | Rediseños con varios recorridos independientes | Separar por resultado entregable cuando cambien contratos independientes. Mantener juntos los estados de un mismo flujo |
| feature-delta | Un mismo escenario agrupa entradas distintas | Separar inicio, continuación y registro cuando su recuperación difiera. Validar que el plan permite distinguir cada fallo |
| feature-prototyper | Los tamaños no dibujados quedan a criterio de implementación | Expresar reglas de ajuste para texto largo y controles fijos en las notas ya trasladadas al implementador |
| feature-flow | El contador mezcla reenvíos y reparaciones | Conservar el ledger y derivar rondas por entrega. Registrar motivo de revalidación y decisión al superar el umbral |
| feature-implementer | El resumen por fase pierde interacciones | Antes de entregar, cruzar riesgos con pruebas realmente ejecutadas y revisar los estados vecinos de cada reparación |
| feature-validator | Hallazgos sucesivos sobre cobertura incompleta | Revisar toda la matriz disponible en la primera pasada, agrupando por causa. Distinguir defecto observado de escenario sin demostrar |
| feature-visual-validator | Revisión parcial de estados con CSS compartido | Expandir el conjunto afectado por componente y tamaño. Mantener comparación visual independiente |
| test-prune | Un requisito puede conservar su ID y perder una variante | Comparar escenarios y entornos antes y después de la poda, respetando la aprobación existente |
| workflow-migrate | Historial partido entre dos formatos | Incorporar una prueba de migración con contadores parciales, duplicados y un worktree ya eliminado |

## Plan de comprobación

1. Corregir la proyección de métricas y probar con los 27 estados. El total bruto debe conservar los 50 eventos. Mostrar además las dos repeticiones detectadas y distinguir los casos sin datos.
2. Introducir el informe de casos en modo informativo. Ejecutar el ejemplo de falso positivo y un control con una prueba real aprobada. Exigir evidencia específica solo en riesgos afectados. Mantener la caché por árbol y entorno.
3. Probar la medición temprana con los estados de propuesta, decisión y confirmación y un caso sin interfaz. Registrar qué defectos se resuelven antes de la entrega y el coste extra de capturas.
4. Comparar las siguientes tareas por versión, proyecto, superficie, número de estados y modo visual. Medir aceptación inicial por categoría elegible, vueltas por entrega, tiempo activo hasta aceptación, minutos de suite duplicados y regresiones tras cierre. Revisar también el tiempo del implementador para detectar si solo se desplazó el coste. No premiar menos hallazgos a costa de omitir pruebas.

## Anexo de tareas cerradas

Solo cerrar-sesion-rojo pertenece al proyecto del Board. El resto corresponde a Bebuna. Las cifras son envíos registrados antes de agrupar.

| Tarea | revise | polish |
|---|---:|---:|
| rediseno-familia | 5 | 1 |
| rediseno-actividades | 3 | 3 |
| rediseno-comidas | 2 | 2 |
| rediseno-catalogo-alimentos | 2 | 2 |
| rediseno-medicacion | 2 | 2 |
| rediseno-tipos-actividades | 3 | 1 |
| rediseno-restauracion | 3 | 0 |
| rediseno-estadisticas | 1 | 2 |
| rediseno-cuenta-ajustes | 2 | 1 |
| rediseno-privacidad | 2 | 0 |
| rediseno-recordatorios | 1 | 1 |
| rediseno-copias | 2 | 0 |
| cerrar-sesion-rojo | 0 | 1 |
| correcciones-ui-rapidas | 1 | 0 |
| bloqueo-prenatal-hoy | 1 | 0 |
| notificaciones-pwa | 0 | 1 |
| recorte-fotos | 0 | 1 |
| rediseno-perfil-bebe | 1 | 0 |
| rediseno-exportaciones | 1 | 0 |
| verificacion-sin-sesion-carrera | 0 | 0 |
| invitaciones-compartir | 0 | 0 |
| auditoria-enlaces | 0 | 0 |
| correos-html | 0 | 0 |
| botones-unificados | 0 | 0 |
| zona-horaria-dispositivo | 0 | 0 |
| conexion-drive | 0 | 0 |
| aviso-anadir-inicio | 0 | 0 |

## Verificación local y límites

Se comprobó el manifiesto, los catálogos y las referencias de las doce skills con node scripts/validate.mjs. El Board ejecutó bash init.sh con 120 pruebas de flujo y 13 de servidor, una omitida en cada suite, sin fallos. El sandbox impedía abrir sockets de prueba y se repitieron las suites con permisos para procesos y puertos locales.

En las 61 pruebas de scripts/test-workflow.py hubo una omisión y un timeout en test_signals_cancel_and_kill_leaves_interrupted al lanzar la suite en segundo plano. La repetición aislada en primer plano pasó en 0,29 s. Conviene ejecutar la suite en primer plano en CI. No se ha demostrado una avería de cancelación en producción.

La revisión abarca contratos, código de verificación, persistencia, orquestación, representación de reparaciones y suites del servidor y tablero. No incluye una prueba manual de cada interacción del portal, una auditoría de seguridad de infraestructura ni una repetición de cada candidato histórico. No se han cambiado servicios, tareas ni reglas de validación.
