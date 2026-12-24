Leé este archivo en modo `sistema`, en el paso medio de `mixto`, o cuando una pantalla va a fijar tipo, espacio o color y eso no está en una DEC.

Si ya hay un sistema lockeado, una línea que cita la DEC alcanza. No abras otro. Color, tipo y espacio se escriben solo si este turno los va a lockear. Un límite entre piezas no abre una paleta.

## Límite

La ficha api (`references/contratos.md`) es el límite: un trabajo que un AC dispara, con entrada, error o repetición. Una ficha por trabajo. No inventes una segunda api, una cola ni un servicio. Si nadie dispara nada, no abras api.

- Un trabajo por ficha. Alta, baja y modificación "por si" no entran si el AC no las pide.
- Lo que cruza tiene un nombre que la pantalla puede actuar: reintentar, corregir, volver. El error del motor no cruza.
- No partas el trabajo en servicios, colas ni capas para crecer. El tamaño es el del AC.
- No nombres motor, framework ni carpeta.
- Si LEE ya muestra el límite, citá ese. No le pongas otro al lado.

## Color

Tres capas, de adentro hacia afuera: el primitivo es del Objeto financiero y no se reescribe; el semántico es el rol (`superficie`, `texto`, `acento`, `destructivo`); el componente usa el rol, no un color suelto.

Sin paleta lockeada: si ningún AC depende del color, no hay hex y no hay DEC de color. Si depende, HUECO hacia Sistema visual. No elijas una paleta para salir del paso.

El acento no se reparte en todo lo que se puede tocar. DEC corta: `acento reservado a: …`. Es un chequeo de uso, no un permiso para pintar.

## Tipo y espacio

Tipo: a lo sumo 4 tamaños y 2 pesos. Cuerpo en 16, interlineado cerca de 1,5. Si el sistema lockeado ya trae más, se cita y no se le inventa un peso nuevo.

Espacio, conjunto corto: 4, 8, 16, 24, 32, 48, 64. Lo que cae afuera se escribe como excepción o no se usa.

Excepciones que no son múltiplo de 4, y solo con destino dicho en el paquete:

| Destino | Mínimo |
|---|---|
| toque, mobile | 44 pt / 48 dp |
| puntero, web | 24 px |

Si el paquete no dice mobile ni web, no asumas mobile para usar el mínimo de toque. Si ningún AC depende de ese mínimo, dejá un `SUP` y no escribas el número (`references/autonomia.md`). Si un AC es inobservable sin el destino, el hueco es ese AC.

## Control

Prioridad cuando varios estados coinciden: disabled, después loading, después active, después focus, después hover, después default. El loading de una acción bloquea el segundo envío.

Disabled es un estado con nombre, no un fundido plano. El contraste del disabled está en `references/ui.md`.

Una pantalla, una primaria. El sistema no crea un segundo estilo de primaria para "la otra acción importante".

Default, hover, foco y carga no cambian el tamaño del control. El área de toque puede ser más grande que el dibujo; las áreas no se solapan (`references/ui.md`).
