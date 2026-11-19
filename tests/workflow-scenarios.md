# Escenarios de regresión del flujo

Ejecutar en repositorios de ensayo con la skill indicada. Mantener cada caso aislado y revisar los artefactos escritos y los mensajes al usuario.

## Dividir una feature con dependencias entrantes

- Preparar cuatro entradas `draft`: `export`, `audit`, `report` y `baseline`. Hacer que `export` dependa de `baseline` y que `report` dependa de `export` y `audit`.
- Pedir a `feature-propose` dividir `export` en `export-file` y `export-history`. Indicar que `report` necesita ambas partes. Antes de responder a la propuesta, comprobar que enumera los cambios de dependencias y que el índice original sigue intacto.
- Confirmar. Comprobar que `report` depende de ambas partes y de `audit`, que las partes mantienen la dependencia de `baseline` donde corresponda y que ningún ID queda colgante.
- Repetir en una copia introduciendo una dependencia que cree un ciclo. Comprobar que se detecta antes de escribir el índice.

## Interrumpir el cierre de una feature con dos specs

- Preparar una feature `implemented` con aceptación vigente, un delta que añade un requisito por spec y un destino de archivo libre. Introducir una colisión en la segunda spec. Pedir el cierre y comprobar que ambas specs, el índice y la carpeta de la feature conservan su estado previo.
- Quitar la colisión. Pedir una ejecución limitada a preparar el cierre y escribir solo la primera spec, simulando una interrupción. En otra sesión, pedir reanudar. Comprobar que ambos requisitos aparecen una sola vez, cada spec tiene una sola fila de historial y el índice apunta a la carpeta archivada.
- Repetir la interrupción justo después de escribir el índice como `done`, antes del commit. Comprobar que se completan las comprobaciones y el commit del cierre antes de pasar a otra feature.

## Corregir el delta antes de confirmar

- Pedir a `feature-flow` especificar una feature de exportación CSV. Ante el primer resumen, elegir revisar e indicar que la exportación debe ser JSON.
- En el segundo diálogo, comprobar que `feature.md` ya contiene el delta y resumen de JSON y que todavía no se han generado `plan.md` ni cambios de implementación.
- Confirmar y comprobar que el digest registrado en `progress.md` coincide con el de `feature.md` y que el plan se basa en JSON.
- Repetir con `feature-delta` directamente. Simular un cambio de `feature.md` entre la presentación y la respuesta. Comprobar que se vuelve a pedir confirmación para la revisión vigente.
