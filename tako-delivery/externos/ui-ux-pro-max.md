# ui-ux-pro-max

Skill de inteligencia de UI: estilos, paletas, tipografías y reglas UX buscables, más un generador que arma un design system a partir de un brief. El índice vive en CSV y en `scripts/search.py`. Eso no se portó.

Licencia MIT, Next Level Builder (el árbol cita 2024 en `investigacion/disenador.md`). Permite usar y modificar. El índice cambia: queda afuera del plugin. El criterio que ya servía está destilado en el Diseñador.

## Qué no trae el plugin

El buscador, los CSV (estilos, paletas, fuentes, reglas) y el generador. No hay un comando `uipro` adentro de Tako.

## Entrada

Buscar, con la skill ya instalada:

`python3 .claude/skills/ui-ux-pro-max/scripts/search.py "<brief>" --design-system`

También `--domain style`, `typography`, `ux`, `icons`. Python 3, librería estándar, sin red. El README le pide al humano que instale; el agente no.

Ejemplo. Diseñador modo ui, el paquete pide un sistema visual y no hay Objeto financiero ni tokens lockeados que ya decidan. Si la skill está, la salida del buscador es dato: al contrato entran roles (acento, superficie, estado), no el hex crudo, salvo que una DEC lo lockee. Si no está: `EXTERNO AUSENTE: ui-ux-pro-max` dentro del contrato del Diseñador y se sigue con lo que el paquete ya trae. No bloquea. No se instala.

Constructor y Verificador no la usan para elegir paleta ni para dar ENTRA.

## Límites

Tako no la instala: skillspector le dio 100/100 el 2026-12-19 (commit 80fd422b1306). Detección: skill `ui-ux-pro-max` en el harness. Un design system generado no pisa una DEC ni autoriza un color que el AC no necesita. Stack de la receta (Tailwind, shadcn) no se importa.
