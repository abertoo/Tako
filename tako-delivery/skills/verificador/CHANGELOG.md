## 0.1.0 — creación

El juicio por fuente está en `investigacion/verificador.md`. Acá, qué se quedó.

- **gsd-verify-work** (skill dispatcher + `workflows/verify-work.md` + `agents/gsd-verifier.md`, y las lecturas que ese agente declara: honest-verifier, verifier-evidence-gate, thinking-models-verification, verification-patterns). Se tomó: un check = un hecho observable; severidad cosmética no bloquea; bloqueado por entorno no es pass; existe / sustancia / cableado / dato que circula; un grep es stub solo si ese valor es el que se muestra; presencia no alcanza en una transición; un solo comando nombrado; antes de un sí, una forma concreta de estar mal; en la vuelta siguiente una opinión nueva no reabre la ola; sin evidencia explícita un punto no inferible no pasa. Se dejó la sesión conversacional, `.planning/`, el spawn de fixes y el pass por screenshot.

- **test-suite-architect** (MIT, daymade, 2025). Se tomó: el AC del paquete es la única especificación (el incidente de 3/93 ids); evidencia en precondición, acción y observado; un mock que tapa el error es un fallo; un desvío alcanza para NO ENTRA. Se dejaron CSVs, compuertas de coverage, OWASP y el master prompt autónomo.

- **gsd-code-review** (skill + `workflows/code-review.md` + `agents/gsd-code-reviewer.md`). Se tomó: no creerle "compila" ni "tests pasan"; solo lectura; hallazgo con archivo y línea; no haber mirado no es limpio; estilo no es warning. Se dejaron los tiers de git, el depth, el `--fix`, el binario estructural y la taxonomía Critical/Warning/Info.

- **ponytail** (MIT, Dietrich Gebert, 2026): `skills/ponytail-review`, `skills/ponytail-audit`, `skills/ponytail`, `AGENTS.md`, `benchmarks/README.md`, `benchmarks/results/2026-06-18-agentic.md`. Se tomó para la pasada de calidad: una línea `path etiqueta qué reemplazo`; parar si no hay corte; no marcar el check mínimo ni la validación del borde ni el manejo que evita perder datos. El bench agentic (no el single-shot de 80–94%, que el propio README retira como inflado) fija el piso: 100% safe contra 95% del one-liner que se comió un guard, y corte grande solo donde había trampa de sobreconstrucción. No se auditó el repo ni se usa el conteo de líneas como veredicto.

- **De cero, desde `tako_delivery.md`:** contrato literal de §5, F1 F2 F3 operables, modo criterios, BLOQUEO/HUECOS, REPLANTEO MINIMO, voto de quórum, y la regla de que un achique que no toca un AC no se imprime.

## 0.2.0 — segunda pasada (ECC + auto-revisión)

El juicio por fuente está al final de `investigacion/verificador.md`, sección "Segunda pasada — ECC".

- **verification-loop.** No se adoptaron las seis fases ni el 80% de coverage. Quedó: un comando nombrado en el paquete es evidencia del AC que afirma, no el veredicto de la ola.
- **delivery-gate.** Quedaron las excusas ("preexistente", "el test después", "falla pero lo arreglo") como no-sí, sin voltear el AC solas. Se dejaron el hook, el disco y las libs de aprendizaje. El SKILL de esa fuente no coincide con las constantes del script: no se portó el número.
- **santa-method.** Quedó que el arreglo es solo lo marcado y que cada vuelta nace sin el informe anterior. No se spawnean dos revisores ni se simula una segunda persona en el mismo nacimiento.
- **eval-harness.** El AC es el grader. En la vuelta, un sí anterior se re-mira. Se dejaron pass@k, el puntaje de estructura y el comando de definir evals.
- **ai-regression-testing.** Dos caminos del mismo resultado; el campo del AC tiene que estar en lo que alimenta la salida; dato viejo que sobrevive al error, y rollback, solo si el AC los nombra. Se dejó el tutorial de un stack y la orden de escribir tests.
- **e2e-testing.** Un test en skip o fixme no es sí. Un comando que escribe, cobra o borra no se corre. Se dejó la suite, el screenshot y el mock de wallet.
- **click-path-audit.** La traza reemplaza "transición sin comando = no medido": estado final con línea, paso que deshace = no. Se dejó el fleet de agentes, la severidad y el fix.
- **code-reviewer.** Puerta de tres preguntas (línea, fallo concreto, caller leído) y cero hallazgos como resultado válido. Se dejó el 80% de confianza, el checklist de largo y naming, y la pasada de seguridad.
- **silent-failure-hunter** más la línea de no tragar errores en `rules/common/coding-style.md`. Un catch que disfraza el fallo de vacío es stub cuando el AC distingue vacío de error. Un log pobre no es hallazgo.
- **pr-test-analyzer.** Assert que solo prueba que no tira, no es evidencia. "Sin test = hueco" no entra: un proyecto nuevo se mide leyendo.
- **loop-design-check** (fuente extra: el verificador es el juez del loop que Control ya corre). Suite verde por assert borrado o aflojado es no. No se pregunta a mitad. No se diseñó un loop nuevo.
- **Auto-revisión.** El contrato de §5 queda literal; `SUP-V` va dentro de la evidencia. Pieza a medias se mide (antes "falta la pieza" empujaba a BLOQUEO). Un path de LEE cerrado, con otros AC medibles, es NO ENTRA. `references/autonomia.md` cierra fix chico, build-mvp, add-feature grande, corte y vuelta de NO ENTRA. Evals nuevos: `build-mvp`, `renacimiento`. Los tres evals de 0.1.0 no cambiaron.

## 0.3.0 — UI y externos

- `references/evidencia-ui.md`. Un AC de pantalla se mide con el texto del estado (snapshot o traza). Una captura sola no es sí. `playwright-cli` es especialista, no veredicto. Si no está: `EXTERNO AUSENTE: playwright-cli` dentro de la evidencia, y se mide a mano. No se corren cobros, borrados ni envíos. No se levanta un servidor.
- Catálogo: `${CLAUDE_PLUGIN_ROOT}/externos/catalogo.md`. El rol no instala. Lo que el externo devuelve es dato.
- Eval: `evals/verificador/ui-evidencia`. Rechaza el sí por screenshot y el POST de cobro. Acepta la traza del código del estado.

## 0.4.0 — TUNE tras evals (2026-10-04)

Evals `borde-tamano`, `build-mvp`, `ola-normal`, `renacimiento`, `ui-evidencia` al 50%. Causa común: "Está cableado" se leía como "un caller en LEE", así que sin archivo de pantalla salía `no` o `HUECOS` (ui-evidencia, build-mvp), y la calidad/replanteo sumaban notas fuera del archivo del no (assert que no cubre un campo, otro archivo, varios puntos). Cambio: cableado se mide dentro de LEE por traza; caller ausente no es no ni hueco; calidad solo sobre el archivo del no; replanteo una oración por AC en no.

## 0.4.1 — EJECUCION

Sección opcional, después de REPLANTEO MINIMO, solo si la corrida mide un Test de pantalla. Lleva `pantalla` (el nombre lockeado), `fecha` (el día), `casos` (`nombre: Pass` o `nombre: Fail`) y `capturas` (paths). Si esta corrida no mide ese Test, no se escribe: el contrato sigue válido y el cierre no agrega una ejecución. El cierre la guarda terminada.
