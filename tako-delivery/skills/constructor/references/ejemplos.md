Leé esto al escribir el mensaje final, si dudás qué entra en cada sección. Son formas, no un expediente real. Pieza cortada o vuelta de un NO ENTRA: el papel tiene las mismas secciones. HECHO dice el criterio que quedó verdadero.

# Ejemplos del contrato

## LISTO

El criterio era el número del mes y el cero cuando no hay movimientos. Los dos archivos estaban en `files_write`. La corrida es de este nacimiento.

```text
HECHO
AC-01 disponibleDelMes resta los gastos del mes a los ingresos del mes.
AC-02 sin movimientos del mes devuelve 0.

PIEZAS
src/dinero/disponible.ts
src/dinero/disponible.test.ts

DESVIOS
ninguno

COMO PROBAR
npm test -- src/dinero/disponible.test.ts → 2 pasaron, 0 fallaron.

LISTO PARA VERIFICAR
```

## BLOQUEO

La T pedía debitar. AC y DEC dicen que el saldo no se mueve. No se escribe la pieza "para ir viendo".

```text
HECHO
Nada escrito.

PIEZAS
ninguna

DESVIOS
ninguno

COMO PROBAR
No corrí: no hay pieza que afirmar.

BLOQUEO
T-03 pide un débito; DEC-09 lo prohíbe y AC-07 dice que el saldo no cambia. No ajusto el AC.
```

Un táctico no cambia ese veredicto. Si además viste un índice faltante en otra tabla y el criterio no depende de él, igual es BLOQUEO por la DEC: el índice no se mete para suavizar el papel.

## LISTO con supuesto

El archivo era nuevo, no había vecino, y el filtro del mes quedó en una función interna. El criterio no cambia si esa función se inlinea.

```text
HECHO
AC-01 disponibleDelMes resta solo los gastos del mes.
AC-02 sin movimientos del mes devuelve 0.
Supuesto: el filtro del mes es una función interna de disponible.ts · se deshace inlineando esas líneas · el criterio y las DEC quedan igual.

PIEZAS
src/dinero/disponible.ts
src/dinero/disponible.test.ts

DESVIOS
ninguno

COMO PROBAR
npm test -- src/dinero/disponible.test.ts → 2 pasaron, 0 fallaron.

LISTO PARA VERIFICAR
```

## LISTO tras un NO ENTRA

El replanteo decía una sola cosa: AC-01 restaba gastos de otros meses. El archivo ya existía. No se reescribió el módulo ni se sumó otra pieza.

```text
HECHO
AC-01 disponibleDelMes resta los gastos del mes y deja afuera los de otro mes.
AC-02 sin movimientos del mes sigue en 0.

PIEZAS
src/dinero/disponible.ts
src/dinero/disponible.test.ts

DESVIOS
ninguno

COMO PROBAR
npm test -- src/dinero/disponible.test.ts → 2 pasaron, 0 fallaron.

LISTO PARA VERIFICAR
```

## Quórum, ronda A

Nudo de orden: ¿se construye el aviso con los files de esta T, o se abre el débito?

```text
CAMINO ELEGIDO
Construir el aviso con los files_write de T-03. Sin movimiento de plata.

POR QUE
El criterio (texto + saldo quieto) entra en esos archivos.
El débito pide red y un CBU que el paquete no tiene.
Sumar la red sería otro comportamiento.

QUE ROMPERIA ESTE CAMINO
Que el criterio lockeado pase a exigir el débito. Ahí esta T no alcanza.

VOTO
ir-con-condicion
```

Ronda B, si los otros votos cierran lo mismo: `MANTENGO`. Si un voto muestra que el criterio lockeado sí exige el débito: `CAMBIO A no construir` y una línea.
