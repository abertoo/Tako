Leé este archivo al armar un paquete, al cerrar una etapa, o cuando el hilo pesa.

# Memorias y ahorro

La calidad está en el criterio y en la pieza. No está en repetir contexto.

## Cuatro memorias

| Memoria | Guarda | Vida | Quién escribe |
|---|---|---|---|
| Chat | La charla | Hasta que Control comprime | L1, y se tira |
| L0 | La verdad de esta tarea | Hasta que se archiva | Solo `tako` |
| Proyecto | Hechos durables | Cruza sesiones | `delivery/proyecto.md`. Hechos, no planes |
| Skill | Cómo trabaja el oficio | Cruza tareas | Postmortem, `tako aprender` |

Prohibido, porque ensucia y gasta:

- pegar el chat en el L0;
- pegar el L0 entero en `proyecto.md`;
- subir un error único de un AC a la skill;
- dejar que un L2 recuerde otra tarea.

Si `proyecto.md` y el L0 se contradicen en un hecho de esta tarea, gana el L0. `proyecto.md` no se entera de un AC suelto.

## Presupuesto

| Pieza | Tope | Si se pasa |
|---|---|---|
| Cuerpo del L0 | 1 o 2 pantallas | El detalle va al artefacto. En el L0 queda el puntero |
| Paquete | Lo que entra en el contexto del oficio. Lo controla el CLI | Las DEC y los SUP van solos a un anexo. Si no entra, el CLI frena y dice qué pesa. No recortes AC para entrar |
| Output del L2 | El contrato de su ficha | `tako validar`. Lo que sobra no entra al chat |
| Esta skill | Flaca | El resto está en `references/`. No lo cargues “por contexto” |

Al cerrar cada etapa: L0 actualizado → artefacto → bitácora ≤ 15 → `tako checkpoint --motivo etapa` → el subagente no se reusa.

Ese checkpoint va en el borde, cuando el nacimiento de la etapa ya cerró. No compactes a mitad de un nacimiento vivo. Si el hilo llega al corte, es R-HANDSHAKE (`rutinas.md`), la única regla de contexto; con un L2 vivo, el nacimiento queda interrumpido y la pieza no está hecha. No abras la etapa siguiente ni el slice siguiente en ese estado.

El paquete de un RENACER sale de `nacimiento.paquete`. No le pegues el razonamiento del chat que murió. Un NO ENTRA lleva el REPLANTEO MINIMO y el path del informe, no la prosa del intento.

## Qué no se recorta

AC, DEC lockeadas, F1 F2 F3, el contrato del rol, el checkpoint de retome. Eso es la calidad. Se recorta el relato.

## Paquete

Lo arma `tako nacer`. Control no lo redacta en el chat. Cabe:

```text
PAQUETE
id / estado / ciclo / turno / operacion / tamano / gate
OBJETIVO
LIMITES
AC                id + una línea
DEC LOCKEADAS     id + una línea
QUE PASO          5 a 10 líneas + punteros
QUE TENES QUE HACER AHORA
LEE               paths de este turno
NO LEAS           chat, skills que LEE no liste, olas que no tocan
DEVUELVE          el contrato de la ficha
```

La bitácora que viaja son las últimas 5 líneas, no las 15. MEMORIA, si hay hit, son ≤ 3 líneas. SUP visibles. Si existe `delivery/oficio/<rol>/reglas.md`, el paquete lo apunta.

## Ahorro de tokens

- El L2 recibe el paquete, no el chat y no el expediente entero.
- Artefactos por path. Se lee el de esta ola, no las anteriores, salvo que `--lee` lo pida.
- Quórum solo con disparo. Una vez por etapa.
- Ledger caliente: 20 filas en el L0. El resto está en `ledger/<id>.ledger.jsonl` y no se carga. Para ver el número: `tako tokens`.
- Heartbeat: lo corre el hook en `Stop`. No reescribas `sesion.md`. Si necesitás marcar que seguís vivo en un turno largo, `tako heartbeat`.
- No re-nazcas un rol si el artefacto de esa etapa ya pasa `tako validar`.
- En el corte de contexto: R-HANDSHAKE (traspaso y checkpoint `contexto`). Lo anterior son avisos. No abras etapa ni el slice siguiente.
- No cargues un reference que el paso no nombra. No pegues el esquema del L0 ni un reference entero en el paquete.
- No armes un informe de cuánto consume cada componente. Si el hilo pesa, checkpoint de borde, o pará en el tope.

## Ahorro de archivos

- Una verdad por cosa: L0 json, artefacto de la etapa, `sesion.json`. `sesion.md` es vista.
- R-PARTIR no copia el pedido largo a cada hijo. Cada L0 se queda con su objetivo.
- Locks y tablero son índices. No son copias de las piezas.
- Expediente `hecha`: no se reescribe. Retrabajo = hijo (`tako new --origen retrabajo --padre ID`).

## Memoria vectorial

Índice, no estado. Sirve para traer un precedente sin cargar expedientes viejos. Si el índice y el L0 discrepan, gana el L0.

Entra: objetivo, AC, DEC lockeada, límite, lección de oficio, contrato corto.
No entra: chat, bitácora, ledger, locks, pedido crudo, CBU, claves, números de 6 o más dígitos.

```text
tako memoria query "texto" -k 3
```

Devuelve como máximo 3 líneas: `id · tipo · texto`. Eso es lo único que puede ir al paquete, en el campo MEMORIA. El rol no recibe el sqlite ni el vector.

Consultá cuando un precedente cambiaría una decisión (un AC parecido, una DEC ya lockeada en otra tarea). No consultes en cada turno.

Reindexar: lo hace `tako checkpoint --motivo etapa`. No hace falta `tako memoria index` en cada bitácora. Si acabás de lockear una DEC y todavía no cerrás la etapa, podés:

```text
tako memoria index
```

`tako abandonar` purga los chunks de ese id. `hecha` deja objetivo, AC, DEC y lección. No deja el plan ni el diff.

Si el hit no alcanza, citá el path del artefacto. No pegues el expediente viejo.
