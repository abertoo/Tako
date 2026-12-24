"""Piloto de observación: detecta trabajo repetido. Apagado por defecto; nunca bloquea, avisa al modelo ni cambia una salida.

Guarda por llamada a una herramienta dos huellas (entrada y salida) y el tamaño de la salida. Nunca el contenido. Con eso cuenta hechos:
- repetida: el mismo agente pidió lo mismo y recibió byte a byte lo mismo, sin haber escrito nada en el medio;
- ciclo: una secuencia de 1 a 4 llamadas, con las mismas salidas, repetida tres veces seguidas.

Los tokens que se habrían evitado son una estimación y así se informan: no entran al ledger.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from takolib.ctx import Args, Ctx
from takolib.errores import TakoError
from takolib.util import ahora, cargar_json, guardar_json

_ESCRIBEN = ("Write", "Edit", "MultiEdit", "NotebookEdit", "apply_patch")
_TOPE = 20_000_000  # bytes del registro; al pasarlo deja de anotar, no rota ni borra


def _ruta(ctx: Ctx) -> Path:
    return ctx.home / ".tako" / "economia.jsonl"


def activo(ctx: Ctx) -> bool:
    try:
        return (cargar_json(ctx.home / "config.json").get("pilotos") or {}).get("economia") == "observar"
    except (OSError, ValueError, AttributeError):
        return False


def _huella(dato: object) -> str:
    return hashlib.sha256(json.dumps(dato, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]


def observar(ctx: Ctx, data: dict) -> None:
    if not activo(ctx) or not data.get("tool_name"):
        return
    path = _ruta(ctx)
    if path.is_file() and path.stat().st_size > _TOPE:
        return
    salida = data.get("tool_response")
    fila = {"ts": ahora(), "s": str(data.get("session_id") or ""), "a": str(data.get("agent_id") or ""), "h": str(data["tool_name"]),
            "e": _huella(data.get("tool_input")), "r": _huella(salida), "b": len(json.dumps(salida, ensure_ascii=False, default=str).encode("utf-8"))}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(fila) + "\n")


def analizar(filas: list[dict]) -> dict:
    agentes: dict[tuple, list[dict]] = {}
    for f in filas:
        agentes.setdefault((f["s"], f["a"]), []).append(f)
    repetidas = bytes_repetidos = ciclos = 0
    for pasos in agentes.values():
        vistas: dict[tuple, str] = {}
        for p in pasos:
            if p["h"] in _ESCRIBEN:
                vistas.clear()
            elif vistas.get((p["h"], p["e"])) == p["r"]:
                repetidas, bytes_repetidos = repetidas + 1, bytes_repetidos + p["b"]
            else:
                vistas[(p["h"], p["e"])] = p["r"]
        firma = [(p["h"], p["e"], p["r"]) for p in pasos]
        i = 0
        while i < len(firma):
            largo = next((n for n in range(1, 5) if i + 3 * n <= len(firma) and firma[i:i + n] == firma[i + n:i + 2 * n] == firma[i + 2 * n:i + 3 * n]), 0)
            if not largo:
                i += 1
                continue
            ciclos, j = ciclos + 1, i + largo
            while firma[j:j + largo] == firma[i:i + largo]:
                j += largo
            i = j
    return {"llamadas": len(filas), "agentes": len(agentes), "repetidas": repetidas, "ciclos": ciclos,
            "tokens_evitables_estimados": bytes_repetidos // 4}


def despachar(ctx: Ctx, args: Args):
    sub = args.items.pop(0) if args.items else "ver"
    args.finish()
    if sub in ("observar", "apagar"):
        path = ctx.home / "config.json"
        data = cargar_json(path) if path.is_file() else {}
        data.setdefault("pilotos", {})["economia"] = "observar" if sub == "observar" else "no"
        guardar_json(path, data)
        return "piloto de economía: " + ("observando. Solo cuenta; no cambia nada. Ver: `tako economia`." if sub == "observar" else "apagado")
    if sub != "ver":
        raise TakoError("uso: `tako economia [ver|observar|apagar]`.")
    filas = []
    if _ruta(ctx).is_file():
        for l in _ruta(ctx).read_text(encoding="utf-8").splitlines():
            try:
                filas.append(json.loads(l))
            except ValueError:
                continue  # una línea cortada por un apagón
    r = {"observando": activo(ctx), **analizar(filas)}
    return (f"observando: {'sí' if r['observando'] else 'no'} · {r['llamadas']} llamadas de {r['agentes']} agentes · repetidas sin cambios "
            f"{r['repetidas']} · ciclos {r['ciclos']} · tokens evitables, estimados: {r['tokens_evitables_estimados']}"), r
