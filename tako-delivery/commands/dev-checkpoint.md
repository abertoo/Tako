---
description: Escribe el checkpoint ahora y no avanza de etapa.
argument-hint: "[id]"
---

Cargá la skill `tako-delivery:control` y ejecutá R-CHECKPOINT con motivo `manual` (`skills/control/references/rutinas.md`).

1. No arranques un R-NACER.
2. Corré `tako checkpoint --motivo manual`. Si `$ARGUMENTS` trae un id, el expediente activo tiene que ser ese: `tako activo $ARGUMENTS` antes, solo si no lo es.
3. Confirmá en una línea: id, paso, motivo `manual`.

No hace: avanzar etapa, nacer un oficio, borrar HALT, re-clasificar.

Si había nacimiento vivo, el CLI lo marca interrumpido. Esa pieza no está hecha.
