"""Medición del contexto de un agente y niveles de alerta. Nunca lanza: ante cualquier duda, None."""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

VENTANA_DEFAULT = 200000
UMBRALES_DEFAULT = {"aviso": 50, "checkpoint": 70, "handshake": 85}
NIVELES = ("ok", "aviso", "checkpoint", "handshake")
BYTES_COLA = 256 * 1024
EDAD_PUENTE = 300

MENSAJES = {
    "aviso": "Contexto en {pct}%: no abras trabajo grande en este hilo; delegá.",
    "checkpoint": "Contexto en {pct}% (aviso, no es corte): seguí con la pieza; el estado ya quedó guardado. Al 85%, R-HANDSHAKE.",
    "handshake": "Contexto en {pct}%. R-HANDSHAKE.",
    "handshake_l2": (
        "Contexto en {pct}%. Terminá ya: tu mensaje final es HANDSHAKE con OBJETIVO, HECHO, PENDIENTE, "
        "DECISIONES, PROXIMO PASO, COMO VERIFICAR. No sigas trabajando."
    ),
}


def mensaje(nivel_: str, pct: int, es_l2: bool = False) -> str:
    clave = "handshake_l2" if nivel_ == "handshake" and es_l2 else nivel_
    return MENSAJES.get(clave, "").format(pct=pct)


def rango(nivel_: str) -> int:
    return NIVELES.index(nivel_) if nivel_ in NIVELES else 0


def _config(home: Path | None) -> dict:
    try:
        if home is None:
            env = os.environ.get("TAKO_HOME")
            home = Path(env).expanduser() if env else None
        if home is None:
            return {}
        path = Path(home) / "config.json"
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        bloque = data.get("contexto") if isinstance(data, dict) else None
        return bloque if isinstance(bloque, dict) else {}
    except Exception:
        return {}


def _ventana_puente(session_id: str) -> int | None:
    path = Path(tempfile.gettempdir()) / f"claude-ctx-{session_id}.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return None
    valor = data.get("ventana")
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    valor = int(valor)
    return valor if valor > 0 else None


def ventana(home: Path | None = None, session_id: str | None = None) -> int:
    env = os.environ.get("TAKO_CONTEXT_WINDOW")
    if env:
        try:
            valor = int(env)
            if valor > 0:
                return valor
        except ValueError:
            pass
    try:
        valor = int(_config(home).get("ventana"))
        if valor > 0:
            return valor
    except (TypeError, ValueError):
        pass
    if session_id:
        try:
            hallado = _ventana_puente(str(session_id))
            if hallado:
                return hallado
        except Exception:
            pass
    return VENTANA_DEFAULT


def umbrales(home: Path | None = None) -> dict:
    salida = dict(UMBRALES_DEFAULT)
    custom = _config(home).get("umbrales")
    if isinstance(custom, dict):
        for k in salida:
            try:
                salida[k] = int(custom[k])
            except (KeyError, TypeError, ValueError):
                pass
    return salida


def nivel(pct: int | float, umbrales_: dict | None = None) -> str:
    u = dict(UMBRALES_DEFAULT)
    if umbrales_:
        u.update(umbrales_)
    if pct >= u["handshake"]:
        return "handshake"
    if pct >= u["checkpoint"]:
        return "checkpoint"
    if pct >= u["aviso"]:
        return "aviso"
    return "ok"


def _puente(session_id: str) -> int | None:
    path = Path(tempfile.gettempdir()) / f"claude-ctx-{session_id}.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return None
    marca = data.get("timestamp")
    if isinstance(marca, (int, float)) and not isinstance(marca, bool):
        if marca > 1e12:  # milisegundos
            marca = marca / 1000
    else:
        marca = path.stat().st_mtime
    if time.time() - float(marca) > EDAD_PUENTE:
        return None
    usado = data.get("used_pct")
    if isinstance(usado, bool) or not isinstance(usado, (int, float)):
        return None
    return max(0, int(usado))


def _path_transcript(data: dict) -> Path | None:
    agent_id = data.get("agent_id")
    if not agent_id:
        crudo = data.get("transcript_path")
        return Path(str(crudo)) if crudo else None
    crudo = data.get("transcript_path")
    sesion = data.get("session_id")
    if crudo and sesion:
        candidato = Path(str(crudo)).parent / str(sesion) / "subagents" / f"agent-{agent_id}.jsonl"
        if candidato.is_file():
            return candidato
    extra = data.get("agent_transcript_path")
    if extra and Path(str(extra)).is_file():
        return Path(str(extra))
    return None


def _tokens_transcript(path: Path) -> int | None:
    if not path.is_file():
        return None
    with path.open("rb") as fh:
        tam = path.stat().st_size
        desde = max(0, tam - BYTES_COLA)
        fh.seek(desde)
        crudo = fh.read()
    lineas = crudo.decode("utf-8", errors="ignore").splitlines()
    if desde > 0 and lineas:
        lineas = lineas[1:]  # la primera puede venir cortada
    for linea in reversed(lineas):
        if '"usage"' not in linea:
            continue
        try:
            entrada = json.loads(linea)
        except ValueError:
            continue
        mensaje_ = entrada.get("message") if isinstance(entrada, dict) else None
        uso = mensaje_.get("usage") if isinstance(mensaje_, dict) else None
        if not isinstance(uso, dict):
            continue
        total = 0
        for campo in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
            valor = uso.get(campo)
            if isinstance(valor, (int, float)) and not isinstance(valor, bool):
                total += int(valor)
        return total
    return None


def medir(data: dict, home: Path | None = None) -> dict | None:
    """{"pct", "fuente": "puente"|"transcript", "tokens"} o None si no se pudo medir."""
    try:
        if not isinstance(data, dict):
            return None
        sid = data.get("session_id")
        sid_str = str(sid) if sid else None
        if not data.get("agent_id") and sid:
            try:
                pct = _puente(str(sid))
            except Exception:
                pct = None
            if pct is not None:
                return {"pct": pct, "fuente": "puente", "tokens": None}
        path = _path_transcript(data)
        if path is None:
            return None
        tokens = _tokens_transcript(path)
        if tokens is None:
            return None
        return {"pct": tokens * 100 // ventana(home, session_id=sid_str), "fuente": "transcript", "tokens": tokens}
    except Exception:
        return None
