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

## Evolución por caso en bytes

| Caso | Base `6050b38` | Handoff `18d81e3` | Filtro `66966d3` | Referencias bajo demanda | Reducción frente a la base |
|---|---:|---:|---:|---:|---:|
| copy | 115615 | 115426 | 115017 | 106539 | 7,85 % |
| visual | 156985 | 156170 | 155398 | 148270 | 5,55 % |
| repair | 85590 | 85320 | 84864 | 78087 | 8,77 % |
| Total | 358190 | 356916 | 355279 | 332896 | 7,06 % |

En conjunto se ahorran 25 294 bytes. Se eliminan 2 735 bytes de consultas repetidas y el implementador recibe el hallazgo abierto en la reparación. El total final incluye dos consultas adicionales a referencias, una del implementador en el caso visual y otra del validador en la reparación.

Para reproducir la línea base desde la raíz con el mismo script que mide el estado actual, ejecuta

```sh
base=$(mktemp -d)
git archive 6050b38 plugins/project-workflow/skills | tar -xf - -C "$base"
python3 scripts/benchmark-context.py --skills "$base/plugins/project-workflow/skills"
python3 scripts/benchmark-context.py
```

## Resultado final por rol

| Caso | Rol | Instrucciones | Contexto | Handoff | Repetido | Referencias | Total B |
|---|---|---:|---:|---:|---:|---:|---:|
| copy | flow | 33892 | 735 | 0 | 0 | 1 | 34627 |
| copy | planner | 30367 | 0 | 0 | 0 | 1 | 30367 |
| copy | implementer | 18612 | 1660 | 596 | 0 | 1 | 20868 |
| copy | validator | 18593 | 1455 | 629 | 0 | 1 | 20677 |
| visual | flow | 33892 | 733 | 0 | 0 | 1 | 34625 |
| visual | planner | 33268 | 0 | 0 | 0 | 2 | 33268 |
| visual | prototyper | 13183 | 1398 | 0 | 0 | 1 | 14581 |
| visual | implementer | 23867 | 2328 | 596 | 0 | 3 | 26791 |
| visual | validator | 21494 | 1689 | 699 | 0 | 2 | 23882 |
| visual | visual | 12807 | 1697 | 619 | 0 | 0 | 15123 |
| repair | flow | 33892 | 981 | 0 | 0 | 1 | 34873 |
| repair | implementer | 18612 | 1841 | 674 | 0 | 1 | 21127 |
| repair | validator | 19504 | 1795 | 788 | 0 | 2 | 22087 |

## Coste de las métricas del punto 7

Repetimos el piloto con el mismo script sobre `18d0f8e` y la entrega de métricas. El recorrido incluye una lectura de las instrucciones de medición por el orquestador y de la referencia de cobertura por el validador cuando existen. El coste de los comandos al registrar intervalos y de consultar el informe final queda fuera de esta medición de entrega por rol.

| Caso | Antes (B) | Con métricas (B) | Diferencia (B) |
|---|---:|---:|---:|
| copy | 106539 | 109177 | +2638 |
| visual | 148270 | 150908 | +2638 |
| repair | 78087 | 80725 | +2638 |
| Total | 332896 | 340810 | +7914 |
