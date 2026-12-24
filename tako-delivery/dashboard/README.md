# Dashboard de tokens

Muestra cuántos tokens usó Tako en este repo, en qué y con qué resultado. Es un programa aparte: lee el ledger local, escribe un HTML y termina. No usa la red, no invoca modelos y no modifica el ledger.

## Generarlo

Hace falta Python 3.10 o posterior. Desde la raíz del repo:

```
python delivery/dashboard/tako_dashboard.py --abrir
```

También sirven `delivery\dashboard\dashboard.cmd --abrir` en Windows y `sh delivery/dashboard/dashboard.sh --abrir` en Linux. Sin `--abrir` solo escribe el archivo, por ejemplo en CI. El HTML queda en `delivery/dashboard/salida/tokens.html`. Es una foto: para ver datos nuevos, volvé a generarlo.

## Exportar datos

| Opción | Qué hace |
|---|---|
| `--csv`, `--json` | Exporta una fila por observación en vez de generar el HTML. |
| `--desde`, `--hasta` | Intervalo que incluye `desde` y no incluye `hasta`. Aceptan `2031-03-01` o `2031-03-01T15:30`. |
| `--expediente`, `--tarea`, `--actividad`, `--modelo`, `--agente`, `--sesion`, `--resultado`, `--fuente` | Filtra la exportación. `sin-atribuir` elige lo que no tiene ese dato. |
| `--zona utc` | Interpreta fechas y días en UTC. Por defecto, en la hora local. |
| `--salida RUTA` | Cambia el archivo de salida. `--salida -` imprime los datos. |

Los botones de la página exportan lo filtrado en otro formato: grupos de 15 minutos por combinación de datos, con los mismos totales.

## Leer los números

- **Total** = entrada no cacheada + lectura de caché + creación de caché + salida + sin desglose. El razonamiento ya está dentro de la salida: se muestra y no se suma.
- **Sin desglose** es la parte de un total que la fuente informó sin decir a qué categoría corresponde.
- **Sin dato** significa que la fuente no informó el consumo. No es cero.
- **Tokens por éxito** divide todo lo gastado en unidades con resultado conocido, fallos y reintentos incluidos, por las que terminaron con éxito. Una unidad es un expediente, una tarea y un agente; si falta alguno de esos datos, es una ejecución.
- **Reintento** es toda ejecución de una unidad posterior a la primera.

La tabla de detalle trae las 5.000 observaciones más recientes. Los totales, los gráficos y las exportaciones usan todas.

## Personalizarlo

Podés editar cualquier archivo de esta carpeta, por ejemplo `recursos/estilo.css`. Si una versión nueva de Tako cambia un archivo que editaste, no lo pisa: deja la suya al lado con la extensión `.tako-nuevo`. Para adoptarla, reemplazá tu archivo por ese.
