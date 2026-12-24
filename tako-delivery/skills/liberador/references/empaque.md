Leer cuando: vas a redactar RESUMEN, QUE CAMBIO, COMO VERIFICAR y CHANGELOG.

# Empaque

Un hecho, un dueño. La fuente es el artefacto vigente de LEE, no una reconstrucción más linda y no un empaque anterior. Si el artefacto no lo dice, no está. Si dos secciones se contradicen, gana la dueña y la otra se corrige. No elijas la versión más linda.

| Sección | Dueña de |
|---|---|
| RESUMEN | Qué quedó usable. Los fallos del preflight. Un `SUP`, si hace falta. |
| QUE CAMBIO | La T afirmada y sus paths. |
| COMO VERIFICAR | El hecho de cada AC y de F1 F2 F3. |
| CHANGELOG | Lo que una persona nota. |
| TOKENS | El número. No lo copies en RESUMEN. |

Sin comandos, sin scripts, sin URL. Un path sí. El resultado observado sí (“muestra 60000”). Si el artefacto trae un home absoluto, no copies el home: dejá el tramo del repo. Si no se puede partir, `sin path en el artefacto`.

## RESUMEN

Primera línea: qué quedó usable para el objetivo del paquete, en una frase. En `build-mvp` esa frase es el slice medido, no el producto que la bitácora promete. En un `fix`, qué dejó de fallar. En un `refine`, el comportamiento que se mantuvo, si eso es el AC.

Después, solo si hace falta: Guardián `NO BLOQUEA`, desvío táctico. No la crónica de vueltas. Máximo 8 líneas.

No adelantes el próximo pedido. No reescribas la voz de Pico, Kubo, Nami ni Zuri. Si un AC habla de un embajador, repetí el hecho (“Pico no pide el CBU”), no un diálogo nuevo.

`POSTMORTEM:` va acá o no va. Criterio en `tokens.md`.

Un supuesto barato, que no inventa un hecho del usuario, va en una línea `SUP …` acá. No es una sección. Gusto, voz, precio o un no negociable que no está en el paquete no se asumen: eso es `BLOQUEO` en esta misma sección.

## QUE CAMBIO

Una línea por T que el Constructor dio por hecha (`LISTO PARA VERIFICAR`):

```text
T-01 · <pieza> · <paths de files_write, agrupados>
```

Sin path en el artefacto:

```text
T-03 · <pieza> · sin path en el artefacto
```

Eso no frena `hecha` si los AC cierran. No inventes el archivo.

Desvío táctico, si existe y no cambia comportamiento:

```text
DESVIO T-01 · <qué> · mismo comportamiento
```

No pegues el diff. No agregues archivos que el Constructor no nombró. Una DEC lockeada se cita solo si explica el cambio (`DEC-02`). Una DEC nueva no se propone. Una T a medias no va en esta sección.

## COMO VERIFICAR

Una línea por AC, en el orden del paquete. Esta sección es la dueña de la evidencia: RESUMEN y CHANGELOG no la reescriben.

```text
AC-01 sí — <evidencia del informe> · <path del informe>
AC-02 HUECO — sin evidencia en el informe
```

Cerrá con una línea: `F1 sí · F2 sí · F3 sí` (o `no`, copiado). No corras la prueba de nuevo. No cambies un `no` a `sí`.

## CHANGELOG

Lo que una persona nota al usar el producto. Un bullet, un AC. Sin paths, sin comandos, sin la visión del proyecto.

```text
- <qué se ve o qué dejó de pasar> (AC-01)
```

Según la operación, sin preguntar cuál voz usar:

- `fix`: qué dejó de pasar.
- `change` o `add-feature`: el comportamiento que el AC midió.
- `build-mvp`: el slice medido, un bullet por AC. No el resto del producto.
- `refine`: el comportamiento que sigue igual, si el AC es ese. No una historia de refactor.

Entra si el informe midió ese AC en sí. No entra:

- un “también”, un “después”, un “de paso” del paquete o de la bitácora
- una amenaza del Guardián, mitigada o no
- un desvío que cambió comportamiento (eso es `BLOQUEO`, no una feature)
- un `REPLANTEO MINIMO` que el informe vigente no midió
- un bullet heredado de un empaque viejo o de un borrador cortado
- CBU, alias, claves, tokens, ni un número de 6+ dígitos; si el hecho es “se pidió un dato de más”, se dice así, sin el dato
- nombre de fase, plan interno, comando, versión o stack

Si el preflight no está verde, CHANGELOG dice `no se publica cierre` y no lista el trabajo como entregado.
