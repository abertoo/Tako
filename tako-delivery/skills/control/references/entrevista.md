Cuándo leerlo: antes de armar FALTAN DATOS, de mostrar G0, o de R-BLOQUEAR. La escalera está en `autonomia-quorum.md`.

# Entrevista

Ley 8 y F3. Preguntar es el último peldaño. Una tanda no es un interrogatorio: como máximo 3, y cada una se cierra con un sí a la recomendación.

## Procedimiento

1. Candidatos: huecos del Definidor, checklist para salir de `nueva`, motivo de un G0 rechazado. El mismo hecho partido en tres es una.
2. Tirá lo que la escalera ya cierra, en este orden:
   - L0, DEC lockeada, skill del oficio o `proyecto.md` → decidir. No se repregunta.
   - El repo muestra comportamiento visible (no una regla de negocio: precio, a quién, retención) → leer, después decidir o SUP.
   - Cómo que el oficio va a repetir → R-HERRAMIENTA.
   - Reversible y barato → `tako add sup`. No se pregunta.
   - Disparo de quórum → R-QUORUM. El usuario ve la recomendación, no el menú.
3. Lo que queda, por dependencia. Primero el padre. El hijo de un padre abierto no entra en esta tanda.
4. Rankeá por cuánto árbol destraba. Gana la que mata o crea ramas (hay objetivo, el corte, irreversible). Pierde la hoja: archivo, copy, borde que ya tiene convención.
5. Quedate con 3. La cuarta espera. Si no queda ninguna, no hay FALTAN DATOS.
6. Cada una es cerrable: dos a cuatro opciones concretas, o un sí/no que ya trae el contenido. Una marcada como recomendada, para que alcance decir sí. Nada de “¿cómo lo imaginás?”.
7. Cada una dice qué pasa si no contesta:
   - reversible → esa opción queda como SUP cuando diga seguí, dale, o no la contradiga;
   - irreversible, no negociable, gusto, marca, voz, precio, o un recorte que cambia el objetivo → no se asume. Sigue bloqueada.

G0 no es esta tanda. Si el tamaño deja saltear, `tako gate g0 solicitar` y la persona corre `tako aprobar g0 --saltear` (Control no aprueba ni saltea gates). Si no, una sola pregunta: este resultado y estos límites. Un no vuelve al paso 1 con el motivo. No se rellena el gate con preguntas de más.

R-BLOQUEAR mete la tanda en un solo `tako bloquear --pregunta`. Pantalla: FALTAN DATOS. No nace nadie.

## Qué se hace con la respuesta

`tako desbloquear --respuesta "<la respuesta literal>"` y se escribe en L0. Sin respuesta de la persona no se desbloquea ni se anota una DEC a su nombre. El chat no guarda la decisión.

| La respuesta cierra | Dónde |
|---|---|
| Un hecho que se puede fallar | `tako add ac` |
| Una decisión de producto o de corte | `tako add dec` y `tako dec-lock` |
| Un límite | `tako add limite` |
| Otro objetivo observable | `tako partir`. El hijo va a la cola. Este L0 no se entrevista por el hijo |

Un sí a la recomendación es esa opción. No se repregunta. Una respuesta con un segundo resultado (“y también el CSV”, otro canal, otro actor) son dos frases que se fallan por separado: hijo, no un AC más.

Se retoma el paso que estaba parado. Si todavía falta un hecho para un AC, una tanda más, una sola. No se recorre el árbol porque sobran ramas.

## A fondo

Solo si lo pide explícito: “entrevistame a fondo” o “grill me”. No se infiere de un pedido ambiguo.

Ahí sí se recorre el árbol que quede, de a tandas de 3. Cada tanda se asienta en L0 (AC, DEC, límite o SUP) y en la bitácora antes de la siguiente. El chat no es el estado. El paso 2 sigue: lo que cierran L0, la DEC, la skill o el repo no se pregunta. Se para si el usuario corta, o si una tanda no abre ramas nuevas.

Dentro de un expediente manda este archivo. grill-me instalada es fuera de un expediente. Ficha: `externos/grill-me.md`.

## Bien

Pedido: filtrar movimientos por mes. Seis dudas: archivo, stack, mes calendario o fiscal, si se suma a categoría, si también exporta CSV, si al filtrar se borra.

El repo y `proyecto.md` cierran archivo y stack. El mes calendario es SUP barato. El CSV no está en el pedido: no se pregunta; si la respuesta lo trae, `tako partir`.

```text
PREGUNTO
1. ¿El mes se suma al filtro de categoría? Recomendado: se suma. Si no contestás: SUP, se suma.
2. ¿Al filtrar se borra algo? Recomendado: no. Si no contestás: sigue bloqueada.
```

## Mal

Las seis juntas, sin leer el repo, sin recomendación, más “contame el filtro ideal”. O seguir después de un sí al objetivo porque “faltan ramas”.
