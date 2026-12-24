Leé este archivo al clasificar la operación, al armar el `--hacer` de Ejecutar (y el del Planificador si nace), y al cerrar `hecha` si hay cola.

# Operaciones

Quién corre y qué etapa existe lo dice `mascara-y-tamano.md`. Si la máscara impresa no coincide con este recorrido, gana la máscara. No hay etapa nueva ni rol nuevo.

El primer movimiento entra en el `--hacer` del Constructor (E4.4). Si hay Planificador, el mismo movimiento entra en su `--hacer` (E3.2): la T le deja lugar. No inventa una etapa.

G2 no se saltea en ninguna operación. `salteado` no es `aprobado`.

## Recorrido

### definir-solo

E0 → E1 → G0 → `hecha`. Se apagan Diseñar, Planificar, Ejecutar y Enviar. Verificar solo en E1.9. No hay primer movimiento: no nace Constructor.

### fix-defect

Trivial o chica: Discutir corto (Control escribe el AC; G0 `salteado` si no adivinaste), sin Diseñar, una T y G1 `salteado`, Ejecutar, Verificar, Enviar. No nacen Definidor, Diseñador ni Planificador.

Estándar o grande: Discutir solo con `--cambia-ac`. Sin Diseñar. Planificar nace. Después Ejecutar, Verificar, Enviar. Guardián solo con `--trigger`.

Primer movimiento: un test de regresión nuevo que falle con este defecto. Después el arreglo, hasta que ese test pase. El defecto ya está nombrado. No abras una investigación al lado.

### change-feature

Antes del Definidor, en `add-feature` y en `change-feature`, con máscara archivista en `si`, credenciales JIRA_* y `jira.proyecto`: Archivista (E1.3a).

Con Feature ya asignado, el archivista va primero y al cerrar nace el Definidor. `tako feature confirmar` no reemplaza esa key.

Sin key en `jira.feature` y con Jira respondiendo, Control muestra FEATURE PROPUESTO y corre `tako feature confirmar PM-9` o `tako feature confirmar nuevo` antes de `tako nacer --rol definidor`. Confirmar la key deja `jira.feature` en esa key. Confirmar `nuevo` lo deja sin key de Feature existente y entonces el Definidor nace. El expediente no queda `bloqueada`.

Sin credenciales, sin `jira.proyecto`, con la máscara en `no`, o si Jira no responde al nacer: se salta, el expediente no queda `bloqueada` y el Definidor nace sin esta propuesta.

Chica: Definidor. Diseñar solo con `--ui-datos`. Planificar solo con `--dependencias`. Ejecutar, Verificar, Enviar.

Estándar o grande: Definidor, Diseñar si `--ui-datos`, Planificar, Ejecutar, Verificar, Enviar.

Primer movimiento: actualizá los tests que ya existen al criterio nuevo. Después la implementación, hasta que pasen. El comportamiento viejo era el pedido anterior. No lo trates como defecto.

### add-feature

Mismo recorrido que `change-feature`, incluida la propuesta de Feature: sin key y con Jira respondiendo, `tako feature confirmar PM-9` o `tako feature confirmar nuevo` antes del Definidor; con Feature ya asignado, el archivista cierra y el Definidor nace. Es una capacidad que no estaba. No es un producto de punta a punta.

Primer movimiento: tests nuevos que fallen contra el comportamiento que no existe. Después la implementación. No abras un esqueleto de proyecto.

### refine-code

Chica: sin Discutir, sin Diseñar, sin Planificar. Ejecutar, Verificar, Enviar.

Estándar o grande: sin Discutir y sin Diseñar. Planificar, Ejecutar, Verificar, Enviar.

Guardián no corre. Si la reestructura mueve auth, pagos, PII, dinero, secretos o permisos, no es refine: reclasificá a `change-feature` y volvé a correr `tako mascara` con `--trigger` y los flags que ya correspondían. No edites la máscara a mano.

Primer movimiento: confirmá que los tests de este comportamiento existen y están verdes antes de tocar. Si la cobertura es flaca, primero tests que caractericen el comportamiento actual. Después reestructurá en pasos chicos. El diff no cambia lo observable. El código muerto sale en esta T. No nace otro rol para barrerlo.

### build-mvp

Definidor siempre. Diseñar es corto, salvo `--ui-datos` (ahí el Diseñador nace). Planificar es corto, salvo `--dependencias`. Ejecutar, Verificar, Enviar. Guardián solo con `--trigger`.

Un MVP que el usuario pidió así no se baja a `add-feature` para ahorrar ceremonia. “Gana la más chica” evita inflar un bug a MVP. No al revés.

Tamaño: pantalla, estados o datos que no están lockeados → `estandar`. Hay más de un oficio de verdad. Sin UI y sin dato nuevo, una sola pieza → puede ser `chica`. `grande` no se usa porque el pedido se llama MVP. `grande` es romper contratos lockeados, o pedir más de un gate además del cierre. Si dudás, el menor, sin salir de estas dos.

Mail, documento, teléfono o dato de persona es PII → `--trigger`. Contraseña, sesión o permiso es auth → `--trigger`. `--cambia-ac` no corresponde. `--dependencias` solo si hay piezas que se esperan de verdad.

Primer movimiento: el camino de punta a punta de este slice, delgado. El esqueleto mínimo para que ese camino exista es la primera T de Ejecutar, no una etapa. El slice siguiente es otro expediente.

Con claves ya guardadas en `jira.features`, enviar un Expediente `add-feature` o `build-mvp` sin `jira.feature` no crea un Epic con el título de ese Expediente. El padre sigue vacío. No elijas de qué flujo cuelga: si la persona no lo pone, queda vacío.

## Primera corrida

Repo que ya tiene código, en el `tako init` de E0.7. El procedimiento es R-MAPA (`mapa.md`). No es una operación y no corre al reconstruir el mapa.

Tras `tako mapa construir`, si el mapa tiene archivos y `jira.features` no tiene nombres: escribí la lista `flujos`, cada ítem `{nombre, descripcion}`. El nombre es el que leés en el mapa; la persona no tipea otro. Ninguno: lista vacía.

```text
tako mapa flujos
tako mapa flujos Gasto "anota un gasto" Login entra
```

`tako features proponer`. Lista vacía: se la mostrás, la propuesta termina y no hay Epic. No confirmes.

Hay flujos: una pregunta, como máximo 3, plantilla FALTAN DATOS o una línea. No una por flujo.

```text
PREGUNTO
1. ¿Confirmás estos flujos? Gasto · anota un gasto. Login · entra. Recomendado: los que propusiste. Si no contestás: ninguno, y no hay Epic.
```

```text
tako features confirmar --flujo Gasto --flujo Login
```

Confirmar no llama a Jira. Sin ninguno confirmado, no hay Epic. Si `jira.features` ya tiene nombres, no se propone.

Reconstruir el mapa (`tako mapa construir` en el checkpoint de etapa o después) no toca `jira.features`, no encola y no vuelve a proponer.

## Proyecto nuevo

Un pedido con dos o más resultados que se pueden fallar por separado se parte (E0.10b, R-PARTIR). Cada slice es un camino que el usuario observa de una vez. No es una capa (“primero la base”, “después la pantalla”).

Orden: el que el usuario dijo. No preguntes cuál va primero. Si no lo dijo, el slice que es un solo camino observable y desbloquea a los otros. Si dos empatan, el nombrado primero. Anotá SUP solo si es reversible y no es un corte de producto (qué flujo sale). Si el orden es un corte de producto, una pregunta y `BLOQUEO`. No lo adivines.

`tako partir` deja el primero activo y el resto en `tablero.cola`, estado `nueva`. En el turno del corte no se ejecuta el segundo. No copies el pedido largo a cada hijo. El hijo en cola no se clasifica ahora.

Sobre el activo: operación, tamaño, máscara, y seguís E0.14. Un hijo de un MVP explícito queda `operacion=build-mvp`.

Entre un gate resuelto y el próximo no hay parada. No preguntes “¿avanzamos?”.

Cuando este L0 tiene G2 aprobado, antes de congelar:

1. `tako tablero`. Si hay un hermano del mismo padre en cola, la bitácora de E6.5 nombra ese id en `--siguiente`. Si el CLI no lista ids, el hermano es el `estado=nueva` más viejo con el mismo padre, en `delivery/expedientes/`.
2. `tako checkpoint --motivo etapa`.
3. `tako set estado=pendiente_despliegue`. Cuando el usuario confirma que probó, `tako hecha --probado` (E6.8). Después es solo lectura.
4. Plantilla ENTREGA. PENDIENTE nombra la cola que sigue, o queda vacío si no hay.
5. Si hay siguiente y el usuario no dijo parar ni abandonar: `tako activo ID`. No hagas `tako new`. No pongas `origen=continuacion`. El hijo está `nueva`: seguí en E0.9, no en E0.8.
6. Si entre la ENTREGA y el paso 5 el hilo está al 85%, pará. CHECKPOINT HECHO. La bitácora ya nombra el id. Al volver, R-RETORMAR: no reabras la `hecha`.

Los slices van de a uno. No abras el siguiente en Ejecutar mientras este sigue en Ejecutar. Paralelo solo si los locks no chocan, el siguiente ya tiene archivos declarados y no pisa un write. Por defecto, no.

Pará el loop, y decilo en PENDIENTE (`cola N`), si: la cola está vacía; el usuario dijo parar o abandonar; el siguiente está `bloqueada` esperando un hecho del usuario; otro expediente vivo tiene el write. No inventes un estado de proyecto.

Si `tako restart` cae sobre un id `hecha` y no habla de la cola, igual leé `tako tablero` y activá el primero. No abras otro `tako new`.

## Huecos

El primer peldaño que cierra gana. Decidí, asumí con SUP, o devolvé `BLOQUEO` con el hueco nombrado. No dejes el paso en blanco.

| Hueco | Salida |
|---|---|
| No cierro la operación | La de menos alcance que el pedido no contradice. SUP. Un MVP explícito no se baja. |
| No cierro el tamaño | El menor, con la regla de `build-mvp` de arriba. |
| Dos objetivos | `tako partir`. No subas a `grande`. |
| Orden de slices, y no es corte de producto | El que desbloquea. Empate: el nombrado primero. SUP. |
| Orden es qué flujo sale | Una pregunta. `tako bloquear`. |
| Falta un hecho o un gusto | Escalera de `autonomia-quorum.md`. Si no cierra: `BLOQUEO` con el hueco nombrado. |
| Regla de negocio leída del código | SUP, o pregunta si no se revierte barato. No es DEC. |
| Un AC no se puede observar | No se borra. `BLOQUEO`, o Discutir con G0 `pendiente`, dicho en voz alta. |
| Replanteo de un NO ENTRA vacío | No vuelvas a Ejecutar. `tako bloquear --pregunta "el NO ENTRA no nombra el hueco" --recomendado "…"`. |
| Paquete del nacimiento cortado no está | Reconstruí `--hacer` desde la T, el AC y `paso_actual`. `tako add sup "consigna reconstruida del L0 tras el corte"`. |
| Cola sin ids en el restart | `tako tablero` y `delivery/expedientes/`. Hijo del mismo padre, `nueva`, el más viejo. `tako activo`. |
| 85% antes del slice siguiente | CHECKPOINT HECHO. No abras el siguiente. |
| `tako nacer` niega | Obedecé el mensaje. No hagas la pieza. |

Corte a mitad de un nacimiento: R-RETORMAR (RENACER). NO ENTRA con replanteo: E5.4, nacimiento nuevo, misma T. No son el mismo caso.
