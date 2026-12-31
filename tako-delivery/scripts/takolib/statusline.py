"""Barra de estado de Claude Code. Una línea; el puente alimenta contexto.medir."""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from takolib import contexto
from takolib.ctx import Ctx, plugin_root
from takolib.hooks import _home_desde
from takolib.store import activo_abierto

_RE_CONTEXTO = re.compile(r"\s*\([^)]*context\)\s*$", re.IGNORECASE)
_CAMPOS_INPUT = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
_SEP = " │ "
_ANSI = {
    "ok": "\x1b[32m",
    "aviso": "\x1b[33m",
    "checkpoint": "\x1b[38;5;208m",
    "handshake": "\x1b[31m",
}
_RESET = "\x1b[0m"


def correr(crudo: str | None = None) -> int:
    """Lee stdin si crudo es None. Nunca lanza ni escribe stderr. Siempre sale 0."""
    try:
        if crudo is None:
            crudo = sys.stdin.read()
        try:
            data = json.loads(crudo) if crudo and str(crudo).strip() else {}
        except Exception:
            sys.stdout.write("tako\n")
            return 0
        if not isinstance(data, dict):
            data = {}
        linea = _linea(data) or "tako"
        sys.stdout.write(linea + "\n")
        return 0
    except Exception:
        try:
            sys.stdout.write("tako\n")
        except Exception:
            pass
        return 0


def _entero(valor: object) -> int | None:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    return int(valor)


def _usado(bloque: dict) -> tuple[int, object, int | None, int | None]:
    """(used_pct, remaining original o None, ventana o None, tokens o None).

    `used_percentage` y `remaining_percentage` se miden contra la ventana de auto-compact, no contra la del modelo: con la
    ventana real y el uso, el porcentaje se calcula acá."""
    remaining = bloque.get("remaining_percentage")
    uso = bloque.get("current_usage")
    tokens = None
    if isinstance(uso, dict):
        tokens = sum(_entero(uso.get(campo)) or 0 for campo in _CAMPOS_INPUT)
    real = _entero(bloque.get("context_window_size"))
    if real is not None and real > 0 and tokens is not None:
        return max(0, min(100, tokens * 100 // real)), remaining, real, tokens
    total = real if real is not None and real > 0 else _entero(bloque.get("total_tokens"))  # total_tokens: versiones viejas
    if total is not None and total <= 0:
        total = None
    rem_n = remaining if isinstance(remaining, (int, float)) and not isinstance(remaining, bool) else None
    if rem_n is not None:
        used = int(round(100 - float(rem_n)))
        return max(0, min(100, used)), remaining, total, tokens
    used = int(round(100 * (tokens or 0) / (total or contexto.VENTANA_DEFAULT)))
    return max(0, min(100, used)), remaining, total, tokens


def _atomico(path: Path, texto: str) -> None:
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(texto)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _escribir_puente(session_id: str, used: int, remaining: object, ventana: int | None, tokens: int | None) -> None:
    cuerpo: dict = {
        "session_id": session_id,
        "used_pct": int(used),
        "remaining_percentage": remaining,
        "timestamp": int(time.time()),
    }
    if ventana is not None:
        cuerpo["ventana"] = int(ventana)
    if tokens:
        cuerpo["tokens"] = int(tokens)
    _atomico(contexto.ruta_puente(session_id), json.dumps(cuerpo, ensure_ascii=False))


def _modelo(data: dict) -> str:
    modelo = data.get("model")
    if isinstance(modelo, dict):
        nombre = str(modelo.get("display_name") or "")
    elif modelo:
        nombre = str(modelo)
    else:
        nombre = ""
    return _RE_CONTEXTO.sub("", nombre).strip()


def _carpeta(data: dict) -> str:
    ws = data.get("workspace")
    crudo = ws.get("current_dir") if isinstance(ws, dict) else None
    if not crudo:
        crudo = data.get("cwd")
    if not crudo:
        return ""
    return Path(str(crudo)).name


def _estado_tako(cwd: str | None) -> str | None:
    try:
        home = _home_desde(cwd)
        if home is None:
            return None
        ctx = Ctx(home=home, project=home.parent, plugin=plugin_root(), as_json=False)
        exp = activo_abierto(ctx)
        if exp is None:
            return None
        partes = [str(exp.get("id") or "")]
        estado = exp.get("estado")
        if estado:
            partes.append(str(estado))
        paso = exp.get("paso_actual")
        if paso:
            partes.append(str(paso))
        texto = " ".join(p for p in partes if p)
        if (home / "HALT").is_file():
            texto = f"{texto} HALT".strip()
        return texto or None
    except Exception:
        return None


def _barra(pct: int, nivel: str, detalle: str, color: bool) -> str:
    llenos = max(0, min(10, int(round(pct / 10))))
    barra = "█" * llenos + "░" * (10 - llenos)
    pref = "⚠ " if nivel == "handshake" else ""
    cuerpo = f"{pref}{barra} {pct}%{detalle}"
    if not color:
        return cuerpo
    return f"{_ANSI.get(nivel, '')}{cuerpo}{_RESET}"


def _linea(data: dict) -> str:
    bloque = data.get("context_window")
    if not isinstance(bloque, dict):
        bloque = {}
    used, remaining, total, tokens = _usado(bloque)
    sid = data.get("session_id")
    if sid:
        try:
            _escribir_puente(str(sid), used, remaining, total, tokens)
        except Exception:
            pass
    cwd = data.get("cwd")
    home = None
    try:
        home = _home_desde(str(cwd) if cwd else None)
    except Exception:
        home = None
    color = "NO_COLOR" not in os.environ
    nivel, detalle = contexto.nivel(used, contexto.umbrales(home)), ""
    if tokens and total:
        # La misma ventana que usan los hooks: TAKO_CONTEXT_WINDOW y la config mandan sobre la del runtime.
        ventana, _ = contexto.ventana(home, {"session_id": sid, "context_window": {"context_window_size": total}})
        corte = contexto.corte(ventana, home)
        nivel = contexto.nivel_por_tokens(tokens, corte, contexto.umbrales(home))
        detalle = f" {contexto.corto(tokens)}/{contexto.corto(total)}, corte {contexto.corto(corte)}"
    partes = [
        _modelo(data),
        _estado_tako(str(cwd) if cwd else None),
        _carpeta(data),
        _barra(used, nivel, detalle, color),
    ]
    return _SEP.join(p for p in partes if p)
