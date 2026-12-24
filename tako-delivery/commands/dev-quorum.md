---
description: Fuerza un quórum sobre un nudo. Dos o tres voces. El usuario ve una recomendación.
argument-hint: "[nudo]"
---

Cargá la skill `tako-delivery:control` y ejecutá R-QUORUM (`skills/control/references/rutinas.md` y `autonomia-quorum.md`).

1. El nudo es `$ARGUMENTS`. Si viene vacío, no inventes el nudo: una pregunta, cuál es.
2. Dos o tres voces según la tabla. `tako nacer --rol R --quorum --hacer "NUDO: … CAMINOS: a | b | c"`. Ronda A, ronda B, síntesis.
3. `tako quorum --nudo "…" --voces a,b --camino "…"`. Mostrá la recomendación. No el debate.

No hace: siete voces, dos del mismo oficio (salvo TECHO, y entonces máximo dos Constructores), quórum en `trivial` o `chica`, decorar un gate. Tope: uno por etapa, salvo TECHO.
