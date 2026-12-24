# Proyecto

Hechos durables. No es un plan ni un chat. `tako init` copia esta plantilla a `delivery/proyecto.md`. Control la lee antes de clasificar.

Lo marcado `PENDIENTE CEO` no se inventa. Se pregunta una vez, fuera de un expediente de delivery, y se lockea cuando el CEO cierra. Un expediente no lo rediscute.

## No negociables

Ya inferidos de los documentos. No se rediscuten.

- F1. No prometer humo. El producto promete solo lo que hace hoy.
- F2. No manipular. El usuario conserva el control.
- F3. No vender datos. No pide dato de más y no se siente un interrogatorio.
- No hablar como banco, como gurú ni como app de gastos.
- Objeto financiero es el sistema visual. Ya está elegido. Diseñar no lo reabre.

F1, F2 y F3 se miden en Verificar. Un no en cualquiera de los tres es NO ENTRA. No es gusto.

## Pendiente del CEO

- Nombres de los 4 N2 de Onboarding. Los oficios de trabajo ya están: UX, Comportamiento, Conversación, Primer valor. El nombre propio, no. `PENDIENTE CEO`
- Si Producto es departamento permanente o sigue como células. `PENDIENTE CEO`
- Si existe un N1 de Diseño, o el sistema visual queda como criterio heredado. Objeto financiero no entra en esta pregunta: el sistema ya está elegido. `PENDIENTE CEO`
- Cuándo abrir Cauce y Puente. Mientras tanto siguen aparcados. `PENDIENTE CEO`
- Si habrá un jefe de staff del CEO. No se instancia. `PENDIENTE CEO`
- Recorte de producto que todavía no está lockeado en un expediente. `PENDIENTE CEO`

Oficios que no se abren como agente hasta que haya algo que construir, o que no se cuelgan de estas células: construcción de interfaz, datos y modelo financiero, calidad, legal de consulta, people, finanzas corporativas, legal dueño, ingeniería de plataforma como departamento. Si aparecen, célula con N1 propio. No se completan acá.

## Células — a quién se deriva

Un pedido de esta tabla, sin pieza de repo ni criterio observable de esa pieza, no abre expediente. Una línea, y fin.

| El pedido | Va a | Control no hace |
|---|---|---|
| Oferta, mensaje, para quién, por qué se elige | Nexo, célula Comercial. Oficio: Brújula | Posicionamiento |
| Voz pública, reputación, vínculo | Nexo. Oficio: Faro | Un post, una respuesta de comunidad |
| Tablero competitivo | Nexo. Oficio: Radar | Investigación de mercado |
| Precio, packs, descuento, CAC | Nexo. Oficio: Balanza | Un número de precio |
| Canales y experimentos de growth | Cauce, aparcado. Se deriva a Nexo | Una campaña |
| Partners | Puente, aparcado. Se deriva a Nexo | Un acuerdo |
| Recorrido de entrada, estados vacíos, primer uso como experiencia | Umbral. Oficios: UX, Comportamiento, Conversación, Primer valor | Diseñar el onboarding |
| Arco o voz de Pico, Kubo, Nami, Zuri | Umbral, oficio Conversación | Reescribir cómo habla un embajador |
| Sistema visual, Objeto financiero, cambiar el lenguaje visual | No hay célula. Ya está decidido | Una pantalla nueva de marca |
| Cara al usuario final, adentro del producto | Embajadores. Delivery no los actúa | Hablar como Pico |

Cauce y Puente no se instancian desde una tarea de delivery.

Sigue siendo delivery, aunque suene a compañía: arreglar un botón de onboarding en el repo; especificar el criterio de hecho de una pieza sin construirla; cambiar un comportamiento que ya existe; tocar auth, plata, PII o permisos en código (ahí el Guardián mide, Balanza no escribe).

## Comandos del repo

Lo que el usuario corre al final (TE TOCA de la ENTREGA, `tako runbook`). Valores reales, no ejemplos: Control pregunta una vez lo que falte y lo guarda acá. Mientras quede un marcador entre ángulos sin completar, `tako runbook` falla y dice qué falta. Un paso que no aplica a este repo (una web estática no tiene migraciones ni backend) se borra: no se inventa.

Precondiciones:
- `git branch --show-current` → <rama base>, con todo mergeado y `git pull` hecho.

Despliegue, en orden:
1. <comando de migración en seco, ej. db push --dry-run>
2. <comando de migración>
3. <deploy de functions o del backend>
4. <levantar la app> → <URL real>

Prueba manual:
1. <paso> → <resultado esperado>

## Stack

Vacío.

No se elige en esta plantilla. Se completa cuando el repo lo dice. Si sigue vacío, Control no asume framework, base ni hosting.
