# planificador

## 0.1.0 — creación

Contrato de salida: `tako_delivery.md` §5 (`OLAS`, `TAREAS`, `FUERA DEL PLAN`, `TEXTO GATE 1`). Reglas propias: SPEC §7.2.

- **gsd-plan-phase** (`_fuentes/local/skills/gsd-plan-phase`, workflow `plan-phase`, agentes planner y plan-checker, references de corte, archivos, reversibilidad y anti-patrones). Se tomó el goal-backward, el tope de 2–3 por unidad de turno, el paralelo por archivos más el acoplamiento por dato mutable, la prohibición de achicar una decisión lockeada, el test de especificidad y la puerta de un solo sentido. No se tomó el orquestador de flags, el `PLAN.md`, los checkpoints humanos, el threat model ni la estimación en tokens.
- **gsd-mvp-phase** (workflow `mvp-phase`, corte vertical, ejes para partir una historia). Se tomó el test “después de esta T se observa algo nuevo” y el orden camino-feliz → borde, un frente, dato chico, regla ya pedida. No se tomó la entrevista de historia de usuario, el roadmap ni el andamio de proyecto.
- **project-sizing-guide** (MIT). Se tomó solo la señal cualitativa: si no se puede nombrar el fallo, no se infla la pieza; lo que no cabe no es una unidad más grande. No se tomó PERT, talles, puntos de función ni el script: estiman persona-día y el rol no ejecuta código.

El veredicto `NO ENTRA` / `HUECOS` / `BLOQUEO` dentro de las cuatro secciones no está en ninguna fuente. Sale de que el rol no habla con el usuario y Control solo acepta el contrato.

## 0.2.0 — segunda pasada (ECC + auto-revisión)

El contrato de cuatro secciones no se tocó. Se reemplazaron reglas que dejaban al rol trabado.

- **Máscara.** `build-mvp` ya no es `NO ENTRA` por el nombre de la operación. Corre si el paquete dice `si`. Con `corto` o `no`, sigue sin correr. Si el paquete no trae máscara, manda el tamaño.
- **Autonomía.** Decidir, o `SUP-01` dentro de `TEXTO GATE 1`, o `HUECOS`, o `BLOQUEO` con el hueco nombrado. Sin preguntar. El mismo trámite para un fix chico y para un proyecto nuevo.
- **Proyecto sin código.** El path sale de la superficie que la DEC ya nombra. No hay T de andamio, de research ni de motor. La ola 1 se puede fallar sin las de después. Repo con código y sin superficie: `HUECOS`, como antes.
- **Retome.** `references/retome.md`: corte con plan a medio hacer (se completan los id que ya están), G1 rechazado, y vuelta de `NO ENTRA`. El replanteo cambia solo lo que nombra. Si el criterio ya era un hecho, `NO ENTRA` y no se suma una T. Alcance colado en el replanteo va a `FUERA DEL PLAN`.
- **Fuera de alcance.** Solo lo que el paquete ya dejó afuera o lo que este plan se negó a volver T. Si no sobra nada, `nada`.
- **Choque.** Migración, cobro, borrado y permiso no van en paralelo; sin DEC son `BLOQUEO`. El criterio de cada T le alcanza a un constructor que no lee las otras.
- **Tabla por operación** en `references/corte.md`: add y mvp por el camino fino; change sobre la pieza nombrada; fix sin T de investigación; refine sin adjetivos.

Fuentes de esta pasada (no se nombran en la skill): plan-orchestrate, plan-canvas, blueprint, parallel-execution-optimizer, orch-build-mvp, orch-pipeline, el agente planner, y las reglas de turno cerrado y de no investigar antes de partir. No se tomó el canvas, el catálogo de agentes, el research de librerías, el andamio, ni un segundo gate.

## 0.3.1 — TUNE tras evals

- Una ola es la unidad de verificación, no un grupo paralelo: dos T que se pisan van en la misma ola en serie. Antes el rol las separaba en dos olas de una T (eval `borde-chica-dependencia`).
