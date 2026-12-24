"""Registro de perfiles del repo. Un rol es una responsabilidad fija; un perfil es ese rol especializado en este repo, con
versiones y motivo. Los ocho roles base siempre existen y no se editan; lo demás se registra acá, sin tocar el plugin.

Un perfil precisa el cómo. Permisos, alcance y contrato son los de su rol: los hooks miran el rol, no el perfil.
"""

from __future__ import annotations

import hashlib
import re

from takolib import constitucion
from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.modelo import ROLES
from takolib.util import ahora, cargar_json, guardar_json, guardar_texto

ARCHIVO = "perfiles.json"
TOPE_CARACTERES = 12000
_ID = re.compile(r"[a-z][a-z0-9-]{1,39}")


def cargar(ctx: Ctx) -> dict:
    path = ctx.home / ARCHIVO
    try:
        dato = cargar_json(path) if path.is_file() else {}
    except (OSError, ValueError):
        dato = {}
    perfiles = dato.get("perfiles") if isinstance(dato, dict) else None
    return {"esquema": 1, "perfiles": perfiles if isinstance(perfiles, dict) else {}}


def _guardar(ctx: Ctx, doc: dict) -> None:
    guardar_json(ctx.home / ARCHIVO, doc)


def asegurar_base(ctx: Ctx) -> None:
    """Agrega los perfiles base que falten. No toca los que ya están."""
    doc = cargar(ctx)
    faltan = [r for r in ROLES if r not in doc["perfiles"]]
    for rol in faltan:
        doc["perfiles"][rol] = {"rol": rol, "version": 1, "estado": "activo", "origen": "base"}
    if faltan:
        _guardar(ctx, doc)


def falta(ctx: Ctx) -> list[str]:
    perfiles = cargar(ctx)["perfiles"]
    return [r for r in ROLES if (perfiles.get(r) or {}).get("rol") != r]


def _ruta(ctx: Ctx, id_: str, version: int):
    return ctx.home / "perfiles" / id_ / f"v{version}.md"


def _digest(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


def _propio(ctx: Ctx, id_: str) -> dict:
    p = cargar(ctx)["perfiles"].get(id_)
    if not isinstance(p, dict) and id_ not in ROLES:
        raise TakoError(f"no existe el perfil {id_}: `tako perfiles` los lista.")
    if id_ in ROLES or p.get("origen") == "base":
        raise TakoError(f"{id_} es un rol base: no se edita. Creá un perfil con `tako perfiles crear ID --rol {id_} …`.")
    return p


def contenido(ctx: Ctx, id_: str, version: int | None = None) -> str:
    p = _propio(ctx, id_)
    v = int(version or p["version"])
    path = _ruta(ctx, id_, v)
    if not path.is_file():
        raise TakoError(f"falta {id_} v{v} ({path.name}): restauralo de Git.")
    texto = path.read_text(encoding="utf-8")
    esperado = next((h["digest"] for h in p["historial"] if h["version"] == v), None)
    if esperado != _digest(texto):
        raise TakoError(f"{id_} v{v} cambió por fuera de Tako: una versión publicada no se edita. Usá `tako perfiles actualizar`.")
    return texto


def _revisar(texto: str) -> str:
    limpio = texto.strip() + "\n"
    if len(limpio) < 3 or len(limpio) > TOPE_CARACTERES:
        raise TakoError(f"el perfil tiene que tener contenido y no pasar de {TOPE_CARACTERES} caracteres.")
    mal = constitucion.violacion(limpio)
    if mal:
        raise TakoError(f"un perfil no puede {mal}: eso lo fijan el rol, el contrato y los gates.")
    return limpio


def publicar(ctx: Ctx, id_: str, rol: str | None, texto: str, motivo: str, **extra) -> str:
    """Crea el perfil (con `rol`) o le publica una versión nueva. Cada versión es un archivo que no se vuelve a tocar."""
    if rol is not None and rol not in ROLES:
        raise TakoError(f"rol inválido ({rol}): {' | '.join(ROLES)}.")
    doc = cargar(ctx)
    if rol is not None:
        if not _ID.fullmatch(id_):
            raise TakoError(f"nombre de perfil inválido ({id_}): minúsculas, números y guiones.")
        if id_ in doc["perfiles"]:
            raise TakoError(f"ya existe {id_}: `tako perfiles actualizar {id_} …`.")
        p = {"rol": rol, "version": 0, "estado": "activo", "origen": "repo", "historial": []}
    else:
        _propio(ctx, id_)
        p = doc["perfiles"][id_]
        if p["estado"] == "revocado":
            raise TakoError(f"{id_} está revocado: no se reactiva. Creá otro.")
    texto = _revisar(texto)
    v = int(p["version"]) + 1
    guardar_texto(_ruta(ctx, id_, v), texto)
    p["historial"].append({"version": v, "cuando": ahora(), "motivo": motivo, "digest": _digest(texto)})
    p.update(version=v, estado="activo", **extra)
    doc["perfiles"][id_] = p
    _guardar(ctx, doc)
    return f"{id_} v{v} ({p['rol']})"


def volver(ctx: Ctx, id_: str, version: int, motivo: str) -> str:
    """Vuelve al contenido de una versión anterior publicándolo como una nueva: la numeración nunca retrocede."""
    return publicar(ctx, id_, None, contenido(ctx, id_, version), f"vuelve a v{version}: {motivo}")


def retirar(ctx: Ctx, id_: str, motivo: str, revocar: bool) -> str:
    _propio(ctx, id_)
    doc = cargar(ctx)
    p = doc["perfiles"][id_]
    p["estado"] = "revocado" if revocar else "retirado"
    p["historial"].append({"version": p["version"], "cuando": ahora(), "motivo": motivo, "digest": p["historial"][-1]["digest"],
                           "accion": p["estado"]})
    _guardar(ctx, doc)
    return f"{id_} {p['estado']}" + (": lo que estaba corriendo con él se frena" if revocar else ": no nace nadie más con él")


def fusionar(ctx: Ctx, ids: list[str], en: str, motivo: str) -> str:
    roles = {_propio(ctx, i)["rol"] for i in ids}
    if len(ids) < 2 or len(roles) != 1:
        raise TakoError("se fusionan dos o más perfiles del mismo rol.")
    texto = "\n\n".join(f"## De {i}\n\n{contenido(ctx, i).strip()}" for i in ids)
    salida = publicar(ctx, en, roles.pop(), texto, motivo, fusiona=ids)
    for i in ids:
        retirar(ctx, i, f"fusionado en {en}: {motivo}", False)
    return salida


def para_nacer(ctx: Ctx, id_: str | None, rol: str) -> dict | None:
    """Perfil fijado para un nacimiento. None si nace con el rol base."""
    if not id_ or id_ == rol:
        return None
    p = _propio(ctx, id_)
    if p["rol"] != rol:
        raise TakoError(f"{id_} es de {p['rol']}, no de {rol}: un perfil no cambia de rol.")
    if p["estado"] != "activo":
        raise TakoError(f"{id_} está {p['estado']}: elegí otro (`tako perfiles`).")
    return {"id": id_, "version": int(p["version"]), "texto": contenido(ctx, id_)}


def revocado(ctx: Ctx, nac: dict | None) -> str | None:
    """Motivo si el nacimiento corre con un perfil revocado después de nacer."""
    id_ = (nac or {}).get("perfil")
    p = cargar(ctx)["perfiles"].get(id_) if id_ else None
    if isinstance(p, dict) and p.get("estado") == "revocado":
        return f"el perfil {id_} fue revocado ({p['historial'][-1]['motivo']}): devolvé BLOQUEO"
    return None


def texto(ctx: Ctx, id_: str | None = None) -> str:
    if id_ is None:
        filas = sorted(cargar(ctx)["perfiles"].items(), key=lambda x: (x[1].get("rol") or "", x[0]))
        return "\n".join(f"{n} · {p.get('rol')} · v{p.get('version')} · {p.get('estado')}" + ("" if p.get("origen") == "base" else " · del repo")
                         for n, p in filas) or "sin perfiles: `tako init`"
    p = _propio(ctx, id_)
    lineas, previo = [f"{id_} · {p['rol']} · v{p['version']} · {p['estado']}"], None
    for h in p["historial"]:
        paso = h.get("accion") or (f"v{previo} → v{h['version']}" if previo else f"v{h['version']}")
        lineas.append(f"  {h['cuando']} {paso}: {h['motivo']}")
        previo = h["version"]
    return "\n".join(lineas) + "\n\n" + contenido(ctx, id_)
