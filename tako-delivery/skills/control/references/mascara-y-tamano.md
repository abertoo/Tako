Leé este archivo al clasificar operación, tamaño, máscara o gate.

# Tamaño, máscara y gates

Si dudás el tamaño, elegí el menor. Inflar es el error caro. No hay persona-día, ni puntos de función, ni buffer. Esas cuentas no clasifican una tarea Tako.

## Operación

| Operación | Cuándo |
|---|---|
| `definir-solo` | Cerrar el qué. No se construye. |
| `add-feature` | No existe. |
| `change-feature` | Existe y se quiere distinta. |
| `fix-defect` | Existe y está mal. |
| `refine-code` | El mismo comportamiento, otra forma. |
| `build-mvp` | Un slice vertical, a propósito. |

Si el pedido encaja en dos, gana la de menos alcance. Un bug que “ya que estamos” agrega comportamiento es dos objetivos: R-PARTIR, no un `build-mvp`. El primer movimiento y el recorrido de un proyecto están en `operaciones.md`. Esta tabla no se copia ahí.

## Tamaño

| Tamaño | Regla |
|---|---|
| `trivial` | Una pieza. El AC entra en pocas líneas y no hay diseño ni plan. |
| `chica` | Un oficio de construcción. El plan, si hace falta, es una sola T. |
| `estandar` | Más de un oficio de verdad, o más de una ola. |
| `grande` | Rompe contratos ya lockeados, o pide más de un gate real además del cierre. |

`grande` no se usa para “es importante”. Importante y chico sigue siendo `chica`.

Dos objetivos observables no se resuelven subiendo a `grande`. Se parten (`tako partir`).

## Flags de `tako mascara`

La fila base sale de `operacion` × `tamano`, que ya están en el L0. Los flags solo encienden lo que la tabla deja condicional. No inventes un octavo rol. No edites la máscara a mano.

| Flag | Lo pasás cuando | Efecto |
|---|---|---|
| `--ui-datos` | El cambio toca pantalla, estados, entidades o mensajes que no están en una DEC lockeada | `disenador` queda `si` en change/add. En mvp, el slice deja de ser corto |
| `--cambia-ac` | Un `fix-defect` estándar o grande cambia el criterio, no solo el comportamiento roto | `definidor` queda `si` |
| `--trigger dinero,pii` | Toca auth, pagos, PII, dinero, secretos o permisos | `guardian` queda `trigger`. Sin el flag, `guardian` queda `no` |
| `--dependencias` | Una chica (o el plan corto de un mvp) tiene dependencias reales entre piezas | `planificador` queda `si` |

Ejemplo: fix chico de un botón, sin plata ni sesión.

```text
tako set operacion=fix-defect tamano=chica objetivo_unico="el boton no tira error con password vacio"
tako mascara
```

Ejemplo: feature de pantalla, tamaño estándar, no pide permiso ni pago.

```text
tako mascara --ui-datos
```

Ejemplo: el mismo, y además guarda un token de sesión.

```text
tako mascara --ui-datos --trigger dinero
```

Si la salida del CLI no coincide con la tabla de abajo, gana el CLI. No reescribas el campo. Si te faltó un flag, volvé a correr `tako mascara` con los flags completos (cada corrida recalcula).

## Tabla §6 — quién corre

Valores que vas a ver: `si` (nace), `no` (no existe), `corto` (Control escribe el mínimo en el L0 y no nace nadie), `trigger` (nace solo si pasó `--trigger`).

| Operación × tamaño | Def | Dis | Plan | Cons | Ver | Gua | Lib |
|---|---|---|---|---|---|---|---|
| `definir-solo` | si | no | no | no | corto | no | no |
| fix `trivial` / `chica` | no | no | no | si | si | trigger | si |
| fix `estandar`+ | si solo con `--cambia-ac` | no | si | si | si | trigger | si |
| refine `chica` | no | no | no | si | si | no | si |
| refine `estandar`+ | no | no | si | si | si | no | si |
| change/add `chica` | si | si solo con `--ui-datos` | no, salvo `--dependencias` | si | si | trigger | si |
| change/add `estandar`+ | si | si solo con `--ui-datos` | si | si | si | trigger | si |
| `build-mvp` | si | corto (slice); `si` si `--ui-datos` | corto; `si` si `--dependencias` | si | si | trigger | si |

`definir-solo` estándar+: el Verificador sigue en `corto`, salvo el caso de E1.9 (no podés afirmar que los AC se observan). Ahí nace una vez, modo criterios. No hay Liberador. El estado cierra en `hecha` con G0 resuelto.

`corto` no es “un nacimiento chiquito”. Es Control, con `tako add` / `tako set`, y se sigue.

## Tabla §7 — qué etapa existe

| Operación × tamaño | Discutir | Diseñar | Planificar | Ejecutar | Verificar | Enviar |
|---|---|---|---|---|---|---|
| `definir-solo` | si | no | no | no | corto | no |
| fix `trivial` / `chica` | corto | no | no | si | si | si |
| fix `estandar`+ | si solo si `--cambia-ac` | no | si | si | si | si |
| refine `chica` | no | no | no | si | si | si |
| refine `estandar`+ | no | no | si | si | si | si |
| change/add `chica` | si | si solo si `--ui-datos` | no | si | si | si |
| change/add `estandar`+ | si | si solo si `--ui-datos` | si | si | si | si |
| `build-mvp` | si | slice | corto | si | si | si |

Apagar la etapa no saltea el estado. El L0 camina `nueva → definiendo → planeada → en_curso → verificando → hecha` con `tako set`. La etapa apagada es un set, un gate `salteado` cuando corresponde, y una línea de bitácora. Nadie nace.

`definir-solo` es la excepción: de `definiendo` puede ir a `hecha` cuando G0 está resuelto. No pases por Ejecutar para “cumplir el diagrama”.

## Gates

| Gate | Pregunta | Se puede saltear |
|---|---|---|
| G0 Definición | ¿Este resultado y estos límites? | `trivial` / `chica`, y solo si no adivinaste el AC |
| G1 Plan | ¿Este recorte y este orden? | `trivial` / `chica` sin Planificador (E3.0) |
| G2 Cierre | ¿Cumple el criterio? | No |

```text
tako gate g0 solicitar     # Control: registra el pedido con el digest; no aprueba
tako gate g0                # consulta, no cambia nada
tako gate g0 pendiente --reabrir --motivo "…"   # Control: reabre (anula la aprobación vigente)
tako aprobar g0             # la persona
tako aprobar g0 --saltear   # la persona, solo donde el tamaño lo permite
tako rechazar g0 --motivo "…"
```

Control no aprueba ni saltea gates: aprobar, saltear y rechazar pasan por la persona (GOV-02). La forma vieja `tako gate g0 aprobado|salteado` es un alias de `tako aprobar` y también exige a la persona. `salteado` no es `aprobado`. `g2` no admite `salteado`. `planeada` exige G0 `aprobado` o `salteado` y vigente (el digest de la definición no cambió desde que se aprobó; un G0 heredado de 0.3.2 no vale hasta `tako aprobar g0`). `hecha` exige G2 `aprobado`, salvo `definir-solo` con G0 resuelto.

Rechazo: no se avanza. G0 se queda en Discutir. G1 se queda en Planificar. G2: Control dice si vuelve Verificar (calidad, evidencia) o Discutir (el objetivo). No se ajusta en silencio.

## Checklist para salir de `nueva`

Título, operación, tamaño, objetivo, límites, AC, máscara, G0 resuelto (`aprobado` o `salteado`).

Sin eso, `tako set estado=definiendo` puede hacerse al entrar a E1, pero no pases a `planeada`.
