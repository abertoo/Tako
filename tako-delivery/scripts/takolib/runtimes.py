"""Lo que Tako necesita de cada CLI de agentes. El Core habla un solo idioma (el de los hooks de Claude Code); acá se
traduce lo que entrega cada runtime y se arma la orden para abrirle una sesión propia a un oficio.

Lo que hace Codex está observado en laboratorio, no supuesto: diseno/construccion/ejecucion-04/runtimes.md.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

from takolib.modelo import ROLES

CLAUDE, CODEX = "claude-code", "codex"
NOMBRES = (CLAUDE, CODEX)
PROVEEDOR = {CLAUDE: "anthropic", CODEX: "openai"}
# Identidad del oficio en una sesión que abrió Tako: la pone el lanzador en el entorno y la leen los hooks de esa sesión.
ENV_NACIMIENTO = "TAKO_NACIMIENTO"

_PARCHE = re.compile(r"(?m)^\*\*\* (?:Add|Update|Delete) File: (.+?)\s*$|^\*\*\* Move to: (.+?)\s*$")


def de_evento(data: dict) -> str:
    """Runtime que mandó este evento de hook."""
    ruta = str(data.get("transcript_path") or "").replace("\\", "/").rsplit("/", 1)[-1]
    return CODEX if ruta.startswith("rollout-") or "turn_id" in data else CLAUDE


def actual() -> str:
    """Runtime desde el que se corre el CLI. En una terminal de la persona, Claude Code: es el predeterminado."""
    return CODEX if os.environ.get("CODEX_THREAD_ID") else CLAUDE


def nacimiento_de_la_sesion() -> tuple[str, str] | None:
    """(expediente, nacimiento) si esta sesión la abrió Tako para un oficio."""
    m = re.fullmatch(r"([A-Z][A-Z0-9-]*-\d+)/(N-\d+)/([a-z]+)", os.environ.get(ENV_NACIMIENTO) or "")
    return (m.group(1), m.group(2)) if m and m.group(3) in ROLES else None


def rol_de_la_sesion() -> str | None:
    return os.environ[ENV_NACIMIENTO].rsplit("/", 1)[1] if nacimiento_de_la_sesion() else None


def archivos_del_parche(parche: str) -> list[str]:
    return list(dict.fromkeys((a or b).strip() for a, b in _PARCHE.findall(parche)))


def rol_de_tarea(nombre: str) -> str | None:
    """`tako_constructor_n0003` → constructor. Los nombres de agente de Codex no aceptan guiones."""
    m = re.match(r"(?:tako_)?([a-z]+)(?:_|$)", str(nombre or "").rsplit("/", 1)[-1])
    return m.group(1) if m and m.group(1) in ROLES else None


def _agente_codex(data: dict) -> str | None:
    """Nombre del subagente, que Codex no manda en el evento pero sí escribe al principio de su rollout."""
    ruta = data.get("agent_transcript_path") or data.get("transcript_path")
    try:
        with Path(str(ruta)).open(encoding="utf-8") as fh:
            meta = json.loads(fh.readline()).get("payload") or {}
    except (OSError, ValueError):
        return None
    return str(meta.get("agent_path") or "") if meta.get("id") == data.get("agent_id") else None


def normalizar(data: dict) -> dict:
    """El evento en el idioma del Core. No modifica el original."""
    d = dict(data)
    d["_runtime"] = de_evento(d)
    if d["_runtime"] == CODEX:
        entrada = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
        nombre = str(d.get("tool_name") or "")
        if nombre == "apply_patch":
            d["tool_name"] = "Edit"
            d["tool_input"] = {"rutas": archivos_del_parche(str(entrada.get("command") or entrada.get("input") or "")), "parche": True}
        elif nombre == "Bash" and sys.platform == "win32":
            d["tool_name"] = "PowerShell"  # Codex la llama Bash, pero en Windows corre PowerShell: el acento grave no ejecuta
        elif nombre.endswith("spawn_agent"):
            rol = rol_de_tarea(str(entrada.get("task_name") or entrada.get("agent_type") or ""))
            d["tool_name"] = "Agent"
            d["tool_input"] = {"subagent_type": f"tako-delivery:{rol}" if rol else str(entrada.get("task_name") or "default"), "prompt": ""}
        if d.get("agent_id"):
            rol = rol_de_tarea(_agente_codex(d) or "")
            if rol:
                d["agent_type"] = f"tako-delivery:{rol}"
    propio = nacimiento_de_la_sesion()
    if propio and not d.get("agent_id"):  # el hilo principal de esta sesión ES el oficio
        d["agent_type"] = f"tako-delivery:{rol_de_la_sesion()}"
        d["_expediente"], d["_nacimiento"] = propio
    return d


# ---------- abrir una sesión propia ----------

_SOLO_LEE = frozenset({"definidor", "disenador", "planificador", "guardian", "liberador"})


def ejecutable(runtime: str) -> str | None:
    return os.environ.get("TAKO_RUNTIME_CLAUDE" if runtime == CLAUDE else "TAKO_RUNTIME_CODEX") or shutil.which(
        "claude" if runtime == CLAUDE else "codex")


def orden(runtime: str, rol: str, modelo: str, proyecto: Path, plugin: Path | None, ultima: Path, extra: list[str]) -> list[str]:
    """Argumentos para abrir la sesión. El prompt va por stdin: en Windows `codex` es un .cmd y cmd.exe rompe las comillas
    y los saltos de línea de un argumento; y Git Bash convierte `/goal` en una ruta."""
    exe = ejecutable(runtime) or runtime
    if runtime == CODEX:
        # Un oficio que no escribe la pieza corre en solo lectura: su contrato lo guarda el lanzador, no él.
        # El Archivista es el único que sale a la red, para leer Jira, y en Codex eso exige workspace-write; que no escriba
        # lo hacen cumplir los hooks.
        red = ["-c", "sandbox_workspace_write.network_access=true"] if rol == "archivista" else []
        return [exe, "exec", "--json", "-C", str(proyecto), "--sandbox", "read-only" if rol in _SOLO_LEE else "workspace-write",
                "-c", 'approval_policy="never"', *red, "-m", modelo, "-o", str(ultima), *extra, "-"]
    herramientas = "Read,Write,Grep,Glob,Bash" + (",Edit" if rol == "constructor" else "")
    return [exe, "-p", "--model", modelo, "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits",
            "--allowedTools", herramientas, *(["--plugin-dir", str(plugin)] if plugin else []), *extra]


def leer_salida(runtime: str, texto: str) -> dict:
    """{final, sesion, modelos, error, limite, objetivo} de la salida JSONL de una sesión."""
    r: dict = {"final": "", "sesion": None, "modelos": [], "error": None, "limite": None}
    for linea in texto.splitlines():
        try:
            d = json.loads(linea)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        if runtime == CODEX:
            item = d.get("item") or {}
            if d.get("type") == "thread.started":
                r["sesion"] = d.get("thread_id")
            elif d.get("type") == "item.completed" and item.get("type") == "agent_message" and item.get("phase") in (None, "final_answer"):
                r["final"] = str(item.get("text") or "")
            elif d.get("type") in ("error", "turn.failed"):
                motivo = str(d.get("message") or (d.get("error") or {}).get("message") or "falló el turno")
                r["error"] = motivo
                if re.search(r"usage limit|rate limit|quota", motivo, re.IGNORECASE):
                    r["limite"] = motivo
        else:
            r["sesion"] = r["sesion"] or d.get("session_id")  # viene desde la primera línea: en un corte no hay `result`
            if d.get("type") == "rate_limit_event" and (d.get("rate_limit_info") or {}).get("status") == "rejected":
                r["limite"] = (d["rate_limit_info"]).get("resetsAt") or True
            elif d.get("type") == "result":
                r.update(final=str(d.get("result") or ""), sesion=d.get("session_id") or r["sesion"], modelos=list(d.get("modelUsage") or {}))
                if d.get("is_error"):
                    r["error"] = str(d.get("result") or d.get("subtype") or "error")[:300]
    return r


def transcript(runtime: str, sesion: str | None) -> Path | None:
    """Archivo que dejó la sesión."""
    if not sesion:
        return None
    if runtime == CODEX:
        base, patron = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "sessions", f"**/rollout-*{sesion}.jsonl"
    else:
        base, patron = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects", f"*/{sesion}.jsonl"
    return next(iter(base.glob(patron)), None)


def objetivo_nativo(runtime: str, ruta: Path | None) -> dict:
    """Qué pasó con el objetivo nativo, según el transcript. Escribir `/goal` no prueba nada: cuenta este registro."""
    r = {"activo": False, "cumplido": None, "motivo": ""}
    if runtime != CLAUDE or ruta is None:
        return r
    try:
        lineas = ruta.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return r
    for linea in lineas:
        if '"goal_status"' not in linea:
            continue
        try:
            a = json.loads(linea).get("attachment") or {}
        except ValueError:
            continue
        if a.get("type") == "goal_status":
            r["activo"] = True
            if not a.get("sentinel"):
                r["cumplido"], r["motivo"] = bool(a.get("met")), str(a.get("reason") or "")[:500]
    return r


def modelos_del_rollout(ruta: Path | None) -> list[str]:
    modelos: list[str] = []
    try:
        for linea in (ruta.read_text(encoding="utf-8", errors="replace").splitlines() if ruta else []):
            if '"turn_context"' in linea:
                m = (json.loads(linea).get("payload") or {}).get("model")
                if m and m not in modelos:
                    modelos.append(str(m))
    except (OSError, ValueError):
        pass
    return modelos
