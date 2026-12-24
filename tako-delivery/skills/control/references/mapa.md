Leé este archivo en E0, al armar el LEE, en R-PARALELO, en R-CHECKPOINT, en R-RETORMAR y en R-MAPA (primera corrida sobre un repo con código).

# Mapa

Índice del repo en `delivery/mapa/mapa.json`. No es estado. Si el mapa y el disco discrepan, gana el disco. Se reconstruye al cerrar etapa, después de `tako checkpoint --motivo etapa`. No en cada turno. No en el heartbeat.

## Comandos

```text
tako mapa construir
tako mapa flujos NOMBRE DESCRIPCION [NOMBRE DESCRIPCION…]
tako mapa resumen
tako mapa buscar TEXTO
tako mapa vecinos PATH
tako mapa impacto PATH[,PATH]
tako mapa choques T-A T-B
tako mapa lee "texto"
tako mapa diff
```

Sin mapa, la consulta responde:

```text
no hay mapa: corré `tako mapa construir`.
```

Construí y seguí.

## R-MAPA

Solo la primera corrida sobre un repo que ya tiene código: el `tako init` de E0.7. No cada reconstrucción del mapa. No es un algoritmo que extrae el flujo: lo decidís leyendo el mapa. Si no ves ninguno, la lista queda vacía.

Después de `tako mapa construir`, si `stats` tiene archivos y `delivery/config.json` no tiene `jira.features` o no tiene nombres, escribí en `delivery/mapa/mapa.json` la lista `flujos`: cada ítem `{nombre, descripcion}`. El nombre es el que la persona confirma, no otro texto.

```text
tako mapa flujos
tako mapa flujos Gasto "anota un gasto" Login entra
```

Sin argumentos, `tako mapa flujos` deja la lista vacía. Con pares, reemplaza la lista. Un mismo nombre, con las mismas mayúsculas, no se agrega dos veces.

`tako features proponer` lee esa lista. Vacía: la persona la ve vacía, la propuesta termina y no se crea ningún Epic. No confirmes.

Con flujos, mostrá lo que imprimió `tako features proponer`. Una pregunta, como máximo 3, plantilla FALTAN DATOS o una línea. No una por flujo.

```text
PREGUNTO
1. ¿Confirmás estos flujos? Gasto · anota un gasto. Login · entra. Recomendado: los que propusiste. Si no contestás: ninguno, y no hay Epic.
```

```text
tako features confirmar --flujo Gasto --flujo Login
```

Confirmar no llama a Jira y no crea el Epic. Si no confirma ninguno, no corras el confirmar. Si `jira.features` ya tiene nombres, no propongas y no confirmes.

Reconstruir el mapa no toca `jira.features` ni encola un alta, y no vuelve a proponer. `tako mapa construir` conserva la lista `flujos` que ya está. No la reescribas en esa pasada.

## E0

Proyecto existente, antes de clasificar: `resumen`. Si hace falta un símbolo: `buscar`. Con eso alcanza para decir qué hay. No abras archivos para conocer el repo.

## LEE

`tako mapa lee "objetivo"` devuelve paths rankeados. Son candidatos. El LEE del paquete sigue siendo el de este turno: el artefacto de la etapa y los paths que la T toca. No pegues el resumen entero. El tope de 80 líneas es del paquete.

## R-PARALELO

El lock cubre el mismo path (write/write y write/read). `choques T-A T-B` cubre el otro caso: A escribe un archivo que B importa, o al revés, directo. Si hay línea, no van en paralelo: el segundo espera. read/read sigue permitido. Sin mapa no inventes el choque: construí, o dejá la ola en serie.

`choques` no reemplaza la lista de `files_write` / `files_read`. Si el plan no las tiene, esta T no nace en paralelo.

La línea dice `A escribe path; B lo importa desde path`. A es la primera T, B la segunda.

## R-CHECKPOINT

`tako mapa diff` antes de cerrar el checkpoint de etapa: nuevos, cambiados, borrados desde el último mapa. Eso entra a la bitácora como puntero (una línea), no como lista larga. Después, `construir`, así el mapa que ve el retome es el de la etapa cerrada. Esa reconstrucción no propone flujos, no toca `jira.features` y no encola. La lista `flujos` queda la que ya estaba.

## R-RETORMAR

No releas el repo. `resumen` + `diff` + el L0. Si el nacimiento está vivo, re-nacé la misma T: el diff dice qué archivos se movieron, no declara la pieza hecha.

## Verificador

`tako mapa impacto PATH` es el radio (quién importa, transitivo, profundidad 2). Sirve para F1: qué más puede haberse roto. No es un AC.

## Regla

El mapa no se cita como evidencia de comportamiento. Un símbolo en el mapa no prueba que el AC pasa. El repo gana.
