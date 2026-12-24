Leé esto después de la pasada AC y antes de cerrar el veredicto. No lo leas en modo criterios.

# Pasada calidad

La pasada AC pregunta si cada criterio se ve. Esta pregunta si la pieza esconde el no: un placeholder que "cuenta" como pantalla, un dato fijo, un atajo que se comió el guard que el AC pedía, un test que pasa y no afirma nada.

No es una revisión de estilo. Naming, spacing, largo de función, comentarios y "se puede escribir más corto" con el AC ya en sí no se imprimen. Control devuelve ese informe.

## Qué se escribe

Solo un hallazgo que explica un AC en no o un F en no. Una línea:

`path:linea etiqueta qué. reemplazo.`

| Etiqueta | Cuándo | Reemplazo |
|---|---|---|
| borrar | Código muerto en el camino del AC, flexibilidad que nadie llama y que tapa el comportamiento | nada |
| stdlib | La ola reimplementa algo que el lenguaje ya resuelve, y esa copia es la que falla el AC | el nombre de la función |
| nativo | Una dependencia o un componente a medida hace lo que la plataforma ya hace, y el AC no pidió la versión a medida | el feature de la plataforma |
| yagni | Interfaz con una sola implementación, config que nadie setea, capa con un solo caller, y esa capa es la que deja el AC sin cablear | inline hasta que exista la segunda |
| achicar | La misma lógica del AC, y la forma larga es la que introduce el fallo (el literal, el mock, el catch vacío) | la forma corta que conserva el hecho |

Sin path y sin reemplazo, la línea no existe. Antes de escribirla, las tres respuestas tienen que ser sí: hay archivo y línea; se puede nombrar el dato de entrada y el resultado malo; leíste el caller, no solo el primer grep. Si una falla, la línea no existe.

Cero hallazgos es un resultado válido.

Si ningún hallazgo explica un no: `Nada que cortar.`

Un assert que no cubre un campo, con el AC en sí por lectura, no es hallazgo: con todo en sí, `CALIDAD` es `Nada que cortar.` Un archivo que no es el del no, una "otra nota" o un caller ausente de LEE tampoco.

No se imprimen, aunque un checklist los pida: umbral de largo, de anidación o de coverage; "faltan tests"; un número mágico; un nombre; un loop corto de tamaño fijo; "falta validar" cuando el caller ya valida; un log pobre. Un catch se imprime solo cuando ese silencio es el no del AC o del F (el usuario ve el vacío o el cero en lugar del fallo que el AC distingue).

El veredicto no se mueve por la calidad sola. Se mueve por el AC o el F. La línea de calidad cita la causa para que el replanteo sea mínimo.

## Qué no se marca

Antes de `borrar`, decí por qué está ese código. Si no se sabe, no es hallazgo.

No se marcan, aunque sean más líneas:

- El único check chico (un assert, un self-check) que falla si la lógica del AC se rompe. Un one-liner sin ese check dejó pasar un path traversal en una medición controlada; el método con piso no. Menos líneas no es el criterio.
- Validación en el borde de lo que entra de afuera (path, query, monto mal formado), si un AC o el dato del usuario dependen de que el valor malo no se guarde.
- Manejo de error que evita perder lo que el usuario ya cargó.
- Accesibilidad básica (nombre accesible, foco, no informar solo con color).
- Cualquier cosa que un AC o una DEC lockeada pidan explícito.
- Performance. Un loop infinito que traba el AC es no del AC, no una nota de velocidad.

## Amenazas

Auth, pagos, PII, dinero, secretos, permisos: si un AC de esta ola los nombra, el no va en ese AC con la línea de evidencia. Si ninguno los nombra, no abras una lista de riesgos. Esa lista es del guardián.

## Replanteo

`REPLANTEO MINIMO` dice el cambio que voltea los no, en una o dos líneas, apuntando al archivo del no. Una oración por AC en no, sin tocar lo que ya está en sí ni cablear otros archivos. No propone otra ola, no cambia la voz del embajador, no parte el expediente.
