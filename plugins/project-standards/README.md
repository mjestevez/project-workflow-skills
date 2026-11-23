# Project Standards

Plugin independiente de `project-workflow` para definir estándares de trabajo en proyectos.

Versión: `0.2.0`. Incluye la skill `work-standards`, con selección automática habilitada, y una referencia de Git que se carga al trabajar en un repositorio.

Las peticiones se reformulan internamente en inglés, conservando el original como referencia autoritativa, y las respuestas, preguntas y actualizaciones se escriben en español. Los commits siguen en inglés con el formato `type(scope): summary` y un scope funcional obligatorio. No se muestra la traducción salvo petición expresa.

Se aplica a features y tareas pequeñas: autonomía dentro de lo acordado, consultas para excepciones, código simple, refactorización, tests de valor y documentación. Git utiliza `develop`, un commit por tarea actualizado con amend y push al finalizar. La integración en `main` requiere petición expresa. Se respetan las excepciones explícitas ya acordadas en cada proyecto. En flujos orquestados, el orquestador gestiona checkpoints y publicación; los roles delegados continúan sobre los cambios de la misma tarea sin exigir un nuevo inicio limpio.

Los proyectos pueden activar la entrega por GitHub con un worktree, una rama y una PR por feature. Las revisiones publicadas se corrigen con commits nuevos y la rama principal recibe un único commit por squash. La integración automática se configura por proyecto.

Está registrado en el marketplace del repositorio. Instalación: `codex plugin add project-standards@mjestevez-workflows`, una vez registrada y actualizada la fuente del marketplace. No se instala automáticamente al preparar los archivos. La selección automática permite descubrir la skill; no equivale a una política global obligatoria del runtime. Puede invocarse explícitamente con `$work-standards`.
