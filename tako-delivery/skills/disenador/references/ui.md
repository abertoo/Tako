Leé este archivo en modo `ui`, o en el último paso de `mixto`, al escribir la ficha pantalla. Cómo cae cada regla en una línea está en `references/criterio-visual.md`.

Si dos reglas chocan, gana la de más arriba.

| Orden | Qué protege |
|---|---|
| 1 accesibilidad | se puede percibir y operar sin adivinar el color |
| 2 toque | el mínimo del destino, si el destino está dicho (`references/sistema.md`) |
| 3 jerarquía | una ancla, una primaria |
| 4 formulario | el error y la etiqueta están donde se corrige |
| 5 navegación | pocos destinos, uno por vez |

## Accesibilidad

- Texto 4,5:1. UI, foco y lo que no es texto: 3:1. El disabled también llega a 3:1 con un token apagado, no con una opacidad fija.
- El foco se ve. El color no es el único canal: hay texto, forma o posición.
- Etiqueta visible. El placeholder no es el nombre del campo.
- Icono suelto: tiene nombre. El dibujo puede ser más chico que el área de toque; las áreas no se solapan. No uses emoji como icono de estructura. Una sola familia.
- Montos en cifras de ancho parejo, para que los decimales alineen.
- El texto envuelve antes de truncarse. El cuerpo mide entre 35 y 75 caracteres por línea. Si hay que truncar, queda forma de leer el resto (eso es el estado texto largo de `references/contratos.md`).
- Safe area solo si el destino es mobile. Sin destino, no la inventes.
- Si el paquete dice que hay tema claro y oscuro, el par de contraste existe para los dos. Si no lo dice, no abras un tema. No inviertas un bloque en el medio de la pantalla.

## Jerarquía y formulario

La primera vista es la tarea del AC. Una herramienta de uso seguido es densa, quieta y se escanea. No la abras con una portada, un titular vago ni una tarjeta adentro de otra. La tarjeta existe si la elevación separa dos niveles. Una fila de tres iguales no es la tarea. La carga de una lista tiene la forma del poblado. Sin tokens, no hay color nuevo (`references/sistema.md`).

Una ancla visual por pantalla. Una primaria, con verbo y objeto: la forma de la frase está en `references/contratos.md`. Lo que navega dice el destino; "clic acá" no es un destino.

El error queda junto al campo que lo causa, nombra ese campo, dice el problema y el camino. Un aviso suelto no alcanza. Al aparecer, el error se anuncia. Un éxito espera: no corta lo que la persona está haciendo.

La primaria de un envío, mientras carga, no acepta otro toque. Default, hover, foco y carga no cambian el tamaño del control.

Un dato que este flujo ya tiene se muestra. No se vuelve a pedir.

Una capa que tapa (confirmación, un error que ocupa la vista) mantiene el foco adentro, se cierra con una acción explícita, y al cerrar el foco vuelve al control que la abrió. Lo que se puede operar no se esconde.

Si la única forma de hacer algo es arrastrar, falta una acción de un toque. Sin destino dicho, no diseñes un gesto que solo existe al pasar el mouse.

Al agrandar el texto, la primaria y el error siguen visibles.

Una navegación inferior tiene a lo sumo 5 destinos.

## Gráfico

Solo si un AC lo pide. El tipo sale de la pregunta (comparar, ver una parte, ver un cambio en el tiempo), no de un catálogo. Lleva leyenda, no depende solo del color, tiene vacío y error con reintento, y un texto que dice qué muestra. No elijas librería.
