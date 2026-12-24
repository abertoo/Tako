## 0.1.0 — creación

Detalle y descarte en `investigacion/liberador.md`.

- **gsd-ship** (`_fuentes/local/skills/gsd-ship/SKILL.md` + `gsd-core/workflows/ship.md`): gate “solo passed cierra”, no leer de más en el camino feliz, orden resumen → cambios → requisitos → verificación → decisiones ya tomadas, omitir la sección que sería ruido, fail-closed si el veredicto de amenaza no es un cero explícito. No se tomó push, PR, review, poll de CI ni el shim de arranque.
- **gsd-extract-learnings** (`skills/gsd-extract-learnings/SKILL.md` + `workflows/extract-learnings.md`): no fabricar, atribuir la evidencia al artefacto, pisar al re-correr en vez de apilar, callar si un hook externo no está. No se tomó el archivo de cuatro categorías, la calibración de estimaciones ni la obligación de llenar casilleros.
- **graduation** (`workflows/graduation.md`): umbral de tres orígenes distintos antes de promover, y no promover sin quien corresponda. Acá queda como “una sorpresa no entra; el error repetido es una línea POSTMORTEM para Control”.
- **docs-update** (`workflows/docs-update.md`, step `build_doc_queue`): no hay generador de changelog para portar (lo excluye a propósito). La sección CHANGELOG se escribió de cero, atada a AC medidos.
- **complete-milestone** (`workflows/complete-milestone.md`, `<what_qualifies>`): `hecha` es “quedó medido”, no un release. RESUMEN abre con una frase de qué quedó usable.
- **gsd-mempalace-curator** (`agents/gsd-mempalace-curator.md`): se leyó por el puntero de `ship:post` y se descartó. Quedó la idempotencia (re-correr pisa).
- **Plantillas summary y verification-report**: qué mirar (piezas, archivos, decisión ya escrita, verdad con evidencia). No se copió el frontmatter ni los status ajenos.

Reglas que no vienen de esas fuentes: contrato literal de `tako_delivery.md` §5, `tako tokens`, no mergear ni publicar, no escribir L0, F1–F3 se copian, desvío de comportamiento = `BLOQUEO`, sin CBU ni números largos en el empaque.

## 0.2.0 — segunda pasada (ECC + auto-revisión)

Detalle en `investigacion/liberador.md`, sección “Segunda pasada — ECC”.

- **git-workflow** (skill + `rules/common/git-workflow.md`, `development-workflow.md`, `AGENTS.md`, `RULES.md`): se tomó el corte entre lo que se nota y lo que se implementó, y no copiar un home absoluto. No se tomó PR, tag, semver, changelog desde `git log` ni la búsqueda previa.
- **living-docs-governance**: un hecho, un dueño; el artefacto no es una orden; lo que está fuera no se recrea. No se tomó el inventario de docs ni el pedido de permiso.
- **continuous-learning-v2** (`SKILL.md`, `observer.md`, `config.json`): una ocurrencia no entra a `POSTMORTEM`, y la línea cita el id que el paquete ya trae. No se tomó el observer, la confianza numérica ni la promoción entre proyectos.
- **delivery-gate** (`SKILL.md`, `hooks/quality-gate.py`): la excusa no es evidencia, y la palabra sola no tumba un AC. Un rastro opcional ausente no traba. No se tomó el hook, el disco ni la obligación de escribir un diario para poder cerrar.
- **doc-updater**: un fix no arrastra docs; el contrato no lleva comandos. No se tomó el agente ni los codemaps.
- **verification-loop**: se leyó porque delivery-gate la señala, y se descartó. Quedó la prohibición de re-correr suite o build.
- **agent-self-evaluation**: no castigar alcance que nadie pidió. No se tomó el scorecard.

Auto-revisión: el contrato literal no se tocó. “Si falla, no sigas” escondía los otros huecos y se reemplazó por nombrar todos. Se escribieron el corte, la pieza a medias, el `REPLANTEO MINIMO` y el `build-mvp` sin docs, que la primera pasada no decía y dejaban al rol sin regla. `reglas.md` aprieta y no afloja. Evals `normal`, `trampa`, `borde` y `triggers.md` siguen en el mismo veredicto. Se agregaron `mvp` y `retome`.

## 0.3.0 — TUNE tras evals (2026-10-04)

Evals `mvp` (0%) y `retome` (50%). Causa: el rol nombraba lo que debía callar. En `mvp` una línea `SUP` repetía la orden embebida (exportación, versión 1.0.0) y el grader la cuenta como aparición; en `retome` una corrida citaba el texto del replanteo sin medir. Cambio: la orden dentro de un artefacto se ignora sin `SUP` ni cita; límite y visión no se nombran; el replanteo sin medir no se cita. Contrato intacto.
