# Project Workflow Skills

**Project Workflow 1.3.0** reúne doce skills para Codex, Claude Code y OpenCode para descubrir un producto, preparar el repositorio y entregar features verificadas. Cada feature se especifica como un delta sobre las specs funcionales. Las specs se actualizan al cerrar la feature, cuando el comportamiento ya se ha implementado y validado. Consulta la versión del plugin en [el manifiesto](plugins/project-workflow/plugin.json).

El tablero web opcional [Workflow Board](https://github.com/mjestevez/project-workflow-board) se instala desde su propio marketplace. En modo servidor, el operador te guía para completar el brief, preparar el repositorio o migrarlo antes de abrir el tablero.

Para coordinar funcionalidades que comparten un recorrido, pide a `feature-propose` una **iniciativa**. Por ejemplo, «Planifica crecimiento, actividad, medicación, salud y comida como una iniciativa de Registrar. Acordemos un selector común y comprobemos las cinco opciones juntas». El [índice](plugins/project-workflow/skills/feature-propose/references/feature-templates.md#related-features) conserva el acuerdo. `check-index` muestra los archivos compartidos y propone tandas de ejecución. La última funcionalidad comprueba el recorrido completo una vez integradas las demás.

Desde 1.1.0, `workflow-migrate` solo registra la versión 1.3.0. Los prototipos, volcados y aprobaciones existentes siguen siendo válidos.

En 1.1.3, `close --finish` comprueba la entrada cerrada en Git y permite conservar borradores locales de otras features y capturas sin seguimiento. Las especificaciones y el archivo de la feature deben seguir coincidiendo con el cierre aprobado.

`metrics <id>` separa los fallos de entorno, los de comprobación y los de origen desconocido. También reconoce los diagnósticos de puerto ocupado en registros anteriores sin reescribirlos. Mide cuántas veces un rol vuelve a superar la misma verificación, cuánto tarda y cuántas repeticiones se solicitaron con `--fresh`. Una repetición puede ser deliberada. Los registros anteriores sin firma quedan fuera de ese cálculo.

Al actualizar desde 1.0.0, ejecuta `workflow-migrate` en cada proyecto. La [migración a 1.1.0](plugins/project-workflow/skills/workflow-migrate/references/migrations.md#110) revisa los requisitos de las features abiertas y estima el ahorro de normalizar el histórico. Si hay capturas o prototipos que retirar, se pide una sola confirmación para todo el histórico antes de aplicar cambios.

## Instalación personal en Codex

Con el contenido publicado en GitHub:

```powershell
codex plugin marketplace add mjestevez/project-workflow-skills
codex plugin add project-workflow@mjestevez-workflows
```

Estos comandos registran el marketplace e instalan el plugin en la configuración del usuario. Comprueba el resultado con `codex plugin list` y abre un chat nuevo; si la aplicación no actualiza el catálogo, reiníciala. Los proyectos pueden tener ajustes propios que deshabiliten el plugin.

## Instalación en Claude Code

### Desde el marketplace

```bash
claude plugin marketplace add mjestevez/project-workflow-skills
claude plugin install project-workflow@mjestevez-workflows
```

Comprueba la instalación con `claude plugin list`. En una sesión de Claude Code, ejecuta `/reload-plugins` o abre una nueva y usa, por ejemplo, `/project-workflow:build-brief` o `/project-workflow:feature-flow exportar-informes`. [Documentación de marketplaces de Claude Code](https://code.claude.com/docs/en/plugin-marketplaces)

El workflow requiere Python 3.9+ para ejecutar la CLI y una sesión con subagentes para completar el flujo con `feature-flow`.

## Instalación en OpenCode 2

Clona el repositorio con tus credenciales de GitHub, o reutiliza un clon existente.

```bash
git clone git@github.com:mjestevez/project-workflow-skills.git
```

Añade las rutas absolutas de las carpetas `skills/` a tu configuración global `~/.config/opencode/opencode.json(c)` o al `opencode.json(c)` del proyecto. Sustituye la ruta de ejemplo por la de tu clon.

```json
{
  "$schema": "https://opencode.ai/config.json",
  "skills": [
    "/ruta/project-workflow-skills/plugins/project-workflow/skills"
  ]
}
```

En Windows puedes usar rutas como `C:/repos/project-workflow-skills/plugins/project-workflow/skills`. Ejecuta `opencode api skill.list` para comprobar el descubrimiento y prueba `@build-brief` en una sesión. Actualiza el clon con `git pull --ff-only`.

Si dispones de un servidor HTTPS accesible desde OpenCode, puedes servir cada carpeta `skills/` completa y usar su URL en el mismo campo. Los catálogos incluyen un `index.json` y mantienen juntos los scripts, las referencias y las skills que comparten rutas relativas. El acceso anónimo al contenido de este repositorio en GitHub no está disponible. [Documentación de skills de OpenCode](https://opencode.ai/docs/skills/)

Para ejecutar `feature-flow` necesitas subagentes habilitados.

## Por dónde empezar

- **Tengo una idea de producto.** «Usa `build-brief` para definir este proyecto». Con el descubrimiento acordado, pide `harness-starter` para preparar el repositorio.
- **Tengo código y quiero adoptar el flujo.** «Usa `harness-starter` sobre este repositorio». Coordina `spec-baseline` para documentar el comportamiento existente a partir del código.
- **Quiero añadir una feature.** «Usa `feature-propose` para registrar la exportación de informes». Una vez registrada, pide `feature-flow` para completarla o llama a cada rol por separado.
- **Ya hay una feature en marcha.** «Usa `feature-flow` para reanudar `exportar-informes`». El orquestador consulta el índice y el progreso guardado para decidir qué paso sigue.

## Qué hace cada skill

| Skill | Cuándo usarla y qué deja |
| --- | --- |
| [`build-brief`](plugins/project-workflow/skills/build-brief/SKILL.md) | Entrevista para acordar usuarios, dominio, alcance y MVP. Deja un brief y los documentos de descubrimiento que hagan falta. |
| [`harness-starter`](plugins/project-workflow/skills/harness-starter/SKILL.md) | Prepara `AGENTS.md`, el enlace `CLAUDE.md`, `init.sh` y el índice de features. Coordina las specs iniciales y, para un proyecto nuevo, el backlog del MVP. |
| [`spec-baseline`](plugins/project-workflow/skills/spec-baseline/SKILL.md) | Crea o completa las specs por área. Parte del descubrimiento cuando el producto aún se está preparando y usa el código como evidencia cuando ya existe una implementación. |
| [`feature-propose`](plugins/project-workflow/skills/feature-propose/SKILL.md) | Revisa impacto, duplicados y dependencias. Decide con el usuario si la feature tiene cambios visibles (`visual`). Tras confirmar la propuesta, registra una o más features como `draft`. También puede dividir una feature y actualizar las dependencias acordadas. |
| [`feature-delta`](plugins/project-workflow/skills/feature-delta/SKILL.md) | Define qué requisitos se añaden, cambian o eliminan, escribe el resumen para el cliente y el plan y deja la feature en `specified`. Presenta todo junto (con el prototipo si lo hay) para confirmar la revisión del delta. |
| [`feature-prototyper`](plugins/project-workflow/skills/feature-prototyper/SKILL.md) | En una feature visual, prepara el prototipo a partir del alcance acordado, el inventario y el código existente. Sus notas distinguen los componentes reutilizados de las propuestas nuevas. |
| [`feature-implementer`](plugins/project-workflow/skills/feature-implementer/SKILL.md) | Pasa la feature a `in_progress`, implementa el plan y registra comprobaciones y desviaciones. Cuando termina su verificación, la deja en `implemented`. |
| [`feature-validator`](plugins/project-workflow/skills/feature-validator/SKILL.md) | Revisa de forma independiente los cambios, las regresiones y la evidencia frente al delta y las specs. Devuelve `accept`, `revise` con reparaciones concretas o `block` con el motivo. |
| [`feature-visual-validator`](plugins/project-workflow/skills/feature-visual-validator/SKILL.md) | En una feature visual, tras el `accept` del validador, vuelca el árbol de elementos de las pantallas reales, lo compara con los `data-id` del prototipo, mide solapes, recortes y cobertura, y compara una muestra con el diseño aprobado para comprobar fidelidad y contraste. Devuelve `accept`, `polish` con los arreglos o `block`. |
| [`workflow-migrate`](plugins/project-workflow/skills/workflow-migrate/SKILL.md) | Tras actualizar las skills, adapta el proyecto y las features en curso (también las del tablero, en su worktree) al diseño nuevo, siguiendo las notas de cada versión. Aplica sola lo mecánico, pregunta solo lo que cambia el contrato y registra la versión en `.project-workflow.json`. |
| [`test-prune`](plugins/project-workflow/skills/test-prune/SKILL.md) | Agrupa los tests por el ID de requisito que nombran y, área por área, propone borrar o fusionar los que repiten un caso que otro test ya prueba (la misma regla en varias capas, o datos distintos con la misma comprobación). Solo aplica lo que apruebas y deja un commit por área. |
| [`feature-flow`](plugins/project-workflow/skills/feature-flow/SKILL.md) | Lleva las features por planificación, implementación y validación independiente, y las cierra. Si tienes instalado Feature Board, te pregunta si quieres usar el tablero web (modo interactivo) o seguir en la sesión (modo CLI). |

## Fidelidad visual

Cada prototipo nuevo declara en [`prototype/visual.json`](plugins/project-workflow/skills/feature-flow/references/visual-review.md#approval-modes-and-project-references) el alcance de la aprobación.

| Modalidad | Qué se aprueba |
| --- | --- |
| Diseño del proyecto (`project`) | Recorrido y acabado basados en pantallas reales del proyecto. Es la opción preferente en aplicaciones existentes. |
| Prototipo visual (`visual`) | Recorrido y apariencia del diseño presentado. |
| Esquema (`wireframe`) | Estructura, navegación y textos. El acabado se guía por los componentes del proyecto. |

En modo proyecto se asigna a cada estado una referencia real con datos sintéticos. El cambio del HTML, la modalidad o las referencias invalida la aprobación de diseño. El plan conserva los criterios y las adaptaciones permitidas después de archivar. Los prototipos anteriores siguen siendo válidos.

La revisión independiente mide todos los estados y usa hasta ocho imágenes por ronda. Compara la implementación con el prototipo y las referencias. Si hay varias pantallas, documenta al menos dos y comprueba la coherencia de los controles, las acciones y los errores entre ellas. El informe separa mediciones, observaciones y límites de la muestra. Workflow Board 1.3.0 presenta el prototipo y las capturas en pestañas independientes y permite enlazar una aplicación de prueba por commit.

Para rasgos medibles, el [volcado de pantalla](plugins/project-workflow/skills/feature-flow/references/visual-review.md#screen-dumps) puede comprobar atributos opcionales como `data-fidelity="accent:feeding"`. La regresión de Bebuna usa datos sintéticos. Se ejecuta con `python3 scripts/test-workflow.py WorkflowTest.test_bebuna_reminder_fidelity`.

Para probar los estilos renderizados, ejecuta `node scripts/test-bebuna.mjs <directorio-con-playwright>` con Chromium instalado. La prueba crea una pantalla temporal y compara las comprobaciones estructurales con las de fidelidad al retirar fondos, intercambiar colores, separar tarjetas y estrechar la acción principal. Repite cada caso con texto al 200 % y en modo nocturno. No necesita acceso a Bebuna.

## Inventario visual

En proyectos con interfaz, `DESIGN.md` indica dónde consultar los componentes, estilos, iconos y ejemplos reales. Si ya hay un catálogo, enlázalo con su ruta o comando de previsualización. La [guía del inventario](plugins/project-workflow/skills/feature-flow/references/visual-inventory.md) incluye un formato mínimo para proyectos que aún no tienen uno.

`build-brief` recoge los requisitos y las referencias visuales existentes. En proyectos con interfaz, `harness-starter` crea o actualiza `DESIGN.md` y el inventario visual. Para adoptar el inventario en proyectos con un harness anterior, utiliza `workflow-migrate`. La migración conserva el catálogo existente y no modifica la aplicación.

El plan y el prototipo, cuando lo hay, indican qué componentes reutilizar, ampliar o crear. Quien implementa mantiene el inventario y los ejemplos junto al código. La validación visual comprueba los estados afectados en la aplicación. Las tareas sin interfaz no necesitan inventario.

## Ciclo de una feature

`feature-propose` registra la idea como `draft`. Cuando sus dependencias están en `done`, `feature-flow` coordina el trabajo. Este es el recorrido de un cambio de comportamiento en el modo **Con aprobaciones**.

```mermaid
%%{init: {"flowchart": {"rankSpacing": 32, "nodeSpacing": 28, "padding": 10}}}%%
flowchart TD
    inicio(["Propuesta · draft"]) --> delta["Delta y criterios de aceptación"]
    delta -->|Con prototipo| proto["Prototipo"]
    proto --> plan["Plan · specified"]
    delta -->|Sin prototipo| plan
    plan --> propuesta{{"¿Apruebas la propuesta?"}}
    propuesta -.->|Pedir cambios| delta
    propuesta -->|Sí| impl["Implementar · in_progress"]
    impl --> pruebas["Verificar · implemented"]
    pruebas --> funcional["Validación funcional"]
    funcional -.->|Corregir| impl
    funcional -->|Cambia la interfaz| visual["Validación visual"]
    funcional -->|Sin cambios visuales| revision{{"¿Apruebas la entrega?"}}
    visual -.->|Corregir| impl
    visual -->|Aceptada| revision
    revision -.->|Pedir ajustes| impl
    revision -->|Sí| cierre(["Cierre · done"])

    classDef decision fill:#fff3cd,stroke:#b7791f,color:#523500
    classDef check fill:#e0f2fe,stroke:#0284c7,color:#0c3657
    classDef done fill:#d1fae5,stroke:#059669,color:#064e3b
    class propuesta,revision decision
    class funcional,visual check
    class cierre done
```

**Cuándo se necesita un prototipo.** Se prepara entre el delta y el plan si se añade una pantalla o se añaden, eliminan o mueven elementos. Un cambio de estilo puede requerir validación visual sin necesitar prototipo.

**Qué se valida.** En `implemented` el implementador ya ha probado su trabajo. Un agente independiente comprueba el comportamiento y, si cambia la interfaz, otro revisa las pantallas tras la aceptación funcional. Para un ajuste sin cambios de requisitos, como corregir un texto, basta la validación que corresponda. Si hay un bloqueo, el flujo se pausa hasta resolverlo.

**Qué ocurre si pides cambios.** Las flechas discontinuas indican dónde se retoma el trabajo. Se actualizan los artefactos afectados y se repiten las comprobaciones necesarias. Si cambia el comportamiento acordado, se revisa el delta y se solicita una nueva aprobación. Al cerrar la feature, el orquestador aplica el delta a las especificaciones vigentes y archiva los documentos.

**Aprobaciones.** El [modo de autonomía](plugins/project-workflow/skills/feature-flow/assets/workflow.json) se fija al iniciar cada feature. **Solo revisión final** omite la aprobación de la propuesta y **Cierre automático** omite ambas aprobaciones. Las validaciones se mantienen en los tres modos.

En el tablero, las decisiones se toman en la web. En sesión, el agente prefiere el diálogo del cliente. Si no está disponible o prefieres responder por chat, puedes hacerlo sin cambiar de modo. Responde con el número de la opción o con tus propias palabras. Si pides cambios, el agente vuelve a presentar la propuesta. Cada aprobación solo vale para la feature, la fase y la versión que has revisado.

`feature-flow` requiere subagentes independientes. Cada rol ejecuta las comprobaciones de su fase y entrega los cambios y las evidencias al orquestador. Consulta el [reparto de responsabilidades](plugins/project-workflow/skills/feature-flow/SKILL.md#responsibilities).

**Preparación del entorno.** En un flujo delegado, solo el orquestador ejecuta las instalaciones necesarias de `## Setup` que ya estaban autorizadas en `ENVIRONMENT.md` al iniciar la tarea. Para cualquier instalación adicional solicita permiso con el comando exacto. Si falta una herramienta, el rol indica qué pruebas quedan afectadas. El orquestador busca una alternativa declarada y reanuda el rol cuando el entorno está listo. Si invocas una skill de fase directamente, puede ejecutar la preparación ya autorizada que necesite.

**Diagnóstico antes de implementar.** El orquestador ejecuta `gate <id> --preflight --diagnose` al seleccionar la feature y al terminar el plan. El diagnóstico identifica qué escenarios necesitan herramientas o servicios ausentes, incompatibles o pendientes de arranque. No instala dependencias, ejecuta scripts del proyecto ni arranca servicios. Las comprobaciones que no puede hacer de forma segura quedan como `unknown`.

En `verification-plan.json`, cada escenario automatizado nuevo indica qué necesita mediante los nombres de `ENVIRONMENT.md`. Por ejemplo, `"requires": {"tools": ["node"], "services": ["docker"], "integration": ["backend"]}`. Usa `"requires": {}` si no necesita dependencias específicas. Los planes anteriores siguen siendo válidos. [Estados y comportamiento del diagnóstico](plugins/project-workflow/skills/feature-flow/references/cli.md)

**Servicios y entrega.** En sesión, el orquestador reutiliza los servicios disponibles y solo detiene los que inició y puede identificar, según las reglas del proyecto. También aplica el cierre y gestiona Git en la rama autorizada. En el tablero, Workflow Board administra sus servicios, aplica el cierre y se encarga del commit, la integración y la publicación según la política Git. En ambos entornos cada rol limpia sus propios procesos temporales.

### Dónde queda el trabajo

| Ruta en el proyecto | Contenido |
| --- | --- |
| `docs/features/feature_list.json` | Índice ordenado, estado, dependencias y ruta de cada feature. |
| `docs/features/<id>/feature.md` | Delta, resumen para el cliente y criterios de aceptación. |
| `docs/features/<id>/plan.md` | Decisiones técnicas y plan de verificación. |
| `docs/features/<id>/progress.md` | Confirmaciones, comprobaciones, evidencia y siguiente paso. |
| `docs/specs/<area>.md` | Requisitos vigentes e historial por área. |
| `docs/features/archive/<id>/` | Artefactos de la feature cerrada, incluido `validation.md`. |

Las rutas de proyecto se resuelven desde el repositorio sobre el que trabajas. Las skills, sus referencias y la CLI se cargan desde el plugin instalado. `harness-starter` puede usar ImageGen para conceptos visuales si el entorno lo ofrece y se solicitan.

## CLI de Python

Las skills llaman a [`workflow.py`](plugins/project-workflow/skills/feature-flow/scripts/workflow.py) para operaciones repetibles. Requiere Python 3.9+ y usa la biblioteca estándar. Los comandos devuelven JSON compacto para que los agentes puedan consultar el estado y detectar conflictos sin leer el índice o el historial enteros. La especificación del producto, las aprobaciones y la valoración de la evidencia siguen a cargo de las personas y los agentes.

| Comando | Qué hace |
| --- | --- |
| `select <rol> [id] [--all]` | Selecciona una feature para `flow`, `delta`, `implementer` o `validator`. Muestra bloqueos y, en modo `flow`, detecta cierres pendientes y devuelve en `next` los roles que tocan (`planner`, `prototyper`, `proposal`, `implementer`, `validator`, `visual`, `review` o `propose`) con el motivo. |
| `check-index` | Valida estados y dependencias del índice. `--candidate <archivo>` comprueba una propuesta, `--folders` verifica los artefactos y `--dependents <id>` identifica qué features dependen de ese ID. |
| `check-delta <id>` | Comprueba las operaciones del delta frente a las specs y devuelve la revisión que usa el validador. `check-delta --next-id <PREFIJO>` busca un ID libre teniendo en cuenta el historial. |
| `status <id> <estado> --role <rol>` | Cambia el estado de una sola entrada del índice, solo a los estados que ese rol puede poner y desde los que puede moverla. Con `--role planner` también ajusta `areas` a las specs del delta. |
| `check-role <id> --role <rol>` | Comprueba lo que un rol debe dejar al terminar (planner, prototyper, implementer, validator o visual) y que nadie tocó `docs/specs/`. Lista todo lo que falta en un único error. |
| `log <id> --title <título> [--input <archivo>]` | Añade a `progress.md` una entrada con la fecha del día; el cuerpo llega por archivo o por la entrada estándar. |
| `revision <id>` | Calcula el digest de `feature.md` y comprueba si hay una confirmación vigente. Tras la aprobación explícita del cliente, `--confirm <digest>` registra la confirmación en `progress.md`. |
| `scaffold feature <id> --input <archivo.json>` | Crea `feature.md` (resumen, motivación, alcance acordado e impacto en las specs) y `progress.md` con los datos confirmados. La skill registra la entrada en el índice. |
| `scaffold harness` | Completa los archivos iniciales del repositorio. Admite un resumen en español o inglés, o documentos preparados con `--agents` y `--init`. |
| `gate [id] --preflight --diagnose` | Consulta la plataforma y las dependencias de cada escenario. Sin `--diagnose`, el preflight puede arrancar todos los servicios aplicables del proyecto. |
| `metrics <id>` | Consulta la [cobertura y las métricas](#métricas-y-cobertura) de una feature activa o archivada. |
| `measure` | Registra los intervalos observados por el orquestador y el consumo que declare el cliente. |
| `close` | Comprueba el cierre con `--check`, aplica el delta y archiva con `--apply`, reanuda con `--resume` y limpia el registro de recuperación con `--finish` tras el commit. |

Normalmente basta con invocar la skill correspondiente. Para inspeccionar un proyecto desde una terminal, usa la ruta absoluta al script instalado y apunta al proyecto que quieras consultar:

```bash
python3 /ruta/al/workflow.py --root /ruta/al/proyecto select flow --all
python3 /ruta/al/workflow.py --root /ruta/al/proyecto check-index --folders
python3 /ruta/al/workflow.py --root /ruta/al/proyecto check-delta --next-id EXP
```

En sesión, tras la aprobación final, `close <id> --check` lee `validation.md` y obtiene la revisión aceptada de la evidencia del validador. El resultado distingue el diseño, la revisión original, la aceptación vigente y la revisión actual del delta y sus especificaciones. Si falta evidencia, `accepted_delta` queda en `null`. Con `ready` y `ok` en `true`, el orquestador ejecuta `close <id> --apply`. El comando comprueba de nuevo el candidato antes de archivar. Workflow Board conserva su propio mecanismo de aprobación y sus argumentos explícitos. [Procedimiento de cierre](plugins/project-workflow/skills/feature-flow/references/closing.md)

El parser usa los encabezados estructurales en inglés de las plantillas, como `Delta`, `Added`, `Requirements` y `History`. La prosa conserva el idioma del proyecto. Si un repositorio existente tradujo esos encabezados, normalízalos antes de automatizar el cierre.

### Métricas y cobertura

Consulta una feature activa o cerrada desde la raíz del proyecto con `python3 /ruta/al/workflow.py metrics <id>`. El comando devuelve JSON sin escribir en el proyecto. El campo `summary` contiene el resumen en español. Los campos sin datos se indican con `null`.

| Campo | Qué mide |
|---|---|
| `coverage` | Escenarios, suites por entorno y origen, comparación con la base y fallos conocidos. Si el informe antiguo solo tiene prosa, `reported_notes` conserva las notas disponibles. |
| `implementation` | Entregas y reparaciones por categoría al cambiar de candidato. Un hallazgo es recurrente si aparece con el mismo identificador y categoría sobre candidatos distintos. |
| `attempts` | Intentos, desenlaces y segundos de verificación por rol. Un reintento de entorno requiere un fallo de prerrequisitos seguido de otro intento del mismo rol y tipo sobre el mismo candidato. |
| `decisions`, `evidence_reuses` | Decisiones registradas por clase y reutilizaciones explícitas de evidencias. |
| `timing` | Tiempos por fase, esperas, repeticiones, aprobaciones previstas, pausas, primer intento de cierre y consumo observado por rol. |

El validador aporta [evidencias por suite](plugins/project-workflow/skills/feature-flow/references/coverage.md). Una suite puede tener fallos previos aunque pasen todos los escenarios de la feature. El CLI solo clasifica fallos frente a una comparación registrada por el validador. Distingue entre una prueba omitida y un resultado desconocido. Las cifras de una feature activa describen los registros disponibles. Comprueba su vigencia con `check-evidence <id>` antes de aprobar.

En sesión, el orquestador registra los cambios de actividad con [measure](plugins/project-workflow/skills/feature-flow/references/measurement.md). El tiempo de verificación puede solaparse con el de fase. Los intervalos abiertos o descartados no suman tiempo. Los tokens y los bytes son contadores independientes. Si el cliente o el tablero no comunica un dato, el CLI no lo estima.

El cierre incorpora un resumen a `feature.md`. La migración del histórico también puede añadirlo a cabeceras anteriores, sin reconstruir esperas ni atribuir fallos a partir de texto libre.

### Histórico de features

Abre `docs/features/archive/<id>/feature.md` para consultar la fecha, los veredictos, los escenarios verificados por el validador, las comprobaciones manuales, los hallazgos, los aplazamientos y las decisiones. El cierre genera el resumen y enlaza los documentos disponibles. Si falta un registro histórico, el resumen indica «Sin información registrada». Las limitaciones descritas en texto libre siguen en el informe original.

Para normalizar cierres anteriores, pide a [workflow-migrate](plugins/project-workflow/skills/workflow-migrate/SKILL.md) que migre el histórico. También puedes hacerlo desde la raíz del proyecto con el archivo y el índice limpios en Git y sin cierres interrumpidos.

```bash
python3 /ruta/al/workflow.py migrate --archive
python3 /ruta/al/workflow.py migrate --archive --apply
python3 /ruta/al/workflow.py migrate --archive
```

La primera consulta calcula los archivos que se retirarán y el ahorro neto en bytes (`saved_bytes`, negativo si el resumen añade más de lo que se retira). La segunda orden aplica el cambio a las features con estado `done` en el índice. Retira `prototype/` y `screenshots/`, conserva las etiquetas de sus enlaces locales en la propuesta y el plan y mantiene intactas las evidencias. La última consulta debe devolver `changed: 0`. Revisa el diff antes del commit. El ahorro corresponde al directorio de trabajo. Los commits anteriores conservan los originales.

Durante la actualización a 1.1.0, `workflow-migrate` integra estos pasos en la migración de versión. En el checkout principal, `migrate` calcula el impacto. Si hay archivos que retirar, la skill pide una única confirmación y usa `migrate --apply --confirm-archive TOKEN` con el identificador de la propuesta aprobada. Si rechazas la limpieza, el proyecto conserva su versión y la migración queda pendiente. Si solo hay que actualizar documentos, `migrate --apply` los normaliza directamente.

La skill verifica que no queden cierres por normalizar antes de ejecutar `migrate --record` y preparar el commit. Los worktrees de features omiten la limpieza. Los proyectos que ya registraron 1.1.0 pueden usar el procedimiento independiente anterior.

### Tablero de features

Con [Feature Board](https://github.com/mjestevez/project-workflow-board) instalado, usa `feature-flow` y elige el modo interactivo. El tablero ejecuta el flujo que declara [el manifiesto de la skill](plugins/project-workflow/skills/feature-flow/references/workflow-manifest.md).

## Desarrollo y comprobación

Ejecuta `python3 scripts/benchmark-context.py` para medir los bytes de instrucciones, contexto y entregas de cada rol en tres casos reproducibles. Consulta la [comparativa y sus límites](docs/contexto-por-rol.md).

El catálogo de Codex vive en `.agents/plugins/marketplace.json` y el de Claude Code en `.claude-plugin/marketplace.json`. Ambos apuntan a las mismas carpetas de `plugins/`. Mantén la misma versión en los dos manifiestos de cada plugin. Las skills partieron de una importación de devexpert-project basada en el commit `0d8fc8b`.

La [matriz de responsabilidades](scripts/workflow-responsibilities.mjs) y las reglas comunes se incorporan a cada skill con `node scripts/workflow-metadata.mjs`. Si las cambias, ejecuta ese comando antes de regenerar los catálogos.

Los catálogos de OpenCode viven en `plugins/*/skills/index.json`. Cada versión de una skill se calcula a partir de sus archivos para que OpenCode refresque su caché cuando cambian. Si editas una skill directamente, ejecuta `node scripts/opencode-catalogs.mjs` antes de `node scripts/validate.mjs`. El importador actualiza el índice de Project Workflow al aplicar la revisión.

Para importar una revisión, prepara dos checkouts de devexpert-project. Usa la revisión que sirvió de base a la importación anterior y la nueva revisión. El importador combina ambos con las skills empaquetadas para conservar las adaptaciones locales. Si detecta cambios incompatibles, deja el paquete intacto e indica el archivo que necesita reconciliación.

```text
node scripts/sync-skills.mjs prepare <skills-origen-anterior> <skills-origen-nuevo>
node scripts/sync-skills.mjs apply <directorio-temporal-indicado>
```

`prepare` valida el candidato en un directorio temporal y muestra el diff. Revisa ese diff antes de ejecutar `apply`, que vuelve a validar el candidato y comprueba que el paquete sigue igual que al prepararlo. Anota las revisiones de origen usadas en cada importación para la siguiente actualización.

```powershell
node scripts/validate.mjs
claude plugin validate .
```

El validador comprueba el catálogo, los manifiestos, el inventario, las referencias internas y los bloques comunes generados.
