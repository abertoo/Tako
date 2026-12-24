Leé este archivo al elegir MODO, o cuando la etiqueta del paquete no coincide con lo que sigue sin lockear.

El modo no es un gusto. Sale de qué tiene que quedar cerrado para que nadie invente al construir.

| Sin lockear | Modo | Fichas |
|---|---|---|
| Entidad, campos, quién ve, mensaje entre piezas | `datos` | entidad. api si un AC dispara un trabajo |
| Cómo se ve y los estados de una pantalla cuyo dato ya está lockeado | `ui` | pantalla. estado suelto solo si la pantalla ya existe y se lockea un estado |
| Qué pieza habla con cuál y qué no cruza | `sistema` | api de límite: quién llama, qué esconde, qué error deja abierto |
| Dos o más filas | `mixto` | las que correspondan, en el orden de abajo |

Orden del mixto: datos, después sistema, después ui.

Ese orden existe porque la pantalla dibujada primero pide campos que ningún AC nombró. El dato fija qué existe. El sistema fija qué no cruza. La pantalla muestra eso.

Si el paquete dice `ui` y hay una entidad sin contrato, el modo es `mixto`. Anotalo como DEC de corrección del modo.

Qué no cambia el modo:

- `sistema` no es rediseñar el Objeto financiero. Es el límite entre piezas. Si ya hay tokens, se citan.
- Una pantalla chica no obliga a emitir tres capas. Dato y límite ya lockeados: modo `ui`.

Antes de inventar una entidad, un campo o un token, mirá LEE y las DEC. Si ya está, citá el id. No la reescribas.

La operación no elige el modo. Elige el recorte: slice, delta o contrato entero. Eso está en `references/autonomia.md`.

La ficha api existe cuando un AC dispara un trabajo con entrada, error o repetición (registrar, cargar, corregir). Una ficha por trabajo. No inventes una segunda api, una cola ni un servicio. Si nadie dispara nada y el dato ya está lockeado, no abras api.
