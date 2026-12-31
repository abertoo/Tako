Leé esto al cerrar el mensaje, para calcar el formato y no el contenido.

# Ejemplos

Son de mentira. Sirven para ver las cuatro secciones. El expediente real sale del paquete, no de acá.

## Plan que entra

Un solo objetivo, dos AC, la segunda T lee lo que la primera escribe. Misma pantalla: van en serie. Los límites del paquete ya dejaban afuera el push, la voz y el pago. Nada de días, nada de stack.

```text
OLAS
1  T-01 T-02  serie

TAREAS
T-01  depende: —  pieza: camino fino del aviso de vencimiento, de la entidad al estado en pantalla  criterio: AC-01: con un vencimiento a 2 días, la pantalla lo muestra con esa fecha y ese monto
      files_write: dominio/vencimiento, pantalla/avisos
      files_read: contratos/vencimiento
      mide: AC-01 con la prueba de pantalla/avisos
T-02  depende: T-01  pieza: estado vacío de la misma pantalla  criterio: AC-02: sin vencimientos, se ve el estado vacío del contrato y no una lista en cero
      files_write: pantalla/avisos
      files_read: dominio/vencimiento, contratos/vencimiento
      mide: AC-02 con la prueba de pantalla/avisos

FUERA DEL PLAN
- notificación push
- otro embajador o diálogo nuevo
- pagar el vencimiento desde esta pantalla

TEXTO GATE 1
Una ola, dos T en serie. T-01 deja el aviso observable. T-02 cubre el vacío y pisa la misma pantalla, por eso no va en paralelo. Afuera: push, voz y pago. ¿Este recorte y este orden?
```

## Proyecto nuevo

`build-mvp`, máscara `si`, repo sin código. La DEC ya nombró `entidad/gasto` y `pantalla/semana`. No hay T de andamio ni de motor. La primera T se puede fallar sola.

```text
OLAS
1  T-01 T-02  serie

TAREAS
T-01  depende: —  pieza: un gasto de la semana queda visible con su resto  criterio: AC-01: al registrar un gasto de 100 en Alquiler, el resto de Alquiler es el asignado menos 100
      files_write: entidad/gasto, pantalla/semana
      files_read: contratos/semana
      mide: AC-01 con la prueba de pantalla/semana
T-02  depende: T-01  pieza: la misma pantalla cuando no hay gastos  criterio: AC-02: sin gastos, se ve el estado vacío del contrato y no un resto 0
      files_write: pantalla/semana
      files_read: entidad/gasto, contratos/semana
      mide: AC-02 con la prueba de pantalla/semana

FUERA DEL PLAN
- elegir base o framework
- metas y exportación
- voz de embajador

TEXTO GATE 1
Una ola, dos T en serie: las dos escriben pantalla/semana. T-01 deja el resto observable sin T-02. T-02 es el vacío. Afuera: base, metas, exportación y voz. ¿Este recorte y este orden?
```

## Replanteo

El plan anterior tenía las dos T en paralelo y el criterio de T-02 era un adjetivo. El replanteo nombra eso. El “ya que estás, exportá” no se cumple. El orden cambió, así que el gate se vuelve a presentar.

```text
OLAS
1  T-01 T-02  serie

TAREAS
T-01  depende: —  pieza: un gasto de la semana con su resto  criterio: AC-01: un gasto de 100 en Alquiler deja el resto igual al asignado menos 100
      files_write: entidad/gasto, pantalla/semana
      files_read: contratos/semana
      mide: AC-01 con la prueba de pantalla/semana
T-02  depende: T-01  pieza: la misma pantalla sin gastos  criterio: AC-02: sin gastos, se ve el estado vacío del contrato y no un resto 0
      files_write: pantalla/semana
      files_read: entidad/gasto, contratos/semana
      mide: AC-02 con la prueba de pantalla/semana

FUERA DEL PLAN
- exportación pedida en el replanteo
- voz de embajador

TEXTO GATE 1
Se movió el orden: T-01 y T-02 dejan de ir en paralelo porque las dos escriben pantalla/semana. T-02 ahora se puede fallar con AC-02. El recorte no sumó nada. ¿Este recorte y este orden?
```

## Rechazo

El paquete era `chica` de una pieza, con un AC que no se puede fallar, un segundo objetivo y una persistencia sin DEC. No hay T para ir salvando.

```text
OLAS
NO ENTRA

TAREAS
ninguna

FUERA DEL PLAN
HUECOS  AC-02 no se puede fallar: "que se sienta cercano" no es un hecho.
BLOQUEO  hay un segundo objetivo (ranking de embajadores): es otro expediente.
BLOQUEO  dónde se guarda el dato es puerta de un solo sentido y no hay DEC lockeada.
NO ENTRA  en lo que sí es un hecho hay una sola pieza, sin dependencia: no corre este rol.

TEXTO GATE 1
No presentar el gate. Falta partir el segundo objetivo, reescribir AC-02 y lockear la persistencia. Recién ahí, si queda más de una pieza con dependencia, se replanifica.
```

Los tres veredictos pueden convivir. `OLAS` abre con el que frena el plan (`NO ENTRA` si el rol no corría, `BLOQUEO` si el rol corría y no puede seguir sin mentir). El resto se nombra en `FUERA DEL PLAN`, no en secciones nuevas.
