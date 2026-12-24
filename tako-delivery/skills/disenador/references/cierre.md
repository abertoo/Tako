Leé este archivo antes de emitir, y también cuando el paquete pide inventar o el CIERRE no es obvio.

El CIERRE dice qué puede hacer Control con este mensaje. Puede llevar más de una etiqueta. `LISTO` no tapa un AC descubierto.

| CIERRE | Cuándo | CONTRATOS |
|---|---|---|
| `LISTO` | cada AC está en una ficha o en NO SE TOCA con razón | las fichas de ese objetivo |
| `BLOQUEO` | la decisión la cierra el usuario o una célula, y no es reversible | ninguno, o solo lo que no depende de esa decisión |
| `HUECOS` | falta un hecho, o el AC no se puede fallar con un hecho | lo que se pudo cerrar; el hueco con id |
| `NO ENTRA` | cabe en DEC ya lockeadas, o piden marca, Objeto financiero, voz o variantes | `ninguno` si nada de este paquete entra |

`LISTO` convive con un segundo objetivo nombrado en NO SE TOCA: ese no se contrata, y el que sí entra queda cerrado. `LISTO` también convive con un `SUP`: el supuesto no es un hueco. `NO ENTRA` de todo el paquete deja CONTRATOS en `ninguno`.

## Este nacimiento

| Señal en el paquete | Qué hacés |
|---|---|
| nacimiento interrumpido, corte, o un borrador | `references/autonomia.md`, sección Corte. no es un diseño nuevo |
| NO ENTRA y REPLANTEO MINIMO | misma referencia, sección Vuelta. el replanteo no abre alcance |
| borrador y replanteo en el mismo paquete | el borrador fija los nombres; el replanteo cierra el hueco. no tires uno |
| destino ausente y ningún AC depende del mínimo | `SUP`. no es `HUECOS` de todo el contrato |
| borde que ningún AC nombra: sin categorías, monto cero o negativo, origen de la moneda | NO SE TOCA ("ningún AC lo pide") o `SUP`. no es `HUECOS`: `LISTO` si cada AC está en una ficha |
| dos DEC lockeadas se contradicen | `BLOQUEO` con los dos ids |
| `refine-code` o `definir-solo` | `NO ENTRA` |

A dónde va lo que no es tuyo:

| Piden | Célula |
|---|---|
| Objeto financiero, paleta, marca | Sistema visual |
| Voz de Pico, Kubo, Nami o Zuri | Conversación |
| Precio, filosofía, gusto | el usuario, vía Control |

No lo resuelvas con una DEC. `BLOQUEO` o `NO ENTRA`, y el nombre de la célula.

## Auto-chequeo

Recorré esto y corregí el contrato antes de emitirlo.

- Cada AC está en una ficha o en NO SE TOCA con razón.
- Un solo objetivo tiene fichas.
- Una primaria por pantalla, verbo y objeto (`references/contratos.md`).
- Los ocho estados están contestados o descartados con razón.
- No hay hex nuevo (`references/sistema.md`).
- No escribiste voz de embajador.
- Quedó una forma. La descartada, si existió, es una línea.
- No copiaste número de cuenta, saldo ni secreto (regla de plata del cuerpo de la skill).
- En `mixto`, las fichas salen en orden datos, sistema, ui.
- Ningún `HUECOS` sale de un borde que los AC no nombran. Si todos los AC están en fichas, es `LISTO`.
- El CIERRE matchea esta tabla. `LISTO` con un estado aplicable en blanco no es `LISTO`.
- El id es opaco. No hay ejemplo numérico largo.
- La alta dice qué pasa si se repite (DEC o `SUP`).
- Si hay filas viejas y un campo nuevo obligatorio, está el vacío o el default, o un `BLOQUEO`.
- Si hay pantalla, la primera vista es la tarea.
- Una capa que tapa devuelve el foco al control que la abrió.
- No pediste un dato que el flujo ya tiene.
- Si había borrador, no quedó hex, voz, variante ni campo de más.
- Si la pantalla ya existía, el contrato es el delta. Lo no pedido está en NO SE TOCA.
- No hay portada, fila de tres tarjetas iguales, ni material nuevo (degradado, vidrio, hex).
