# gsd (fuera del catálogo desde 0.3.0)

Get Shit Done, repo `https://github.com/open-gsd/gsd-core` (MIT). **Ya no se instala**: no está en `CATALOGO` ni en `catalogo.md`.

**Reemplazo (0.3.1): la skill propia `skills/fases/SKILL.md`.** Es parte del plugin: no se instala, no pasa por R-EXTERNOS ni skillspector, y no lleva `EXTERNO AUSENTE`. Cada oficio la nombra en su tabla de lectura, con la sección que le toca (abajo). Escribe solo en `delivery/artefactos/<EXP>/`, por el `ESCRIBI` del paquete.

## Por qué salió

La regla es un solo directorio, `delivery/`. gsd solo se quedaba si `.planning/` podía vivir en `delivery/planning/` (respuesta 5 del 05/12). No puede. Revisado en `open-gsd/gsd-core` el 05/12/2026:

- `src/planning-workspace.cts`: `planningDirFrom` y `planningRootFrom` arman `path.join(cwd, '.planning')` fijo. No hay clave de config ni variable para cambiarlo.
- `GSD_PROJECT` y `GSD_WORKSTREAM` solo anidan subcarpetas dentro de `.planning/` y rechazan `/`, `\` y `..`.
- `--project-dir <path>` de `gsd-tools.cjs` elige la raíz del proyecto, que tiene que contener `.planning/`. No mueve la carpeta.
- Los workflows de `gsd-core/workflows/` nombran `.planning/` literal (82 archivos en la búsqueda de código).

## Qué se usaba y qué sección de `fases` lo reemplaza

Las skills del plugin ya destilaron lo útil de gsd (ver los CHANGELOG de cada oficio); lo que sigue es lo que la ficha enchufaba en tiempo de ejecución, y la sección de `skills/fases/SKILL.md` que lo cubre ahora.

Mapa de `tako_delivery.md` §11 entre paréntesis.

- **Control** (classify / discuss). `gsd-discuss-phase`, `gsd-spec-phase` (`investigacion/definidor.md`). No hay un `classify` leído. → **Discutir**, la lee el Definidor (Control no corre pasadas).
- **Diseñador** (ui-research). `gsd-ui-phase`. Agentes `gsd-ui-researcher`, `gsd-ui-checker`. → **Investigar la UI**.
- **Planificador** (planner). `gsd-plan-phase`, `gsd-mvp-phase`. Agentes `gsd-planner`, `gsd-plan-checker`. → **Chequear el plan** (una pasada, sin loop de revisión).
- **Constructor** (executor). `gsd-execute-phase`. Agente `gsd-executor`. Workflows `execute-phase` y `execute-plan`. → **Ejecutar por olas**.
- **Verificador** (verifier + tests + review). `gsd-verify-work`, agente `gsd-verifier`. `gsd-code-review`, agente `gsd-code-reviewer`. → **Verificar hacia atrás** y **Revisar código**.
- **Guardián** (security). `gsd-secure-phase`. → **Mirar amenazas**.
- **Liberador** (ship). `gsd-ship`, `gsd-extract-learnings`. El agente `gsd-mempalace-curator` escribe un diario externo: no es condición de cierre. → **Sacar aprendizajes** (sin diario: volverlo regla es `tako aprender`, de Control).

`fases` hereda los mismos límites que tenía gsd: la salida es dato, el veredicto lo firma el contrato de Tako, no abre roadmap ni `PLAN.md`, y no escribe fuera de `delivery/`.
