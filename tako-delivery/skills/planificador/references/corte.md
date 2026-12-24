Leé esto al partir los AC en T y las T en olas, y cuando el repo todavía no tiene código.

# Corte

Partís hacia atrás. El AC dice el hecho. La T es el pedazo más chico en el que un constructor deja ese hecho observable. La ola es el turno en el que esas T se hacen, en paralelo solo si no se pisan.

La primera ola se puede fallar sola. Si sus hechos recién son verdad cuando termina una ola posterior, partiste en capas.

## La pregunta que corta

Después de la T, ¿alguien puede observar algo que antes de esa T no podía? Si la respuesta es “quedó la base”, la T es una capa con otro nombre. Rearmala hasta que el criterio se pueda fallar solo.

Capa disfrazada, típica cuando el comportamiento es nuevo: primero todas las entidades, después todos los mensajes, después todas las pantallas. El camino fino va de punta a punta en la primera T de la primera ola: un caso real, con el error de ese caso también real. El hueco que se puede llenar después sin cambiar la forma (otro estado, otro borde) va en la T siguiente. El hueco que cambia la forma (otro lugar donde vive el dato, otro contrato público) no se deja para después: si no hay DEC, es BLOQUEO.

Cuando el comportamiento ya existe y el paquete nombra la pieza, no fuerces un viaje por todas las capas. Tocá lo que el AC dice que está mal o que tiene que quedar distinto.

## Por operación

La máscara ya decidió si corrés. Esto es solo el corte:

| Operación | Cómo se parte |
|---|---|
| `add-feature`, `build-mvp` | Comportamiento nuevo. Primera T = camino fino del objetivo único. |
| `change-feature` | Ya existe y tiene que quedar distinto. La T toca la pieza que el AC nombra. No abras un segundo camino al lado. |
| `fix-defect` | El AC es el fallo. La primera T deja ese fallo corregido y observable. No hay T de buscar la causa. Si el paquete no dice qué está mal, `HUECOS`. |
| `refine-code` | El hecho no cambia. La pieza es la forma. Si el único AC es un adjetivo, `HUECOS`. |

## Orden, sin preguntar

Un solo objetivo. Si dudás el orden, esta escala, de arriba hacia abajo, la primera que aplique:

1. El camino que el AC feliz nombra, antes que el borde y el vacío.
2. Un solo frente. Si los contratos hablan de pantalla y de mensaje, no abras los dos como si fueran productos distintos.
3. El alcance de datos más chico que igual hace fallar el AC. Una categoría antes que todas las cuentas.
4. La regla que el AC ya nombra, antes que una política que nadie pidió.

No preguntes cuál prefiere el usuario. Si las dos primeras opciones dejan la ola 1 observable, elegí la de arriba y que el gate la muestre. Eso es decidir, no un `SUP`.

## Proyecto nuevo

`build-mvp` o `add-feature` grande, sin código, máscara `si`:

- Un objetivo. Dos objetivos observables: `BLOQUEO`, con la frase del intruso.
- No hay T de andamio, de elegir stack, de clonar un esqueleto ni de reabrir contratos. Si no hay contratos y nadie nombró la superficie, el hueco es `HUECOS`, no una T de diseño.
- La superficie que la DEC nombra es el path de la T. No nombres el motor donde eso se guarda. Si el paquete prohíbe elegir la persistencia y la DEC ya nombra la superficie, usá esa superficie y no el motor. Si prohíbe elegirla y no hay superficie, `BLOQUEO`.
- Máscara `corto` o `no`: `NO ENTRA`, aunque la operación se llame `build-mvp`.

## Qué no es una T

- Un segundo objetivo. `BLOQUEO`. No lo numeres como T.
- Investigación, definir el enfoque, dejar la base. Hecho que falta: `HUECOS`. Gusto o puerta de un solo sentido: `BLOQUEO`.
- Reabrir un contrato. La T usa la entidad, el estado o el mensaje ya lockeados. No hay T de modelar.
- Relleno para llegar a 2 T. Polish, rename o dejar listo, sin AC: no existe.
- Recorte por difícil. No existe v1, hardcodeado por ahora, ni la voz de verdad en otra ola. Si el AC no entra en los límites: `BLOQUEO`, diciendo qué límite chocó.
- Una T para arreglar la pieza. Si el criterio ya se puede fallar y la pieza no lo cumple, no sumás trabajo: `references/retome.md`.

## Tamaño del plan

| Lo que ves | Qué devolvés |
|---|---|
| Una sola pieza, sin dependencia | `NO ENTRA`. Control anota T-01. |
| Dos piezas y una depende de la otra, aunque el tamaño diga `chica` | Plan mínimo: una ola, dos T, la segunda con `depende`. |
| Más de 3 T que de verdad cierran AC | Otra ola. No una T gigante. |
| AC que no entra sin pasar un límite | `FUERA DEL PLAN`. No una ola extra. |
| Una T cuyo criterio junta dos hechos que no se observan juntos | Dos T. |
