---
description: Deja el expediente bloqueado sin pregunta, escribe checkpoint y suelta el turno. No abandona.
argument-hint: "[id]"
---

Cargá la skill `tako-delivery:control`.

1. Si `$ARGUMENTS` trae un id y no es el activo: `tako activo $ARGUMENTS`.
2. No arranques un R-NACER. `tako checkpoint --motivo manual`.
3. `tako pause`. El CLI deja `bloqueada` sin pregunta. Confirmá id y paso.

No hace: abandonar, borrar el expediente, soltar la pieza como hecha, re-clasificar.

Para retomar: `/DEV-RESTART`. `tako desbloquear` cuando el usuario diga seguir, y de ahí el `paso_actual`. No vuelvas a Entrada.
