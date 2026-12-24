# CHANGELOG — control

## 0.4.1 — gsd instalable y requisito de skillspector en Windows

- gsd pasa de manual a auto: `npx -y @opengsd/gsd-core@latest --claude --global` (repo `open-gsd/gsd-core`, MIT), escaneado como los demás.
- El escaneo de un externo mira solo lo que se instala (`escanear` en el catálogo), una skill por escaneo, y se queda con el peor veredicto. Pieza sin escanear → CAUTION. Lee el formato real de SkillSpector 2.x (`risk_assessment`, `issues`, `DO_NOT_INSTALL`) y acepta exit 1 (score > 50) como reporte válido.
- skillspector se instala con `--python 3.13`: `yara-python` trae binario hasta 3.13.
- skillspector compila `yara-python`: en Windows necesita Microsoft C++ Build Tools (https://visualstudio.microsoft.com/es/visual-cpp-build-tools/). Sin eso, `tako externos` lo dice antes de intentar y deja el resto PENDIENTE en vez de reintentar el escáner por cada uno.

Fuente: pedido del usuario, 2026-10-05.

## 0.4.0 — consulta e instalación de especialistas

El hook `session-start` pide R-EXTERNOS si la decisión es None o `despues`, también sin `delivery/`. Control pregunta una vez si se instalan los especialistas. Con el sí, `tako externos instalar-seleccion` instala skillspector primero y escanea cada uno (`--no-llm`). Sin el sí no se instala nada. `no` no vuelve a preguntar; se reabre con `/tako-delivery:dev-externos`. `despues` no se repite en la sesión; el hook pregunta la próxima.

- Comando `dev-externos`.
- `EXTERNO AUSENTE` en un contrato: Control lo dice al usuario en una línea, una vez por sesión.

Fuente: pedido del usuario, 2026-10-04.

## 0.3.0 — contexto y traspasos (handshake)

El hook `post-tool` mide el contexto de cada agente (archivo puente de la statusline o el transcript): aviso al 50%, checkpoint `contexto` al 70%, handshake al 85%. Un oficio al 85% devuelve HANDSHAKE (OBJETIVO, HECHO, PENDIENTE, DECISIONES, PROXIMO PASO, COMO VERIFICAR); Control lo guarda con `tako handshake guardar` y renace el mismo rol con el traspaso en LEE. Tope de 5 por rol+tarea. Rutina R-HANDSHAKE, comando `dev-handshake`, plantilla `templates/handshake.md`, config `contexto.umbrales` y `contexto.ventana`.

- `tako statusline`: barra de Claude Code (modelo, expediente, carpeta, uso de contexto) y puente `claude-ctx-{session_id}.json` con el porcentaje real de la sesión principal.

También: R-SKILL-NUEVA. Toda skill nueva se escanea con skillspector (`externos/skillspector.md`) antes de activarse.

Fuente: pedido del usuario, 2026-10-04.

## 0.2.0 — segunda pasada (ECC + auto-revisión)

Recorrido por operación, primer movimiento en el `--hacer`, cola de un proyecto, quórum con camino propio y disenso siempre, retome del nacimiento cortado, y las tres ramas del TECHO. Sin etapa nueva y sin rol nuevo.

Fuentes destiladas (informe en `investigacion/control.md`, sección segunda pasada):

- `orch-pipeline` y las cinco `orch-*`: primer movimiento por operación (test que falla, tests existentes al criterio nuevo, tests nuevos, tests verdes antes de tocar, slice delgado). Se tiraron el piso de tamaño, “gana la señal más alta”, research en la red, scaffold como etapa, de-sloppify y el commit con gate propio.
- `orch-build-mvp`: slices verticales y el siguiente expediente cuando este cierra. Se tiraron el tamaño `large` de fábrica, el esqueleto como fase y el loop de puntaje.
- `council`: camino propio antes de leer a las voces; el disenso queda aunque haya mayoría. Se tiraron las cuatro personas genéricas, el veredicto mostrado y la pregunta previa.
- `strategic-compact`, `context-budget` y `hooks/memory-persistence`: checkpoint en el borde; el paquete re-nacido no arrastra el chat. Se tiraron `/compact`, el informe de presupuesto y los hooks ajenos.
- `delivery-gate`: una frase que racionaliza el cierre no es evidencia. Se tiraron el bloqueo por disco y el aprendizaje forzoso.
- `intent-driven-development`: una regla leída del código no es DEC; un AC inobservable no se borra. Se tiró la plantilla larga de brief.
- `loop-operator`: un corte de contexto no es devolución de formato. Se tiró el agente y el “dos checkpoints bloquean”.
- `continuous-learning-v2`: una corrección de SUP queda en el L0. Se tiraron instintos, observador y el segundo almacén.
- `plan-orchestrate`, `team-agent-orchestration`, `parallel-execution-optimizer`, `autonomous-loops`, `recursive-decision-ledger`, `chief-of-staff`: no aportan rol, tablero ni etapa. Se reusó lo que ya era R-PARALELO, cola y paquete autocontenido.

Auto-revisión: modo corto otra vez exige Definidor en `no` (un `build-mvp` de una frase no se lo saltea); arranque de sesión con expediente abierto es `tako restart` antes de clasificar el texto; cada reference dice en la primera línea cuándo leerlo.

## 0.1.0 — creación

Skill de orquestación L1. No produce pieza. El estado se escribe con `tako`.

Fuentes destiladas:

- `gsd-discuss-phase` y `gsd-core/workflows/discuss-phase.md` (+ `modes/default.md`): no re-preguntar lo lockeado; no preguntar lo que el repo resuelve; si no hay zona gris, no hay entrevista. Se tiró el ritmo de 4 preguntas por área y el “start fresh”.
- `gsd-spec-phase` y `gsd-core/workflows/spec-phase.md`: scout antes de hablar; AC que se pueden fallar. Se tiró el puntaje de ambigüedad y las 6 rondas.
- `project-sizing-guide`: partir lo que no es una unidad. Se tiraron PERT, puntos de función, buffers y el script.
- `gsd-pause-work` y `workflows/pause-work.md`: json = verdad, md = vista, pausa no es abandono. Se tiraron `.planning/HANDOFF.json`, el commit WIP y la entrevista al pausar.
- `gsd-resume-work` y `workflows/resume-project.md`: retomar desde el estado, agente interrumpido no es pieza hecha. Se tiraron “start fresh”, `/clear` y el menú de estado.
- `cross-examine`: si el repo contesta, no se pregunta. Se tiró la entrevista sin tope.
- `gsd-core/references/checkpoints.md`: no frenar para lo que ya se puede medir; un gate de verdad no se auto-aprueba. Se tiraron los tipos human-verify / decision / human-action.
- `gsd-core/references/artifact-types.md`: un artefacto que nadie lee no existe. Se tiró el catálogo `.planning/`.
- `gsd-core/references/context-budget.md`: el orquestador enruta, no ejecuta; path en vez de pegar el archivo. Se tiraron los tiers 30/50/70.
- `gsd-core/references/agent-contracts.md`: se enruta por el contrato, no por la prosa. Se tiraron los marcadores GSD.
- `gsd-core/workflows/execute-phase.md`: no trabajar la pieza mientras el subagente está vivo; archivos que se pisan no van en paralelo. Se tiraron olas, worktrees y el fallback inline.
- `tako_delivery.md` §0, §2, §4, §6, §7, §12b y `SPEC.md` §4, §7.1, §9: leyes, etapas, rutinas, máscara, CLI. Esto no se destiló de GSD: las fuentes no lo tenían.
- `tako_estructura_agentes_skills.md` §1, §4, §8, §10: derivación a células y molde de la skill.

Informe: `investigacion/control.md`.
