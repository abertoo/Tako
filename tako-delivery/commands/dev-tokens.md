---
description: Muestra el ledger de tokens por área de la tarea o del proyecto. No corta el trabajo.
argument-hint: "[id]"
---

Cargá la skill `tako-delivery:control`. Rutina: R-TOKENS, solo lectura (`skills/control/references/rutinas.md`).

1. Si `$ARGUMENTS` es `proyecto` o viene vacío y el usuario pidió el proyecto: `tako tokens --proyecto`.
2. Si `$ARGUMENTS` trae un id: `tako tokens $ARGUMENTS`. Si viene vacío: `tako tokens` (expediente activo).
3. Mostrá por área: in, out, total, y la fuente (`medido_*`, `declarado_manual` o `desconocido`) sin sumarlas entre sí.

No hace: cortar el trabajo, inventar un número, nacer un oficio, reescribir el ledger a mano.
