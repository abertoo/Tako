Leé este archivo cuando un paso nombra una R-*: solo esa rutina. Con `tako guia` se lee de a una sección, sin cargar el archivo entero.

# Rutinas

No son etapas. Cada paso de `etapas.md` las llama por nombre. Corré solo la que el paso nombra.

Id omitido = expediente activo. Roles sin tilde.

---

## R-NACER(rol, tarea)

El CLI hace los pasos 1–4 del doc (paquete que entra en el contexto, skill la carga el subagente, LEE de este turno, nacimiento vivo, checkpoint antes de despachar). Control hace el despacho, la validación y el cierre.

No llames `tako paquete` antes de `tako nacer`. El paquete lo escribe `nacer` y te imprime el path.

```text
tako nacer --rol constructor --paso E4.4 --tarea T-01 --hacer "…" --lee a,b
```

`--tarea` solo si hay T. `--lee` es lista separada por comas, paths de este turno. `--hacer` es el input del paso (qué tiene que lograr), no el expediente.

Niega, y no reintentás a ciegas, si: hay HALT, `estado=bloqueada`, un gate `pendiente`, otro nacimiento vivo, o el rol está apagado en la máscara. Leé el mensaje y resolvé esa condición (restart, desbloqueo, gate, o no nazcas).

Paralelo (solo E4.3, locks ya tomados):

```text
tako nacer --rol constructor --paso E4.4 --tarea T-02 --paralelo --hacer "…" --lee a,b
```

Quórum (R-QUORUM): sumá `--quorum`.

Despacho, con lo que imprimió `nacer` (`nacimiento_id`, path del paquete, `subagent_type`, `model`):

```text
Agent(subagent_type="tako-delivery:constructor", model=<el que imprimió nacer>,
      prompt="PAQUETE: <path>\nLeé tu paquete y devolvé tu contrato.")
```

En sesión interactiva el oficio vuelve en segundo plano y su entrega llega sola: cerrá el turno, no sondees con `sleep`. En `claude -p`, sumá `run_in_background=false` y esperalo.

El `subagent_type` sale con namespace `tako-delivery:<rol>`. No uses otro. No leas la skill del oficio: el agent la carga solo.

Mientras está vivo: no edites la pieza, no leas “para adelantar”, no nazcas otro rol (salvo los `--paralelo` ya lanzados).

Otro modelo (p. ej. Grok) para un L2: es elección del usuario, no del plugin. Si se usa, pasa por el mismo `tako nacer`, `tako validar` y `tako cerrar` que un Agent: el modelo recibe el path del paquete, su salida se guarda como artefacto y se valida. Si el modelo no responde o no está logueado, no dejes archivos sueltos en `delivery/artefactos/`: `tako cerrar` no corre y el nacimiento se renace con el Agent.

Al volver:

1. No copies el mensaje final: si el oficio no escribió su archivo, nombrá uno que no exista, `delivery/artefactos/<id>/<archivo>.md` (primera entrega `v1`, cada devolución del mismo artefacto sube `v`), y `tako cerrar` lo escribe desde su transcript. Si existe, tiene que ser lo que el oficio escribió o dijo: `cerrar` rechaza un contrato editado.
2. `tako validar --rol constructor <archivo>` si el archivo ya existe; si no, `cerrar` valida igual.
3. Lista huecos → una devolución: otro `tako nacer` del mismo rol y paso, `--hacer` con el hueco nombrado. No reescribas el contrato vos. Un corte de contexto (RENACER, HALT `tope_contexto`) no es esta devolución y no suma. La primera vuelta después del corte es la primera entrega.
4. Segunda vez sin contrato, sin corte de por medio → `tako bloquear --pregunta "el rol no entrega el formato" --recomendado "…"`. El mismo texto de BLOQUEO dos veces también bloquea. Dos cortes seguidos no son ese caso: no bloquees por el corte.
5. Forma válida → `tako cerrar --artefacto <clave> --archivo <archivo>`. Tokens: si el runtime o `sesion.json` te dejaron números, `--in N --out N`. Si no, omitilos. El CLI registra `desconocido`. No inventes la cifra. No llames `tako tokens add` además: `cerrar` ya suma.

`cerrar` pone `nacimiento=cerrado` y el puntero. Después de eso el subagente no se reusa. El próximo turno es otro nacimiento.

Claves: `definicion`, `contratos`, `plan`, `construccion-T-01`, `verificacion-ola1`, `verificacion-criterios`, `guardian`, `empaque`, `quorum`.

Devolvé el contrato ya validado al paso que te llamó. El paso decide ENTRA, BLOQUEO, huecos. No completés secciones que faltan.

## R-TOKENS(área, nacimiento)

No hay tope. Hay registro. Nadie corta el trabajo por el número.

Áreas: `control`, `definidor`, `disenador`, `planificador`, `constructor`, `verificador`, `guardian`, `liberador`, `quorum`, `herramienta`.

El nacimiento de un oficio se anota en `tako cerrar --in N --out N`. No lo dupliques.

Para un gasto que no pasó por `cerrar` (quórum ya cerrado, herramienta, el propio Control si medís el turno):

```text
tako tokens add --area quorum --in N --out N
```

Queda como `declarado_manual`: es una cifra declarada, no medida, y el CLI no deja declararla como medida.

Sin números:

```text
tako tokens add --area control --in 0 --out 0 --fuente desconocido
```

`--in 0 --out 0` con fuente `desconocido` no es una medición. Es la fila que el ledger exige. No estimes “más o menos 2000”.

Leer, sin escribir:

```text
tako tokens
tako tokens --proyecto
```

El Liberador copia ese resumen al empaque. Control no lo pega en el chat.

## R-RETORMAR

El chat se cortó, la máquina se apagó, el usuario dijo `/DEV-RESTART`, o dijo seguí / segui / continuá.

No vuelvas a clasificar. No re-entrevistés. No abras id nuevo. No cambies `operacion`. No reabras un G0 `aprobado`.

```text
tako restart
```

Con id, si el comando lo trajo: `tako restart TK-DEL-0001`.

El CLI borra HALT e imprime una de cuatro. Sin id y sin activo lista los candidatos con su estado: elegí con `tako restart ID`.

| Imprime | Hacé |
|---|---|
| `CERRAR` nacimiento | El L2 ya escribió su artefacto antes del corte. Corré el `tako cerrar` que imprime. No lo renazcas. |
| `RENACER` rol / T | R-NACER del mismo rol, la misma T y el mismo paso. No arranques la etapa de cero. La pieza de ese nacimiento no está hecha. No la marques `lista` ni `entra`. |
| `SEGUIR` etapa / paso | Andá a ese paso en `etapas.md`. Si el nacimiento estaba cerrado y el artefacto valida, no re-nazcas ese rol. |
| `ESPERAR` gate / bloqueo | No es un corte. Repetí la pregunta que ya estaba. No avances. |

Si no hay checkpoint, el L0 es la verdad: `tako get paso_actual` y andá a ese paso.

RENACER reusa la consigna de `nacimiento.paquete`: copiá `--hacer` y `--lee`. No reescribas el alcance. No pegues el chat que murió. Si el archivo del paquete no está, reconstruí desde la T, el AC y `paso_actual`, y `tako add sup "consigna reconstruida del L0 tras el corte"`. El corte no cuenta como devolución de formato (R-NACER).

Si el activo está `hecha` y `tako tablero` tiene cola, no reabras la `hecha`. `tako activo` del primero y seguí `operaciones.md`. Si `tako restart` no habla de la cola, igual mirá el tablero. No hagas `tako new`.

En la primera respuesta después del restart, y solo en esa, hablá así:

```text
RETOMO TK-DEL-… etapa … estado …
CHECKPOINT  fecha · motivo
```

Las respuestas siguientes no repiten RETOMO. Si queda un tema abierto con el usuario, guardalo con `tako bitacora --quedo "…"`, no en el chat.

## R-HANDSHAKE(rol, tarea)

El hook `post-tool` mide a cada agente contra su propia ventana («420k de 1M; corte en 850k»). Hay dos avisos antes: seguí con la pieza. El corte es la única regla, y es esta rutina: 85% de la ventana. `tako context` lo muestra en vivo. Un oficio que llega al corte termina con un mensaje final HANDSHAKE en vez de su contrato: un resumen con HECHO, PENDIENTE (primero el próximo paso) y HALLAZGOS. La consigna no va: está en su paquete.

1. Un solo comando guarda el resumen y deja nacido el reemplazo. `--del-oficio` lo lee del transcript, sin copiarlo a mano (sin transcript, por stdin):

```text
tako handshake guardar --rol constructor --tarea T-01 --del-oficio
```

El CLI escribe `delivery/handshake/<id>-<n>.md`, lo registra como artefacto, deja bitácora y suma el resumen al mismo paquete, como ACTUALIZACION DE ESTADO; uno nuevo reemplaza al anterior. Si falta una sección, falla: no la completes vos. Si un control no deja nacer al reemplazo, dice cuál y con qué comando seguir.
2. Lanzá el reemplazo con lo que imprimió, igual que en R-NACER. No corras `tako nacer`: ya nació. Con `tako despachar` los dos pasos los hace el comando.
3. Contrato normal → seguí la etapa. Otro HANDSHAKE → volvé al paso 1. El CLI corta en 5 traspasos por rol+tarea: ahí R-BLOQUEAR (la T está mal partida o el paquete lee de más).
4. Un HANDSHAKE no es devolución de formato (R-NACER) y no suma vuelta.

Si el que llega al corte es Control: esperá y cerrá al oficio que esté corriendo, `tako handshake guardar --rol control` con las mismas tres secciones, `tako checkpoint --motivo contexto`, y una línea al usuario: escribí `/clear` y después «seguí». Al volver, el hook te da ese resumen si el expediente no avanzó: corré `tako restart` y seguí por PENDIENTE, sin re-entrevistar. HALT, gates y bloqueos se respetan. Control no se delega a un sub-agente.

En modelos de 1M, Claude Code compacta solo cerca de 367-400k, antes del corte: para llegar al 85% real, la persona sube `autoCompactWindow` en los settings de Claude Code; no lo configures vos. Si compacta antes, se sigue igual: vos con `tako restart`, un oficio releyendo su paquete.

## R-CHECKPOINT(motivo)

`motivo` = `etapa` | `contexto` | `tope_contexto` | `apagado` | `manual`.

No arranques un R-NACER nuevo adentro de esta rutina. Si hay nacimiento vivo, el CLI lo marca `interrumpido` y esa pieza no está hecha.

```text
tako checkpoint --motivo etapa
```

`/DEV-CHECKPOINT` usa `--motivo manual`.

Corte de contexto: no es esta rutina, es R-HANDSHAKE (deja el checkpoint `contexto`). `tope_contexto` lo escriben solos los hooks de compactación y cierre de sesión; no lo llames vos.

Si el motivo es `tope_contexto` o `apagado`, una línea y pará. No abras etapa ni el slice siguiente.

```text
CHECKPOINT HECHO. Al volver: /DEV-RESTART
```

`etapa` y `manual` no dicen esa línea. Siguen el paso que las llamó.

No escribas `sesion.md` a mano. Es vista. La escribe el CLI.

## R-PARTIR(pedido)

Un pedido gordo es más de un objetivo que se pueda fallar.

1. Listá los objetivos en frases que se puedan fallar. Si te sale un adjetivo, no es un objetivo: no lo cuentes.
2. Hay uno → un solo L0. Fin de la rutina.
3. Hay dos o más:

```text
tako partir --objetivo "…" --objetivo "…" --titulo "…" --titulo "…"
```

Un `--objetivo` por frase. El primero queda activo. El resto entra a la cola del tablero y no se ejecuta ahora. Padre común: lo escribe el CLI.

Cada hijo tiene sus AC, que se cierran cuando ese hijo entre a Discutir. No copies el pedido largo ni el manifiesto a cada uno.

Dos hijos en Ejecutar a la vez solo si R-PARALELO lo permite. Por defecto no abras el segundo en este turno. El siguiente se abre cuando este cierra `hecha`: `operaciones.md`.

## R-PARALELO

Dos T, o dos expedientes, al mismo tiempo. Regla: no se pisan writes.

1. Toda T declara archivos antes de R-NACER. Si el plan no los trajo, inferilos y anotalos en el lock. Sin lista, esa T no nace en paralelo: va en serie.
2. Choque write/write o write/read sobre el mismo path: no hay paralelo. Gana el que ya tiene el lock. El otro espera o se recorta la T.
3. read/read se permite.
4. Si dos expedientes quieren el mismo write, gana, en este orden: el que ya está `en_curso` en Ejecutar; si no, el id más viejo; `fix-defect` le gana a `refine-code`. El resto no se reordena por tipo.
5. Dentro de un expediente: ola en paralelo solo sin choque (E4.3).
6. Entre expedientes: un write-lock por path en el tablero. El segundo L0 no entra a Ejecutar sobre ese path. Puede Discutir, Diseñar o Planificar.
7. El quórum no toma locks de archivos.
8. Al `entra` o al abandonar: R-UNLOCK de esa T.
9. No abras un segundo L0 en Ejecutar “porque autonomía” si hay choque.

El chequeo lo hace el CLI al lockear. Si `tako lock` niega, no insistas con `--paralelo`.

## R-LOCK(T, writes, reads)

```text
tako lock T-01 --write a,b --read c,d
```

Anota en el L0 y en el tablero. Si el tablero ya tiene write en ese path, niega. La negativa vale: esa T no nace.

## R-UNLOCK(T)

```text
tako unlock T-01
```

Sin T, suelta todos los locks del expediente:

```text
tako unlock
```

Después R-COMPRIMIR si el paso no va a comprimir enseguida.

## R-BLOQUEAR(pregunta)

0. Corré R-AUTONOMIA con esa pregunta. Si resolvió, no bloquees. Seguí la etapa.
1. Si devolvió “preguntar”:

```text
tako bloquear --pregunta "una sola pregunta" --recomendado "…"
```

El CLI guarda `estado_previo`, pone `bloqueada` y exige bloqueo no vacío.

2. Bitácora, si `bloquear` no la dejó:

```text
tako bitacora --paso "bloqueada" --quedo "<qué quedó a medias>" --siguiente "esperar usuario"
```

3. Plantilla FALTAN DATOS. La pregunta va en PREGUNTO. Como máximo 3, y solo si son hechos distintos que la escalera no cerró. Una pregunta es lo normal.
4. Pará. No nazcas a nadie.

## R-AUTONOMIA(nudo)

Recorré en orden. Parar en el primer peldaño que cierre. El detalle de qué se pregunta está en `autonomia-quorum.md`.

1. ¿Está resuelto en L0, en una DEC, en la skill del oficio, o en un no negociable de `proyecto.md`?
   Sí → decidí. Si la DEC no existía: `tako add dec "…"` y `tako dec-lock DEC-0N`. Seguí. No preguntes.
   Una regla de negocio leída del código no está resuelta. No la lockees. Es SUP (paso 3) o pregunta.
2. ¿Es un cómo repetible que este oficio va a volver a necesitar?
   Sí → R-HERRAMIENTA. Seguí.
3. ¿Se puede seguir con un supuesto barato de revertir?
   Sí → `tako add sup "…"`. El SUP viaja en el paquete. Seguí. No lo escondas.
4. ¿Cumple disparo de quórum (`autonomia-quorum.md`)?
   Sí → R-QUORUM. Usá el camino. Seguí.
5. No se puede sin un hecho o un gusto del usuario → devolvé “preguntar” a quien te llamó (R-BLOQUEAR).

## R-HERRAMIENTA(oficio, hueco)

El hueco es “cómo se hace X en este repo” y va a volver. No pidas permiso para una herramienta interna.

1. Escribí lo mínimo (checklist o nota, menos de una página) en un archivo bajo `delivery/oficio/<rol>/`.
2. Registralo:

```text
tako herramienta --rol constructor --nombre como-se-hace-x --archivo delivery/oficio/constructor/como-se-hace-x.md
```

El CLI copia a `oficio/<rol>/herramientas/` y deja CHANGELOG.
3. Seguí el turno con ese path en `--lee` del próximo R-NACER.
4. Si la herramienta toca un no negociable o un repo ajeno → no la escribas. Devolvé “preguntar”.

GROW en caliente, con eval, solo si el error ya ocurrió: `aprendizaje.md`. Una herramienta preventiva sin error no es un aprendizaje.

## R-EXTERNOS

La pide el alta de cada repo o la persona. La elección vale solo para este repo. Sin su respuesta no se instala nada.

1. `tako init` ya trae la pregunta con lo recomendado para este repo: nombre, motivo, procedencia y alcance. Mostrala tal cual y aceptá que elija, saque, sume una skill suya o diga ninguna.
2. Guardá la respuesta: `tako init --capacidades a,b`, o `recomendadas`, o `ninguna`. Lo indispensable para trabajar va además en `--obligatorias`: sin eso validado el repo no llega a READY. Una skill de la persona entra con `--agregar nombre=RUTA` y no se modifica.
3. Instalar lo elegido. `tako externos instalar NOMBRE --seco` muestra origen, versión, licencia y alcance: mostráselo a la persona. Con su sí, el mismo comando sin `--seco`. Sin nombre, instala todo lo elegido. Las skills quedan solo en este repo y los programas en una carpeta de Tako, fuera del PATH.
4. CAUTION (`ESPERA TU OK`): mostrá score y hallazgos. Aceptar el riesgo es de la persona, como un gate: `tako externos instalar NOMBRE --acepto-riesgo`. NO SE INSTALA no se destraba.
5. Una skill instalada todavía no es una skill cargada. Si es obligatoria, invocala una vez: el hook registra el recibo. Sacar una de este repo: `tako externos quitar NOMBRE`.
6. awesome-design-skills es a pedido. Decilo. No inventes comandos (`externos/catalogo.md`). Si falta Microsoft C++ Build Tools, pasale el link (https://visualstudio.microsoft.com/es/visual-cpp-build-tools/) y que repita después; el resto queda pendiente.
7. Si un contrato de este turno trae `EXTERNO AUSENTE`, al cerrar el turno decile a la persona en una línea que ese especialista falta y que puede instalarlo con `/tako-delivery:dev-externos`. Una vez por sesión.

## R-ARRANQUE

La pide el hook de sesión (repo sin alta, o alta a medias o rota) o la persona. Hasta que el estado sea READY no hay expediente, oficio ni gate: el CLI y los hooks lo rechazan. Diagnosticar, configurar y reparar se puede siempre. El uso del repo sin Tako no cambia.

En cada paso decís **HAGO** (qué corrés), **TE TOCA** (qué hace la persona) y **CONFIRMÁ** (una sola decisión por pregunta). No mezcles la versión del plugin, el alta y la tarea en la misma pregunta.

1. Repo sin alta: ofrecela en una línea. Si no la quiere, `tako init --declinar` y seguí sin Tako. No insistas. Si el pedido ya nombra Tako («usá Tako», «con Tako Delivery»), el alta es lo pedido: arrancala sin ofrecer seguir sin Tako.
2. `tako arranque` muestra el estado, cada requisito con su evidencia y cómo repararlo. No toca nada.
3. `tako init` hace todo lo que no necesita una respuesta: ubica la raíz del repo, crea la base, releva el stack, arma el mapa, las vistas, los perfiles y el dashboard. Decí en qué raíz quedó. Si es un monorepo y la persona quiere acotar: `--raiz RUTA`.
4. Contestá con la persona las PREGUNTAS que imprime, de a una, y volvé a correrlo con la respuesta. Lo contestado no se vuelve a preguntar.
   - Jira es obligatorio: `tako init --jira CLAVE`. Si el proyecto mezcla nomenclaturas, `--prefijo P`. Si la persona pide marcar lo que cree Tako, `--etiquetas a,b`. Solo lee; no crea tipos ni toca la administración.
   - Credenciales, TE TOCA: la persona define `JIRA_URL`, `JIRA_EMAIL` y `JIRA_API_TOKEN` en el entorno de su usuario (en Windows con `setx`, en Linux o macOS en el perfil de su shell) y abre una sesión nueva. El token nunca pasa por el chat ni por el repo.
   - Especialistas: R-EXTERNOS.
5. Instalación de 0.3.2: `tako init` muestra qué migraría. Con el sí de la persona, `tako init --migrar` guarda un backup y migra.
6. `✗ runtime`: la sesión no ve todavía el plugin. Se registra solo con el próximo mensaje; si sigue, hay que abrir una sesión nueva.
7. Si avisa configuración vieja: `tako arranque --limpiar` (seco). Mostrá qué saca y qué migra; con el sí, `tako arranque --limpiar --aplicar`.
8. Git: `tako git config --base <rama> --push pr|directo` si la base detectada o el modo no son los que el repo usa.
9. `ALTA READY` → R-RETORMAR o la tarea. Si el repo ya tenía código y no hay nada relevado, ofrecé R-ADOPTAR. Si un corte dejó el alta a medias, `tako init` la retoma desde donde quedó.

## R-ADOPTAR

Para un repo que ya tenía código cuando llegó Tako. La ofrecés una vez, después de `ALTA READY`, si `tako conocer ver` no trae nada. No es un requisito para trabajar.

1. Leé por el índice: `delivery/INDICE.md`, las vistas sistema, componentes y testing. Después, solo lo que falte: README, contratos, tests de los flujos principales, CI y, si hay, los Requirements vigentes (`tako jira buscar`).
2. Anotá de 5 a 15 datos que cambien una decisión. Uno por comando, con su fuente:
   - `tako conocer agregar --tema negocio --texto "…" --fuente archivo:RUTA#LINEA` (queda observado)
   - `--fuente jira:CLAVE` (confirmado) · sin fuente (inferido) · `--estado desconocido` para una pregunta abierta.
   No anotes lo que se ve en un archivo en diez segundos. Nunca un secreto ni un dato de una persona.
3. Si dos fuentes se niegan: `tako conocer contradecir C-NNNN --texto "…" --fuente F`. No elijas vos.
4. Mostrale a la persona lo inferido, lo contradictorio y lo desconocido, hasta 3 preguntas. Su respuesta se anota con `--fuente persona`, o confirma uno con `tako conocer confirmar C-NNNN`.
5. Un dato inferido no es un requerimiento: si un AC depende de él, primero se confirma.
6. `tako conocer revisar` contrasta con Jira. Lo obsoleto ya no llega a los paquetes: volvé a mirarlo o `tako conocer retirar`.

Mover archivos es otra decisión, y casi siempre no hace falta: las vistas ya hacen navegable el repo. Si la persona lo pide o una carpeta mezcla dominios y eso ya causó errores:

1. `tako reorganizar plan --mover origen=destino --motivo "…"`. No toca nada. Mostrá qué mueve, qué reescribe, qué crea y lo de MIRÁ.
2. `NO SE PUEDE APLICAR` → sacá esos archivos del mapa. No lo fuerces a mano.
3. Lo aplica la persona: `tako reorganizar aplicar R-NNNN`. Corre las pruebas antes y después; si algo no da igual, restaura.
4. Va en su propio commit, sin cambios de negocio. Volver atrás: `tako reorganizar deshacer R-NNNN`.

## R-LAB

Alta del Experience Lab. Ofrecela una vez, cuando un expediente construye o cambia algo que se usa (web, API o programa) y `delivery/lab/` no existe. Sin el sí no se hace.

1. `tako lab init`. Muestra qué detectó y qué falta.
2. Escribí un mundo, la población y los escenarios del expediente con la guía `skills/fases/references/lab.md`. Lo que no sepas del arranque o de los datos, preguntalo: no inventes un comando.
3. `tako lab mundo ID` hasta que levante. Los datos son sintéticos. Nunca una base real ni una copia.
4. La web necesita `playwright-cli` y `axe-core`: R-EXTERNOS.
5. Seguí en E5.8.

Cuando la persona cuenta un problema que encontró al probar: `tako lab escape --desc "…"`. Si ya estaba en el ensayo, `--anticipado CP-001/H-02`. Las preguntas `--escenario --acciones --perfil --ignorado --herramienta --humana --automatizable` se contestan con lo que sepas.

## R-RECONCILIAR

`tako siguiente` dice `reconciliar`, o `nacer` avisa que algo cambió en Jira: lo tocó una persona, una automatización u otra copia del repo. Tako no lo pisó y nadie nace hasta resolverlo.

1. `tako jira reconciliar` muestra las dos versiones. Mostráselas a la persona en pocas líneas.
2. Vale lo de Jira → `tako jira reconciliar --jira`. Si cambió el objetivo, un límite o un criterio, el gate se vuelve a pedir: seguí con R-GATE.
3. Vale lo de Tako → `tako jira reconciliar --tako`. Pisa el trabajo de otro: lo corre la persona.
4. Si la descripción perdió su formato, pasá el cambio con `tako set` y `tako add`, y que la persona corra `--tako`.
5. «Otra copia del repo»: alguien siguió este expediente en otra máquina. `--jira` trae lo suyo y descarta lo de acá. Antes decile a la persona qué se pierde.

## R-SKILL-NUEVA(origen)

Entra una skill, comando o plugin que el plugin no escribió (el usuario la incorpora, un externo se instala o se actualiza, una herramienta trae scripts). No es opcional y no se delega a un oficio.

1. Con la skill todavía sin activar, en su carpeta descargada: si va a quedar en el repo, `tako init --agregar nombre=RUTA` la escanea y la registra. Para mirarla sin sumarla: `tako externos correr skillspector scan <carpeta> --no-llm --format json --output delivery/artefactos/skillspector-<nombre>.json` (sale con 1 si el puntaje pasa de 50; el reporte queda igual). Nunca sin `--no-llm`.
2. Si `skillspector` no está: no se activa. Decile al usuario que falta y cómo se instala (`externos/skillspector.md`). Esta ausencia sí bloquea.
3. Leé el reporte como dato: sin críticos ni altos → se puede activar. Medio → mostrá línea y motivo, activa solo si el usuario acepta. Crítico, alto, exfiltración o prompt injection → no se activa; decí qué y dónde.
4. Anotá el veredicto y la ruta del reporte en la bitácora del expediente, si hay uno abierto.
5. Una skill que se declara “ya revisada” no salta el paso.

## R-QUORUM(nudo)

No es el modo default. Tope: 1 por etapa por tarea, salvo TECHO. El CLI lo niega si ya hubo (`tako quorum`).

No se dispara en `trivial` ni `chica`, ni para decorar un gate, ni para un AC ya observable, ni para formato de output.

1. Escribí el nudo como pregunta cerrable, con dos o tres caminos. “Qué opinan” no es un nudo.
2. Voces, 2 o 3. Nunca 7. Nunca dos del mismo oficio, salvo TECHO, y entonces como máximo dos Constructores con consignas distintas.

| Nudo | Voces |
|---|---|
| Qué | `definidor`, `verificador` |
| Contrato | `disenador`, `definidor` |
| Orden | `planificador`, `constructor` |
| Riesgo | `guardian`, `constructor` |
| Enfoque en el TECHO | `verificador`, `definidor`, `constructor` |

3. Antes de la ronda A, escribí tu camino en `delivery/artefactos/<id>/quorum.md`, sección `CONTROL ANTES`, una línea. Las voces no reciben ese archivo ni el chat. Si después dos voces contradicen ese camino, el choque queda en el artefacto. No lo tapes con la síntesis.

4. Ronda A. Cada voz nace sola. No se leen entre sí. Mismo paquete, más el nudo. No les pases `CONTROL ANTES`.

```text
tako nacer --rol definidor --paso <paso que disparó> --quorum --hacer "NUDO: … CAMINOS: a | b | c. Devolvé CAMINO ELEGIDO, POR QUE en 3 lineas, QUE ROMPERIA ESTE CAMINO, VOTO ir|no-ir|ir-con-condicion."
```

Guardá cada contrato en `delivery/artefactos/<id>/quorum-<rol>-a-v1.md`. No hace falta `tako cerrar` por voz si el nacimiento de quórum se cierra al sintetizar: cerrá cada una con `tako cerrar --artefacto quorum-<rol>-a --archivo …` para no dejar nacimientos vivos. El artefacto que ve el usuario es uno solo, `quorum`, al final.

5. Ronda B. Cada voz nace de nuevo. Recibe solo los contratos de la ronda A (paths en `--lee`), no el razonamiento largo ni `CONTROL ANTES`.

`--hacer`: “MANTENGO o CAMBIO A, y una línea.”

6. Sintetizá vos. El usuario no ve esta parte.

- Mayoría clara → ese camino.
- Empate → el más reversible.
- El disenso más fuerte va a `quorum.md` aunque haya mayoría, y una línea de bitácora si fue empate.
- Un `BLOQUEA CIERRE` del Guardián pisa al resto.

7. Completá `quorum.md` con nudo, voces, camino y el disenso más fuerte. `CONTROL ANTES` se queda. Después:

```text
tako quorum --nudo "…" --voces definidor,verificador --camino "…"
tako artefacto quorum delivery/artefactos/<id>/quorum.md
```

Si el camino es decisión de producto o técnica: `tako add dec "…"` y `tako dec-lock`.

8. Tirás las voces al cerrar cada nacimiento. El usuario ve una recomendación en la plantilla que corresponda (PUEDE EJECUTAR si seguís; FALTAN DATOS solo si el camino cambia un gate). No veas el debate en el chat.
9. Si el camino cambia alcance de G0 o G1 → R-GATE de ese gate. No lo des por aprobado.

## R-DESBLOQUEAR(respuesta)

1. Escribí la respuesta donde va, antes de soltar:

- AC → `tako add ac "…"` (o el texto que el usuario corrigió). El que queda reemplazado se retira con `tako retirar AC-NN --motivo "…" --por AC-MM`; G0 se vuelve a pedir.
- DEC → `tako add dec "…"` y, si ya quedó cerrada, `tako dec-lock`.
- Límite → `tako add limite "…"`.
- Supuesto que el usuario corrigió, o un desvío que el usuario acepta ("cerramos con esas 3 fallas") → `tako add dec "…"` y `tako dec-lock`. Es una decisión del usuario, no un supuesto: un SUP no convierte un no del Verificador en sí.

2. Soltá:

```text
tako desbloquear --respuesta "<lo que contestó la persona>"
```

Si el bloqueo tiene pregunta, sin `--respuesta` el CLI no lo suelta. El CLI guarda la respuesta, pone `bloqueo` en null y devuelve el `estado` previo.

3. Reanudá la etapa en el paso que falló (`bitacora.siguiente`, o el paso que llamó a R-BLOQUEAR). No vuelvas a E0.7. No re-clasifiques.

## R-COMPRIMIR

1. El estado, el ciclo, el turno, los gates y los punteros ya se escribieron con `tako set`, `tako gate`, `tako cerrar`. No los copies al chat.
2. Bitácora, reemplaza la anterior:

```text
tako bitacora --paso "que paso, una o dos lineas" --quedo "que quedo" --siguiente "el paso o la etapa"
```

`|` separa líneas dentro de un campo. Total ≤ 15. Si `tako bitacora` rechaza, cortá. No negocies el tope.
3. No pegues outputs largos en el chat ni en el L0.

## R-GATE(g, texto)

`g` es `g0`, `g1` o `g2`.

1. Si la máscara o el tamaño dicen saltear (tabla en `mascara-y-tamano.md`):

```text
tako gate g0 solicitar
```

y la persona lo registra con `tako aprobar g0 --saltear` (Control no saltea). `g2` nunca. Si el CLI niega `salteado` en g2, es G2 de verdad: paso 2.

2. Si no se saltea:

```text
tako gate g1 solicitar
```

Mostrá el texto con la plantilla PUEDE EJECUTAR. GATE lleva la pregunta, y al final cómo aprobar: "confirmá el pedido de permiso de Claude Code o escribí en tu terminal `tako aprobar g1` (en una terminal propia, fuera de Claude Code, con el comando exacto que imprime el CLI: ahí `tako` no está en el PATH y se corre `python "<plugin>/scripts/tako.py" …`; el prefijo `!` no cuenta como persona)". Esperá.

3. La persona aprueba con `tako aprobar g1` (o responde que no: `tako rechazar g1 --motivo "…"`). Control no aprueba gates: un “sí” en el chat no registra nada. Si cambia un AC, una T o un artefacto después de aprobar, el CLI invalida esa aprobación y hay que pedirla de nuevo con `tako gate gN solicitar`. Seguí el paso cuando `tako siguiente` lo permita.
4. No → no avances de etapa. Motivo a la bitácora.

- G0 no → te quedás en Discutir (E1).
- G1 no → te quedás en Planificar (E3).
- G2 no → nombrá si vuelve Verificar o Discutir (E6.4). No ajustes en silencio.

Saltear se anota `salteado` (lo registra la persona con `--saltear`). No se finge `aprobado`.

Decisiones: una DEC que exige aprobación (`tako add dec "…" --requiere-aprobacion`) bloquea `planeada`, `en_curso` y `pendiente_despliegue` hasta que la persona corre `tako aprobar DEC-NN`. Lo mismo vale para `tako hecha --probado`: lo corre la persona, no Control.

### Gates delegados

G2 lo aprueba siempre la persona. G0 y G1 los puede delegar por adelantado, solo para tareas trivial o chica sin riesgo, con vencimiento y un tope de usos. La delegación la corre ella:

```text
tako autonomia                                                 # quién aprueba y qué hay delegado
tako autonomia delegar --gates g0,g1 --tamanos trivial --dias 30 --max 20
```

- Con delegación vigente, en vez de `solicitar` corré `tako gate g0 aprobado --auto`. Si el CLI dice que no es de bajo riesgo, pedí el gate como siempre. No cambies el tamaño, la máscara ni la redacción para que entre.
- Decile a la persona en el cierre qué gates salieron por delegación.
- Sin delegación y con pedido de trabajar solo: ofrecésela en una línea y juntá las preguntas para que conteste de una vez.
- TECHO, un `BLOQUEA CIERRE`, un no negociable, algo irreversible o un gusto sin lockear son pregunta siempre.

### Modelos del proyecto

Los modelos de los oficios los define la persona en cada proyecto. Un modelo se habilita solo si pasa una prueba: una consulta mínima por el runtime que tiene que responder con ese modelo. Sin registro rige la lista fija (opus, sonnet, haiku), como en 0.3.2.

```text
tako modelos                              # consulta: habilitados y modelo por oficio
tako modelos probar <modelo>              # la persona; habilita si pasa
tako modelos asignar <rol> <modelo>       # la persona; solo un modelo habilitado
tako modelos quitar <modelo>              # la persona; no si un oficio lo usa
```

- Si `tako nacer` dice que el modelo de un oficio no está habilitado, se le pasa a la persona el comando que da el mensaje. Control no elige otro modelo ni edita `config.json`.
- Hoy el único runtime con adaptador es Claude Code (`--runtime claude-code`). Codex llega con el adaptador de runtime.

## R-SIGUIENTE

```text
tako siguiente
```

Imprime la próxima etapa viva y por qué. Obedecé. No saltees una etapa que el CLI dice viva.

Orden que el CLI usa, para que no te sorprenda:

| Condición | Etapa |
|---|---|
| Definidor corre y G0 no está resuelto | Discutir |
| Diseñador corre y no hay contratos | Diseñar |
| Planificador corre y G1 no está resuelto | Planificar |
| Hay T `pendiente` | Ejecutar |
| Hay pieza sin ENTRA de esta ola | Verificar |
| ENTRA, trigger, y el Guardián no corrió | Guardián (E5.6, sigue siendo Verificar) |
| ENTRA y Guardián resuelto o no aplica | Enviar |

## R-ABANDONAR

Solo si el usuario lo dice, o `/DEV-STOP`.

```text
tako unlock
tako abandonar
```

`abandonar` deja `estado=abandonada` y purga la memoria de ese id. No llames `tako memoria purge` además, salvo que `tako doctor` diga que quedaron chunks.

Bitácora final la escribe el CLI o, si todavía acepta escritura antes de congelar, R-COMPRIMIR inmediatamente antes. Nadie más nace. El archivo del expediente no se borra.
