"""G0 y G1 delegados por adelantado: solo bajo riesgo, con alcance, vencimiento y tope de usos. G2 es siempre de la persona.

La delegación es un acto de la persona y se registra una vez. Cada gate que se aprueba con ella queda con `fuente: delegacion` y su número:
nunca se presenta como una aprobación hecha en el momento. El riesgo lo mide el CLI por el tamaño, la máscara y lo que dicen el objetivo,
los criterios y los archivos; ante la duda decide la persona. No entiende el texto: una frase que evite estas palabras pasa el filtro.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from takolib.ctx import Args, Ctx
from takolib.errores import TakoError
from takolib.util import ahora, cargar_json, guardar_json, parse_iso, partir_comas, vigentes

TAMANOS = ("trivial", "chica")
MAX_DIAS, MAX_USOS = 90, 50
_SENSIBLE = re.compile(
    r"(?i)\b(autentic\w*|autoriza\w*|login|log ?in|sesi[oó]n de usuario|contrase\w*|password|token|secret\w*|credencial\w*|permiso\w*|"
    r"pago\w*|pagar|cobr\w*|factur\w*|tarjeta\w*|dinero|plata|saldo\w*|precio\w*|impuesto\w*|iva|cbu|"
    r"dni|cuit|cuil|datos? personal\w*|datos? de (?:salud|clientes?|usuarios?)|pii|"
    r"migra\w*|borrar\w*|elimin\w*|purg\w*|drop|truncate|producci[oó]n|desplieg\w*|deploy\w*|cifra\w*|encript\w*)\b")
_ARCHIVO = re.compile(r"(?i)(^|/)(\.github|\.gitlab-ci|jenkinsfile|dockerfile|docker-compose|\.env|migrations?|migraciones|auth|security|seguridad|"
                      r"payments?|pagos?|infra|terraform|k8s|helm)([./]|$)")


def vigente(ctx: Ctx) -> dict | None:
    try:
        d = cargar_json(ctx.home / "config.json").get("delegacion_gates")
    except (OSError, ValueError, AttributeError):
        return None
    return d if isinstance(d, dict) and d.get("id") else None


def riesgo(ctx: Ctx, exp: dict, gate: str, tamanos: list[str]) -> str | None:
    """Motivo por el que no es de bajo riesgo, o None."""
    from takolib import aprobaciones, discrepancias

    if exp.get("tamano") not in tamanos:
        return f"el tamaño es {exp.get('tamano') or 'desconocido'}"
    if not exp.get("mascara"):
        return "falta la máscara (`tako mascara`)"
    if exp.get("guardian_trigger"):
        return "lo tiene que ver el Guardián"
    if discrepancias.abiertas(exp):
        return "hay cambios de Jira sin reconciliar"
    if aprobaciones.decisiones_sin_aprobar(exp, ctx.project):
        return "hay una decisión que espera a la persona"
    tareas = [t for t in exp.get("tareas") or [] if t.get("estado") != "abandonada"]
    textos = [exp.get("pedido_original"), exp.get("objetivo"), exp.get("objetivo_unico"), *(a.get("texto") for a in vigentes(exp.get("aceptacion"))),
              *(d.get("texto") for d in exp.get("decisiones") or []), *(x for t in tareas for x in (t.get("pieza"), t.get("criterio")))]
    hallada = next((m.group(0) for t in textos if (m := _SENSIBLE.search(str(t or "")))), None)
    if hallada:
        return f"menciona «{hallada}»"
    if gate == "g1":
        for f in (f for t in tareas for f in t.get("files_write") or []):
            if _ARCHIVO.search(f):
                return f"toca {f}"
    return None


def aprobar(ctx: Ctx, exp: dict, gate: str) -> str:
    """Aprueba `gate` por delegación o dice por qué no. El caller guarda el expediente."""
    from takolib import aprobaciones, runtimes

    if gate == "g2":
        raise TakoError("g2 no se delega: lo decide siempre la persona con `tako aprobar g2`.")
    if runtimes.rol_de_la_sesion():
        raise TakoError("un oficio no aprueba gates.")
    d = vigente(ctx)
    if not d or gate not in d["gates"]:
        raise TakoError(f"{gate} no está delegado en este repo: pedilo con `tako gate {gate} solicitar` y esperá a la persona.")
    if parse_iso(d["hasta"]) <= datetime.now(timezone.utc):
        raise TakoError(f"la delegación {d['id']} venció: pedí {gate} a la persona.")
    if len(d.get("usos") or []) >= int(d["max"]):
        raise TakoError(f"la delegación {d['id']} ya se usó {d['max']} veces: pedí {gate} a la persona.")
    motivo = riesgo(ctx, exp, gate, d["tamanos"])
    if motivo:
        raise TakoError(f"{gate} no es de bajo riesgo ({motivo}): pedilo a la persona con `tako gate {gate} solicitar`.")
    if gate == "g0" and (not str(exp.get("objetivo") or exp.get("objetivo_unico") or "").strip() or not vigentes(exp.get("aceptacion"))):
        raise TakoError("g0 pide objetivo y al menos un AC escritos.")
    tareas = exp.get("tareas") or []
    if gate == "g1" and (not tareas or any(not str(t.get("criterio") or "").strip() or not t.get("files_write") for t in tareas)):
        raise TakoError("g1 pide tareas con criterio y archivos declarados.")
    if gate == "g1" and not aprobaciones.vigente(exp, "g0", ctx.project)[0]:
        raise TakoError("g1 pide g0 aprobado y vigente.")
    aprobaciones.registrar(exp, gate, "aprobado", {"fuente": "delegacion", "nivel": d["nivel"], "sujeto": d["persona"]},
                           f"por la delegación {d['id']}, vigente hasta {d['hasta'][:10]}", project=ctx.project)
    exp["gates_auto"] = [g for g in exp.get("gates_auto") or [] if g != gate] + [gate]
    path = ctx.home / "config.json"
    data = cargar_json(path)
    data["delegacion_gates"].setdefault("usos", []).append({"expediente": exp["id"], "gate": gate, "cuando": ahora()})
    guardar_json(path, data)
    quedan = int(d["max"]) - len(data["delegacion_gates"]["usos"])
    return f"{exp['id']} {gate}=aprobado por la delegación {d['id']} (quedan {quedan} usos, hasta {d['hasta'][:10]})"


def texto(ctx: Ctx) -> str:
    d = vigente(ctx)
    if not d:
        return "sin delegación: cada gate lo aprueba la persona"
    vencida = parse_iso(d["hasta"]) <= datetime.now(timezone.utc)
    return (f"{d['id']}{' VENCIDA' if vencida else ''}: {', '.join(d['gates'])} en tareas {' y '.join(d['tamanos'])} sin riesgo · hasta {d['hasta'][:10]} · "
            f"{len(d.get('usos') or [])} de {d['max']} usos · la dio {d['persona']} el {d['desde'][:10]}. G2 es siempre de la persona.")


def delegar(ctx: Ctx, args: Args, argv: list[str]) -> str:
    from takolib import auditoria, humano

    gates = partir_comas(args.pop_val("--gates") or "g0,g1")
    tamanos = partir_comas(args.pop_val("--tamanos") or "trivial")
    dias, maximo = args.pop_val("--dias") or "30", args.pop_val("--max") or "20"
    args.finish()
    if "g2" in gates:
        raise TakoError("g2 no se delega: lo decide siempre la persona.")
    if not gates or set(gates) - {"g0", "g1"} or not tamanos or set(tamanos) - set(TAMANOS):
        raise TakoError("se delegan g0 y g1, y solo en tareas trivial o chica.")
    if not (dias.isdigit() and 1 <= int(dias) <= MAX_DIAS and maximo.isdigit() and 1 <= int(maximo) <= MAX_USOS):
        raise TakoError(f"--dias va de 1 a {MAX_DIAS} y --max de 1 a {MAX_USOS}.")
    quien = humano.exigir_humano(ctx, "autonomia", argv)
    path = ctx.home / "config.json"
    data = cargar_json(path) if path.is_file() else {}
    n = int(data.get("delegaciones_dadas") or 0) + 1
    data["delegaciones_dadas"] = n
    data["delegacion_gates"] = {
        "id": f"DG-{n:02d}", "gates": sorted(set(gates)), "tamanos": [t for t in TAMANOS if t in tamanos], "desde": ahora(),
        "hasta": (datetime.now(timezone.utc) + timedelta(days=int(dias))).strftime("%Y-%m-%dT%H:%M:%SZ"), "max": int(maximo), "usos": [],
        "persona": quien.get("sujeto"), "fuente": quien.get("fuente"), "nivel": quien.get("nivel")}
    guardar_json(path, data)
    auditoria.registrar(ctx.home, tipo="delegacion", comando="autonomia delegar", actor=quien.get("sujeto") or "persona", motivo=texto(ctx))
    return texto(ctx)


def retirar(ctx: Ctx) -> None:
    path = ctx.home / "config.json"
    data = cargar_json(path) if path.is_file() else {}
    if data.pop("delegacion_gates", None):
        guardar_json(path, data)
