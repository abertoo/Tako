"""R-CHECKPOINT, R-RETORMAR, tope de contexto y heartbeat. sesion.json es la verdad; sesion.md es vista."""

from __future__ import annotations

from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.modelo import MOTIVOS, TERMINALES
from takolib.siguiente import proxima
from takolib.store import (
    cargar_expediente,
    cargar_sesion,
    guardar_expediente,
    guardar_sesion,
    existe_expediente,
    tope,
)
from takolib.util import ahora, guardar_texto

MOTIVOS_HALT = ("tope_contexto", "apagado")


def _clave(nac: dict) -> str:
    from takolib.nacimiento import clave_canonica

    return clave_canonica(nac)


def path_halt(ctx: Ctx):
    return ctx.home / "HALT"


def hay_halt(ctx: Ctx) -> bool:
    return path_halt(ctx).is_file()


def nacimientos(exp: dict) -> list[dict]:
    """El nacimiento principal más los paralelos (olas en paralelo, voces de quórum)."""
    salida: list[dict] = []
    principal = exp.get("nacimiento")
    if isinstance(principal, dict):
        salida.append(principal)
    for extra in exp.get("paralelos") or []:
        if isinstance(extra, dict):
            salida.append(extra)
    return salida


def vivos(exp: dict) -> list[dict]:
    return [n for n in nacimientos(exp) if n.get("estado") == "vivo"]


def pendientes(exp: dict) -> list[dict]:
    """Nacimientos que no entregaron: vivos o interrumpidos."""
    return [n for n in nacimientos(exp) if n.get("estado") in ("vivo", "interrumpido")]


def _g2_reabierto_por_correctiva(exp: dict) -> bool:
    """L4: `tako correctiva` reabre G2 y deja el expediente en `en_curso` para que nazca el Constructor: ese
    pendiente espera a la próxima solicitud de G2 (`tako gate g2 solicitar`), no frena los nacimientos."""
    if exp.get("estado") not in ("en_curso", "verificando"):
        return False
    regs = [r for r in exp.get("aprobaciones") or [] if r.get("objeto") == "g2"]
    return bool(regs) and regs[-1].get("decision") == "reabierta" and str(regs[-1].get("motivo") or "").startswith("correctiva")


def _g2_sin_pedido_en_verificando(exp: dict) -> bool:
    """Ensayo 9 (rc.8): en `verificando`, un G2 marcado pendiente (`tako gate g2 pendiente`) sin solicitud
    abierta no tiene nada que la persona pueda contestar: G2 se pide con el cierre completo. Si frenara los
    nacimientos, el Liberador no podría hacer el empaque y nadie podría pedir G2."""
    if exp.get("estado") != "verificando":
        return False
    regs = [r for r in exp.get("aprobaciones") or [] if r.get("objeto") == "g2"]
    return not regs or regs[-1].get("decision") != "solicitada"


def sin_pedido(exp: dict, gate: str) -> bool:
    """El gate figura pendiente pero no hay una solicitud abierta: la persona no tiene nada registrado que aprobar."""
    regs = [r for r in exp.get("aprobaciones") or [] if r.get("objeto") == gate]
    return not regs or regs[-1].get("decision") != "solicitada"


def esperar_gate(exp: dict, gate: str) -> str:
    """Texto de ESPERAR para un gate pendiente. Ensayo 11 (rc.9): Control marcó `gate g0 pendiente` en vez de
    pedirlo y esperó turnos enteros a una aprobación que nadie tenía registrada."""
    if sin_pedido(exp, gate):
        return (f"ESPERAR gate {gate}: no hay pedido registrado. Corré `tako gate {gate} solicitar` para que la "
                "persona vea qué aprueba; después repetí la pregunta, no avanzar")
    return f"ESPERAR gate {gate}: repetir la pregunta del gate, no avanzar"


def gate_pendiente(exp: dict) -> str | None:
    for nombre in ("g0", "g1", "g2"):
        if (exp.get("gates") or {}).get(nombre) == "pendiente":
            if nombre == "g2" and (_g2_reabierto_por_correctiva(exp) or _g2_sin_pedido_en_verificando(exp)):
                continue
            return nombre
    return None


def _activo(ctx: Ctx, ses: dict) -> dict | None:
    id_ = ses.get("expediente_activo")
    if not id_ or not existe_expediente(ctx, str(id_)):
        return None
    try:
        return cargar_expediente(ctx, str(id_))
    except TakoError:
        return None


def _vista(ses: dict) -> str:
    nac = ses.get("nacimiento") or {}
    lineas = [
        "# sesión",
        "",
        f"ultimo_checkpoint  {ses.get('ultimo_checkpoint') or '-'}",
        f"motivo             {ses.get('motivo') or '-'}",
        f"expediente_activo  {ses.get('expediente_activo') or '-'}",
        f"ciclo / turno      {ses.get('ciclo') or '-'} / {ses.get('turno') or '-'}",
        f"paso_actual        {ses.get('paso_actual') or '-'}",
    ]
    if nac:
        lineas.append(
            f"nacimiento         {nac.get('id')} {nac.get('rol')} "
            f"{nac.get('tarea') or '-'} {nac.get('estado')}"
        )
    else:
        lineas.append("nacimiento         -")
    lineas.append(f"proximo            {ses.get('proximo') or '-'}")
    lineas.append("")
    lineas.append("## bitácora")
    bit = ses.get("bitacora") or {}
    for linea in bit.get("paso") or []:
        lineas.append(f"- QUÉ PASÓ: {linea}")
    for linea in bit.get("quedo") or []:
        lineas.append(f"- QUÉ QUEDÓ: {linea}")
    if bit.get("siguiente"):
        lineas.append(f"- SIGUIENTE: {bit.get('siguiente')}")
    lineas.append("")
    lineas.append("## locks")
    locks = ses.get("locks") or []
    if locks:
        for lk in locks:
            lineas.append(f"- {lk.get('tarea')} {lk.get('modo')} {lk.get('path')}")
    else:
        lineas.append("-")
    lineas.append("")
    lineas.append("## tokens por área (totales; el ledger está en el expediente)")
    areas = ses.get("tokens_por_area") or {}
    if areas:
        for area, bucket in areas.items():
            lineas.append(
                f"- {area}: {bucket.get('total', 0)} (desconocidos {bucket.get('desconocidos', 0)})"
            )
    else:
        lineas.append("-")
    return "\n".join(lineas) + "\n"


def tomar_foto(ctx: Ctx, motivo: str) -> dict:
    """Escribe sesion.json + sesion.md. No toca el expediente."""
    ses = cargar_sesion(ctx)
    exp = _activo(ctx, ses)
    ses["ultimo_checkpoint"] = ahora()
    ses["motivo"] = motivo
    if exp is not None and exp.get("estado") not in TERMINALES:
        etapa, razon = proxima(exp)
        ses["ciclo"] = exp.get("ciclo")
        ses["turno"] = exp.get("turno")
        ses["paso_actual"] = exp.get("paso_actual")
        ses["nacimiento"] = exp.get("nacimiento")
        ses["bitacora"] = exp.get("bitacora")
        ses["locks"] = exp.get("locks") or []
        ses["proximo"] = f"{etapa}: {razon}"
        ses["tokens_por_area"] = (exp.get("tokens") or {}).get("por_area") or {}
    else:
        for campo in ("ciclo", "turno", "paso_actual", "nacimiento", "bitacora", "proximo"):
            ses[campo] = None
        ses["locks"] = []
        ses["tokens_por_area"] = {}
    guardar_sesion(ctx, ses)
    guardar_texto(ctx.home / "sesion.md", _vista(ses))
    return ses


def _solo_falta_la_persona(ctx: Ctx) -> bool:
    """N9-66 (corrida 30): si todo lo abierto está en pendiente_despliegue, lo que falta es de la persona (runbook y
    `tako hecha --probado`). Un HALT ahí solo hacía que el tablero pidiera `tako restart`."""
    from takolib.store import listar_expedientes

    abiertos = [e for e in listar_expedientes(ctx) if e.get("estado") not in TERMINALES]
    return bool(abiertos) and all(e.get("estado") == "pendiente_despliegue" for e in abiertos)


def checkpoint(ctx: Ctx, motivo: str, forzar: bool = False) -> str:
    if motivo not in MOTIVOS:
        raise TakoError(f"motivo inválido ({motivo}): {' | '.join(MOTIVOS)}.")
    ses = cargar_sesion(ctx)
    exp = _activo(ctx, ses)
    abierto = exp is not None and exp.get("estado") not in TERMINALES
    if abierto and motivo in MOTIVOS_HALT and vivos(exp) and not forzar:
        ids = ", ".join(f"{n.get('id')} {n.get('rol')}" for n in vivos(exp))
        raise TakoError(
            f"hay nacimiento vivo ({ids}): esperá su contrato y `tako cerrar` antes del corte, "
            f"o `tako checkpoint --motivo {motivo} --forzar` si la sesión se muere igual."
        )
    if abierto and motivo in MOTIVOS_HALT:
        cambio = False
        for nac in vivos(exp):
            nac["estado"] = "interrumpido"
            cambio = True
        if cambio:
            guardar_expediente(ctx, exp)
    if abierto and motivo == "etapa":
        # El índice se rehace al cierre de etapa, no en cada heartbeat.
        try:
            from takolib.memoria import reindexar, reindexar_lecciones

            reindexar(ctx, exp)
            reindexar_lecciones(ctx)
        except Exception:
            pass
    if motivo == "etapa" and (ctx.home / "mapa" / "mapa.json").is_file():
        # El mapa es índice: se refresca (incremental por sha1) al cerrar etapa, no en cada turno.
        try:
            from takolib import mapa

            mapa.construir(ctx)
        except Exception:
            pass
    ses = tomar_foto(ctx, motivo)
    if exp is not None:  # el sesion.md nuevo viaja como TAKO-CHECKPOINT en el próximo envío (no-op sin Jira)
        from takolib import jira

        jira.encolar(ctx, exp["id"])
    if motivo in MOTIVOS_HALT and abierto and not _solo_falta_la_persona(ctx):
        guardar_texto(path_halt(ctx), f"{motivo} {ses['ultimo_checkpoint']}\n")
        return "CHECKPOINT HECHO. Al volver: /DEV-RESTART"
    activo = ses.get("expediente_activo") or "-"
    return f"CHECKPOINT {motivo} {activo} paso {ses.get('paso_actual') or '-'}"


def _artefacto_nuevo(ctx: Ctx, exp: dict, nac: dict) -> str | None:
    """Un archivo en artefactos/<exp>/ (no paquetes/), sin registrar y escrito después del inicio del nacimiento."""
    from datetime import datetime

    carpeta = ctx.home / "artefactos" / exp["id"]
    try:
        inicio = datetime.fromisoformat(str(nac.get("T")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None
    if not carpeta.is_dir():
        return None
    # ponytail: con dos paralelos vivos el primero que escribió cuenta para los dos; atar artefacto↔T si molesta.
    registrados = set((exp.get("artefactos") or {}).values())
    propio = carpeta / f"{nac.get('id')}-{nac.get('rol')}.md"  # el ESCRIBI del paquete
    candidatos = [propio] if propio.is_file() else sorted(carpeta.rglob("*"))
    for p in candidatos:
        if not p.is_file() or "paquetes" in p.relative_to(carpeta).parts:
            continue
        rel = p.relative_to(ctx.project).as_posix()
        if rel in registrados or p.stat().st_mtime < inicio:
            continue
        if p != propio and not _es_contrato_de(p, str(nac.get("rol") or "")):
            continue  # N9-13: el informe del Constructor que el Verificador leía no es la salida del Verificador
        return rel
    return None


def _es_contrato_de(p: Path, rol: str) -> bool:
    from takolib import contratos

    secciones = contratos.SECCIONES.get(rol)
    if not secciones:
        return False
    try:
        lineas = p.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return False
    return all(any(contratos._es_header(l, h) for l in lineas) for h in secciones)


def restart(ctx: Ctx, id_: str | None, seco: bool = False) -> tuple[str, dict]:
    """R-RETORMAR. Dice RENACER | SEGUIR | ESPERAR. No re-clasifica."""
    ses = cargar_sesion(ctx)
    if id_:
        exp = cargar_expediente(ctx, id_)
    else:
        exp = _activo(ctx, ses)
    if exp is None or exp.get("estado") in TERMINALES:
        from takolib.store import cargar_tablero

        filas = cargar_tablero(ctx).get("abiertos") or []
        abiertos = [fila.get("id") for fila in filas]
        if not seco and hay_halt(ctx):
            path_halt(ctx).unlink()
        if abiertos:
            texto = "NADA ACTIVO. Candidatos:\n" + "\n".join(
                f"- {f.get('id')} {f.get('estado') or '-'} ciclo {f.get('ciclo') or '-'}" for f in filas
            ) + "\nElegí con `tako restart ID`; no adivino."
        else:
            texto = "NADA: no hay expediente abierto."
        return texto, {"accion": "NADA", "abiertos": abiertos}

    if not seco:
        if hay_halt(ctx):
            path_halt(ctx).unlink()
        cambio = False
        for nac in vivos(exp):
            # La sesión que lo despachó murió: ese subagente no va a entregar.
            nac["estado"] = "interrumpido"
            cambio = True
        if cambio:
            guardar_expediente(ctx, exp)
        if id_ and ses.get("expediente_activo") != id_:
            ses["expediente_activo"] = id_
            guardar_sesion(ctx, ses)

    etapa, razon = proxima(exp)
    datos: dict = {
        "id": exp["id"],
        "estado": exp.get("estado"),
        "ciclo": exp.get("ciclo"),
        "paso_actual": exp.get("paso_actual"),
        "turno": exp.get("turno"),
    }
    # L6: la cabecera sale de `siguiente`; paso_actual y turno pueden ser de un nacimiento viejo.
    cabecera = f"RETOMO {exp['id']} etapa {etapa} estado {exp.get('estado') or '-'}"
    marca = f"CHECKPOINT {ses.get('ultimo_checkpoint') or 'sin checkpoint'} · {ses.get('motivo') or '-'}"
    gate = gate_pendiente(exp)
    colgados = [n for n in nacimientos(exp) if n.get("estado") in ("vivo", "interrumpido")]
    if exp.get("estado") == "bloqueada":
        pregunta = str(exp.get("bloqueo") or "").strip()
        if pregunta:
            accion = f"ESPERAR bloqueo: {pregunta}"
        else:
            accion = "ESPERAR pausa: seguir con `tako desbloquear`"
        datos["accion"] = "ESPERAR"
    elif gate:
        accion = esperar_gate(exp, gate)
        datos["accion"] = "ESPERAR"
    elif colgados:
        partes, renacer = [], False
        for nac in colgados:
            hecho = _artefacto_nuevo(ctx, exp, nac)
            if hecho:  # L6: el L2 ya entregó; renacerlo repite el trabajo
                partes.append(
                    f"CERRAR {nac.get('id')} {nac.get('rol')} {nac.get('tarea') or '-'}: ya escribió "
                    f"{hecho} → `tako cerrar --artefacto {_clave(nac)} --nacimiento {nac.get('id')} --archivo {hecho}` (no renacer)"
                )
            else:
                renacer = True
                partes.append(
                    f"RENACER {nac.get('rol')} {nac.get('tarea') or '-'} paso {nac.get('paso') or '-'} "
                    f"paquete {nac.get('paquete')}"
                )
        accion = "\n".join(partes)
        if renacer:
            accion += (
                "\n(mismo rol, misma T, mismo paquete: `tako nacer` con los mismos datos. "
                "La pieza de ese nacimiento no está hecha.)"
            )
        datos["accion"] = "RENACER" if renacer else "CERRAR"
        datos["nacimientos"] = colgados
    else:
        accion = f"SEGUIR {etapa}: {razon}"
        datos["accion"] = "SEGUIR"
        datos["etapa"] = etapa
    return "\n".join([cabecera, marca, accion]), datos


def contexto(ctx: Ctx, usado: float, limite: float) -> str:
    if limite <= 0:
        raise TakoError("--limit tiene que ser > 0.")
    ratio = usado / limite
    umbral = float(tope(ctx, "contexto"))
    if ratio >= umbral:
        return f"CONTEXTO {ratio:.0%} ≥ {umbral:.0%}. " + checkpoint(ctx, "tope_contexto", forzar=True)  # el tope corta aunque haya L2 vivo
    return f"CONTEXTO {ratio:.0%} < {umbral:.0%}. Seguir."


def heartbeat(ctx: Ctx, sesion: str | None = None) -> str:
    """Toca `heartbeat` y renueva los leases del nacimiento vivo de esta sesión. No reescribe sesion.md."""
    try:
        from takolib import locks

        locks.renovar(ctx, sesion or locks.sesion_explicita())
    except Exception:
        pass  # el heartbeat nunca falla por un lease
    ses = cargar_sesion(ctx)
    ses["heartbeat"] = ahora()
    guardar_sesion(ctx, ses)
    return f"heartbeat {ses['heartbeat']}"
