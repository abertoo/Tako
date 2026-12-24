Leé este archivo en el cierre, en el TECHO, o cuando el mismo oficio falló dos veces.

# Aprendizaje

Al `hecha`, al TECHO, o cuando un oficio erró. También lo dispara `/DEV-SELFLEARN`.

Un error único muere en el L0. Tres iguales son una regla. Sin eval no hubo aprendizaje. Se actualiza, no se apila.

No hay un segundo almacén ni un observador de la sesión. La skill del oficio cambia solo con `tako aprender`. No lo llames en cada `hecha` para dejar constancia.

Una corrección del usuario sobre un SUP queda en el L0 (`tako add sup`, o una DEC si el usuario la cerró). Entra a la skill solo si es del oficio y ya se repitió.

Una frase que racionaliza el cierre (“entra más o menos”, “el test queda para después”, “ya estaba”) no es un cierre ni un aprendizaje. Se mide en E6.4.

## ¿Tarea u oficio?

| Es | Hacé |
|---|---|
| De esta tarea (un AC, un supuesto, un archivo) | Queda en el L0. No llames `tako aprender`. |
| Del oficio (el mismo hueco de formato, el mismo tipo de NO ENTRA, un paquete que no orientó) | TUNE o GROW en ese rol |

TUNE: la regla estaba y está mal. Se reemplaza. No se suma otra al lado.
GROW: la regla no estaba.

Cambiar la máscara, el roster o un no negociable no es aprendizaje. Se pregunta. No se aplica.

## Cuándo en el cierre (E6.6)

Solo si pasó alguno:

- un rol falló el formato dos veces;
- un NO ENTRA por el mismo tipo de hueco;
- un desvío de alcance;
- el paquete no orientó y el rol no sabía qué había pasado.

Si no pasó, E6.6 no existe en este expediente.

## Comando

Proponer no activa. Una regla rige recién cuando el CLI corrió una prueba con y sin ella.

```text
tako aprender --rol constructor --tipo GROW --regla "un desvio que cambia lo que el usuario observa es BLOQUEO" --eval "desvio de comportamiento | BLOQUEO | una nota" --motivo "dos NO ENTRA iguales"
tako aprender evaluar C-0001 --rol constructor --caso "desvio=COMANDO"
tako aprender promover C-0001 --rol constructor
```

- TUNE agrega `--reemplaza R-NNNN`: la regla vieja se reemplaza, no se apila.
- Un caso es un comando que sale con 0 si el oficio hizo lo correcto. Recibe las reglas en el archivo que nombra `TAKO_REGLAS`.
- Para probar al oficio de verdad: `--caso "nombre=agente: CONSIGNA => COMANDO"`. El CLI le hace la consigna al modelo con cada versión de las reglas y el comando controla la respuesta, que está en el archivo que nombra `TAKO_RESPUESTA`. Gasta tokens: hasta el 10 % de lo que costó entregar en el repo.
- Se promueve si algún caso mejora y ninguno se rompe. Los casos de lo ya aprendido se corren siempre.
- Después de promover, cada tantas entregas: `tako aprender monitorear --rol constructor`. Vuelve a correr los casos y compara cuántas tareas entran de primera. `regresion` → `--revertir` la saca. `sospecha` → puede ser otra cosa: mirá los NO ENTRA antes de decidir.
- Si empeora: `tako aprender revertir R-NNNN --rol constructor --motivo "…"`. `tako aprender estado --rol constructor` muestra todo.

Lo que aprende un repo es solo de ese repo. No lo copies a otro.

## Eval

Tiene que poder fallar si el error vuelve. Sirve un comando que hoy falla y con la regla pasa. No sirve “estar más atento”, ni un caso que pasa igual sin la regla: el CLI no la promueve.

Una regla no puede tocar gates, permisos, criterios, decisiones lockeadas, evidencia, pruebas ni su propio eval. El CLI la rechaza.

## ¿Otro modelo?

El modelo de cada oficio lo asigna la persona. `tako modelos recomendar` compara lo usado en este repo y, si no alcanza, se abstiene: con pocas tareas es lo normal. No propongas un cambio por una corrida que salió bien. Si la persona quiere que Tako pruebe otro modelo en las tareas sin riesgo, `tako modelos delegar MODELO` lo corre ella; el CLI avisa cuántas tareas hacen falta.

## ¿Regla o perfil?

Una regla corrige un error repetido del oficio. Un perfil especializa un oficio para una parte del repo (dinero, migraciones, interfaz) y se elige al nacer:

```text
tako perfiles crear dinero-py --rol constructor --archivo notas/dinero.md --motivo "dos NO ENTRA por redondeo"
tako nacer --rol constructor --perfil dinero-py --paso E4.4 --tarea T-01 --hacer "…"
```

Hereda los permisos y el contrato de su rol. `actualizar` publica una versión nueva y quien ya está trabajando conserva la suya; `volver` recupera una anterior; `retirar --revocar` frena también a los que están corriendo.

## `/DEV-SELFLEARN`

1. Leé la nota del usuario. Si no hay nota, leé el último NO ENTRA o el TECHO (`tako get` del artefacto de verificación, o la bitácora).
2. ¿Tarea u oficio? Tarea → anotala en el L0 (`tako add sup` o `tako add dec`) y pará.
3. Oficio → TUNE o GROW, como arriba.
4. Evaluala y, si mejora, promovela. Confirmá en una línea: `verificador · R-0003 activa · mejora 1, rompe 0`, o que se descartó y por qué.
5. Si la nota pide cambiar máscara, roster o no negociable → preguntá. No apliques. No uses `tako aprender` para eso.

## Qué no entra a la skill

- El AC de esta tarea.
- Un gusto del usuario.
- Un número del ledger.
- Una DEC de producto. Eso queda lockeado en el L0, y si es durable, en `proyecto.md` el día que el usuario lo diga. No en `reglas.md` del Constructor.
