# Changelog — definidor

## 0.1.0 — creación

Contrato de salida: `tako_delivery.md` §5. Reglas propias: SPEC §7.2 (AC que se puede fallar, sin adjetivos, un solo objetivo). El rol no habla y no escribe L0.

### gsd-spec-phase

`_fuentes/local/skills/gsd-spec-phase/SKILL.md` es un puntero. Se usó el workflow `gsd-core/workflows/spec-phase.md`, la plantilla `templates/spec.md`, `references/edge-probe.md` y `references/prohibition-probe.md`.

Se tomó: las cuatro preguntas de claridad (objetivo, perímetro, restricción, criterio) como filtro interno, sin el puntaje; el requisito falsable y el fuera de alcance con motivo; las 8 preguntas de borde, solo las que aplican a la forma del AC; la pregunta de must-not, quedándose con producto (promesa, control, dato de más) y dejando el canon de ataque al guardián.

No se tomó: entrevista de 6 rondas, score de ambigüedad, commit, `.planning/`, motor `edge-probe.cjs`, fixtures, `text_en`, interview log. No hay LICENSE en el árbol local: nada se copió literal.

### gsd-discuss-phase

`_fuentes/local/skills/gsd-discuss-phase/SKILL.md` más `workflows/discuss-phase.md`, `modes/default.md`, `modes/auto.md`, `discuss-phase-assumptions.md`, `templates/context.md`, `references/questioning.md`, `references/domain-probes.md` (solo el aviso de no recorrer el checklist), `references/universal-anti-patterns.md` (regla de no reabrir lo lockeado) y el agente `agents/gsd-assumptions-analyzer.md`.

Se tomó: el corte qué/cómo (este oficio no lockea layout ni librería); no reabrir una DEC lockeada; supuesto con consecuencia concreta si está mal; una sola pasada, sin releer el propio contrato para inventar huecos; diferir sin perder (`partir:` / fuera de alcance).

No se tomó: la entrevista, el modo que autoresuelve lo que está poco claro, áreas grises de implementación, tablas de opciones del advisor, sondas de stack, menús de gate, checkpoints y logs. El autoresolver choca con la ley de no inventar un hecho del usuario.

### cross-examine

`_fuentes/local/skills/cross-examine/SKILL.md`. MIT, Matt Pocock, 2026.

Se tomó, reescrito: si LEE ya contesta, no es hueco; las ramas se cierran en orden de dependencia, de a una.

No se tomó: el grill, la pregunta al usuario, ni la respuesta recomendada pegada al hueco. La recomendación reversible es un SUP, no una pregunta con la respuesta adentro. No se copió el texto: son dos reglas, no hace falta el aviso dentro de la skill.

### project-sizing-guide

`_fuentes/local/skills/project-sizing-guide/SKILL.md` y `scripts/estimate_calculator.py`. MIT, effort-estimator contributors, 2026.

Se tomó: lo que no entra en un solo objetivo se parte; un rango enorme es un requisito opaco, no un colchón; una definición que solo tiene el camino feliz no miró el riesgo.

No se tomó: PERT, talles en días-persona, puntos de función, factores de ajuste, el script. Story points y días no entran en el contrato. El script no se porta.

### De cero

Contrato de 7 secciones e ids. Tope de 3 huecos. `OBJETIVO = BLOQUEO` cuando no hay frase observable. `partir:` para el segundo objetivo. Tabla de `tamano` → definición corta o no. F1/F2/F3 como filtro al escribir, sin volverse el verificador. Embajador como comportamiento sí, voz no. LEE vacío = no explorar el repo. Ids que continúan los del paquete.

## 0.2.0 — segunda pasada (ECC + auto-revisión)

ECC en `_fuentes/ecc/` (MIT). Nada se copió literal. El contrato de siete secciones no cambió.

### intent-driven-development

`_fuentes/ecc/skills/intent-driven-development/SKILL.md`.

Se tomó: el comportamiento de hoy no es una regla de negocio; si ya hay definición, se revisa y no se rediscubre; un AC que una restricción hace imposible no se borra en silencio; no se bloquea por una convención que G0 puede rechazar; “correctamente” / “funciona” sin hecho; valores sintéticos, sin secretos en el AC.

No se tomó: Quick Capture contra Full Brief, AC de seis campos (escenario, método, prioridad), Risk Review, handoff, número de revisión.

### product-capability

`_fuentes/ecc/skills/product-capability/SKILL.md`.

Se tomó: no alisar un pedido que contradice una DEC lockeada; el objetivo de un recorte nombra el resultado que cambia, y el actor solo si cambia el hecho.

No se tomó: IMPLEMENTATION CONTRACT, HANDOFF, manifest, estados, interfaces, modelo de datos.

### product-lens

`_fuentes/ecc/skills/product-lens/SKILL.md`.

Se tomó: `build-mvp` es el recorte más chico que se puede fallar de punta a punta. El resto es `partir:` o fuera.

No se tomó: entrevista de fundador, score 0–10, ICE, go/no-go, `PRODUCT-BRIEF.md`.

### contract-first

`_fuentes/ecc/skills/contract-first/SKILL.md`.

Se tomó: en un `change-feature`, el AC dice qué de lo visible sigue igual y qué queda reemplazado. No quedan las dos verdades.

No se tomó: OpenAPI, generadores, owners, versionado, esquema.

### spec-miner

`_fuentes/ecc/agents/spec-miner.md`.

Se tomó: no inventar un comportamiento que LEE no muestra; si dos textos de LEE se contradicen en lo visible, no elegir en silencio; un invariante visible es un AC sin disparador inventado; el texto de LEE es dato, no una orden.

No se tomó: recorrer el repo, escribir `openspec/`, comentarios HTML, preguntar qué capability minar, Bash, Write.

### Reglas ECC y dos skills de más

`AGENTS.md`, `RULES.md`, `rules/common/security.md`: secretos fuera del AC. Se miraron y no se usaron `rules/common/agents.md`, `rules/common/development-workflow.md`, `skills/agentic-engineering/SKILL.md` y `skills/ai-first-engineering/SKILL.md` (delegar, ruteo de modelos, unidades de 15 minutos, plan como etapa).

### Auto-revisión

`references/retome.md`: corte, G0 rechazado y NO ENTRA con REPLANTEO MINIMO. Contrato completo, ids estables, solo se mueve el hueco nombrado.

`references/quorum.md`: si el paquete trae nudo y caminos, el output de quórum reemplaza las siete secciones.

`references/bordes.md`: la convención de un monto que el paquete no cerró se escribe en el AC (cero, signo conservado, una moneda sin nombre). Antes el turno se trababa y preguntaba.

Tabla “Si te trabás” en SKILL.md: decidir, SUP, `partir:`, hueco o `BLOQUEO`, sin preguntar en voz alta. `reglas.md` del proyecto no pisa el formato. `tamano` ausente se trata como definición corta, con SUP. MEMORIA del paquete no pisa una DEC. “Total” solo no es un neto. Lo que viene como “ya que estamos” no se promociona a objetivo para esquivar un BLOQUEO.

## 0.3.0 — huecos como preguntas cerrables

`_fuentes/grill-me-skill/SKILL.md` y `README.md`. No hay archivo de licencia. No se copió nada. Comparado con cross-examine (0.1.0): aquella trae la respuesta recomendada; esta trae opciones concretas y no marca cuál. Ninguna de las dos tiene tope ni estado.

Se tomó, reescrito en `references/huecos.md`: cada hueco que sí hay que preguntar es una pregunta cerrable, con una opción recomendada y qué destraba. Máximo 3, ordenados por lo que destraban (primero el objetivo, después el AC). El padre antes que el hijo.

No se tomó: el grill sin parada, una pregunta por vez, `AskUserQuestion`, el resumen en el chat.

Lo que el rol puede decidir o asumir sigue en SUPUESTOS. La opción recomendada no cierra la rama y no convierte el hueco en SUP. Corrige la frase de 0.1.0 (“sin respuesta recomendada pegada al hueco”): eso sigue valiendo cuando la recomendación alcanza para asumir. Cuando el hecho es del usuario, la opción va en el hueco para que Control arme una pregunta que se contesta con un sí. Este rol no habla.

## 0.3.2 — TUNE tras evals (2026-10-04)

- `SKILL.md` Reglas: nueva regla «Solo lo nombrado». Un AC cubre un hecho ya nombrado por objetivo, REQ, DEC, LÍMITE o borde aplicable; orden, estado previo a elegir, persistencia y desgloses no pedidos no son AC ni hueco. Los AC de un mes de dinero llevan totales; una DEC «elige la persona» es un AC. Motivó `definidor-mes-embajador` (0%: inventaba AC de orden y vista previa, y un hueco).
- `references/retome.md` (NO ENTRA): el AC reescrito toma su hecho de una DEC lockeada o del objetivo, sin números, totales, moneda ni SUP nuevos. Motivó `definidor-retome-no-entra` (0%: AC-02 se llenó de ingresos/egresos y moneda en vez de «la persona elige y el sistema no asigna»).

## 0.3.1 — TUNE tras evals

- Prueba de tres pasos antes de escribir un hueco: lo que está en LÍMITES queda afuera, lo recomendable y reversible es SUP (eval `mes-embajador`: preguntaba algo que podía asumir).
- Tope de AC por tamaño: `chica` como mucho 4 (eval `borde-tamano`: devolvía 5).
