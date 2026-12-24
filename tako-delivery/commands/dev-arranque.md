---
description: Inicia, retoma o repara el alta de Tako en este repo.
argument-hint: "[estado]"
---

Cargá la skill `tako-delivery:control` y ejecutá R-ARRANQUE (`skills/control/references/rutinas.md`).

1. Corré `tako arranque` y mostrá el estado. Si `$ARGUMENTS` es `estado`, terminá ahí.
2. Con el sí de la persona, `tako init`. Seguí la rutina con las preguntas que imprima, de a una.
3. Terminá cuando diga `ALTA READY`, o explicá en una línea qué falta y a quién le toca.

No hace: abrir un expediente, pedir el token de Jira por el chat, instalar especialistas sin respuesta.
