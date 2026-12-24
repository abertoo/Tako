Leé esto al asignar `depende`, `files_write`, `files_read` y qué T de una ola pueden correr juntas.

# Archivos y olas

El constructor solo puede escribir lo que la T declara. Nace sin las otras T: lo que no esté en su criterio y en sus archivos, no existe. Control niega el lock si dos T se pisan. Una lista floja no es un detalle de forma: es la T que después no puede nacer en paralelo, o peor, nace y pisa a la otra.

## Qué cuenta como choque

Choque, y entonces no van en paralelo:

- las dos escriben el mismo path;
- una escribe un path que la otra lee;
- no comparten path, pero las dos tocan el mismo dato mutable: la misma entidad, la misma clave de config, la misma migración, la misma fila que el contrato nombra.

No es choque: las dos solo leen el mismo path, y ninguna lo escribe.

Migración, cobro, borrado o permiso no comparten paralelo con quien los lee o los escribe. Si no hay DEC lockeada, no son una T: `BLOQUEO`.

Si hay choque, o la segunda `depende` de la primera y van en serie, o pasan a la ola siguiente. Ponerlas en la misma ola en paralelo porque el turno queda más lindo es el error. El gate tiene que decir si la ola es paralelo o serie.

## De dónde sale el path

1. El contrato o la DEC ya lo nombró: usá ese path, literal.
2. LEE apunta a un archivo: leélo y citá el que la T toca.
3. El repo está y una búsqueda lo encuentra: citá el hallado.
4. Ninguno de los tres, y el paquete dice que no hay código (proyecto nuevo, `build-mvp`, `add-feature` con LEE solo de contratos): la superficie es el nombre que el contrato ya usa. No es un path de framework. No busques `src/` ni una librería.
5. Ninguno de los tres, y el repo sí tiene código: `HUECOS`. Decí qué superficie falta para poder lockear. No completes con un path probable.

`files_read` incluye lo que la T necesita ya existente (contrato, DEC, la pieza de la T de la que depende). `files_write` es solo lo que esa T modifica o crea. Vacío se escribe `—`, no se omite la línea.

En fix, change o refine, preferí el path que ya existe. Un archivo nuevo solo si el contrato nombra una superficie que todavía no está.

## depende

- `depende: —` si nada anterior tiene que estar hecho.
- `depende: T-01` si usa lo que T-01 deja observable, o si se pisan y van en serie.
- Una T no depende de una T que está más adelante.
- Cadena A → B → A es ciclo: rearmá antes de emitir. No lo resuelvas borrando la flecha y dejándolas en paralelo.

La ola siguiente arranca cuando las T de las que depende ya están. No hace falta depender de toda la ola anterior: dependé de la T que de verdad te alimenta.

## Cómo queda una ola sana

- 2 o 3 T. Si te sobra una cuarta, es otra ola, no un anexo.
- Dentro de la ola, las que no se pisan pueden ir juntas. Las que se pisan, en serie, con `depende`, y el gate lo dice.
- Ola no es sinónimo de paralelo: es la unidad que se verifica junta. Dos T que comparten path o dato mutable caben en la misma ola, en serie, con `depende` explícito. Control las nace de a una.
- Una ola de 1 T solo como resto imposible de unir (la anterior ya tiene 3). En el gate: “Ola N tiene una T porque la anterior ya está llena.”
- No abras una ola de integración final que cablea lo que las T anteriores dejaron suelto. El cable va en la T que hace observable el AC. Si el cable faltaba, la T anterior estaba mal cortada.
- Una T cuyo criterio junta dos hechos que no se observan juntos son dos T.

## Id

`T-01`, `T-02`, en orden de aparición. No reinicies la cuenta en cada ola. La ola se numera `1`, `2`, `3`. En un retome, los id ya escritos no se renumeran.
