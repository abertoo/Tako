"""Traspaso (handshake) de un rol que llenó su contexto. Los oficios devuelven el texto; Control lo guarda acá."""

from __future__ import annotations

import re
import unicodedata

from takolib import checkpoint as cp
from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.modelo import ROLES
from takolib.store import guardar_expediente, tope
from takolib.util import guardar_texto, lineas_bitacora, rel_desde

SECCIONES = ("OBJETIVO", "HECHO", "PENDIENTE", "DECISIONES", "PROXIMO PASO", "COMO VERIFICAR")
TOPE_TRASPASOS = 5
SIN_EXPEDIENTE = "sin-expediente"

_CABECERA = re.compile(r"^# HANDSHAKE (\d+) \| (\S+) \| (\S+) \| (\S+)")


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def secciones_presentes(texto: str) -> set[str]:
    """Una sección es una línea que arranca con su nombre (con o sin `#`, `**` o `:`)."""
    halladas: set[str] = set()
    for linea in texto.splitlines():
        limpia = _sin_tildes(linea).lstrip("#*_ \t").upper()
        for nombre in SECCIONES:
            if limpia.startswith(nombre):
                resto = limpia[len(nombre):].strip("*_ \t")
                if resto == "" or resto.startswith(":"):
                    halladas.add(nombre)
    return halladas


def exigir_secciones(texto: str) -> None:
    faltan = [s for s in SECCIONES if s not in secciones_presentes(texto)]
    if faltan:
        raise TakoError(
            "handshake sin secciones: " + ", ".join(faltan) + f" (van las 6: {', '.join(SECCIONES)})."
        )


def _carpeta(ctx: Ctx):
    return ctx.home / "handshake"


def _meta(path) -> dict | None:
    try:
        primera = path.read_text(encoding="utf-8").splitlines()[0]
    except (OSError, IndexError):
        return None
    m = _CABECERA.match(primera)
    if not m:
        return None
    tarea = m.group(4)
    return {
        "n": int(m.group(1)), "exp": m.group(2), "rol": m.group(3),
        "tarea": None if tarea == "-" else tarea, "path": path,
    }


def listar_meta(ctx: Ctx, prefijo: str | None = None) -> list[dict]:
    carpeta = _carpeta(ctx)
    if not carpeta.is_dir():
        return []
    salida = []
    for path in sorted(carpeta.glob("*.md")):
        if prefijo is not None and not path.name.startswith(prefijo + "-"):
            continue
        meta = _meta(path)
        if meta:
            salida.append(meta)
    return sorted(salida, key=lambda m: (m["exp"], m["n"]))


def _correlativo(ctx: Ctx, prefijo: str) -> int:
    mayor = 0
    carpeta = _carpeta(ctx)
    if carpeta.is_dir():
        for path in carpeta.glob(f"{prefijo}-*.md"):
            m = re.fullmatch(rf"{re.escape(prefijo)}-(\d+)", path.stem)
            if m:
                mayor = max(mayor, int(m.group(1)))
    return mayor + 1


def _linea_bitacora(ctx: Ctx, exp: dict, texto: str) -> None:
    bit = exp.get("bitacora") or {"paso": [], "quedo": [], "siguiente": ""}
    paso = list(bit.get("paso") or []) + [texto]
    limite = int(tope(ctx, "bitacora"))
    nueva = {"paso": paso, "quedo": list(bit.get("quedo") or []), "siguiente": bit.get("siguiente") or ""}
    while len(nueva["paso"]) > 1 and lineas_bitacora(nueva) > limite:
        nueva["paso"].pop(0)  # lo más viejo cede su lugar
    exp["bitacora"] = nueva


def guardar(ctx: Ctx, exp: dict | None, rol: str, tarea: str | None, texto: str) -> str:
    if rol not in ROLES + ("control",):
        raise TakoError(f"rol inválido ({rol}): {' | '.join(ROLES)} | control.")
    exigir_secciones(texto)
    prefijo = exp["id"] if exp else SIN_EXPEDIENTE
    previos = [m for m in listar_meta(ctx, prefijo) if m["rol"] == rol and m["tarea"] == (tarea or None)]
    if len(previos) >= TOPE_TRASPASOS:
        raise TakoError(
            f"tope de {TOPE_TRASPASOS} traspasos para {rol} {tarea or '-'}: R-BLOQUEAR al usuario "
            "(la pieza no cabe en un contexto: hay que partirla)."
        )
    n = _correlativo(ctx, prefijo)
    destino = _carpeta(ctx) / f"{prefijo}-{n}.md"
    cabecera = f"# HANDSHAKE {n} | {prefijo} | {rol} | {tarea or '-'}\n\n"
    guardar_texto(destino, cabecera + texto.strip() + "\n")
    rel = rel_desde(ctx.project, destino)
    if exp is not None:
        exp.setdefault("artefactos", {})[f"handshake-{n}"] = rel
        for nac in cp.vivos(exp):
            if nac.get("rol") == rol and (tarea is None or nac.get("tarea") in (tarea, None)):
                nac["estado"] = "interrumpido"
        _linea_bitacora(ctx, exp, f"handshake {n} de {rol} {tarea or '-'}")
        guardar_expediente(ctx, exp)
        cp.tomar_foto(ctx, "manual")
    if rol == "control":
        return f"HANDSHAKE {n} → {rel}. `tako checkpoint --motivo contexto` y seguí en sesión nueva con /DEV-RESTART"
    return f"HANDSHAKE {n} → {rel}. Renacé {rol} con --lee {rel}"


def texto_listado(ctx: Ctx) -> tuple[str, list[dict]]:
    filas = listar_meta(ctx)
    datos = [
        {"id": f"{m['exp']}-{m['n']}", "rol": m["rol"], "tarea": m["tarea"],
         "path": rel_desde(ctx.project, m["path"])}
        for m in filas
    ]
    if not datos:
        return "sin traspasos", datos
    return "\n".join(f"{d['id']} {d['rol']} {d['tarea'] or '-'} {d['path']}" for d in datos), datos
