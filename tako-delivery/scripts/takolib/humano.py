"""Quién pidió una acción protegida (GOV-01, ADV-07). Lote L3.

Contrato (estable; lo usan comandos.py y hooks.py):

    exigir_humano(ctx, accion: str, argv: list[str]) -> dict
        Devuelve {"fuente": <fuente>, "nivel": "local_no_autenticado", "sujeto": <str>}
        o levanta TakoError si no hay indicio de que la pidió una persona.

`argv` son los argumentos tal como los recibe el comando (sin `--json`); puede traer o no el subcomando
(`aprobar`, `gate`…): se prueban las dos formas para encontrar la marca.

Fuentes posibles:
    host_prompt         el hook pre_bash pidió confirmación al usuario en Claude Code
                        (permissionDecision "ask") y dejó una marca de un solo uso para este comando exacto
                        en delivery/.tako/marcas/<sha256 del comando normalizado>.json (caduca a los 10 min).
    terminal            el comando corre con stdin interactivo (TTY): la persona lo escribió.
    terminal_declarada  TAKO_HUMANO=1 sin TTY y sin señales de que corre dentro de una herramienta de
                        Claude Code (CLAUDECODE, CLAUDE_CODE_SESSION_ID, CLAUDE_CODE_ENTRYPOINT): scripts
                        del propio usuario.

LIMITES (por eso todo registro lleva nivel `local_no_autenticado` y GOV-01 no se declara cumplido):
    - Ninguna fuente autentica a una persona. Un agente con acceso a la máquina puede imitarlas: un script
      que abra una pty hace pasar `terminal`; un entorno limpio (`env -i`, un proceso lanzado fuera de la
      herramienta Bash) hace pasar `terminal_declarada`; un subproceso lanzado dentro de la ventana de 10 min
      de una marca vigente puede consumirla (la marca se liga a la sesión de Claude Code cuando ambas ven su
      id, pero no al proceso).
    - El hook solo ve el texto del comando: una invocación armada en tiempo de ejecución (`python -c`
      con subprocess, variables, base64) no se detecta como acción protegida. SEC-02 parcial.
    - Si el comando lo corre el usuario con el prefijo `!` de Claude Code, no está comprobado que pase por
      los hooks PreToolUse: sin marca, sin TTY y con señales de Claude Code, se rechaza y la persona debe
      correrlo en su terminal.
    - El sujeto es el usuario del sistema operativo (getpass.getuser()), no una identidad verificada.

ACCIONES_PROTEGIDAS enumera las acciones que piden humano.
"""

from __future__ import annotations

import getpass
import hashlib
import json
import os
import re
import shlex
import shutil
import sys
import tempfile
import time
from pathlib import Path

from takolib import auditoria
from takolib.errores import TakoError

ACCIONES_PROTEGIDAS = frozenset({
    "aprobar",          # tako aprobar gN|DEC-NN (y el alias tako gate gN aprobado|salteado)
    "rechazar",         # tako rechazar gN|DEC-NN
    "hecha",            # tako hecha --probado
    "unlock_forzado",   # tako unlock --forzar
    "autonomia",        # tako autonomia <nivel> distinto de consulta
    "vuelta_extra",     # tako vuelta --extra N (más intentos que el tope de la tarea)
    "modelos",          # tako modelos probar|asignar|quitar (A4/C2: los modelos los define la persona)
})

NIVEL = "local_no_autenticado"
VIGENCIA_S = 600  # una marca caduca a los 10 minutos
SENALES_AGENTE = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_ENTRYPOINT", "CODEX_THREAD_ID", "CODEX_SESSION_ID", "TAKO_NACIMIENTO")
_ESTADOS_GATE = frozenset({"aprobado", "salteado"})
# Subcomandos con los que se puede haber invocado cada acción (el alias de gate incluido).
_PREFIJOS = {
    "aprobar": (["aprobar"], ["gate"]),
    "rechazar": (["rechazar"],),
    "hecha": (["hecha"],),
    "unlock_forzado": (["unlock"],),
    "autonomia": (["autonomia"],),
    "modelos": (["modelos"],),
    "vuelta_extra": (["vuelta"],),
    "riesgo": (["externos"],),
    "conocer": (["conocer"],),
    "reorganizar": (["reorganizar"],),
    "reconciliar": (["jira", "reconciliar"],),
}
_TAKO_EN_SEGMENTO = re.compile(r"(?<![\w.-])tako(?:\.py|\.exe)?[\"']?(?=\s)(.*)$", re.IGNORECASE | re.DOTALL)


# ---------- lo que comparten el hook y el CLI ----------


def normalizar_comando(tokens: list[str]) -> str:
    """Comando normalizado: `tako` + los argumentos (sin --json, sin ruta, sin variables de entorno)."""
    limpios = [t for t in tokens if t != "--json"]
    return "tako " + " ".join(limpios)


def hash_comando(normalizado: str) -> str:
    return hashlib.sha256(normalizado.encode("utf-8")).hexdigest()


def dir_marcas(home: Path) -> Path:
    return home / ".tako" / "marcas"


def _tokens(resto: str) -> list[str]:
    resto = resto.strip()
    try:
        palabras = shlex.split(resto)
    except ValueError:
        palabras = resto.split()
    return [p.strip("\"'") for p in palabras if p.strip("\"'")]


def clasificar(tokens: list[str]) -> tuple[str, str] | None:
    """(acción, objeto) si los argumentos de `tako` son una acción protegida; si no, None."""
    t = [x for x in tokens if x != "--json"]
    if not t:
        return None
    sub, resto = t[0], t[1:]
    if "-h" in resto or "--help" in resto:
        return None  # T6b (rc.12): la ayuda no decide nada
    if sub in ("aprobar", "rechazar"):
        n = 0  # `aprobar g0 g1`: el pedido de permiso tiene que nombrar los dos
        while n < len(resto) and not resto[n].startswith("-"):
            n += 1
        return sub, " ".join(resto[:n])
    if sub == "gate":
        if "--auto" in resto:
            return None  # no es un acto de la persona: el CLI exige una delegación que ella ya dio (`delegacion.py`)
        estados = [x for x in resto if x.casefold() in _ESTADOS_GATE]
        if estados:
            gate = next((x for x in resto if x not in estados and not x.startswith("-")), "")
            return "aprobar", f"{gate} {estados[0]}".strip()
        return None
    if sub == "hecha" and "--probado" in resto:
        return "hecha", next((x for x in resto if not x.startswith("-")), "")
    if sub == "autonomia" and resto and not resto[0].startswith("-"):
        return "autonomia", resto[0]
    if sub == "modelos" and resto and resto[0] in ("probar", "asignar", "quitar", "delegar", "modo"):
        return "modelos", " ".join(x for x in resto if not x.startswith("-"))
    if sub == "vuelta" and "--extra" in resto:
        return "vuelta_extra", next((x for x in resto if re.fullmatch(r"T-\d+", x)), "")
    if sub == "unlock" and "--forzar" in resto:
        return "unlock_forzado", next((x for x in resto if not x.startswith("-")), "")
    if sub == "conocer" and resto and (resto[0] == "confirmar" or any(x.startswith("persona") for x in resto)):
        return "conocer", next((x for x in resto[1:] if x.startswith("C-")), "dato confirmado por la persona")
    if sub == "jira" and resto[:1] == ["reconciliar"] and "--tako" in resto:
        return "reconciliar", next((x for x in resto[1:] if not x.startswith("-")), "")
    if sub == "reorganizar" and resto and resto[0] in ("aplicar", "deshacer"):
        return "reorganizar", " ".join(resto[:2])
    if sub == "externos" and resto[:1] == ["instalar"] and "--acepto-riesgo" in resto:
        return "riesgo", next((x for x in resto[1:] if not x.startswith("-")), "")
    return None


_INTERPRETE_ANTES = re.compile(r"(\s|^)(-c|-Command|/c|/C|-e|--eval)\s*$")


def _solo_texto(segmento: str, pos: int) -> bool:
    """El `tako` en `pos` está dentro de un texto entre comillas que no es un comando: un --paso, un -m,
    un echo (ensayo 8 de la rc.7: `tako bitacora --quedo "falta tako hecha --probado"` se tomaba por la
    acción). Sigue contando si las comillas son de `bash -c "…"` (o `-Command`, `/c`) o encierran la ruta
    del ejecutable (`"/p/bin/tako" aprobar g2`). Si el texto igual se ejecutara por otra vía, el CLI
    sigue exigiendo a la persona (`exigir_humano`)."""
    comilla, inicio = "", -1
    for i, c in enumerate(segmento[:pos]):
        if comilla:
            if c == comilla:
                comilla = ""
        elif c in "'\"":
            comilla, inicio = c, i
    if not comilla:
        return False
    if _INTERPRETE_ANTES.search(segmento[:inicio]):
        return False
    fin = segmento.find(comilla, pos)
    cierre_tras_tako = re.match(r"tako(\.py|\.exe)?" + re.escape(comilla), segmento[pos:], re.IGNORECASE)
    return not (cierre_tras_tako and fin == pos + cierre_tras_tako.end() - 1)


_REDIRECCION = re.compile(r"^(?:\d*|&)(?:>>?|<)(?:&\d+|&-)?(.*)$")


def _sin_redirecciones(tokens: list[str]) -> list[str]:
    """N9-64 (corrida 30): `tako autonomia 2>&1 | head` (consultar) se leía como cambiar la autonomía a «2>&1».
    Una redirección no es un argumento de tako: se saca con su destino («2>&1», «> x.txt», «2>/dev/null»)."""
    salida: list[str] = []
    saltar = False
    for x in tokens:
        if saltar:
            saltar = False
            continue
        m = _REDIRECCION.match(x)
        if m:
            saltar = not m.group(1) and not re.search(r"&(\d+|-)$", x)
            continue
        salida.append(x)
    return salida


def acciones_en_segmento(segmento: str) -> list[tuple[str, str, str]]:
    """[(acción, objeto, comando normalizado)] de las invocaciones protegidas de `tako` en un segmento.

    Cubre `tako …`, `./bin/tako …`, `python …/tako.py …`, `VAR=1 tako …` y `bash -c "tako …"`."""
    hallazgos = []
    for m in _TAKO_EN_SEGMENTO.finditer(segmento):
        if _solo_texto(segmento, m.start()):
            continue
        tokens = _sin_redirecciones(_tokens(m.group(1)))
        clase = clasificar(tokens)
        if clase:
            hallazgos.append((clase[0], clase[1], normalizar_comando(tokens)))
    return hallazgos


# ---------- marcas ----------


def escribir_marca(home: Path, normalizado: str, sesion: str | None) -> Path:
    destino = dir_marcas(home) / f"{hash_comando(normalizado)}.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    datos = {"ts": time.time(), "session_id": sesion or None, "comando": normalizado}
    destino.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    return destino


def _candidatos(accion: str, argv: list[str]) -> list[str]:
    base = [a for a in argv if a != "--json"]
    if base and base[0] in ("tako", "tako.py"):
        base = base[1:]
    formas = [base] + [list(p) + base for p in _PREFIJOS.get(accion, ())]
    vistos, salida = set(), []
    for f in formas:
        n = normalizar_comando(f)
        if n not in vistos:
            vistos.add(n)
            salida.append(n)
    return salida


def _consumir_marca(ctx, accion: str, argv: list[str]) -> bool:
    ahora = time.time()
    sesion_actual = os.environ.get("CLAUDE_CODE_SESSION_ID")
    for normalizado in _candidatos(accion, argv):
        ruta = dir_marcas(ctx.home) / f"{hash_comando(normalizado)}.json"
        if not ruta.is_file():
            continue
        try:
            marca = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            marca = {}
        try:
            ruta.unlink()  # un solo uso: se borra venza o no
        except OSError:
            continue
        if not isinstance(marca, dict) or marca.get("comando") != normalizado:
            continue
        if ahora - float(marca.get("ts") or 0) > VIGENCIA_S:
            continue
        ligada = marca.get("session_id")
        if ligada and sesion_actual and ligada != sesion_actual:
            continue
        return True
    return False


# ---------- el contrato ----------


def _tty() -> bool:
    """stdin es una consola real. En Windows `isatty()` también da True para NUL (`< /dev/null`), así que se
    confirma con GetConsoleMode."""
    try:
        if not (sys.stdin and sys.stdin.isatty()):
            return False
        if os.name == "nt":
            import ctypes
            import msvcrt

            modo = ctypes.c_uint()
            handle = msvcrt.get_osfhandle(sys.stdin.fileno())
            return bool(ctypes.windll.kernel32.GetConsoleMode(ctypes.c_void_p(handle), ctypes.byref(modo)))
        return True
    except Exception:
        return False


def _dentro_de_un_agente() -> bool:
    """La shell que abre un runtime deja estas señales. Adentro, ni una terminal ni TAKO_HUMANO prueban que haya una persona:
    Codex le da una terminal de verdad a los comandos del modelo."""
    return any(os.environ.get(s) for s in SENALES_AGENTE)


def _sujeto() -> str:
    try:
        return getpass.getuser()
    except Exception:
        return os.environ.get("USERNAME") or os.environ.get("USER") or "desconocido"


def _comando_para_persona(accion: str, argv: list[str]) -> str:
    base = [a for a in argv if a != "--json"]
    subs = {p[0] for p in _PREFIJOS.get(accion, ())}
    if not base or base[0] not in subs:
        pref = _PREFIJOS.get(accion, ([accion],))[0]
        base = list(pref) + base
    return normalizar_comando(base)


_NO_COPIAR = shutil.ignore_patterns("__pycache__", "*.pyc", "tests", "evals", ".git")


def _es_temporal(raiz: Path) -> bool:
    """La carpeta donde Claude Code extrajo el plugin para una sola sesión (`--plugin-dir` con un zip, o una
    copia de trabajo bajo el temp del sistema). Al cerrar la sesión deja de existir."""
    if any(p.casefold().startswith("claude-plugin-session-") for p in raiz.parts):
        return True
    try:
        raiz.resolve().relative_to(Path(tempfile.gettempdir()).resolve())
        return True
    except (ValueError, OSError):
        return False


def _huella(raiz: Path) -> str:
    h = hashlib.sha256()
    for sub in ("scripts", "templates", ".claude-plugin"):
        for f in sorted((raiz / sub).rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                h.update(f.relative_to(raiz).as_posix().encode("utf-8") + b"\0" + f.read_bytes())
    return h.hexdigest()[:12]


def _copia_estable(raiz: Path) -> Path:
    """Copia del plugin (sin tests ni evals) en ~/.tako-delivery/cli/<versión>-<huella>/, una vez por contenido.
    TAKO_CLI_ESTABLE cambia la carpeta base."""
    try:
        version = str(json.loads((raiz / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")).get("version") or "x")
    except (OSError, ValueError):
        version = "x"
    base = Path(os.environ.get("TAKO_CLI_ESTABLE") or (Path.home() / ".tako-delivery" / "cli")).expanduser()
    destino = base / f"{re.sub(r'[^0-9A-Za-z.-]', '_', version)}-{_huella(raiz)}"
    if (destino / ".completa").is_file():
        return destino
    temporal = base / f".{destino.name}.{os.getpid()}"
    shutil.rmtree(temporal, ignore_errors=True)
    shutil.copytree(raiz, temporal, ignore=_NO_COPIAR)
    (temporal / ".completa").write_text(str(raiz), encoding="utf-8")
    try:
        temporal.rename(destino)
    except OSError:  # otro proceso la dejó lista primero
        shutil.rmtree(temporal, ignore_errors=True)
        if not (destino / ".completa").is_file():
            raise
    return destino


def lanzador() -> Path:
    """T6 (rc.12): el tako.py que la persona puede correr después, con la sesión cerrada.

    Si el plugin corre desde una carpeta temporal de sesión, los comandos para la persona apuntan a una copia
    estable del mismo contenido (corrida ciega 3: las 7 rutas temporales que recibió la persona ya no existían).
    Si la copia falla, queda la ruta del plugin."""
    from takolib.ctx import plugin_root

    raiz = plugin_root()
    if _es_temporal(raiz):
        try:
            return _copia_estable(raiz) / "scripts" / "tako.py"
        except OSError:
            pass
    return raiz / "scripts" / "tako.py"


def para_terminal(comando: str, project: Path | str | None = None) -> str:
    """T6 (rc.7): el comando como lo corre la persona en una terminal propia, fuera de Claude Code.

    Ahí `tako` no está en el PATH (lo pone Claude Code desde el bin/ del plugin): se invoca el script del
    plugin con Python, parado en la carpeta del proyecto. La ruta es la de `lanzador()`."""
    script = lanzador()
    resto = re.sub(r"^\s*tako(\.py)?\b", "", comando).strip()
    linea = f'python "{script}" {resto}'.rstrip()
    donde = f"desde la carpeta {project}, " if project else ""
    return f"en una terminal propia (fuera de Claude Code y de Codex; el prefijo `!` no cuenta), {donde}`{linea}`"


def exigir_humano(ctx, accion: str, argv: list[str]) -> dict:
    def respuesta(fuente: str) -> dict:
        return {"fuente": fuente, "nivel": NIVEL, "sujeto": _sujeto()}

    if _consumir_marca(ctx, accion, argv):
        return respuesta("host_prompt")
    if _tty() and not _dentro_de_un_agente():
        return respuesta("terminal")
    if os.environ.get("TAKO_HUMANO") == "1" and not _dentro_de_un_agente():
        return respuesta("terminal_declarada")
    comando = _comando_para_persona(accion, argv)
    motivo = f"Esta acción la decide la persona: {para_terminal(comando, getattr(ctx, 'project', None))}"
    auditoria.registrar(
        ctx.home, tipo="denegacion", evento="humano", comando=comando, actor="control",
        sesion=os.environ.get("CLAUDE_CODE_SESSION_ID"), motivo=f"{accion}: sin indicio de persona", entrada=comando,
    )
    raise TakoError(motivo)
