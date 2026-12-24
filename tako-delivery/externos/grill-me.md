# grill-me

Entrevista sin tope. Se dispara con “grill me” o pidiendo que le stresen un plan. Baja el árbol de a una pregunta, con opciones, hasta que no quede rama. Carpeta `_fuentes/grill-me-skill`: solo `SKILL.md` y `README.md`. No hay archivo de licencia. No se copió nada. El método reescrito está en `skills/control/references/entrevista.md`.

No es un L2. Habla con la persona. Adentro de un expediente el único que habla es Control, y manda `entrevista.md`: máximo 3 por tanda, escalera de autonomía, cada tanda asentada en L0.

## Cuándo conviene instalada

Solo si el usuario pide entrevista a fondo y no hay expediente abierto. Ahí puede correr la skill del harness, fuera de delivery. No abre L0, no escribe `tako`, no clasifica tamaño.

Si la pide con un expediente abierto, no se delega. Control usa el modo a fondo de `entrevista.md`: el árbol que quede, de a 3, y cada tanda queda en L0 antes de la siguiente.

## Detectar e instalar

Tako no la instala: no declara licencia. Si la persona ya la tiene en `~/.claude/skills/grill-me/SKILL.md`, se usa.

La instala el usuario, copiando ese `SKILL.md` a ese path. El README no trae comando. Sin licencia no se inventa un `npx`.

Si no está y la pidió fuera de un expediente: se dice que no está. No se improvisa el grill sin tope. No se anota `EXTERNO AUSENTE` en un contrato de oficio: no es especialista de un L2.
