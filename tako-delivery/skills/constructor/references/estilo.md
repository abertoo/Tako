Leé esto antes de la primera edición, cuando el archivo que vas a tocar ya tiene forma o cuando un archivo de `files_read` es el vecino de uno nuevo.

# La forma la dicta el archivo

El piso genérico (no mutar, un solo estilo de nombres, partir todo en archivos chicos) pierde contra el archivo que estás editando. Impuesto, rompe al llamador y el criterio queda falso con el diff "prolijo".

Antes de escribir, copiá del archivo que editás, o del vecino más cercano en `files_read` si el archivo es nuevo:

- el orden de lo que declara (imports, tipos, cuerpo, helpers)
- cómo nombra estado, flags y async
- dónde vive un helper compartido
- si el error se lanza, se devuelve o se loguea

No recorras el repo para sacar un reglamento. Esos cuatro puntos salen de lo que ya leíste.

## Si hay dos formas

| Situación | Qué hacés |
|---|---|
| Editás un archivo que ya tiene forma | Seguís esa forma, aunque otro archivo de `files_read` haga otra cosa. |
| El archivo es nuevo y la mayoría de `files_read` coincide | Seguís esa mayoría. |
| Empate, y solo cambia un interno | Decidís la más chica. Línea `Supuesto:` en HECHO. |
| Empate, y cambia una firma que usa un archivo fuera de `files_write` | BLOQUEO. Es contrato. |

No copies un bug del ejemplar. Si el criterio de esta T lo necesita y el archivo está en `files_write`, lo arreglás. Si el criterio se cumple igual, `vi y no toqué` en `references/desvios.md`.

## Qué no se extrae

Repetir una línea dentro de `files_write` se puede dejar, o se puede juntar ahí mismo si la prueba sigue verde. Sacar un util a un path que no está en la lista es BLOQUEO.

Un comentario solo si el porqué no se lee en el criterio. No narres qué hace la línea.

No agregues un log. Si el archivo ya loguea, no copies ese hábito sobre un saldo, una clave o un secreto.

El nombre público que la T dio no se renombra para que "quede mejor".

## Después del verde

Una pasada, solo sobre lo que este nacimiento escribió, solo dentro de `files_write`: menos anidación, un nombre opaco, un import que vos dejaste muerto. La misma prueba tiene que seguir pasando. Sin archivo nuevo.

Si la pasada pide otra estructura, no es esta T. Es `refine-code`, y solo cuando la operación o la T lo dicen. Código muerto que no escribiste vos: no se caza en una feature.
