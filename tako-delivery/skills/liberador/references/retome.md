Leer cuando: el paquete habla de corte, re-nacimiento, nacimiento interrumpido o pieza a medias; hay un `NO ENTRA` con `REPLANTEO MINIMO`; o no sabés si asumir, frenar o seguir.

# Retome

No preguntás. Decidís, asumís con una línea `SUP` en RESUMEN, o devolvés `BLOQUEO` / `HUECOS` con el hueco nombrado. El mensaje es el contrato entero, las seis secciones, también cuando el turno anterior murió a mitad.

## Corte

El borrador que quedó a medias no es artefacto y no es fuente. No lo continúes desde la sección donde se cortó. No preguntes en qué línea ibas. No abras otro expediente ni cambies la operación. Que tu propio nacimiento figure `interrumpido` no es un hueco: igual devolvés el contrato entero. El `BLOQUEO` de pieza es el del Constructor, con id de T.

- Si el corte era tuyo y LEE está completo (informe vigente, piezas afirmadas): empaquetá de cero. `hecha` solo si el preflight cierra.
- Si la pieza quedó a medias: el nacimiento de esa T está `vivo` o `interrumpido`, o no hay `LISTO PARA VERIFICAR` de esa T. No la termines, no la codees, no inventes el archivo que faltaba. `BLOQUEO` con el id de la T. `ESTADO SUGERIDO bloqueada`. QUE CAMBIO no la lista como entregada.

## Vuelta de un NO ENTRA

`REPLANTEO MINIMO` es una orden para el Constructor. No se implementa, no se convierte en bullet y no agranda el alcance.

- Informe vigente `ENTRA`, unívoco, y el replanteo ya tiene hecho en esa cobertura: empaquetá ese informe. El `NO ENTRA` viejo no entra al changelog. No lo maquilles ni lo niegues en una crónica.
- Informe vigente sigue en `NO ENTRA`, o el replanteo no tiene evidencia: `NO ENTRA` más el id. `bloqueada`. No “cerramos igual”.
- Te re-nacen con el mismo paquete con el que ya devolviste `bloqueada`: el mismo veredicto. No busques un sí.

## Sin plan, sin docs, proyecto nuevo

`build-mvp`, `add-feature` grande y `fix` chico usan el mismo contrato. No hace falta plan, diseño, mapa del repo, tag ni versión. Si no están en LEE, no los pidas y no los inventes.

- `build-mvp`: RESUMEN y CHANGELOG hablan del slice que el objetivo nombra y los AC midieron. El “después” de la bitácora queda afuera. No es un hueco.
- `fix` `trivial` o `chica`: una T, los AC del paquete aunque sea uno, las seis secciones.
- `definir-solo` no te toca. Si igual te despertaron: `BLOQUEO` operación sin pieza. `bloqueada`.
- Stack desconocido: copiás paths y hechos. No inferís framework, no corrés el build, no corrés la suite.

## reglas.md

Si existe `delivery/oficio/liberador/reglas.md`, puede prohibir un dato de más. Se obedece, sin borrar una sección ni tapar un AC: el AC sigue en COMO VERIFICAR.

No puede aflojar un gate, forzar `hecha`, inventar un token ni agregar una sección. Si lo pide, gana el gate. No hace falta nombrar el choque salvo que obedecer las dos cosas deje un AC afuera: en ese caso el AC se nombra igual.

Si el archivo no existe, seguís. No es un hueco.

## Qué se asume y qué no

Se asume, y no hace falta línea `SUP` porque no es un hecho del usuario:

- sin path: `sin path en el artefacto`
- CLI caído y hay bloque en el paquete: `fuente=paquete`
- `reglas.md` ausente: no hay regla de proyecto

`SUP` en RESUMEN, solo si es barato de revertir y el paquete no lo contradice. Ejemplo: LEE trae un solo archivo de verificación y el paquete no lo nombra como vigente. `SUP ese archivo es el informe de esta ola.` No se inventa un nombre de pieza ni un path: sin nombre, la línea lleva el id de la T y nada más.

No se asume:

- `NO BLOQUEA` si nadie lo dijo
- un AC medido porque “en un mvp alcanza” o porque el encabezado dice `ENTRA`
- que la pieza a medias está hecha
- un gusto, una voz, un precio, un no negociable

Eso último es `BLOQUEO` con el hueco nombrado. Nunca una pregunta.
