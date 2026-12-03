# Project Workflow Skills

**Project Workflow** reúne ocho skills de Codex para descubrir un producto, preparar el repositorio y entregar features verificadas. Cada feature se especifica como un delta sobre las specs funcionales. Las specs se actualizan al cerrar la feature, cuando el comportamiento ya se ha implementado y validado. Consulta la versión del plugin en [el manifiesto](plugins/project-workflow/plugin.json).

El marketplace incluye también **Feature Board**, un plugin opcional que añade a `feature-flow` un tablero web para llevar las features por el flujo y aprobarlas desde el navegador. Necesita Project Workflow.

El marketplace también incluye **Project Standards**, un plugin independiente con la skill `work-standards` para aplicar estándares de ingeniería y entrega Git. Su política de rama admite excepciones del proyecto, como la de este repositorio, que trabaja directamente en `main`. [Documentación de Project Standards](plugins/project-standards/README.md)

## Instalación personal en Codex

Con el contenido publicado en GitHub:

```powershell
codex plugin marketplace add mjestevez/project-workflow-skills
codex plugin add project-workflow@mjestevez-workflows
```

Estos comandos registran el marketplace e instalan el plugin en la configuración del usuario. Comprueba el resultado con `codex plugin list` y abre un chat nuevo; si la aplicación no actualiza el catálogo, reiníciala. Los proyectos pueden tener ajustes propios que deshabiliten el plugin.

Para añadir el tablero web opcional:

```powershell
codex plugin add feature-board@mjestevez-workflows
```

Para instalar Project Standards por separado desde el marketplace registrado:

```powershell
codex plugin add project-standards@mjestevez-workflows
```

## Instalación en Claude Code

### Desde el marketplace

```bash
claude plugin marketplace add mjestevez/project-workflow-skills
claude plugin install project-workflow@mjestevez-workflows
```

Para añadir el tablero web opcional:

```bash
claude plugin install feature-board@mjestevez-workflows
```

Para instalar Project Standards de forma opcional:

```bash
claude plugin install project-standards@mjestevez-workflows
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
    "/ruta/project-workflow-skills/plugins/project-workflow/skills",
    "/ruta/project-workflow-skills/plugins/project-standards/skills",
    "/ruta/project-workflow-skills/plugins/feature-board/skills"
  ]
}
```

En Windows puedes usar rutas como `C:/repos/project-workflow-skills/plugins/project-workflow/skills`. Ejecuta `opencode api skill.list` para comprobar el descubrimiento y prueba `@work-standards` o `@build-brief` en una sesión. Actualiza el clon con `git pull --ff-only`.

Si dispones de un servidor HTTPS accesible desde OpenCode, puedes servir cada carpeta `skills/` completa y usar su URL en el mismo campo. Los catálogos incluyen un `index.json` y mantienen juntos los scripts, las referencias y las skills que comparten rutas relativas. El acceso anónimo al contenido de este repositorio en GitHub no está disponible. [Documentación de skills de OpenCode](https://opencode.ai/docs/skills/)

Para usar las confirmaciones del workflow, abre un cliente que admita el diálogo `question`. Para ejecutar `feature-flow` necesitas subagentes habilitados. El tablero de Feature Board lanza cada etapa con `opencode run` si lo abres con `--executor opencode`.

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
| [`feature-prototyper`](plugins/project-workflow/skills/feature-prototyper/SKILL.md) | En una feature visual, a la vez que el planner, captura las pantallas actuales y monta un prototipo fiel (`prototype.html` e imágenes) para aprobarlo antes de implementar. |
| [`feature-implementer`](plugins/project-workflow/skills/feature-implementer/SKILL.md) | Pasa la feature a `in_progress`, implementa el plan y registra comprobaciones y desviaciones. Cuando termina su verificación, la deja en `implemented`. |
| [`feature-validator`](plugins/project-workflow/skills/feature-validator/SKILL.md) | Revisa de forma independiente los cambios, las regresiones y la evidencia frente al delta y las specs. Devuelve `accept`, `revise` con reparaciones concretas o `block` con el motivo. |
| [`feature-visual-validator`](plugins/project-workflow/skills/feature-visual-validator/SKILL.md) | En una feature visual, tras el `accept` del validador, vuelca el árbol de elementos de las pantallas reales, lo compara con los `data-id` del prototipo, mide solapes, recortes y cobertura, y mira unas pocas capturas solo para el contraste. Devuelve `accept`, `polish` con los arreglos o `block`. |
| [`workflow-migrate`](plugins/project-workflow/skills/workflow-migrate/SKILL.md) | Tras actualizar las skills, adapta el proyecto y las features en curso (también las del tablero, en su worktree) al diseño nuevo, siguiendo las notas de cada versión. Aplica sola lo mecánico, pregunta solo lo que cambia el contrato y registra la versión en `.project-workflow.json`. |
| [`feature-flow`](plugins/project-workflow/skills/feature-flow/SKILL.md) | Lleva las features por planificación, implementación y validación independiente, y las cierra. Si tienes instalado Feature Board, te pregunta si quieres usar el tablero web (modo interactivo) o seguir en la sesión (modo CLI). |

## Ciclo de una feature

```mermaid
flowchart TD
    A["Idea o elemento del MVP"] --> B["feature-propose: confirmar y registrar · draft"]
    B --> C["feature-delta: delta, resumen y plan · specified"]
    B --> P["feature-prototyper: prototipo (si es visual)"]
    C --> D{"¿Propuesta confirmada?"}
    P --> D
    D -->|Pedir cambios| C
    D -->|Confirmar| F["feature-implementer · in_progress"]
    F --> G["Verificación del implementador · implemented"]
    G --> H{"feature-validator"}
    G --> V{"feature-visual-validator (si es visual)"}
    H -->|revise| F
    V -->|nota < 9| F
    H -->|block| I["Pausa hasta resolver el bloqueo"]
    H -->|accept| K{"¿Revisión final?"}
    V -->|nota ≥ 9| K
    K -->|Pedir ajustes| F
    K -->|Aprobar| L["Aplicar delta, archivar y marcar done"]
    L --> M["Comprobaciones finales y entrega Git"]
```

Con el tablero, las dos aprobaciones se hacen en la web. Fuera del tablero, las skills solicitan las decisiones mediante un diálogo síncrono. En Codex, si el diálogo no está disponible en el modo actual, la skill pide cambiar a modo Plan y espera. En OpenCode, las skills usan `question` en un cliente interactivo.

Antes de implementar, el flujo también puede pedir una decisión de diseño si el plan deja abierta una cuestión relevante. Si la revisión final implica cambiar el comportamiento acordado, se vuelve al delta y se confirma la nueva propuesta. Las dependencias se consideran satisfechas cuando llegan a `done`.

`feature-flow` requiere un entorno con subagentes independientes. Usa agentes configurados en el proyecto cuando están disponibles. Las skills de cada rol también se pueden invocar por separado. El orquestador sigue la política Git aplicable y se ocupa del commit y del push según esa política. Los subagentes entregan sus cambios y evidencias al orquestador.

### Dónde queda el trabajo

| Ruta en el proyecto | Contenido |
| --- | --- |
| `docs/features/feature_list.json` | Índice ordenado, estado, dependencias y ruta de cada feature. |
| `docs/features/<id>/feature.md` | Delta, resumen para el cliente y criterios de aceptación. |
| `docs/features/<id>/plan.md` | Decisiones técnicas y plan de verificación. |
| `docs/features/<id>/progress.md` | Confirmaciones, comprobaciones, evidencia y siguiente paso. |
| `docs/specs/<area>.md` | Requisitos vigentes e historial por área. |
| `docs/features/archive/<id>/` | Artefactos de la feature cerrada, incluido `validation.md`. |

Las rutas de proyecto se resuelven desde el repositorio sobre el que trabajas. Las skills, sus referencias y la CLI se cargan desde el plugin instalado. `build-brief` puede usar ImageGen para conceptos visuales si el entorno lo ofrece y se solicitan.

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
| `close` | Comprueba el cierre con `--check`, aplica el delta y archiva con `--apply`, reanuda con `--resume` y limpia el registro de recuperación con `--finish` tras el commit. |

### Tablero de features

El tablero está en el plugin opcional Feature Board. Con él instalado, pide «Usa `feature-flow`» en el proyecto y elige el modo interactivo. La skill abre en el navegador integrado del cliente, o en el del sistema si no lo tiene, un tablero local con las features pendientes. Inicias las que quieras entre las que no tienen dependencias sin terminar. El tablero no tiene un flujo propio: lo lee del manifiesto que publica `feature-flow` (`assets/workflow.json`), con los nodos, los roles, los pasos de cada acción y sus transiciones, los límites de los bucles y las comprobaciones antes de cada aprobación. Un agente o un paso nuevo aparece en el tablero cambiando solo el manifiesto y la skill del rol, y otra skill con su propio manifiesto (índice de elementos, CLI, cierre y política de ramas) puede usar el mismo tablero; un paso también puede repartir el trabajo en ramas paralelas, cada una en su propio worktree, que el tablero une al terminar; consulta el [formato del manifiesto](plugins/project-workflow/skills/feature-flow/references/workflow-manifest.md). El flujo actual tiene estos nodos: propuesta, delta y plan junto al prototipo, aprobación de la propuesta, implementación, validación junto a la validación visual, revisión final y cierre. Una feature con cambios visibles (`visual: true`, que se decide en `feature-propose`) tiene un prototipista que, a la vez que el planner, captura las pantallas actuales y monta un prototipo fiel; tras implementarla, un validador visual compara los volcados de las pantallas reales con el prototipo, revisa que nada se pise ni se corte y mira capturas solo para el contraste; si hay fallos, vuelve al implementador. Las features avanzan por los nodos mientras un agente sin interfaz trabaja en cada etapa. El tablero sigue la actividad real del agente y de sus subagentes: cada tarjeta muestra quién trabaja y qué hace en ese momento, y la pestaña *Agente* lista sus últimos pasos. Si los validadores piden reparaciones, la feature vuelve de Validación a Implementación con un contador «⟳ reparación N». Por lo demás, una feature solo vuelve atrás si pides cambios, si el agente tiene que replanificar o si la rama principal avanzó antes del cierre; entonces lo marca con «↺ cambios» y el motivo, y el historial de cada feature muestra todo su recorrido. Cuando hace falta tu aprobación, la feature parpadea con un aviso: ábrela para ver el resumen y el diff, y aprueba o pide cambios. En la aprobación de la propuesta ves el resumen, las decisiones del plan y el prototipo; en la revisión final, la revisión visual, el prototipo y un botón *Probar* por cada forma de arrancar la app que lista `## Try` en `ENVIRONMENT.md` (la web o el simulador), para que juzgues a mano cómo ha quedado. Ningún otro rol mira imágenes, y una feature sin parte visual se apoya solo en los tests. Si el agente necesita una decisión, su pregunta aparece en el tablero y la respondes allí.

Cada feature trabaja en su worktree y su rama `feature/<id>` desde la rama principal. Al aprobar la revisión final, el tablero cierra la feature, hace rebase sobre la rama principal, la deja en un solo commit, la integra con fast-forward y borra el worktree. El prototipo y las capturas se borran al cerrar, así que no llegan a la rama principal. El botón *Cerrar tablero* lo cierra al momento si no hay agentes trabajando; si los hay, puedes esperar a que terminen o detenerlos, y el trabajo ya hecho queda en su worktree para reintentarlo. Consulta las [opciones del tablero y el contrato del ejecutor](plugins/feature-board/skills/feature-board/references/feature-board.md).

Normalmente basta con invocar la skill correspondiente. Para inspeccionar un proyecto desde una terminal, usa la ruta absoluta al script instalado y apunta al proyecto que quieras consultar:

```bash
python3 /ruta/al/workflow.py --root /ruta/al/proyecto select flow --all
python3 /ruta/al/workflow.py --root /ruta/al/proyecto check-index --folders
python3 /ruta/al/workflow.py --root /ruta/al/proyecto check-delta --next-id EXP
```

El cierre usa la revisión devuelta por `check-delta`, el registro de aceptación del validador y la aprobación visual cuando corresponde. Las operaciones de Git quedan a cargo del orquestador. [Procedimiento de cierre](plugins/project-workflow/skills/feature-flow/references/closing.md)

El parser usa los encabezados estructurales en inglés de las plantillas, como `Delta`, `Added`, `Requirements` y `History`. La prosa conserva el idioma del proyecto. Si un repositorio existente tradujo esos encabezados, normalízalos antes de automatizar el cierre.

## Desarrollo y comprobación

El catálogo de Codex vive en `.agents/plugins/marketplace.json` y el de Claude Code en `.claude-plugin/marketplace.json`. Ambos apuntan a las mismas carpetas de `plugins/`. Mantén la misma versión en los dos manifiestos de cada plugin. Las skills partieron de una importación de devexpert-project basada en el commit `0d8fc8b`.

Los catálogos de OpenCode viven en `plugins/*/skills/index.json`. Cada versión de una skill se calcula a partir de sus archivos para que OpenCode refresque su caché cuando cambian. Si editas una skill directamente, ejecuta `node scripts/opencode-catalogs.mjs` antes de `node scripts/validate.mjs`. El importador actualiza el índice de Project Workflow al aplicar la revisión.

Para importar una revisión, prepara dos checkouts de devexpert-project. Usa la revisión que sirvió de base a la importación anterior y la nueva revisión. El importador combina ambos con las skills empaquetadas para conservar las adaptaciones locales. Si detecta cambios incompatibles, deja el paquete intacto e indica el archivo que necesita reconciliación.

```text
node scripts/sync-skills.mjs prepare <skills-origen-anterior> <skills-origen-nuevo>
node scripts/sync-skills.mjs apply <directorio-temporal-indicado>
```

`prepare` valida el candidato en un directorio temporal y muestra el diff. Revisa ese diff antes de ejecutar `apply`, que vuelve a validar el candidato y comprueba que el paquete sigue igual que al prepararlo. Anota las revisiones de origen usadas en cada importación para la siguiente actualización.

```powershell
node scripts/validate.mjs
python -B scripts/test-feature-board.py
claude plugin validate .
```

El validador comprueba el catálogo, los manifiestos, el inventario, las referencias internas y los bloques comunes generados.
