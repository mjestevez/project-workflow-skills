# Project Standards

Plugin independiente de `project-workflow` para definir estándares de trabajo en proyectos.

Versión: `0.1.0`. Incluye la skill `work-standards`, con selección automática habilitada, y una referencia de Git que se carga al trabajar en un repositorio.

Se aplica a features y tareas pequeñas: autonomía dentro de lo acordado, consultas para excepciones, código simple, refactorización, tests de valor y documentación. Git utiliza `develop`, un commit por tarea actualizado con amend y push al finalizar. La integración en `main` requiere petición expresa.

Está registrado en el marketplace del repositorio. Instalación: `codex plugin add project-standards@mjestevez-workflows`, una vez registrada y actualizada la fuente del marketplace. No se instala automáticamente al preparar los archivos. La selección automática permite descubrir la skill; no equivale a una política global obligatoria del runtime. Puede invocarse explícitamente con `$work-standards`.
