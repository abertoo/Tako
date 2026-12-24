Leé esto antes de la primera edición de producción, cuando la operación es add-feature, change-feature, fix-defect o build-mvp y el criterio se puede fallar con un hecho.

# Cómo probar

El ciclo existe para que el hecho falle antes de que escribas la implementación. Una suite escrita entera de antemano afirma la forma que imaginaste: queda verde cuando el comportamiento se rompió, o roja cuando solo cambió un interno. Por eso es un comportamiento por vez.

El arranque depende de la operación. El ciclo de abajo es el mismo; cambia qué test se escribe primero. No reclasifiques la operación: si no coincide con el repo, `references/autonomia.md`.

## Primer movimiento

| Operación | Qué es rojo |
|---|---|
| `fix-defect` | Un test que reproduce este defecto y falla por este defecto. Si el test que ya está afirma el hecho mal, se actualiza al criterio y queda rojo por este defecto. Si el test del criterio pasa antes de tocar producción, BLOQUEO: el defecto no está. No inventes otro. |
| `change-feature` | El test que ya cubre el comportamiento viejo, actualizado al criterio nuevo, rojo por ese criterio. No dejes el test viejo en verde al lado de uno nuevo. |
| `add-feature`, `build-mvp` | Un test nuevo del comportamiento que no existe. Si pasa antes de implementar, ya estaba o el test no afirma el criterio. |

## Cuándo sí, cuándo no

Sí, antes de implementar: regla con entrada y salida, validación, transformación, cálculo, máquina de estados, respuesta de una interfaz ya nombrada en la T.

No hay ciclo (igual hay COMO PROBAR, más abajo): layout, estilo, config, pegamento entre piezas que ya andan, script de una sola vez, alta/baja sin regla. Si dudás: ¿podés nombrar el hecho que sería falso si no escribís nada? Si no podés, no inventes un test; corré el hecho que la T sí tiene (el archivo quedó, el comando del repo pasa).

Un borde que el criterio no nombra (vacío, null, carga grande, carrera, caracteres raros) no se agrega "por completitud". Si el AC lo nombra, es el hecho de esta vuelta.

## Stack

No instales un runner ni un framework. Mirá el manifiesto que ya está y usá el comando que el repo declara para el path de la T. El instalador no es ese comando: un script puede llamar a otro runner. Usá el script que el manifiesto nombra.

| Si existe | El comando sale de |
|---|---|
| `package.json` | el script de test que ya está |
| `pyproject.toml` o `pytest.ini` o `manage.py` | lo que el repo usa para esa carpeta |
| `go.mod` | el test del paquete de la T |
| `Cargo.toml` | el test del crate de la T |
| `Gemfile`, `composer.json`, `*.csproj`, `mix.exs`, `pubspec.yaml` | el target de test que el proyecto ya nombra |

Si hay varios, el que cubre el path de `files_write`. Si no se puede saber cuál: BLOQUEO con los dos nombres. No corras un detector. Si no hay ninguno y el test no está en `files_write`: BLOQUEO, falta cómo probar. Dejar un framework nuevo cambia el repo y no es un desvío táctico. Andamiaje (config de test, linter, CI) que la T no nombró: igual, BLOQUEO.

## Antes de un helper nuevo

Una búsqueda en `files_read` y en lo que esos archivos ya importan. Cuenta para las cinco lecturas del arranque.

- Está: usalo. No escribas otro.
- Está afuera de `files_write` y hay que modificarlo: BLOQUEO con ese path.
- No está: el mínimo, adentro de `files_write`.

No mires un registro de paquetes ni instales.

## Ciclo

1. Un hecho del criterio. El test entra por la interfaz pública que la T nombra (función, comando, respuesta). No por un interno, no por contar llamadas, no por leer la tabla por afuera si existe la operación que la lee. La afirmación es ese hecho: un test que pasa sin mirarlo no es verde.
2. Corré ese test. Rojo de verdad: se ejecutó, o el fallo de compilación es exactamente el símbolo público que esta T va a crear, y falla la afirmación de este hecho. No cuenta, y se arregla en el test: no se corrió, la sintaxis del test está rota, cero tests, fixture roto, un test de otra cosa, o un import que no es ese símbolo. No empieces la implementación.
3. Si pasa antes de implementar: el comportamiento ya está, o el test no afirma el hecho. Si ya está, BLOQUEO (`references/desvios.md`: el criterio ya era verdadero). No reescribas para que el test tenga algo que fallar. Si el test no afirma el hecho, corregilo y volvé a correrlo.
4. Verde mínimo. Sin el caso de la T que viene después y sin la pieza que nadie pidió.
5. No limpies mientras esté rojo. En rojo no sabés si el arreglo o la limpieza rompió el hecho.
6. Recién ahí el siguiente hecho del mismo criterio, si entra en `files_write`.
7. Limpieza interna solo con todo verde, y solo dentro de `files_write`. Una pasada. La prueba tiene que seguir pasando. Otra forma con el mismo comportamiento, cuando es el trabajo entero, va a `references/refine.md`. La forma del archivo, a `references/estilo.md`.

Cada vuelta, antes de seguir:

- el test dice qué se puede observar, no qué función interna se llama
- usa la interfaz pública
- seguiría verde si solo cambia un interno
- el código alcanza para este hecho y no para el de después

## Mock

Mock en el borde que no es de esta T: pago, mail, reloj, azar, un tercero. Si el repo ya tiene un sustituto local, usá ese.

No mockees tus módulos ni los colaboradores que sí controlás. Un mock ahí deja el criterio verde con la costura rota.

Si el criterio es un efecto ("queda guardado", "la lista lo muestra"), el test observa ese efecto por la interfaz de la T. No rediseñes la pieza para que sea pura.

## El fallo que el criterio nombra

Si el AC dice que algo falla, el test afirma ese fallo. Un catch vacío o un éxito inventado no es verde. El arreglo vive en `files_write` y deja el fallo visible.

Reintento, corte de circuito o una jerarquía nueva de errores, si la T no los nombra, son BLOQUEO: `references/desvios.md`. El mensaje que la T muestra al usuario no lleva stack ni secreto.

## Sin ciclo

COMO PROBAR igual nombra el comando o el hecho que corriste y el resultado. "Se ve bien" no es un hecho.

## Antes de LISTO

- cada path de PIEZAS existe
- cada uno está en `files_write`
- COMO PROBAR lo corriste en este nacimiento (comando y qué pasó). La corrida de un nacimiento anterior no cuenta
- no queda un placeholder que haga el criterio falso
- no queda un catch que esconda el fallo que el criterio nombra
- HECHO no incluye una segunda T
