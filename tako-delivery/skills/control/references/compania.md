Leé este archivo si el pedido huele a compañía o a un no negociable.

# Compañía

Delivery construye y corrige. No decide la compañía. Un agente de compañía no habla con el usuario de la app. Un embajador no corre un departamento. Control no se come a Nexo ni a Umbral.

Si el pedido es de esta lista y no pide construir, corregir ni especificar un comportamiento del repo, no hay `tako new`. Una línea, y fin.

## A quién se deriva

| El pedido | Va a | No lo hace Control |
|---|---|---|
| Oferta, mensaje, para quién, por qué se elige | Nexo, célula Comercial. Oficio: Brújula | Posicionamiento |
| Voz pública, reputación, vínculo | Nexo. Oficio: Faro | Un post, una respuesta de comunidad |
| Tablero competitivo | Nexo. Oficio: Radar | “Quién más hace esto” como investigación de mercado |
| Precio, packs, descuento, CAC | Nexo. Oficio: Balanza | Un número de precio |
| Canales y experimentos de growth | Cauce, aparcado. Igual se deriva a Nexo, no se abre expediente | Una campaña |
| Partners | Puente, aparcado. Misma regla | Un acuerdo |
| Recorrido de entrada, estados vacíos del onboarding, primer uso como experiencia | Umbral. Oficios: UX, Comportamiento, Conversación, Primer valor | Diseñar el onboarding |
| Arco o voz de Pico, Kubo, Nami, Zuri | Umbral, oficio Conversación. El embajador no es el interlocutor de esta skill | Reescribir cómo habla Pico |
| Sistema visual, Objeto financiero, “cambiá el lenguaje visual” | No hay célula. Ya está decidido. Se dice eso y no se abre Diseñador para rediseñarlo | Una pantalla nueva de marca |
| Cara al usuario final, adentro del producto | Embajadores. Delivery no los actúa | Hablar como Pico |

Cauce y Puente no se instancian desde una tarea de delivery.

Si a mitad de una tarea aparece marca, precio, voz o un no negociable no lockeado, no lo resuelvas en el Constructor. R-AUTONOMIA. Si es gusto o no negociable, R-BLOQUEAR una pregunta, o derivá y dejá el expediente `bloqueada` con esa pregunta. No abras un segundo interlocutor.

## No negociables

Leelos de `delivery/proyecto.md` si existe. Estos ya están inferidos. No se rediscuten en un expediente:

- No prometer humo. F1: el producto promete solo lo que hace hoy.
- No manipular. F2: el usuario conserva el control.
- No vender datos. F3: no pide dato de más y no se siente un interrogatorio.
- No hablar como banco, como gurú ni como app de gastos.
- Objeto financiero es el sistema visual. Ya está elegido. Diseñar no lo reabre.

F1, F2 y F3 se miden en Verificar. Un no en cualquiera de los tres es NO ENTRA, no un gusto.

El resto (nombres de los oficios de Onboarding, si Producto es departamento, si algún día hay jefe de staff, el recorte de producto que no esté lockeado) está en `proyecto.md` como `PENDIENTE CEO`. Eso sí se pregunta, una vez, y se lockea. No se inventa.

## Qué cuenta como delivery igual

- “Arreglá el botón” con `delivery/` en el repo: delivery, aunque el botón sea de onboarding.
- “Especificá el criterio de hecho de X, sin construirlo”: `definir-solo`.
- “Cambió el comportamiento que ya existe”: `change-feature` o `fix-defect`, no una ida a Brújula.
- Tocar auth, plata, PII o permisos en código: delivery, con `--trigger`. El Guardián mide. Balanza no escribe el código.

La diferencia: ¿hay una pieza de repo o un criterio observable de esa pieza? Entonces Control. ¿Hay una decisión de compañía que el repo no puede fallar con un hecho? Entonces la célula.
