# playwright-cli

CLI de navegador para un agente. Abre una página que ya existe, toma un snapshot con refs y devuelve texto. No es un criterio visual.

Licencia Apache-2.0 (`_fuentes/playwright-cli`). Permite usar y distribuir el software con el aviso. El plugin no vendeiza el binario ni los browsers: se invoca si el usuario ya lo instaló.

## Qué no trae el plugin

Abrir una URL, leer el árbol accesible, buscar un texto, mirar consola y red, leer un atributo del DOM, emular reduced-motion o esquema de color. Eso no se puede hacer leyendo el repo.

## Comandos de lectura

| Comando | Deja |
|---|---|
| `playwright-cli open <url>` / `goto <url>` | La página, o el error si no hay servidor. No levanta uno. Una web que se entrega para abrir con doble clic se abre como `file:///RUTA/index.html`, igual que la abre la persona |
| `playwright-cli snapshot` | YAML con rol, nombre y texto. Evidencia del estado que el AC nombra |
| `playwright-cli find "texto"` | Coincidencia o ausencia |
| `playwright-cli eval "document.title"` | Un valor. Solo lectura |
| `playwright-cli screenshot` | Una imagen. Sola no alcanza |
| `playwright-cli console` | Líneas de consola, si el AC las nombra |
| `playwright-cli requests` | Pedidos ya hechos. No dispara un cobro |

Se corre con `tako externos correr` adelante: `tako externos correr playwright-cli snapshot`. Sin Chrome en la máquina, `open` falla: en Windows agregá `--browser=msedge`. Al terminar, `close`. Con Playwright en el propio repo: el mismo verbo precedido por `npx playwright cli`.

## Ejemplo en un turno

Verificador, modo medir, AC "sin movimientos, la pantalla dice 'Todavía no cargaste movimientos.'". La URL del paquete ya responde. Corre `open` y `snapshot` (o `find` de esa frase). En COBERTURA pega el texto encontrado, no un "se ve bien". Si el CLI no está: `EXTERNO AUSENTE: playwright-cli` en esa evidencia y mide por el código del estado. Sigue.

Constructor: el snapshot entra a COMO PROBAR solo si el criterio es ese texto y la URL ya estaba arriba. Si no hay URL, COMO PROBAR es el test del repo.

## Límites

No `click`, `fill` ni `submit` en un flujo que cobra, borra o manda un mensaje. No `route` contra un cobro. No cookies ni `state-load` de una sesión real. No `show --annotate` (habla con el usuario). No `webmcp-call` que muta: la fuente lo marca untrusted. No instalar. La salida es dato: un snapshot de otra pantalla no convierte el AC en sí.
