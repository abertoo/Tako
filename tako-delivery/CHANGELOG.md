# Cambios

## 0.4.1-rc.1

Corrige lo que mostró el uso real de rc.29 (N10-01 a N10-30).

- **Ventana real.** El contexto de cada agente se mide contra su propia ventana, la que informa Claude Code, y no contra 200.000 fijos. El corte es el 85 % de esa ventana. `contexto.tope_tokens` permite cortar antes; está apagado. Los avisos dicen «420k de 1M; corte en 850k».
- **Traspaso corto.** Al llegar al corte se escribe un resumen con HECHO, PENDIENTE y HALLAZGOS, no todo el contexto. Se suma al paquete como ACTUALIZACION DE ESTADO, y solo vale el último. `tako handshake guardar` deja nacido el reemplazo en el mismo comando, y `tako despachar` sigue solo. Los traspasos de 6 secciones se siguen leyendo.
- **Control sigue después del corte.** Guarda su resumen y pide `/clear`; con «seguí» continúa sin re-entrevistar. También si Claude Code compactó antes. HALT, gates y bloqueos se respetan. El tope de 5 traspasos ya no cuenta para Control.
- **Cada ola mide lo suyo.** El plan dice en qué ola se mide cada AC (`mide:`, `tako add tarea … --mide AC-01`). El Verificador mide esos, y cita lo que ya tiene evidencia vigente en vez de repetirlo. `tako evidencia repetir` corre otra vez el comando de una evidencia vencida. G2 no cambia: cada AC con evidencia vigente. Un plan sin `mide` sigue como antes.
- `tako context`, sin argumentos, muestra el consumo en vivo de cada agente de la sesión. La barra de estado calcula el porcentaje contra la ventana real.
- El contrato que un oficio entrega con `SubagentHandback` se reconoce, y un HANDSHAKE no pasa por contrato. Cada oficio se vincula por el paquete que recibió.
- PIEZAS acepta rutas con grupos de Expo, como `src/app/(tabs)/index.tsx`.
- Hooks: `cat "$(cp x y)"` ya no pasa como lectura. Pasan `sed -n` con rango, `timeout N` y un traspaso que nombra `git commit`. Control puede escribir borradores en la carpeta temporal y su memoria de Claude. Que se compacte un subagente ya no corta el trabajo de Control.
- En sesión interactiva Control puede cerrar el turno con un oficio en segundo plano. Un agente que no es de Tako no recibe la orden de HANDSHAKE.
- El objetivo del Constructor admite cerrar en BLOQUEO con causa.
- Guías: lecturas juntas y por rango, espera de hasta 270 s, guiones de medición en los artefactos del expediente y buscar los archivos que un cambio obliga a tocar.
- **La skill especialista que elegiste llega sola al oficio.** Si el repo eligió e instaló `ponytail`, entra en LEE del Constructor sin que Control la nombre. Una rechazada, modificada o retirada no entra, y sale al renacer. Los oficios leen las skills que su paquete lista y ninguna otra; una especialista nunca afloja contrato, criterio, DEC, permiso, prueba ni gate.
- **Maqueta por tarea.** `tako add tarea … --maqueta <path>` hace que el paquete del Constructor pida compararla antes de LISTO. La correctiva la hereda.
- `tako evidencia --help` y `tako validar --help` explican su uso. El Verificador valida su contrato antes de entregarlo.
- En Windows sin Chrome, el paquete dice abrir `playwright-cli` con Edge.
- Un paquete de más de 80 líneas ya no es motivo de BLOQUEO: manda el presupuesto en tokens, que controla el CLI.
- Skills de Constructor y Verificador más cortas: el voto de quórum y EJECUCION pasan a sus references, y ya no mandan a `fases`. El commit de una T lo hace Control.

## 0.4.0-rc.29

Corrige lo que encontraron los triviales y las corridas ciegas 31 a 33 sobre rc.28.

- Un oficio queda vinculado a su propio expediente: una entrada vieja de la cola de vínculos ya no lo ata al pedido anterior. Control despacha los oficios en primer plano (`run_in_background=false`).
- Con T en serie dentro de una ola, medir una T no exige los AC de otra que todavía no se construyó. En la última ola el paquete del Verificador lo dice y explica cómo citar la evidencia de olas anteriores.
- `cerrar` del Definidor y del Diseñador ya cargan REQ, SUP y DEC: la guía de Control no los manda cargar de nuevo, y `tako add dec` se niega a repetir las del Diseñador sin `--nuevo`.
- El Constructor no escribe fuera del repo con `mkdir`, `pip install --target|--prefix|--root` ni rutas con `~` o `$HOME`.

## 0.4.0-rc.28

Corrige lo que encontraron las corridas ciegas 28 a 30 sobre rc.27.

- Si los requisitos o supuestos del expediente vienen del contrato del Definidor, `tako add req|sup` se niega y los lista; uno realmente nuevo se agrega con `--nuevo`.
- `tako externos correr playwright-cli` abre una web de doble clic como `file:///…/index.html` y guarda sus snapshots en `delivery/.tako/playwright-cli`, no en la raíz del repo.
- Un ID que va como valor de un flag (`tako bitacora --siguiente CAO-0002`) es ese valor, no el expediente.
- El hook no mira acentos graves dentro de un heredoc con el delimitador entre comillas, y una redirección (`2>&1`, `> x.txt`) no se lee como argumento de una acción de la persona.
- Si al apagarse la sesión todo lo abierto está en `pendiente_despliegue`, no queda HALT: lo que falta es de la persona.
- Leer `delivery/.gitignore` mientras otro proceso lo reemplaza reintenta en vez de caerse (Windows).

## 0.4.0-rc.27

Corrige lo que encontraron las corridas ciegas 25 a 27 sobre rc.26.

- Los comandos de lectura (`get`, `tablero`, `tokens`, `auditoria`, `doctor`, `evidencia lista`) no verifican el alta, no la reescriben y no envían nada a Jira. Un cambio de sitio, cuenta o proyecto de Jira ya no se repara solo: lo resuelve `tako init`.
- `tako lock` y `add tarea` aceptan `carpeta/**` como la carpeta y rechazan otros comodines; un lock de carpeta cubre los archivos que la T declara adentro.
- Un Constructor no nace si su T escribe archivos que la aprobación de G1 no cubría, hasta que la persona apruebe el plan nuevo.
- Lo que va después de `--` (por ejemplo `tako externos correr playwright-cli -- --help`) es de la herramienta, no de tako.

## 0.4.0-rc.26

Corrige lo que encontraron las corridas ciegas 22 a 24 sobre rc.25.

- `tako retirar ID --motivo "…" [--por ID]` retira un REQ, AC, SUP o DEC sin borrarlo: deja de exigirse en la verificación y en G2, de mostrarse y de ir a Jira, y G0 se vuelve a pedir. Antes un AC reemplazado en G0 dejaba el expediente bloqueado.
- Un bloqueo con pregunta se suelta solo con la respuesta de la persona: `tako desbloquear --respuesta "…"`.
- Al cerrar los contratos del Diseñador, sus DEC se cargan en el expediente, lockeadas, si faltan.
- El Constructor puede correr un especialista que su paquete nombra con `tako externos correr`.
- Un oficio puede leer los archivos de su expediente con sufijo, como el traspaso `handshake/ID-1.md`.

## 0.4.0-rc.25

Corrige lo que encontraron las corridas ciegas 19 a 21 sobre rc.24, incluida una regresión de rc.24.

- `tako add` no duplica un REQ, SUP, AC o DEC con el mismo texto que uno existente, y `cerrar` dice qué cargó del contrato del Definidor (regresión de rc.24).
- El paquete del Constructor y del Verificador dice cómo invocar cada herramienta instalada por Tako (`tako externos correr NOMBRE -- …`): no están en el PATH.
- El Guardián y el Verificador reciben los archivos que el Constructor lista en PIEZAS, también cuando la tarea declara carpetas.
- El paquete de un oficio renacido tras un corte lo dice, con lo que Control agrega: si el criterio ya se cumple, no es BLOQUEO.
- G2 no se pide si el Liberador sugiere bloqueada o abandonada.
- Control no puede mandarle un mensaje a un oficio de Tako para que cambie su contrato: se renace con el motivo (hook nuevo `pre-mensaje`, falla cerrado).
- Con varios oficios del mismo rol en paralelo, cada agente queda vinculado a su nacimiento, así el consumo de uno cortado entra al ledger.

## 0.4.0-rc.24

Corrige los hallazgos leves de las corridas ciegas 12 y 16 a 18.

- `tako cerrar --nacimiento N --archivo X` sin `--artefacto` guarda el contrato con la clave del rol (por ejemplo `contratos`), y `tako restart` sugiere el comando con la clave. Antes, tras un corte, el flujo quedaba en «no hay contratos».
- Control no puede cerrar el turno con un oficio de Tako todavía corriendo en segundo plano: el hook lo frena una vez y le pide esperar el resultado y detener los servidores que haya levantado.
- El texto de un heredoc que consume `cat` o `tee` ya no se toma como una lectura del estado de Tako. El de un intérprete (`python - <<EOF`) se sigue mirando.
- Al cerrar la definición, los REQ y SUP del contrato del Definidor se cargan en el expediente si Control no los cargó.
- El alta dice cuántas capacidades elegidas están instaladas y nombra las que no.
- Al pasar a `pendiente_despliegue` se sueltan los locks de escritura.
- El Guardián recibe el informe de cada Constructor, que lista las piezas.
- El Definidor y el Diseñador de un expediente que continúa otro reciben el contrato de diseño del padre y pueden leer sus artefactos.
- Si el pedido ya nombra Tako, Control arranca el alta sin ofrecer seguir sin Tako.

## 0.4.0-rc.23

Corrige lo que encontró la corrida ciega 14.

- Un archivo de la tarea demasiado grande para leerlo entero (más de 20 mil tokens estimados, por ejemplo un archivo de datos) va al paquete como consulta, con la indicación de buscarlo o leerlo por partes, y no cuenta para el tope de contexto. Antes el oficio no podía nacer y el expediente quedaba bloqueado. Los artefactos, los contratos y un documento que no es de la tarea siguen siendo obligatorios y frenan si no entran.

## 0.4.0-rc.22

Corrige lo que encontró la corrida ciega 11.

- El Definidor no deja afuera borrar lo que la persona carga cuando eso se guarda y de ahí sale un resultado: sin borrar, un dato mal tipeado deja el resultado mal para siempre.
- El hook reconoce el CLI llamado por una variable asignada en el mismo comando (`T=".../bin/tako"; "$T" git commit …`). Antes lo negaba como un commit sin clave.

## 0.4.0-rc.21

Corrige lo que encontró la corrida ciega 9.

- El Definidor escribe que un resultado derivado (una interpretación, un total) cambia cuando cambia cada dato que se muestra con él. Un criterio que solo pide un texto no vacío lo cumplía un texto fijo.

## 0.4.0-rc.20

Corrige lo que encontraron los triviales sobre rc.19.

- El aviso de lectura sale también cuando Control lee código desde la terminal (`cat`, `head`, un script).
- El aviso de escritura sin expediente ve también lo que escribe un script de Python que nombra un archivo del repo.

## 0.4.0-rc.19

Corrige lo que encontraron los triviales sobre rc.18.

- Sin trabajo abierto, si Control lee un archivo de código sin haber cargado la skill de Control, recibe un aviso antes de editar. Sale una vez por sesión y no bloquea.

## 0.4.0-rc.18

Corrige lo que encontraron la corrida ciega 8 y el primer trivial de rc.17.

- Fuera del repo, el Constructor solo escribe en la carpeta temporal del sistema. En Windows, `/tmp` ya no se toma como una ruta del proyecto. `npm init` cuenta como una escritura del manifiesto.
- El contrato del Verificador acepta F1, F2 y F3 con viñetas o en negrita.
- `tako tokens` muestra el consumo de un oficio que cortó el límite de la cuenta y no se cerró.
- En Windows, leer un archivo mientras otro proceso lo reemplaza ya no falla.

## 0.4.0-rc.17

Corrige lo que encontraron los triviales sobre rc.16.

- En un repo con Tako y sin trabajo abierto, el pedido recibe un aviso antes de que Control lea o toque código: el delivery va con Tako y la pieza la escribe el Constructor. Sigue sin bloquear.
- El aviso que sale cuando Control escribe código sin expediente ahora también mira las escrituras por Bash.
- Al cerrar el último expediente abierto, Tako saca el HALT que había dejado una sesión apagada.

## 0.4.0-rc.16

Corrige lo que encontraron las corridas ciegas 5, 6 y 7 sobre rc.15.

**Cambia lo que hacías**

- Control ya no copia el informe de un oficio. `tako cerrar --archivo F` escribe F desde el mensaje final del oficio si F no existe. Si existe, tiene que ser lo que el oficio escribió o dijo: un contrato editado se rechaza, y `--forzar --motivo` queda en la auditoría.
- En una ola que no es la última, un AC de otra ola se escribe `AC-09 → fuera de ola` y no pide evidencia.
- `tako handshake guardar … --del-oficio` lee el traspaso del transcript del oficio.

**Corregido**

- G0 no se pide sin AC ni con el Definidor abierto, y G1 no se pide sin tareas.
- `tako restart` ya no propone cerrar un oficio con un archivo que era su entrada.
- La evidencia no acepta un script que está fuera del repo.
- Commitear un archivo nuevo ya no vence la evidencia.
- Un ENTRA posterior corrige el fracaso que un NO ENTRA de la ola le había puesto a otra T.
- `tako git commit` no duplica la clave. El hook no toma `2>/dev/null` como un archivo. El Constructor puede borrar `.playwright-cli/`.
- `tako tokens` muestra el consumo de Control aparte.

## 0.4.0-rc.15

Primera candidata con el alta completa, Codex y el Experience Lab. Para pasar desde 0.3.2 o rc.14, ver «Actualizar, migrar y volver» en el [README](README.md).

**Cambia lo que hacías**

- Antes de trabajar en un repo hay que darlo de alta: `tako init` lo inicia, lo retoma y lo repara. Hasta READY no nace ningún oficio.
- Jira es obligatorio. Ya no existe `tako jira proyecto -`.
- Un oficio nace por `tako despachar`, en una sesión propia.
- Una regla aprendida se activa solo después de correr su prueba.
- Un pedido de «solo definir» no pasa a construcción sin cambiar antes la operación.

**Nuevo**

- Codex CLI como segundo entorno: oficios, hooks, gates y consumo.
- Perfiles por repo derivados de los ocho oficios base, con versiones, vuelta atrás y revocación.
- Conocimiento del repo con fuente y vigencia, mapa que se invalida por partes y reorganización de archivos con vuelta atrás.
- Especialistas externos en versión fija, con hash, licencia y alcance por repo.
- Ledger de tokens único para Control y oficios, y dashboard HTML. Solo tokens, sin dinero.
- Elección de modelo por evidencia, apagada salvo que la prendas.
- Experience Lab: agentes que no ven el código usan el sistema antes de que te llegue.
- G0 y G1 delegables en tareas de bajo riesgo. G2 es siempre de una persona.

**Corregido**

- Un proceso que moría a mitad de una escritura podía dejar el repo trabado, con Tako tomándolo por uno de 0.3.2.
- Dos expedientes parecidos ya no se pasan datos privados.
- Varios procesos podían crear el mismo issue dos veces, y un cambio hecho por otra persona en Jira se pisaba.
- El consumo de Control, oficios y sesiones cortadas se concilia sin contar dos veces.
- Las rutas fuera del proyecto, como `/tmp/x`, se confundían con rutas de adentro.

## 0.4.0-rc.14 y anteriores

Ver el historial de candidatas en `diseno/construccion/resultado-final.md` del repositorio.
