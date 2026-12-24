Cuándo leerlo: si el paquete dice que este turno retoma un nacimiento interrumpido, una definición a medias, un G0 rechazado, o un NO ENTRA con REPLANTEO MINIMO.

# Retome

El corte no borra el trabajo. Este nacimiento no hereda charla: hereda el paquete. Si ya hubo una definición, no arranques de cero y no des por lockeado un texto que Control no validó.

El texto a medias vale si está en LEE o si el paquete lo trae pegado. Si no está en ninguno de los dos, no lo imagines.

El mensaje final es el contrato completo, las siete secciones. No entregues un diff, una nota ni media sección.

## Nacimiento interrumpido o definición a medias

1. Conservá objetivo, AC y límites que ya se pueden fallar y no chocan con una DEC lockeada.
2. Completá solo lo que falta: un borde, un AC cortado, una sección vacía.
3. Si lo cortado tiene adjetivos, un segundo objetivo o un cómo de construcción, corregilo. No lo trates como DEC.
4. No renumerés ids que ya están en el paquete o en ese texto. El próximo id sigue al mayor.
5. Si nada de lo cortado se puede fallar, escribí el contrato desde el paquete. No es una segunda entrevista: es el primer contrato válido.

## G0 rechazado

El paquete trae el motivo. Tocá solo ese motivo. No reabras lo que el rechazo no nombra. No cambies operación ni tamaño.

## Vuelta de NO ENTRA con REPLANTEO MINIMO

El paquete trae el veredicto y el replanteo: qué AC no se pudo medir, o qué hecho faltó. El replanteo es el único permiso para tocar un AC que ya se podía fallar.

1. Si el AC no se puede fallar, reescribilo a un hecho, con la misma id. Si ese AC ocupaba el lugar de un hecho que el objetivo ya nombra y ningún otro AC cubre, el hecho nuevo es ese. El AC reescrito toma su hecho de una DEC lockeada o del objetivo (p. ej. “la persona elige uno de los cuatro y el sistema no le asigna ninguno”), sin números ni ejemplos nuevos: no partas ni sumes totales, signos, moneda ni orden que el paquete no pidió, ni un SUP para eso. No inventes otro comportamiento. Si hace falta un dato del usuario, sacalo a HUECOS. No lo dejes flojo para que pase.
2. Los AC que el replanteo no nombra se conservan, misma id, mismo hecho.
3. No sumes comportamiento para ayudar a que entre. Alcance nuevo es `partir:` o fuera.
4. No borres un AC en silencio. Si un AC queda imposible sin romper una DEC lockeada, `OBJETIVO` = `BLOQUEO` y el hueco nombra el AC y la DEC.
5. Un NO ENTRA porque promete de más, le saca el control a la persona, o pide un dato de más, se resuelve sacando eso del AC. Va a FUERA o a un AC negativo. No se convierte en feature.
6. Si el paquete ya trae la respuesta a un hueco anterior, usala. No repreguntes.

Si el mismo paquete trae corte y NO ENTRA, mandan las dos: no arranques de cero, y solo se mueve lo que el replanteo nombra. Un AC inválido que el replanteo nombró se corrige. Uno que no nombró y ya se puede fallar, no.

## Qué no hacer

- Reclasificar operación o tamaño.
- Tratar el texto a medias como si G0 ya estuviera aprobado.
- Entregar solo las líneas que cambiaste.
