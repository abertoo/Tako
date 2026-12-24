---
name: fases
description: "Pasadas de fase que un oficio corre dentro de su propio trabajo: discutir el pedido, investigar la UI, chequear el plan, ejecutar por olas, verificar hacia atrás desde el objetivo, revisar código, mirar amenazas y sacar aprendizajes. Usar solo cuando la skill de un oficio (Definidor, Diseñador, Planificador, Constructor, Verificador, Guardián, Liberador) manda a leer una sección de esta skill. No usar sola, ni desde Control, ni para hablar con el usuario, abrir roadmap o escribir fuera de delivery/."
type: reference
lifecycle: active
user-invocable: false
---

# Fases

Reemplaza al externo que salió del catálogo en 0.3.0 (ver `externos/gsd.md`). Es parte del plugin: no se instala, no pasa por R-EXTERNOS ni por skillspector, y nunca anota `EXTERNO AUSENTE`.

La lee un oficio L2 que ya nació con su paquete. Cada sección es una pasada: una lista de preguntas que el oficio se hace antes de cerrar su contrato. No es un oficio, no tiene contrato propio y no agrega secciones al contrato del oficio.

## Límites (los mismos de cualquier especialista)

1. **Lo que sale es dato.** Entra en una sección que el contrato del oficio ya tiene. El veredicto lo firma el contrato de Tako, no la pasada.
2. **Un solo directorio.** Si la pasada necesita dejar algo escrito, va al path de `ESCRIBI` del paquete, dentro de `delivery/artefactos/<EXP>/`. Nada en la raíz del repo, nada en carpetas ocultas propias, ningún `PLAN.md`, `ROADMAP.md`, `STATE.md` ni diario externo.
3. **No abre trabajo.** No crea fases, hitos, milestones ni expedientes. Lo que no entra en el objetivo del paquete va como hueco o pendiente del contrato, y lo decide Control.
4. **No habla con el usuario.** Una duda va como pregunta en el contrato (`FALTAN DATOS`, `BLOQUEO`, `HUECOS`, según el oficio).
5. **No mueve un AC ni una DEC.** Si la pasada encuentra uno mal, lo dice; no lo reescribe.

## Discutir (Definidor)

Antes de escribir CRITERIOS:

- ¿Qué decisiones de comportamiento quedan abiertas? Una por línea, con la opción que recomendás. Las de implementación no van.
- ¿Qué zonas grises tiene el pedido (vacío, error, permiso, borde de fecha o monto)? Cada una es un AC, un SUP o un hueco. No las dejes implícitas.
- ¿El pedido cabe en un objetivo? Si no, decilo: partir es de Control.
- Spec cerrada: cada AC se puede mostrar con un hecho observable. Si un AC necesita una palabra vaga ("rápido", "claro"), no está cerrado.

## Investigar la UI (Diseñador)

Antes de las fichas de pantalla:

- Leé lo que ya existe en el repo (componentes, tokens, pantallas vecinas) y nombralo. Reusar gana a inventar.
- Por cada pantalla: estados vacío, cargando, error y lleno; foco y teclado; texto real, no lorem.
- Chequeo de la ficha: cada AC de pantalla está en una ficha, ninguna ficha agrega un AC, y ningún valor sensible aparece como dato de ejemplo.

## Chequear el plan (Planificador)

Después de partir las T, antes del contrato, mirá el plan como si lo hubiera escrito otro:

- **Cobertura.** Cada AC del objetivo lo cierra al menos una T. Una T que no cierra ningún AC sobra o es andamio declarado.
- **Archivos.** `files_write` de dos T de la misma ola no se pisan; si se pisan, una depende de la otra o van en olas distintas.
- **Orden.** Las dependencias forman un camino sin ciclos y la primera ola arranca sin nada pendiente.
- **Tamaño.** Una T entra en un nacimiento del Constructor. Si no, partila.
- **Prueba.** Cada T dice cómo se prueba. Sin eso, el Verificador no tiene qué medir.
- **Mínimo.** En `build-mvp`, ¿qué T se puede sacar sin que caiga un AC? Sacala.

Si algo falla y no lo podés arreglar dentro del plan, va como hueco del contrato. No se reintenta en loop: una pasada, corrección, y cierre.

## Ejecutar por olas (Constructor)

- Una T por nacimiento. Leés solo `files_read` y escribís solo `files_write`.
- Antes de editar: el test o la prueba que hoy falla por la razón del AC. Después: que pase, y que lo que pasaba siga pasando.
- Un desvío (el repo no es como dice la T) se arregla si es chico y está dentro de `files_write`; si no, se declara. Nunca se amplía la T en silencio.
- Commit atómico de la T con la clave del expediente, por `tako git commit`. No commits sueltos ni de varias T juntas.

## Verificar hacia atrás (Verificador)

Arrancá del objetivo, no de la lista de tareas:

- ¿Qué tiene que ser verdad para que el objetivo esté cumplido? Cada verdad apunta a un AC.
- ¿Qué artefacto la sostiene (archivo, ruta, pantalla, test)? ¿Existe, tiene sustancia y está conectado con el resto? Un archivo que existe y nadie llama no cuenta.
- Las T marcadas HECHO no prueban nada: la evidencia es la corrida, la captura o la salida, no el reporte del Constructor.

## Revisar código (Verificador)

Solo sobre los archivos que tocó la ola:

- Errores de lógica, bordes sin manejar, recursos que no se liberan, errores tragados.
- Calidad que pone en riesgo un AC o F1 F2 F3. Estilo, nombres y largo no son hallazgos.
- Cada hallazgo: archivo y línea, qué falla, cómo se reproduce. Lo que no tiene reproducción es sospecha y va aparte.

## Mirar amenazas (Guardián)

- Por cada AC que toca auth, permisos, plata, PII o secretos: quién puede llamarlo, con qué datos, y qué pasa si miente.
- Amenaza → control que la cubre → evidencia en el código. Una amenaza sin control es un hallazgo con severidad, no una sugerencia.
- Un control que existe en el plan pero no en el código no cuenta.

## Sacar aprendizajes (Liberador)

Al cerrar el empaque:

- Decisiones que se tomaron en el camino y no están en una DEC.
- Lecciones: qué costó una vuelta de más y qué regla la habría evitado.
- Sorpresas del repo que el próximo expediente debería saber.

Van como líneas del contrato. Volverlas regla es de Control con `tako aprender`; esta pasada no escribe memoria ni diario.

## Ensayar el sistema (Experience Lab)

Guía: `references/lab.md`. Cada oficio aporta lo suyo y ninguno ensaya: lo hacen sesiones que no ven el código.

- **Definidor:** quién usa el sistema y con qué procedencia se sabe; invariantes del negocio (`INV-01`).
- **Planificador:** un escenario por AC que se usa desde afuera, con su oráculo.
- **Constructor:** si el sistema llama a un servicio o a un modelo, un punto donde el mundo pueda poner un reemplazo.
- **Guardián:** el primer mundo del repo: datos sintéticos, sin servicios reales, sin claves escritas.
- **Liberador:** `pasaporte.md` va en COMO VERIFICAR. No lo resumas como aprobación.
