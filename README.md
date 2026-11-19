# Project Workflow Skills

El marketplace también incluye **Project Standards** (`0.1.3`), un plugin independiente con la skill `work-standards` para aplicar estándares personales dentro y fuera del workflow. Incluye autonomía, código simple, tests de valor, reformulación interna de peticiones en inglés con respuestas en español y entrega en `develop` con un commit por tarea actualizado mediante amend. Consulta [su documentación](plugins/project-standards/README.md).

Para instalarlo desde el marketplace registrado: `codex plugin add project-standards@mjestevez-workflows`. Su instalación es independiente de Project Workflow.

Plugin personal para Codex que reúne ocho skills para trabajar desde la idea hasta una feature validada. Versión: `0.2.5`. Sincronizado con `devexpert-project` en el commit `0d8fc8b`.

| Skill | Uso |
| --- | --- |
| `build-brief` | Entrevista de descubrimiento y documentos de producto. |
| `harness-starter` | Prepara el harness y coordina las specs iniciales y el backlog después del descubrimiento. |
| `spec-baseline` | Crea las specs funcionales vivas desde el descubrimiento o el código existente. |
| `feature-propose` | Analiza una idea y la registra como feature draft. |
| `feature-delta` | Especifica el delta, criterios de aceptación y plan de una feature. |
| `feature-implementer` | Implementa la especificación y verifica su trabajo. |
| `feature-validator` | Revisa de forma independiente y devuelve accept, revise o block. |
| `feature-flow` | Coordina los tres roles hasta aceptar una feature y cerrarla y entregarla según la política Git aplicable. |

## Instalación personal en Codex

Con el contenido publicado en GitHub:

```powershell
codex plugin marketplace add mjestevez/project-workflow-skills
codex plugin add project-workflow@mjestevez-workflows
```

Para desarrollo, desde este repositorio, utiliza una ruta absoluta local:

```powershell
codex plugin marketplace add (Get-Location).Path
codex plugin add project-workflow@mjestevez-workflows
```

Estos comandos registran el marketplace e instalan el plugin en la configuración del usuario. Comprueba el resultado con `codex plugin list` y abre un chat nuevo; si la aplicación no actualiza el catálogo, reiníciala. Los proyectos pueden tener ajustes propios que deshabiliten el plugin.

Para cambiar una instalación local por la fuente de GitHub, después de publicar:

```powershell
codex plugin marketplace remove mjestevez-workflows
codex plugin marketplace add mjestevez/project-workflow-skills
codex plugin add project-workflow@mjestevez-workflows
```

## Uso

Abre el proyecto sobre el que quieras trabajar y selecciona la skill del plugin en el selector de skills. Ejemplos de peticiones:

- «Usa build-brief para definir este proyecto».
- «Usa harness-starter con los documentos de descubrimiento».
- «Usa feature-delta para la siguiente feature disponible».
- «Usa feature-flow para completar la siguiente feature».

`feature-flow` necesita un runtime con subagentes independientes. Aprovecha los agentes del proyecto si existen; en otro caso delega usando las skills incluidas. Si no hay subagentes, se detiene explicando el requisito. Las otras skills pueden ejecutarse por separado. La entrega Git sigue la política del proyecto: con `work-standards`, el orquestador publica automáticamente tras la aceptación, el cierre y las comprobaciones finales. Los subagentes no hacen commit ni push. Sin una política de publicación configurada, se requiere petición expresa para el push.

Las rutas a documentos se resuelven desde el proyecto de destino. Las referencias internas se resuelven desde la skill instalada. No hay que copiar las skills ni configurar agentes en cada proyecto. Evita mantener copias locales y el plugin simultáneamente en un proyecto para no tener versiones ambiguas en el selector.

`build-brief` puede utilizar imagegen cuando se solicitan conceptos visuales y está disponible. El plugin no instala imagegen ni servidores MCP.

## Desarrollo y comprobación

El catálogo está en `.agents/plugins/marketplace.json`; el paquete en `plugins/project-workflow/`. Las skills se importaron de `.agents/skills` de devexpert-project, adaptando sus rutas y la resolución de agentes. La versión 0.2.0 sustituye feature-spec por feature-delta y añade feature-propose y spec-baseline. Conserva el flujo actualizado: `draft` → `specified` → `in_progress` → `implemented` → `done`, con `blocked` como estado adicional. El índice vive en `docs/features/feature_list.json`; el cierre aplica el delta a las specs y archiva la carpeta de la feature. Se conserva la confirmación del resumen para el cliente antes del plan y la implementación. Se solicita mediante un diálogo con «Confirmar y continuar» y «Revisar cambios» cuando el entorno lo permite, con alternativa por texto y espera de una respuesta explícita.

Para importar una revisión, prepara dos checkouts de devexpert-project. Usa la revisión que sirvió de base a la importación anterior y la nueva revisión. El importador combina ambos con las skills empaquetadas para conservar las adaptaciones locales. Si detecta cambios incompatibles, deja el paquete intacto e indica el archivo que necesita reconciliación.

```text
node scripts/sync-skills.mjs prepare <skills-origen-anterior> <skills-origen-nuevo>
node scripts/sync-skills.mjs apply <directorio-temporal-indicado>
```

`prepare` valida el candidato en un directorio temporal y muestra el diff. Revisa ese diff antes de ejecutar `apply`, que vuelve a validar el candidato y comprueba que el paquete sigue igual que al prepararlo. Anota las revisiones de origen usadas en cada importación para la siguiente actualización.

```powershell
node scripts/validate.mjs
```

El validador comprueba el catálogo, los manifiestos, el inventario, las referencias internas y los bloques comunes generados.

Las skills usan una CLI compartida con Python 3.9+ y la biblioteca estándar. Se ejecuta desde el proyecto destino. Usa `--help` para consultar `select`, `check-index`, `check-delta`, `revision`, `scaffold` y `close`. La CLI lee los encabezados estructurales de las plantillas en inglés. Si un proyecto existente los tradujo, conserva el contenido y normaliza esos encabezados antes de usar la automatización.
