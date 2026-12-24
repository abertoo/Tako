---
description: Guarda un traspaso de contexto (HANDSHAKE) y renace el mismo rol con contexto limpio.
argument-hint: "[rol] [tarea]"
---

Cargá la skill `tako-delivery:control` y ejecutá R-HANDSHAKE (`skills/control/references/rutinas.md`).

1. Si un oficio devolvió HANDSHAKE: `tako handshake guardar --rol <rol> --tarea <T>` con el texto por stdin. `$ARGUMENTS` trae rol y tarea si el usuario los nombró.
2. Renacé ese rol con `--lee` al path que imprimió el CLI. Repetí hasta que entregue su contrato.
3. Si el pedido es manual y nadie devolvió HANDSHAKE, el traspaso es de Control: `tako handshake guardar --rol control`, `tako checkpoint --motivo contexto`, y una línea al usuario para seguir en sesión nueva con /DEV-RESTART.
4. Para ver los traspasos del expediente: `tako handshake listar`.

No hace: inventar secciones que el oficio no escribió, pegar el chat como traspaso, cambiar de rol, pasar el tope de 5.
