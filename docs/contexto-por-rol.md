# Contexto por rol

El piloto mide una entrega de instrucciones por rol en tres casos sintéticos. Ejecuta `python3 scripts/benchmark-context.py` desde la raíz. Para comparar otra revisión, pasa `--skills` con la ruta absoluta a su directorio `plugins/project-workflow/skills`. Usa el mismo script, sistema y versión de Git en ambas mediciones.

Cada fila suma bytes UTF-8 con saltos LF y fecha de entrega normalizada de `SKILL.md`, las referencias de ese recorrido, la excepción de proyecto de `AGENTS.md`, la salida de `brief` para el orquestador o `context` para los roles que lo usan y la entrega de `handoff brief` cuando corresponde. El planner no usa esos comandos. La columna de referencias cuenta archivos y queda fuera de la suma. El piloto modela las consultas repetidas indicadas por las instrucciones y compara sus salidas byte a byte. No mide tokens, caché del cliente, lecturas reales de agentes, código de la aplicación ni el coste de una feature completa.

El ajuste cambia un texto. La feature visual añade estados al prototipo. La reparación introduce una pérdida de datos al reintentar que contradice el criterio de conservación. Se comprueba que la evidencia es visible para el validador. Detectar la contradicción durante una revisión real sigue siendo responsabilidad del agente.

## Línea base de `6050b38`

El informe de reparación del implementador no contiene el hallazgo en la línea base. El validador sí lo recibe.

| Caso | Rol | Instrucciones | Contexto | Handoff | Repetido | Referencias | Total B |
|---|---|---:|---:|---:|---:|---:|---:|
| copy | flow | 37257 | 735 | 0 | 0 | 1 | 37992 |
| copy | planner | 31157 | 0 | 0 | 0 | 1 | 31157 |
| copy | implementer | 21604 | 1780 | 596 | 0 | 1 | 23980 |
| copy | validator | 19484 | 1744 | 629 | 629 | 1 | 22486 |
| visual | flow | 37257 | 733 | 0 | 0 | 1 | 37990 |
| visual | planner | 34058 | 0 | 0 | 0 | 2 | 34058 |
| visual | prototyper | 13183 | 1596 | 0 | 0 | 1 | 14779 |
| visual | implementer | 24505 | 2464 | 596 | 0 | 2 | 27565 |
| visual | validator | 22385 | 1994 | 699 | 699 | 2 | 25777 |
| visual | visual | 13748 | 1830 | 619 | 619 | 0 | 16816 |
| repair | flow | 37257 | 981 | 0 | 0 | 1 | 38238 |
| repair | implementer | 21604 | 1977 | 596 | 0 | 1 | 24177 |
| repair | validator | 19484 | 2115 | 788 | 788 | 1 | 23175 |
