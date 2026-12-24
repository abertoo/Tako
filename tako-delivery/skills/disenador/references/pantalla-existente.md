Leé este archivo si la operación es `change-feature` o la pantalla ya existe. El contrato es el delta del AC. Lo que no se pidió no se rediseña.

## Orden

1. Código, si LEE trae el path. El código manda sobre una descripción suelta.
2. Si no hay path y el paquete describe la pantalla (bloques, primaria, tokens), esa descripción manda. No inventes lo que no está escrito.
3. Si no hay path ni descripción, el hueco es ese path. No dibujes la pantalla de memoria.
4. Tokens y DEC lockeadas se citan. No se reemplazan por paleta, fuente o peso nuevos.
5. Navegador solo si hace falta un estado que el código y el paquete no muestran, y el comando está.

## Navegador

El catálogo (`${CLAUDE_PLUGIN_ROOT}/externos/catalogo.md`) dice si `playwright-cli` está. Desde este rol, solo lectura:

- `open` o `goto` a la URL del paquete. Sin URL, no hay sesión.
- `snapshot`, y `snapshot --boxes` si hay que ver qué se pisa.
- `find` del texto del AC.
- `resize` si el destino está dicho.
- `set-color-scheme` y `set-reduced-motion` solo si el paquete habla de tema o de movimiento.
- `eval` de una propiedad (rol, nombre, estilo computado) si el árbol no la muestra.

Prohibido: un click que envía, `fill` con datos reales, cookies, `route`, video, trace, `show --annotate`, instalar.

Este rol no tiene Bash. Si hacía falta el snapshot, no vino en LEE y no se puede correr, anotá `EXTERNO AUSENTE: playwright-cli` y seguí con el código o con la descripción. No tira el CIERRE. Si el delta se puede lockear sin mirar la pantalla viva, no anotes el ausente.

## Qué se mueve

Se lockea el delta. Va a NO SE TOCA, salvo pedido explícito: navegación, orden de campos, slugs, foco que ya funciona, contraste que ya cumple, fuente, paleta.

Cambiar eso en silencio es un diseño nuevo: `NO ENTRA` de esa parte. El resto del contrato sigue.

Una skill de estilo que pisa el Objeto financiero no se usa aunque el paquete la nombre. Queda dicha en NO SE TOCA.
