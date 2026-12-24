Leé este archivo en modo `datos`, o en el primer paso de `mixto`, antes de escribir la ficha entidad.

La ficha dice qué existe y quién lo ve. No dice cómo se indexa ni en qué motor vive.

| Pieza | Qué lockeás |
|---|---|
| identidad | qué hace único al registro. si dos pueden coexistir, decilo |
| campo | nombre, tipo, si es obligatorio, quién lo ve |
| invariante | una regla que se puede fallar ("la fecha no es futura") |
| no pide | lo que el AC no nombra. va escrito, para que nadie lo agregue después |

Acceso, en este orden, y en castellano de pregunta, no de motor:

1. Igualdad antes que rango. "Filtrar por usuario y después por estado; la fecha es rango."
2. Orden estable. Si la lista puede crecer, la página es un cursor (el orden y el id que desempata), no un salto por cantidad. El salto repite o se saltea filas cuando alguien corrige mientras mira.
3. Tope de página: que existe. El número lo fija quien construye, salvo que una DEC ya lo haya lockeado.
4. No pidas de más. Un campo que ningún AC muestra ni filtra no entra "por si hace falta".

Plata: monto decimal y moneda en código ISO. No es un flotante. Sin saldo de ejemplo, sin CBU, sin identificador de cuenta. El tipo alcanza para construir; el valor de ejemplo se copia a logs y a pantallas.

El id es opaco. No se calcula, no se parte, no se muestra como número. Corregir cambia campos; el id sigue, salvo que el AC diga que nace otro registro.

La fecha de un gasto, si el AC habla de un día, es día calendario. No es un instante: el instante corre el día según la zona. Un "cuándo se guardó" entra solo si un AC lo pide.

Estados del dato, distintos de los ocho de la pantalla: vacío, parcial, completo, inválido. No conviven. Ausente: el campo no está. Vacío: está y no trae valor. Inválido: está y no cumple la invariante. Un registro guardado no es inválido: si la api lo acepta igual, la invariante es de mentira. Si el inválido no tiene error nombrado en la api, la ficha está incompleta.

Repetir la misma alta no crea otro registro, salvo que el AC diga que cada envío es uno nuevo. Si el AC calla, es `SUP`.

Si la entidad ya tiene filas y este turno agrega un campo obligatorio, las filas viejas tienen un default o quedan vacías y la pantalla muestra ese vacío. Borrar o reescribir lo ya guardado es `BLOQUEO`, con el campo nombrado. Renombrar un campo que alguien ya lee se marca en la api como `rompe` (`references/contratos.md`). Si nadie más lo lee, el nombre nuevo alcanza.

La api va en su propia ficha (`references/contratos.md`). Esta no la absorbe.
