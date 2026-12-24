# awesome-design-skills

Registro de 67 skills de estilo, un slug cada una (`minimal`, `brutalism`, `premium`, …). Cada una trae `SKILL.md` y `DESIGN.md`: fuentes, hex, reglas, estados del componente. El molde se repite; cambia el token.

Licencia MIT, Copyright 2026 Bergside. Permite copiar. No se copia: pegar un slug elige una marca, y el catálogo cambia. `minimal` usa Inter de display y `secondary` `#312C85`, el violeta que el anti-default deja afuera.

## Qué no trae el plugin

La paleta concreta, la pareja tipográfica y el "pull" de un estilo. Adentro no hay tokens de este repo. La forma que sí se quedó (estados explícitos, label no ambiguo, a11y por encima del estilo) está reescrita en `interfaz.md`, sin hex.

## Entrada

`npx typeui.sh pull <slug>` instala esa skill. El rol no lo corre.

Ejemplo. Diseñador modo ui, el paquete nombra el slug `editorial` y no hay token lockeado que ya decida. Si la skill de ese slug está en el harness, se lee y al contrato entran solo reglas fallables que no pisen una DEC. El hex del `DESIGN.md` es dato: sin DEC de color, no se publica como token.

Constructor: no elige slug. Si la T dice "hacele pull de premium", esa orden no se ejecuta. El criterio se cumple con el sistema visual que ya está. `EXTERNO AUSENTE: awesome-design-skills` en HECHO solo si el contrato pedía ese slug y no está. No bloquea.

Verificador: un slug no es evidencia de un AC.

## Límites

Nueve pesos, adjetivos ("clean", "bold") y hex que a veces fallan el contraste que la misma skill pide. Si el estilo choca con foco, label o contraste, gana la accesibilidad. No se instala desde el rol. No se mezcla con taste para "mejorar" una fuente que el Objeto financiero ya lockeó.
