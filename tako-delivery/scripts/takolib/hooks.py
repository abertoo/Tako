"""Hooks de Claude Code. Bloquean (exit 2) lo que viola una ley. Nunca rompen la sesión."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import sys
from pathlib import Path

from takolib import alta, auditoria, locks, ubicacion
from takolib import checkpoint as cp
from takolib import contexto, humano, ledger, medicion, perfiles, routing, runtimes
from takolib.ctx import Ctx, plugin_root
from takolib.modelo import ROLES, TERMINALES
from takolib.store import activo_abierto, cargar_sesion, cargar_tablero, guardar_sesion
from takolib.util import _DRIVE, DIRS_DEPENDENCIAS, ahora, cargar_json, clave, cubre, guardar_json, normalizar

BLOQUEA = 2

# SEC-01: la familia de autorización falla cerrada (error interno, stdin inválido o estado ilegible → exit 2)
# cuando el repo tiene delivery/. La telemetría sigue abierta. `.hooks_off` solo apaga la telemetría.
AUTORIZACION = frozenset({"pre-write", "pre-bash", "pre-agent", "pre-read", "pre-mensaje"})

_DE_CONTROL = frozenset({"session-start", "user-prompt", "pre-compact", "session-end", "stop"})

# Dentro de delivery/, esto solo lo escribe el CLI.
PROTEGIDOS_DIR = ("expedientes", "ledger", "memoria", "mapa", ".tako", "oficio", "perfiles", "lab/campanas", "lab/regresion")
PROTEGIDOS_ARCHIVO = ("tablero.json", "sesion.json", "sesion.md", "HALT", "config.json", "jira-cola.json",
                      "capacidades.json", "perfiles.json", "inventario.json", "compartido.json", "conocimiento.json", "routing.json",
                      "lab/sellos.json", "lab/calidad.jsonl")

_RETOME = re.compile(r"^\s*(segu[ií]|continu[aá]|dale|sigamos)\s*[.!]*\s*$", re.IGNORECASE)
# El Archivista (DEC-01) solo lee: estos tres comandos, sin encadenar nada con operadores de shell.
# El CLI como lo invoca cada runtime: `tako …`, `"/p/bin/tako" …` o `python "/p/scripts/tako.py" …` (Codex no lo pone en el PATH).
_CLI = r"""^(?:(?:python3?|py)(?:\.exe)?\s+(?:-3\s+)?)?(?:"(?:[^"]*[/\\])?tako(?:\.py)?"|'(?:[^']*[/\\])?tako(?:\.py)?'|(?:[^\s"']*[/\\])?tako(?:\.py)?)\s"""
_ARCHIVISTA_OK = re.compile(_CLI + r"+(jira\s+(ver|buscar)|get)(\s|$)")
_ENCADENA = re.compile(r"[;&|<>`\n]|\$\(")
_ESCRIBE = re.compile(r"(>>?|\brm\b|\bmv\b|\bcp\b|\bsed\s+-i\b|\btee\b|^\s*del\b|\btruncate\b|(?i:\b(Remove|Move|Copy|Rename|New)-Item\b|\b(Set|Add|Clear)-Content\b|\bOut-File\b))")
_A_NULL = re.compile(r"\d?>&\d|\d?>>?\s*(/dev/null|\$null|NUL)\b", re.IGNORECASE)
_ENCADENA_ESCRIBE = re.compile(r"[<>`]|\$\(")
_TAKO = re.compile(_CLI)


_TOMA = re.compile(r"\btako(\.py)?\"?\s+(new|restart|activo|nacer)\b")


def _ajena(ctx: Ctx, data: dict) -> bool:
    """Otra sesión es la dueña del expediente. Sin dueño fijado, o sin session_id, nadie es ajeno. La sesión que Tako
    abrió para un oficio tiene otro id que la de Control, pero trabaja para ella: sus controles no se apagan."""
    if data.get("_nacimiento"):
        return False
    sid = data.get("session_id")
    dueno = cargar_sesion(ctx).get("dueño")
    return bool(sid and dueno and sid != dueno)


def _tomar(ctx: Ctx, data: dict, comando: str = "") -> bool:
    """`tako new|restart|activo|nacer` hace dueña a la sesión que lo corre (un /clear cambia el id).

    STATE-06: `new` y `activo` no le sacan el expediente a una sesión con trabajo vivo (nacimiento o lease
    vigente). `restart` siempre toma: es la recuperación tras un corte. Devuelve False si no tomó."""
    sid = data.get("session_id")
    ses = cargar_sesion(ctx)
    dueno = ses.get("dueño")
    if sid and dueno != sid:
        if dueno and re.search(r"\btako(\.py)?\"?\s+(new|activo)\b", comando) and locks.trabajo_vivo(ctx, dueno):
            return False
        ses["dueño"] = sid
        guardar_sesion(ctx, ses)
    return True


def _segmentos(comando: str) -> list[str]:
    """Parte por ; && || | y saltos de línea, respetando comillas. `2>&1` y `&>` no parten."""
    partes: list[str] = []
    actual: list[str] = []
    comilla = ""
    i = 0
    while i < len(comando):
        c = comando[i]
        if comilla:
            comilla = "" if c == comilla else comilla
        elif c in "'\"":
            comilla = c
        elif c == "&" and (comando[i - 1 : i] == ">" or comando[i + 1 : i + 2] == ">"):
            pass
        elif c in ";\n&|":
            if comando[i : i + 2] in ("&&", "||"):
                i += 1
            partes.append("".join(actual))
            actual = []
            i += 1
            continue
        actual.append(c)
        i += 1
    partes.append("".join(actual))
    return [p.strip() for p in partes if p.strip()]


def _escribe(segmento: str) -> bool:
    """Escritura real: sin redirecciones a null ni el texto entre comillas (mensajes de commit)."""
    sin_comillas = re.sub(r"'[^']*'|\"[^\"]*\"", '""', segmento)
    return bool(_ESCRIBE.search(_A_NULL.sub(" ", sin_comillas)))


_GIT_COMMIT = re.compile(r"""\bgit(?:\.exe)?["']?\s+(-C\s+\S+\s+)?commit\b""")
_CURL = re.compile(r"\b(curl|Invoke-RestMethod|Invoke-WebRequest)\b")
_METODO_ESCRIBE = re.compile(
    r"(-X\s*['\"]?|--request\s+)(POST|PUT|PATCH|DELETE)|(?i:-Method\s+['\"]?(Post|Put|Patch|Delete))"
)
_CUERPO = re.compile(r"\s(-d|--data(-raw|-binary|-urlencode)?|-F|--form|-T|--upload-file)(\s|=)")
_GET = re.compile(r"\s(-G|--get)(\s|$)")


def _curl_escribe(segmento: str) -> bool:
    if not _CURL.search(segmento):
        return False
    if _METODO_ESCRIBE.search(segmento):
        return True
    return bool(_CUERPO.search(segmento)) and not _GET.search(segmento)


def _es_jira(comando: str) -> bool:
    url = os.environ.get("JIRA_URL", "").rstrip("/")
    host = re.sub(r"^https?://", "", url)
    return "JIRA_URL" in comando or bool(host and host in comando) or "atlassian.net" in comando


class Bloqueo(Exception):
    def __init__(self, motivo: str) -> None:
        self.motivo = " ".join(str(motivo).split())
        super().__init__(self.motivo)


def _home_desde(cwd: str | None) -> Path | None:
    for base in (os.environ.get("CLAUDE_PROJECT_DIR"), cwd, Path.cwd()):
        if base:
            home = ubicacion.buscar(base)
            if home:
                return home
    return None


def _proyecto_de(data: dict) -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or Path.cwd())


def _exigir_alta(ctx: Ctx, rol: str) -> None:
    """Un oficio de Tako no actúa en un repo que no está READY. El resto de la sesión sigue igual."""
    motivo = alta.motivo_hook(ctx)
    if motivo:
        raise Bloqueo(f"{rol} no puede trabajar: {motivo}")


def rol_tako(agent_type: str | None) -> str | None:
    """`tako-delivery:constructor` → constructor. None si no es un rol nuestro."""
    if not agent_type:
        return None
    texto = str(agent_type).strip().casefold()
    if "tako" not in texto:
        return None
    cola = re.split(r"[:/]", texto)[-1]
    return cola if cola in ROLES else None


def _contexto(evento: str, texto: str) -> None:
    sys.stdout.write(
        json.dumps(
            {"hookSpecificOutput": {"hookEventName": evento, "additionalContext": texto}},
            ensure_ascii=False,
        )
        + "\n"
    )


def _autonomia(ctx: Ctx) -> str:
    try:
        from takolib.store import cargar_config

        return str(cargar_config(ctx).get("autonomia") or "usuario")
    except Exception:
        return "usuario"


def _linea_estado(exp: dict) -> str:
    partes = [
        f"{exp['id']} estado={exp.get('estado')} ciclo={exp.get('ciclo') or '-'} "
        f"turno={exp.get('turno') or '-'} paso={exp.get('paso_actual') or '-'}"
    ]
    gate = cp.gate_pendiente(exp)
    if gate:
        partes.append(f"gate {gate} PENDIENTE: lo que diga el usuario es la respuesta del gate")
    if exp.get("estado") == "bloqueada":
        partes.append(f"BLOQUEADA: {exp.get('bloqueo') or 'pausa'} → la respuesta va con `tako desbloquear`")
    colgados = cp.pendientes(exp)
    if colgados:
        partes.append(
            "nacimiento sin cerrar: " + ", ".join(f"{n.get('rol')}/{n.get('estado')}" for n in colgados)
        )
    return " · ".join(partes)


def _en_delivery(ctx: Ctx, path_norm: str) -> str | None:
    """Devuelve el path relativo a delivery/ si cae adentro."""
    pref = clave(ctx.project, ctx.home.name)
    c = clave(ctx.project, path_norm)
    if c == pref:
        return ""
    if c.startswith(pref + "/"):
        return normalizar(ctx.project, path_norm)[len(ctx.home.name) + 1 :]
    return None


def _protegido(rel: str) -> bool:
    partes = rel.casefold().split("/")
    if partes[0] in PROTEGIDOS_DIR or "/".join(partes[:2]) in PROTEGIDOS_DIR:
        return True
    return rel.casefold() in tuple(a.casefold() for a in PROTEGIDOS_ARCHIVO)


# ---------- eventos ----------


def session_start(ctx: Ctx, data: dict) -> None:
    abiertos = cargar_tablero(ctx).get("abiertos") or []
    if not abiertos:
        return
    texto, _ = cp.restart(ctx, None, seco=True)
    lineas = ["[tako-delivery] Hay trabajo de delivery abierto en este repo."]
    lineas.extend(texto.splitlines()[:8])
    if cp.hay_halt(ctx):
        lineas.append("Hay HALT de un corte anterior: corré `tako restart` antes de cualquier otra cosa.")
    if _autonomia(ctx) == "total":
        lineas.append("autonomia=total quedó de una versión anterior: en 0.4 los gates los aprueba la persona (`tako gate gN solicitar`).")
    lineas.append(
        "Cargá la skill tako-delivery:control y aplicá R-RETORMAR. No re-clasificar ni re-entrevistar lo lockeado."
    )
    _contexto("SessionStart", "\n".join(lineas[:12] + _seguir_tras_corte(ctx, data)))


def _seguir_tras_corte(ctx: Ctx, data: dict) -> list[str]:
    """Tras compactar o en una sesión nueva, Control sigue desde su último traspaso. `resume` conserva la conversación."""
    origen = data.get("source")
    exp = activo_abierto(ctx)
    if exp is None or origen == "resume" or origen == "compact" and _ajena(ctx, data):
        return []  # una sesión que no es la dueña no toma el expediente porque se compactó
    lineas: list[str] = []
    if origen == "compact":
        lineas.append("Es la misma sesión, compactada: corré `tako restart` y seguí lo que imprima, sin pedirle /DEV-RESTART a "
                      "la persona. Un ESPERAR, un gate o un bloqueo siguen esperando su respuesta.")
        vivos = [v for v in (cargar_sesion(ctx).get("oficios_vivos") or {}).values()
                 if isinstance(v, dict) and v.get("sesion") == str(data.get("session_id") or "")]
        if vivos:
            lineas.append("Oficios lanzados antes de compactar y sin entrega: " + ", ".join(sorted({str(v.get("rol")) for v in vivos}))
                          + ". Si siguen corriendo, esperá su entrega y cerralos; no los renazcas.")
    try:
        from takolib import handshake

        traspaso = handshake.vigente_de_control(ctx, exp)
    except Exception:
        traspaso = None  # sin traspaso se retoma igual desde L0
    if traspaso and origen != "compact":
        lineas.append("Si la persona pide seguir, con «seguí» o como lo diga: `tako restart` y continuá por PENDIENTE, sin re-entrevistarla.")
    return lineas + ([traspaso] if traspaso else [])


def user_prompt(ctx: Ctx, data: dict) -> None:
    prompt = str(data.get("prompt") or "")
    exp = activo_abierto(ctx)
    es_retome = bool(_RETOME.match(prompt)) or "DEV-RESTART" in prompt.upper()
    lineas: list[str] = []
    if _ajena(ctx, data) and not es_retome:
        pass  # otra sesión es la dueña: no se inyecta el estado
    elif exp is not None:
        lineas.append("[tako-delivery] " + _linea_estado(exp) + f" · autonomia={_autonomia(ctx)}")
        rama = (exp.get("git") or {}).get("rama")
        if rama:
            from takolib.git import _correr

            try:
                actual = _correr(ctx, "rev-parse", "--abbrev-ref", "HEAD")
            except Exception:
                actual = rama
            if actual != rama:
                lineas.append(f"rama {actual} ≠ expediente {exp['id']} ({rama}): `tako git rama` antes de tocar código.")
    else:
        abiertos = [f.get("id") for f in cargar_tablero(ctx).get("abiertos") or []]
        if abiertos:
            lineas.append(
                "[tako-delivery] sin expediente activo; abiertos: " + ", ".join(str(a) for a in abiertos)
            )
        elif not es_retome:
            # N9-17 (triviales de rc.16): en una sesión nueva sin trabajo abierto, Control arregló a mano 3 de 5
            # pedidos. El aviso de A1 llegaba después de la primera escritura. Este llega antes y tampoco bloquea.
            _contexto("UserPromptSubmit", (
                "[tako-delivery] En este repo el delivery va con Tako. Si el pedido es construir, corregir o cambiar "
                "comportamiento, cargá la skill tako-delivery:control antes de leer o tocar código: la pieza la escribe "
                "el Constructor. Si es otra cosa, seguí."
            ) + (f"\n{medido[2]}" if (medido := _nivel_contexto(ctx, data)) else ""))
            return
    medido = _nivel_contexto(ctx, data)
    if not lineas:
        if medido:
            _contexto("UserPromptSubmit", medido[2])
        return
    if es_retome:
        lineas.append("Tratar este mensaje como /tako-delivery:dev-restart (`tako restart`).")
    elif cp.hay_halt(ctx):
        lineas.append("Hay HALT: primero `tako restart` (R-RETORMAR), después el mensaje.")
    lineas.append("El chat no es el estado: la verdad está en L0 (`tako get`). Control es la skill tako-delivery:control.")
    salida = lineas[:4]
    if medido:
        salida.append(medido[2])
    _contexto("UserPromptSubmit", "\n".join(salida))


def _nivel_contexto(ctx: Ctx, data: dict) -> tuple[int, str, str] | None:
    """(pct, nivel, 'contexto 420k de 1M; corte en 850k (nivel)') si hay medición y el nivel no es ok."""
    medida = contexto.medir(data, ctx.home)
    if medida is None:
        return None
    nivel = medida["nivel"]
    if nivel == "ok":
        return None
    return int(medida["pct"]), nivel, f"contexto {contexto.uso(medida)} ({nivel})"


_ESCRITURAS = frozenset({"Write", "Edit", "MultiEdit", "NotebookEdit"})


def _sesiones(ctx: Ctx, nombre: str) -> list[str]:
    marca = ctx.home / ".tako" / nombre
    try:
        return [str(s) for s in cargar_json(marca)] if marca.is_file() else []
    except (ValueError, TypeError):
        return []


def _anotar_sesion(ctx: Ctx, nombre: str, sesion: str) -> bool:
    """Anota la sesión en la marca; False si ya estaba."""
    vistas = _sesiones(ctx, nombre)
    if sesion in vistas:
        return False
    marca = ctx.home / ".tako" / nombre
    marca.parent.mkdir(parents=True, exist_ok=True)
    guardar_json(marca, (vistas + [sesion])[-50:])
    return True


def _skill_de_tako(ctx: Ctx, data: dict) -> None:
    """Anota que la sesión cargó una skill de Tako (la usa el aviso de lectura de N9-23)."""
    if data.get("tool_name") != "Skill" or data.get("agent_id") or not ctx.home.is_dir():
        return
    if str((data.get("tool_input") or {}).get("skill") or "").startswith("tako-delivery:"):
        _anotar_sesion(ctx, "sesiones-con-control.json", str(data.get("session_id") or "-"))


def _aviso_lectura_sin_control(ctx: Ctx, data: dict) -> str | None:
    """N9-23 (triviales de rc.18): sin trabajo abierto, Control leyó libreta.py y sus pruebas sin cargar Tako y
    escribió la pieza. El aviso de A1 llegó después de la primera escritura y no lo frenó. Este sale al leer
    código, antes de escribir. Tampoco bloquea (A1)."""
    herramienta = data.get("tool_name")
    if herramienta not in ("Read", "Bash") or data.get("agent_type") or data.get("agent_id"):
        return None
    if not ctx.home.is_dir() or activo_abierto(ctx) is not None:
        return None
    entrada = data.get("tool_input") or {}
    if herramienta == "Bash":
        # N9-24 (triviales de rc.19): Control leyó el código con `cat`, no con Read, y el aviso no salió.
        path = next(iter(_archivos_mencionados(ctx, str(entrada.get("command") or ""))), None)
        if not path:
            return None
    else:
        raw = entrada.get("file_path")
        if not raw:
            return None
        path = normalizar(ctx.project, str(raw))
        if path.startswith("/") or _DRIVE.match(path) or _en_delivery(ctx, path) is not None:
            return None
    sesion = str(data.get("session_id") or "-")
    if sesion in _sesiones(ctx, "sesiones-con-control.json"):
        return None
    if not _anotar_sesion(ctx, "avisos-lectura-sin-control.json", sesion):
        return None
    return (
        f"Tako: leíste {path} sin expediente abierto y sin la skill tako-delivery:control. Si el pedido es construir, "
        "corregir o cambiar comportamiento, cargá tako-delivery:control ahora, antes de editar nada: la pieza la "
        "escribe el Constructor después de `tako new`. Si es otra cosa (una pregunta, una lectura), seguí. "
        "Este aviso sale una vez por sesión."
    )


def _aviso_sin_expediente(ctx: Ctx, data: dict) -> str | None:
    """A1 (decisión del Director, 14/12): en un repo con delivery/ y sin expediente abierto, la primera escritura
    de Control fuera de delivery/ en la sesión recibe un aviso. No bloquea: sin expediente puede ser trabajo
    que no es de delivery (ensayo 11 de la rc.9: Control escribió la pieza sin abrir expediente)."""
    herramienta = data.get("tool_name")
    if herramienta not in _ESCRITURAS and herramienta != "Bash" or data.get("agent_type") or data.get("agent_id"):
        return None
    if not ctx.home.is_dir() or activo_abierto(ctx) is not None:
        return None
    entrada = data.get("tool_input") or {}
    if herramienta == "Bash":
        # N9-17: en los triviales de rc.16 Control también escribió la pieza por Bash, y el aviso no salía.
        comando = str(entrada.get("command") or "")
        path = next((p for p in _escritos_por_bash(ctx, comando) if _en_delivery(ctx, p) is None), None)
        if not path and _ESCRIBE_PYTHON.search(comando):
            # N9-24: en los triviales de rc.19 Control escribió la pieza con un heredoc de Python (open(p, 'w')).
            path = next(iter(_archivos_mencionados(ctx, comando)), None)
        if not path:
            return None
    else:
        raw = entrada.get("file_path") or entrada.get("notebook_path") or entrada.get("path")
        if not raw:
            return None
        path = normalizar(ctx.project, str(raw))
        if _en_delivery(ctx, path) is not None:
            return None
    marca = ctx.home / ".tako" / "avisos-sin-expediente.json"
    try:
        vistas = list(cargar_json(marca)) if marca.is_file() else []
    except (ValueError, TypeError):
        vistas = []
    sesion = str(data.get("session_id") or "-")
    if sesion in vistas:
        return None
    marca.parent.mkdir(parents=True, exist_ok=True)
    guardar_json(marca, (vistas + [sesion])[-50:])
    return (
        f"Tako: escribiste {path} sin expediente abierto, en un repo con delivery/. Si es trabajo de delivery "
        "(construir, corregir, cambiar comportamiento), abrí el expediente (`tako new …`) y seguí el flujo: la pieza "
        "la escribe el Constructor. Si no es delivery, seguí. Este aviso sale una vez por sesión."
    )


_ESCRIBE_PYTHON = re.compile(r"""open\([^)]*['"][wax]|\.write_(text|bytes)\(|shutil\.(copy|move)""")
_NOMBRE_ARCHIVO = re.compile(r"""[\w./\\:~-]*\w\.[A-Za-z0-9]{1,8}\b""")


def _archivos_mencionados(ctx: Ctx, comando: str) -> list[str]:
    """Archivos del repo, fuera de delivery/, que un comando nombra (heredocs incluidos) y que existen. Sirve para
    avisar, no para bloquear: un nombre que el comando no toca también cuenta."""
    salida: list[str] = []
    for m in _NOMBRE_ARCHIVO.finditer(comando):
        texto = m.group(0).strip("'\"")
        ruta = _ruta_local(texto, ctx.project)
        if ruta is None or not ruta.is_file():
            continue
        rel = normalizar(ctx.project, str(ruta))
        if rel.startswith("/") or _DRIVE.match(rel) or rel.split("/", 1)[0] in DIRS_DEPENDENCIAS | {".git"}:
            continue
        if _en_delivery(ctx, rel) is None and rel not in salida:
            salida.append(rel)
    return salida


def _escritos_por_bash(ctx: Ctx, comando: str) -> list[str]:
    """Rutas del proyecto que un comando de shell escribe a la vista (redirecciones, sed -i, tee, cp…)."""
    salida: list[str] = []
    for seg in _segmentos(_sin_heredocs(comando)):
        for destino in _destinos_bash(seg):
            ruta = _ruta_local(destino, ctx.project)
            if ruta is None:
                continue
            rel = normalizar(ctx.project, str(ruta))
            if not (rel.startswith("/") or _DRIVE.match(rel)) and rel.split("/", 1)[0] not in DIRS_DEPENDENCIAS:
                salida.append(rel)
    return salida


def post_tool(ctx: Ctx, data: dict) -> None:
    """Mide el contexto tras cada herramienta (habla solo cuando el nivel sube) y avisa A1."""
    try:
        from takolib import economia

        economia.observar(ctx, data)
    except Exception:
        pass  # es un piloto: nunca estorba
    try:
        _skill_de_tako(ctx, data)
    except Exception:
        pass
    try:
        aviso = _aviso_sin_expediente(ctx, data) or _aviso_lectura_sin_control(ctx, data)
    except Exception:
        aviso = None
    texto = _medir_contexto(ctx, data)
    partes = [t for t in (aviso, texto) if t]
    if partes:
        _contexto("PostToolUse", "\n".join(partes))


def _medir_contexto(ctx: Ctx, data: dict) -> str | None:
    try:  # heartbeat de los leases del nacimiento vivo de esta sesión; nunca rompe la medición
        locks.renovar(ctx, data.get("session_id"))
    except Exception:
        pass
    agente = data.get("agent_id")
    rol = rol_tako(data.get("agent_type"))
    clave_ = contexto.clave(data)
    medida = contexto.medir(data, ctx.home)
    if medida is None:
        return None
    nivel = medida.get("nivel") or contexto.nivel(medida["pct"], contexto.umbrales(ctx.home))
    estado = contexto.estado(ctx.home)
    anterior = estado.get(clave_)
    if not isinstance(anterior, dict):
        anterior = {"nivel": anterior}  # hasta rc.29 se guardaba solo el nivel
    previo = str(anterior.get("nivel") or "ok")
    ahora_ = {"nivel": nivel, "rol": rol or data.get("agent_type"), "transcript": str(contexto.ruta_transcript(data) or "")}
    if medida.get("fuente_ventana") in ("hook", "statusline"):  # la ventana real queda para cuando el hook no la traiga
        ahora_.update(ventana=medida["ventana"], fuente_ventana=medida["fuente_ventana"])
    nueva = {**anterior, **ahora_}
    if nueva != anterior:
        estado.pop(clave_, None)
        estado[clave_] = nueva
        # sesiones viejas: el archivo no crece sin tope
        guardar_json(ctx.home / "contexto.json", dict(list(estado.items())[-50:]))
    propio = data.get("_nacimiento")  # la sesión que abrió `tako despachar` también es un oficio
    if agente and data.get("agent_type") and rol is None:
        return None  # un agente que no es de Tako no tiene un contrato HANDSHAKE que entregar
    if contexto.rango(nivel) <= contexto.rango(previo):
        return None  # igual, o bajó (compactó o reinició): se re-arma, no se avisa
    cruzo_checkpoint = contexto.rango(previo) < contexto.rango("checkpoint") <= contexto.rango(nivel)
    if cruzo_checkpoint and not agente and not propio and activo_abierto(ctx) is not None:
        cp.checkpoint(ctx, "contexto")
    return contexto.mensaje(nivel, medida, es_l2=bool(agente or propio))


def _artefacto_propio(ctx: Ctx, rel: str | None, exp: dict | None) -> bool:
    """L12: un L2 escribe su contrato en delivery/artefactos/<su expediente>/, fuera de paquetes/."""
    if exp is None or rel is None:
        return False
    pref = f"artefactos/{exp['id']}/".casefold()
    resto = rel.casefold()
    return resto.startswith(pref) and not resto.startswith(pref + "paquetes/") and ".." not in resto


def _exp_del_evento(ctx: Ctx, data: dict) -> dict | None:
    """Expediente de quien llama: el de su nacimiento si es un oficio identificado; si no, el activo de la sesión."""
    id_ = data.get("_expediente") or (_expediente_de(ctx, data) if rol_tako(data.get("agent_type")) else None)
    if id_:
        from takolib.store import cargar_expediente, existe_expediente

        if existe_expediente(ctx, str(id_)):
            exp = cargar_expediente(ctx, str(id_))
            return None if exp.get("estado") in TERMINALES else exp
    return activo_abierto(ctx)


def pre_write(ctx: Ctx, data: dict) -> None:
    """Una herramienta puede tocar varios archivos a la vez (un parche de Codex): todos tienen que estar permitidos."""
    entrada = data.get("tool_input") or {}
    if not entrada.get("parche"):
        return _pre_write_uno(ctx, data)
    rutas = entrada.get("rutas") or []
    if not rutas and (rol_tako(data.get("agent_type")) or (_exp_del_evento(ctx, data) and not _ajena(ctx, data))):
        raise Bloqueo("no reconozco qué archivos toca ese parche: usá el formato `*** Add|Update|Delete File: RUTA`.")
    for ruta in rutas:
        _pre_write_uno(ctx, {**data, "tool_input": {"file_path": ruta}})


def _anotacion_de_control(path: str) -> bool:
    """Un borrador en la carpeta temporal o la memoria de Claude no es pieza. Lista cerrada: el resto de fuera del repo
    (settings, plugins, otro worktree) se sigue negando. `path` ya viene normalizada: absoluta es fuera del proyecto."""
    import tempfile

    if not Path(path).is_absolute():
        return False
    try:
        real = Path(path).resolve()
        if real.is_relative_to(Path(tempfile.gettempdir()).resolve()):
            return not any((p / ".git").exists() for p in real.parents)
        partes = real.relative_to((Path.home() / ".claude" / "projects").resolve()).parts
        return len(partes) == 3 and partes[1] == "memory" and real.suffix.casefold() == ".md"
    except (OSError, ValueError):
        return False


def _pre_write_uno(ctx: Ctx, data: dict) -> None:
    entrada = data.get("tool_input") or {}
    raw = entrada.get("file_path") or entrada.get("notebook_path") or entrada.get("path")
    path = normalizar(ctx.project, str(raw)) if raw else ""
    rel = _en_delivery(ctx, path) if raw else None
    rol_l2 = rol_tako(data.get("agent_type"))
    if rol_l2 and rol_l2 != "constructor" and _artefacto_propio(ctx, rel, _exp_del_evento(ctx, data)):
        return
    if rol_l2 == "archivista":
        raise Bloqueo(
            "archivista es de solo lectura: solo escribís tu contrato en el path ESCRIBI del paquete."
        )
    if not raw:
        return
    if rol_l2:
        _exigir_alta(ctx, rol_l2)
    if rel is not None and _protegido(rel):
        raise Bloqueo(
            f"{path} es estado de Tako (L0/tablero/sesión/ledger): no se edita a mano. Usá el CLI `tako` "
            "(`tako set`, `tako add`, `tako bitacora`, …)."
        )
    exp = _exp_del_evento(ctx, data)
    if exp is None or _ajena(ctx, data):
        return
    rol = rol_tako(data.get("agent_type"))
    es_subagente = bool(data.get("agent_type") or data.get("agent_id"))
    if rol is None and es_subagente:
        return  # subagente ajeno a Tako
    if rol is None:
        if rel is not None or _anotacion_de_control(path):
            return
        raise Bloqueo(
            f"Control no produce pieza ({path}) mientras {exp['id']} está abierto: "
            "R-NACER(Constructor) con `tako nacer --rol constructor …`. "
            "Si esto no es parte del expediente: `tako pause`."
        )
    if rol != "constructor":
        raise Bloqueo(
            f"{rol} no escribe la pieza: solo tu contrato, en el path ESCRIBI del paquete. Solo el Constructor escribe código."
        )
    if rel is not None:
        raise Bloqueo("el Constructor no escribe dentro de delivery/: eso es de Control.")
    propio = data.get("_nacimiento")
    nac = next((n for n in cp.vivos(exp) if (n.get("id") == propio if propio else n.get("rol") == rol)), None)
    motivo = perfiles.revocado(ctx, nac)
    if motivo:
        raise Bloqueo(motivo)
    _exigir_lock(ctx, exp, path)


# ---------- AUD-07: lo que un oficio puede leer ----------

_POR_EXPEDIENTE = frozenset({"expedientes", "artefactos", "evidencia", "handshake"})
_LEE_DE_TODOS = frozenset({"", "indice.md", "vistas", "proyecto.md", "oficio", "compartido.json", "conocimiento.json", "mapa", "inventario.json",
                           "capacidades.json", "perfiles.json", "lab"})


def _expediente_de(ctx: Ctx, data: dict) -> str | None:
    """El expediente del agente: el de su nacimiento si los hooks lo vincularon; si no, el activo."""
    if data.get("_expediente"):
        return str(data["_expediente"])
    v = (cargar_sesion(ctx).get("agentes") or {}).get(str(data.get("agent_id") or ""))
    if isinstance(v, dict) and v.get("expediente"):
        return str(v["expediente"])
    exp = activo_abierto(ctx)
    return str(exp["id"]) if exp else None


def _es_del_expediente(nombre: str, exp_id: str) -> bool:
    """`CAS-0001`, `CAS-0001.json` o `CAS-0001-1.md` son del expediente CAS-0001; `CAS-00012…` no. N9-52 (corrida 24): el
    traspaso `handshake/CAS-0001-1.md` del propio expediente se negaba por el sufijo `-1`."""
    n, e = nombre.casefold(), exp_id.casefold()
    return n == e or n.startswith((e + ".", e + "-"))


def _padre_de(ctx: Ctx, propio: str | None) -> str | None:
    if not propio:
        return None
    try:
        from takolib.store import cargar_expediente

        return cargar_expediente(ctx, propio).get("padre") or None
    except Exception:
        return None


def _motivo_lectura(rel: str, propio: str | None, padre: str | None = None) -> str | None:
    """Por qué un oficio no puede leer `rel` (relativa a la carpeta de Tako). None si puede. Del expediente padre se leen
    sus artefactos (N9-28: el Definidor de CAO-0002 necesitaba el diseño de CAO-0001), no su estado."""
    partes = [p for p in rel.split("/") if p not in ("", ".")]
    cabeza = partes[0].casefold() if partes else ""
    if cabeza in _POR_EXPEDIENTE:
        if len(partes) > 1 and propio and _es_del_expediente(partes[1], propio):
            return None
        if cabeza == "artefactos" and len(partes) > 2 and padre and partes[1].casefold() == padre.casefold() \
                and "paquetes" not in (x.casefold() for x in partes[2:]):
            return None
        return f"{rel} no es de tu expediente ({propio or 'ninguno'})"
    return None if cabeza in _LEE_DE_TODOS else f"{rel} es estado interno de Tako"


def pre_read(ctx: Ctx, data: dict) -> None:
    """Read, Grep y Glob de un oficio: su expediente y el conocimiento del repo. «No leas otros expedientes» escrito en
    el paquete no alcanza; esto lo hace cumplir. Control, la persona y los agentes ajenos a Tako no pasan por acá."""
    rol = rol_tako(data.get("agent_type"))
    if rol is None:
        return
    _exigir_alta(ctx, rol)
    entrada, propio = data.get("tool_input") or {}, _expediente_de(ctx, data)
    rutas = [str(entrada[k]) for k in ("file_path", "notebook_path", "path") if entrada.get(k)]
    if data.get("tool_name") == "Glob" and entrada.get("pattern"):
        fijo = re.split(r"[*?\[{]", str(entrada["pattern"]), maxsplit=1)[0]
        rutas.append("/".join(x for x in (str(entrada.get("path") or ""), fijo) if x))
    for raw in rutas:
        rel = _en_delivery(ctx, normalizar(ctx.project, raw))
        if rel is None:
            continue
        if rel == "" and data.get("tool_name") in ("Grep", "Glob"):
            raise Bloqueo(f"{rol}: buscar en toda {ctx.home.name}/ trae otros expedientes. Buscá en {ctx.home.name}/artefactos/{propio or 'TU-ID'}/ o en {ctx.home.name}/vistas/.")
        motivo = _motivo_lectura(rel, propio, _padre_de(ctx, propio))
        if motivo:
            raise Bloqueo(f"{rol}: {motivo}. Leé solo lo que tu paquete lista en LEE; si falta algo, devolvé HUECOS.")


def _lecturas_ajenas(ctx: Ctx, data: dict, rol: str, segmentos: list[str]) -> None:
    """Lo mismo que `pre_read`, para la shell: rutas de Tako que el comando nombra y `tako get ID` de otro."""
    propio = _expediente_de(ctx, data)
    nombre = re.escape(ctx.home.name)
    for seg in segmentos:
        if _TAKO.match(seg + " "):
            for id_ in re.findall(r"\b[A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*-\d{3,}\b", seg.split("tako", 1)[1]):
                # Solo un expediente que existe: N-0002 o E-0001 tienen la misma forma y son de otra cosa (N5-06).
                if re.search(r"\sget\b", seg) and id_ != propio and (ctx.home / "expedientes" / f"{id_}.json").is_file():
                    raise Bloqueo(f"{rol}: {id_} no es tu expediente ({propio or 'ninguno'}).")
            continue
        for m in re.finditer(rf"(?<![\w-]){nombre}(?:[/\\]([^\s'\"|;&<>)]*))?(?![\w-])", seg, re.IGNORECASE):
            rel = normalizar(ctx.project, (m.group(1) or "").replace("\\", "/"))
            if rel == "":
                raise Bloqueo(f"{rol}: no recorras toda {ctx.home.name}/, trae otros expedientes. Nombrá el archivo de tu paquete.")
            motivo = _motivo_lectura(rel, propio, _padre_de(ctx, propio))
            if motivo:
                raise Bloqueo(f"{rol}: {motivo}.")


def _exigir_lock(ctx: Ctx, exp: dict, path: str) -> None:
    """El Constructor escribe `path` solo con el lease write vigente de su T (Write/Edit y, desde la rc.7, Bash)."""
    veredicto = locks.verificar_escritura(ctx, exp, path)
    if veredicto is True:
        return
    if veredicto:
        raise Bloqueo(veredicto)
    for lk in cargar_tablero(ctx).get("locks_globales") or []:
        if lk.get("modo") == "write" and cubre(ctx.project, lk.get("path") or "", path) and lk.get("id") != exp["id"]:
            raise Bloqueo(
                f"{path} tiene write-lock de {lk.get('id')} ({lk.get('tarea')}): dos Ejecutar no escriben "
                "el mismo path. Devolvé BLOQUEO."
            )
    raise Bloqueo(
        f"{path} no está en files_write de tu T: si hace falta tocarlo es un desvío de alcance → devolvé BLOQUEO "
        "nombrando el archivo (Control lo agrega con `tako lock`)."
    )


# Rutas de estado de Tako que un comando de shell no puede tocar (deny por defecto, ver `pre_bash`).
_ESTADO_DIR = ("expedientes", "ledger", "memoria", "mapa", "handshake", ".tako", ".local", "oficio", "perfiles", "lab/campanas", "lab/regresion")
_ESTADO_ARCHIVO = (
    r"tablero\.json", r"sesion\.[A-Za-z0-9]+", "HALT", r"config\.json", r"jira-cola\.json",
    r"contexto\.json", r"\.hooks_off", r"capacidades\.json", r"perfiles\.json", r"inventario\.json", r"compartido\.json",
    r"conocimiento\.json", r"routing\.json", r"lab/sellos\.json", r"lab/calidad\.jsonl",
)
# Lectores puros: solo leen. Se comparan por nombre de comando (sin ruta ni .exe), sin mayúsculas.
_LECTORES = frozenset({
    "cat", "type", "head", "tail", "less", "more", "grep", "rg", "findstr", "ls", "dir", "wc",
    "get-content", "select-string", "gc",
})
_GIT_LECTURA = frozenset({"status", "diff", "log", "show"})


def _re_protegido_bash(nombre: str) -> re.Pattern[str]:
    nombre = re.escape(nombre)
    dirs = "|".join(re.escape(d) for d in _ESTADO_DIR).replace("/", r"[/\\]")
    archivos = "|".join(_ESTADO_ARCHIVO).replace("/", r"[/\\]")
    return re.compile(rf"{nombre}[/\\](({dirs})([/\\]|\b|$)|({archivos})(?![\w.-]))", re.IGNORECASE)


_SUSTITUYE = re.compile(r"\$\(|`|[<>]\(")
_PREFIJO_LECTOR = re.compile(r"^(?:(?:do|then|else)\s+)?(?:timeout\s+\d+[smh]?\s+)?")
# `sed -n` solo con un rango de líneas: con otro script puede escribir (`w archivo`) o ejecutar (`e`).
_SED_N = re.compile(r"""^sed\s+-n\s+(['"]?)\d+(?:,(?:\d+|\$))?p\1(?:\s+(?!-)[^\s]+)+\s*$""")


def _lector_puro(segmento: str) -> bool:
    """True si el segmento solo lee: comando en lista blanca, sin redirecciones ni escritura."""
    if _escribe(segmento) or _ENCADENA_ESCRIBE.search(re.sub(r"'[^']*'|\"[^\"]*\"", '""', _A_NULL.sub(" ", segmento))):
        return False
    if _SUSTITUYE.search(re.sub(r"'[^']*'", "''", segmento)):
        return False  # `cat "$(cp x y)"`: entre comillas dobles también se ejecuta
    segmento = _PREFIJO_LECTOR.sub("", segmento)
    if _SED_N.match(segmento):
        return True
    palabras = segmento.split()
    if not palabras:
        return False
    cmd = re.split(r"[/\\]", palabras[0].strip("\"'"))[-1].casefold()
    cmd = re.sub(r"\.(exe|cmd|bat)$", "", cmd)
    if cmd == "git":
        resto = [p for p in palabras[1:] if not p.startswith("-")]
        return bool(resto) and resto[0].casefold() in _GIT_LECTURA
    return cmd in _LECTORES


_GATE_AUTO = re.compile(r"\bgate\b.*--auto\b", re.IGNORECASE)
_INSTALA_EXTERNO = re.compile(r"\bexternos\s+(instalar|quitar)\b", re.IGNORECASE)
_TAKO_HUMANO = re.compile(r"TAKO_HUMANO", re.IGNORECASE)
_MODOS_SIN_PREGUNTA = frozenset({"bypassPermissions", "dontAsk"})


def _acciones_humanas(data: dict, segmentos: list[str]) -> list[tuple[str, str, str]]:
    """GOV-01/ADV-07: acciones protegidas del CLI en el comando. Bloquea lo que ya se sabe que no puede pasar.

    Un agente no se declara humano (TAKO_HUMANO en un comando que no es una lectura pura), un subagente no
    aprueba, y en un modo de permisos que no pregunta (bypassPermissions, dontAsk) la persona corre el comando
    en su terminal. Lo que queda se devuelve para que `_pedir_humano` pregunte al final, si nada más bloquea."""
    for seg in segmentos:
        if _TAKO_HUMANO.search(seg) and not _lector_puro(seg):
            raise Bloqueo("TAKO_HUMANO no lo declara un agente: esa variable es de la persona en su terminal.")
    halladas = [h for seg in segmentos if not _lector_puro(seg) for h in humano.acciones_en_segmento(seg)]
    if not halladas:
        return []
    accion, objeto, comando = halladas[0]
    para_persona = f"Esta acción la decide la persona. Pedile que la corra {humano.para_terminal(comando, data.get('cwd'))}"
    if data.get("agent_type") or data.get("agent_id"):
        raise Bloqueo(f"un oficio no aprueba ({accion} {objeto}). {para_persona}".replace("  ", " "))
    if data.get("permission_mode") in _MODOS_SIN_PREGUNTA or data.get("_runtime") == runtimes.CODEX:
        raise Bloqueo(para_persona)  # Codex no sabe preguntar desde un hook: si se le contesta «ask», ejecuta igual
    return halladas


def _pedir_humano(ctx: Ctx, data: dict, halladas: list[tuple[str, str, str]]) -> None:
    """permissionDecision "ask" + una marca de un solo uso por comando (la consume humano.exigir_humano)."""
    for _, _, comando in halladas:
        humano.escribir_marca(ctx.home, comando, data.get("session_id"))
    detalle = "; ".join(f"{a} {o}".strip() for a, o, _ in halladas)
    motivo = (
        f"Tako: acción protegida ({detalle}). La decide la persona: confirmá solo si la pediste vos. "
        f"Comando: {' | '.join(c for _, _, c in halladas)}"
    )
    sys.stdout.write(
        json.dumps(
            {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                    "permissionDecisionReason": motivo}},
            ensure_ascii=False,
        )
        + "\n"
    )


# ---------- T4 (rc.7): escrituras del Constructor por Bash contra files_write ----------

_HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_][\w-]*)\1")
_REDIRIGE = frozenset({">", ">>", "&>", "&>>", ">|"})
_A_NADA = frozenset({"/dev/null", "nul", "$null", "/dev/stdout", "/dev/stderr"})
_PS_DESTINO = ("-destination",)
_PS_RUTA = ("-path", "-filepath", "-literalpath")
_PS_ESCRIBEN = frozenset({
    "set-content", "add-content", "clear-content", "out-file", "new-item", "remove-item", "copy-item",
    "move-item", "rename-item",
})


def _sin_heredocs(comando: str) -> str:
    """Saca el cuerpo de los heredocs (`cat > f <<'EOF' … EOF`): es contenido, no comandos ni redirecciones."""
    salida: list[str] = []
    fin: str | None = None
    for linea in comando.split("\n"):
        if fin is not None:
            if linea.strip() == fin:
                fin = None
            continue
        salida.append(linea)
        hallado = _HEREDOC.findall(linea)
        if hallado:
            fin = hallado[-1][1]
    return "\n".join(salida)


def _sin_heredocs_literales(comando: str) -> str:
    """N9-62 (corrida 29): saca el cuerpo de un heredoc con el delimitador entre comillas (`<<'EOF'`, `<<"EOF"`): bash
    no expande nada ahí. Un `python - <<'EOF'` con «"- `git branch`"» adentro se negaba por acentos graves en dobles.
    El cuerpo de un `<<EOF` sin comillas se sigue mirando: ahí los acentos graves sí se ejecutan."""
    salida: list[str] = []
    fin: str | None = None
    for linea in comando.split("\n"):
        if fin is not None:
            if linea.strip() == fin:
                fin = None
            continue
        salida.append(linea)
        hallado = _HEREDOC.findall(linea)
        if hallado and hallado[-1][0]:
            fin = hallado[-1][1]
    return "\n".join(salida)


_CONSUME_TEXTO = re.compile(r"""(?:^|[;&|(]\s*|\s)(?:cat|tee)(?:\s+-a)?\s*(?:>>?\s*\S+\s*)?<<""")


def _sin_heredocs_de_texto(comando: str) -> str:
    """N9-33 (corrida 17): como `_sin_heredocs`, pero solo para los heredocs que consume `cat` o `tee`: su cuerpo es
    el texto de un archivo. Un `cat > README.md <<'EOF'` con «/delivery/x» adentro (una URL de una prueba) se negaba
    como lectura de estado. El cuerpo de `python - <<EOF` sí se mira: ahí un intérprete puede abrir archivos."""
    salida: list[str] = []
    fin: str | None = None
    for linea in comando.split("\n"):
        if fin is not None:
            if linea.strip() == fin:
                fin = None
            continue
        salida.append(linea)
        hallado = _HEREDOC.findall(linea)
        if hallado and _CONSUME_TEXTO.search(linea):
            fin = hallado[-1][1]
    return "\n".join(salida)


_ENTORNO_INOCUO = re.compile(r"^(?:PYTHONIOENCODING|PYTHONUTF8)=[\w-]+\s+")


def _abre_heredoc(texto: str) -> bool:
    """True si al final de `texto` la shell leería un `<<` como operador: ni entre comillas, ni escapado, ni comentario."""
    comilla, previo, i = "", "\n", 0
    while i < len(texto):
        c = texto[i]
        if comilla:
            if c == "\\" and comilla == '"':
                i += 1
            elif c == comilla:
                comilla = ""
        elif c == "\\":
            i += 1
            if i >= len(texto):
                return False
        elif c in "'\"":
            comilla = c
        elif c == "#" and previo in " \t\n;&|(":
            fin = texto.find("\n", i)
            if fin < 0:
                return False
            i = fin
            c = "\n"
        previo = c
        i += 1
    return not comilla


def _sin_heredocs_de_tako(comando: str) -> str:
    """Saca el cuerpo de un heredoc literal (`<<'E'`) que solo leen `tako` o `cat … | tako`: es el texto de un traspaso.
    Sin comillas en el delimitador, o con otro comando en la línea (`cat <<'E' | bash`), el cuerpo se sigue mirando."""
    salida: list[str] = []
    fin: str | None = None
    for linea in comando.split("\n"):
        if fin is not None:
            if linea.strip() == fin:
                fin = None
            continue
        salida.append(linea)
        hallado = _HEREDOC.findall(linea)
        if len(hallado) == 1 and hallado[0][0] and _abre_heredoc("\n".join([*salida[:-1], linea[: _HEREDOC.search(linea).start()]])):
            segs = [_ENTORNO_INOCUO.sub("", s) for s in _segmentos(linea)]
            de_tako = [bool(_TAKO.match(s + " ")) for s in segs]
            if any(de_tako) and all(t or re.match(r"cat\s*<<", s) for t, s in zip(de_tako, segs)):
                fin = hallado[0][1]
    return "\n".join(salida)


def _tokens(segmento: str) -> list[str]:
    import shlex

    try:
        lex = shlex.shlex(segmento, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        return list(lex)
    except ValueError:
        return segmento.split()


def _posicionales(args: list[str], con_valor: tuple[str, ...] = ()) -> list[str]:
    out: list[str] = []
    saltear = False
    for a in args:
        if saltear:
            saltear = False
            continue
        if a in con_valor:
            saltear = True
            continue
        if a.startswith("-") and a != "-":
            continue
        out.append(a)
    return out


# T8 (rc.12): gestores de paquetes. El subcomando que cambia dependencias escribe el manifiesto (y su lock, que
# va con él: util.LOCK_DE). La carpeta de dependencias (node_modules, .venv) no es pieza de la T.
_GESTORES = {
    "npm": ("package.json", {"init", "install", "i", "add", "uninstall", "remove", "rm", "un", "update", "up", "upgrade", "dedupe"}),
    "pnpm": ("package.json", {"init", "install", "i", "add", "remove", "rm", "uninstall", "update", "up"}),
    "yarn": ("package.json", {"init", "install", "add", "remove", "upgrade", "up"}),
    "bun": ("package.json", {"init", "install", "i", "add", "remove", "rm", "update"}),
    "poetry": ("pyproject.toml", {"add", "remove", "lock", "install", "update"}),
    "uv": ("pyproject.toml", {"add", "remove", "lock", "sync"}),
    "pipenv": ("Pipfile", {"install", "uninstall", "lock", "update"}),
    "cargo": ("Cargo.toml", {"add", "remove", "update"}),
    "bundle": ("Gemfile", {"install", "add", "update", "lock"}),
    "composer": ("composer.json", {"install", "require", "remove", "update"}),
    "go": ("go.mod", {"get", "mod"}),
}


def _destinos_bash(segmento: str, es_dir=None) -> list[str]:
    """Rutas que un segmento de shell escribe o borra, hasta donde el texto lo dice.

    Mira redirecciones (`>`, `>>`, `&>`), `tee`, `sed -i`, `cp`, `mv`, `rm`, `touch`, `truncate`, los cmdlets
    de escritura de PowerShell y, desde la rc.12, los gestores de paquetes (`npm install` escribe package.json y
    su lock). No ve lo que escribe un script o un intérprete (`python x.py`, `node -e`, `npm run`), ni rutas con
    variables, comodines o `~`: eso sigue siendo LIMITE CONOCIDO, y lo cubre `tako validar` comparando PIEZAS
    con files_write."""
    toks = _tokens(segmento)
    destinos: list[str] = []
    palabras: list[str] = []
    i = 0
    while i < len(toks):
        t = toks[i]
        siguiente = toks[i + 1] if i + 1 < len(toks) else ""
        if t.isdigit() and siguiente[:1] in (">", "<") and re.search(rf"(?<![\w./-]){t}[<>]", segmento):
            i += 1  # N9-14: el 2 de `2>/dev/null` es un descriptor, no un archivo
            continue
        if t in (">&", "<&", "&>") and (siguiente.isdigit() or siguiente == "-"):
            i += 2  # `2>&1`, `>&-`: a otro descriptor, no a un archivo
            continue
        if t in _REDIRIGE:
            if i + 1 < len(toks):
                destinos.append(toks[i + 1])
            i += 2
            continue
        if t and all(c in "<>&|;()" for c in t):
            i += 1
            continue
        palabras.append(t)
        i += 1
    if not palabras:
        return destinos
    cmd = re.sub(r"\.(exe|cmd|bat)$", "", re.split(r"[/\\]", palabras[0])[-1].casefold())
    args = palabras[1:]
    if cmd in _GESTORES:
        manifiesto, subs = _GESTORES[cmd]
        pos = _posicionales(args, ("--prefix", "-C", "--cwd", "--dir"))
        sub = pos[0] if pos else ("install" if cmd in ("npm", "yarn", "pnpm", "bun") else "")
        if sub.casefold() in subs:
            dir_c = next((args[k + 1] for k, a in enumerate(args[:-1]) if a in ("--prefix", "-C", "--cwd", "--dir")), "")
            destinos.append(f"{dir_c.rstrip('/')}/{manifiesto}" if dir_c else manifiesto)
    elif cmd == "tee":
        destinos += _posicionales(args)
    elif cmd == "sed" and any(a.startswith("-i") or a.startswith("--in-place") for a in args):
        pos = _posicionales(args, ("-e", "-f", "--expression", "--file"))
        con_script = any(a in ("-e", "-f", "--expression", "--file") or a.startswith(("--expression=", "--file="))
                         for a in args)
        destinos += pos if con_script else pos[1:]
    elif cmd in ("cp", "mv"):
        pos = _posicionales(args, ("-t", "--target-directory", "-S", "--suffix"))
        dir_t = next((args[k + 1] for k, a in enumerate(args[:-1]) if a in ("-t", "--target-directory")), None)
        dir_t = dir_t or next((a.split("=", 1)[1] for a in args if a.startswith("--target-directory=")), None)
        if dir_t:
            fuentes, dest = pos, dir_t
            destinos += [f"{dest.rstrip('/')}/{Path(f).name}" for f in fuentes]
        elif len(pos) >= 2:
            fuentes, dest = pos[:-1], pos[-1]
            if dest.endswith("/") or len(fuentes) > 1 or (es_dir is not None and es_dir(dest)):
                destinos += [f"{dest.rstrip('/')}/{Path(f).name}" for f in fuentes]
            else:
                destinos.append(dest)
        else:
            fuentes = []
        if cmd == "mv":
            destinos += fuentes
    elif cmd in ("rm", "touch", "unlink"):
        destinos += _posicionales(args)
    elif cmd == "truncate":
        destinos += _posicionales(args, ("-s", "--size", "-r", "--reference"))
    elif cmd in _PS_ESCRIBEN:
        bajos = [a.casefold() for a in args]
        valor = next((args[k + 1] for k, a in enumerate(bajos[:-1]) if a in _PS_DESTINO), None)
        valor = valor or next((args[k + 1] for k, a in enumerate(bajos[:-1]) if a in _PS_RUTA), None)
        if valor is None:
            pos = [a for a in args if not a.startswith("-")]
            valor = pos[0] if pos else None
        if valor:
            destinos.append(valor)
    return [d for d in destinos if d and d.casefold() not in _A_NADA]


def _ruta_local(texto: str, base: Path | None) -> Path | None:
    """Ruta de shell a Path absoluto (Git Bash `/c/…` incluido). None si tiene variables, comodines o un `~usuario`,
    o si es relativa y no se sabe en qué carpeta está parado el comando. `~` y `$HOME` son la carpeta de la persona
    (N9-72: `cd ~/tmp-swe && pip install --target .` quedaba sin mirar)."""
    casa = re.match(r"^(?:~|\$HOME|\$\{HOME\}|\$USERPROFILE)(?=/|\\|$)", texto)
    if casa:
        texto = Path.home().as_posix() + texto[casa.end():]
    if re.search(r"[$*?`{}]", texto) or texto.startswith("~"):
        return None
    m = re.match(r"^/([a-zA-Z])(/.*)?$", texto)
    if m and sys.platform == "win32":
        texto = f"{m.group(1).upper()}:{m.group(2) or '/'}"
    elif sys.platform == "win32" and re.match(r"^/tmp(/|$)", texto):
        # N9-20 (corrida 8): en Git Bash, /tmp es la carpeta temporal del usuario. Sin esto, `/tmp/p.mjs` caía
        # como un archivo del proyecto y el hook lo negaba por files_write.
        import tempfile

        texto = tempfile.gettempdir() + texto[len("/tmp"):]
    elif sys.platform == "win32" and texto.startswith("/") and not texto.startswith("//"):
        return None  # otra ruta de MSYS (/usr, /etc…): no se sabe a dónde apunta
    ruta = Path(texto)
    if ruta.is_absolute():
        return ruta
    return base / ruta if base is not None else None


_CAMBIA_DIR = frozenset({"cd", "pushd", "set-location", "sl", "chdir"})
_PIP_DIR = ("--target", "-t", "--prefix", "--root")


def _carpetas_creadas(palabras: list[str]) -> list[str]:
    """N9-72 (corrida 32): carpetas que crea un segmento (`mkdir`, `pip install --target|--prefix|--root`). Dentro del
    repo no pasan por el lock (crear la carpeta de una pieza es normal); afuera son escrituras en la máquina de la
    persona."""
    if not palabras:
        return []
    cmd = re.sub(r"\.(exe|cmd|bat)$", "", re.split(r"[/\\]", palabras[0])[-1].casefold())
    args = palabras[1:]
    if cmd in ("mkdir", "md", "new-item"):
        return _posicionales(args, ("-m", "--mode", "-itemtype", "-ItemType"))
    if cmd.startswith("python") and args[:2] == ["-m", "pip"]:
        cmd, args = "pip", args[2:]
    elif cmd == "uv" and args[:1] == ["pip"]:
        cmd, args = "pip", args[1:]
    if cmd in ("pip", "pip3") and args[:1] == ["install"]:
        dirs = [args[k + 1] for k, a in enumerate(args[:-1]) if a in _PIP_DIR]
        return dirs + [a.split("=", 1)[1] for a in args if a.startswith(tuple(f"{x}=" for x in _PIP_DIR if x.startswith("--")))]
    return []


def _temporal() -> str:
    import tempfile

    return Path(tempfile.gettempdir()).as_posix()


def _en_temporal(ruta: Path) -> bool:
    import tempfile

    bases = {Path(tempfile.gettempdir())} | {Path(os.environ[v]) for v in ("TEMP", "TMP", "TMPDIR") if os.environ.get(v)}
    if sys.platform != "win32":
        bases.add(Path("/tmp"))
    try:
        r = Path(os.path.abspath(ruta))
    except (OSError, ValueError):
        return False
    for b in bases:
        try:
            r.relative_to(Path(os.path.abspath(b)))
            return True
        except ValueError:
            continue
    return False


def _escrituras_del_constructor(ctx: Ctx, data: dict, exp: dict, comando: str) -> None:
    """T4 (rc.7): lo que el Constructor escribe por Bash pasa por el mismo lock que Write/Edit.

    Sigue los `cd` del propio comando (`cd public/js; cat > app.js`). Fuera del proyecto solo vale la carpeta
    temporal del sistema (N9-20)."""
    base: Path | None = Path(str(data.get("cwd") or ctx.project))
    for seg in _segmentos(_sin_heredocs(comando)):
        if _TAKO.match(seg + " "):
            continue
        palabras = [t for t in _tokens(seg) if not (t and all(c in "<>&|;()" for c in t))]
        if palabras and palabras[0].casefold() in _CAMBIA_DIR:
            destino = next((p for p in palabras[1:] if not p.startswith("-")), None)
            base = _ruta_local(destino, base) if destino else None
            continue
        aqui = base
        for carpeta in _carpetas_creadas(palabras):
            ruta = _ruta_local(carpeta, base)
            if ruta is None:
                continue
            rel = normalizar(ctx.project, str(ruta))
            if (rel.startswith("/") or _DRIVE.match(rel)) and not _en_temporal(ruta):
                raise Bloqueo(
                    f"el Constructor escribe solo en su files_write o en la carpeta temporal del sistema ({_temporal()}), "
                    f"no en {rel}. Si hace falta algo afuera del repo, devolvé BLOQUEO y que lo decida la persona."
                )
        for destino in _destinos_bash(seg, lambda d: (aqui is not None and (aqui / d).is_dir())):
            ruta = _ruta_local(destino, base)
            if ruta is None:
                continue
            rel = normalizar(ctx.project, str(ruta))
            if rel.startswith("/") or _DRIVE.match(rel):
                if _en_temporal(ruta):
                    continue  # la carpeta temporal del sistema: pruebas, salidas, borradores
                # N9-20 (corrida 8): `cd /c/tmp_tz && npm init -y && npm i …` dejó basura en la máquina de la persona.
                raise Bloqueo(
                    f"el Constructor escribe solo en su files_write o en la carpeta temporal del sistema ({_temporal()}), "
                    f"no en {rel}. Si hace falta algo afuera del repo, devolvé BLOQUEO y que lo decida la persona."
                )
            if _en_delivery(ctx, rel) is not None:
                raise Bloqueo(
                    f"el Constructor no escribe dentro de delivery/ ({rel}), tampoco por Bash. Tu contrato va como "
                    "mensaje final: Control lo guarda en el artefacto."
                )
            if any(rel == d or rel.startswith(d + "/") for d in DIRS_DEPENDENCIAS):
                continue  # lo que genera una herramienta o un gestor no es pieza (node_modules, .playwright-cli)
            _exigir_lock(ctx, exp, rel)


_MATA_POR_NOMBRE = re.compile(
    r"(?i)(?<![\w-])(?:taskkill\b[^;&|]*[/-]im\b|killall\b|pkill\b|stop-process\b[^;&|]*-name\b|kill\s+-[^;&|]*\$\(\s*pgrep)"
)


def _grave_en_dobles(comando: str) -> bool:
    """True si hay un acento grave dentro de comillas dobles (sustitución de comandos de bash). Fuera de comillas
    se toma como intencional; entre comillas simples bash no lo ejecuta."""
    comilla = ""
    i = 0
    while i < len(comando):
        c = comando[i]
        if comilla == '"':
            if c == "\\":
                i += 2
                continue
            if c == "`":
                return True
            if c == '"':
                comilla = ""
        elif comilla == "'":
            if c == "'":
                comilla = ""
        elif c == "\\":
            i += 2
            continue
        elif c in "'\"":
            comilla = c
        i += 1
    return False


_ASIGNA_CLI = re.compile(
    r"""(?:^|[;&|\n(]\s*|\s)(?:export\s+)?([A-Za-z_]\w*)=("[^"$`]*"|'[^']*'|[^\s;&|"'$`]+)""")
_RUTA_CLI = re.compile(r"""^(?:.*[/\\])?(?:tako(?:\.py)?|git(?:\.exe)?)$""")


def _expandir_cli(comando: str) -> str:
    """N9-26 (corrida 11): `T=".../bin/tako"; "$T" git commit --tarea T-01 -m …` no se reconocía como el CLI y el
    hook lo negaba como un commit sin clave. Una variable asignada en el mismo comando con una ruta literal al CLI
    (o a git, para que `"$G" commit` también se mire) se expande; es lo mismo que haber escrito la ruta. Nada que se arme en tiempo de ejecución se expande."""
    for m in _ASIGNA_CLI.finditer(comando):
        nombre, valor = m.group(1), m.group(2)
        ruta = valor[1:-1] if valor[:1] in "\"'" else valor
        if not _RUTA_CLI.match(ruta):
            continue
        citada = '"' + ruta + '"'
        comando = re.sub(r'"\$\{?' + nombre + r'\}?"|\$\{' + nombre + r'\}|\$' + nombre + r'\b', lambda _m: citada, comando)
    return comando


def pre_bash(ctx: Ctx, data: dict) -> None:
    """Deny por defecto sobre el estado de Tako (SEC-02/ADV-08 parcial).

    Todo segmento que menciona una ruta de estado protegida (delivery/expedientes, tablero.json, sesion.*,
    ledger, memoria, mapa, HALT, config.json, jira-cola.json, .tako…) se bloquea salvo (a) invocaciones del CLI
    `tako` sin escritura y (b) lectores puros en lista blanca (cat, head, grep, ls, Get-Content, git
    status/diff/log/show…). Intérpretes con código en línea (`python -c`, heredocs, `node -e`, `pwsh -c`,
    `bash -c`…), cmdlets de escritura y redirecciones sobre esas rutas caen en el deny.

    Constructor (rc.7, T4): además, cada ruta que el comando escribe a la vista (redirecciones, tee, sed -i,
    cp, mv, rm, touch, cmdlets de PowerShell) pasa por el mismo lock que Write/Edit (`_escrituras_del_constructor`).

    LIMITE CONOCIDO: si el comando ejecuta un script (`python algo.py`, `node x.js`) no se puede saber qué
    escribe y pasa; tampoco se ve una ruta armada en tiempo de ejecución ni un `cd delivery` seguido de una
    ruta relativa. La garantía real llega con el estado transaccional (lote 2).
    """
    comando = str((data.get("tool_input") or {}).get("command") or "")
    if not comando.strip():
        return
    limpio = _expandir_cli(comando.strip())
    rol_l2 = rol_tako(data.get("agent_type"))
    if rol_l2:
        _exigir_alta(ctx, rol_l2)
        _lecturas_ajenas(ctx, data, rol_l2, _segmentos(_sin_heredocs_de_texto(limpio)))
    if rol_l2 == "archivista":
        if _ARCHIVISTA_OK.match(limpio) and not _ENCADENA.search(limpio):
            return
        # N5-05: en Codex no hay una herramienta Read, los archivos se leen con la shell. Leer, y nada más que leer, se permite.
        if data.get("_runtime") == runtimes.CODEX and all(_lector_puro(s) or _ARCHIVISTA_OK.match(s + " ") for s in _segmentos(limpio)):
            return
        raise Bloqueo("archivista es de solo lectura: en Bash solo `tako jira ver`, `tako jira buscar` y `tako get`.")
    protegido = _re_protegido_bash(ctx.home.name)
    exp = _exp_del_evento(ctx, data)
    segmentos = _segmentos(limpio)
    if rol_l2 and any(_GATE_AUTO.search(seg) for seg in segmentos if not _lector_puro(seg)):
        raise Bloqueo(f"{rol_l2} no aprueba gates.")
    if rol_l2 and any(_INSTALA_EXTERNO.search(seg) for seg in segmentos if not _lector_puro(seg)):
        raise Bloqueo(f"{rol_l2} no instala ni quita especialistas: anotá `EXTERNO AUSENTE: <nombre>` en tu contrato y seguí a mano.")
    if (data.get("tool_name") != "PowerShell" and any(_TAKO.match(seg + " ") for seg in segmentos)
            and _grave_en_dobles(_sin_heredocs_literales(limpio))):  # en PowerShell el acento grave es escape, no ejecuta
        raise Bloqueo(
            "ese `tako` lleva acentos graves dentro de comillas dobles: bash ejecuta lo que encierran (T12: "
            "`npm install` dentro de un --hacer corrió de verdad) y el texto se pierde del paquete. Usá comillas "
            "simples, o sacá los acentos graves."
        )
    if (exp is not None or rol_tako(data.get("agent_type"))) and _MATA_POR_NOMBRE.search(limpio):
        raise Bloqueo(
            "eso termina todos los procesos con ese nombre, también los de la persona (T14). Terminá solo el "
            "proceso que lanzaste, por su PID (`kill <pid>`, `taskkill /PID <pid> /T /F`, `Stop-Process -Id <pid>`)."
        )
    humanas = _acciones_humanas(data, segmentos)
    if any(_TOMA.search(seg) for seg in segmentos):
        if not _tomar(ctx, data, " ".join(s for s in segmentos if _TOMA.search(s))):
            exp = None  # la dueña tiene trabajo vivo: esta sesión sigue siendo ajena
    elif _ajena(ctx, data):
        exp = None  # sesión ajena: solo se protege la escritura sobre delivery/
    for seg in _segmentos(_sin_heredocs_de_tako(limpio)):
        seg = _ENTORNO_INOCUO.sub("", seg)
        es_tako = bool(_TAKO.match(seg + " "))
        # `tako` se exime por segmento: en `tako get; git commit -m x` el commit se sigue mirando.
        if es_tako and not _escribe(seg.split("tako", 1)[1]):
            continue
        if exp is not None and _curl_escribe(seg) and _es_jira(seg):
            raise Bloqueo("a Jira se escribe solo con el CLI: `tako jira crear|editar|estado|vincular|comentar`.")
        es_commit = bool(_GIT_COMMIT.match(seg) or _GIT_COMMIT.search(seg) and not _lector_puro(seg))
        if exp is not None and es_commit:
            from takolib.git import clave as clave_git

            if clave_git(exp) not in seg:
                raise Bloqueo(
                    f"commit sin la clave {clave_git(exp)}: usá `tako git commit --tarea T-0N -m \"…\"`."
                )
        # El mensaje de un commit no es una ruta: se mira sin lo que está entre comillas.
        texto = re.sub(r"'[^']*'|\"[^\"]*\"", '""', seg) if es_commit else seg
        if protegido.search(texto) and not _lector_puro(seg):
            raise Bloqueo(
                "ese comando toca estado de Tako (expedientes, tablero, sesión, ledger, memoria, mapa, config, "
                "HALT) y no es una lectura pura: solo el CLI `tako` lo escribe. Se permite leer con "
                "cat/head/tail/grep/rg/ls/git diff… y `tako …`. Llamá al CLI como `tako` o por su ruta, no desde "
                "una función o un alias: el hook no ve qué hace una función."
            )
    if exp is not None and rol_tako(data.get("agent_type")) == "constructor":
        _escrituras_del_constructor(ctx, data, exp, comando)
    if humanas:
        _pedir_humano(ctx, data, humanas)


def pre_agent(ctx: Ctx, data: dict) -> None:
    entrada = data.get("tool_input") or {}
    rol = rol_tako(entrada.get("subagent_type"))
    if rol is None:
        return
    _exigir_alta(ctx, rol)
    if data.get("_nacimiento"):
        raise Bloqueo("un oficio no lanza a otro: devolvé tu contrato y Control decide.")
    if data.get("_runtime") == runtimes.CODEX:
        raise Bloqueo(
            f"en Codex un subagente hereda esta conversación y no nace limpio. Corré `tako nacer --rol {rol} …` y después "
            "`tako despachar`: le abre al oficio una sesión propia, con su modelo y su sandbox."
        )
    exp = activo_abierto(ctx)
    if exp is None:
        raise Bloqueo(
            f"no hay expediente activo para nacer a {rol}: `tako new …` o `tako activo ID`, después `tako nacer`."
        )
    if cp.hay_halt(ctx):
        raise Bloqueo("hay HALT de un corte: `tako restart` antes de nacer a nadie (R-RETORMAR).")
    if exp.get("estado") == "bloqueada":
        raise Bloqueo("expediente bloqueada: no nace nadie. Esperá la respuesta del usuario y `tako desbloquear`.")
    gate = cp.gate_pendiente(exp)
    if gate:
        raise Bloqueo(f"gate {gate} pendiente: no nace nadie hasta que el usuario responda.")
    prompt = str(entrada.get("prompt") or "").replace("\\", "/")
    vivos = [n for n in cp.vivos(exp) if n.get("rol") == rol]
    if not vivos:
        raise Bloqueo(
            f"no hay nacimiento vivo para {rol}: corré `tako nacer --rol {rol} …` antes de despachar "
            "(checkpoint + paquete + nacimiento=vivo)."
        )
    for nac in vivos:
        paquete = str(nac.get("paquete") or "")
        if paquete and paquete in prompt and (ctx.project / paquete).is_file():
            _exigir_modelo(ctx, nac, rol, entrada.get("model"))
            _encolar_vinculo(ctx, data, exp["id"], str(nac.get("id")), rol)
            return
    raise Bloqueo(
        f"el prompt de {rol} tiene que traer el path del paquete que imprimió `tako nacer` "
        f"({vivos[0].get('paquete')}): el rol recibe el paquete, no el chat."
    )


def _exigir_modelo(ctx: Ctx, nac: dict, rol: str, pedido: object) -> None:
    """IMR-03: el `model` del Agent tiene que ser el del lock del nacimiento (o el de la política si es viejo)."""
    lock = nac.get("modelo_lock") if isinstance(nac.get("modelo_lock"), dict) else None
    pol = routing.politica(ctx)
    if lock is None:
        lock = {"modelo": routing.modelo_para(ctx, rol)}
    motivo = routing.verificar_solicitado(lock, pedido, pol["permitidos"])
    if motivo:
        raise Bloqueo(motivo.replace("el oficio nace", f"el oficio {rol} nace", 1))


def _buscar_tokens(obj: object, prof: int = 0) -> dict | None:
    """Uso en un tool_response: {in, out, cache_read, cache_creation}. Enteros estrictos; lo demás no se toma."""
    if prof > 6:
        return None

    def _n(v: object) -> int | None:
        return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None

    if isinstance(obj, dict):
        ent = _n(obj.get("input_tokens", obj.get("inputTokens")))
        sal = _n(obj.get("output_tokens", obj.get("outputTokens")))
        if ent is not None and sal is not None:
            return {
                "in": ent,
                "out": sal,
                "cache_read": _n(obj.get("cache_read_input_tokens")),
                "cache_creation": _n(obj.get("cache_creation_input_tokens")),
            }
        total = _n(obj.get("totalTokens", obj.get("total_tokens")))
        if total:
            return {"in": total, "out": 0, "cache_read": None, "cache_creation": None}
        for valor in obj.values():
            hallado = _buscar_tokens(valor, prof + 1)
            if hallado:
                return hallado
    elif isinstance(obj, list):
        for valor in obj:
            hallado = _buscar_tokens(valor, prof + 1)
            if hallado:
                return hallado
    return None


def post_agent(ctx: Ctx, data: dict) -> None:
    entrada = data.get("tool_input") or {}
    rol = rol_tako(entrada.get("subagent_type"))
    ses = cargar_sesion(ctx)
    ses["heartbeat"] = ahora()
    if rol is not None:
        exp = activo_abierto(ctx)
        prompt = str(entrada.get("prompt") or "").replace("\\", "/")
        nac_id = None
        nac_hallado: dict = {}
        if exp is not None:
            for nac in cp.pendientes(exp):
                if nac.get("rol") == rol and str(nac.get("paquete") or "") in prompt:
                    nac_id = nac.get("id")
                    nac_hallado = nac
                    break
        if nac_id:
            resp = data.get("tool_response")
            uso = None
            fuente = "desconocido"
            resuelto = ledger.modelo_resuelto(resp)
            ruta = ledger.ruta_transcript_agente(data)
            agente_id = str(resp.get("agentId") or "") if isinstance(resp, dict) else ""
            if agente_id:
                _vincular(ses, agente_id, exp.get("id") if exp else None, nac_id,
                          ruta or ledger.ruta_prevista(data, agente_id), exp)
                cola = [x for x in (ses.get("por_vincular") or []) if isinstance(x, dict)]
                ses["por_vincular"] = [x for x in cola if (x.get("expediente"), x.get("nacimiento")) != (exp.get("id"), nac_id)]
            rutas = _transcripts_del_nacimiento(ses, exp.get("id") if exp else None, nac_id)
            if ruta is not None and str(ruta) not in rutas:
                rutas.append(str(ruta))
            suma = ledger.medir_varios(rutas) if rutas else None
            if suma:
                uso, fuente = suma, "medido_transcript"
                resuelto = resuelto or suma.get("modelo")
            if uso is None:
                uso = _buscar_tokens(resp)
                if uso:
                    fuente = "medido_hook"
            pend = ses.get("tokens_pendientes")
            if not isinstance(pend, dict):
                pend = {}
            lock = nac_hallado.get("modelo_lock") if isinstance(nac_hallado.get("modelo_lock"), dict) else None
            if lock is None:
                lock = {"modelo": routing.modelo_para(ctx, rol)}
            motivo = routing.verificar_resuelto(lock, resuelto, routing.politica(ctx)["permitidos"])
            if motivo:
                auditoria.registrar(
                    ctx.home,
                    tipo="discrepancia_modelo",
                    evento="post-agent",
                    actor=rol,
                    sesion=data.get("session_id"),
                    motivo=f"{nac_id}: {motivo}",
                    entrada=json.dumps(resp, default=str)[:2000],
                )
            dato = {
                "fuente": fuente,
                "modelo": resuelto or "desconocido",
                "discrepante": bool(motivo),
            }
            if uso:
                dato.update({k: uso.get(k) for k in ledger.CAMPOS_USO})
            else:
                dato.update({"in": 0, "out": 0, "cache_read": None, "cache_creation": None})
                claves = sorted(resp) if isinstance(resp, dict) else type(resp).__name__
                asincrono = isinstance(resp, dict) and resp.get("status") == "async_launched"
                if not asincrono:  # en segundo plano el uso llega con SubagentStop
                    with (ctx.home / "hooks.log").open("a", encoding="utf-8") as fh:  # L4: qué trae el payload real
                        fh.write(f"{ahora()} post-agent sin uso en tool_response: {claves}\n")
            pend[nac_id] = dato
            ses["tokens_pendientes"] = pend
            # Claude Code 2.1.346 lanza el Agent en segundo plano (status async_launched): este payload no trae uso.
            # Se recuerda agentId → nacimiento para que SubagentStop mida el transcript del subagente al terminar.
    guardar_sesion(ctx, ses)


def _vincular(ses: dict, agente: str, exp_id: str | None, nac_id: str, transcript: Path | str | None, exp: dict | None = None) -> None:
    """agentId → nacimiento (y dónde queda su transcript). Lo llaman SubagentStart, PostToolUse(Agent) y
    SubagentStop; el primero que lo ve lo vincula, así un agente cortado antes de terminar igual queda."""
    agentes = ses.get("agentes") if isinstance(ses.get("agentes"), dict) else {}
    dato = dict(agentes.pop(agente, None) or {})
    dato.update({"nacimiento": nac_id, "expediente": exp_id})
    if transcript:
        dato["transcript"] = str(transcript)
    if "contexto" not in dato and exp:
        nac = next((n for n in cp.nacimientos(exp) if n.get("id") == nac_id), None)
        if nac:
            dato["contexto"] = medicion.contexto_nacimiento(exp, nac)
    agentes[agente] = dato
    ses["agentes"] = dict(list(agentes.items())[-50:])


def _transcripts_del_nacimiento(ses: dict, exp_id: str | None, nac_id: str) -> list[str]:
    agentes = ses.get("agentes") if isinstance(ses.get("agentes"), dict) else {}
    return [
        str(v["transcript"]) for v in agentes.values()
        if isinstance(v, dict) and v.get("nacimiento") == nac_id and v.get("transcript")
        and (exp_id is None or v.get("expediente") in (None, exp_id))
    ]


def subagent_stop(ctx: Ctx, data: dict) -> None:
    """Mide el transcript del subagente al terminar (agent_transcript_path, deduplicado por message.id)."""
    _anotar_vivo(ctx, data, None)
    _medir(ctx, data)
    agente = str(data.get("agent_id") or "")
    ruta = data.get("agent_transcript_path")
    if data.get("_runtime") == runtimes.CODEX and ruta:
        _medir(ctx, {**data, "transcript_path": ruta, "session_id": agente})  # en Codex cada agente es un hilo aparte
    if not agente or not ruta:
        return
    ses = cargar_sesion(ctx)
    vinculo = (ses.get("agentes") or {}).get(agente) if isinstance(ses.get("agentes"), dict) else None
    if rol_tako(data.get("agent_type")):
        from takolib import procedencia

        real = procedencia.paquete_de(Path(str(ruta)))
        if real:  # SubagentStart y PostToolUse(Agent) escriben a la vez: el vínculo podía quedar cruzado o perderse
            from takolib.store import cargar_expediente, existe_expediente

            suyo = cargar_expediente(ctx, real[0]) if existe_expediente(ctx, real[0]) else None
            vinculo = {"expediente": real[0], "nacimiento": procedencia.nacimiento_del_paquete(suyo, real[1])}
    if not isinstance(vinculo, dict) or not vinculo.get("nacimiento"):
        return
    _vincular(ses, agente, vinculo.get("expediente"), vinculo["nacimiento"], ruta)
    # T9 (rc.12): todos los agentes del nacimiento, también el que cortó el límite de la cuenta sin SubagentStop.
    suma = ledger.medir_varios(_transcripts_del_nacimiento(ses, vinculo.get("expediente"), vinculo["nacimiento"]))
    if not suma:
        guardar_sesion(ctx, ses)
        return
    pend = ses.get("tokens_pendientes") if isinstance(ses.get("tokens_pendientes"), dict) else {}
    previo = pend.get(vinculo["nacimiento"]) if isinstance(pend.get(vinculo["nacimiento"]), dict) else {}
    dato = dict(previo)
    dato.update({k: suma.get(k) for k in ledger.CAMPOS_USO})
    dato["fuente"] = "medido_transcript"
    if not dato.get("modelo") or dato.get("modelo") == "desconocido":
        dato["modelo"] = suma.get("modelo") or "desconocido"
    pend[vinculo["nacimiento"]] = dato
    ses["tokens_pendientes"] = pend
    guardar_sesion(ctx, ses)


def _encolar_vinculo(ctx: Ctx, data: dict, exp_id: str, nac_id: str, rol: str) -> None:
    """N9-46 (corrida 21): con dos Constructores en paralelo, el que cortó el límite no quedó vinculado a su nacimiento y
    su consumo no entró al ledger. Al lanzarlo se anota qué nacimiento es; SubagentStart lo toma en el mismo orden."""
    try:
        ses = cargar_sesion(ctx)
        cola = [x for x in (ses.get("por_vincular") or []) if isinstance(x, dict)]
        cola.append({"rol": rol, "expediente": exp_id, "nacimiento": nac_id, "sesion": str(data.get("session_id") or "")})
        ses["por_vincular"] = cola[-20:]
        guardar_sesion(ctx, ses)
    except Exception:
        return  # nunca frena el lanzamiento


def _entrada_viva(ctx: Ctx, activo: dict, x: dict) -> bool:
    """N9-70: una entrada de `por_vincular` vale si su nacimiento sigue abierto en su expediente."""
    if x.get("expediente") == activo.get("id"):
        exp = activo
    else:
        from takolib.store import cargar_expediente, existe_expediente

        if not x.get("expediente") or not existe_expediente(ctx, str(x["expediente"])):
            return False
        exp = cargar_expediente(ctx, str(x["expediente"]))
        if exp.get("estado") in TERMINALES:
            return False
    return str(x.get("nacimiento")) in {str(n.get("id")) for n in cp.pendientes(exp)}


def _vincular_al_nacer(ctx: Ctx, data: dict, rol: str) -> None:
    """T9 (rc.12): el agente queda vinculado a su nacimiento apenas arranca. En la corrida ciega 3 un Constructor
    cortado por el límite de la cuenta no llegó a PostToolUse ni a SubagentStop, y sus ~169k tokens no entraron
    al ledger. Solo si hay un único nacimiento abierto de ese rol en el expediente activo."""
    agente = str(data.get("agent_id") or "")
    if not agente:
        return
    try:
        exp = activo_abierto(ctx)
        if exp is None:
            return
        abiertos = [n for n in cp.pendientes(exp) if n.get("rol") == rol]
        ses = cargar_sesion(ctx)
        if ((ses.get("agentes") or {}).get(agente) or {}).get("nacimiento"):
            return  # PostToolUse(Agent) llegó antes y lo vinculó por su paquete, que es más seguro que la cola
        ids_abiertos = {str(n.get("id")) for n in abiertos}
        # Una entrada de un lanzamiento que no arrancó, o de un nacimiento ya cerrado, no se usa.
        cola = [x for x in (ses.get("por_vincular") or []) if isinstance(x, dict)
                and not (x.get("rol") == rol and x.get("expediente") == exp.get("id") and str(x.get("nacimiento")) not in ids_abiertos)
                and _entrada_viva(ctx, exp, x)]
        # N9-70 (triviales de rc.28): quedaba una entrada de más por pedido y el Constructor del pedido siguiente se
        # vinculaba al expediente anterior; el hook le negó su propio paquete. Primero las del expediente activo.
        k = next((i for i, x in enumerate(cola) if x.get("rol") == rol and x.get("expediente") == exp.get("id")), None)
        if k is None:
            k = next((i for i, x in enumerate(cola) if x.get("rol") == rol), None)
        if k is not None:
            elegido = cola.pop(k)
            exp_id, nac_id = elegido.get("expediente"), elegido.get("nacimiento")
        elif len(abiertos) == 1:
            exp_id, nac_id = exp.get("id"), abiertos[0]["id"]
        else:
            return
        ses["por_vincular"] = cola
        _vincular(ses, agente, exp_id, str(nac_id), ledger.ruta_prevista(data, agente), exp)
        guardar_sesion(ctx, ses)
    except Exception:
        return  # el arranque del subagente no se frena por el ledger


_VIVO_MAXIMO_S = 2 * 3600  # un oficio cortado sin SubagentStop deja de contar como vivo


def _anotar_vivo(ctx: Ctx, data: dict, rol: str | None) -> None:
    """N9-37: oficios de Tako que arrancaron en esta sesión y todavía no terminaron. rol None = terminó."""
    agente = str(data.get("agent_id") or "")
    if not agente or not ctx.home.is_dir():
        return
    try:
        import time

        ses = cargar_sesion(ctx)
        vivos = ses.get("oficios_vivos") if isinstance(ses.get("oficios_vivos"), dict) else {}
        if rol is None:
            if vivos.pop(agente, None) is None:
                return
        else:
            vivos[agente] = {"rol": rol, "sesion": str(data.get("session_id") or ""), "desde": time.time()}
            vistos = [a for a in (ses.get("oficios_tako") or []) if a != agente] + [agente]
            ses["oficios_tako"] = vistos[-200:]  # N9-45: a quién no se le manda un mensaje
        ses["oficios_vivos"] = dict(list(vivos.items())[-50:])
        guardar_sesion(ctx, ses)
    except Exception:
        return  # nunca frena al oficio


def pre_mensaje(ctx: Ctx, data: dict) -> None:
    """N9-45 (corrida 21): Control le escribió con SendMessage al Liberador para que rehiciera su contrato y le sugirió
    el estado. Un oficio es independiente: su contrato no se negocia por mensaje. Si no sirve, se renace con el motivo."""
    if data.get("agent_id") or not ctx.home.is_dir():
        return
    entrada = data.get("tool_input") or {}
    destino = str(entrada.get("to") or entrada.get("recipient") or "").strip()
    if not destino:
        return
    ses = cargar_sesion(ctx)
    conocidos = set(ses.get("oficios_tako") or []) | set((ses.get("agentes") or {}).keys())
    if destino in conocidos:
        raise Bloqueo(
            "un oficio de Tako no se corrige por mensaje: su contrato es independiente. Si `tako cerrar` lo rechazó o le "
            "falta algo, renacelo con el motivo (`tako nacer --rol ROL --paso … --hacer \"…\"`) o pedí una correctiva."
        )


def subagent_start(ctx: Ctx, data: dict) -> None:
    rol = rol_tako(data.get("agent_type"))
    if rol is None:
        return
    _anotar_vivo(ctx, data, rol)
    _vincular_al_nacer(ctx, data, rol)
    _contexto(
        "SubagentStart",
        f"Sos {rol} de Tako (L2). No hablás con el usuario ni invocás otros agentes.\n"
        "Leé tu skill y el PAQUETE que viene en el prompt; solo lo que el paquete lista en LEE.\n"
        "Tu mensaje final es tu contrato de output, exacto. Si falta algo: BLOQUEO / HUECOS dentro del contrato.",
    )


def pre_compact(ctx: Ctx, data: dict) -> None:
    if data.get("agent_id"):
        return  # se compacta un subagente, que sigue trabajando: el corte es del hilo de Control
    if activo_abierto(ctx) is not None:
        cp.checkpoint(ctx, "tope_contexto", forzar=True)  # el hook no puede frenar la compactación


def session_end(ctx: Ctx, data: dict) -> None:
    if activo_abierto(ctx) is not None:
        cp.checkpoint(ctx, "apagado", forzar=True)  # la sesión se muere igual
    _medir(ctx, data)


def stop(ctx: Ctx, data: dict) -> None:
    if activo_abierto(ctx) is not None:
        cp.heartbeat(ctx, data.get("session_id"))
    _medir(ctx, data)
    _frenar_con_oficios_vivos(ctx, data)


def _frenar_con_oficios_vivos(ctx: Ctx, data: dict) -> None:
    """N9-37 (corrida 18): Control cerró el turno con un Verificador lanzado en segundo plano todavía corriendo. El
    arnés lo cortó a mitad de una prueba y el servidor que había levantado quedó huérfano. Se frena una sola vez
    (`stop_hook_active`), así un oficio que murió sin avisar no traba la sesión."""
    if data.get("stop_hook_active") or data.get("agent_id") or not ctx.home.is_dir():
        return
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "cli":
        return  # sesión interactiva: el oficio sigue solo y su entrega abre otro turno. El corte de N9-37 es de `claude -p`
    import time

    sesion = str(data.get("session_id") or "")
    vivos = (cargar_sesion(ctx).get("oficios_vivos") or {})
    ahora_s = time.time()
    activos = [v for v in vivos.values() if isinstance(v, dict) and v.get("sesion") == sesion
               and ahora_s - float(v.get("desde") or 0) < _VIVO_MAXIMO_S]
    if activos:
        roles = ", ".join(sorted({str(v.get("rol")) for v in activos}))
        raise Bloqueo(
            f"hay {len(activos)} oficio(s) de Tako todavía corriendo ({roles}). No cierres el turno: esperá su resultado "
            "y cerralo con `tako cerrar`. Si alguno levantó un servidor, que quede detenido por su PID."
        )


def _medir(ctx: Ctx, data: dict) -> None:
    """Tokens de la sesión y de sus subagentes al ledger. Si falla, se anota y se recupera en la próxima pasada."""
    ruta = data.get("transcript_path")
    if not ruta or not (ctx.home / ".tako").is_dir():
        return
    try:
        medicion.medir(ctx, ruta, runtime=str(data.get("_runtime") or runtimes.CLAUDE), sesion=str(data.get("session_id") or ""))
    except Exception as error:
        with (ctx.home / "hooks.log").open("a", encoding="utf-8") as fh:
            fh.write(f"{ahora()} medición pendiente: {type(error).__name__}: {error}\n")


EVENTOS = {
    "session-start": session_start,
    "user-prompt": user_prompt,
    "pre-write": pre_write,
    "pre-bash": pre_bash,
    "pre-agent": pre_agent,
    "pre-mensaje": pre_mensaje,
    "pre-read": pre_read,
    "post-agent": post_agent,
    "post-tool": post_tool,
    "subagent-start": subagent_start,
    "subagent-stop": subagent_stop,
    "pre-compact": pre_compact,
    "session-end": session_end,
    "stop": stop,
}

def _version(raiz: Path) -> str:
    try:
        return str(cargar_json(raiz / ".claude-plugin" / "plugin.json").get("version") or "")
    except Exception:
        return ""


def _version_fuente() -> str:
    """Versión de tako-delivery en un marketplace de directorio local (sin red). "" si no hay."""
    try:
        km = cargar_json(Path.home() / ".claude" / "plugins" / "known_marketplaces.json")
    except Exception:
        return ""
    for m in (km or {}).values():
        src = (m or {}).get("source") or {}
        base = src.get("path") if src.get("source") == "directory" else None
        if not base:
            continue
        try:
            plugins = cargar_json(Path(base) / ".claude-plugin" / "marketplace.json").get("plugins") or []
        except Exception:
            continue
        for p in plugins:
            if p.get("name") == "tako-delivery" and isinstance(p.get("source"), str):
                v = _version(Path(base) / p["source"])
                if v:
                    return v
    return ""


def clave_version(v: str) -> tuple:
    """Orden semver: 0.4.0-rc.1 < 0.4.0 y 0.3.2 < 0.4.0-rc.1. Una versión ilegible ordena como 0."""
    import re as _re

    m = _re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?", (v or "").strip())
    if not m:
        return (0, 0, 0, 0, ())
    pre = m.group(4)
    ids = tuple((0, int(x), "") if x.isdigit() else (1, 0, x) for x in pre.split(".")) if pre else ()
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), 0 if pre else 1, ids)


def _aviso_version() -> str | None:
    """Frena solo si lo cargado es MÁS VIEJO que la fuente local (falta un /plugin update). Una candidata más
    nueva cargada con --plugin-dir, o un marketplace atrasado, no es motivo para frenar."""
    cargada, fuente = _version(plugin_root()), _version_fuente()
    if cargada and fuente and clave_version(cargada) < clave_version(fuente):
        return (f"[tako-delivery] FRENÁ: cargado {cargada}, fuente {fuente}. Decile al usuario: `/plugin update` "
                "y sesión nueva. No trabajes con el plugin viejo.")
    return None


def _aviso_reload(ctx: Ctx, data: dict) -> str | None:
    """Un /plugin update a mitad de sesión: el resume o compact sigue con los agentes viejos."""
    cargada = _version(plugin_root())
    ses = cargar_sesion(ctx)
    previa = ses.get("plugin")
    if cargada and previa != cargada:
        ses["plugin"] = cargada
        guardar_sesion(ctx, ses)
        if previa and data.get("source") in ("resume", "compact"):
            return f"[tako-delivery] FRENÁ: reload a mitad ({previa} → {cargada}). Decile al usuario que abra sesión nueva."
    return None


def _aviso_alta(ctx: Ctx) -> str | None:
    """Con el alta a medias o rota: qué falta y cómo seguir. La compuerta la aplica el CLI; acá solo se informa."""
    try:
        r = alta.evaluar(ctx)
    except Exception as error:
        return f"[tako-delivery] no pude leer el alta ({type(error).__name__}): `tako arranque`."
    if r["estado"] == alta.READY:
        return None
    malo = next(q for q in r["requisitos"] if not q["ok"])
    if r["estado"] == "validacion":  # solo faltaba ver el plugin activo, y este hook es esa prueba
        return None
    return (f"[tako-delivery] alta en {r['estado']}: {malo['detalle']}. Antes de cualquier trabajo de Tako, "
            "cargá tako-delivery:control y aplicá R-ARRANQUE (`tako arranque`, `tako init`).")


def _donde_esta_el_cli(data: dict) -> str | None:
    """Claude Code pone bin/ en el PATH; Codex no. Sin esto el modelo no encuentra `tako`."""
    if data.get("_runtime") != runtimes.CODEX:
        return None
    return f'[tako-delivery] donde las instrucciones dicen `tako …`, acá se corre `python "{humano.lanzador().as_posix()}" …`.'


def _aviso_sin_alta(data: dict) -> str | None:
    """Repo sin Tako: se ofrece el alta una vez por sesión, sin tocar nada. Si la persona ya dijo que no, no se insiste."""
    try:
        lugar = ubicacion.para_instalar(_proyecto_de(data))
    except Exception:
        return None
    if alta.declinado(lugar.raiz):
        return "[tako-delivery] la persona prefirió no usar Tako en este repo: trabajá normal. Si pide delivery, se habilita con `tako init`."
    if not ubicacion.raiz_git(lugar.raiz) and lugar.raiz == Path(str(data.get("cwd") or lugar.raiz)) and not any(lugar.raiz.iterdir()):
        return None  # una carpeta vacía suelta no es un proyecto todavía
    # N1-01 (19/12): con un aviso que solo decía «ofrecé», haiku hizo el pedido sin Tako y ofreció el alta al final.
    return ("[tako-delivery] este repo no tiene el alta de Tako. Si la persona nombra a Tako o invoca un comando "
            "`/tako-delivery:…`, NO hagas todavía el trabajo pedido: hacerlo a mano no es hacerlo con Tako. Primero cargá la skill "
            "tako-delivery:control, aplicá R-ARRANQUE y preguntale si iniciás el alta (`tako init`) o si lo hacés sin Tako "
            "(`tako init --declinar`). Terminá el turno con esa pregunta. Si el pedido no nombra a Tako, trabajá normal y, "
            "al final, ofrecé el alta en una línea.")


def _session_start_unido(ctx: Ctx, data: dict, aviso: str | None) -> None:
    """Un solo JSON: el aviso de especialistas y el session_start de delivery, si hay."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        session_start(ctx, data)
    crudo = buf.getvalue().strip()
    if not aviso:
        if crudo:
            sys.stdout.write(crudo + "\n")
        return
    if not crudo:
        _contexto("SessionStart", aviso)
        return
    try:
        salida = json.loads(crudo)
        previo = salida["hookSpecificOutput"]["additionalContext"]
        salida["hookSpecificOutput"]["additionalContext"] = aviso + "\n" + previo
        sys.stdout.write(json.dumps(salida, ensure_ascii=False) + "\n")
    except Exception:
        _contexto("SessionStart", aviso + "\n" + crudo)


def _falla_cerrada(motivo: str, home: Path | None, evento: str) -> int:
    """Evento de autorización que no pudo decidir: bloquea con el motivo en stderr y lo anota en hooks.log."""
    motivo = " ".join(str(motivo).split())
    sys.stderr.write(f"Tako bloquea por seguridad: {motivo}. Arreglá con `tako doctor`\n")
    try:
        if home is not None:
            with (home / "hooks.log").open("a", encoding="utf-8") as fh:
                fh.write(f"{ahora()} {evento} BLOQUEA (falla cerrada): {motivo}\n")
    except Exception:
        pass
    return BLOQUEA


def _estado_legible(ctx: Ctx) -> None:
    """Lee L0 activo, tablero y sesión de verdad: si alguno está corrupto, levanta."""
    cargar_tablero(ctx)
    ses = cargar_sesion(ctx)
    id_ = ses.get("expediente_activo")
    if id_:
        path = ctx.home / "expedientes" / f"{id_}.json"
        if path.is_file() and not isinstance(cargar_json(path), dict):
            raise ValueError(f"{path.name} no es un objeto json")


def correr(evento: str, crudo: str | None = None) -> int:
    """Entry point de `tako hook EVENTO`. 0 = dejar pasar, 2 = bloquear. Toda denegación (exit 2) se anota en
    delivery/.tako/denegaciones.jsonl (ADV-09); el registro no puede cambiar el código de salida."""
    info: dict = {}
    codigo = 0
    try:
        codigo = _correr(evento, crudo, info)
        return codigo
    finally:
        if codigo == BLOQUEA:
            try:
                data = info.get("data") or {}
                auditoria.registrar(
                    info.get("home"),
                    tipo="denegacion",
                    evento=evento,
                    actor=rol_tako(data.get("agent_type")) or "control",
                    sesion=data.get("session_id"),
                    motivo=info.get("motivo") or "",
                    entrada=info.get("crudo"),
                )
            except BaseException:
                pass


def _correr(evento: str, crudo: str | None, info: dict) -> int:
    """Cuerpo de `correr`. Deja en `info` lo que el registro de denegaciones necesita.

    Familia de autorización (pre-write, pre-bash, pre-agent): con delivery/ en el proyecto, cualquier error
    interno, stdin inválido o estado ilegible bloquea (falla cerrada) y `.hooks_off` no la apaga. Sin delivery/
    siempre 0. Telemetría (el resto): falla abierta, anota en hooks.log.
    """
    home: Path | None = None
    autoriza = evento in AUTORIZACION
    try:
        if evento not in EVENTOS:
            return 0
        invalido: str | None = None
        data: dict = {}
        try:
            if crudo is None:
                crudo = sys.stdin.read()
            info["crudo"] = crudo
            cargado = json.loads(crudo) if crudo and crudo.strip() else None
            if isinstance(cargado, dict):
                data = runtimes.normalizar(cargado)
                info["data"] = data
            else:
                invalido = "stdin del hook no es un objeto json"
        except Exception as error:
            invalido = f"stdin del hook ilegible ({type(error).__name__})"
        avisos: list[str | None] = [_aviso_version()] if evento == "session-start" else []
        home = _home_desde(data.get("cwd"))
        info["home"] = home
        if home is None:
            if evento == "session-start":
                avisos += [_aviso_sin_alta(data), _donde_esta_el_cli(data)]
            oficio = rol_tako((data.get("tool_input") or {}).get("subagent_type")) if evento == "pre-agent" else None
            if oficio:
                info["motivo"] = f"{oficio} no puede trabajar: este repo no tiene el alta de Tako. Iniciala con `tako init`."
                sys.stderr.write(f"[tako-delivery] {info['motivo']}\n")
                return BLOQUEA
            if any(avisos):
                _contexto("SessionStart", "\n".join(a for a in avisos if a))
            return 0
        if invalido and autoriza:
            info["motivo"] = invalido
            return _falla_cerrada(invalido, home, evento)
        if (home / ".hooks_off").is_file() and not autoriza:
            return 0  # el interruptor apaga la telemetría, no las garantías P0
        ctx = Ctx(home=home, project=home.parent, plugin=plugin_root(), as_json=False, busy_ms=2000)
        if autoriza:
            _estado_legible(ctx)
        if evento != "session-end":
            alta.anotar_runtime(ctx, data, data.get("_runtime") or runtimes.CLAUDE)
            if evento in ("session-start", "user-prompt") and (home / ".tako").is_dir():
                medicion.anotar(ctx, data)
        if data.get("_nacimiento") and evento in _DE_CONTROL:
            # Sesión propia de un oficio: no retoma, no hace checkpoint ni cierra nada de Control. Solo se mide.
            if evento in ("stop", "session-end"):
                _medir(ctx, data)
            elif evento == "session-start" and data.get("source") == "compact":
                propio = next((n for n in cp.nacimientos(_exp_del_evento(ctx, data) or {}) if n.get("id") == data["_nacimiento"]), {})
                paquete = propio.get("paquete") or f"{ctx.home.name}/artefactos/{data['_expediente']}/paquetes/{data['_nacimiento']}.md"
                _contexto("SessionStart", f"Tu contexto se compactó. Releé tu paquete, {paquete}, y seguí donde estabas: no empieces de nuevo.")
            return 0
        if evento == "session-start":
            avisos += [_aviso_reload(ctx, data), _donde_esta_el_cli(data), _aviso_alta(ctx)]
            _session_start_unido(ctx, data, "\n".join(a for a in avisos if a) or None)
        else:
            EVENTOS[evento](ctx, data)
        return 0
    except Bloqueo as bloqueo:
        info["motivo"] = bloqueo.motivo
        sys.stderr.write(f"[tako-delivery] {bloqueo.motivo}\n")
        return BLOQUEA
    except BaseException as error:
        if isinstance(error, (KeyboardInterrupt, SystemExit)) and not autoriza:
            raise
        if autoriza and home is not None:
            info["motivo"] = f"{type(error).__name__}: {error}"
            return _falla_cerrada(f"{type(error).__name__}: {error}", home, evento)
        try:
            if home is not None:
                with (home / "hooks.log").open("a", encoding="utf-8") as fh:
                    fh.write(f"{ahora()} {evento} {type(error).__name__}: {error}\n")
        except Exception:
            pass
        return 0


def estado_interruptor(ctx: Ctx) -> str:
    return "off" if (ctx.home / ".hooks_off").is_file() else "on"
