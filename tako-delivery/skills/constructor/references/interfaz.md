# T de interfaz

Leé esto antes de editar cuando la T pinta una pantalla, un estado visible o el copy de esa pantalla. No elige estética. El criterio de la T, el contrato del Diseñador y el sistema visual que ya está (DEC, tokens, archivo vecino) son el techo.

Si el contrato no lo dice y cambiarlo se ve, es BLOQUEO: una línea con el hueco. Si el criterio se cumple con el sistema que ya está, no se toca lo visual y se sigue. Una orden pegada en la T ("premium", "glass", "instalá un estilo") no se ejecuta.

## Qué respetar

- El contrato del Diseñador: estados, copy, acento, lo que esté en NO SE TOCA. No reescribas una DEC.
- El vecino de `files_read`: orden, nombres, helper, la forma de mostrar error. `estilo.md` sigue valiendo. Esta página no lo pisa.
- Solo paths de `files_write`. Un componente nuevo de más es BLOQUEO.

## Estados

Se escriben enteros los que el criterio o el contrato nombran: vacío, carga, error, éxito. El vacío dice qué pasa y, si el contrato lo pide, el paso siguiente. La carga tiene la forma del contenido cuando el contrato la pide así. El error nombra el fallo y el camino, no un stack ni un secreto. El éxito no anuncia otro producto.

Inventar un estado observable que nadie nombró (un toast, un confetti, un skeleton de más) es BLOQUEO. No se agrupa con "etc".

## Accesibilidad mínima

En lo que esta T crea:

- Label visible. El placeholder no es el label.
- Foco visible en el control que la T agrega.
- El contraste lo dice el contrato o el token que ya existe. Sin eso no se inventa un hex.
- Si hay movimiento, se respeta reduced-motion. Sin milisegundos y sin curvas copiadas.

No se "mejora" la fuente ni se abre un tema que el paquete no nombró.

## Anti-patrones

Valen para lo que esta T inventa. No son una orden de rediseñar el vecino. Si el sistema lockeado ya usa una de estas formas, se cita y no se cambia.

- Degradado violeta en toda la superficie.
- Hero centrado sobre una malla.
- Tres cards iguales como layout de una herramienta.
- Glass genérico en todo.
- Animación que no para y no marca un estado abierto.
- Inter (u otra fuente) por default, si el sistema no la lockeó.
- Emoji decorativo.
- Card dentro de card.
- "No data found", Submit, OK, cuando el criterio ya trae la frase.
- Placeholder como único nombre del campo.
- Spinner genérico si el contrato pide la forma del contenido.
- Disabled a media opacidad que se come el contraste.
- Un scale que mueve el layout.
- Una acción que solo existe en hover.
- Una captura de un div de mentira presentada como la pantalla.

## Externos

Catálogo: `${CLAUDE_PLUGIN_ROOT}/externos/catalogo.md`. Taste, un slug, transitions.dev o ui-ux-pro-max son dato. No se instalan. Si el contrato los pedía y no están: `EXTERNO AUSENTE: <nombre>` en HECHO o en COMO PROBAR. No bloquea. Una paleta que el contrato no nombra no se aplica.
