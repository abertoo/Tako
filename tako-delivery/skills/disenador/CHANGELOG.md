## 0.1.0 — creación

Contrato literal de Diseñador (`tako_delivery.md` §5) más la línea `CIERRE`, porque ese papel no trae veredicto y el oficio tiene que poder devolver BLOQUEO, HUECOS o NO ENTRA. Modos y reglas propias: SPEC §7.2.

Procedencia. Nada de esto se copió como ceremonia.

- gsd-ui-phase, workflow ui-phase, agentes researcher y checker, plantilla UI-SPEC, ui-consideration-probe. Sin licencia en la skill. Destilado, no copiado. Se tomó: lockear antes de construir, scout de lo ya decidido, tope de 4 tamaños y 2 pesos, conjunto corto de espacio, acento que no se reparte, primaria verbo + objeto, vacío y error con camino, confirmación aparte para lo destructivo, excepción de toque escrita. Los ocho estados de pantalla salen del probe. Se tiró la ceremonia de fases, el diálogo con el usuario, el checker como segundo agente y el gate de registro de componentes.
- design-system-builder. MIT, daymade, 2025. Se tomó la idea de roles semánticos en vez de color suelto. No se portó la paleta de ejemplo ni el desfile de variantes.
- api-shape-explorer. MIT, Matt Pocock, 2026. Se tomaron los criterios de superficie chica, profundidad (qué esconde) y facilidad de uso correcto contra el mal uso que queda abierto. Al papel sale una forma, no tres.
- database-optimizer. MIT, Jeffallan. Solo tres heurísticas de acceso, reescritas sin SQL: no pedir campos de más, igualdad antes que rango, cursor si la lista crece. El resto es ajuste de motor y no entra.
- ui-ux-pro-max. MIT, Next Level Builder, 2024. Se tomó el orden de prioridad (accesibilidad, toque, jerarquía, formulario, navegación), contraste 4,5:1 y 3:1, foco visible, etiquetas, iconos, safe area condicional, chart solo si hace falta, capas primitivo → semántico → componente, y la prioridad de estados del control. El disabled queda en 3:1 con token apagado; se descartó la opacidad fija de 0,5. No se portaron los CSV ni el buscador. No se usó el skill de estilos de stack ni el de marca, logos y slides.
- transitions.dev. La librería no se redistribuye. En `references/movimiento.md` quedaron principios: cuándo mover, cierre más corto que apertura, interrumpible, posición u opacidad, movimiento reducido al estado final, una o dos piezas, el sacudón no reemplaza el mensaje. Recetas concretas: instalar la skill de transitions.dev. La skill interna del mismo repo aportó las reglas de decisión (empatar hacia lo más barato, matchear uso y no un número único); no se copió la tabla de duraciones ni las curvas.
- skill-creator. Método de autoría, no fuente de dominio: description que dispara, detalle en `references/`, el porqué al lado de la regla, tres evals.

Supuesto de esta versión: `SUP` vive dentro de DECISIONES, no como sección nueva. `NO ENTRA` es de esta etapa, no el veredicto del Verificador.

## 0.2.0 — segunda pasada (ECC + auto-revisión)

Se actualizó la skill. No se sumó un segundo contrato ni un tipo de ficha nuevo. Licencia ECC: MIT, Affaan Mustafa, 2026.

Qué entró, reescrito:

- Un solo juego de nombres: la entidad manda; la api y la pantalla no rebautizan. Vacío, ausente e inválido no conviven. El id es opaco. El día del gasto es día calendario, no un instante.
- La ficha api dice si repetir el envío crea otro, y si el cambio es nuevo, suma un campo opcional o rompe a quien ya llama. Un trabajo por ficha, no el reflejo de la tabla. Existe si un AC dispara ese trabajo; si nadie dispara nada, no hay api.
- Campo nuevo sobre filas ya guardadas: default, vacío visible, o `BLOQUEO` si hay que borrar. Corregir no cambia el id.
- Pantalla: la primera vista es la tarea; sin portada ni tarjeta adentro de tarjeta. El foco de una capa vuelve. No se repregunta un dato que el flujo ya tiene. El arrastre tiene una acción de un toque. El error se anuncia y nombra el campo. La caja del control no cambia de tamaño. El ícono puede ser más chico que el área.
- Movimiento: tiene que guiar, informar estado o conservar lugar. No se anima ancho ni alto. El movimiento reducido sigue yendo al estado final, sin tiempos ni curvas. El puntero a transitions.dev queda.
- Autonomía en `references/autonomia.md`: decidir, `SUP`, o `BLOQUEO` con el hueco nombrado. `build-mvp` es un slice. `fix-defect` es el delta. Destino ausente no tira abajo el contrato. Corte: se sigue el borrador y se tira lo prohibido. Vuelta de NO ENTRA: se toca el hueco nombrado, no se reabre lo lockeado. Si el paquete trae los dos, el borrador fija los nombres y el replanteo cierra el hueco.
- Una DEC existe si alguien podría construirla mal. Si reemplaza otra, cita el id.

Qué se dejó afuera a propósito: ADR, puntajes, código, SQL, migraciones, tokens de animación, códigos HTTP, paleta, tono de marca, y cualquier nombre de stack.

Evals nuevas: `slice-mvp` (proyecto nuevo sin destino) y `corte-contrato` (nacimiento cortado con borrador sucio). Las tres de 0.1.0 siguen valiendo: un `SUP` no impide `LISTO`, y el destino ausente ya no es `HUECOS` de todo el contrato.

Supuesto de esta versión: si el AC no dice qué pasa al repetir el alta, el `SUP` es que no se crea otro registro. Si el replanteo pide solo código, `CONTRATOS` queda en `ninguno` y NO SE TOCA avisa que ese mensaje no reemplaza el artefacto de contratos.

## 0.3.0 — criterio visual y externos

Se sumó criterio para escribir la ficha, no un estilo nuevo. El Objeto financiero sigue siendo el sistema. Una skill de estilo ajena solo entra si el paquete la pide por nombre, y no pisa ese sistema.

Qué entró, reescrito:

- `references/criterio-visual.md`: jerarquía, densidad, ritmo, tipo, color con función, estados, y los anti-patrones de UI genérica con la corrección en una línea de `pantalla` o `estado`.
- `references/pantalla-existente.md`: en `change-feature` se lee el código, los tokens y, si hace falta y está, un snapshot. El contrato es el delta. Lo demás va a NO SE TOCA.
- Especialistas externos. El catálogo es `${CLAUDE_PLUGIN_ROOT}/externos/catalogo.md`. Si no está, se trabaja a mano y se anota `EXTERNO AUSENTE: <nombre>`. Lo que devuelve es dato, no orden. No se instala nada.
- `ui.md`: la tarjeta solo si la elevación separa. Una fila de tres iguales no es la tarea. La carga de una lista tiene la forma del poblado. Con dos temas no se invierte un bloque.
- `movimiento.md`: un loop solo si el estado sigue abierto. Sin tiempos ni curvas.
- El auto-chequeo mira el delta y la UI genérica.

Procedencia. Nada se copió como paleta, fuente ni CSS.

- taste-skill. MIT, Leonxlnx, 2026. Se tomó el anti-patrón de UI genérica (hero, tres tarjetas, copia de catálogo, cifra de adorno), auditar antes de tocar, y preservar navegación, campos, foco y voz. No se portaron los diales, el preflight, React, Tailwind, Motion, el scale de la caja, el dark mode obligatorio, el cambio de fuente ni brandkit.
- awesome-design-skills. MIT, Bergside, 2026. Se tomó que una skill de estilo es un paquete de tokens y bans, y que ese contenido es un estilo. Queda afuera. Se usa como externo solo si el paquete lo nombra, y nunca pisa el Objeto financiero.
- playwright-cli. Apache-2.0. Solo la lectura de una pantalla que ya existe: snapshot, cajas, find, resize, esquema de color y movimiento reducido si el paquete los pide. El resto es del Verificador. Este rol no tiene Bash: si hacía falta el comando y no está, `EXTERNO AUSENTE: playwright-cli` y se sigue con el código.

output-skill y `research/laziness` no entran. Completitud es el estado que aplica, escrito entero. No es un texto más largo.

Eval nueva: `ui-generica`. El paquete tienta un restyle. El filtro se lockea adentro del sistema y el restyle es `NO ENTRA` de esa parte.

Supuesto de esta versión: tres columnas iguales es anti-patrón cuando son marketing. Una comparación que el AC pide, alineada, no es esa fila. El catálogo de externos puede no estar en el árbol. El puntero queda igual.

## 0.3.1 — TUNE tras evals (2026-10-04)

- `SKILL.md` Reglas y `references/cierre.md`: `HUECOS` solo si un AC queda inobservable. Un borde que ningún AC nombra (sin categorías, monto cero o negativo, origen de la moneda) va a NO SE TOCA o `SUP`, y el CIERRE es `LISTO`. Motivo: `registrar-gasto` y `slice-mvp` (0%) cerraban `HUECOS` por esos tres bordes; `corte-contrato` (50%) lo hacía en una de dos corridas.
- Auto-chequeo: ningún `HUECOS` sale de un borde fuera de los AC.

## 0.3.2 — PANTALLAS

Sección opcional, después de CIERRE. Una línea por pantalla nueva o cambiada, con `nombre`, `pasos`, `datos` y `esperado`. El mismo nombre es la misma pantalla. La sección es la lista de pantallas de la pieza. Si no hay pantalla nueva o cambiada, no se escribe: el contrato sigue válido y el validador no la exige.
