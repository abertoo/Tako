"""N9-06: el contrato que se cierra es el que escribió el oficio.

En la corrida ciega 7, Control reescribió con `sed -i` el informe del Verificador para que pasara el validador, y
`tako cerrar` lo aceptó: no tenía con qué compararlo. Los hooks ya vinculan cada agente con su nacimiento y su
transcript (ledger). Acá se lee el mensaje final de ese transcript y se coteja con el archivo que se cierra.

- Sin archivo y con transcript: el archivo se escribe desde el mensaje final (Control no copia a mano).
- Con archivo y con transcript: tiene que ser ese mensaje, salvo espacios, cercos de código y un preámbulo antes de
  la primera sección del contrato. Si no, se rechaza; `--forzar --motivo` lo deja pasar y queda en la auditoría.
- Sin transcript (un runtime sin hooks, una prueba): no hay cotejo, y el nacimiento lo dice (`procedencia`).
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path


def _textos_claude(d: dict) -> tuple[str | None, list[str]]:
    if d.get("type") != "assistant":
        return None, []
    m = d.get("message") if isinstance(d.get("message"), dict) else {}
    contenido = m.get("content") if isinstance(m.get("content"), list) else []
    textos = [str(c.get("text") or "") for c in contenido if isinstance(c, dict) and c.get("type") == "text"]
    return str(m.get("id") or d.get("uuid") or ""), textos


def _textos_codex(d: dict) -> tuple[str | None, list[str]]:
    p = d.get("payload") if isinstance(d.get("payload"), dict) else {}
    if d.get("type") != "response_item" or p.get("type") != "message" or p.get("role") != "assistant":
        return None, []
    contenido = p.get("content") if isinstance(p.get("content"), list) else []
    textos = [str(c.get("text") or "") for c in contenido if isinstance(c, dict) and c.get("type") in ("output_text", "text")]
    return str(d.get("timestamp") or id(d)), textos


def _handback(d: dict) -> str | None:
    """El mensaje de `SubagentHandback`: en Claude Code 2.1.358 el oficio entrega por esa herramienta, no con texto."""
    m = d.get("message") if isinstance(d.get("message"), dict) else {}
    if d.get("type") != "assistant" or not isinstance(m.get("content"), list):
        return None
    for c in reversed(m["content"]):
        if isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") == "SubagentHandback":
            msg = (c.get("input") or {}).get("message") if isinstance(c.get("input"), dict) else None
            return msg if isinstance(msg, str) and msg.strip() else None
    return None


def texto_final(ruta: str | Path, marcas: list[str] | None = None) -> str | None:
    """El último mensaje con texto del agente (Claude Code o rollout de Codex). Un mensaje partido en varias líneas
    con el mismo id se junta. None si el archivo no existe o no tiene texto."""
    p = Path(ruta)
    try:
        lineas = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    ultimo_id, ultimo, entrega = None, [], None
    for linea in lineas:
        try:
            d = json.loads(linea)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        hb = _handback(d)
        if hb is not None:  # la última entrega manda; un texto posterior solo la reemplaza si también es un contrato
            entrega, ultimo_id, ultimo = hb, None, []
            continue
        mid, textos = _textos_claude(d)
        if mid is None:
            mid, textos = _textos_codex(d)
        textos = [t for t in textos if t.strip()]
        if mid is None or not textos:
            continue
        if mid == ultimo_id:
            ultimo.extend(textos)
        else:
            ultimo_id, ultimo = mid, list(textos)
    final = "\n".join(ultimo) if ultimo else None
    if entrega is not None and not (final and marcas and es_contrato(final, marcas)):
        return entrega
    return final


def _clave_ruta(ruta: str, base: Path | None = None) -> str:
    p = Path(ruta)
    if not p.is_absolute() and base is not None:
        p = base / p
    return str(p).replace("\\", "/").rstrip("/").lower()


def escritos(ruta: str | Path, destino: Path, base: Path | None = None) -> list[str]:
    """Lo que el agente dejó en `destino` con Write y Edit, en orden: cada versión que tuvo el archivo por su mano.
    Un Edit sobre un archivo que el agente no escribió entero no se puede reconstruir y se ignora."""
    try:
        lineas = Path(ruta).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    objetivo = _clave_ruta(str(destino))
    versiones: list[str] = []
    actual: str | None = None
    for linea in lineas:
        try:
            d = json.loads(linea)
        except ValueError:
            continue
        m = d.get("message") if isinstance(d, dict) and isinstance(d.get("message"), dict) else {}
        if d.get("type") != "assistant" or not isinstance(m.get("content"), list):
            continue
        for c in m["content"]:
            if not isinstance(c, dict) or c.get("type") != "tool_use" or not isinstance(c.get("input"), dict):
                continue
            ent = c["input"]
            if _clave_ruta(str(ent.get("file_path") or ""), base) != objetivo:
                continue
            if c.get("name") == "Write" and isinstance(ent.get("content"), str):
                actual = ent["content"]
            elif c.get("name") in ("Edit", "MultiEdit") and actual is not None:
                cambios = ent.get("edits") if isinstance(ent.get("edits"), list) else [ent]
                for e in cambios:
                    viejo, nuevo = str(e.get("old_string") or ""), str(e.get("new_string") or "")
                    if viejo and viejo in actual:
                        actual = actual.replace(viejo, nuevo) if e.get("replace_all") else actual.replace(viejo, nuevo, 1)
            else:
                continue
            versiones.append(actual)
    return versiones


def es_contrato(texto: str, marcas: list[str]) -> bool:
    """Un mensaje final que no tiene ninguna sección ni veredicto («llegaste al límite», «escribí el contrato en…»)
    no es el contrato del oficio."""
    lineas = normalizar(texto)
    from takolib.handshake import es_traspaso

    if es_traspaso(texto):
        return False  # un traspaso tiene HECHO, como el contrato del Constructor, pero dice que no terminó
    for l in lineas:
        limpia = re.sub(r"^[#>*\s]+", "", l).strip().upper()
        if any(limpia.startswith(m.upper()) for m in marcas):
            return True
    return False


def _sin_cerco(texto: str) -> str:
    return re.sub(r"\A```[a-zA-Z]*\n(.*)\n```\s*\Z", r"\1", texto.strip(), flags=re.DOTALL)


def normalizar(texto: str) -> list[str]:
    """Líneas con contenido, sin espacios al final ni cercos de código: lo que no cambia el contrato."""
    return [l.rstrip() for l in _sin_cerco(texto).splitlines() if l.strip() and not re.fullmatch(r"\s*```[a-zA-Z]*\s*", l)]


def _desde_el_contrato(lineas: list[str], marcas: list[str]) -> list[str]:
    """Sin el preámbulo: desde la primera línea que es veredicto o sección del contrato."""
    for i, l in enumerate(lineas):
        limpia = re.sub(r"^[#>*\s]+", "", l).strip()
        if any(limpia.upper().startswith(m.upper()) for m in marcas):
            return lineas[i:]
    return lineas


def coincide(archivo: str, final: str, marcas: list[str]) -> bool:
    a, f = normalizar(archivo), normalizar(final)
    return a == f or a == _desde_el_contrato(f, marcas)


def contrato_desde(final: str, marcas: list[str]) -> str:
    return "\n".join(_desde_el_contrato(normalizar(final), marcas)) + "\n"


def sha(texto: str) -> str:
    return hashlib.sha256("\n".join(normalizar(texto)).encode("utf-8")).hexdigest()


def diferencias(archivo: str, final: str, tope: int = 3) -> list[str]:
    """Las primeras líneas del archivo que no están en el mensaje del oficio, para el error."""
    f = set(normalizar(final))
    fuera = [l for l in normalizar(archivo) if l not in f]
    faltan = [l for l in normalizar(final) if l not in set(normalizar(archivo))]
    salida = [f"+ {l[:80]}" for l in fuera[:tope]] + [f"- {l[:80]}" for l in faltan[:tope]]
    return salida


def marcas_de(rol: str, exp: dict | None = None) -> list[str]:
    from takolib import contratos

    marcas = list(contratos.SECCIONES.get(rol, [])) + list(contratos.VEREDICTOS.get(rol, []))
    if rol == "archivista":
        marcas += list(contratos.PROPUESTA)
    return marcas


_PAQUETE = re.compile(r"artefactos/([^/\s]+)/paquetes/(N-\d+)\.md")


def paquete_de(ruta: Path) -> tuple[str, str] | None:
    """(expediente, nacimiento) del paquete que nombra el primer mensaje del agente. None si no hay uno solo."""
    try:
        with ruta.open(encoding="utf-8", errors="replace") as fh:
            for linea in fh:
                try:
                    d = json.loads(linea)
                except ValueError:
                    continue
                if not isinstance(d, dict) or d.get("type") != "user":
                    continue
                c = (d.get("message") or {}).get("content")
                if isinstance(c, list):
                    c = " ".join(str(b.get("text") or "") for b in c if isinstance(b, dict))
                hallados = set(_PAQUETE.findall(str(c or "").replace("\\", "/")))
                return hallados.pop() if len(hallados) == 1 else None
    except OSError:
        return None
    return None


def nacimiento_del_paquete(exp: dict | None, paquete: str) -> str:
    """El nacimiento dueño de `paquetes/N-nnnn.md`. Al nacer comparten número; si después cambió el objetivo, el
    nacimiento conserva su id y trabaja con un paquete nuevo, de otro número."""
    from takolib.checkpoint import nacimientos

    for nac in nacimientos(exp) if exp else []:
        for x in (nac, *(nac.get("objetivos_previos") or [])):
            if str(x.get("paquete") or "").endswith(f"/{paquete}.md"):
                return str(nac.get("id"))
    return paquete


def transcripts(ses: dict, exp_id: str, nac_id: str, exp: dict | None = None) -> list[Path]:
    """Los transcripts de los agentes vinculados a este nacimiento por los hooks, del más viejo al más nuevo."""
    agentes = ses.get("agentes") if isinstance(ses.get("agentes"), dict) else {}
    existentes = []
    for v in agentes.values():
        if not isinstance(v, dict) or not v.get("transcript"):
            continue
        p = Path(str(v["transcript"]))
        if not p.is_file():
            continue
        # El paquete que recibió el agente manda sobre el vínculo de los hooks: SubagentStart y PostToolUse(Agent)
        # corren a la vez y con oficios en paralelo dejaban a cada agente en el nacimiento de al lado.
        real = paquete_de(p)
        if real is None:
            real = (v.get("expediente") or exp_id, v.get("nacimiento"))
        elif real[0] == exp_id:
            real = (exp_id, nacimiento_del_paquete(exp, real[1]))
        if real == (exp_id, nac_id):
            existentes.append(p)
    return sorted(existentes, key=lambda p: p.stat().st_mtime)


def cotejar(ctx, exp: dict, nac: dict, destino: Path, ses: dict) -> dict:
    """Decide de dónde sale el contrato del nacimiento. Devuelve {estado, ...}:

    - `escribir`: el archivo no existe y el último mensaje del oficio es su contrato (`texto`).
    - `coincide`: el archivo es lo que el oficio escribió o dijo (`origen`).
    - `distinto`: hay de qué cotejar y el archivo no coincide (`detalle`).
    - `sin_contrato`: el oficio tiene transcript pero no dejó contrato (lo cortaron antes).
    - `sin_cotejo`: no hay transcript ni sello (prueba, runtime sin hooks).
    """
    rol = str(nac.get("rol") or "")
    marcas = marcas_de(rol, exp)
    sello = (nac.get("despacho") or {}).get("contrato_sha") if isinstance(nac.get("despacho"), dict) else None
    existe = destino.is_file()
    actual = destino.read_text(encoding="utf-8") if existe else None
    if sello:
        if actual is None:
            return {"estado": "sin_contrato", "detalle": "el despacho guardó el contrato en otro archivo"}
        return {"estado": "coincide", "origen": "despacho"} if sha(actual) == sello else {
            "estado": "distinto", "detalle": "cambió después de que el despacho lo guardó"}
    rutas = transcripts(ses, str(exp.get("id")), str(nac.get("id")), exp)
    if not rutas:
        return {"estado": "sin_cotejo"}
    finales = [f for f in (texto_final(r, marcas) for r in rutas) if f and es_contrato(f, marcas)]
    hechos = [v for r in rutas for v in escritos(r, destino, ctx.project)]
    if actual is None:
        if finales:
            return {"estado": "escribir", "texto": contrato_desde(finales[-1], marcas), "origen": "mensaje final"}
        return {"estado": "sin_contrato", "detalle": "su último mensaje no es un contrato"}
    for v in reversed(hechos):
        if coincide(actual, v, marcas):
            return {"estado": "coincide", "origen": "escrito por el oficio"}
    for f in reversed(finales):
        if coincide(actual, f, marcas):
            return {"estado": "coincide", "origen": "mensaje final"}
    if not finales and not hechos:
        return {"estado": "sin_contrato", "detalle": "su último mensaje no es un contrato y no escribió este archivo"}
    ref = hechos[-1] if hechos else finales[-1]
    return {"estado": "distinto", "detalle": " | ".join(diferencias(actual, ref, 2))}
