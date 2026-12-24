Leé este archivo al escribir cualquier ficha de CONTRATOS.

Cada ficha empieza con el tipo, el nombre y el AC que cubre. Sin AC, la ficha no existe: o cubre uno, o va a NO SE TOCA con razón.

Cuatro tipos. No inventes un quinto. Los estados de una pantalla nueva viven dentro de la ficha pantalla. Una ficha `estado` suelta solo lockea un estado de una pantalla que ya existe.

Una DEC existe si alguien podría construirla mal. Espaciado que ya está en la escala no lleva id. La alternativa descartada es una línea, con el motivo del descarte. Si esta DEC reemplaza otra, cita el id viejo. No abras un registro aparte del contrato.

## entidad

```text
entidad <Nombre>    cubre AC-…
identidad: qué la distingue
campos: nombre · tipo · obligatorio sí|no · quién lo ve
invariantes:
acceso: ver references/datos.md
no pide: campos que el AC no necesita
dato: vacío | parcial | completo | inválido
```

La entidad y la api son fichas distintas. No metas operaciones dentro de la entidad.

## api

```text
api <nombre>    cubre AC-…
quién llama:
operaciones: 1 a 3, verbo sobre el recurso. un trabajo, no el reflejo de la tabla
entrada:
salida: los mismos nombres que la entidad. sin campo de almacenamiento que nadie pidió
errores: nombre que la pantalla puede actuar + campo + cuándo. no el error del motor
esconde:
se usa mal si:
repetir: el segundo envío igual crea otro | no crea otro
cambio: nuevo | suma un campo opcional | rompe a quien ya llama (qué campo)
```

Por qué tan poca superficie: una api fácil de usar mal se construye mal aunque el nombre sea lindo. Nombrá qué queda escondido y el mal uso que sigue abierto. Si comparaste dos formas, no las entregues. Una línea en RIESGO: cuál descartaste y por qué.

Los nombres de la salida son los de la entidad. Rebautizar un campo entre fichas es un contrato roto. Si el AC pide página numerada, se lockea eso y el riesgo de salto va a RIESGO. Si la lista crece y el AC no pide página, el acceso es cursor (`references/datos.md`).

`repetir`: si el AC calla, `SUP` de que el segundo envío igual no crea otro. `cambio: nuevo` cuando nadie consume todavía. Sumar un campo opcional no es una versión. Sacar, renombrar o cambiar el tipo, si alguien ya lee, es `rompe` y nombra el campo.

## pantalla

```text
pantalla <nombre>    cubre AC-…
ancla: una
bloques: en orden
primaria: verbo + objeto. una sola
estados:
copia vacío:
copia error:
canal: no es solo color
movimiento: una línea, o "no aplica: <razón>". detalle en references/movimiento.md
```

Ocho estados. Cada uno dice qué se ve y qué puede hacer el usuario, o `no aplica: <razón>`. Descartar sin razón es un hueco. Un texto estático no necesita estado de carga: esa es una razón válida.

| Estado | Pregunta |
|---|---|
| vacío | no hay nada todavía |
| carga | todavía no llegó, y no es instantáneo |
| error | falló, y hay un camino |
| poblado | hay contenido de verdad |
| parcial | llegó una parte |
| desborde | no entra en la vista |
| cero / uno / muchos | la cantidad cambia la forma |
| texto largo | un valor crece y se tiene que poder leer |

La copia no repite la forma del estado: el estado dice qué hay; la copia dice la frase.

Primaria: verbo + objeto ("Registrar gasto"). "Aceptar", "OK", "Enviar", "Submit", "Save" y "Guardar" a secas no dicen qué pasa. "Cancelar" sirve cuando cancela. Vacío: qué pasa y cuál es el paso siguiente, no "No hay datos". Error: problema y camino, junto al campo. Destructivo: confirmación propia, separada de la primaria.

## estado

```text
estado <nombre> de <pantalla>    cubre AC-…
qué se ve:
qué puede hacer:
qué no puede:
copia:
```

Usala cuando el paquete pide lockear un estado y la pantalla ya tiene contrato. Si estás creando la pantalla, no dupliques: los ocho van adentro.
