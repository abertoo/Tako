---
description: Suelta los locks y marca el expediente abandonado. No borra el archivo.
argument-hint: "[id]"
---

Cargá la skill `tako-delivery:control` y ejecutá R-UNLOCK y R-ABANDONAR (`skills/control/references/rutinas.md`).

1. Si `$ARGUMENTS` trae un id: `tako activo $ARGUMENTS`.
2. `tako unlock` y después `tako abandonar`.
3. Confirmá el id y que quedó `abandonada`. El archivo sigue en `delivery/expedientes/`.

No hace: borrar el expediente, purgar a mano (`abandonar` ya purga la memoria), nacer oficios, reabrir el mismo id. Un trabajo nuevo es otro `tako new`.
