# tako-delivery

Stack de delivery de Tako como plugin de Claude Code. Implementa `tako_delivery.md`:
un solo interlocutor (Control), ocho oficios base, y los perfiles que cada repo derive de ellos, que nacen frescos con un paquete acotado,
un expediente por tarea como única verdad, y hooks que hacen cumplir las leyes.

```text
USUARIO → L1 Control (skill, hilo principal)
              │ escribe L0 con el CLI `tako`
              ▼
          L0 Expediente  delivery/expedientes/TK-DEL-0001.json
              │ paquete
              ▼
          L2 Oficio (subagente)  archivista · definidor · disenador · planificador
              │                  constructor · verificador · guardian · liberador
              ▼
          L3 Especialista externo (opcional)  externos/catalogo.md
```

## Instalar

Requiere Claude Code 2.1+ y Python 3.10+ en el PATH (solo librería estándar).

Desde GitHub (repo público `abertoo/Tako`):

```text
claude plugin marketplace add abertoo/Tako
claude plugin install tako-delivery@tako --scope user
```

Desde una copia local: `claude plugin marketplace add "<carpeta-del-repo>"` y el mismo `install`.
Para probar sin instalar: `claude --plugin-dir "<carpeta-del-repo>/tako-delivery"`.
Actualizar: `claude plugin marketplace update tako`, `claude plugin update tako-delivery@tako` y reiniciar Claude Code.
Cada cambio sube `version` en `.claude-plugin/plugin.json`: con la misma versión Claude Code no reinstala.
Si el marketplace se agregó desde una carpeta que después se movió, la actualización no ve nada:
`claude plugin marketplace remove tako` y volvé a agregarlo desde la carpeta actual.

### Codex CLI

El mismo marketplace sirve para Codex (probado con 0.178.0):

```text
codex plugin marketplace add <carpeta-o-repo>
codex plugin add tako-delivery@tako
```

Después, una sola vez: confiá en el proyecto y revisá los hooks con `/hooks`. Codex los saltea hasta que una persona los
aprueba, y cada cambio los vuelve a dejar pendientes; mientras tanto el repo no llega a READY. Los modelos de Codex se prueban y
asignan por repo: `tako modelos probar MODELO --runtime codex` y `tako modelos asignar todos MODELO --runtime codex`.

Diferencias que conviene conocer:

- Cada oficio corre en una sesión propia (`tako despachar`), porque un subagente de Codex hereda la conversación.
- Los gates se aprueban siempre desde una terminal propia: un hook de Codex no puede pedir confirmación.
- Si un hook falla sin decidir, Codex deja pasar la herramienta. En Claude Code ese caso bloquea.

### Alta de cada repo

Instalar el plugin no toca ningún repo. La primera vez que pidas trabajo de Tako en uno, Control te ofrece el alta
(también con `/tako-delivery:dev-arranque`). `tako init` la inicia, la retoma si se cortó y la repara si algo se
rompió; `tako arranque` muestra cada requisito con su evidencia y no cambia nada.

Hasta que el estado sea **READY** no se abre un expediente, no nace un oficio y no se aprueba un gate. Hace falta:

| Requisito | Qué se comprueba |
|---|---|
| raiz | Identidad del repo. Se instala en la raíz del repo git aunque estés en una subcarpeta; `--raiz` la cambia |
| jira | Sitio, cuenta, proyecto, permisos, tipos, estados, vínculos, campos, paginación y nomenclatura. Es obligatorio |
| inventario | Stack, comandos, CI y datos, cada uno con el archivo de donde sale |
| capacidades | Qué especialistas usa este repo. Uno obligatorio que falta bloquea; uno opcional queda inhabilitado |
| mapa | Que corresponda al código actual. Se actualiza solo lo que cambió |
| instrucciones | Bloque de Tako en `AGENTS.md` y vistas en `delivery/vistas/`. Lo que escribiste vos no se toca |
| perfiles | Los ocho oficios base y la política de modelos |
| dashboard | El programa que genera el HTML de consumo |
| runtime | Que los hooks del plugin corran de verdad en este repo |

Si Jira deja de responder, el estado se conserva y el avance se bloquea hasta que vuelva. Si el repo ya tiene una
carpeta `delivery/` que no es de Tako, se usa `delivery-tako/`. Para no usar Tako en un repo: `tako init --declinar`.

Control conduce todo con el CLI `tako`. Para que no pida aprobación en cada paso, permitilo una vez en
`.claude/settings.json` del repo (o con `/permissions`):

```json
{ "permissions": { "allow": ["Bash(tako:*)", "Bash(tako *)"] } }
```

Sin ese permiso, una sesión no interactiva (`claude -p`) no puede ni retomar: `tako restart` queda esperando aprobación.

### Contexto y traspasos

El hook mide el contexto después de cada herramienta, del principal y de cada oficio, contra la ventana de cada uno. Si llega al corte antes de terminar, el oficio devuelve un HANDSHAKE en lugar del contrato normal: un resumen corto con HECHO, PENDIENTE y HALLAZGOS. Un solo comando de Control lo guarda, lo suma al mismo paquete como ACTUALIZACION DE ESTADO y deja nacido el reemplazo, que sigue por PENDIENTE con contexto limpio. Si el que se llena es Control, guarda su resumen, hace checkpoint y te pide `/clear`: después escribí «seguí» y continúa desde ahí. `tako context` muestra el consumo en vivo de cada agente de la sesión.

Tope: 5 traspasos por rol+tarea. Al sexto, Control bloquea y pregunta. En `delivery/config.json`:

| Variable | Por defecto | Qué hace |
|---|---|---|
| `contexto.umbrales` | aviso 50, checkpoint 70, handshake 85 | % de la ventana. Aviso y checkpoint guardan su proporción respecto del corte |
| `contexto.tope_tokens` | 0 (apagado) | Corta en esos tokens si llegan antes que el 85 % de la ventana |
| `contexto.ventana` | la que informa Claude Code | La fija a mano para todos los agentes (env `TAKO_CONTEXT_WINDOW`). Sin ningún dato se suponen 200.000 |

En modelos de 1M, Claude Code compacta solo cerca de 367-400k, antes de ese 85 %. Para llegar al corte real, subí `autoCompactWindow` en los settings de Claude Code. Tako no lo toca, y si compacta antes el trabajo sigue.

### Barra de estado

Claude Code refresca la barra con un comando; Tako escribe ahí los tokens y el porcentaje de la ventana real de la sesión principal, y le pasa esa ventana al hook. Activarla en `~/.claude/settings.json`:

```json
{
  "statusLine": {
    "type": "command",
    "command": "python \"~/.claude/plugins/marketplaces/tako/tako-delivery/scripts/tako.py\" statusline"
  }
}
```

Esa ruta es la copia del marketplace que mantiene Claude Code (no cambia con cada versión). En Windows,
escribila completa: `C:/Users/<vos>/.claude/plugins/marketplaces/tako/tako-delivery/scripts/tako.py`.
Si instalaste desde una carpeta local, usá esa carpeta. La línea muestra modelo, expediente activo, carpeta y una barra de contexto.

## Usar

Pedile a Claude lo que quieras construir, corregir, cambiar o especificar. Control clasifica
(operación × tamaño), pregunta como máximo tres cosas, y conduce las etapas:

```text
0 Entrada → 1 Discutir (G0) → 2 Diseñar → 3 Planificar (G1) → 4 Ejecutar → 5 Verificar → 6 Enviar (G2)
```

El tamaño apaga etapas; no inventa otras. Un bug chico corre Ejecutar → Verificar → Enviar.

| Comando | Qué hace |
|---|---|
| `/tako-delivery:dev-arranque [estado]` | Inicia, retoma o repara el alta del repo. |
| `/tako-delivery:dev-restart [id]` | Retoma en `paso_actual` tras un corte. "seguí" hace lo mismo. |
| `/tako-delivery:dev-status` | Tablero: abiertos, etapa, turno, locks, cola. |
| `/tako-delivery:dev-checkpoint` | Checkpoint manual. |
| `/tako-delivery:dev-handshake [rol] [tarea]` | Guarda traspaso de contexto, renace el rol. |
| `/tako-delivery:dev-selflearn [nota]` | Incorpora un aprendizaje al oficio (TUNE/GROW + eval). |
| `/tako-delivery:dev-tokens [id]` | Ledger de tokens por área. |
| `/tako-delivery:dev-unlock [id]` | Suelta locks colgados. |
| `/tako-delivery:dev-split` | Parte un pedido con más de un objetivo. |
| `/tako-delivery:dev-quorum [nudo]` | Fuerza un quórum de 2–3 voces sobre un nudo. |
| `/tako-delivery:dev-pause [id]` | Pausa sin abandonar. |
| `/tako-delivery:dev-stop [id]` | Suelta locks y abandona. |
| `/tako-delivery:dev-externos [estado\|instalar NOMBRE]` | Elige o instala los especialistas del repo. |

Claude Code antepone el nombre del plugin a los comandos; por eso no son `/DEV-RESTART` a secas.

### Quién aprueba

G2 lo aprobás siempre vos. G0 y G1 también, salvo que los delegues por adelantado: `tako autonomia delegar` vale solo para tareas
trivial o chica sin riesgo, con vencimiento (hasta 90 días) y tope de usos. El CLI mide el riesgo por el tamaño, el Guardián y las
palabras del pedido, los criterios y los archivos; ante la duda te lo pide. Cada gate así aprobado queda marcado como delegado.
`tako autonomia usuario` la retira. TECHO (tres vueltas), un `BLOQUEA CIERRE`, un no negociable, algo irreversible o un gusto
sin lockear se preguntan siempre.

## Qué hay en `delivery/`

```text
config.json                    modelos por rol, topes, autonomía
proyecto.md                    hechos durables: no negociables, células, stack
tablero.json                   abiertos, cola, locks globales, tokens del proyecto
sesion.json · sesion.md · HALT checkpoint (json = verdad, md = vista)
expedientes/TK-DEL-0001.json   L0
artefactos/TK-DEL-0001/        definicion.md contratos.md plan.md construccion-T-01-v1.md …
                               paquetes/N-0001.md
ledger/                        ledger frío de tokens (L0 guarda las últimas 20 filas)
memoria/index.sqlite           índice de precedentes (hash local, sin API)
mapa/mapa.json                 mapa del repo: símbolos e imports
oficio/<rol>/                  aprendizaje.json y reglas.md (lo que aprendió este repo), herramientas/
perfiles.json · perfiles/      oficios especializados para este repo, con versiones
compartido.json                decisiones promovidas al alcance de todo el repo
INDICE.md · vistas/            mapa navegable del repo
dashboard/                     programa que genera el HTML de consumo
```

El aprendizaje es de cada repo y no pasa a otro. `tako aprender` propone una regla; rige recién cuando el CLI probó que mejora
algo y no rompe nada, y se puede revertir.

## CLI `tako`

Único que escribe expediente, tablero, sesión y ledger. Errores de una línea con la regla y
qué hacer. `--json` para salida estructurada. Sin ID opera el expediente activo.

| Grupo | Comandos |
|---|---|
| Ciclo de vida | `init` `new` `activo` `get` `set` `partir` `pause` `abandonar` |
| Definición | `add req\|ac\|dec\|sup\|limite\|tarea` `dec-lock` `mascara` `gate` `autonomia` |
| Turno | `nacer` `validar` `cerrar` `paquete` `siguiente` `tarea` `vuelta` |
| Bloqueo | `bloquear` `desbloquear` |
| Paralelo | `lock` `unlock` `quorum` |
| Memoria del hilo | `bitacora` `checkpoint` `restart` `context` `heartbeat` |
| Registro | `tokens` `tablero` `artefacto` `doctor` |
| Índices | `memoria index\|query\|purge` `mapa construir\|resumen\|buscar\|vecinos\|impacto\|choques\|lee\|diff` |
| Aprendizaje | `aprender` `herramienta` |
| Hooks | `hooks on\|off\|estado` |
| Jira | `jira ver\|buscar\|crear\|editar\|estado\|vincular\|comentar\|adjuntar\|campos` `feature` `features` |
| Git | `git rama\|commit\|push` |
| Aprobaciones | `gate gN solicitar\|pendiente` (Control) · `aprobar gN\|DEC-NN [--saltear]` `rechazar gN\|DEC-NN --motivo` (la persona) |

Invariantes que el CLI no deja romper: transiciones solo del diagrama; `planeada` exige G0 vigente;
`pendiente_despliegue` exige G2 vigente (G2 no se saltea); `bloqueada` exige una pregunta; un expediente
`hecha` o `abandonada` es solo lectura (retrabajo = hijo); bitácora ≤ 15 líneas; un paquete que no entra en el contexto del oficio no nace;
tres vueltas Constructor↔Verificador = TECHO; un path con write-lock no lo toma otro expediente.

### Aprobaciones (0.4, GOV-02/GOV-03)

Control no aprueba gates. Arma la evidencia, corre `tako gate gN solicitar` (registra el pedido con
el digest de lo que se muestra) y te pide que apruebes: confirmá el pedido de permiso de Claude Code
o escribí en tu terminal `tako aprobar gN` (en una terminal propia, fuera de Claude Code: el prefijo `!` no cuenta como persona). `tako rechazar gN
--motivo "…"` registra el no. `tako aprobar g0 --saltear` reemplaza al viejo `gate g0 salteado` (g2 no
se saltea; g0 tampoco en estándar o grande). La forma vieja `tako gate gN aprobado|salteado` es un alias
y también pasa por vos. Lo mismo vale para `tako hecha --probado`, `tako autonomia <nivel>` y
`tako unlock --forzar`.

Cada aprobación queda en `aprobaciones` del L0 (append-only: id, objeto, digest, decisión, fuente,
nivel, sujeto, motivo, fecha). El digest cubre: G0 = objetivo, límites y AC; G1 = las T (id, depende,
files_write, criterio, ola); G2 = AC, estado y veredicto de las T y el sha256 de cada artefacto; DEC =
su texto. Si cambia algo de eso, la aprobación deja de ser vigente y la transición que la necesita
(`planeada`, `en_curso`, `pendiente_despliegue`, `push`) se rechaza hasta aprobar de nuevo. `gates` del
L0 es un espejo derivado, solo para lectura. Los gates aprobados en 0.3.2 se migran como
`legacy_unverified` y no habilitan transiciones nuevas: corré `tako aprobar gN`.

Una decisión con `tako add dec "…" --requiere-aprobacion` bloquea `planeada`, `en_curso` y
`pendiente_despliegue` hasta `tako aprobar DEC-NN`. El nivel de todo registro es `local_no_autenticado`:
ninguna fuente prueba quién es la persona, así que GOV-01 no se da por cumplido.

## Jira y GitHub

| Información | Dueño | Copia |
|---|---|---|
| Qué se quiere: Feature, Requirement, AC, Decision, Defect, Test | Jira | L0 (`tako restart` baja desde Jira) |
| Cómo se ejecuta: ciclo, turno, olas, locks, vueltas, artefactos, bitácora | L0 (`delivery/`) | adjunto en el Expediente |
| Estado visible (Sin planificar … Completado) | Jira, escrito solo por `tako` | L0 `estado` |
| Código | GitHub (`main`) | local |
| Vínculo trabajo ↔ código | clave `PM-n` en rama, commits y PR | L0 `git` |

Jira es obligatorio y se configura en el alta (`tako init --jira CLAVE`). Las credenciales las define la persona en su
entorno; nunca van a `delivery/`.

**Jira.** Con `JIRA_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` en el entorno y `"jira": {"proyecto": "PM"}` en
`delivery/config.json`, cada cambio del L0 entra a una cola y se manda al final del mismo comando `tako`:
Expediente, Subtasks por T, Requirement con AC, Decisions, Tests y el Feature (Epic). Jira caído deja todo
en la cola (`delivery/jira-cola.json`), bloquea el avance y sale cuando vuelve; los hooks no tocan la red. Nadie escribe en Jira con `curl`: el hook lo bloquea.

| tako | Jira |
|---|---|
| `nueva` | Sin planificar |
| `definiendo`, `planeada` | Planificado |
| `en_curso`, `verificando` | En curso |
| `bloqueada` | Bloqueado |
| `hecha` | Completado |
| `abandonada` | Useless |

El Requirement pasa a Completado solo con G2 aprobado por el usuario; con G2 `--auto` queda En curso.
Un retrabajo se vincula al padre y nunca lo reabre.

**GitHub.** `tako git rama` (E4) crea `{clave}-{slug}` desde `git.base`; `tako git commit --tarea T-01 -m "…"`
(un commit por T, `{clave} T-01: …`); `tako git push` después de G2 sube la rama y abre el PR con `gh`
(`git.push = "pr"`) o hace merge ff a la base (`"directo"`). La clave es la del Expediente en Jira, o el id
`TK-DEL-n` mientras todavía no se envió.

**`delivery/` se versiona** con el producto, salvo lo volátil: `tako init` deja `delivery/.gitignore`
(sesión, HALT, cola de Jira, índices). Los documentos del plugin viven en el repo del plugin.

## Hooks

Bloquean con un mensaje de una línea que dice la regla y qué hacer. En un repo sin el alta solo hacen dos cosas:
SessionStart la ofrece y PreToolUse Agent impide que nazca un oficio de Tako. Solo restringen la escritura mientras
hay un expediente abierto.

| Evento | Qué hace |
|---|---|
| SessionStart | Ofrece el alta, o dice qué le falta. Si hay trabajo abierto, inyecta el estado y pide R-RETORMAR. Va todo en un solo JSON. |
| UserPromptSubmit | Inyecta una línea con expediente, etapa, turno, gate o bloqueo pendiente. |
| PreToolUse Write/Edit | L0, tablero, sesión y ledger no se editan a mano. Control no escribe fuera de `delivery/`. El Constructor solo escribe los `files_write` lockeados de su tarea. Los demás oficios no escriben. |
| PreToolUse Bash | Bloquea comandos que escriben o borran estado de Tako (leer `delivery/` se permite). Bloquea `git commit` sin la clave del expediente activo y `curl` que escribe en Jira. |
| PreToolUse Agent | Un oficio no nace si el repo no está READY, ni sin `tako nacer` (checkpoint + paquete + nacimiento vivo), ni con HALT, bloqueo o gate pendiente. El prompt tiene que traer el path del paquete. |
| PostToolUse Agent | Registra los tokens del subagente para el ledger. |
| SubagentStart | Le recuerda al oficio que devuelve solo su contrato. |
| PreCompact / SessionEnd | Checkpoint automático; un nacimiento vivo queda `interrumpido`. |
| Stop | Heartbeat. |

Los tres hooks de autorización (PreToolUse de escritura, Bash/PowerShell y Agent) cierran ante
fallo en un repo con Tako: si el hook revienta, recibe un estado ilegible o no encuentra
Python, Claude Code bloquea la herramienta y el motivo queda en `delivery/hooks.log` (arreglo:
`tako doctor`). En un repo sin Tako no estorban, aunque tenga una carpeta `delivery/` propia. Los demás hooks son telemetría: si
fallan, dejan pasar y anotan. `tako hooks off` (y `tako hooks on`) apaga solo la telemetría; las
garantías P0 no se desactivan. Requiere Claude Code 2.1.295 o posterior (`onFailure`).

## Experience Lab: ensayar antes de entregar

Agentes que no ven el código usan tu sistema en una copia con datos de prueba, cada uno con un papel: la persona principal, alguien que
prueba de más, alguien que solo usa el teclado. Un oráculo aparte mira si por dentro quedó bien. Lo que encuentran se repite por código en
tres copias limpias. Si se repite y contradice algo acordado, vuelve a construirse; si no, te llega como pregunta.

```text
tako lab init          crea delivery/lab/, con su propio repo privado
tako lab plan          arma la campaña según el tamaño y el riesgo
tako lab ensayar       corre los ensayos
tako lab consolidar    oráculo y repeticiones
tako lab fijar …       deja una prueba permanente: una sesión la escribe y otra la acepta
tako lab pasaporte     qué se probó, qué no y qué mirar vos
```

Sirve para webs, APIs, programas de consola y procesos por lotes. La web usa `playwright-cli` y `axe-core`, en versiones fijas. Nada de
esto reemplaza que lo pruebes: el pasaporte siempre dice «Aceptación humana: PENDIENTE». Es opcional y no bloquea si no lo usás.

## Quién decide el modelo

| Modo | Qué hace Tako |
|---|---|
| `manual` | Usa el modelo asignado. No recomienda |
| `advisory` (repo nuevo) | Igual, y `tako modelos recomendar` compara lo usado o dice que no alcanza |
| `delegated` | Sortea algunas tareas para otro modelo y cambia una vez, si la evidencia alcanza |
| `adaptive` | Igual, sigue comparando después y vuelve atrás si empeora |

Los dos últimos los habilita la persona con `tako modelos delegar MODELO`, y solo alcanzan al Constructor en tareas sin riesgo. Se cambia
si el otro modelo entra igual de seguido, dentro de un margen fijado de antemano, y gasta al menos 20 % menos de tokens por éxito, con
los reintentos incluidos. Eso pide 158 tareas de cada modelo con margen de 10 puntos, o 631 con 5: en un repo chico lo normal es que no
cambie nunca. `tako modelos modo manual` termina la delegación.

`tako economia observar` prende un piloto que cuenta lecturas repetidas y ciclos. No cambia nada y viene apagado.

## Adoptar un repo que ya existe

El alta releva el stack, arma el mapa y deja `AGENTS.md`, `delivery/INDICE.md` y una vista por tema. Después, Control puede
relevar el negocio (R-ADOPTAR). Cada dato guarda su fuente y un estado: confirmado, observado, inferido, contradictorio, obsoleto o
desconocido. Si cambia el archivo del que salió, pasa solo a obsoleto y deja de llegar a los oficios. Solo una persona o un issue
de Jira confirman. Se ve con `tako conocer ver`.

Mover archivos es opcional: `tako reorganizar plan` muestra qué movería y qué referencias cambiaría, sin tocar nada. Aplicarlo es
decisión de la persona. Corre las pruebas del repo antes y después; si algo no da igual, restaura solo lo que movió, y
`tako reorganizar deshacer` vuelve atrás. Reescribe imports de Python y JavaScript/TypeScript, links de Markdown y rutas completas.
No mueve código de otros lenguajes.

## Especialistas

Skills y herramientas de afuera del plugin (L3). El oficio sigue dueño del contrato; si el
especialista no está, trabaja a mano y anota `EXTERNO AUSENTE`. Cada repo elige los suyos en el alta (R-EXTERNOS) y
esa elección no vale para otro. Cambiarla: `/tako-delivery:dev-externos`. Sin el sí no se instala nada.

Cada uno tiene origen, versión, hash y licencia fijos. Una skill se baja en ese commit exacto, se escanea con skillspector
(`--no-llm`) y se copia solo en el repo, fuera de sus commits. Un programa va a `~/.tako/herramientas`, fuera del PATH, y se
corre con `tako externos correr NOMBRE …`, que revisa que no haya cambiado. Ver antes de instalar: `--seco`. Sacar uno:
`tako externos quitar NOMBRE`. Aceptar una advertencia del escáner es de la persona, como un gate.

Catálogo: `externos/catalogo.md`. Toda skill nueva sigue pasando por R-SKILL-NUEVA.

**Requisito en Windows:** skillspector (el escáner) compila `yara-python`, que necesita
[Microsoft C++ Build Tools](https://visualstudio.microsoft.com/es/visual-cpp-build-tools/). Instalalo con la carga "Desarrollo para el escritorio con
C++", reiniciá la terminal y después instalá los especialistas. Sin skillspector no se instala
ninguno.

| nombre | cómo entra |
|---|---|
| skillspector, playwright-cli, axe-core, graphify | programa con versión fija |
| ponytail | skill con commit fijo |
| awesome-design-skills | a pedido, por slug |
| taste-skill, transitions-dev, ui-ux-pro-max | no se instalan: el escáner las rechazó (2026-12-19) |
| ecc | no la instala Tako: plugin de usuario, no se limita a un repo |
| grill-me | no la instala Tako: sin licencia |

gsd salió del catálogo: escribe `.planning/` en la raíz del repo y no acepta otra ruta (`externos/gsd.md`). Lo reemplaza la skill propia `skills/fases/` (pasadas de fase que cada oficio lee; escribe solo en `delivery/`). `tako externos recomendar` sugiere por stack según el mapa. awesome-design-skills se pide por slug, no entra en la selección.

## Actualizar, migrar y volver

Actualizar el plugin no cambia ningún repo. Cada repo se pone al día cuando lo usás:

| Venís de | Qué correr | Cómo volver |
|---|---|---|
| 0.3.2 | `tako init --migrar`. Sin `--migrar` solo muestra qué haría. Guarda un backup con hash antes de tocar nada | `tako migrar --rollback` deja los mismos bytes. Si ya trabajaste con 0.4, pide `--exportar-delta`: guarda aparte lo nuevo para que lo pases a mano |
| 0.4.0-rc.14 | `tako init`: los datos son los mismos, falta el alta | `tako migrar --rollback` aparta el alta, que rc.14 no sabe leer. Los expedientes quedan |

Después de volver, reinstalá la versión anterior del plugin. Lo que ya se escribió en Jira no se deshace. Una base escrita por una
versión más nueva se rechaza sin tocarla.

## Si algo se corta o se rompe

Retomar es siempre lo mismo: pedí «seguí», o `tako restart`. El estado se escribe en una transacción; si un proceso muere a la mitad, el
comando siguiente deshace lo incompleto.

| Qué ves | Qué hacer |
|---|---|
| No sabés qué falta | `tako arranque` (alta) y `tako doctor` (datos). Ninguno cambia nada |
| Un requisito del alta en rojo | `tako init`: repara solo lo que falta, sin repetir preguntas |
| Jira caído | Nada se pierde: queda en cola y el avance se frena. Sale sola con el comando siguiente cuando vuelve; `tako jira cola` la muestra |
| Jira y Tako no coinciden | `tako jira reconciliar` muestra las diferencias; con `--jira` o `--tako` decidís cuál vale |
| Archivos tomados por un corte | `tako unlock` |
| Un hook frena algo que corresponde | El mensaje dice la regla y la salida. Los bloqueos no se apagan por repo: `tako hooks off` corta solo el registro. Para trabajar sin Tako, deshabilitá el plugin en `/plugin` |

## Desinstalar

1. `claude plugin uninstall tako-delivery@tako`, o `codex plugin remove tako-delivery@tako`.
2. En cada repo, si no querés conservar la historia: borrá `delivery/` y el bloque de Tako en `AGENTS.md`. Las skills que eligió ese
   repo se quitan antes con `tako externos quitar NOMBRE`.
3. `~/.tako/` guarda los programas que instaló Tako. No están en el PATH: se puede borrar entera.
4. Si activaste la barra de estado, sacala de `~/.claude/settings.json`.

Los issues de Jira no se tocan.

## Desarrollo

El repo de distribución (`abertoo/Tako`) trae solo lo que se instala. Las pruebas (`tests/`) y los evals de cada
skill (`evals/`) viven en el repo de desarrollo; con ellos:

```text
python -m unittest discover -s tests        # CLI, hooks, recorrido, coherencia skills ↔ CLI
claude plugin validate .
claude plugin eval . --no-publish           # evals de cada skill, 3 corridas por caso
```

Las fuentes investigadas para cada skill y qué se tomó de cada una están en el
`CHANGELOG.md` de la skill y, en detalle, en `investigacion/` (fuera del plugin).
