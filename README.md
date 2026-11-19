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

Para volver a importar desde un checkout actualizado (sobrescribe las skills empaquetadas con las del origen, incluidas sus bajas):

```powershell
node scripts/sync-skills.mjs ../.agents/skills
node scripts/validate.mjs
```

Actualiza primero el repositorio de origen y revisa los cambios antes de importar. Las adaptaciones de portabilidad están en `scripts/sync-skills.mjs`; si haces cambios propios en el paquete, reconcilia esos cambios antes de volver a sincronizar.

```powershell
node scripts/validate.mjs
```

La comprobación verifica el catálogo, los manifiestos, el inventario de skills y sus referencias internas. No demuestra por sí sola el comportamiento de los agentes: conviene probar el flujo completo en un proyecto de ensayo antes de adoptar cambios de instrucciones.

Para actualizar una fuente Git: publica tus cambios y ejecuta `codex plugin marketplace upgrade mjestevez-workflows`, seguido de `codex plugin add project-workflow@mjestevez-workflows`. Para una fuente local, vuelve a instalar tras editar y abre un chat nuevo. Incrementa la versión al publicar una nueva entrega.

Formato basado en la [documentación oficial de plugins](https://developers.openai.com/plugins/build/plugins). Los comandos de instalación se comprobaron contra la ayuda del CLI disponible en esta máquina.

Para cambios visibles en la interfaz, `feature-flow` muestra la implementación tras la validación técnica y espera la aprobación explícita antes de cerrar. Las decisiones de diseño importantes que sigan abiertas se revisan también antes de implementar.
