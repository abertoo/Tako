---
description: Incorpora un aprendizaje al oficio que falló, con eval. No cambia roster ni no negociables.
argument-hint: "[nota]"
---

Cargá la skill `tako-delivery:control` y seguí `skills/control/references/aprendizaje.md`.

1. La nota es `$ARGUMENTS`. Si viene vacía, usá el último NO ENTRA o el TECHO del expediente activo.
2. ¿Es de esta tarea? Anotalo en el L0 y pará. ¿Es del oficio? `tako aprender --rol R --tipo TUNE|GROW --regla "…" --eval "…"`.
3. Confirmá una línea: rol, TUNE o GROW, eval escrito.

No hace: cambiar máscara, roster o no negociable. Si la nota pide eso, preguntá. No apliques. No uses `--upstream` salvo pedido explícito de subir la regla al plugin.
