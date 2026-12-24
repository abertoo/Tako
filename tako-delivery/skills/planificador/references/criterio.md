Leé esto al redactar el criterio de hecho de cada T, y otra vez antes de emitir el contrato.

# Criterio

El verificador va a intentar fallar el criterio con un hecho. Si no puede, la T no está cerrada: está narrada.

## Cómo se escribe

Una frase que nombra el AC y el hecho. Alguien que no vio este turno entiende qué mira y qué resultado lo hace fallar.

El constructor de esa T no lee las otras. El criterio nombra el hecho, el path y la condición que falla. “Como en T-01” no alcanza: si depende, `files_read` trae el archivo y el criterio dice qué se ve ahí.

| No | Sí |
|---|---|
| Queda funcionando el presupuesto | AC-01: con tres movimientos en la semana, el resto de la categoría es asignado menos esa suma |
| Se siente cercano | (no es criterio: el AC es adjetivo → `HUECOS`) |
| Se tocan los archivos de auth | AC-02: pasar un movimiento de A a B cambia el resto de A y de B en la misma pantalla, sin recargar |
| Anda en el framework de moda | (no nombres stack; el hecho es el mismo en cualquiera) |

El test de la frase: otra instancia, con la T y los paths, sabe qué construir sin preguntarte. Si hay dos lecturas, reescribí. Nombrá el path, el estado del contrato y el número o la condición que falla.

No uses como criterio una frase que la pieza va a tener que mostrar, y que después un control busque para decir que eso no debería estar. El criterio mira el hecho, no una cita que el código repite.

No inventes un conteo que no leíste. No escribas un criterio que pasa cuando el archivo falta.

## Qué no se estima

No hay persona-día, talle, punto ni colchón de porcentaje. Esas cuentas inflan y no se pueden fallar contra un AC. Si no podés nombrar el fallo, la T es teatro: achicala o devolvé `HUECOS`. Si el fallo es “no está dicho qué se pidió”, no agrandes la T para taparlo.

## DEC y puertas

Una DEC lockeada entra al criterio como condición, no como opción. “El resto se calcula como dice DEC-01” es obedecer. “Elegí si el resto incluye o no los pendientes” es reabrir la DEC: no va.

Puerta de un solo sentido: deshacerla después sale caro o no se puede. Persistencia que otros expedientes van a leer, forma de un mensaje ya publicado, cobro, permiso, borrar dato. Si hay DEC lockeada, la T la sigue y listo. Si no la hay, no la elijas porque alguien tiene que. `BLOQUEO`, con la puerta nombrada en una línea. Dudar no convierte todo en puerta: si no podés nombrar qué se rompe al deshacer, es reversible y seguís.

En un repo vacío, la superficie que la DEC ya nombra no es esa puerta. Nombrar el motor sí lo es.

## Antes de soltar el contrato

- Cada AC que se puede fallar aparece en algún criterio. Un AC repartido en dos T tiene, en la última, el hecho que lo cierra entero.
- Ninguna T vive de un criterio que no cita AC.
- La primera ola se puede fallar sin las de después.
- Ningún criterio empuja un límite (voz nueva de Pico, Kubo, Nami o Zuri, otra pantalla que nadie pidió, otra entidad).
- `FUERA DEL PLAN` lista lo que los límites, el pedido o una DEC ya dejaron afuera, y lo que te negaste a volver T. Una línea por ítem. Si no sobra nada, escribí `nada`. No inventes features que nadie nombró.
- `TEXTO GATE 1` cabe en pocas líneas: qué ola, qué T, qué queda afuera, serie o paralelo. Es el recorte, no el plan repetido.
- Si asumiste un hecho barato de revertir, el gate lleva `SUP-01:` y la frase. No es una sección nueva. Elegir entre dos órdenes válidos no es supuesto: el gate muestra el orden elegido.
