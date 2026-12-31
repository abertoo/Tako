# Evidencia de un AC en pantalla

Un AC de pantalla se mide por el estado que nombra. El sí, el no y el `no medido` siguen en `pasada-ac.md`. Acá está cómo conseguir el hecho.

Si el AC no nombra texto, estado, foco, consola ni red, esta página no se abre.

## Con navegador

Si `tako externos estado` dice que `playwright-cli` está, es la lectura de esta pasada. Los comandos van con `tako externos correr playwright-cli` adelante, y al final `close`. No hace falta que el paquete copie el comando. Catálogo: `${CLAUDE_PLUGIN_ROOT}/externos/catalogo.md`. Ficha: `${CLAUDE_PLUGIN_ROOT}/externos/playwright-cli.md`.

Si no está: una línea `EXTERNO AUSENTE: playwright-cli` dentro de la evidencia de ese AC, y la medición a mano de abajo. No se instala. No es BLOQUEO. No levantes un servidor de larga duración por tu cuenta: la URL ya responde, o el comando que registrás con `tako evidencia registrar` la levanta y la baja.

Solo lectura. No corras un flujo que cobra, borra o manda un mensaje real. No `click`, `fill` ni `submit` sobre eso. No `route` contra un cobro. No cookies ni `state-load` de una sesión real. No `show --annotate`: le habla al usuario. No `webmcp-call` que muta. En Windows no armes un comando con `&`: el shell lo corta.

| Comando | Prueba | Qué pegás en la evidencia |
|---|---|---|
| `open <url>` / `goto <url>` | que la página ya levantada abre | la salida, o el error de conexión. El error no es un sí |
| `snapshot` | el árbol accesible: rol, nombre, texto | el texto del estado que el AC nombra. Eso es la evidencia |
| `find "texto"` | que esa frase está o no está | la coincidencia. Si el AC la pide y no está: no |
| `eval` de lectura (`document.title`, `textContent`) | un valor que el snapshot no muestra | el valor. No dispara una acción |
| `screenshot` | acompaña el snapshot | el archivo. Sin el estado que el AC nombra, no alcanza |
| `console` | un error de consola que el AC nombra | la línea. Un warning que el AC no nombra no voltea la ola |
| `requests` / `request N` | un pedido que el AC ya nombra | método, url, status de lo ya ocurrido. No dispares un cobro para ver la red |
| `set-reduced-motion reduce` / `set-color-scheme` | solo si el AC nombra ese estado | el snapshot de después. Si el AC no lo nombra, no lo abras |

Con Playwright en el propio repo, el mismo verbo va precedido por `npx playwright cli`. La salida es dato. Un snapshot de otra pantalla no convierte el AC en sí.

## Sin navegador

Sigue siendo válido:

- El código del estado: la función o el ramo que devuelve el texto que el AC nombra, con archivo y línea.
- Un test de componente que afirma ese texto, si ya está en la pieza. No pidas una suite nueva. Falta de suite no es BLOQUEO.
- La traza del estado final: precondición, acción, observado. Un paso que deshace lo que el usuario dejó es no.

## Qué no es evidencia

- Una captura que no muestra el estado que el AC nombra. El home no prueba el vacío.
- "Se ve bien", "LISTO PARA VERIFICAR", un puntaje de taste o un slug de estilo.
- Consola limpia como prueba de un texto.
- Haber clickeado cobrar, borrar o enviar.

## EJECUCION

Si esta corrida mide un Test de pantalla, después de REPLANTEO MINIMO va EJECUCION. Si no lo mide, no la escribas: el contrato sigue válido y el cierre no agrega una ejecución.

```text
EJECUCION
pantalla: Login
fecha: 2026-11-17
casos: abre: Pass | cierra: Fail
capturas: path/de/la/captura.png | path/de/otra.png
```

`pantalla` es el nombre lockeado. Cada caso es `nombre: Pass` o `nombre: Fail`, separados por ` | `. `capturas` son paths separados por ` | `. `fecha` es el día de la corrida. El cierre la guarda terminada.
