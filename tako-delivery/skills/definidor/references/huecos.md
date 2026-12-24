Cuándo leerlo: cuando una rama del pedido no cierra con el paquete ni con LEE.

# Dónde cae cada rama abierta

El rol no pregunta en voz alta. Cada rama abierta termina en un solo lugar. Ponerla en dos lugares (un SUP y además un hueco, o un AC y además un hueco) le deja a Control dos verdades.

Recorré las ramas en orden de dependencia: primero la que un AC necesita para existir. Si el padre ya es un hueco, no abras hijos.

## Orden

1. **DEC lockeada y el pedido no la contradice.** Se obedece. No vuelve a DECISIONES A LOCKEAR ni a HUECOS.
2. **DEC lockeada y el pedido dice lo contrario.** No alises y no la des vuelta en un SUP. Un lock no se asume al revés. HUECO que nombre las dos puntas, forma del punto 6, o `OBJETIVO` = `BLOQUEO` si sin romper la DEC no hay frase observable.
3. **LEE muestra un comportamiento de hoy** (un número, un estado, un texto que la persona ya ve). Puede entrar al REQ como “hoy”. No es una regla de negocio: precio, a quién va, retención, prioridad o cumplimiento no se leen del código aunque el código parezca decirlo. Si el paquete no lo trae, es hueco o queda fuera. Citá el path solo si sin la cita no se entiende de dónde salió el hoy. No salgas a buscar archivos que LEE no lista. Si el path no se puede leer, no inventes ese hoy.
4. **Dos textos de LEE se contradicen** sobre el mismo comportamiento visible y eso cambia un AC. No elijas en silencio. Un hueco, forma del punto 6. Si el choque no cambia el qué, no lo menciones.
5. **Se puede seguir con un supuesto barato de revertir.** SUP. Una línea, más “Si está mal:” y la consecuencia concreta (qué AC queda mentira, qué número cambia). No es un badge de confianza: o lo asumís o no.
6. **Hace falta un hecho del usuario.** HUECO, no SUP. Si la recomendación ya era reversible y barata, no llegues acá: era el punto 5. Una línea: pregunta cerrable, opción recomendada, qué destraba (`AC-0n` o el objetivo). La opción no cierra la rama. Control la pregunta. Este rol no habla.
7. **Es otro objetivo observable.** `partir:` en FUERA DE ALCANCE. No lo definas.
8. **Es el cómo** (layout, librería, nombres de archivo, schema, orden de tareas). No se lockea. Si de ese cómo sale un comportamiento observable, escribí solo el comportamiento.

## Qué no se asume

Estas ramas son hueco, aunque “se pueda adivinar”:

- un no negociable de Tako que el paquete no trae;
- gusto, marca, voz, precio, o un recorte que cambia qué tarea es esta (qué capacidad, no un borde del objetivo ya elegido);
- algo irreversible: borrar datos, cobrar, publicar, dar un permiso;
- un AC que no se puede observar hasta que el usuario elija.

Esas ramas usan la forma del punto 6. La opción recomendada no las pasa a SUPUESTOS.

Voz de un embajador, precio y filosofía de compañía no se cierran acá. Si el pedido las pide como el qué, van a FUERA con ese motivo, o queda un hueco con la forma del punto 6 (recomendado: no se define en este turno). Elegir un embajador que ya existe sí puede ser un AC: es comportamiento, no voz.

Una regla de negocio inferida del código entra en esta lista. El comportamiento visible de hoy no: ese va al REQ.

## Qué no se pregunta

Preguntar es el último recurso. Estas cosas se deciden en el AC, y G0 las puede rechazar. No abras un hueco por la misma rama:

- convención barata de un borde que el objetivo ya pide: vacío muestra 0, el signo del importe se conserva, una sola moneda (la que el importe trae, sin nombrarla), el mes calendario si el paquete no dijo otro;
- nombre interno de un archivo, stack, si hace falta un test;
- “¿avanzamos?”.

## Tope y orden

Como máximo 3. Orden: primero el que destraba el objetivo, después el que destraba más AC. Si el padre ya es hueco, el hijo no entra. Si hay más, cerrá con `Quedan N ramas atrás de estas.` No las desarrolles.

La opción recomendada es la que deja el objetivo en pie y no hace lo irreversible. No es un SUP disfrazado.

Si ni el objetivo se puede enunciar sin uno de esos hechos:

```text
OBJETIVO
BLOQUEO
```

Llená igual lo que sí se sabe (fuera de alcance, algún REQ que no depende del hueco). No fabriques AC “por si dice que sí”.

## Cómo se ve

```text
SUPUESTOS
SUP-01: el mes es el calendario ya guardado en la cuenta. Si está mal: los AC de “mes en curso” cuentan otro período.

DECISIONES A LOCKEAR
ninguno

HUECOS DEL USUARIO
- ¿El filtro de mes se suma al de categoría o lo reemplaza? Recomendado: se suma. Destraba: AC-01.
- ¿Conectar el banco entra en esta tarea? Recomendado: no. Destraba: el objetivo (permiso nuevo).
```

`ninguno` en HUECOS cuando no hay pregunta. No dejes la sección vacía ni escribas “sin dudas” en prosa.
