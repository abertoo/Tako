"""Del runtime al ledger: qué transcripts hay, a quién se atribuye cada uno y cuándo se importan.

Los hooks llaman a `medir` al terminar cada turno y cada subagente. Un proceso cortado no avisa: por eso se anota el
transcript al empezar la sesión y `ponerse_al_dia` importa lo que haya quedado sin leer. Importar dos veces no suma dos
veces (contabilidad deduplica por mensaje).
"""

from __future__ import annotations

from pathlib import Path

from takolib import contabilidad, runtimes
from takolib.ctx import Ctx
from takolib.util import ahora, cargar_json, guardar_json

ACTIVIDAD = {"control": "coordinacion", "verificador": "testing", "guardian": "testing"}  # los demás oficios ejecutan
TOPE_SESIONES = 200


def _ruta(ctx: Ctx) -> Path:
    return ctx.home / ".tako" / "transcripts.json"


def _vistos(ctx: Ctx) -> dict:
    try:
        d = cargar_json(_ruta(ctx))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def anotar(ctx: Ctx, data: dict) -> None:
    """Recuerda dónde escribe esta sesión y para quién trabaja. Queda en .tako/, que no va a Git."""
    sesion, ruta = str(data.get("session_id") or ""), data.get("transcript_path")
    if not sesion or not isinstance(ruta, str) or not ruta or data.get("agent_id"):
        return
    vistos = _vistos(ctx)
    if (vistos.get(sesion) or {}).get("ruta") == ruta:
        return
    vistos[sesion] = {"ruta": ruta, "runtime": data.get("_runtime") or runtimes.CLAUDE, "desde": ahora()}
    if data.get("_nacimiento"):
        contexto = _de_nacimiento(ctx, str(data["_expediente"]), str(data["_nacimiento"]))
        if contexto:
            vistos[sesion]["contexto"] = contexto
    guardar_json(_ruta(ctx), dict(list(vistos.items())[-TOPE_SESIONES:]))


def contexto_control(exp: dict | None) -> dict:
    """El hilo principal coordina. Sin expediente activo queda sin atribuir, y así se muestra."""
    base = {"rol": "control", "perfil": "control", "actividad": "coordinacion"}
    return {**base, "expediente": exp["id"]} if exp else base


def ejecucion_de(exp_id: str, nac_id: str) -> str:
    return f"{exp_id}/{nac_id}"


def contexto_nacimiento(exp: dict, nac: dict) -> dict:
    rol, cortes = str(nac.get("rol") or ""), int(nac.get("renacimientos") or 0)
    return {
        "expediente": exp["id"], "tarea": nac.get("tarea"), "rol": rol, "perfil": nac.get("perfil") or rol,
        "perfil_version": str(nac.get("perfil_version") or "1"), "ejecucion": ejecucion_de(exp["id"], str(nac.get("id"))),
        "modelo_solicitado": (nac.get("modelo_lock") or {}).get("modelo"), "intento": cortes + 1,
        "actividad": "recuperacion" if cortes else ACTIVIDAD.get(rol, "ejecucion"),
    }


def contexto_agentes(ctx: Ctx) -> dict[str, dict]:
    """agentId → atribución. La fija el hook que vincula al agente con su nacimiento (`_vincular`), así sigue valiendo
    aunque después el expediente avance o el agente se haya cortado."""
    from takolib.store import cargar_sesion

    return {a: v["contexto"] for a, v in (cargar_sesion(ctx).get("agentes") or {}).items()
            if isinstance(v, dict) and isinstance(v.get("contexto"), dict)}


def _de_nacimiento(ctx: Ctx, exp_id: str, nac_id: str) -> dict | None:
    from takolib import checkpoint as cp
    from takolib.store import cargar_expediente, existe_expediente

    if not existe_expediente(ctx, exp_id):
        return None
    exp = cargar_expediente(ctx, exp_id)
    nac = next((n for n in cp.nacimientos(exp) if n.get("id") == nac_id), None)
    return contexto_nacimiento(exp, nac) if nac else None


def medir(ctx: Ctx, ruta: str | Path, *, runtime: str = runtimes.CLAUDE, sesion: str = "", contexto: dict | None = None,
          busy_ms: int = 1500) -> dict | None:
    """Importa lo nuevo de una sesión y de sus subagentes. La atribución sale del contexto dado, de lo que se anotó al
    empezar la sesión o, si no hay, de que es el hilo de Control."""
    from takolib.store import activo_abierto

    if not Path(ruta).is_file():
        return None
    contexto = contexto or (_vistos(ctx).get(sesion) or {}).get("contexto") or contexto_control(activo_abierto(ctx))
    if runtime == runtimes.CODEX:
        return contabilidad.importar_codex(ctx.home, ruta, contexto, busy_ms=busy_ms)
    return contabilidad.importar_claude(ctx.home, ruta, contexto, subagentes=True, contexto_agentes=contexto_agentes(ctx), busy_ms=busy_ms)


def ponerse_al_dia(ctx: Ctx) -> int:
    """Importa lo pendiente de toda sesión conocida de este repo. Devuelve cuántas observaciones nuevas hubo."""
    nuevas = 0
    for sesion, v in _vistos(ctx).items():
        if isinstance(v, dict):
            nuevas += (medir(ctx, str(v.get("ruta") or ""), runtime=str(v.get("runtime") or runtimes.CLAUDE), sesion=sesion,
                             busy_ms=30000) or {}).get("nuevas", 0)
    return nuevas
