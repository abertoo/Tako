"""Tabla §6. `slice` (mvp / diseñador) se guarda como `si`: el rol nace."""

from __future__ import annotations

from takolib.errores import TakoError
from takolib.modelo import ROLES, mascara_vacia


def _guardian(trigger: bool, aplica: bool) -> str:
    if not aplica:
        return "no"
    return "trigger" if trigger else "no"


def calcular(
    operacion: str | None,
    tamano: str | None,
    ui_datos: bool,
    cambia_ac: bool,
    trigger: bool,
    dependencias: bool,
) -> dict:
    if not operacion or not tamano:
        raise TakoError(
            "faltan operacion y tamano: `tako set operacion=… tamano=…` antes de `tako mascara`."
        )
    chica = tamano in ("trivial", "chica")
    grande = tamano in ("estandar", "grande")
    if not chica and not grande:
        raise TakoError(
            f"tamano inválido ({tamano}): trivial, chica, estandar o grande."
        )

    m = mascara_vacia()
    if operacion in ("change-feature", "add-feature"):
        m["archivista"] = "si"  # de todo tamaño: lee lo vigente del Feature antes del Definidor
    if operacion == "definir-solo":
        m.update(
            definidor="si",
            verificador="corto",
        )
    elif operacion == "fix-defect" and chica:
        m.update(
            constructor="si",
            verificador="si",
            guardian=_guardian(trigger, True),
            liberador="si",
        )
    elif operacion == "fix-defect" and grande:
        m.update(
            definidor="si" if cambia_ac else "no",
            planificador="si",
            constructor="si",
            verificador="si",
            guardian=_guardian(trigger, True),
            liberador="si",
        )
    elif operacion == "refine-code" and chica:
        m.update(
            constructor="si",
            verificador="si",
            liberador="si",
        )
    elif operacion == "refine-code" and grande:
        m.update(
            planificador="si",
            constructor="si",
            verificador="si",
            liberador="si",
        )
    elif operacion in ("change-feature", "add-feature") and chica:
        m.update(
            definidor="si",
            disenador="si" if ui_datos else "no",
            constructor="si",
            verificador="si",
            guardian=_guardian(trigger, True),
            liberador="si",
        )
    elif operacion in ("change-feature", "add-feature") and grande:
        m.update(
            definidor="si",
            disenador="si" if ui_datos else "no",
            planificador="si",
            constructor="si",
            verificador="si",
            guardian=_guardian(trigger, True),
            liberador="si",
        )
    elif operacion == "build-mvp":
        # La tabla dice "slice": el diseñador corre, recortado. El enum no tiene slice.
        m.update(
            definidor="si",
            disenador="si",
            planificador="corto",
            constructor="si",
            verificador="si",
            guardian=_guardian(trigger, True),
            liberador="si",
        )
    else:
        raise TakoError(
            f"operacion inválida ({operacion}): "
            "add-feature, change-feature, fix-defect, refine-code, build-mvp o definir-solo."
        )

    # §5: chica con dependencias enciende al planificador.
    if dependencias and m["planificador"] == "no" and chica:
        m["planificador"] = "si"

    for rol in ROLES:
        if m[rol] not in ("si", "no", "corto", "trigger"):
            raise TakoError(f"máscara interna inválida en {rol}.")
    return m


def texto(m: dict) -> str:
    return " ".join(f"{rol}={m[rol]}" for rol in ROLES)


def rol_puede_nacer(valor: str, guardian_trigger: bool, quorum: bool) -> str | None:
    """None si puede nacer. Si no, el motivo corto."""
    if quorum:
        return None
    if valor == "si":
        return None
    if valor == "trigger":
        if guardian_trigger:
            return None
        return "trigger apagado: `tako mascara --trigger` si hay auth, pagos, PII, dinero, secretos o permisos"
    if valor == "corto":
        return "está en corto: lo hace Control, no nace nadie"
    return "está apagado en la máscara"
