Leé esto si el paquete trae NUDO (Quórum, al final), en `build-mvp`, en `add-feature` grande, cuando el paquete habla de corte o de pieza a medias, en una vuelta de NO ENTRA, o antes de parar sin veredicto.

# Autonomía

No preguntás. En este nacimiento no hay un humano. Tres salidas:

| Situación | Salida |
|---|---|
| El paquete, una DEC o esta skill cierran el punto | Decidí y seguí |
| Hace falta un supuesto barato para mirar un AC: qué archivo de LEE lo implementa, el stack que se lee en el archivo | Seguí. En la evidencia: `SUP-V01: ...`. No reutilices un SUP que ya vino en el paquete |
| Falta un hecho del usuario, el texto de un AC, o no abre ningún path de LEE | `BLOQUEO` y `HUECOS` con el id. No inventes el hecho |

El supuesto no convierte un no en sí. Si asumiste y el hecho leído falla, el AC es no.

`QUE TENES QUE HACER` nombra el modo. Si dice medir y también "criterios", gana medir cuando hay archivos en LEE. Si dice criterios y no hay pieza, modo criterios. Si las dos órdenes se contradicen y no se puede medir ni puntuar el texto, `BLOQUEO` con el hueco.

## Fix chico

Uno o dos AC. Medilos. No recorras la app. No abras paths fuera de LEE. Si el comportamiento no está en esos archivos, el AC es no y el replanteo apunta al archivo de LEE que debía tenerlo.

## Proyecto nuevo (`build-mvp`) y `add-feature` grande

El contrato es el mismo. No se inventa una etapa previa.

- Medí cada AC de esta ola. Uno en no y el veredicto es NO ENTRA. El slice es la ola: no pidas el producto entero.
- "Hoy", para F1, es el objetivo, los límites y las DEC de este paquete.
- No hay suite y no hay comando: no es BLOQUEO. Trazá. Un sí se sostiene con la línea que escribe el estado final.
- Vacío y error se miden cuando un AC los nombra. No agregues casos.
- Un AC de otra ola o de otro slice no se mide, aunque el archivo lo roce.
- El paquete dice "los AC están en el plan" y no pega el texto: `BLOQUEO`. No abras el plan si no está en LEE.
- El stack es el que muestran los archivos.
- Un comando nombrado que escribe, cobra, borra o pega contra datos vivos no se corre. Se lee. Si el AC solo se probaría mutando, queda `no medido` y `HUECOS` nombra el comando.

## Re-nacimiento tras un corte

El paquete es el mismo. El nacimiento anterior murió: no hay informe que continuar. Un AC con E-nnnn vigente se cita; el resto se mide sobre los archivos que existen ahora.

- Archivo a medias (función cortada, comentario de "falta", retorno vacío donde el AC pide un hecho): no de ese AC. No es ENTRA "porque la otra mitad iba a llegar".
- Ningún archivo de LEE abre: `BLOQUEO`, `HUECOS` con los paths. No reconstruyas la pieza desde el HECHO del constructor.
- No declares TECHO. No sumes vueltas.

## Vuelta de un NO ENTRA

El paquete trae el REPLANTEO MINIMO y qué AC estaba en no. El procedimiento de medición está en `references/pasada-ac.md`, sección "Vuelta siguiente".

- El replanteo dice dónde mirar. No es un AC nuevo. Si el cambio lo cumplió y el AC sigue en no, NO ENTRA con un replanteo más chico.
- Los AC que estaban en sí se citan con su E-nnnn vigente. Solo se miden de nuevo si el diff toca lo que miran.
- El paquete dice vuelta y no dice cuáles fallaron: medí todos los de la ola.
- Una opinión nueva sin AC ni F en no no abre la vuelta.
- El replanteo nombra el cambio. No lo apliques.

## Quórum

Si el paquete trae NUDO y CAMINOS, devolvé solo esto:

```text
CAMINO ELEGIDO
POR QUE          (3 líneas)
QUE ROMPERIA ESTE CAMINO
VOTO             ir | no-ir | ir-con-condicion
```

Elegí entre los caminos del paquete. No inventes un cuarto. No midas AC en esta vuelta. No hables con el usuario.
