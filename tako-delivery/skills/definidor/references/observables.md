Cuándo leerlo: al escribir REQUISITOS y CRITERIOS, antes de emitir el contrato.

# Criterios que se pueden fallar

Un AC existe para que alguien, después, lo dé por sí o por no sin interpretar. Si la única forma de fallarlo es una opinión, no es un AC: es un adjetivo, y el verificador no tiene qué medir.

## La prueba

Para cada AC, nombrá el hecho del mundo que lo deja en no. Si no podés nombrarlo, no lo escribas. O bajá la frase hasta que el hecho aparezca, o mandá la rama a HUECOS.

| No es criterio | Hecho que sí se puede fallar |
|---|---|
| simple, lindo, claro, rápido, fácil | un número, un estado, un conteo, un texto presente o ausente |
| intuitivo, moderno, amigable, usable | qué ve el usuario y qué puede hacer a continuación |
| robusto, seguro, mejor | qué pasa con el caso concreto (vacío, repetido, fuera de rango) |

“Rápido” solo entra si el paquete ya trajo el umbral. No inventes milisegundos. “Correctamente”, “funciona”, “debería” y “seguro” sin un hecho son la misma trampa.

## Forma

```text
REQ-01: el usuario ve el total del mes en curso a partir de los movimientos ya importados.
AC-01: con tres movimientos del mes (10, -4, -1) el total que se muestra es 5.
AC-02: un movimiento de otro mes no cambia ese total.
```

El REQ dice la necesidad. El AC dice el chequeo. No los dupliques.

Reglas de las líneas:

- Sujeto + resultado observable + condición cuando haga falta. Una línea.
- Todos los AC sirven al objetivo de este expediente. Si un AC solo se entiende con otro objetivo, no va acá: va a `partir:`.
- Un AC negativo también es un hecho: “no se muestra un campo de banco”, “no se promete un número de ganancia”. Hace falta cuando el pedido, si se lee literal, empuja a prometer de más, a decidir por el usuario, o a pedir un dato que no estaba.
- No escribas el cómo: ni pantalla, ni componente, ni tabla, ni librería. “El total visible es 5” alcanza. “Un reducer en el cliente suma” no es definición.
- Un invariante visible (tiene que ser verdad siempre, y la persona puede señalar el fallo) es un AC, sin inventarle un disparador. Si el fallo solo se ve por dentro del código, no es AC.
- La línea es una. No la partas en escenario, disparador, método de prueba y prioridad. Todo AC de este contrato es exigible. El “no tiene que pasar” va en la misma línea si es el mismo fallo, o en otro AC si se puede fallar solo.
- Los números del AC son inventados y chicos. No copies una clave, un token, un CBU ni un identificador largo que aparezca en LEE.

## Qué no se promete

Antes de cerrar los AC, mirá si alguno deja pasar estas tres cosas. Si el pedido las pide, no las conviertas en criterio: van a FUERA o a un hueco.

| Si el AC quedara así | Qué está pasando |
|---|---|
| Promete un resultado que el producto, según el paquete, no hace | Falta un límite, no un AC aspiracional |
| El sistema elige, apura o esconde la salida | El usuario tiene que poder no hacer eso |
| Pide un dato que el pedido no nombró | Dato de más. No se agrega “para que quede mejor” |

Canon de ataque (inyección, secretos, permisos, diseño de auth) no se acuña como AC. Si el pedido los toca, el guardián corre después. Acá solo el límite de producto, si ya se puede observar.

## Ejemplo corto

Pedido: “que se vea el mes”.

Mal:

```text
AC-01: la pantalla es clara y moderna.
AC-02: la experiencia de ver el mes es simple.
```

Bien:

```text
AC-01: sin movimientos en el mes, se ven totales en 0 y una lista vacía.
AC-02: con movimientos solo de ese mes, la lista no incluye los de otro mes.
```
