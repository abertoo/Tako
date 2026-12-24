Leer cuando: llenás TOKENS, o dudás si una lección entra al RESUMEN.

# Tokens y rastro de oficio

## TOKENS

El ledger es la verdad. No se estima, no se prorratea, no se completa un área que no está. El número no se copia en RESUMEN.

```text
tako tokens <id>
```

Si `tako` no está en el PATH:

```text
"${CLAUDE_PLUGIN_ROOT}/bin/tako" tokens <id>
```

Copiá cada área que el comando imprime y el total, una línea por área:

```text
control in=<n> out=<n> total=<n> fuente=<medido_transcript|medido_hook|declarado_manual|desconocido>
…
total in=<n> out=<n> total=<n>
```

- `desconocido` se copia tal cual. No inventes un entero. Un ledger vacío no frena `hecha`.
- El área `liberador` de este nacimiento todavía no está: `tako cerrar` la anota después. No la agregues a mano.
- Si el CLI y un bloque pegado en el paquete no coinciden, gana el CLI.
- Si no hay `delivery/` y el CLI no puede correr, copiá el bloque del paquete y marcalo `fuente=paquete`. Si no hay ninguno de los dos: `desconocido`, sin números.

## POSTMORTEM

Control aprende después de `hecha`, con eval. Acá no se escribe una regla, no se llama a aprender y no se arma una lista para llenar un casillero.

Una línea dentro de RESUMEN, solo si el paquete ya muestra el mismo error de oficio repetido (dos veces el formato, el mismo tipo de `NO ENTRA`, un desvío de alcance, un paquete que no orientó). La línea cita el id que el paquete ya trae. No cuentes ocurrencias de memoria. Una sola vez, un gusto, o una costumbre de este repo: no se escribe.

```text
POSTMORTEM: <rol> · <tipo> · <id que el paquete ya trae> · <una línea>
```

Sin snippet, sin dato sensible, sin el arreglo.
