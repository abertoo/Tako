Leé esto cuando la pieza de LEE ya está abierta. Una fila entra al contrato solo si la viste fallar en un archivo de este turno.

# Controles

Propiedades, no stack. El nombre de la librería o del framework no importa. Si el trigger no está en la lista de abajo, no completes las otras filas "para cubrir".

Severidad de partida. Bajala solo si esta entrada no toca plata, dato de una persona, sesión o permiso. No la bajes para que el cierre pase.

Un flag, un argumento o un valor por defecto que salta la fila es la fila faltante. La rama que sí chequea no la salva.

## Permisos

El trigger es `permisos`, o la entrada recibe un id de cuenta, movimiento, comprobante, exportación o archivo.

| Qué tiene que ser verdad | Si falta |
|---|---|
| Cada operación (leer, crear, cambiar, borrar, exportar) comprueba en el servidor que el objeto es de la persona de la sesión, o del rol que el contrato define. | `alta` |
| El id que manda el cliente no elige al dueño. La sesión sí. | `alta` |
| La comprobación del servidor sigue presente aunque la pantalla esconda el botón, filtre sola o use un id opaco. | `alta` |
| Un camino de rol (soporte, admin) comprueba el rol en el servidor, no un campo del body. | `alta` |
| La credencial que usa esta entrada no puede más que la operación. Una clave de servicio en el cliente, o un token que mueve cualquier cuenta, es la fila faltante. | `alta` |

Horizontal (otra persona) y vertical (un rol que no tiene) se escriben igual: falta el dueño o el rol en el servidor. No hace falta el procedimiento para demostrarlo.

Si esta pieza arma un path con el pedido (export, comprobante, archivo subido), el path no sale del directorio del objeto y el dueño se comprueba igual. Si sale, `alta`.

Si esta pieza acepta un archivo: hay tope de tamaño en el servidor y la lista de tipos es blanca. Sin tope, `media`. Si el archivo guardado se lee como el de otra persona o se ejecuta, `alta`. El número del tope lo dice el criterio; si el criterio calla, alcanza con que el tope exista del lado servidor.

## Auth

El trigger es `auth`, o esta tarea toca login, sesión, refresh, reset o el alta de una cuenta.

| Qué tiene que ser verdad | Si falta |
|---|---|
| Login y reset tienen tope de intentos en el servidor, no solo en la cookie. | `media` ( `alta` si por ahí se llega a plata o a un reset de destino de cobro) |
| La contraseña se guarda con un hash lento. MD5, SHA-1 o SHA-256 pelado no sirven para contraseñas. Un hash rápido de un archivo no entra en esta fila. | `alta` |
| El logout invalida la sesión o el refresh en el servidor. Borrar la cookie del cliente no alcanza. | `alta` si esa sesión abre plata o datos; si no, `media` |
| El token de acceso no vive en `localStorage` ni `sessionStorage`. Si tiene que sobrevivir una recarga, es cookie `httpOnly` y `Secure`, con `SameSite` o un control equivalente contra pedidos cruzados. | `alta` |
| Se verifica la firma y la expiración, con el algoritmo fijo. Un decode que no verifica la firma acepta cualquiera. | `alta` |
| Login, alta y reset responden igual exista o no la cuenta. | `media` |
| El token de reset es de un uso y vence. | `alta` si permite tomar la cuenta |
| El log de auth no lleva contraseña, token ni código. | `alta` |
| Si el chequeo de sesión o de firma falla, la operación no sigue. | `alta` |

No elijas entre sesión, token o proveedor. Si el contrato ya lockeó el mecanismo, revisá que cumpla estas propiedades. Un token de acceso que dura días y abre plata es `alta` aunque el mecanismo lo recomiende. No uses una duración mágica como ley. No exijas el modo más estricto de la cookie en todas: alcanza el control equivalente.

No pidas un segundo factor si ningún criterio ni decisión lo pide. El hueco de producto no se disfraza de hallazgo.

## Secretos

El trigger es `secretos`, o en la pieza hay una clave, un token, una contraseña o una cadena de conexión.

| Qué tiene que ser verdad | Si falta |
|---|---|
| No hay clave privada, token de acceso, secreto de pagos en vivo ni contraseña de una conexión en el árbol, el cliente o un log. | `alta` |
| Si falta la variable, el proceso no arranca. Un literal de respaldo es el secreto. | `alta` |
| Un ejemplo obvio (`changeme`, `example`, ceros) en un test o en un `.env.example` no es hallazgo. Una clave que parece de un entorno vivo, aunque esté en un test, sí. | `alta` |
| El contrato no reproduce el valor. Dice el tipo y `archivo:línea`. | `alta` si lo pegás vos |

Tipos que alcanzan para nombrar el hallazgo, sin buscar el formato: bloque de clave privada, clave de cloud, token de repositorio, token de un chat, secreto de pagos, clave dentro de una URL o de una cadena de conexión, token de sesión pegado en el cliente.

Si el valor parece de un entorno vivo, la mitigación es sacarlo del árbol y rotarlo en el entorno. No se pega. `Cambia alcance: no`.

## Dinero en el flujo

El detalle de dato financiero y embajadores está en `dinero-pii.md`. Acá, el flujo:

| Qué tiene que ser verdad | Si falta |
|---|---|
| Monto y destino de un movimiento salen del registro del servidor atado a la sesión, salvo que el criterio diga que la persona elige el monto. En ese caso hay un tope del lado del servidor, independiente de lo que diga un texto. | `alta` |
| Si esta pieza otorga un plan, un cupo o un derecho pago, sale del registro del servidor del pago, no de un campo del cliente. | `alta` |
| No se puede marcar pago, transferencia o cobro saltando el paso que el contrato define. | `alta` |
| Un lote no es infinito si el criterio no pidió un lote sin techo. | `media` |
| El tope de saldo y el débito son una sola operación del servidor. Dos pedidos a la vez no gastan dos veces el mismo saldo. Una fila repetida que no mueve plata no es hallazgo. | `alta` si esta tarea implementa el cobro o la transferencia |
| Si el chequeo de saldo, de tope o de dueño falla, el movimiento no se hace. | `alta` |

## Inyección e integridad

Solo si esta pieza arma una consulta, un comando, un path, deserializa un blob o pide una URL que viene del usuario. Si no, no escribas la fila.

| Qué tiene que ser verdad | Si falta |
|---|---|
| Los datos van separados del texto de la consulta. | `alta` si el camino toca cuentas, auth o plata |
| No hay un shell con texto del usuario. | `alta` |
| No se reconstruye un objeto vivo desde un blob que manda el cliente. | `alta` |
| Una URL que fetchea el servidor tiene esquema permitido y no apunta a la red interna ni a la metadata del entorno. | `alta` |
| La salida que vuelve al browser no interpreta como código el texto de un movimiento, una categoría o el nombre de una persona. | `media` ( `alta` si por ahí se roba la sesión) |

## Superficie

| Qué tiene que ser verdad | Si falta |
|---|---|
| Debug y stack trace no salen en la respuesta que ve la persona. | `media` ( `alta` si el error trae consulta, secreto o dato de otro) |
| Un origen comodín con credenciales, en una pieza que autentica al browser. | `alta` |

No lists el bind de un puerto ni la falta de un encabezado suelto. No hay camino de abuso en esta pieza.
