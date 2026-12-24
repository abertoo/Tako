---
description: Parte el pedido activo en un expediente por objetivo observable. No parte un L0 ya hecha.
argument-hint: ""
---

Cargá la skill `tako-delivery:control` y ejecutá R-PARTIR (`skills/control/references/rutinas.md`).

1. Listá objetivos que se puedan fallar. Uno solo: no partas. Decilo.
2. Dos o más: `tako partir --objetivo "…" --objetivo "…" --titulo "…" --titulo "…"`, un título corto por objetivo (sin `--titulo`, el CLI los saca del objetivo). El primero sigue activo. El resto queda en cola. Cada `--objetivo` copia literal el fragmento del pedido que le toca: no lo resumas. En la corrida ciega 3, «leer su interpretación» (de la tirada) quedó como «las cartas con su interpretación», y el cierre de la tirada se perdió.
3. Confirmá ids. No copies el pedido entero a cada hijo.

No hace: partir un expediente `hecha` (retrabajo = `tako new --origen retrabajo --padre ID`), ejecutar la cola, re-clasificar el padre como `grande` para evitar el corte.
