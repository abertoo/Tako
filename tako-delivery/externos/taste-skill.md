# taste-skill

Familia de skills de criterio visual. La principal es `design-taste-frontend`: landings, portfolios y rediseños. El encabezado y §13 la sacan de dashboards, tablas y UI de producto en varios pasos.

Licencia MIT, Copyright 2026 Leonxlnx. Permite usar y modificar. El plugin no copia el SKILL: los diales y el preflight cambian, y elegir estética no es del rol.

## Qué no trae el plugin

Tres diales (`DESIGN_VARIANCE`, `MOTION_INTENSITY`, `VISUAL_DENSITY`), preflight de landing, protocolo de rediseño §11, familia (redesign, output, estilos, imagegen, brandkit). Adentro quedó solo la lista corta de anti-patrones y los estados, reescrita en `skills/constructor/references/interfaz.md`.

## Entrada

La skill lee un brief y devuelve un "Design Read" más una implementación en el stack que ella fija (React, Tailwind, Motion). Eso es dato.

Ejemplo. Diseñador modo ui, el paquete dice landing y el contrato pide ese alcance. Si la skill está, el Read informa el anti-default y el alcance §13. Al contrato visual entran solo las líneas que el paquete ya pidió. Un hex nuevo no se lockea solo.

Constructor, T de interfaz de producto (un gasto, una lista): no la llama. §13 dice que no corresponde. Trabaja con `interfaz.md` y el sistema que ya está. Si igual no está instalada y el paquete la nombraba para una landing: `EXTERNO AUSENTE: taste-skill` en HECHO, y sigue con el contrato del Diseñador.

Verificador: no convierte un puntaje de taste en ENTRA ni NO ENTRA.

## Límites

§0.C pregunta al usuario. No se pregunta: el hueco queda en el contrato del oficio. No se aplican diales, fuentes de reemplazo ni `scale` que mueve la caja. No se genera marca ni imagen. Reduced-motion es un principio; las duraciones del SKILL no se copian. Si el Read manda una paleta y el contrato no la nombra, aplicarla es un cambio observable: el Constructor lo corta en BLOQUEO.
