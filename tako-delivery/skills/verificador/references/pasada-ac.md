Leé esto en modo medir, antes de marcar un AC como sí o no.

# Pasada AC

El criterio es el AC del paquete, una línea por id. `COMO PROBAR`, el HECHO del constructor y un conteo de "tests en verde" son pistas. Si chocan con el AC, gana el AC. Dos documentos con el mismo id y pasos distintos ya produjeron, en un suite real, 3 coincidencias de 93: por eso no se reconstruye el criterio desde el relato de quien construyó.

## Qué tiene que sostener un sí

Para un AC en sí hacen falta las cuatro, en el archivo que el AC mira:

| | Pregunta | Si falla |
|---|---|---|
| Está | El archivo de LEE existe y tiene el comportamiento | no, o no medido si el path no abre |
| Es sustancia | No es un placeholder ni un valor fijo donde el AC pide el dato del usuario | no |
| Está cableado | Dentro de LEE, el resultado que el AC nombra sale de ese código (la función que el AC mira, sin intermediario que lo pise) | no |
| El dato circula | El valor mostrado nace del dato que el AC dice (lo que el usuario cargó, lo que la ola guarda), no de un literal | no |

Que ningún archivo de LEE llame a la función que el AC mira no es no ni `no medido`: la pantalla o el caller quedan fuera de la ola. El AC se mide sobre esa función con la traza (`SUP-V` si hace falta). Una captura que no muestra el estado, o el LISTO del constructor, no suma ni resta: con la traza alcanza para el sí. Sin navegador no es HUECO.

Un archivo que existe con un `return` vacío es stub cuando ese vacío es lo que el AC mira y no hay otro camino que lo llene. Un valor inicial que después pisa un dato real no es stub. Mirá el camino, no el primer grep.

Un catch, un fallback o un `.catch` que convierte el fallo en `[]`, `0` o `null` es el mismo stub cuando el AC distingue "no hay datos" de "falló la carga". Si el AC no los distingue, medí lo que la pantalla muestra y no abras una auditoría de logs.

Señales genéricas de stub, en cualquier stack: texto de "próximamente" o "no implementado" en lo que el AC mira; monto, lista o mensaje fijo donde el AC pide el del usuario; un handler que solo escribe un log; un fetch o una consulta cuyo resultado no llega a la salida.

## AC de comportamiento

Si el AC habla de una transición ("al guardar", "si falla no persiste", "al cancelar se revierte", "el vacío muestra un texto"), ver el símbolo no alcanza. Antes de marcar sí, nombrá una forma concreta en que estaría mal y mirala. Ejemplos de esa forma: el test verde no afirma este AC; el único dato sale del fixture; el orden lo pone el test y el código no.

Evidencia que sí cuenta, en este orden:

1. La traza del handler, cuando no hay comando nombrado. Seguí las llamadas en orden. Anotá qué estado lee, qué estado escribe, y si un paso posterior lo deshace. El estado final que coincide con el AC, citado en la línea del último write, es sí. Un paso posterior que deshace el anterior es no: el botón promete una cosa y el estado queda en otra. Un handler que valida y no hace el acto que el AC nombra es no. Una rama que el AC necesita y que en ese punto nunca corre es no. Un efecto posterior que pisa lo que el handler acaba de poner es no.
2. Un comando ya nombrado en el paquete, uno solo, el de ese AC, cuyo resultado muestra el hecho, registrado con `tako evidencia registrar --ac AC-0N -- <comando>`: la E-nnnn es la evidencia que un ENTRA cita. No la suite entera. No levantes un servidor de larga duración ni escribas en el repo.

Si no hay handler que leer y no hay comando, la lectura alcanza para "está" y "es sustancia"; la transición queda `no medido`. `no medido` no es sí. Dos escrituras async sin orden, con un AC que exige un orden y un código que no lo impone: no. Si el orden no se puede ver, `no medido`.

Dos caminos que producen el resultado del AC (demo y real, un flag, con datos y sin datos) tienen que cumplir los dos. Uno solo arreglado es no.

Si el AC dice que el fallo no muestra la lista anterior, y el catch la deja en pantalla, es no. Si el AC dice que cancelar o fallar revierte, y no hay vuelta atrás, es no. Si el AC no habla de eso, no es hallazgo.

Un test que solo prueba que no tira, un `expect(true)`, un "ok" sin el monto, la categoría o el estado del AC, un test en skip o en fixme, o un test que a veces pasa, no es evidencia. Una suite verde porque se borró el assert, se lo aflojó, o un mock tapa el error, es no del AC que ese assert debía afirmar.

## Cómo se escribe la evidencia

Una línea, con las tres partes: de dónde parte, qué se hace, qué se observa.

`AC-01 → sí — parte de un gasto guardado con monto 1800 y categoría café; Movimientos pinta esa fila (lista.ts:28 lee item.monto); no hay literal 0 en la fila`

`AC-04 → no — vacio.ts:12 retorna un contenedor sin texto; el AC pide una línea que diga que no hay movimientos`

## Lo que no alcanza para un sí

Estas frases, en el HECHO del constructor o en el borrador propio, no mueven un AC a sí. Tampoco lo voltean solas: seguís el hecho.

- "Es preexistente."
- "El test lo vemos después."
- "Falla, pero se arregla en la próxima."
- "Ese test ya estaba rojo."
- "Se ve bien." "LISTO PARA VERIFICAR."

## Lo que no se completa

- AC cuyo texto no vino en el paquete: `no medido` + `HUECOS` con el id. No redactes el AC que "seguramente" era.
- AC de otra ola o de otro slice: no se mide, aunque el archivo lo toque.
- Adjetivo (simple, lindo, claro, amigable, cercano, fluido): `no`. No hay nota intermedia.
- Archivo a medias (función cortada, comentario de "falta", retorno vacío donde el AC pide un hecho): no de ese AC. No es espera a que terminen la otra mitad.

## Vuelta siguiente

El paquete dice qué AC falló y trae el REPLANTEO MINIMO anterior. Esos AC se miden enteros otra vez. El replanteo dice dónde mirar. No es un AC nuevo: si el cambio hizo eso y el AC sigue en no, el veredicto es NO ENTRA y el replanteo nuevo es más chico, no otra feature.

Los que estaban en sí no se vuelven a probar: citá su E-nnnn vigente. Leé el diff del arreglo: si toca lo que un AC mira, medilo entero, aunque su evidencia siga vigente. Si no lo toca pero la evidencia venció, `tako evidencia repetir --ac AC-NN` corre el mismo comando y citás la nueva. Si salió mal, pasa a no.

El paquete dice vuelta y no dice cuáles fallaron: medí todos los de la ola. No adivines la lista.

Una opinión nueva (arquitectura, naming, "esto quedó frágil") no abre un no si no hay AC ni F que la sostenga, y no hay traza ni comando que la muestre.

No hay informe previo cuando el nacimiento anterior murió. Un AC se da por medido por su E-nnnn vigente, no por lo que diga ACTUALIZACION DE ESTADO; el resto se mide sobre los archivos de ahora. El detalle de corte y de proyecto nuevo está en `references/autonomia.md`.
