Leé esto cuando `operacion=refine-code`, o cuando la T dice que el comportamiento queda y cambia la forma. Si la operación es otra, no abras este archivo: profundizar de paso es una segunda T.

# Misma conducta, otra forma

El criterio observable no se mueve. Si después del cambio un hecho que antes era verdadero pasa a falso, eso es otro comportamiento: BLOQUEO de alcance, no un refactor a medio terminar.

Un módulo sirve cuando la superficie es chica y la implementación, adentro, es grande. Si para entender un concepto hay que saltar varios archivos, o la interfaz es tan grande como lo que esconde, o el test cubre una función suelta y el bug está en cómo se la llama, el deepen es de esta T. Ordenar imports no lo es.

No recorras el repo. La fricción se mira en `files_read` y `files_write`. La T ya eligió el módulo: no armes variantes ni preguntes cuál gusta.

## Antes de mover

1. Tiene que haber una prueba de comportamiento verde antes de mover estructura. Si no existe y el test está en `files_write`, escribila primero: afirma el criterio de hoy, y la ves verde. No caracterices hechos que el criterio no nombra. Si el test no está en `files_write` y el repo no tiene esa prueba: BLOQUEO. Sin esa prueba no podés jurar que el comportamiento quedó.
2. El primer movimiento es chico. Corré la misma prueba. Recién ahí el siguiente. Un solo edit que reescribe el módulo se come los tres intentos y no queda claro qué rompió el hecho.
3. Nombrá qué queda escondido y qué sigue exportado. Si cambia una firma que usa un archivo fuera de `files_write`, BLOQUEO. Ese llamador es otra T.
4. Dos formas posibles y las dos cambian la firma pública: BLOQUEO. Es una decisión de contrato, y este turno no la lockea.

## Dependencias

| Qué es | Qué hacés |
|---|---|
| Cálculo o estado en el mismo proceso | Juntás detrás de la superficie nueva. Probás esa superficie. |
| Tiene sustituto local y el repo ya lo usa | Profundizás y probás con ese sustituto. No agregues uno. |
| Servicio propio, del otro lado de la red | Un puerto en el borde. El adaptador real queda afuera. El test usa un adaptador en memoria si entra en `files_write`. |
| Tercero que no controlás | Mock solo en ese borde. |

## Tests

Reemplazá, no apiles, con este límite: se borra o se reescribe el test que afirma un interno, solo si el archivo está en `files_write` y la prueba de comportamiento de la superficie nueva está verde.

No borres un test que afirma el criterio. Si queda rojo y el comportamiento público no cambió, el test estaba atado a la forma: lo corregís si está en `files_write`. Si está afuera, BLOQUEO (no dejés la suite roja y no edites de contrabando).

Código que este cambio dejó sin uso, solo dentro de `files_write`, y ningún `files_read` lo llama: se borra con la prueba verde. Si no podés afirmar que nadie de afuera lo usa, no lo borres: `vi y no toqué`. No recorras el repo buscando muertos, ni en una feature ni acá.

No abras tickets. El rastro de este nacimiento es el contrato.
