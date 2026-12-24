Cuándo leerlo: después del borrador de AC, antes de emitir, si algún criterio toca un número, una lista, un texto, una ausencia visible, una acción que puede repetirse, o un comportamiento que la persona ya ve y esta tarea reemplaza.

# Bordes

El camino feliz casi siempre está en el pedido. El fallo suele estar en el borde que nadie escribió. Si todos los AC son el caso lindo, falta este paso: un contrato sin rango no está “cerrado”, está ciego.

No emitas una tabla de cobertura. Cada borde que aplica termina en un solo lugar:

| La respuesta | Dónde va |
|---|---|
| Ya está en el paquete o en LEE | Un AC, o un renglón más del AC que ya tenías |
| Es barata de revertir | SUP, con “Si está mal” |
| Es un hecho del usuario | HUECO (entra en el tope de 3) |
| No aplica | No se menciona. El motivo lo recordás vos; el contrato no lleva “N/A” |

La convención de un monto (sección Plata) no cae en la fila HUECO. Va escrita en el AC.

Preguntá solo las filas cuya forma aparece en el AC. Un texto puro no se pregunta por overflow. Si la operación reemplaza algo que la persona ya ve, preguntá también la última fila.

| Forma del AC | Pregunta |
|---|---|
| Número, umbral, tope | ¿Qué pasa justo en el mínimo, en el máximo, y un paso a cada lado? |
| Número que se redondea o se suma | ¿Dónde se pierde precisión, se desborda o se define el redondeo? |
| Lista o conjunto | ¿Qué pasa con vacío, con uno solo, y con dos ítems iguales que se tocan? |
| Lista que se ordena | Si dos ítems empatan, ¿el orden está dicho y es estable? |
| Texto | ¿La igualdad y el largo son los del usuario (lo que lee) o los de bytes? |
| Algo que puede correr de nuevo | ¿Correrlo dos veces sobre lo mismo cambia el resultado o no? |
| Algo que puede cortarse o ir en paralelo | ¿Qué queda garantizado si se interrumpe o si dos corren juntos? |
| Comportamiento que la persona ya ve y esta tarea cambia | ¿Qué de lo visible sigue igual, y qué queda reemplazado? No dejes las dos verdades vigentes. |

## Must-not

Una pasada, después de los bordes. Para cada REQ: ¿en qué se convierte esto, en silencio, que el pedido no querría y ningún AC prohíbe?

Quedate solo con lo que cambia el producto para la persona:

- promete algo que, según el paquete, el producto no hace;
- le saca la salida o decide por ella;
- pide o muestra un dato que el pedido no pidió.

Tirá la higiene de ingeniería (“no tira excepción”, “no muta la entrada”): si importa, ya está en la tabla de arriba. No acunes ítems de ataque genérico (inyección, secretos, permisos): los ve el guardián si el trigger corresponde. Un must-not de producto que sí se puede observar se escribe como AC negativo. Si no se puede observar sin un gusto del usuario, es hueco.

## Plata, cuando el AC es un número de dinero

No es otro oficio: es la fila de número. Si el paquete ya cerró período, cero, signo o moneda, se obedece. Si no lo cerró, no es un hueco: el AC lo deja escrito, y G0 lo puede rechazar.

- Período: el que el paquete dice. Si no dice ninguno, el AC dice mes calendario en curso.
- Cero: sin importes, el total que se muestra es 0. También el total que da cero porque los importes se cancelan, si el objetivo es un neto que el paquete sí pidió.
- Signo: se conserva. Ingreso y egreso no se mezclan en un neto. La palabra “total” sola no pide un neto. Neto solo si el paquete dice neto, saldo único, o que se resten.
- Moneda: una sola, la que cada importe ya trae. No le pongas nombre y no preguntes cuál.

Si el objetivo no es un monto, no copies estas cuatro.
