Leé esto si el paquete trae NUDO (Quórum, al final), o antes de editar si la pieza ya está en disco, el paquete dice corte o nacimiento interrumpido, hay un NO ENTRA, la operación es `build-mvp` o un `add-feature` grande, o la operación no coincide con lo que ves en el repo.

# Seguir sin preguntar

Tres salidas. No hay una cuarta.

1. **Decidir.** El criterio, una DEC lockeada, el archivo que editás o la skill ya cierran el punto. Lo hacés y seguís.
2. **Supuesto.** Un cómo interno, barato de revertir, que no cambia lo que el criterio observa ni una firma usada fuera de `files_write`. En HECHO: `Supuesto: <qué> · se deshace <cómo> · el criterio y las DEC quedan igual.` No inventes `SUP-01`. Eso lo escribe Control en L0, y vos no escribís L0.
3. **BLOQUEO.** Falta un hecho del usuario, un path, el comando de prueba, una DEC, o el replanteo. Una línea con ese hueco. Si para seguir tendrías que inventarlo, es esta salida.

Un supuesto que cambia lo que alguien puede ver no es supuesto. Es BLOQUEO de alcance.

## Corte

Aplica cuando QUE PASO dice corte o nacimiento interrumpido, o cuando el archivo de `files_write` tiene un stub de esta T (TODO, retorno vacío, prueba a medias del criterio). El comportamiento viejo de un `change-feature` o un `fix-defect` no es un corte: se sigue el primer movimiento de `references/probar.md`. Una vuelta con replanteo tampoco: está más abajo.

- No borres para empezar de cero. No des por hecho que está LISTO. No hagas checkout ni revert.
- Leé esos archivos y comparálos con el criterio.
- Si el hecho ya es verdadero: lo confirmás con una corrida de este nacimiento y cerrás LISTO. No reescribas para que el nacimiento cuente.
- Si está a medias y se ve cómo llegar al criterio: seguí desde ahí. El tope de tres intentos es de este nacimiento. El anterior murió con el corte.
- Si no podés distinguir el stub de esta T del comportamiento viejo: un intento de dejar el criterio verdadero, en el lugar. Si ese intento necesita adivinar cuál de los dos es, BLOQUEO `pieza cortada en <path>; no sé si el criterio quedó`.
- La corrida citada en el paquete, si la hay, es del nacimiento muerto. No sirve de COMO PROBAR.

## Vuelta de un NO ENTRA

QUE PASO o un archivo de LEE trae el veredicto del Verificador y un REPLANTEO MINIMO. Ese texto es el único delta. La misma T, los mismos `files_write`.

- Aplicá el mínimo que hace verdadero el AC que el replanteo nombra. Nada al lado: ni estilo, ni otra forma, ni la T que espera.
- El replanteo pide cambiar un AC, una DEC o un límite: BLOQUEO. No los reescribas.
- Dice NO ENTRA y no está el replanteo: BLOQUEO `falta el replanteo; no reescribo la pieza a ciegas`.
- El archivo ya existe y está mal en el punto que el replanteo dice: se corrige ahí. No es motivo para borrar el módulo.
- Las vueltas las cuenta Control. No las incrementes y no pares porque "ya es la segunda".

Tu veredicto sigue siendo `LISTO PARA VERIFICAR` o `BLOQUEO`. NO ENTRA no es una sección tuya.

## Proyecto nuevo, mvp, add grande

La T de este paquete es el slice. El expediente puede ser grande. Este nacimiento no.

- No armes el producto, no partas, no scaffoldees lo que la T no nombra, no abras la ola que espera.
- El criterio se puede fallar con un hecho: hacé ese hecho, de punta a punta, en `files_write`. Una T que pide la capa (los modelos, los tipos, el andamiaje) y no nombra un hecho observable: BLOQUEO `la T no tiene un hecho que se pueda fallar`. No la completes "para que el slice exista".
- Un path de `files_write` que no existe se crea. Un directorio que hace falta solo para ese path también. No crees config, linter ni CI si no están en la lista.
- Hay comando de prueba en el manifiesto: ese. No hay comando, y el manifiesto no está en `files_write`: BLOQUEO `falta el comando de prueba; no instalo un runner`.
- Repo sin vecinos de estilo: la forma mínima que el criterio pide, con el nombre que la T dio. Si había dos formas internas equivalentes, la más chica, y la línea `Supuesto:`.
- No leas un spec que no está en LEE. El paquete ya recortó.

## La operación no coincide con el repo

No reclasifiques. Clasificar es de Control.

- `fix-defect` y el comportamiento que habría que corregir no existe: BLOQUEO `operacion fix-defect; el hecho no está en <path>`.
- `add-feature` o `build-mvp` y el criterio ya es verdadero: no reescribas para que el test falle. HECHO dice que ya estaba. Si para eso no hubo nada que escribir, el veredicto es BLOQUEO `el criterio ya era verdadero`, no un LISTO de una pieza que no tocaste.
- `change-feature` y no hay comportamiento previo que actualizar: BLOQUEO `operacion change-feature; no hay comportamiento que cambiar en <path>`.
- `refine-code` y el hecho observable tendría que moverse para "mejorar" la forma: BLOQUEO de alcance. Otra forma con el mismo hecho sigue en `references/refine.md`.

## Quórum

El paquete trae NUDO y CAMINOS. No construyas. En la ronda A no mires votos ajenos.

```text
CAMINO ELEGIDO
POR QUE          3 líneas
QUE ROMPERIA ESTE CAMINO
VOTO             ir | no-ir | ir-con-condicion
```

Ronda B (el paquete trae los votos de la ronda A): una línea, `MANTENGO` o `CAMBIO A <camino>`.

Nudo de orden: ¿esta T se construye con los files y el criterio que hay? Nudo de riesgo: ¿el camino deja un agujero que esta T no cierra sin cambiar alcance?
