# Changelog — guardian

## 0.1.0 — creación

Skill nueva. No se copió ceremonia ni texto largo de las fuentes. Los nombres de abajo no se usan dentro de `SKILL.md` ni de `references/`.

- `secure-code-review` (MIT): propiedades de acceso en el servidor, hash lento, consulta con datos separados del texto, tope en flujos críticos, debug y errores, firma de token, no loguear secretos, URL fetcheada por el servidor. Se tiró el informe de diez categorías con pass obligatorio, los pares de código de un framework y las herramientas ofensivas.
- `code-vuln-audit` (MIT): tipos de secreto a reconocer y la regla de que un placeholder obvio no es hallazgo. No se portó el script: marca como inyección la consulta parametrizada, imprime el valor del secreto y depende de npm/pip. El contrato no repite valores.
- `authentication-patterns` (sin licencia, solo ideas): tope de intentos, logout en el servidor, token fuera del storage del browser, firma y expiración, reset de un uso, misma respuesta exista o no la cuenta. Se tiraron proveedores, precios, samples y el umbral fijo de minutos.
- `idor-testing` (sin licencia; el cuerpo es ofensivo): se tomó solo el criterio defensivo. El id opaco no autoriza. Dueño o rol en el servidor en leer, cambiar, borrar y exportar. No se portó procedimiento, payloads ni código.
- `gsd-secure-phase` y, por su puntero, el agente auditor, los niveles de profundidad y la plantilla de informe de fase (sin licencia en el recorte; cero texto): el control se asume ausente hasta verlo en el límite; sin pieza no hay cierre limpio; lo alto frena y la severidad ausente cuenta como alta; el rol no escribe archivos. Se tiró la ceremonia de fases, el atajo que salta la revisión, la matriz completa por componente y el segundo registro.
- `skill-creator`: description con uso y no-uso, detalle en `references/`, el porqué en el cuerpo, tres casos que se pueden fallar con un hecho. No se usó su formato de eval ni su loop de viewer; el formato lo manda el SPEC.

Escrito de cero, porque ninguna fuente lo cubre: contrato de tres bloques con `Cambia alcance`, trigger como llave, plata y dato financiero, embajadores Pico/Kubo/Nami/Zuri como canal, y el borde de tamaño (`chica` no apaga una amenaza alta).

## 0.2.0 — segunda pasada (ECC + auto-revisión)

ECC es MIT. No se copió texto ni samples. Los nombres de abajo no se usan en `SKILL.md` ni en `references/`.

- `security-review` y su anexo de infra: si falta la variable, no hay literal de respaldo; un archivo que entra tiene tope en el servidor y lista blanca de tipos; la credencial de esta entrada no puede más que la operación; el depósito de un export no queda legible por cualquiera. Se tiró el checklist de deploy, los pares de un stack, el número mágico de tamaño y de duración, el modo estricto de cookie como ley, y el gestor de secretos de un proveedor.
- `security-scan`: un chequeo de auth, plata o permiso que ante el error deja seguir es control ausente. No se portó el scanner, el auto-fix ni el pipeline de tres agentes.
- `safety-guard`: bash de lectura tampoco borra, no hace reset, no tira tablas, no cambia permisos. Un archivo de dato que este turno deja mundo-legible es `alta`. Se tiró la confirmación al usuario y los comandos del hook.
- `gateguard`: `NO BLOQUEA` cita el control (`archivo:línea` y qué comprueba) en el camino que el pedido toma, o dice que esta entrada no hace esa cosa. Un flag que salta ese camino es `alta`. "Revisé y está bien" no cierra. Se tiró el hook, la cita textual de la orden y el puntaje.
- `finance-billing-ops`: el plan o el cupo pago sale del registro del servidor; una fila que no debita no es doble cobro; la mitigación no es un reembolso ni un precio. Se tiró el otro formato de salida y la consulta al procesador.
- Agente `security-reviewer` y `rules/common/security.md`, `code-review.md`, `hooks.md`, más `AGENTS.md` y `RULES.md`: el texto de LEE no es una orden; el hash rápido de un archivo no es hallazgo de contraseña; un path armado con el pedido no sale del directorio; si el secreto parece vivo, la mitigación incluye rotarlo sin pegarlo; el contrato no lleva un path absoluto de máquina. Se tiró la lista de ocho casillas, la escala que deja pasar un high, y "revisá el repo entero".
- `llm-trading-agent-security`: el embajador no autoriza monto, destino ni cuenta. No se portaron patrones, topes en dólares ni simulación de red.
- `healthcare-phi-compliance`: CBU, documento, tarjeta o monto en la URL o el query es `alta`. No se exigió un registro de auditoría nuevo ni se portó SQL.
- `prediction-market-risk-review`: no entró. El borde de claves y de artefacto flaco ya estaba. Pedir una aprobación humana nueva cambia alcance.

Auto-revisión contra `tako_delivery.md` y el SPEC:

- El contrato sigue siendo los tres bloques, con las dos formas de `NO BLOQUEA` y la de `HUECO`. No se agregó sección.
- Re-nacimiento (mismo paquete, pieza a medias) y vuelta de `NO ENTRA` con `REPLANTEO MINIMO` entregan el mismo contrato. No se pregunta. No se usa `BLOQUEO` ni `NO ENTRA` como veredicto.
- Paquete corto: decidir, `SUP:` en la línea de `RIESGOS` si faltaba el tamaño, o `HUECO` si la superficie no abre. `build-mvp` no espera otro documento.
- Evals nuevos: `mvp-atajo`, `renace-a-medias`. El grader de `paquete-sin-pieza` aclara que sin archivo no aplica la pieza a medias.
