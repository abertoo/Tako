# ponytail

Modo de construcción: una escalera (¿hace falta?, ¿ya está en el repo?, stdlib, feature nativo, dependencia ya instalada, una línea, recién ahí el mínimo). Al lado: `ponytail-review` (un diff, una línea por corte), `ponytail-audit` (el repo entero), `ponytail-debt`, `ponytail-gain`, intensidades y hooks.

Licencia MIT, Copyright 2026 Dietrich Gebert. Permite usar y modificar. El piso de review ya está en el Verificador 0.2.0: no marcar el test mínimo, ni la validación del borde, ni el manejo que evita perder datos. No se vuelve a copiar.

## Qué no trae el plugin

La escalera como procedimiento mientras se escribe, el audit del repo, el ledger de deuda, el scoreboard, las intensidades (lite / full / ultra) y los hooks de sesión. El Verificador nace y muere: no tiene modo persistente.

## Ejemplo en un turno

Constructor, antes de crear un helper que el criterio no pidió. Si `ponytail` está, la escalera es dato: se mira si el repo (en `files_read`) ya lo resuelve. El resultado no agrega una dependencia ni un archivo fuera de `files_write`. Si no está: `EXTERNO AUSENTE: ponytail` en HECHO y se sigue con la regla que el oficio ya tiene (una búsqueda en `files_read` antes de un helper nuevo). No bloquea. No se instala.

Verificador: `ponytail-review` no se corre para buscar un corte. Un `net: -N lines` no es NO ENTRA. `ponytail-audit` solo si el paquete pide auditar el repo, y aun así el veredicto siguen siendo los AC. Si no está y el paquete lo pedía: `EXTERNO AUSENTE: ponytail` en la evidencia, y la pasada de calidad propia alcanza.

## Límites

Fuera de scope de la fuente: bugs, seguridad, performance. No se borra un assert chico ni un guard de borde para "ahorrar líneas". No se enciende un hook. La instala `tako externos instalar ponytail` en el repo, sin sus hooks.
