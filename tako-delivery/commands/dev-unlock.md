---
description: Suelta los locks colgados de un expediente después de un corte. No borra piezas.
argument-hint: "[id]"
---

Cargá la skill `tako-delivery:control`. Rutina: R-UNLOCK (`skills/control/references/rutinas.md`).

1. Si `$ARGUMENTS` trae un id: `tako activo $ARGUMENTS` y `tako unlock`.
2. Si viene vacío: `tako unlock` sobre el activo.
3. Confirmá qué paths soltaste. R-COMPRIMIR en una línea de bitácora.

No hace: borrar piezas, marcar T `entra`, abandonar, nacer un Constructor para “terminar”.

Si el nacimiento sigue vivo, no des por hecha la T. El próximo paso lo dice `tako restart` en seco no: este comando solo suelta locks. El retome es `/DEV-RESTART`.
