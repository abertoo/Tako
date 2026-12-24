"""Transiciones del diagrama y topes de bitácora. No escribe disco."""

from __future__ import annotations

from takolib import aprobaciones, garantias
from takolib.errores import TakoError
from takolib.modelo import (
    CICLOS,
    ESTADOS,
    GATE_VALORES,
    GATES,
    OPERACIONES,
    TAMANOS,
    TERMINALES,
)
from takolib.util import lineas_bitacora, partir_pipe

# Aristas directas. planeada, hecha, bloqueada y abandonada se resuelven aparte.
_FORWARD = {
    "nueva": {"definiendo"},
    "definiendo": set(),
    "planeada": set(),
    "en_curso": {"verificando"},
    "verificando": {"definiendo"},  # G2 rechazado por objetivo (E6.4)
    "bloqueada": set(),
}


def exigir_abierto(exp: dict) -> None:
    estado = exp.get("estado")
    if estado in TERMINALES:
        raise TakoError(
            f"expediente {estado} es solo lectura: retrabajo con "
            f"`tako new --origen retrabajo --padre {exp.get('id')}`."
        )


def _error_transicion(actual: str, nuevo: str) -> TakoError:
    return TakoError(
        f"transición {actual} → {nuevo} no está en el diagrama: "
        "seguí el flujo o `tako abandonar`."
    )


def transicionar(
    exp: dict, nuevo: str, via_pause: bool = False, probado: bool = False, ctx_info: dict | None = None
) -> None:
    """Aplica el cambio de estado. El caller guarda."""
    if nuevo not in ESTADOS:
        raise TakoError(
            f"estado inválido ({nuevo}): {' | '.join(ESTADOS)}."
        )
    actual = exp.get("estado")
    if actual in TERMINALES:
        raise TakoError(
            f"expediente {actual} es solo lectura: retrabajo con "
            f"`tako new --origen retrabajo --padre {exp.get('id')}`."
        )
    if nuevo == actual:
        return
    if nuevo == "abandonada":
        exp["estado"] = "abandonada"
        return
    if nuevo == "bloqueada":
        if not via_pause and not str(exp.get("bloqueo") or "").strip():
            raise TakoError(
                "bloqueada exige bloqueo no vacío: "
                '`tako bloquear --pregunta "…"` o `tako pause`.'
            )
        exp["estado"] = "bloqueada"
        return
    if actual == "bloqueada":
        raise TakoError(
            "estado bloqueada: volvé con `tako desbloquear`, no con `tako set estado`."
        )
    project = (ctx_info or {}).get("project")
    if nuevo in ("planeada", "en_curso") and exp.get("operacion") == "definir-solo":
        # N9-01: desde acá no hay arista a hecha, que en definir-solo sale de definiendo.
        raise TakoError("definir-solo no se planea ni se construye: cerralo con `tako set estado=hecha` desde definiendo, o, si ahora "
                        "se pide construirlo, cambiá la operación con `tako set operacion=…`.")
    if nuevo == "planeada":
        _exigir_aprobado(exp, nuevo, "g0 aprobado o salteado", project)
        # Camino corto: fix/chica no registra `definiendo`. El diagrama igual pasa por ahí.
        if actual in ("nueva", "definiendo"):
            exp["estado"] = "planeada"
            return
        raise _error_transicion(str(actual), nuevo)
    if nuevo == "en_curso":
        _exigir_aprobado(exp, nuevo, "g1 aprobado o salteado", project)
        if actual == "verificando" and not _t_sin_entrar(exp):
            # Ensayo 15 (rc.12): Control volvió a en_curso para nacer al Liberador y después no había arista a
            # pendiente_despliegue. Desde verificando se vuelve a en_curso solo si queda trabajo (`tako correctiva`).
            raise TakoError(
                "todas las T entraron: el estado sigue verificando hasta pendiente_despliegue (E6.5). Para el "
                "Liberador alcanza `tako set ciclo=enviar turno=liberador`; un defecto nuevo es `tako correctiva`."
            )
        if actual in ("planeada", "verificando"):
            garantias.exigir(exp, "en_curso", ctx_info)
            exp["estado"] = "en_curso"
            return
        raise _error_transicion(str(actual), nuevo)
    if nuevo == "hecha":
        if exp.get("operacion") == "definir-solo":
            if actual != "definiendo":
                raise TakoError(
                    "definir-solo cierra desde definiendo: "
                    "`tako set estado=definiendo` con g0 resuelto."
                )
            ok, motivo = aprobaciones.vigente(exp, "g0", project)
            if not ok:
                raise TakoError(f"definir-solo cierra con g0 resuelto: {motivo}.")
            exp["estado"] = "hecha"
            return
        if actual != "pendiente_despliegue":
            raise TakoError(
                f"transición {actual} → hecha no está en el diagrama: "
                "con G2 aprobado, `tako set estado=pendiente_despliegue`; después el usuario prueba."
            )
        if not probado:
            raise TakoError(
                "hecha la confirma el usuario después de correr el runbook: `tako hecha --probado`."
            )
        exp["estado"] = "hecha"
        return
    if nuevo == "pendiente_despliegue":
        if actual == "en_curso" and exp.get("tareas") and not _t_sin_entrar(exp):
            raise TakoError(
                "en_curso → pendiente_despliegue no está en el diagrama. Todas las T entraron: "
                "`tako set estado=verificando` y después `tako set estado=pendiente_despliegue`."
            )
        if actual != "verificando":
            raise _error_transicion(str(actual), nuevo)
        _exigir_aprobado(exp, nuevo, "g2 aprobado (g2 no se saltea)", project)
        garantias.exigir(exp, nuevo, ctx_info)
        exp["estado"] = nuevo
        return
    if nuevo in _FORWARD.get(str(actual), set()):
        garantias.exigir(exp, nuevo, ctx_info)
        exp["estado"] = nuevo
        return
    raise _error_transicion(str(actual), nuevo)


def _t_sin_entrar(exp: dict) -> bool:
    return any(t.get("estado") not in ("entra", "abandonada") for t in exp.get("tareas") or [] if isinstance(t, dict))


def _exigir_aprobado(exp: dict, destino: str, que: str, project) -> None:
    motivos = aprobaciones.motivos_para(exp, destino, project)
    if motivos:
        raise TakoError(f"{destino} exige {que}: " + "; ".join(motivos) + ".")


def set_gate(exp: dict, gate: str, valor: str) -> None:
    """Valida el pedido de un valor de gate (las reglas de 0.3.2). No escribe: lo registra `aprobaciones`."""
    exigir_abierto(exp)
    if gate not in GATES:
        raise TakoError("gate inválido: usá g0, g1 o g2.")
    if valor not in GATE_VALORES:
        raise TakoError(
            f"valor de gate inválido ({valor}): pendiente, aprobado o salteado."
        )
    if gate == "g2" and valor == "salteado":
        raise TakoError("g2 nunca se saltea: la persona lo aprueba (`tako aprobar g2`).")
    if gate == "g0" and valor == "salteado" and exp.get("tamano") in ("estandar", "grande"):
        raise TakoError("g0 no se saltea en estándar ni grande: la persona aprueba la definición (`tako aprobar g0`).")


def reemplazar_bitacora(
    exp: dict,
    paso: str,
    quedo: str,
    siguiente: str,
    tope_lineas: int,
) -> None:
    exigir_abierto(exp)
    nueva = {
        "paso": partir_pipe(paso),
        "quedo": partir_pipe(quedo),
        "siguiente": (siguiente or "").strip(),
    }
    if lineas_bitacora(nueva) > tope_lineas:
        raise TakoError(
            f"bitácora supera las {tope_lineas} líneas: "
            "dejá menos ítems en --paso y --quedo."
        )
    exp["bitacora"] = nueva


def anotar_bloqueo(exp: dict, pregunta: str, tope_lineas: int) -> None:
    bitacora = exp.get("bitacora") or {"paso": [], "quedo": [], "siguiente": ""}
    tentativa = {
        "paso": list(bitacora.get("paso") or []) + [f"bloqueo: {pregunta}"],
        "quedo": list(bitacora.get("quedo") or []),
        "siguiente": "esperar usuario",
    }
    if lineas_bitacora(tentativa) <= tope_lineas:
        exp["bitacora"] = tentativa
        return
    exp["bitacora"]["siguiente"] = "esperar usuario"


def validar_enum(campo: str, valor: str, opciones: tuple[str, ...]) -> None:
    if valor not in opciones:
        raise TakoError(
            f"{campo} inválido ({valor}): {' | '.join(opciones)}."
        )


def validar_operacion(valor: str) -> None:
    validar_enum("operacion", valor, OPERACIONES)


def validar_tamano(valor: str) -> None:
    validar_enum("tamano", valor, TAMANOS)


def validar_ciclo(valor: str) -> None:
    validar_enum("ciclo", valor, CICLOS)
