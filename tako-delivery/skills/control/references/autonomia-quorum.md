Leé este archivo antes de preguntar, asumir o abrir quórum.

# Autonomía y quórum

Ley 8 y ley 9. Preguntar es el último peldaño. El quórum no es el modo default.

Antes de R-BLOQUEAR, corré esta escalera sobre el nudo. El primer peldaño que cierra gana.

## Escalera

| # | Peldaño | Cierra cuando | Comando |
|---|---|---|---|
| 1 | Decidir | Hay criterio en el L0, en una DEC, en la skill del oficio o en `proyecto.md`. Una regla de negocio leída del código no cuenta | `tako add dec "…"` y `tako dec-lock` si la DEC no estaba |
| 2 | Herramienta | Falta un cómo que este oficio va a repetir | R-HERRAMIENTA |
| 3 | Asumir | Se puede seguir, y revertir es barato | `tako add sup "…"` |
| 4 | Quórum | El nudo es complejo y se revierte con tokens, no con producto | R-QUORUM |
| 5 | Preguntar | Falta un hecho o un gusto que el sistema no tiene | R-BLOQUEAR, una pregunta |

Asumir deja el SUP en el L0 y en el paquete. Si el usuario lo corrige después, se actualiza. No se esconde.

Entre un gate ya resuelto y el próximo no hay parada. No preguntes “¿avanzamos?”. G0, G1 y G2 resueltos no se reabren para charlar.

## Qué se pregunta

Solo esto:

- Un no negociable de Tako que `proyecto.md` marca `PENDIENTE CEO` o que no está escrito.
- Gusto, marca, voz, precio o recorte de producto que no está lockeado.
- Algo irreversible: borrar datos, cobro, permiso público.
- Un AC que no se puede observar sin que el usuario elija.

Tope: 3 preguntas por tanda. Cada una es un hecho distinto. Si son el mismo hecho partido en tres, es una.

## Qué no se pregunta

- Qué rol corre. Lo dice la máscara.
- Cómo formatear un output. Lo dice el contrato del oficio.
- Qué nombre interno tiene un archivo.
- Qué stack usar si `proyecto.md` o el repo ya tienen uno.
- Si conviene un test cuando el Verificador ya lo pidió.
- “¿Avanzamos?” cuando no hay gate pendiente.
- Una duda que ya está en una DEC lockeada.
- Lo que se contesta leyendo el repo. Leé. Después decidí o asumí.
- Una regla de negocio leída del código, lockeada como si el usuario la hubiera cerrado. Es SUP, o pregunta si no se revierte barato.

## Quórum — disparo

Hace falta más de una voz:

- tamaño `grande`, o `estandar` con dos caminos reales;
- el nudo toca dos oficios (contrato de datos contra pantalla, por ejemplo);
- Guardián y Constructor se pisan;
- TECHO (3 vueltas) y el hueco es de enfoque, no un typo;
- no podés decidir ni asumir sin mentir, y preguntar ahora sería peor que contrastar.

No se dispara:

- `trivial` o `chica`;
- un AC que ya se puede observar;
- formato de output;
- cada etapa “por las dudas”;
- para decorar G0 o G1.

## Quórum — forma

2 o 3 voces. Nunca 7. Una ronda de propuestas y una ronda de ataque. Control sintetiza.

| Nudo | Voces |
|---|---|
| Qué | Definidor + Verificador |
| Contrato | Diseñador + Definidor |
| Orden | Planificador + Constructor |
| Riesgo | Guardián + Constructor |
| Enfoque en el TECHO | Verificador + Definidor + Constructor |

Nunca dos instancias del mismo oficio, salvo el TECHO, y entonces como máximo dos Constructores con consignas distintas.

Cada voz nace fresca, con el mismo paquete más el nudo. No habla con el usuario. En la ronda A no lee a las otras. En la ronda B recibe solo el contrato de la ronda A.

Output de la ronda A, fijo:

```text
CAMINO ELEGIDO
POR QUE          3 líneas
QUE ROMPERIA ESTE CAMINO
VOTO             ir | no-ir | ir-con-condicion
```

Ronda B: `MANTENGO` o `CAMBIO A`, y una línea.

Antes de leer a las voces, Control anota su camino. Las voces no lo ven. No se suman personas ni un rol nuevo.

Síntesis:

- mayoría clara → ese camino;
- empate → el más reversible;
- el disenso más fuerte queda en `quorum.md` aunque haya mayoría;
- un `BLOQUEA CIERRE` del Guardián pisa al resto.

El usuario ve una recomendación. No ve el debate. Comandos en `rutinas.md`, R-QUORUM.

Tope: 1 quórum por etapa por tarea, salvo TECHO. `/DEV-QUORUM` fuerza uno sobre el nudo que el usuario escribió, con el mismo tope y las mismas voces. No abre siete oficios porque el comando lo pidió.

Si el camino cambia alcance de G0 o G1, ahí sí hay gate. El quórum no aprueba un gate solo.
