"""Medición del contexto de un agente y niveles de alerta. Nunca lanza: ante cualquier duda, None."""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

VENTANA_DEFAULT = 200000
TOPE_TOKENS_DEFAULT = 0  # apagado: el corte es el 85 % de la ventana real
TOPE_RESUMEN = 2500  # caracteres; ver handshake.resumen
UMBRALES_DEFAULT = {"aviso": 50, "checkpoint": 70, "handshake": 85}
NIVELES = ("ok", "aviso", "checkpoint", "handshake")
BYTES_COLA = 256 * 1024
EDAD_PUENTE = 300
EDAD_AGENTE = 900  # un oficio que no escribe hace 15 minutos ya terminó

MENSAJES = {
    "aviso": "{uso}: no abras trabajo grande en este hilo; delegá.",
    "checkpoint": "{uso} (aviso, no es corte): seguí con la pieza; el estado ya quedó guardado. En el corte, R-HANDSHAKE.",
    "handshake": (
        "{uso}. Corte, R-HANDSHAKE: `tako handshake guardar --rol control` con HECHO, PENDIENTE y HALLAZGOS, "
        "`tako checkpoint --motivo contexto` y pedile a la persona `/clear` y después «seguí»."
    ),
    "handshake_l2": (
        "{uso}. Terminá ya: tu mensaje final es HANDSHAKE, un resumen de hasta " + str(TOPE_RESUMEN) + " caracteres con HECHO, "
        "PENDIENTE (primero el próximo paso) y HALLAZGOS (y las decisiones). No repitas la consigna: tu reemplazo recibe el "
        "mismo paquete. Es acumulativo: reemplaza a la ACTUALIZACION DE ESTADO que hayas recibido."
    ),
}


def corto(tokens: int) -> str:
    """172000 → 172k; 1000000 → 1M."""
    if tokens >= 1_000_000:
        return f"{tokens / 1_000_000:.2f}".rstrip("0").rstrip(".") + "M"
    return f"{tokens // 1000}k" if tokens >= 1000 else str(tokens)


def uso(medida: dict) -> str:
    """«420k de 1M; corte en 850k», o el porcentaje si es lo único que se sabe."""
    if not medida.get("tokens") or not medida.get("ventana"):
        return f"{int(medida.get('pct') or 0)}%"
    supuesta = " (supuesta)" if medida.get("fuente_ventana") == "supuesta" else ""
    return f"{corto(medida['tokens'])} de {corto(medida['ventana'])}{supuesta}; corte en {corto(medida['corte'])}"


def mensaje(nivel_: str, medida: dict | int, es_l2: bool = False) -> str:
    clave_ = "handshake_l2" if nivel_ == "handshake" and es_l2 else nivel_
    if not isinstance(medida, dict):
        medida = {"pct": medida}
    return MENSAJES.get(clave_, "").format(uso="Contexto en " + uso(medida))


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


def _positivo(valor: object) -> int | None:
    if isinstance(valor, bool):
        return None
    try:
        n = int(valor)  # type: ignore[call-overload]
    except (TypeError, ValueError, OverflowError):
        return None
    return n if n > 0 else None


def ruta_puente(session_id: str) -> Path:
    return Path(tempfile.gettempdir()) / f"claude-ctx-{session_id}.json"


def _leer_puente(session_id: str) -> dict:
    """Lo que dejó la statusline de esta sesión. Solo describe al hilo principal."""
    try:
        data = json.loads(ruta_puente(session_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def clave(data: dict) -> str:
    return f"{data.get('session_id') or '-'}:{data.get('agent_id') or 'principal'}"


def estado(home: Path | None) -> dict:
    """delivery/contexto.json: último nivel, ventana y transcript de cada agente medido."""
    try:
        data = json.loads((Path(home) / "contexto.json").read_text(encoding="utf-8")) if home else {}
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def ventana(home: Path | None = None, data: dict | None = None) -> tuple[int, str]:
    """(tokens, fuente) de la ventana de ESTE agente. Un subagente no hereda la del hilo principal: su modelo puede ser otro."""
    data = data or {}
    bloque = data.get("context_window") if isinstance(data.get("context_window"), dict) else {}
    principal = data.get("session_id") and not data.get("agent_id")
    vista = estado(home).get(clave(data))
    for valor, fuente in (
        (os.environ.get("TAKO_CONTEXT_WINDOW"), "TAKO_CONTEXT_WINDOW"),
        (_config(home).get("ventana"), "config"),
        (bloque.get("context_window_size"), "hook"),
        (_leer_puente(str(data["session_id"])).get("ventana") if principal else None, "statusline"),
        (vista.get("ventana") if isinstance(vista, dict) else None, "vista"),
    ):
        n = _positivo(valor)
        if n:
            return n, fuente
    return VENTANA_DEFAULT, "supuesta"


def corte(ventana_: int, home: Path | None = None) -> int:
    """Tokens donde se corta: lo que llegue primero, el umbral de la ventana o `contexto.tope_tokens` (apagado por defecto)."""
    por_ventana = max(1, ventana_ * umbrales(home)["handshake"] // 100)
    tope = _config(home).get("tope_tokens", TOPE_TOKENS_DEFAULT)
    if isinstance(tope, bool) or not isinstance(tope, (int, float)) or tope < 0:
        tope = TOPE_TOKENS_DEFAULT
    return min(por_ventana, int(tope)) if tope >= 1 else por_ventana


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


def nivel_por_tokens(tokens: int, corte_: int, umbrales_: dict) -> str:
    """Los umbrales corridos para que `handshake` caiga justo en el corte: aviso y checkpoint guardan su proporción."""
    if tokens >= corte_:
        return "handshake"
    return nivel(tokens * umbrales_["handshake"] / corte_, umbrales_)


def _puente(session_id: str) -> dict | None:
    """{"pct", "tokens"} de la statusline, si es reciente."""
    data = _leer_puente(session_id)
    usado = data.get("used_pct")
    if isinstance(usado, bool) or not isinstance(usado, (int, float)):
        return None
    marca = data.get("timestamp")
    if isinstance(marca, (int, float)) and not isinstance(marca, bool):
        if marca > 1e12:  # milisegundos
            marca = marca / 1000
    else:
        marca = ruta_puente(session_id).stat().st_mtime
    if time.time() - float(marca) > EDAD_PUENTE:
        return None
    return {"pct": max(0, int(usado)), "tokens": _positivo(data.get("tokens"))}


def ruta_transcript(data: dict) -> Path | None:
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
        corte_compact = '"compact_boundary"' in linea
        if '"usage"' not in linea and not corte_compact:
            continue
        try:
            entrada = json.loads(linea)
        except ValueError:
            continue
        if not isinstance(entrada, dict):
            continue
        if corte_compact and entrada.get("subtype") == "compact_boundary":
            return None  # recién compactó: el uso de antes ya no es el contexto de ahora
        mensaje_ = entrada.get("message")
        uso_ = mensaje_.get("usage") if isinstance(mensaje_, dict) else None
        if not isinstance(uso_, dict):
            continue
        total = 0
        for campo in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
            valor = uso_.get(campo)
            if isinstance(valor, (int, float)) and not isinstance(valor, bool):
                total += int(valor)
        if total:  # un mensaje sintético (error de API) trae el uso en cero
            return total
    return None


def medir(data: dict, home: Path | None = None) -> dict | None:
    """Consumo y ventana de un agente, o None si no se pudo medir:
    {"pct" (de su ventana), "tokens", "fuente": "transcript"|"puente", "ventana", "fuente_ventana", "corte", "nivel"}.

    El consumo sale del transcript del agente; el puente de la statusline cubre al hilo principal si no hay."""
    try:
        if not isinstance(data, dict):
            return None
        tokens, pct, fuente = None, None, "transcript"
        path = ruta_transcript(data)
        if path is not None:
            tokens = _tokens_transcript(path)
        if tokens is None and data.get("session_id") and not data.get("agent_id"):
            del_puente = _puente(str(data["session_id"]))
            if del_puente:
                tokens, pct, fuente = del_puente["tokens"], del_puente["pct"], "puente"
        if tokens is None and pct is None:
            return None
        ventana_, fuente_ventana = ventana(home, data)
        u, corte_ = umbrales(home), corte(ventana_, home)
        if tokens is None:
            nivel_ = nivel(pct, u)
        else:
            pct, nivel_ = tokens * 100 // ventana_, nivel_por_tokens(tokens, corte_, u)
        return {"pct": pct, "fuente": fuente, "tokens": tokens, "ventana": ventana_, "fuente_ventana": fuente_ventana,
                "corte": corte_, "nivel": nivel_}
    except Exception:
        return None


def en_vivo(home: Path, sesion: str | None = None) -> list[dict]:
    """Consumo de los agentes de una sesión ahora: el transcript se vuelve a leer en cada llamada."""
    vistos = {k: v for k, v in estado(home).items() if isinstance(v, dict) and v.get("transcript")}
    if not vistos:
        return []
    if not any(k.rsplit(":", 1)[0] == sesion for k in vistos):
        sesion = list(vistos)[-1].rsplit(":", 1)[0]  # la última que se midió
    salida = []
    for k, v in vistos.items():
        sid, agente = k.rsplit(":", 1)
        ruta = Path(str(v["transcript"]))
        if sid != sesion or not ruta.is_file():
            continue
        quieto = max(0, int(time.time() - ruta.stat().st_mtime))
        data = {"session_id": sid, "transcript_path": str(ruta)}
        if agente != "principal":
            if quieto > EDAD_AGENTE:
                continue
            data = {"session_id": sid, "agent_id": agente, "agent_transcript_path": str(ruta)}
        medida = medir(data, home)
        if medida is None:
            continue
        if medida["fuente_ventana"] == "vista":
            medida["fuente_ventana"] = str(v.get("fuente_ventana") or "vista")
        salida.append({"sesion": sid, "agente": agente, "rol": v.get("rol") or "control", "quieto_s": quieto, **medida})
    return salida


def texto_en_vivo(filas: list[dict]) -> str:
    if not filas:
        return "sin mediciones: el hook mide después de cada herramienta de una sesión de Claude Code."
    return "\n".join([f"sesión {filas[0]['sesion']}"] + [
        f"{f['rol']} {f['agente']}: {uso(f)} · {f['pct']}% de la ventana, dato de {f['fuente_ventana']} · nivel {f['nivel']} · "
        f"último uso hace {f['quieto_s']} s" for f in filas])
