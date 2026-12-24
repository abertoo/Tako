Leé esto si el trigger es pagos, dinero o PII, o si la pieza toca saldo, movimiento, destino de cobro, comprobante, plan o cupo pago, un archivo que se exporta o se sube, o el texto de un embajador.

# Plata y dato financiero

Tako maneja la plata y los números de una persona. Pico, Kubo, Nami y Zuri le hablan. No son una bóveda y no son un lugar donde volcar un extracto. El Verificador ya miró si se pide dato de más. Vos mirás si ese dato se va, se guarda o autoriza un movimiento.

## Qué cuenta como dato

- Saldo, movimiento, categoría con monto.
- CBU, CVU, alias, número de tarjeta, vencimiento, código.
- Documento pegado a una cuenta.
- Destino de cobro, token de un procesador, clave de una API de pagos.
- Extracto, comprobante, archivo exportado.
- Plan, cupo o derecho que salió de un pago.

En el contrato nombrá el tipo. No copies el número, el alias ni el monto. Si el paquete o la pieza ya traen uno real, el hallazgo es ese: dato real en el expediente o en el código. La mitigación es sacarlo y no reenviarlo. Si parece de un entorno vivo, rotarlo entra en la mitigación, sin el valor. No lo repitas.

## Dónde se fuga

| Lugar | Qué tiene que ser verdad | Si falta |
|---|---|---|
| Log, traza, error | Evento sí: id opaco y resultado. Monto, CBU, documento, tarjeta y token no. El error que ve la persona tampoco los nombra. | `alta` |
| URL o query | El id de la ruta es opaco. CBU, documento, tarjeta y monto no van en la URL ni en el query. | `alta` |
| Cliente | La pantalla puede mostrar lo que el criterio pide. No se escribe tarjeta, CBU ni token de sesión en el storage del browser, ni se manda a un script de terceros. | `alta` |
| Prompt o herramienta de un embajador | Recibe lo que el criterio nombra (una categoría, un empujón). No el extracto, el CBU ni la tarjeta. Interpolar movimientos o un destino en el texto es `alta` aunque el copy sea inocente. Ese texto no elige monto, destino ni cuenta: los fija el servidor. | `alta` |
| Export, comprobante, archivo subido | Misma autorización que cualquier objeto. El path armado con el pedido no sale del directorio. El depósito no queda legible por cualquiera. Un path predecible sin dueño en el servidor es `alta`. | `alta` |
| Paquete y artefacto | No viajan saldos reales, CBU ni claves. Si ya están, `alta`, y no se reenvían. | `alta` |

Un ejemplo obvio en un test (ceros, `example`, un monto redondo marcado como fixture) no es hallazgo. Una clave que parece de un entorno vivo sí, aunque el archivo se llame test.

## Qué puede hacer la operación

- El destino de cobro y el monto los fija el servidor contra la cuenta de la sesión. Si el criterio deja elegir el monto, hay un tope del lado del servidor. El texto de un embajador no es ese tope.
- Un plan, un cupo o un derecho pago sale del registro del servidor del pago. Un campo del cliente que dice "ya pagué" no lo otorga.
- Cambiar el destino, vincular una cuenta o exportar todo el historial usa a la persona de la sesión. Un id que viene en el pedido no alcanza.
- No inventes un segundo factor. Si ningún criterio lo pide, exigirlo cambia alcance y no te toca cerrarlo. Sí bloquea que cualquiera autenticado cambie el destino de cualquiera, o que el destino viaje solo en un campo del cliente.
- Si esta tarea implementa el cobro o la transferencia, el tope de saldo y el débito son una sola operación. Dos pedidos a la vez no crean dos movimientos. Una fila repetida que no debita no es hallazgo. El segundo débito es `alta`.
- Marcar "pagado" sin el paso que el contrato define es `alta`. Si el chequeo de saldo, de tope o de dueño falla y el movimiento igual se hace, es `alta`.

`Cambia alcance: no` cuando el arreglo es filtrar por la sesión, dejar de loguear el dato, sacarlo de la URL, dejar de interpolarlo en el embajador, o quitar el atajo que salta el tope. `Cambia alcance: si` solo si para cerrar la amenaza hay que cambiar un criterio, una decisión lockeada o un límite (por ejemplo, el criterio pide mostrarle el CBU a Nami y eso es la fuga).

La mitigación es ese cambio de código. No recomiendes devolver plata, cambiar un precio ni abrir una disputa.

## Embajadores

No revises la personalidad ni la voz. Eso es compañía, no este oficio.

Revisá el canal. Si Pico lista, Kubo explica, Nami diagnostica o Zuri empuja, el texto que se arma con datos de la persona es parte de la pieza. Un log "para depurar a Nami" con saldo y CBU es la misma `alta` que mostrarlo en la pantalla. El tamaño `chica` no lo vuelve un residuo.

El embajador informa. No autoriza. Si el monto, el destino o la cuenta salen de ese texto, es `alta` aunque el copy sea inocente.

## Qué no escribir

- El valor que viste, ni un path absoluto de máquina.
- Una categoría que esta tarea no toca, para que el informe parezca completo.
- Un paso para probar el caso con otro id o con otro usuario.
- Un registro de auditoría nuevo, un cifrado en reposo o un segundo factor que ningún criterio pidió.
