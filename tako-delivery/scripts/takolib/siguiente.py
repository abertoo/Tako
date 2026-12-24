"""R-SIGUIENTE. Una etapa y una razón. No muta el expediente."""

from __future__ import annotations

from takolib import garantias


def _pedir(exp: dict, gate: str) -> str:
    """Control pide el gate; aprobarlo o saltearlo lo decide la persona (GOV-02)."""
    regs = [r for r in exp.get("aprobaciones") or [] if r.get("objeto") == gate]
    if regs and regs[-1].get("decision") == "solicitada":
        return f"{gate} ya está solicitado: esperá a la persona (`tako aprobar {gate}`), no lo pidas de nuevo"
    if gate == "g0" and exp.get("tamano") in ("estandar", "grande"):
        decide = "`tako aprobar g0`"
    elif gate == "g2":
        decide = "`tako aprobar g2`"
    else:
        decide = f"`tako aprobar {gate}` o `tako aprobar {gate} --saltear`"
    return f"`tako gate {gate} solicitar` y esperá a la persona ({decide}; Control no aprueba ni saltea)"


def _corre(exp: dict, rol: str) -> str | None:
    valor = (exp.get("mascara") or {}).get(rol, "no")
    if valor in ("si", "corto"):
        return valor
    if valor == "trigger" and exp.get("guardian_trigger"):
        return "si"
    return None


def archivista_aplica(exp: dict, ctx=None) -> bool:
    """Máscara si, credenciales y jira.proyecto. Con feature, el camino de lectura. Sin feature, solo add-feature o change-feature. Sin red."""
    from takolib import jira
    from takolib.ctx import Ctx, buscar_home, plugin_root

    if ctx is None:
        home = buscar_home()
        ctx = Ctx(home=home, project=home.parent, plugin=plugin_root(), as_json=False)
    if (exp.get("mascara") or {}).get("archivista") != "si":
        return False
    if exp.get("archivista_salteado"):  # `tako nacer` no alcanzó Jira: sin red acá
        return False
    if not jira.proyecto_jira(ctx):
        return False
    if (exp.get("jira") or {}).get("feature"):
        return True
    return exp.get("operacion") in ("add-feature", "change-feature")


def proxima(exp: dict) -> tuple[str, str]:
    if exp.get("estado") in ("hecha", "abandonada"):
        return "ninguna", f"expediente {exp.get('estado')}: no hay etapa viva"
    from takolib import discrepancias

    if discrepancias.abiertas(exp):
        return "reconciliar", str(discrepancias.motivo_bloqueo(exp))
    if exp.get("estado") == "pendiente_despliegue":
        return (
            "te_toca",
            "te toca: runbook (`tako runbook`); el usuario lo corre, prueba y confirma con `tako hecha --probado`",
        )

    gates = exp.get("gates") or {}
    if (
        gates.get("g0") not in ("aprobado", "salteado")
        and not exp.get("archivista_corrio")
        and archivista_aplica(exp)
    ):
        return (
            "archivista",
            "nacer archivista antes del Definidor (E1.0); si `nacer` dice que Jira no responde, seguí con el Definidor",
        )
    if gates.get("g0") not in ("aprobado", "salteado"):
        modo = _corre(exp, "definidor")
        if modo == "si":
            return "discutir", "definidor corre y g0 no está resuelto"
        if modo == "corto":
            return (
                "discutir",
                "modo corto: escribí objetivo y AC, después " + _pedir(exp, "g0"),
            )
        if exp.get("operacion") == "fix-defect" and exp.get("tamano") in (
            "trivial",
            "chica",
        ):
            return (
                "discutir",
                "modo corto: escribí el AC y " + _pedir(exp, "g0"),
            )
        return (
            "discutir",
            "g0 no está resuelto: " + _pedir(exp, "g0"),
        )

    if _corre(exp, "disenador") and "contratos" not in (exp.get("artefactos") or {}):
        return "disenar", "disenador corre y no hay contratos"

    plan = _corre(exp, "planificador")
    if plan and gates.get("g1") not in ("aprobado", "salteado"):
        if plan == "corto":
            return (
                "planificar",
                "planificador en corto: anotá la T y " + _pedir(exp, "g1"),
            )
        return "planificar", "planificador corre y g1 no está resuelto"

    if (
        not plan
        and gates.get("g1") not in ("aprobado", "salteado")
        and _corre(exp, "constructor")
    ):
        return (
            "planificar",
            "planificador no corre (E3.0): Control anota T-01 con `tako add tarea …` y " + _pedir(exp, "g1"),
        )

    tareas = exp.get("tareas") or []
    pendientes = [t for t in tareas if t.get("estado") == "pendiente"]
    listas = [t for t in tareas if t.get("estado") == "lista"]
    ola_pend = min((int(t.get("ola") or 1) for t in pendientes), default=None)
    previas = [t for t in listas if ola_pend is not None and int(t.get("ola") or 1) < ola_pend]
    if previas and _corre(exp, "verificador"):  # E4.8: terminada la ola, verificar antes de construir la siguiente
        return "verificar", f"ola {previas[0].get('ola')} sin medir ({previas[0].get('id')})"
    if pendientes and _corre(exp, "constructor"):
        return "ejecutar", f"hay T pendiente ({pendientes[0].get('id')})"
    if not tareas and _corre(exp, "constructor") and gates.get("g1") in (
        "aprobado",
        "salteado",
    ):
        return "ejecutar", "no hay T: `tako add tarea --ola 1 --pieza … --criterio …`"
    if listas and _corre(exp, "verificador"):
        return "verificar", f"hay pieza sin ENTRA ({listas[0].get('id')})"

    todas_entran = bool(tareas) and all(t.get("estado") == "entra" for t in tareas)
    guardian = (exp.get("mascara") or {}).get("guardian")
    if (
        todas_entran
        and exp.get("guardian_trigger")
        and not exp.get("guardian_corrio")
        and guardian in ("si", "trigger")
    ):
        return "guardian", "ENTRA y el guardian con trigger todavía no corrió"
    if todas_entran and _corre(exp, "guardian") and exp.get("guardian_veredicto") == "BLOQUEA CIERRE":
        return "mitigar", ("el Guardián dijo BLOQUEA CIERRE: `tako add tarea` con la mitigación, construila y volvé a nacerlo. Si lo que falta es un "
                           "dato del paquete, nacelo de nuevo con ese dato")
    lab = exp.get("lab") or {}
    if todas_entran and exp.get("lab_activo") and (exp.get("campana") or "C0") > "C0" and not lab.get("consolidada"):
        return "ensayar", f"corresponde una campaña {exp['campana']}: `tako lab {'ensayar' if lab.get('campana') else 'plan'}` (E5.8)"
    if todas_entran and lab.get("bloqueantes"):
        return "corregir", f"el ensayo encontró {', '.join(lab['bloqueantes'])}: `tako correctiva --hallazgo {lab['bloqueantes'][0]} --files …`"
    if todas_entran and _corre(exp, "liberador"):
        return "enviar", "ENTRA y el guardian está resuelto o no aplica"
    if exp.get("estado") == "verificando":
        # Misma cuenta que `estados.transicionar`: lo que falta para pasar a pendiente_despliegue.
        faltan = garantias.precondiciones(exp, "pendiente_despliegue")
        if faltan:
            return "ninguna", "no hay etapa viva con esta máscara; para cerrar falta: " + "; ".join(faltan)
    return "ninguna", "no hay etapa viva con esta máscara"
