Leé este archivo cuando vas a correr una etapa o un paso: solo la sección de esa etapa. Con `tako guia` se lee de a una sección, sin cargar el archivo entero.

# Etapas E0–E6

Control entra a una etapa por `tako siguiente` o por R-DESBLOQUEAR. No salta una etapa viva. No produce la pieza.

Convenciones de acá en adelante:

- Sin id en el comando = expediente activo.
- Texto de ítem: `tako add ac "…"`, y lo mismo con `req`, `dec`, `sup`, `limite`.
- Varios escalares en una llamada: `tako set campo=valor otro="texto con espacios"`.
- Bitácora: `tako bitacora --paso "…" --quedo "…" --siguiente "…"`. El `|` parte líneas. Tope 15 entre los tres campos.
- Cerrar etapa que sí avanza: `tako checkpoint --motivo etapa`. Eso reindexa la memoria. No abras etapa nueva si el motivo fue `tope_contexto` o `apagado`.
- Nacer un L2 = R-NACER en `rutinas.md`, con el rol, el paso y el `--hacer` que dice el paso.
- Transición legal, aunque la etapa esté apagada: `nueva → definiendo → planeada → en_curso → verificando → hecha`. `bloqueada` y `abandonada` salen por sus rutinas. `definir-solo` puede ir a `hecha` desde `definiendo` con G0 resuelto.

Al salir de Entrada el estado sigue `nueva`. Pasa a `definiendo` cuando arranca Discutir (o el sustituto de una etapa apagada).

---

## E0 — Entrada

Entra cuando llega un mensaje y Control no está ya adentro de un gate o un desbloqueo clasificado en este mismo turno.

Objetivo: saber si es delivery, qué expediente es, qué operación y qué tamaño.

No hace: nacer un L2. Inventar AC en `estandar` o `grande`. Entrevistar una continuación.

Excepción: en un `fix-defect` estándar sin `--cambia-ac`, Control copia el AC literal del defecto o del Requirement que el defecto rompe (texto de Jira o del usuario, sin reescribir). Eso no es inventar. Si no hay texto literal, no es esta excepción: va `--cambia-ac` y nace el Definidor.

### E0.0

¿Hay L0 con nacimiento vivo, o ciclo a mitad, y este mensaje no es respuesta de gate ni de bloqueo, ni un pedido nuevo distinto?

```text
tako get estado
tako get nacimiento
tako get ciclo
tako get paso_actual
tako get bloqueo
tako get gates
```

Sí → `tako restart`. Fin de Entrada. Seguí lo que imprima (R-RETORMAR).

Arranque de sesión con expediente ya abierto: `tako restart` antes de leer el texto como pedido nuevo. Si el activo está `hecha` y hay cola, no es un pedido nuevo: `operaciones.md`.

Pedido distinto, con otro expediente todavía abierto: no lo pises. `tako new --titulo T --pedido P --origen nueva --cola`. El activo sigue donde estaba. Si el usuario pide cambiar de expediente: `tako activo ID`.

HALT y el mensaje no es restart ni “seguí”: no corras `tako restart`. Decí que hay checkpoint y que el comando es `/DEV-RESTART`. El pedido nuevo, si es otro trabajo, va con `--cola`.

### E0.1

Leé el mensaje. Si no hay `delivery/`, no corras `tako new` todavía: E0.4 puede ser compañía, y compañía no crea casa.

### E0.2

¿Pide abandonar un expediente abierto (“abandoná”, “no sigas”, `/DEV-STOP`)?

Sí → R-ABANDONAR (`tako unlock` y `tako abandonar`). Fin.

### E0.3

¿El activo está `bloqueada`, o tiene un gate `pendiente`, y el mensaje es de este hilo?

```text
tako get estado
tako get bloqueo
tako get gates
```

Sí → no es Entrada. Andá a E0.3b.
No → seguí en E0.4.

### E0.3b

Gate `pendiente`: tratá el mensaje como respuesta de R-GATE.

- Sí / dale / aprobado, sin cambiar el objetivo → Control NO aprueba el gate. Si el gate no tiene solicitud, `tako gate gN solicitar` (el que esté pendiente). Después: "Para aprobarlo, confirmá el pedido de permiso de Claude Code o escribí en tu terminal `tako aprobar gN` (en una terminal propia, fuera de Claude Code, con el comando exacto que imprime el CLI: ahí `tako` no está en el PATH y se corre `python "<plugin>/scripts/tako.py" …`; el prefijo `!` no cuenta como persona)". Un “sí” en el chat no registra nada: el gate se aprueba cuando `tako aprobar` lo registra (GOV-02). Si después cambia un AC, una T o un artefacto, esa aprobación deja de valer y hay que pedirla de nuevo.
- No, con motivo → no avances. `tako bitacora --paso "gate rechazado" --quedo "<motivo>" --siguiente "seguir en la etapa del gate"`. G0 rechazado se queda en Discutir. G1 rechazado se queda en Planificar. G2 rechazado: nombrá si vuelve Verificar o Discutir (E6.4) y andá a ese paso.

Bloqueo `pendiente`: el mensaje es la respuesta. R-DESBLOQUEAR. No vuelvas a E0.7.

### E0.4

¿El pedido es de compañía (marca, precio, onboarding, voz de embajador, filosofía) y no pide construir, corregir ni especificar?

Leé `compania.md`. Sí → no hay `tako new`. Una línea: a qué célula va. Fin.

### E0.5

Buscá L0 abierto del mismo trabajo (`nueva`, `definiendo`, `planeada`, `en_curso`, `verificando`, `bloqueada`).

```text
tako tablero
```

Hay, y ese L0 ya tiene ciclo o `paso_actual` → `tako activo ID` y `tako set origen=continuacion`. Andá a E0.8.
Hay, y está `nueva` sin paso (hijo en cola que todavía no arrancó) → `tako activo ID`. No pongas `origen=continuacion`. Andá a E0.9.
No hay → E0.6.

### E0.6

Buscá L0 `hecha` del mismo trabajo (`tako get` sobre los ids que el tablero ya no lista como abiertos: están en `delivery/expedientes/`).

Hay, y el pedido la reabre → no escribas en el viejo. Es solo lectura.

```text
tako new --titulo T --pedido P --origen retrabajo --padre ID
```

Andá a E0.9 con el hijo.

Hay, y el usuario no está pidiendo otra cosa → plantilla ENTREGA con ESTADO `hecha` y PENDIENTE “ya está cerrada”. No reabras.

No hay → E0.7.

### E0.7

No hay expediente.

```text
tako init
tako new --titulo T --pedido P --origen nueva
```

`tako init` solo si no existe `delivery/`. `tako new` deja `estado=nueva` y `vueltas=0`, y lo deja activo. El título es una frase corta del pedido. `pedido_original` es el texto del usuario.

Primera corrida sobre un repo que ya tiene código: esta, la del `tako init`, no cada reconstrucción del mapa. Procedimiento en `mapa.md`, R-MAPA. Después de `tako new`:

```text
tako mapa construir
```

Si el mapa no tiene archivos, no es esta propuesta. Si `jira.features` ya tiene nombres, no propongas. Si no: leé el mapa (`tako mapa resumen`; `tako mapa buscar` si falta un símbolo). Decidí los flujos. Cada uno es `{nombre, descripcion}`: el nombre es el que se confirma, no otro texto. Escribilos en el mapa. Ninguno: la lista queda vacía.

```text
tako mapa flujos
tako mapa flujos Gasto "anota un gasto" Login entra
```

`tako features proponer`. Si no hay flujos, la persona ve la lista vacía, la propuesta termina y no se crea ningún Epic. No confirmes.

Si hay flujos, mostrá la lista. Una pregunta, como máximo 3, plantilla FALTAN DATOS o una línea. No una pregunta por flujo.

```text
PREGUNTO
1. ¿Confirmás estos flujos? Gasto · anota un gasto. Login · entra. Recomendado: los que propusiste. Si no contestás: ninguno, y no hay Epic.
```

Con el sí, o con los nombres que dejó, sin cambiarles el texto:

```text
tako features confirmar --flujo Gasto --flujo Login
```

Eso no llama a Jira y no crea el Epic. Si no confirma ninguno, no corras el confirmar: no hay Epic.

Si `jira.features` ya tiene nombres, no propongas y no confirmes. Un `tako mapa construir` posterior no toca `jira.features`, no encola un alta y no vuelve a proponer. Después, E0.9.

### E0.8

Continuación.

```text
tako get nacimiento
tako get ciclo
tako get paso_actual
```

`nacimiento` vivo o interrumpido → `tako restart`. Fin.

Si el nacimiento está cerrado: no re-entrevistés DEC, AC ni G0 aprobado. Ciclo, turno y paso los dice el L0. Andá a esa etapa y a ese paso. Fin de Entrada.

### E0.9

Clasificá operación. Una sola. Escribila en E0.11, no antes de E0.10b.

| El pedido | `operacion` |
|---|---|
| Existe y está mal | `fix-defect` |
| Existe y se quiere distinta | `change-feature` |
| No existe | `add-feature` |
| Mismo comportamiento, otra forma | `refine-code` |
| Solo cerrar el qué, sin construir | `definir-solo` |
| Slice vertical, de punta a punta, a propósito | `build-mvp` |

Si encajan dos, gana la más chica de alcance: un bug no es un MVP; un refactor que cambia lo que el usuario ve es `change-feature`. Un MVP explícito (el usuario pidió el producto de punta a punta, o varios flujos del mismo producto) sigue siendo `build-mvp`. No lo bajes a `add-feature`. El recorrido y el primer movimiento están en `operaciones.md`.

### E0.10

Clasificá tamaño. Si dudás, el menor. Tabla y flags en `mascara-y-tamano.md`. No uses persona-día ni puntos de función.

### E0.10b

R-PARTIR. Contá objetivos observables (frases que se puedan fallar).

Uno → seguí con este L0.
Dos o más →

```text
tako partir --objetivo "…" --objetivo "…" --titulo "…" --titulo "…"
```

El CLI deja el primero activo y el resto en cola. Seguís con el primero. No copies el pedido entero a cada hijo.

### E0.11

```text
tako set operacion=fix-defect tamano=chica objetivo_unico="…"
```

`objetivo_unico` es una frase que se puede fallar. Si en este momento no la podés escribir sin adivinar, dejala para Discutir: no inventes el AC. Operación y tamaño sí se escriben ahora.

### E0.12

```text
tako mascara [--ui-datos] [--cambia-ac] [--trigger auth,pagos,pii,dinero,secretos,permisos] [--dependencias]
```

Qué flag corresponde: `mascara-y-tamano.md`. Anotá en la bitácora si el Guardián quedó en trigger. No edites la máscara a mano.

### E0.13

R-COMPRIMIR.

```text
tako bitacora --paso "entrada: <operacion> <tamano>" --quedo "mascara lista" --siguiente "E0.14"
```

### E0.14

Leé la máscara (`tako get mascara`) y `tako siguiente`.

- Discutir en sí, o hace falta Definidor → etapa E1, paso E1.1. `build-mvp` entra acá: Definidor está en `si`.
- Discutir en `corto` (la máscara lo dice, y Definidor no está en `si`) → E1.1 con turno `control-corto`, después E1.2. No alcanza con que el AC entre en una frase. `estandar`, `grande` y `build-mvp` no entran en este ítem.
- Discutir apagado (`refine` chica, o la máscara no prende Definidor y el objetivo ya es observable) → no entrevistés. Igual caminá el estado: `tako set estado=definiendo`, escribí objetivo, un límite y un AC que no adivinan (“el comportamiento observable de X se mantiene” solo si eso es verdad en el pedido), `tako gate g0 solicitar` (la persona corre `tako aprobar g0 --saltear`), bitácora “discutir no existió”, `tako checkpoint --motivo etapa`, `tako siguiente`.

**L0 al salir:** id, pedido, origen, operacion, tamano, mascara. `estado` sigue `nueva` salvo que E0.14 ya haya tenido que caminar a `definiendo` porque Discutir no existe.

---

## E1 — Discutir

Entra cuando E0 terminó y Discutir corre o es corto, o cuando G0 fue rechazado.

Objetivo: objetivo, límites y AC observables. G0 resuelto.

No hace: pantallas, plan, código. Más de 3 preguntas por tanda.

### E1.1

```text
tako set estado=definiendo ciclo=discutir turno=definidor
```

Modo corto → `tako set turno=control-corto`.

### E1.2

¿Modo corto? Lo es si Definidor está en `no` en la máscara: `fix-defect` trivial o chica, `fix-defect` estándar sin `--cambia-ac`, y `refine-code`.

No es corto, aunque el objetivo entre en una frase: cualquier fila con Definidor en `si`. Eso incluye `build-mvp`, `change-feature`, `add-feature`, y `fix-defect` estándar o grande con `--cambia-ac`. Un `change-feature`, `add-feature` o `build-mvp` estándar o grande no se vuelve corto porque el AC cabe en 1–2 frases: sigue en E1.3.

`--cambia-ac` también va si el arreglo saca funcionalidad (un botón, un tipo de adjunto, un camino que hoy anda), aunque el defecto parezca chico. Antes de escribir un AC que quita algo, buscá el Requirement que lo pide (`tako jira buscar`) y preguntá.

Un AC del tipo "no rompe nada" se escribe "sin fallas nuevas respecto de main": la base es la suite de main medida en E0/E1 (cuántas fallan y cuáles), anotada con `tako bitacora --quedo "base main: …"`. Las fallas que ya estaban no cuentan.

Corto no saltea G0: en `estandar`, G0 se abre igual (`mascara-y-tamano.md`).

Sí:

```text
tako set objetivo="…" objetivo_unico="…"
tako add limite "…"
tako add ac "…"
```

No nace Definidor. Andá a E1.8.

No → E1.3.

### E1.3

¿Ya hay output válido del Definidor?

```text
tako get artefactos
```

Si `definicion` apunta a un archivo y `tako validar --rol definidor <archivo>` no lista huecos → E1.6.
Si no → E1.3a si `tako siguiente` dice `archivista`; si no → E1.4.

### E1.3a

En `add-feature` y `change-feature`, con la máscara del archivista en `si`, credenciales JIRA_* y `jira.proyecto`, `tako siguiente` dice `archivista` antes del Definidor. Vale con Feature ya asignado y también sin key en `jira.feature`, si Jira responde.

Con Feature ya asignado: el archivista va primero. Al cerrar, el Definidor nace. `tako feature confirmar` no reemplaza esa key.

Sin key en `jira.feature` y con Jira respondiendo: el archivista propone. Control muestra FEATURE PROPUESTO y corre `tako feature confirmar PM-9` o `tako feature confirmar nuevo` antes de `tako nacer --rol definidor`. Hasta esa confirmación el Definidor no nace. `tako feature confirmar PM-9` deja `jira.feature` en esa key y en ninguna otra. `tako feature confirmar nuevo` deja `jira.feature` sin key de Feature existente y entonces el Definidor nace. El expediente no pasa a `bloqueada`.

Sin una de las tres variables JIRA_*, sin `jira.proyecto`, con la máscara en `no`, o si `tako nacer --rol archivista` dice que Jira no responde: no hay propuesta. El archivista queda salteado, `tako siguiente` pasa a `discutir`, el Definidor nace sin estos antecedentes y el expediente no se bloquea.

R-NACER Archivista. Paso `E1.3a`. `--hacer` lleva el pedido y, si ya hay, el Feature (`jira.feature`). Su contrato se guarda con `tako cerrar --artefacto antecedentes --archivo delivery/artefactos/<id>/antecedentes.md` (máx. 80 líneas; con 81 falla y no se guarda). El Definidor y, con Diseñador en `si`, el Diseñador lo reciben por `--lee` automático; ningún otro rol. No lo leas ni lo pegues en el chat: el histórico no sube a la sesión principal.

Si Jira no responde o el archivista no puede leer y ya había Feature: `tako cerrar` sin `--artefacto`. Eso lo da por corrido, el Definidor nace sin `antecedentes` en LEE y el expediente no se bloquea.

Se genera una vez: un retome o un segundo Definidor reusan el mismo archivo. Después → E1.4.

### E1.4

R-NACER Definidor. Paso `E1.4`. `--hacer` lleva: pedido, objetivo provisorio si hay, límites provisorios si hay, DEC lockeadas, preguntas abiertas. `--lee` solo esos paths (pedido no es path: va en `--hacer`). No abras G0 antes de este contrato: un gate `pendiente` niega `tako nacer`.

Artefacto: `definicion`. Archivo: `delivery/artefactos/<id>/definicion-v1.md`.

### E1.5

Leé `HUECOS DEL USUARIO` del contrato.

Hay huecos → R-AUTONOMIA primero. Si la escalera no cierra: R-BLOQUEAR con como máximo 3 preguntas (plantilla FALTAN DATOS). No nazcas a nadie mientras tanto.

Al volver (R-DESBLOQUEAR ya corrió): meté las respuestas donde correspondan (`tako add`, `tako set`, `tako dec-lock`). Si el contrato quedó incompleto, R-NACER Definidor una vez más, paso `E1.5`, `--hacer` con las respuestas. No hay una tercera nacida por el mismo hueco.

No hay huecos → E1.6.

### E1.6

Validá AC, vos, sobre el contrato:

- cada AC se puede fallar con un hecho;
- no hay adjetivos (“simple”, “lindo”, “claro”) como criterio;
- todos los AC apuntan a un solo objetivo observable;
- un segundo objetivo → R-PARTIR. El hijo es otro L0. Este no se hincha.

Fallan → R-NACER Definidor una vez, paso `E1.6`, `--hacer` con el hueco nombrado (“AC-02 no se puede fallar”).
Segunda vez → `tako bloquear --pregunta "estos AC no son observables: …" --recomendado "…"`.

Pasan → E1.7.

### E1.7

Pasá el contrato al L0. No pegues el texto largo. Los REQ y los SUP ya los cargó `tako cerrar` de R-NACER (`tako get requisitos`, `tako get supuestos`): no los cargues de nuevo. Uno que el contrato no traía va con `tako add req --nuevo "…"` o `tako add sup --nuevo "…"`.

```text
tako set objetivo="…" objetivo_unico="…"
tako add limite "…"
tako add ac "…"
tako add dec "…"
tako dec-lock DEC-01
```

Una llamada `tako add` por ítem. DEC solo se lockea si el usuario ya la cerró o es un no negociable de `proyecto.md`. Una regla de negocio leída del código no es DEC: SUP, o pregunta si no se revierte barato (`autonomia-quorum.md`). El resto queda en el L0 sin lock, o como SUP.

El puntero `definicion` lo deja `tako cerrar` de R-NACER. Si el modo fue corto y no hubo archivo, no inventes un artefacto.

### E1.8

R-GATE G0. Texto que mostrás, en GATE de la plantilla PUEDE EJECUTAR: el objetivo, los límites y los AC. Pregunta: “¿Este resultado y estos límites?”

```text
tako gate g0 solicitar
```

cuando la máscara/tamaño lo permite (`trivial` / `chica` y no adivinaste): igual lo registra la persona, con `tako gate g0 solicitar` y `tako aprobar g0 --saltear`. Si no se saltea:

```text
tako gate g0 solicitar
```

Eso registra el pedido (no reabre nada: `tako gate g0` consulta el estado sin cambiarlo) y esperá a la persona (`tako aprobar g0`). No → bitácora con el motivo. Quedate en E1. Ajustá con el Definidor (una nacida, paso `E1.8`) o con una pregunta. No vayas a Diseñar.

### E1.9

Solo si `operacion=definir-solo`.

Mirá cada AC. Si `tamano` es `estandar` o `grande` y no podés afirmar que se observan sin mentir:

```text
tako nacer --rol verificador --paso E1.9 --hacer "modo criterios: ¿cada AC se puede fallar? No hay pieza."
```

Artefacto `verificacion-criterios`, archivo `verificacion-criterios-v1.md`. No es Verificar de una ola. No hay Liberador.

Con G0 resuelto:

```text
tako bitacora --paso "definir-solo" --quedo "G0 resuelto, sin construir" --siguiente "hecha"
tako checkpoint --motivo etapa
tako set estado=hecha ciclo=enviar
```

Postmortem si el Definidor falló formato o criterio dos veces: `aprendizaje.md`. Fin de la tarea. Plantilla ENTREGA.

### E1.10

Si no era `definir-solo`:

```text
tako bitacora --paso "G0 <aprobado|salteado>" --quedo "AC en L0" --siguiente "tako siguiente"
tako checkpoint --motivo etapa
tako siguiente
```

Andá a la etapa que imprima.

---

## E2 — Diseñar

Entra cuando G0 está resuelto y la máscara prende Diseñador.

Objetivo: DEC lockeadas y contratos citados.

No hace: diez variantes. Rediseñar marca u Objeto financiero. Código.

### E2.0

¿La máscara prende `disenador` en `si`?

```text
tako get mascara
```

No (apagado o `corto`) → bitácora “diseñar no existió”. `tako checkpoint --motivo etapa`. `tako siguiente`. Fin.

En `build-mvp` el Diseñador es slice: tratalo como corto. Escribí el recorte del slice en una DEC (`tako add dec "slice: …"` + `tako dec-lock`) si cabe sin adivinar. Si el slice toca UI o datos que no están lockeados, no es corto: volvé a correr `tako mascara --ui-datos` (más los otros flags que ya correspondían) y seguí en E2.2.

### E2.1

¿El cambio cabe en DEC ya lockeadas?

```text
tako get decisiones
```

Sí → igual que E2.0. No nazcas Diseñador. Bitácora “cabe en DEC ya lockeadas”.

### E2.2

Elegí un modo. Uno.

| El cambio | Modo |
|---|---|
| Solo pantalla o estados | `ui` |
| Solo entidades o mensajes | `datos` |
| Solo límites entre piezas | `sistema` |
| Más de uno | `mixto` |

`mixto` se trabaja en este orden: datos, después sistema, después ui. Un nacimiento, el orden va en `--hacer`. No son tres expedientes.

### E2.3

G0 ya está resuelto, así que el estado puede ser `planeada`.

```text
tako set estado=planeada ciclo=disenar turno=disenador
```

Si el CLI rechaza `planeada` porque G0 no está resuelto, no estás en E2: volvé a E1.8.

### E2.4

R-NACER Diseñador. Paso `E2.4`. `--hacer`: modo, REQ, AC, DEC previas, restricciones de `proyecto.md` (Objeto financiero no se toca). `--lee`: el artefacto `definicion` si existe.

Artefacto `contratos`. Archivo `contratos-v1.md`.

### E2.5

¿El contrato trae una decisión que solo el usuario o la compañía cierran (gusto, marca, voz, precio, recorte no lockeado)?

Sí → R-AUTONOMIA. Si toca no negociable o gusto no lockeado: R-BLOQUEAR esa decisión, una pregunta.
Al volver: `tako add dec --nuevo "…"` y `tako dec-lock DEC-0N`. Si el contrato quedó corto, R-NACER Diseñador una vez más, paso `E2.5`.

### E2.6

Compará los contratos contra `tako get aceptacion`. Control hace esa comparación. No nazcas al Definidor para “pasar los contratos”.

Un AC sin cobertura → R-NACER Diseñador una vez, paso `E2.6`, `--hacer` con el AC nombrado.
Sigue descubierto → R-BLOQUEAR “el contrato no cubre AC-0N”.

### E2.7

`tako cerrar` del Diseñador ya cargó las DEC del contrato, lockeadas, y escribió el puntero `contratos`: no las cargues de nuevo. Mirá `tako get decisiones`. Si el contrato cerró una decisión que no quedó cargada:

```text
tako add dec --nuevo "…"
tako dec-lock DEC-0N
```

El diseño entero no entra al L0.

### E2.8

```text
tako bitacora --paso "contratos lockeados, modo <modo>" --quedo "DEC en L0" --siguiente "tako siguiente"
tako checkpoint --motivo etapa
tako siguiente
```

---

## E3 — Planificar

Entra cuando G0 está resuelto, los contratos están citados o Diseñar no existió, y la máscara prende Planificador (o hay que escribir la T única).

Objetivo: olas con criterio de hecho. G1 resuelto.

No hace: diseñar, codear, inventar T fuera de los AC.

### E3.0

¿`planificador` está en `si`?

No (`trivial`, `chica` de una pieza, o `corto` en mvp) → Control escribe una sola T. El criterio de hecho son los AC. No nace Planificador.

```text
tako add tarea --ola 1 --pieza "…" --criterio "<AC en una frase>" --write a,b --read c,d
tako gate g1 solicitar    # la persona corre `tako aprobar g1 --saltear`
tako set estado=planeada ciclo=planificar turno=control-corto
tako bitacora --paso "una T, G1 salteado" --quedo "T-01" --siguiente "ejecutar"
tako checkpoint --motivo etapa
tako siguiente
```

Fin. Si no podés nombrar `files_write` sin inventar, dejá `--write` vacío: esa T no va a poder nacer en paralelo (E4.2b); en serie sí, después de inferir en E4. Completar en E4 los archivos de una T que se aprobó vacía (`tako lock T-0N --write …`) no invalida G1; cambiar los de una T que ya los tenía, sí.

`corto` en mvp: la misma T única, no un plan de varias olas. Si de verdad hay dependencias, no es corto: `tako mascara --dependencias` (conservando los otros flags) y E3.1.

### E3.1

```text
tako set estado=planeada ciclo=planificar turno=planificador
```

`planeada` exige G0 `aprobado` o `salteado`. Si `tako set` falla, volvé a E1.8. No fuerces el estado.

### E3.2

R-NACER Planificador. Paso `E3.2`. `--hacer`: objetivo, límites, REQ, AC, tamaño, y el primer movimiento de la operación (`operaciones.md`). `--lee`: `definicion` y `contratos` si existen.

Artefacto `plan`. Archivo `plan-v1.md`.

### E3.3

Validá el plan, vos, sobre el contrato:

- cada T tiene criterio de hecho;
- 2 o 3 T por ola;
- dependencias explícitas (`depende`);
- dos T que tocan los mismos archivos no van en la misma ola;
- cada AC está en el `mide` de una T (G1 no se pide si falta uno);
- el plan no agranda límites ni agrega objetivos.

Falla → una devolución: R-NACER Planificador, paso `E3.3`, `--hacer` con el hueco (“T-02 no tiene criterio”, “ola 1 tiene 5 T”, “agrega un objetivo”).
Segunda vez → `tako bloquear --pregunta "el plan no es ejecutable: …" --recomendado "…"`.

### E3.4

Por cada T del contrato:

```text
tako add tarea --ola N --pieza "…" --criterio "…" --depende T-01,T-02 --write a,b --read c,d --mide AC-01,AC-03
```

Si la T tiene que quedar igual a una maqueta (un HTML o una imagen del repo), sumá `--maqueta <path>`: el paquete del Constructor le pide compararla. Un archivo en `--read` no alcanza.

El plan entero queda en el artefacto. El L0 se queda con ids, ola y criterio.

### E3.5

R-GATE G1. Texto: el `TEXTO GATE 1` del Planificador, sin el resto del plan. Pregunta: “¿Este recorte y este orden?”

Si la máscara decía saltear, ya saliste por E3.0. Acá el gate es real:

```text
tako gate g1 solicitar
```

Sí → la persona corre `tako aprobar g1` (Control no aprueba).
No (`tako rechazar g1 --motivo "…"`) → bitácora con el motivo. Quedate en E3. Recortá (una nacida del Planificador, paso `E3.5`) o una pregunta. No vayas a Ejecutar.

### E3.6

```text
tako bitacora --paso "G1 <aprobado>" --quedo "T en L0" --siguiente "ejecutar"
tako checkpoint --motivo etapa
tako siguiente
```

---

## E4 — Ejecutar

Entra cuando G1 está `aprobado` o `salteado` y hay T `pendiente`.

Objetivo: la pieza de una ola, lista para medir.

No hace: codear “un toque”. Mandar el plan entero si solo corre la ola 2. Nacer al Verificador en el mismo subagente.

### E4.1

Elegí la próxima ola cuyas dependencias están `entra`.

```text
tako get tareas
```

No hay T `pendiente` → no es Ejecutar. `tako siguiente`. Fin.

### E4.2

```text
tako set estado=en_curso ciclo=ejecutar turno=constructor
tako git rama
```

`tako git rama` crea `{clave Jira}-{slug}` desde la base (o vuelve a ella). La base es `git.base` si está fijada; si no, la rama principal que existe (`main`, `master` o la del remoto). En un repo sin commits la rama nace vacía y el primer commit va en ella: no le pidas al usuario un commit inicial. Si el repo no usa git, saltealo y anotalo en la bitácora.

Un retrabajo (NO ENTRA, hijo `origen=retrabajo` con el PR del padre abierto) usa la rama del Expediente que ya existe: `tako git rama` vuelve a ella. No abras una rama nueva por el defecto ni con otra clave.

### E4.2b

R-PARALELO y R-LOCK, antes de nacer, para cada T de esta ola.

Si el Planificador no dejó archivos, inferilos del repo (lectura) o de la pieza de la T, y anotalos:

```text
tako lock T-01 --write a,b --read c,d
```

Lock denegado → esa T no nace. Queda `pendiente`. Bitácora: quién tiene el write.

Ninguna T de la ola se puede lockear → no nazcas. Si el choque es con otro expediente, este puede seguir en otra T que no choque, o esperar. No abras otro Ejecutar “porque autonomía”.

Sin lista de archivos, la T no nace en paralelo. Puede nacer en serie, sola, cuando le toque.

### E4.3

¿La ola tiene más de una T, ninguna comparte path entre write/write ni write/read, y todas tienen lock?

Sí → R-NACER Constructor por cada T, paquetes distintos. El primero sin flag. Los siguientes:

```text
tako nacer --rol constructor --paso E4.4 --tarea T-02 --paralelo --hacer "…" --lee …
```

Al volver, cada una sigue E4.5–E4.7 por su lado. No fusiones piezas a mano: cada una tiene su artefacto `construccion-T-0N`.

Si se tocan archivos → una T por vez. Las otras esperan.

### E4.4

R-NACER Constructor. Paso `E4.4`. `--tarea` es la T de esta ola, no el plan entero. `--hacer`: id de T, criterio, DEC lockeadas que toca, y el primer movimiento de la operación (`operaciones.md`). Sin ese movimiento el Constructor improvisa. Si la bitácora trae un REPLANTEO MINIMO, ese texto es el `--hacer` y el informe de verificación va en `--lee`: no pegues el intento que falló. `--lee`: `contratos` si existe, `plan` solo la parte no — el CLI arma el paquete desde el L0; en `--lee` van paths de esta T (contratos, y el archivo de la T anterior de la misma ola si esta depende y hace falta leerlo).

Artefacto `construccion-T-01`. Archivo `construccion-T-01-v1.md`: lo escribe `tako cerrar` con el mensaje final del Constructor, leído de su transcript. Control nombra el archivo y no lo copia ni lo edita. No le pidas al Constructor que escriba en `delivery/`: el hook se lo niega, con Write o con Bash.

### E4.5

El contrato dice `BLOQUEO`.

R-AUTONOMIA sobre ese hueco. Si no se cierra: R-BLOQUEAR con el hueco del Constructor, una pregunta. No “ajustes” AC ni contratos. No sigas a Verificar.

### E4.6

El contrato trae `DESVIOS` que cambian comportamiento (lo que el usuario observa, un AC, un límite).

Tratalo como bloqueo de alcance. R-BLOQUEAR. No sigas. Un desvío táctico que no cambia comportamiento se queda en el artefacto y se le pasa al Verificador en `--lee`. No lo conviertas en AC nuevo.

Si la pieza muestra que un AC no se puede observar, no lo borres. R-BLOQUEAR, o volvé a Discutir con `tako gate g0 pendiente --reabrir --motivo "…"`, dicho en voz alta.

### E4.7

El contrato dice `LISTO PARA VERIFICAR`.

El puntero lo deja `tako cerrar`. No marques la T `entra`: eso sale de Verificar. Los locks se quedan hasta ENTRA o hasta abandonar.

```text
tako tarea T-01 lista
tako git commit --tarea T-01 -m "<pieza de la T>"
```

Un commit por T, con la clave Jira adelante. Un `git commit` a mano sin la clave lo bloquea el hook. Una vuelta de retrabajo es otro commit de la misma T.

`lista` = pieza entregada, todavía no medida. `pendiente` = no se construyó. `entra` = Verificador dijo ENTRA.

### E4.8

```text
tako bitacora --paso "ola lista para medir" --quedo "locks siguen" --siguiente "verificar"
tako checkpoint --motivo etapa
tako siguiente
```

---

## E5 — Verificar

Entra cuando hay pieza de la ola sin `ENTRA` de esta ola.

Objetivo: cada AC de la ola medido. La pieza entra o vuelve.

No hace: reescribir la pieza. Arbitrar gusto. Saltar el tope de 3 vueltas por T.

### E5.1

```text
tako set estado=verificando ciclo=verificar turno=verificador
```

### E5.2

R-NACER Verificador. Paso `E5.2`. `--hacer`: solo los AC que el plan mide en esta ola (el paquete los lista, y dice cuáles ya tienen evidencia), F1 F2 F3 literales (están en `compania.md`). `--lee`: el `construccion-T-0N` de esta ola, y `plan` si existe.

Artefacto `verificacion-ola1`. Archivo `verificacion-ola1-v1.md`. Subí el número de ola. Cada vuelta de la misma ola sube `v`.

### E5.3

`tako validar` tiene que haber pasado, y además el contrato nombra cada AC de la ola y los tres F.

Habla de estilo y no de AC → una devolución, R-NACER Verificador, paso `E5.3`, `--hacer` “medí AC y F1 F2 F3, no estilo”.
Segunda vez → el informe no entra. `tako bloquear --pregunta "el verificador no midió los AC" --recomendado "…"` o, si es el mismo fallo de formato que ya viste, `tako aprender` (ver `aprendizaje.md`) y bloqueá igual: sin cobertura no hay ENTRA.

F1, F2 o F3 en no → tratalo como NO ENTRA. No es gusto. Andá a E5.4.

### E5.4

NO ENTRA.

```text
tako vuelta --tarea T-0N
```

La T es la que no entró. Si es la única T sin entrar, `--tarea` se puede omitir. Imprime el número de vueltas de esa T. Si es menor que 3:

El replanteo es una línea: qué AC o qué F falló, y qué tiene que cambiar. Replanteo vacío no vuelve a Ejecutar.

```text
tako bloquear --pregunta "el NO ENTRA no nombra el hueco" --recomendado "…"
```

Con replanteo:

```text
tako bitacora --paso "NO ENTRA vuelta <n>" --quedo "<REPLANTEO MINIMO en una linea>" --siguiente "ejecutar misma ola"
tako checkpoint --motivo etapa
tako siguiente
```

Misma ola, misma T. El Constructor nace de nuevo en E4.4. `--hacer` es el REPLANTEO MINIMO. `--lee` es el artefacto de verificación. Después, el Verificador mide el AC que falló y los que el diff del arreglo toca; los demás se citan. No reinicies G0. No pegues el razonamiento del intento que falló.

Si un AC falló porque una evidencia salió con exit distinto de 0, la vuelta es una correctiva y no se pide `tako vuelta` aparte:

```text
tako correctiva --ac AC-01 --criterio "<qué tiene que cumplir la T nueva>" --desde E-0001 --files src/a.py
```

En `verificando` crea una T en la última ola (origen correctiva, ligada al AC y a la E-nnnn que falló), invalida las evidencias de ese AC, reabre G2 si estaba aprobado, cuenta una vuelta más que la T que falló (o que las correctivas anteriores del mismo AC) y deja el expediente en `en_curso`. Después: `tako lock T-0N`, R-NACER del Constructor, y de nuevo E5.1. Al llegar al tope la correctiva bloquea igual que `tako vuelta`.

Si imprime TECHO (vuelta 3) el CLI bloquea. No nazcas al Constructor solo. Plantilla ENTREGA con ESTADO `bloqueada`: lo mejor que hay, los huecos, y una pregunta — “¿cerramos así, recortamos AC, o pedís una vuelta excepcional?”. Esa pregunta es el bloqueo. Si `tako vuelta` no dejó `bloqueo` escrito, completalo:

```text
tako bloquear --pregunta "TECHO: ¿cerramos así, recortamos AC, o una vuelta excepcional?" --recomendado "…"
```

Al volver (R-DESBLOQUEAR, no E0.7), una sola rama:

- “Cerramos así” → `tako add dec --nuevo "<qué se acepta y por qué>"` y `tako dec-lock` (es decisión del usuario, nunca un SUP). Enviar (E6) con las T en `lista`. Los AC que no entran quedan en no. No marques `entra`. G2 se abre con esa cobertura. No lo des por aprobado vos.
- “Recortamos AC” → Discutir. `tako gate g0 pendiente --reabrir --motivo "recorte de AC"`. No mutes el AC en silencio. El recorte lo dice el usuario en el gate. Un AC que sale o que otro reemplaza se retira con `tako retirar AC-NN --motivo "…" [--por AC-MM]`: deja de exigirse en la verificación y en G2, y G0 se vuelve a pedir.
- “Vuelta excepcional” → un solo R-NACER más del Constructor, misma T, paso E4.4, con el replanteo en `--hacer`. No llames `tako vuelta` (el tope ya disparó). No pongas `vueltas` en 0.

### E5.5

ENTRA.

Por cada T de esta ola que el informe cubre:

```text
tako tarea T-01 entra
tako unlock T-01
```

¿Quedan T u olas `pendiente`?

```text
tako bitacora --paso "ola entra" --quedo "ola N entra" --siguiente "ejecutar ola siguiente"
tako checkpoint --motivo etapa
tako siguiente
```

`vueltas` es de cada T, con tope 3 por T: no se reinicia cuando una ola entra ni en ningún otro momento. El `vueltas` del expediente es la mayor de sus T. No hay `tako set vueltas` ni `set guardian_corrio`: una T nueva vuelve a pedir el Guardián.

¿Era la última ola?

- Guardián en trigger y `tako get guardian_corrio` no es verdadero → E5.6.
- Si no → `tako siguiente` hacia Enviar.

### E5.6

```text
tako set turno=guardian
```

R-NACER Guardián. Paso `E5.6`. `--hacer`: el trigger concreto (auth, pagos, PII, dinero, secretos o permisos), no una lista genérica. `--lee`: pieza de la ola y contratos tocados.

Artefacto `guardian`. Archivo `guardian.md`.

`BLOQUEA CIERRE` → R-BLOQUEAR con la mitigación y si cambia alcance.

- La mitigación no cambia alcance ni AC → no es un G0 nuevo. `tako add tarea --ola <la misma> --pieza "mitigacion: …" --criterio "…" --write …`, y Ejecutar esa T. `tako vuelta` cuenta como vuelta de calidad.
- La mitigación cambia alcance → es bloqueo de verdad. El usuario contesta. No mutes AC en silencio.

`NO BLOQUEA` → los riesgos quedan en el artefacto. No los subas al chat.

```text
tako bitacora --paso "guardian no bloquea" --quedo "riesgos en artefacto" --siguiente "enviar"
tako checkpoint --motivo etapa
tako siguiente
```

### E5.7

Si saliste de E5.4 o E5.5 sin checkpoint, cerralo antes de cambiar de etapa:

```text
tako bitacora --paso "verificar <entra|no entra>" --quedo "…" --siguiente "…"
tako checkpoint --motivo etapa
```

No lo dupliques si ese paso ya lo hizo.

### E5.8

Entra cuando `tako siguiente` dice `ensayar`: la última ola entró, el Guardián está resuelto y la máscara dio un ensayo C1 o mayor. Si el repo no tiene `delivery/lab/`, no entra y no bloquea. Guía: `${CLAUDE_PLUGIN_ROOT}/skills/fases/references/lab.md`.

```text
tako lab plan
tako lab ensayar
tako lab consolidar
```

1. `plan` dice `ENSAYO AUSENTE` → seguí a E6. El pasaporte lo informa.
2. Antes del primer ensayo del repo, el Guardián mira el mundo: datos sintéticos, servicios externos reemplazados, nada real. R-NACER con `--lee` del archivo del mundo.
3. `ensayar` abre varias sesiones y tarda minutos. Si lo corta el límite de uso, se repite y sigue donde quedó.
4. `consolidar` termina en `SIN BLOQUEANTES` → E6, o en `BLOQUEANTES` → por cada uno:

```text
tako correctiva --hallazgo CP-001/H-02 --files src/a.py
```

   Cuenta como vuelta de calidad, con el tope de siempre, y vuelve a Ejecutar. Después se verifica y se ensaya de nuevo: el plan repite solo las lentes que lo habían visto.
5. Corregido: `tako lab fijar CP-001/H-02`. Una sesión escribe la prueba permanente y otra la acepta. Si la rechaza, el motivo pasa a la próxima; después de dos rechazos seguí y decilo en el cierre.
6. Las preguntas de producto no bloquean. Van al pasaporte y las contesta la persona en G2.

`tako lab regresion` corre las pruebas selladas, sin modelos. Corrélas en E5.1 si el repo las tiene.

---

## E6 — Enviar

Entra cuando la última ola está `entra` y el Guardián está resuelto o no aplica.

Excepción: “cerramos así” (E5.4) entra acá con las T en `lista` y los AC que faltan en no. No marques `entra` para poder entrar.

Objetivo: empaque, G2, L0 archivado.

No hace: merge ni publicar. Reabrir Discutir desde adentro del Liberador.

### E6.1

El estado sigue `verificando` hasta E6.5. `pendiente_despliegue` exige G2 `aprobado`; `hecha` la confirma el usuario después de probar (E6.8).

```text
tako set ciclo=enviar turno=liberador
```

### E6.2

R-NACER Liberador. Paso `E6.2`. `--hacer`: que copie TOKENS con `tako tokens` (por área y total) y que el changelog no reabra alcance. `--lee`: el informe del Verificador y `guardian` si existe. No le pases el L0 entero: el paquete ya lo resume.

Artefacto `empaque`. Archivo `empaque.md`.

### E6.3

Leé `CHANGELOG` del contrato. Si agrega objetivo, AC o límite que no estaban, no entra.

Una devolución: R-NACER Liberador, paso `E6.3`, `--hacer` “el changelog reabre alcance: sacá X”.
Segunda vez → `tako bloquear --pregunta "el empaque reabre alcance" --recomendado "…"`.

### E6.4

R-GATE G2. Nunca `salteado`.

```text
tako gate g2 solicitar
```

`solicitar` registra el pedido con el digest de lo que se muestra; no aprueba. Falla si el cierre no está completo (empaque de E6.2, evidencia, veredicto del Verificador): lo que cambie después de pedir G2 anula la aprobación y la persona tiene que aprobar de nuevo. Texto: resultado + cobertura AC (id → sí/no). Pregunta: “¿Cumple el criterio?” Con Jira, decí también qué se cierra solo y qué no: los Defects vinculados al Expediente pasan a Completado, con el link al PR, cuando la persona confirma `tako hecha --probado`; el Requirement se cierra solo con este G2 del usuario (no con `--auto`).

Una frase tuya (“entra más o menos”, “el test queda para después”, “ya estaba”) no es evidencia. Sin veredicto ENTRA del Verificador no hay G2 `aprobado`, salvo “cerramos así” (E5.4): ahí la cobertura dice no en los AC que faltan.

Rechazado, y el motivo es calidad o evidencia → volver a Verificar (E5.2). Las vueltas no se ponen en 0. Si ya hubo 3, no nazcas solo: las tres ramas del TECHO están en E5.4.

Rechazado, y el motivo es el objetivo → volver a Discutir. G0 nuevo, dicho en voz alta:

```text
tako gate g0 pendiente --reabrir --motivo "…"    # reabre G0: anula la aprobación vigente; queda en el historial
tako set estado=definiendo ciclo=discutir turno=definidor
```

No mutes el objetivo en silencio. E1.8 cuando el usuario conteste.

Aprobado → la persona corre `tako aprobar g2`; con eso `pendiente_despliegue` queda habilitado mientras no cambien los AC, las T ni los artefactos. Control no aprueba G2. Seguí a E6.5.

### E6.5

Comprimí antes de congelar. Después `hecha` es solo lectura.

Si hay hermano en cola, `--siguiente` nombra ese id. Si no hay, “hecha”. El id se anota antes de congelar: después `hecha` es solo lectura. Cómo elegir el id: `operaciones.md`.

```text
tako bitacora --paso "G2 aprobado" --quedo "empaque" --siguiente "hecha | <id siguiente>"
tako checkpoint --motivo etapa
tako git push
tako set estado=pendiente_despliegue
```

`tako git push` sube la rama y abre el PR con la clave en el título (`git.push = "pr"`, por defecto) o hace merge ff a la base (`"directo"`). Lo hace Control, no el Liberador: los oficios no tocan el exterior. Si falla (sin remoto, sin permisos), decíselo al usuario antes de seguir.

`pendiente_despliegue` guarda la salida de `tako runbook` (si falla, preguntá los comandos una vez y guardalos en `delivery/proyecto.md`). Con Jira, el CLI deja el Expediente En curso, asignado al usuario, con el label `pendiente-despliegue` y el runbook como comentario.

No reescribas este L0. Un cambio posterior es hijo (`origen=retrabajo`).

### E6.6

Postmortem solo si pasó alguno de estos:

- un rol falló el formato dos veces;
- un NO ENTRA por el mismo tipo de hueco;
- un desvío de alcance;
- el paquete no orientó (el rol no sabía qué había pasado).

Seguí `aprendizaje.md`. `tako aprender` escribe en `delivery/oficio/<rol>/`, no en el L0, así que puede correr con el expediente ya `hecha`.

Si no pasó nada de eso, no hay postmortem. Un error único muere en el L0.

### E6.7

Plantilla ENTREGA.

```text
EXPEDIENTE
ESTADO       pendiente_despliegue
RESULTADO
EVIDENCIA    AC → sí/no
PENDIENTE
TE TOCA      salida de `tako runbook`
```

TE TOCA: corré `tako runbook` y pegá su salida (precondiciones, comandos con los valores reales, prueba manual con el resultado esperado). Si falta un valor, preguntalo una vez y guardalo en `## Comandos del repo` de `delivery/proyecto.md`.

### E6.8

Antes de `hecha`, mirá los disparos de E6.6. Si alguno pasó, corré el postmortem ahora: después nadie vuelve.

Cuando el usuario dice que desplegó y la prueba manual dio lo esperado, Control NO corre `hecha`: le pide que lo registre él, confirmando el pedido de permiso de Claude Code o escribiendo en su terminal `tako hecha --probado` (en una terminal propia, fuera de Claude Code, con el comando exacto que imprime el CLI: ahí `tako` no está en el PATH y se corre `python "<plugin>/scripts/tako.py" …`; el prefijo `!` no cuenta como persona). Suelta los locks y saca el label en Jira. Nunca `--auto`, ni con gates delegados: sin la confirmación del usuario, el expediente queda `pendiente_despliegue`. Si la prueba falló: `tako correctiva --ac AC-NN --criterio "…" [--defecto CLAVE]`, que vuelve a Ejecutar y reabre G2. Si falla después de `hecha`, es un hijo `origen=retrabajo`.

PENDIENTE vacío si no quedó nada. Si queda cola y no seguís en este turno, PENDIENTE dice `cola N` y el id. No pegues el empaque.

Si la bitácora nombró un id siguiente y el usuario no dijo parar ni abandonar, no preguntes “¿sigo?”. Después de esta plantilla: `tako activo` de ese id y E0.9 (`operaciones.md`). Si el hilo está al 85%, pará. CHECKPOINT HECHO. La bitácora ya nombra el id.

---

## Cola — mensajes que no son una etapa

| Llega | Hacé |
|---|---|
| Sesión nueva, chat cortado, “seguí”, `/DEV-RESTART` | R-RETORMAR. No re-clasifiques. |
| Mensaje y `estado=bloqueada` | E0.3b → R-DESBLOQUEAR → el paso que falló. |
| “abandoná” / “no sigas” / `/DEV-STOP` | `tako unlock` (sin T: todos) y `tako abandonar`. |
| Mensaje y `estado=pendiente_despliegue` | Si el usuario probó y anduvo, E6.8. Si no, repetí TE TOCA. |
| Mensaje y `estado=hecha` | E0.6. No reabrir. Si hay cola del mismo padre, `tako activo` del primero y E0.9. `operaciones.md`. |
| Mensaje y `en_curso` / `verificando` / `planeada` / `definiendo`, mismo trabajo | E0.8. Prohibido cambiar `operacion` salvo que el usuario lo pida explícito. |
| Dos objetivos en el pedido | E0.10b. No un L0 gordo. |
