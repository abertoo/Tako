---
description: Retoma el expediente en el paso donde quedó, sin re-clasificar ni reabrir un gate aprobado.
argument-hint: "[id]"
---

Cargá la skill `tako-delivery:control` y ejecutá R-RETORMAR (`skills/control/references/rutinas.md`).

1. Si `$ARGUMENTS` trae un id, corré `tako restart $ARGUMENTS`. Si viene vacío, `tako restart`.
2. `RENACER`: R-NACER del mismo rol y la misma T. `SEGUIR`: entrá al paso que imprime. `ESPERAR`: repetí la pregunta de gate o bloqueo. No avances.
3. Hablá solo con la plantilla RETOMO.

No hace: re-clasificar operación o tamaño, re-entrevistar, reabrir un G0 aprobado, abrir un id nuevo.

“Seguí”, “segui” y “continuá” se tratan igual que este comando.
