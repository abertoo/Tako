Leé este archivo para declarar o usar el Experience Lab: lo necesitan Control (E5.8), el Definidor (población e invariantes), el Planificador (escenarios) y el Guardián (aislamiento).

# Experience Lab

Agentes que no ven el código usan el sistema como lo haría una persona, en una copia del proyecto con datos conocidos. Lo que encuentran se repite por código en un mundo limpio: solo eso cuenta. No reemplaza a nadie: la aceptación sigue siendo de la persona, en G2.

## Los cuatro contratos

Viven en `delivery/lab/`, que tiene su propio repo Git privado. El producto no lo versiona.

### 1. Mundo · `mundos/<id>.json`

```json
{"id": "casa", "revision": 1, "adaptador": "web",
 "preparar": ["npm ci"], "semilla": ["python semilla.py"],
 "arranque": "python app.py {puerto}", "salud": "/",
 "consultas": {"gastos": {"sqlite": "gastos.db", "sql": "select id, que, centavos from gastos"}},
 "cuentas": [{"rol": "admin", "usuario": "ana", "secreto_env": "CLAVE_ADMIN_PRUEBA"}],
 "aislamiento": {"prohibido": ["borrar cuenta"]}}
```

- `adaptador`: `web`, `api`, `cli` o `batch`. Los dos primeros llevan `arranque` con `{puerto}`; los otros, `comando`.
- `revision` sube con cada cambio: dos campañas solo se comparan en el mismo mundo.
- Nunca una clave: `secreto_env` nombra la variable. Un valor de mentira en `entorno` empieza con `falso-`.
- Si el sistema llama a un modelo de lenguaje o a un servicio, en el mundo va un reemplazo con respuestas fijas. Sin eso nada se puede repetir.
- Comprobalo: `tako lab mundo casa` lo levanta, muestra las consultas y lo baja.

### 2. Oráculo · `consultas` del mundo

Es cómo se ve el estado real: un `SELECT`, un archivo o un comando que solo lee. Sin consultas no se ve un defecto que la pantalla oculta.

### 3. Población · `poblacion.json`

```json
{"perfiles": [{"id": "P-01", "revision": 1, "nombre": "Quien lleva las cuentas",
  "procedencia": {"nivel": "supuesto", "fuente": "E1"},
  "conocimiento": "usa home banking", "comportamiento": "escribe los importes como en el ticket (12,50)"}]}
```

`procedencia.nivel`: `observado` (se vio), `declarado` (lo dijo la persona) o `supuesto`. Describí lo que hace y sabe, no su edad ni su género: el CLI lo rechaza si no hay una fuente.

### 4. Escenarios · `escenarios/<EXP>.json`

```json
{"escenarios": [{"id": "ES-01", "clase": "obligatorio", "fuente": "AC-01", "mundo": "casa", "perfil": "P-01",
  "objetivo": "Hoy pagaste un café de 12 pesos con 50. Anotalo y fijate cuánto llevás gastado.",
  "oraculo": [{"tipo": "consulta", "consulta": "cafe", "igual": "1250"}]}]}
```

- `objetivo` va en palabras de quien usa el sistema. No nombra botones ni pantallas.
- `obligatorio` sale de algo acordado (`fuente`: AC, F1 a F3, INV-NN, WCAG-…). Un `derivado` puede no tener fuente: si falla, es una pregunta de producto.
- `oraculo` dice cómo TIENE QUE quedar el sistema. Tipos: `consulta` (igual, contiene, no_contiene), `texto`, `consola`, `axe`.

## Qué prueba cada nivel

| Nivel | Qué hay | Qué habilita |
|---|---|---|
| N0, N1 | Opinión, observación | Queda en el pasaporte |
| N2 | Un tramo de la traza | Candidato |
| N3 | El código lo comprobó una vez | Se repite |
| N4 | Se repite en 2 de 3 mundos limpios | Si viola algo acordado, vuelve a construir. Si no, pregunta de producto |
| N5 | Prueba permanente, escrita por uno y aceptada por otro | Corre siempre, sin modelos |

Una fricción sin nada acordado que viole no pasa de N2, aunque se repita: otra persona quizá lo habría logrado.

## Límites

La red se corta en el navegador y por proxy; un programa que ignore el proxy puede salir. El Guardián mira el primer mundo de cada repo: que no haya datos reales, que la semilla sea sintética y que los servicios externos estén reemplazados. Un agente lee todo y no se cansa: lo que le cuesta a una persona puede no aparecer.
