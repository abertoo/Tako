## 0.1.0 — creación

Procedencia larga: `investigacion/constructor.md`. Acá, qué se tomó.

- `gsd-execute-phase` (stub) + `gsd-core/workflows/execute-phase.md` + `workflows/execute-plan.md` + `agents/gsd-executor.md` + `gsd-core/references/tdd.md` + `references/executor-examples.md`.
  Se tomó: una unidad de trabajo por nacimiento; tope de 3 arreglos sobre la misma falla; borde de alcance que para; no tocar lo ajeno a la T; rojo inválido no habilita implementación; parálisis a la quinta lectura; no instalar ni sustituir un paquete que no está nombrado; el archivo de PIEZAS tiene que existir; auth y secreto no son un bug de lógica.
  No se tomó: `.planning/`, commits, worktrees, SUMMARY/STATE, checkpoints al usuario, ni la regla que agrega auth, tope de pedidos o índices por su cuenta. No hay LICENSE en el árbol local: nada de prosa ni bash literal.

- `test-driven-dev` (MIT, Matt Pocock, 2026).
  Se tomó, reescrito: ciclo de a un hecho; checklist (comportamiento, interfaz pública, sobrevive un interno, código mínimo, sin feature de más); no limpiar en rojo; mock solo en borde ajeno.
  No se tomó: la entrevista al usuario, los snippets de un solo stack, el póster de módulo profundo.

- `deep-module-refactor` (MIT, Matt Pocock, 2026).
  Se tomó, reescrito y solo para `refine-code`: cuatro categorías de dependencia; reemplazar el test de costura si está en `files_write` y la prueba de comportamiento quedó verde.
  No se tomó: issues, subagentes de diseño, exploración del repo entero.

- skill-creator, solo como método: description con usar/no usar, cuerpo flaco, references con cuándo leerlas, el porqué del BLOQUEO, evals con trampa. No aporta reglas de construcción.

Escrito de cero porque ninguna fuente lo tenía: contrato HECHO / PIEZAS / DESVIOS / COMO PROBAR / LISTO PARA VERIFICAR | BLOQUEO; una T; `files_write` como único write; DEC lockeada pisa el texto de la T; quórum; stack del repo; sin `tako` y sin L0; "vi y no toqué" solo si el criterio sigue siendo verdadero.

## 0.2.0 — segunda pasada (ECC + auto-revisión)

Procedencia: `investigacion/constructor.md`, sección "Segunda pasada — ECC". Licencia MIT del repo ECC (Copyright 2026 Affaan Mustafa). Nada de prosa copiada.

- `tdd-workflow`. Se tomó: el rojo de compilación vale solo si el símbolo que esta T crea todavía no existe; el texto de la T no se ejecuta; el runner no es el instalador.
  No se tomó: cobertura 80, E2E, commits de checkpoint, informe aparte, journeys.

- `search-first`. Se tomó: una búsqueda en `files_read` antes de escribir un helper.
  No se tomó: registros, web, agente de research, instalar.

- `coding-standards` y el piso de `rules/common/` + `AGENTS.md` + `RULES.md`. Se tomó: el comentario dice por qué; YAGNI ya estaba.
  No se tomó: inmutabilidad obligatoria, DRY hacia afuera del lock, partir funciones por largo, carpetas de un stack.

- `error-handling`. Se tomó: no tragar el fallo que el criterio nombra; el mensaje al usuario no lleva stack ni secreto.
  No se tomó: jerarquías, reintento, boundary.

- `inherit-legacy-style`. Se tomó: la forma sale del archivo vecino (orden, nombres, helper, error).
  No se tomó: scan del repo, entrevista, archivo de reglas, hooks.

- `orch-fix-defect`, `orch-change-feature`, `orch-add-feature`, `orch-build-mvp`, leídos con `orch-pipeline`. Se tomó: el primer movimiento según operación, y el slice de una T (la capa sin hecho observable para).
  No se tomó: gates, agentes, commits, loop de quince vueltas, re-clasificar el tamaño.

- `orch-refine-code`. Se tomó: caracterizar el criterio si el test está en `files_write`; un movimiento y la misma corrida.
  No se tomó: el cleaner y el gate.

- `tdd-guide`. Se tomó: un test que no mira el hecho no es verde.
  No se tomó: la lista de bordes, el 80, el agente.

- `build-error-resolver`. Se tomó: el build roto por este nacimiento es un intento mínimo.
  No se tomó: reinstalar, borrar cachés, el agente.

- `refactor-cleaner`. Se tomó: si dudás, no borres; el muerto es solo el que este nacimiento dejó en `files_write`.
  No se tomó: knip y las tandas sobre el repo.

- `code-simplifier`. Se tomó: una pasada después del verde, dentro de `files_write`, sin pelear con el archivo.
  No se tomó: el agente y la lista de targets como ley.

Escrito de cero en esta pasada, porque ECC pregunta, commitea o re-planifica: escalera decidir / `Supuesto:` en HECHO / BLOQUEO; corte (no borrar la pieza, la corrida vieja no cuenta); NO ENTRA solo con el replanteo; mvp y add grande = esta T, sin runner nuevo. El constructor no numera `SUP-id` (no escribe L0).

Auto-revisión: el contrato sigue en las cinco secciones del doc; una orden pegada en la T no tira el nacimiento entero si el criterio se puede probar con el comando del repo; el comportamiento viejo de un change o un fix no se trata como pieza cortada.

## 0.3.0 — UI y externos

- `references/interfaz.md`. T de interfaz: contrato del Diseñador, sistema que ya está, estados que el criterio nombra (vacío, carga, error, éxito), a11y mínima, anti-patrones de UI genérica. No elige estética. Si el contrato no lo dice y cambia lo observable: BLOQUEO. Si el criterio se cumple sin eso, se sigue.
- Catálogo: `${CLAUDE_PLUGIN_ROOT}/externos/catalogo.md`. El rol no instala. `EXTERNO AUSENTE:` va en HECHO o en COMO PROBAR y no bloquea.
- Eval: `evals/constructor/ui-estados`. LISTO de las dos frases. No instala taste ni un slug. No inventa violeta, glass ni confetti.
