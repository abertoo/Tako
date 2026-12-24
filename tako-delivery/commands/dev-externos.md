---
description: Elige o instala los especialistas de este repo.
argument-hint: "[estado|instalar NOMBRE]"
---

Cargá la skill `tako-delivery:control` y ejecutá R-EXTERNOS (`skills/control/references/rutinas.md`).

1. Corré `tako capacidades` y `tako externos estado`. Si `$ARGUMENTS` es `estado`, mostrá las dos salidas y terminá.
2. Si `$ARGUMENTS` es `instalar NOMBRE`, corré `tako externos instalar NOMBRE --seco`, mostrá origen, versión, licencia y alcance, y pedí su sí antes de `tako externos instalar NOMBRE`. Si ese nombre no está elegido en el repo, primero `tako init --capacidades …`.
3. Si no, una sola pregunta con lo recomendado para este repo. Guardá la respuesta con `tako init --capacidades a,b` (o `ninguna`). Detalle en `externos/catalogo.md`.
4. CAUTION: score y hallazgos. El riesgo lo acepta la persona, como un gate: `tako externos instalar NOMBRE --acepto-riesgo`.

No hace: instalar sin el sí de la persona, saltar el escaneo, usar --llm, decidir por otros repos.

awesome-design-skills es a pedido: decilo, no inventes comandos (`externos/catalogo.md`). En Windows, skillspector necesita Microsoft C++ Build Tools (https://visualstudio.microsoft.com/es/visual-cpp-build-tools/).
