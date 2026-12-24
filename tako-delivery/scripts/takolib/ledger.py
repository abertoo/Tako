"""Ledger de tokens (0.4, TA-LED, TA-NOR, TA-EXT): filas tipadas, fuentes que no se mezclan y extractor de transcript.

Las filas viven en el expediente (`exp["tokens"]["ledger"]`, que es un documento de state.db): se escriben dentro
de la transacción de `cerrar`/`tokens add`, así que no hace falta una tabla aparte. Este módulo no abre la base.

Fila: {cuando, etapa, area, nacimiento_id, modelo, in, out, cache_read, cache_creation, total, fuente, discrepante}.
`in`, `out` y los caches son enteros estrictos (sin bool, float ni negativos). `None` significa "no se midió" y se
guarda como null, distinto de 0. `total` = in + out + cache_read + cache_creation (los que están medidos).

Fuentes: medido_transcript, medido_hook, declarado_manual, desconocido, legacy. `medido` (0.3.2) se lee como legacy.
"""

from __future__ import annotations

import json
from pathlib import Path

from takolib.errores import TakoError
from takolib.util import ahora

FUENTES = ("medido_transcript", "medido_hook", "declarado_manual", "desconocido", "legacy")
FUENTES_MEDIDAS = ("medido_transcript", "medido_hook")
CAMPOS_USO = ("in", "out", "cache_read", "cache_creation")
GRUPOS = {
    "medido": ("medido_transcript", "medido_hook"),
    "declarado": ("declarado_manual",),
    "desconocido": ("desconocido",),
    "legacy": ("legacy",),
}


def entero(valor: object, nombre: str, nulo_ok: bool = True) -> int | None:
    """Entero estricto ≥ 0. Rechaza bool, float, str y negativos. None pasa solo si nulo_ok."""
    if valor is None:
        if nulo_ok:
            return None
        raise TakoError(f"{nombre} no puede faltar.")
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise TakoError(f"{nombre} tiene que ser un entero ≥ 0.")
    if valor < 0:
        raise TakoError(f"{nombre} tiene que ser un entero ≥ 0.")
    return valor


def normalizar_fuente(fuente: str | None) -> str:
    if fuente == "medido":  # 0.3.2
        return "legacy"
    if fuente not in FUENTES:
        raise TakoError(f"fuente inválida ({fuente}): {' | '.join(FUENTES)}.")
    return str(fuente)


def nueva_fila(
    *,
    etapa: str | None,
    area: str,
    nacimiento_id: str | None,
    fuente: str,
    entrada: object = None,
    salida: object = None,
    cache_read: object = None,
    cache_creation: object = None,
    modelo: str | None = None,
    discrepante: bool = False,
    cuando: str | None = None,
) -> dict:
    fuente = normalizar_fuente(fuente)
    valores = {
        "in": entero(entrada, "in"),
        "out": entero(salida, "out"),
        "cache_read": entero(cache_read, "cache_read"),
        "cache_creation": entero(cache_creation, "cache_creation"),
    }
    if fuente == "desconocido":
        valores = {k: None for k in valores}
        total = None
    else:
        if valores["in"] is None or valores["out"] is None:
            raise TakoError("in y out son obligatorios fuera de la fuente desconocido.")
        total = sum(v for v in valores.values() if v is not None)
    return {
        "cuando": cuando or ahora(),
        "etapa": etapa,
        "area": area,
        "nacimiento_id": nacimiento_id,
        "modelo": modelo if isinstance(modelo, str) and modelo else None,
        **valores,
        "total": total,
        "fuente": fuente,
        "discrepante": bool(discrepante),
    }


def _bucket_vacio() -> dict:
    return {"in": 0, "out": 0, "cache_read": 0, "cache_creation": 0, "total": 0, "filas": 0}


def sumar_fila(bucket: dict, fila: dict) -> None:
    """Suma una fila a un bucket {in, out, cache_read, cache_creation, total, filas}. Los None cuentan fila, no tokens."""
    for campo in CAMPOS_USO:
        bucket[campo] = int(bucket.get(campo) or 0) + int(fila.get(campo) or 0)
    bucket["total"] = int(bucket.get("total") or 0) + int(fila.get("total") or 0)
    bucket["filas"] = int(bucket.get("filas") or 0) + 1


def por_fuente_de(tokens: dict, fila: dict) -> None:
    """Acumula la fila en tokens["por_fuente"][fuente]. Sobrevive a la rotación del ledger caliente."""
    destino = tokens.setdefault("por_fuente", {})
    sumar_fila(destino.setdefault(fila["fuente"], _bucket_vacio()), fila)


def totales_por_fuente(tokens: dict) -> dict[str, dict]:
    """{grupo: bucket} con grupos medido|declarado|desconocido|legacy, sin mezclar. Un L0 de 0.3.2 sin
    `por_fuente` aporta todo su total como legacy."""
    por = tokens.get("por_fuente")
    salida = {g: _bucket_vacio() for g in GRUPOS}
    if not isinstance(por, dict) or not por:
        total = tokens.get("total") or {}
        if int(total.get("total") or 0):
            b = salida["legacy"]
            b["in"], b["out"], b["total"] = int(total.get("in") or 0), int(total.get("out") or 0), int(total["total"])
        return salida
    for grupo, fuentes in GRUPOS.items():
        for f in fuentes:
            b = por.get(f)
            if isinstance(b, dict):
                for k in ("in", "out", "cache_read", "cache_creation", "total", "filas"):
                    salida[grupo][k] += int(b.get(k) or 0)
    if isinstance(por.get("medido"), dict):  # defensivo: 0.3.2 mezclado
        for k in ("in", "out", "total", "filas"):
            salida["legacy"][k] += int(por["medido"].get(k) or 0)
    return salida


def texto_por_fuente(tokens: dict) -> list[str]:
    lineas = []
    for grupo, b in totales_por_fuente(tokens).items():
        if not b["filas"] and not b["total"]:
            continue
        lineas.append(
            f"fuente {grupo} in={b['in']} out={b['out']} cache_read={b['cache_read']} "
            f"cache_creation={b['cache_creation']} total={b['total']} filas={b['filas']}"
        )
    return lineas


# --- transcript de Claude Code -----------------------------------------------------------------------------------


def _uso(message: dict) -> dict | None:
    u = message.get("usage")
    if not isinstance(u, dict):
        return None
    campos = {
        "in": u.get("input_tokens"),
        "out": u.get("output_tokens"),
        "cache_read": u.get("cache_read_input_tokens"),
        "cache_creation": u.get("cache_creation_input_tokens"),
    }
    limpio = {}
    for k, v in campos.items():
        limpio[k] = v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else 0
    return limpio


def medir_transcript(path: str | Path, desde_cursor: int = 0) -> tuple[list[dict], int]:
    """Lee el JSONL de Claude Code desde el byte `desde_cursor`. Devuelve (mensajes, cursor_nuevo).

    Un mensaje por `message.id`: Claude Code repite el mismo mensaje assistant en varias líneas (un bloque de
    contenido por línea, con el mismo usage o con output_tokens creciente), y sumar sin deduplicar sobrecuenta.
    De las repeticiones se conserva el máximo de cada contador. Mensajes sin id (no deduplicables) cuentan una vez
    por línea. El cursor avanza solo sobre líneas completas. Cada mensaje: {id, modelo, in, out, cache_read,
    cache_creation}. Si el cursor corta un mismo message.id en dos lecturas, el reparto queda doble: medir al
    terminar el subagente, con cursor 0.
    """
    p = Path(path)
    if not p.is_file():
        return [], int(desde_cursor)
    crudo = p.read_bytes()
    inicio = max(0, int(desde_cursor))
    cola = crudo[inicio:]
    fin_util = cola.rfind(b"\n") + 1
    if fin_util == 0 and cola and not cola.endswith(b"\n"):
        try:  # una única línea final sin salto que ya es JSON completo
            json.loads(cola.decode("utf-8"))
            fin_util = len(cola)
        except ValueError:
            fin_util = 0
    cursor = inicio + fin_util
    por_id: dict[str, dict] = {}
    orden: list[str] = []
    sin_id: list[dict] = []
    for linea in cola[:fin_util].decode("utf-8", "replace").splitlines():
        if not linea.strip():
            continue
        try:
            dato = json.loads(linea)
        except ValueError:
            continue
        msg = dato.get("message") if isinstance(dato, dict) else None
        if not isinstance(msg, dict) or (msg.get("role") not in (None, "assistant")):
            continue
        if isinstance(dato, dict) and dato.get("type") not in (None, "assistant"):
            continue
        uso = _uso(msg)
        if uso is None:
            continue
        modelo = msg.get("model") if isinstance(msg.get("model"), str) else None
        if modelo == "<synthetic>":
            continue
        mid = msg.get("id")
        if isinstance(mid, str) and mid:
            previo = por_id.get(mid)
            if previo is None:
                por_id[mid] = {"id": mid, "modelo": modelo, **uso}
                orden.append(mid)
            else:
                for k in CAMPOS_USO:
                    previo[k] = max(previo[k], uso[k])
                previo["modelo"] = previo["modelo"] or modelo
        else:
            sin_id.append({"id": None, "modelo": modelo, **uso})
    return [por_id[i] for i in orden] + sin_id, cursor


def sumar_mensajes(mensajes: list[dict]) -> dict:
    total = {k: 0 for k in CAMPOS_USO}
    for m in mensajes:
        for k in CAMPOS_USO:
            total[k] += int(m.get(k) or 0)
    modelos = [m["modelo"] for m in mensajes if m.get("modelo")]
    total["modelo"] = modelos[-1] if modelos else None
    return total


# --- payload del hook post_agent ---------------------------------------------------------------------------------


def ruta_transcript_agente(data: dict) -> Path | None:
    """Transcript del subagente, si el payload lo trae. No verificado contra una captura real (ver hallazgos de L5/L6):
    se prueba `agent_transcript_path` (en la raíz o en tool_response) y, si hay `agentId` y `transcript_path` del padre,
    `<dir del transcript>/<session_id>/subagents/agent-<agentId>.jsonl`."""
    resp = data.get("tool_response") if isinstance(data.get("tool_response"), dict) else {}
    for origen in (data, resp):
        v = origen.get("agent_transcript_path")
        if isinstance(v, str) and v and Path(v).is_file():
            return Path(v)
    agente = resp.get("agentId") or data.get("agent_id")
    padre = data.get("transcript_path")
    if isinstance(agente, str) and agente and isinstance(padre, str) and padre:
        base = Path(padre)
        for cand in (
            base.parent / base.stem / "subagents" / f"agent-{agente}.jsonl",
            base.parent / "subagents" / f"agent-{agente}.jsonl",
        ):
            if cand.is_file():
                return cand
    return None


def modelo_resuelto(tool_response: object) -> str | None:
    """Modelo que informó el runtime en tool_response (resolvedModel | model | modelUsed). None si no viene."""
    if not isinstance(tool_response, dict):
        return None
    for clave in ("resolvedModel", "resolved_model", "model", "modelUsed"):
        v = tool_response.get(clave)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None


def ruta_prevista(data: dict, agente: str) -> Path | None:
    """Donde Claude Code deja el transcript del subagente `agente`, exista ya o no:
    `<dir del transcript de la sesión>/<sesión>/subagents/agent-<id>.jsonl`."""
    padre = data.get("transcript_path")
    if not agente or not isinstance(padre, str) or not padre:
        return None
    base = Path(padre)
    return base.parent / base.stem / "subagents" / f"agent-{agente}.jsonl"


def medir_varios(rutas: list[str | Path]) -> dict | None:
    """T9 (rc.12): suma los transcripts de todos los agentes de un mismo nacimiento (un nacimiento cortado por el
    límite de la cuenta y su renacimiento), sin contar dos veces un mismo message.id. None si ninguno tiene uso."""
    por_id: dict[str, dict] = {}
    sin_id: list[dict] = []
    for ruta in rutas:
        mensajes, _ = medir_transcript(ruta, 0)
        for m in mensajes:
            if m.get("id"):
                por_id.setdefault(m["id"], m)
            else:
                sin_id.append(m)
    todos = list(por_id.values()) + sin_id
    return sumar_mensajes(todos) if todos else None

