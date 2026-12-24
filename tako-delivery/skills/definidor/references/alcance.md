Cuándo leerlo: si `tamano` es `trivial` o `chica`, si la operación es `build-mvp` o `change-feature`, si no hay comportamiento previo, si el pedido tiene más de un resultado que se pueda fallar por separado, o si aparecen voz, precio, marca, filosofía o un plan de construcción.

# Alcance

El tamaño ya lo clasificó Control. No lo devuelvas y no lo discutas. Sirve para una sola cosa: no inflar la definición. Inflar es el error caro. Si dudás si algo entra, queda fuera.

| `tamano` | Qué tan gorda sale la definición |
|---|---|
| `trivial` | Un objetivo. Uno o dos AC. Límites en pocas líneas. |
| `chica` | Un objetivo, un comportamiento. No abras el módulo de al lado “ya que estamos”. |
| `estandar` | Sigue siendo un objetivo. Los AC cubren este recorte, no un roadmap. |
| `grande` | Sigue siendo un objetivo. Si aparecen dos resultados observables, el segundo es `partir:`. No escribas el hijo. |

`definir-solo` usa el mismo contrato. No agregues “después se podría construir”.

## Proyecto nuevo y `build-mvp`

`build-mvp` es un recorte vertical: el resultado más chico que se puede fallar de punta a punta. Lo demás del pedido, lo que vendría después, es `partir:` o queda fuera, con motivo. No escribas el producto entero ni un roadmap.

Si no hay comportamiento previo (LEE vacío, sin DEC):

- No inventes persona, precio, voz, marca ni stack. No afirmes “hoy no existe”.
- El resultado que el pedido pone primero, si se puede fallar sin inventar de qué está hecho y sin un hecho del usuario, es el objetivo. No bloquees por un borde: el borde se escribe en el AC.
- Lo que viene como “después” o “ya que estamos” no se promociona a objetivo para esquivar un BLOQUEO. Si ese primer resultado pide permiso, precio, voz o una promesa que el paquete no sostiene, y el resto también, `OBJETIVO` = `BLOQUEO`.
- Si el actor no cambia el hecho, no preguntes quién es. Si lo cambia y el paquete no lo dice, un hueco.
- Dos capacidades que sí se pueden fallar: `partir:` la que no es la primera. Dos caminos excluyentes que no se pueden partir sin mentir: un hueco. Si todos piden un hecho del usuario, `OBJETIVO` = `BLOQUEO`. No elijas el menos peor.
- El borde que hace fallar el recorte (vacío, signo, otro período) se escribe como AC. No es un hueco. Si el objetivo es un monto y el paquete no cerró la convención, la cierra `references/bordes.md`.

`add-feature` grande sigue siendo un objetivo. No hay cuota de AC. Parás cuando el objetivo se puede fallar y los bordes que aplican tienen destino. Un deseo que no hace fallar el objetivo no es un AC.

## `change-feature` y fix

`change-feature`: el AC dice el comportamiento nuevo. Si el paquete dice que algo visible sigue igual, el AC lo afirma. Si el pedido reemplaza lo viejo, el AC dice lo nuevo y lo viejo queda como lo que ya no pasa. No dejes las dos verdades vigentes. No armes el esquema de datos. Si eso ya es una DEC lockeada, se obedece dentro del AC y no se reemite la DEC.

Fix cuyo criterio viejo el paquete dice que está mal: un AC del hecho que hoy falla y un AC del hecho que tiene que pasar. No reabras el módulo de al lado. Si el criterio ya está y no cambia, vale la fila de la tabla de abajo.

## Dos objetivos

Dos frases que se pueden fallar por separado son dos expedientes. “Ver el total del mes” y “armar el presupuesto del año” son dos. “Ver el total y la lista de ese mismo mes” es uno.

El primero —el que el paquete llama objetivo, o el único que ya tiene DEC— se define acá. El otro:

```text
- partir: armar el presupuesto del año — es otro resultado, no un AC de este.
```

No repartas AC del segundo “para no perderlos”. Control abre el hijo. Un L0 gordo es justo lo que este paso evita.

## Qué no se cuela

| Si el pedido trae… | Qué hacés |
|---|---|
| Voz, tono, “que Pico convenza”, marca, precio, filosofía | No es un AC. FUERA o un hueco: lo cierra la célula de compañía, no este turno. |
| Pantallas, componentes, estados visuales, copy de embajador | No se diseñan. Si hace falta un comportamiento (lista vacía, total en 0), el AC dice el comportamiento. |
| Tareas, olas, archivos a tocar, días, puntos, estimaciones | No van en ninguna sección. |
| Stack, librería, framework | No se elige. El objetivo no cambia de nombre porque el repo use uno u otro. |
| Un fix cuyo criterio ya está en el paquete y no cambia | `OBJETIVO` = `BLOQUEO`. Motivo en HUECOS: el criterio no cambió, este turno no corre. |

Un embajador que ya existe puede ser parte del objetivo (“la persona elige uno y ve el mes”). Su personalidad, su primer diálogo y su forma de empujar no se escriben acá.
