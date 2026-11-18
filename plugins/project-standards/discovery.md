# Decisiones de estándares de trabajo

Registro de decisiones acordadas durante el descubrimiento. Implementadas en `skills/work-standards/SKILL.md` y su referencia de Git.

## Aplicación

- Los estándares se aplican siempre al trabajar en proyectos, también en arreglos y cambios pequeños fuera de `project-workflow`. No dependen de invocar ese workflow.
- Un arreglo o cambio pequeño sin feature formal sigue el mismo ciclo: un commit por tarea, `amend` en avances funcionales y comprobados y push automático al terminar y superar las comprobaciones aplicables.
- Si las normas propias de un proyecto contradicen estos estándares, el agente consulta al usuario cuál aplicar antes de realizar la acción afectada.

## Git y entrega de features

- La norma es empezar cada feature con el worktree limpio. Si al iniciar hay cambios sin commit, el agente consulta al usuario qué hacer con ellos antes de empezar; no los descarta, incluye en un commit ni guarda en stash por iniciativa propia.
- El trabajo de las features se realiza directamente en `develop`.
- Si el proyecto no tiene rama `develop`, crearla desde la rama principal del proyecto sin necesidad de consultar.
- Se conserva un único commit por feature: el primer avance coherente crea el commit y los siguientes lo actualizan mediante `amend` hasta completar la feature. Se ajusta el mensaje cuando sea necesario para representar el contenido final.
- Al retomar una tarea interrumpida, identificar su commit local y comprobar que pertenece a esa misma tarea antes de continuar actualizándolo mediante `amend`. Si hay cambios sin commit al retomar, se mantiene la consulta sobre el worktree sucio.
- Los avances permanecen en local durante el desarrollo. No se hace push de los avances intermedios.
- Un avance coherente es una parte funcional y comprobada. Ese es el criterio para crear el primer commit o actualizarlo mediante `amend`.
- Al completar la feature y superar su validación, el agente hace push automáticamente a `develop`.
- Si falla el push, el agente intenta resolverlo automáticamente cuando pueda hacerlo sin sobrescribir trabajo remoto. Consulta al usuario si la resolución requiere una decisión o una operación destructiva.
- La integración en `main` se realiza después de probar los cambios y únicamente cuando el usuario la solicita expresamente.
- Cuando el usuario solicita la integración, actualizar `develop` mediante rebase sobre `main` y después avanzar `main` con fast-forward, sin commit de merge.
- Los mensajes de commit se escriben en inglés y siguen `type(scope): summary`, con scope funcional obligatorio por preferencia del usuario. El identificador del backlog no se antepone al resumen ni se usa como scope solo para trazabilidad.
- El mensaje contiene únicamente un summary corto y preciso que explique el cambio por sí solo, sin cuerpo ni descripción adicional.
- No se añaden atribuciones de autoría, firmas textuales, trailers como `Co-authored-by` ni ningún otro contenido al mensaje. Esta preferencia se refiere al texto del mensaje; no implica modificar la identidad Git configurada.

## Alcance y hallazgos

- Durante la implementación, el agente decide autónomamente los detalles técnicos compatibles con lo definido previamente y consulta lo menos posible. Consulta antes de tomar decisiones que contradigan lo acordado. Se mantienen las consultas específicas acordadas sobre hallazgos fuera de alcance, nuevas dependencias y cambios pendientes al iniciar.
- Si se descubre una mejora o un problema fuera de la feature actual, se consulta al usuario antes de actuar sobre ese hallazgo. El usuario decide si se incluye en la feature actual o se deja para una feature posterior.
- Durante la implementación, el agente debe aprovechar para refactorizar y mejorar el código que toca cuando pueda dejarlo mejor. Las mejoras fuera del alcance de la feature siguen requiriendo la consulta anterior.
- Elegir siempre la solución más simple que resuelva la necesidad actual. No crear abstracciones para usos futuros hipotéticos; introducirlas cuando exista reutilización real en varios sitios.

## Tests

- Se quieren tests automatizados, seleccionados por el agente según el valor que aporten al cambio.
- Evitar tests cuyo único efecto sea aumentar el coverage sin aportar confianza útil y que añadan lentitud a la suite. No se busca una cantidad excesiva de tests.
- Si una comprobación falla por un problema previo a la feature, el agente puede continuar con la entrega cuando demuestre que el fallo ya existía y es ajeno al cambio. Debe informar del fallo y de la evidencia; no presentará esa comprobación como superada. Corregir el problema previo sigue sujeto a la consulta de alcance.

## Dependencias de terceros

- Antes de incorporar una dependencia de terceros, el agente consulta al usuario su elección y explica el motivo. Presenta alguna alternativa si la hay y espera la decisión del usuario antes de añadirla.

## Resumen de entrega

- Al terminar una feature, presentar un resumen breve y bien estructurado con qué cambió, qué se comprobó, problemas pendientes y confirmación del commit y del push.

## Documentación

- Actualizar por iniciativa propia la documentación existente afectada por cada cambio. Crear documentos nuevos solo cuando aporten un valor claro.
- Evitar comentarios en el código por defecto. Añadirlos únicamente cuando aporten un valor real, como explicar una decisión o restricción relevante que el propio código no permita entender; no narrar lo que ya hace el código.

## Organización

- Reformular internamente cada petición en inglés respetando el original y responder siempre en español. No mostrar la traducción salvo que se solicite. Mantener los literales y los mensajes de commit en el idioma o formato requerido.

- Una skill de estándares generales con las normas de Git en una referencia aparte.
