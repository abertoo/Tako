"""Especialistas y skills elegidos en ESTE repo. La decisión se guarda acá y no en el HOME: elegir en un proyecto no
decide por otro (AUD-06). Estar instalada, elegida y disponible son cosas distintas, y cada una tiene su evidencia."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.util import ahora, cargar_json, guardar_json

ARCHIVO = "capacidades.json"
_NOMBRE = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
_IGNORAR = {".git", "__pycache__", "node_modules", ".DS_Store"}


def cargar(ctx: Ctx) -> dict:
    """{"esquema", "decidido", "seleccion": {nombre: {...}}}. `decidido` es None si nadie eligió todavía."""
    path = ctx.home / ARCHIVO
    try:
        dato = cargar_json(path) if path.is_file() else {}
    except (OSError, ValueError):
        dato = {}
    dato = dato if isinstance(dato, dict) else {}
    sel = dato.get("seleccion")
    return {"esquema": 1, "decidido": dato.get("decidido"), "seleccion": sel if isinstance(sel, dict) else {}}


def digest_dir(raiz: Path) -> str:
    """sha256 de rutas y bytes de toda la carpeta (o del archivo). Cambia si cambia cualquier archivo."""
    h = hashlib.sha256()
    archivos = [raiz] if raiz.is_file() else sorted(
        (p for p in raiz.rglob("*") if p.is_file() and not _IGNORAR & set(p.relative_to(raiz).parts)),
        key=lambda p: p.relative_to(raiz).as_posix())
    for p in archivos:
        rel = p.name if p == raiz else p.relative_to(raiz).as_posix()
        datos = p.read_bytes()
        h.update(f"{rel}\0{len(datos)}\0".encode("utf-8"))
        h.update(datos)
    return h.hexdigest()


def _tipo(nombre: str) -> str:
    from takolib.externos import CATALOGO

    return next((t for t, _ in CATALOGO[nombre]["detectar"]), "skill")


def comprobar(ctx: Ctx, nombre: str, item: dict) -> tuple[str, str]:
    """(estado, detalle) con trabajo real: corre el ejecutable o lee la skill. La llama el alta, no la compuerta."""
    from takolib import externos

    if item.get("origen") == "local":
        return _comprobar_local(nombre, item)
    instalada = externos.estado_skill(ctx, item)
    if instalada:
        return instalada
    if externos.CATALOGO[nombre]["modo"] == "herramienta":
        return externos.estado_herramienta(nombre)
    hallados = ", ".join(externos._checks_ok(nombre))
    if hallados:  # la puso la persona por su cuenta: sirve como opcional, pero nadie fijó su versión ni la escaneó
        return "sin_fijar", f"{hallados}: no la instaló Tako, sin versión ni escaneo"
    return "ausente", f"{nombre} no está instalada"


def _comprobar_local(nombre: str, item: dict) -> tuple[str, str]:
    from takolib import externos

    ruta = Path(str(item.get("ruta") or ""))
    if not (ruta / "SKILL.md").is_file():
        return "ausente", f"no hay SKILL.md en {ruta.name}/"
    if externos.estado_herramienta("skillspector")[0] != "verificada":
        return "sin_validar", "falta skillspector, en su versión fijada, para escanearla"
    salida = externos.home_usuario() / "escaneos" / "locales" / f"{item['digest'][:16]}.json"
    salida.parent.mkdir(parents=True, exist_ok=True)
    try:
        reporte = externos._escanear_unidad(ruta, salida)
        if reporte is None:
            return "sin_validar", "el escáner no dio un reporte"
        veredicto, score = externos._juzgar(reporte, False)
    except TakoError as e:
        return "rechazada", e.message
    return "presente", f"escaneo {veredicto} (score {score:g})"


def decidir(ctx: Ctx, aceptar: list[str], obligatorias: list[str], agregar: list[str]) -> dict:
    """Guarda la selección del repo. `aceptar` es la lista completa del catálogo que se quiere usar; el resto queda
    rechazado y no se vuelve a preguntar. `agregar` son pares nombre=ruta de skills locales, que no se modifican."""
    from takolib import externos
    from takolib.externos import CATALOGO

    desconocidas = [n for n in aceptar if n not in CATALOGO]
    if desconocidas:
        raise TakoError(f"especialista desconocido ({', '.join(desconocidas)}): {', '.join(CATALOGO)}. Una skill tuya va "
                        "con --agregar nombre=RUTA.")
    previa = cargar(ctx)
    sel: dict = {n: v for n, v in previa["seleccion"].items() if isinstance(v, dict) and v.get("origen") == "local"}
    for n in CATALOGO:
        antes = previa["seleccion"].get(n) or {}
        sel[n] = {"origen": "catalogo", "decision": "aceptada" if n in aceptar else "rechazada",
                  "procedencia": CATALOGO[n].get("repo") or "", "tipo": _tipo(n)}
        if antes.get("instalacion"):
            if n in aceptar:
                sel[n]["instalacion"] = antes["instalacion"]
            else:
                externos.quitar(ctx, antes)  # si siguiera en su carpeta, el runtime la cargaría igual
    for par in agregar:
        nombre, _, ruta = par.partition("=")
        nombre, carpeta = nombre.strip().casefold(), Path(ruta.strip()).expanduser()
        carpeta = carpeta if carpeta.is_absolute() else (Path.cwd() / carpeta)
        if not _NOMBRE.fullmatch(nombre) or nombre in CATALOGO:
            raise TakoError(f"nombre inválido o ya usado en el catálogo ({nombre}): minúsculas, números y guiones.")
        if not (carpeta / "SKILL.md").is_file():
            raise TakoError(f"--agregar {nombre}: no hay SKILL.md en {carpeta}.")
        sel[nombre] = {"origen": "local", "decision": "aceptada", "procedencia": "local", "tipo": "skill",
                       "ruta": str(carpeta.resolve()), "digest": digest_dir(carpeta)}
    for n in obligatorias:
        if (sel.get(n) or {}).get("decision") != "aceptada":
            raise TakoError(f"--obligatorias {n}: primero tiene que estar elegida en --capacidades o --agregar.")
    for n, item in sel.items():
        item["obligatoria"] = n in obligatorias
        if item["decision"] == "aceptada":
            item["comprobacion"] = dict(zip(("estado", "detalle"), comprobar(ctx, n, item)), cuando=ahora())
    doc = {"esquema": 1, "decidido": ahora(), "seleccion": sel}
    if previa["decidido"] and _sin_fechas(previa) == _sin_fechas(doc):
        return previa  # repetir la misma decisión no cambia el archivo
    guardar_json(ctx.home / ARCHIVO, doc)
    return doc


def _sin_fechas(doc: dict) -> dict:
    sel = {n: {**v, "comprobacion": {k: x for k, x in (v.get("comprobacion") or {}).items() if k != "cuando"}}
           for n, v in doc["seleccion"].items()}
    return sel


def anotar_instalacion(ctx: Ctx, nombre: str, instalacion: dict) -> None:
    doc = cargar(ctx)
    doc["seleccion"][nombre]["instalacion"] = instalacion
    guardar_json(ctx.home / ARCHIVO, doc)


def rechazar(ctx: Ctx, nombre: str) -> list[str]:
    """La saca de este repo. Devuelve las carpetas que no se borraron porque la persona las cambió."""
    from takolib import externos

    doc = cargar(ctx)
    item = doc["seleccion"].get(nombre) or {}
    if item.get("decision") != "aceptada":
        raise TakoError(f"{nombre} no está elegida en este repo.")
    if item.get("obligatoria"):
        raise TakoError(f"{nombre} es obligatoria en este repo: primero sacala de --obligatorias con `tako init`.")
    quedaron = externos.quitar(ctx, item)
    for clave in ("instalacion", "comprobacion"):
        item.pop(clave, None)
    item["decision"] = "rechazada"
    guardar_json(ctx.home / ARCHIVO, doc)
    return quedaron


def revisar(ctx: Ctx) -> None:
    """Vuelve a comprobar lo elegido (después de instalar o reparar)."""
    doc = cargar(ctx)
    if not doc["decidido"]:
        return
    cambio = False
    for n, item in doc["seleccion"].items():
        if item.get("decision") != "aceptada":
            continue
        nuevo = dict(zip(("estado", "detalle"), comprobar(ctx, n, item)))
        viejo = item.get("comprobacion") or {}
        if nuevo != {k: viejo.get(k) for k in nuevo}:
            item["comprobacion"] = {**nuevo, "cuando": ahora()}
            cambio = True
    if cambio:
        guardar_json(ctx.home / ARCHIVO, doc)


def _recibos(ctx: Ctx) -> dict:
    try:
        return cargar_json(ctx.home / ".tako" / "runtime.json").get("skills") or {}
    except (OSError, ValueError, AttributeError):
        return {}


def evaluar(ctx: Ctx) -> dict[str, dict]:
    """{nombre: {estado, detalle, obligatoria, habilitada}} de lo aceptado, sin ejecutar nada. Es lo que mira la compuerta."""
    from takolib import externos

    recibos, salida = _recibos(ctx), {}
    for n, item in cargar(ctx)["seleccion"].items():
        if item.get("decision") != "aceptada":
            continue
        comp = item.get("comprobacion") or {}
        est, det = str(comp.get("estado") or "sin_validar"), str(comp.get("detalle") or "sin comprobar")
        if item.get("origen") == "local" and est != "ausente":
            ruta = Path(str(item.get("ruta") or ""))
            if not ruta.is_dir():
                est, det = "ausente", "la carpeta ya no está"
            elif digest_dir(ruta) != item.get("digest"):
                est, det = "cambio", "cambió después de elegirla: revisala y volvé a agregarla"
        elif n in externos.CATALOGO:
            commit = (item.get("instalacion") or {}).get("commit") or externos.CATALOGO[n].get("commit")
            instalada = externos.estado_skill(ctx, item)
            if commit in externos.REVOCADAS.get(n, {}):
                est, det = "revocada", externos.REVOCADAS[n][commit]
            elif instalada:
                est, det = instalada
                if commit != externos.CATALOGO[n].get("commit"):
                    det += f"; hay otra versión fijada: `tako externos instalar {n}`"
            elif est in ("verificada", "sin_fijar") and not externos._checks_ok(n) and not (
                    externos.CATALOGO[n]["modo"] == "herramienta" and externos.hay_herramienta(n)):
                est, det = "ausente", "ya no está instalada"
        if est == "presente" and n in recibos:  # un archivo presente no prueba que el runtime la cargue
            est, det = "verificada", f"cargada por el runtime el {recibos[n]}"
        obligatoria = bool(item.get("obligatoria"))
        if est == "presente" and obligatoria:
            det += "; falta verla cargada en una sesión (invocala una vez)"
        salida[n] = {"estado": est, "detalle": det, "obligatoria": obligatoria,
                     "habilitada": est == "verificada" or (est in ("presente", "sin_fijar") and not obligatoria)}
    return salida


def texto(ctx: Ctx) -> str:
    doc = cargar(ctx)
    if not doc["decidido"]:
        return "sin decisión en este repo: `tako init --capacidades a,b|recomendadas|ninguna`."
    lineas = [f"{n}: {'obligatoria' if r['obligatoria'] else 'opcional'} · {r['estado']}"
              + ("" if r["habilitada"] else " · inhabilitada") + f" · {r['detalle']}" for n, r in evaluar(ctx).items()]
    no = [n for n, v in doc["seleccion"].items() if v.get("decision") == "rechazada"]
    if no:
        lineas.append("no se usan acá: " + ", ".join(no))
    return "\n".join(lineas) or "ninguna elegida"
