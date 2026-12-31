"""Especialistas del catálogo: versión fija, origen comprobado y alcance de un repo (AUD-15).

- Una **skill** se baja en un commit exacto, se escanea y se copia dentro del repo. No toca el HOME ni otros repos.
- Una **herramienta** se instala en una carpeta propia de Tako, por versión, fuera del PATH (`~/.tako/herramientas`). Se usa con
  `tako externos correr NOMBRE …`, que comprueba que no haya cambiado antes de ejecutarla.

Qué se usa en cada repo lo dice su `capacidades.json`. Acá no hay ninguna decisión global.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from takolib.ctx import Args, Ctx
from takolib.errores import TakoError
from takolib.util import ahora, cargar_json, guardar_json

# CreateProcess no ejecuta .cmd/.bat. Esos cuatro en Windows suelen ser .cmd.
_CMDS_CMD = {"npm", "npx", "uv", "claude"}
_INSTALABLES = ("skill", "herramienta")
_CORTE = "2026-12-19T00:00:00Z"  # las dependencias se resuelven como estaban ese día: ninguna versión posterior entra sola

# Cambiar un `commit` o una `version` es cambiar de código: se vuelve a escanear y a probar antes de publicarlo.
CATALOGO: dict[str, dict] = {
    "skillspector": {
        "repo": "https://github.com/NVIDIA/skillspector", "commit": "a50b9c93835c94f7d36329f11c6599abbb9c74ee",
        "version": "2.12.0", "licencia": "Apache-2.0", "modo": "herramienta", "gestor": "uv", "modulo": "skillspector",
        "detectar": [("cmd", "skillspector")], "nota": "",
    },
    "playwright-cli": {
        "repo": "https://github.com/microsoft/playwright-cli", "commit": "d699ce8a1bab86b75e25caf3c465b821b1ca24a1",
        "version": "0.1.27", "licencia": "Apache-2.0", "modo": "herramienta", "gestor": "npm", "paquete": "@playwright/cli", "entrada": "playwright-cli.js",
        "integridad": "sha512-DME+yOl1kdojXje+0sOSUUNaH+/tcRD2mfOCpvS1S0vgRf+UMuq4u8phMCUUNLcfEk/S1e+Ho47S8y4OUgFm5Q==",
        "detectar": [("cmd", "playwright-cli")],
        "nota": "solo el programa: el escáner rechaza la skill que trae, y acá no hace falta (los comandos están en externos/playwright-cli.md)",
        # N9-60 (corrida 28): por defecto bloquea `file://`, y una web que se entrega para abrir con doble clic se medía
        # con un servidor improvisado. La fuente lo llama guarda de conveniencia, no límite de seguridad.
        "entorno": {"PLAYWRIGHT_MCP_ALLOW_UNRESTRICTED_FILE_ACCESS": "1"},
        # N9-65 (corrida 30): sin esto deja `.playwright-cli/` con snapshots en la raíz del repo de la persona.
        "salida_en": "PLAYWRIGHT_MCP_OUTPUT_DIR",
    },
    "taste-skill": {
        "repo": "https://github.com/Leonxlnx/taste-skill", "licencia": "MIT", "modo": "rechazada",
        "detectar": [("skill", "design-taste-frontend")],
        "nota": "el escáner la rechazó (100/100 en el commit bada7b70eb0c, 2026-12-19)",
    },
    "awesome-design-skills": {
        "repo": "https://github.com/bergside/awesome-design-skills", "licencia": "MIT", "modo": "a_pedido", "detectar": [],
        "nota": "se pide por slug: se baja esa skill, se escanea y se suma con `tako init --agregar nombre=RUTA`",
    },
    "transitions-dev": {
        "repo": "https://github.com/Jakubantalik/transitions.dev", "licencia": "propia: uso libre, sin redistribuir la librería", "modo": "rechazada",
        "detectar": [("cmd", "transitions-dev"), ("skill", "transitions-dev")],
        "nota": "el escáner la rechazó (100/100 en el commit 60eea7cbc490, 2026-12-19)",
    },
    "ui-ux-pro-max": {
        "repo": "https://github.com/nextlevelbuilder/ui-ux-pro-max-skill", "licencia": "MIT", "modo": "rechazada",
        "detectar": [("plugin", "ui-ux-pro-max@ui-ux-pro-max-skill"), ("skill", "ui-ux-pro-max")],
        "nota": "el escáner la rechazó (100/100 en el commit 80fd422b1306, 2026-12-19)",
    },
    "ponytail": {
        "repo": "https://github.com/DietrichGebert/ponytail", "commit": "c01848810e995f356b91dfcf5d1d24fa8c5dda67",
        "licencia": "MIT", "modo": "skill",
        "skills": {"ponytail": "skills/ponytail", "ponytail-review": "skills/ponytail-review", "ponytail-audit": "skills/ponytail-audit"},
        "roles": {"constructor": ["ponytail"]},  # qué skill entra sola en LEE de cada oficio (externos/catalogo.md)
        "detectar": [("plugin", "ponytail@ponytail"), ("skill", "ponytail")], "nota": "solo las skills, sin sus hooks",
    },
    "ecc": {
        "repo": "https://github.com/affaan-m/ECC", "licencia": "MIT", "modo": "manual", "detectar": [("plugin", "ecc@ecc")],
        "nota": "es un plugin de usuario con hooks propios: no se puede fijar ni limitar a un repo, así que Tako no lo instala",
    },
    "axe-core": {
        "repo": "https://github.com/dequelabs/axe-core", "commit": "4.14.1", "version": "4.14.1", "licencia": "MPL-2.0", "modo": "herramienta",
        "gestor": "npm", "paquete": "axe-core", "entrada": "axe.min.js", "ejecuta": False,
        "integridad": "sha512-FHfa+lmNjQZfJz1q8wKqIDwC6DExcHt/pkjNQb09a3NPjCKg2rhu5qb2S4r76ASyFNNtuFooJpZe37OgudVGtQ==",
        "detectar": [], "nota": "reglas de accesibilidad que el Experience Lab corre en la página",
    },
    "graphify": {
        "repo": "https://github.com/Graphify-Labs/graphify", "commit": "05849b4d4fca94a4cba8b70501346720246106ed",
        "version": "0.9.131", "licencia": "Apache-2.0", "modo": "herramienta", "gestor": "uv", "modulo": "graphify",
        "distribucion": "graphifyy", "detectar": [("cmd", "graphify")], "nota": "",
    },
    "grill-me": {
        "repo": "https://github.com/RobMitt/grill-me-skill", "licencia": "sin licencia declarada", "modo": "manual",
        "detectar": [("skill", "grill-me")], "nota": "sin licencia, Tako no la copia",
    },
}
# gsd salió: escribe `.planning/` fijo en la raíz del repo. Lo reemplaza skills/fases (ver externos/gsd.md).

# {nombre: {commit: motivo}}. Una versión retirada deja de habilitarse en todos los repos que la tengan.
REVOCADAS: dict[str, dict[str, str]] = {}

_WEB = {"javascript", "typescript"}
_REPO_GRANDE = 1000  # ponytail: umbral fijo de archivos; ajustar si recomienda graphify de más o de menos


def home_usuario() -> Path:
    env = os.environ.get("TAKO_USER_HOME")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".tako"


def home_claude() -> Path:
    env = os.environ.get("TAKO_CLAUDE_HOME")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".claude"


def _dirs_extra() -> str:
    """Carpetas donde pip --user y `uv tool` dejan ejecutables y que a veces no están en PATH."""
    dirs = [Path.home() / ".local" / "bin"]
    try:
        import sysconfig

        esquema = "nt_user" if os.name == "nt" else "posix_user"
        dirs.append(Path(sysconfig.get_path("scripts", esquema)))
    except Exception:
        pass
    return os.pathsep.join(str(d) for d in dirs if d.is_dir())


def _buscar(cmd: str) -> str | None:
    for nombre in (cmd, cmd + ".cmd") if os.name == "nt" and cmd in _CMDS_CMD else (cmd,):
        hallado = shutil.which(nombre)
        if hallado is None:
            extra = _dirs_extra()
            hallado = shutil.which(nombre, path=extra) if extra else None
        if hallado:
            return hallado
    return None


def _hay_cmd(cmd: str) -> bool:
    return _buscar(cmd) is not None


def _hay_skill(nombre: str) -> bool:
    return (home_claude() / "skills" / nombre / "SKILL.md").is_file()


def _hay_plugin(clave: str) -> bool:
    path = home_claude() / "plugins" / "installed_plugins.json"
    if not path.is_file():
        return False
    try:
        datos = cargar_json(path)
    except (OSError, json.JSONDecodeError, UnicodeError):
        return False
    plugins = datos.get("plugins") if isinstance(datos, dict) else None
    return isinstance(plugins, dict) and clave in plugins


URL_BUILD_TOOLS = "https://visualstudio.microsoft.com/es/visual-cpp-build-tools/"
_VSWHERE = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / (
    "Microsoft Visual Studio/Installer/vswhere.exe"
)


def _hay_build_tools() -> bool:
    """skillspector depende de yara-python, que en Windows se compila con MSVC."""
    if os.name != "nt":
        return True
    if not _VSWHERE.is_file():
        return False
    try:
        salida = subprocess.run(
            [str(_VSWHERE), "-products", "*", "-requires",
             "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
            capture_output=True, text=True, timeout=30,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return bool(salida.strip())


def _error_build_tools() -> TakoError:
    return TakoError(
        "falta Microsoft C++ Build Tools (skillspector compila yara-python). "
        f"Descargalo de {URL_BUILD_TOOLS}, instalá la carga 'Desarrollo para el escritorio con C++', "
        "reiniciá la terminal y repetí `tako externos instalar`."
    )


def _checks_ok(nombre: str) -> list[str]:
    """Lo que ya está en la máquina, lo haya puesto quien lo haya puesto. No prueba versión ni origen."""
    hallados: list[str] = []
    for tipo, valor in CATALOGO[nombre]["detectar"]:
        if (tipo == "cmd" and _hay_cmd(valor)) or (tipo == "skill" and _hay_skill(valor)) or (tipo == "plugin" and _hay_plugin(valor)):
            hallados.append(f"{tipo} {valor}")
    return hallados


def _resolver(cmd: str) -> str:
    if os.path.isabs(cmd) and Path(cmd).is_file():
        return cmd
    hallado = _buscar(cmd)
    if not hallado:
        raise TakoError(f"falta {cmd} en PATH")
    return hallado


def _argv(exe: str, resto: list[str]) -> list[str] | str:
    """En Windows un .cmd pasa por cmd.exe: cada argumento va entre comillas, y lo que ni así queda quieto se rechaza."""
    if os.name != "nt" or not exe.lower().endswith((".cmd", ".bat")):
        return [exe, *resto]
    malos = [a for a in resto if re.search(r'["%\r\n]', a)]
    if malos:
        raise TakoError(f"{Path(exe).name} no recibe comillas dobles, % ni saltos de línea en un argumento: {malos[0][:80]}")
    # /s saca solo las comillas de afuera; las de adentro protegen los espacios de «C:\\Program Files» y los & | < >.
    dentro = " ".join(f'"{p}\\"' if p.endswith("\\") else f'"{p}"' for p in (exe, *resto))
    return f'"{os.environ.get("COMSPEC") or "cmd.exe"}" /d /s /c "{dentro}"'


def _correr(args: list[str], timeout: int = 900, env: dict[str, str] | None = None) -> tuple[int, str]:
    if not args:
        raise TakoError("comando vacío.")
    exe = _resolver(str(args[0]))
    # Salida a un archivo y no a un pipe: playwright-cli deja un proceso vivo que hereda el pipe y la lectura no terminaría.
    with tempfile.TemporaryFile() as salida:
        try:
            code = subprocess.run(_argv(exe, [str(parte) for parte in args[1:]]), stdin=subprocess.DEVNULL, stdout=salida,
                                  stderr=subprocess.STDOUT, timeout=timeout, env={**os.environ, **env} if env else None).returncode
        except subprocess.TimeoutExpired:
            raise TakoError(f"timeout: {_fmt(args)}")
        except OSError as error:
            raise TakoError(f"no se pudo correr {_fmt(args)}: {error}")
        salida.seek(0)
        return code, salida.read().decode("utf-8", errors="replace")


def _fmt(args: list[str]) -> str:
    return " ".join(str(parte) for parte in args)


def _ejecutar(paso: list[str], env: dict[str, str] | None = None) -> str:
    code, salida = _correr(paso, env=env)
    if code != 0:
        cola = [linea.strip() for linea in salida.splitlines()[-20:] if linea.strip()]
        raise TakoError(f"falló {_fmt(paso)}" + (f": {' | '.join(cola)}" if cola else ""))
    return salida


def _borrar(path: Path) -> None:
    def _forzar(func, ruta, _exc):  # .git trae archivos de solo lectura en Windows
        os.chmod(ruta, 0o700)
        func(ruta)

    if path.exists():
        shutil.rmtree(path, onerror=_forzar)


def _validos() -> str:
    return ", ".join(CATALOGO)


def _error_desconocidos(nombres: list[str]) -> TakoError:
    return TakoError(f"nombres desconocidos ({', '.join(nombres)}): {_validos()}.")


def _exigir(nombre: str) -> dict:
    if nombre not in CATALOGO:
        raise _error_desconocidos([nombre])
    return CATALOGO[nombre]


def _fmt_score(score: float) -> str:
    if score == int(score):
        return str(int(score))
    return str(score)


def _num_json(score: float) -> int | float:
    if score == int(score):
        return int(score)
    return score


def _texto_findings(reporte: dict) -> str:
    crudos = reporte.get("findings")
    if not isinstance(crudos, list):
        return ""
    lineas: list[str] = []
    crudos = sorted(
        (c for c in crudos if isinstance(c, dict)),
        key=lambda c: _ORDEN_SEVERIDAD.get(str(c.get("severity") or "").upper(), 9),
    )
    for item in crudos:
        if not isinstance(item, dict):
            continue
        partes = []
        for valor in (
            item.get("rule_id") or item.get("id") or "",
            item.get("severity") or "",
            item.get("file") or item.get("path") or "",
            item.get("message") or "",
        ):
            texto = " ".join(str(valor).split())
            if texto:
                partes.append(texto)
        if partes:
            lineas.append(" ".join(partes))
        if len(lineas) == 5:
            break
    if len(crudos) > len(lineas):
        lineas.append(f"(+{len(crudos) - len(lineas)} hallazgos más)")
    return " | ".join(lineas)


def _juzgar(reporte: dict, acepto: bool) -> tuple[str, float]:
    """SAFE sigue. CAUTION pide el flag. DO NOT INSTALL o score > 50 no se destraba."""
    reco = " ".join(str(reporte.get("recommendation") or "").replace("_", " ").split()).upper()
    try:
        score = float(reporte["risk_score"])
    except (TypeError, ValueError, KeyError):
        raise TakoError("escaneo falló: no se instala")
    detalle = _texto_findings(reporte)
    extra = f": {detalle}" if detalle else ""
    if reco == "DO NOT INSTALL" or score > 50:
        raise TakoError(f"NO SE INSTALA score {_fmt_score(score)}{extra}")
    if reco == "CAUTION":
        if not acepto:
            raise TakoError(
                f"CAUTION score {_fmt_score(score)}{extra}. "
                "repetí con --acepto-riesgo si el usuario lo acepta"
            )
        return "CAUTION", score
    if reco == "SAFE":
        return "SAFE", score
    raise TakoError("escaneo falló: no se instala")


def _leer_reporte(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        datos = cargar_json(path)
    except (OSError, json.JSONDecodeError, UnicodeError):
        return None
    if not isinstance(datos, dict):
        return None
    ra = datos.get("risk_assessment")
    if isinstance(ra, dict):
        # Formato real de SkillSpector 2.x: risk_assessment + issues.
        # Un CAUTION con puntaje 0 es por un análisis parcial: sin ese motivo la persona no tendría qué decidir.
        completo = datos.get("analysis_completeness") if isinstance(datos.get("analysis_completeness"), dict) else {}
        datos = {
            "recommendation": ra.get("recommendation"),
            "risk_score": ra.get("score"),
            "findings": [_issue_a_finding(i) for i in datos.get("issues") or [] if isinstance(i, dict)]
            + [{"id": "PARCIAL", "severity": "LOW", "path": f"{x.get('path') or ''}:{x.get('start_line') or ''}".strip(":"),
                "message": x.get("message")} for x in completo.get("ledger_exceptions") or [] if isinstance(x, dict)],
        }
    if "recommendation" not in datos or "risk_score" not in datos:
        return None
    return datos


_ORDEN_SEVERIDAD = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}


def _issue_a_finding(issue: dict) -> dict:
    lugar = issue.get("location") if isinstance(issue.get("location"), dict) else {}
    archivo = str(lugar.get("file") or "")
    if archivo and lugar.get("start_line"):
        archivo = f"{archivo}:{lugar['start_line']}"
    motivo = " / ".join(str(x) for x in (issue.get("category"), issue.get("pattern")) if x)
    return {"id": issue.get("id"), "severity": issue.get("severity"), "path": archivo, "message": motivo}


_PEOR = {"SAFE": 0, "CAUTION": 1, "DO NOT INSTALL": 2}


# --- fuente en un commit exacto -------------------------------------------------------------------

def _traer(nombre: str) -> Path:
    """Baja el commit fijado y comprueba que sea ese. El hash del commit cubre todo el contenido."""
    ficha = CATALOGO[nombre]
    destino = home_usuario() / "fuentes" / f"{nombre}-{ficha['commit'][:12]}"
    try:
        _borrar(destino)
        destino.mkdir(parents=True)
    except OSError as error:
        raise TakoError(f"no pude preparar {destino}: {error}")
    env = {"GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
    git = ["git", "-C", str(destino)]
    _ejecutar([*git, "init", "-q"], env)
    _ejecutar([*git, "fetch", "-q", "--depth", "1", ficha["repo"], ficha["commit"]], env)
    # Mismos bytes en todas las máquinas, sin enlaces simbólicos ni hooks de Git.
    _ejecutar([*git, "-c", "core.autocrlf=false", "-c", "core.eol=lf", "-c", "core.symlinks=false", "-c", f"core.hooksPath={destino}",
               "checkout", "-q", "--detach", "FETCH_HEAD"], env)
    if _ejecutar([*git, "rev-parse", "HEAD"], env).strip() != ficha["commit"]:
        raise TakoError(f"{nombre}: lo que se bajó no es el commit fijado {ficha['commit'][:12]}. No se instala.")
    return destino


# --- herramientas ---------------------------------------------------------------------------------

def _dir_herramienta(nombre: str) -> Path:
    return home_usuario() / "herramientas" / nombre / str(CATALOGO[nombre]["version"])


def _cmd_de(nombre: str) -> str:
    return next((v for t, v in CATALOGO[nombre]["detectar"] if t == "cmd"), nombre)


def _exe_herramienta(nombre: str) -> Path:
    base, cmd = _dir_herramienta(nombre), _cmd_de(nombre)
    if CATALOGO[nombre]["gestor"] == "npm":
        return base / "node_modules" / CATALOGO[nombre]["paquete"] / CATALOGO[nombre]["entrada"]
    return base / "bin" / (cmd + (".exe" if os.name == "nt" else ""))


def _comando(nombre: str) -> list[str]:
    """Cómo se corre la que instaló Tako. Lo de npm va directo con node, sin el .cmd intermedio."""
    exe = str(_exe_herramienta(nombre))
    return ["node", exe] if CATALOGO[nombre]["gestor"] == "npm" else [exe]


def _huella_herramienta(nombre: str) -> str:
    """sha256 de lo que se ejecuta: el lanzador, el programa y la lista cerrada de dependencias."""
    from takolib.capacidades import digest_dir

    base, ficha = _dir_herramienta(nombre), CATALOGO[nombre]
    if ficha["gestor"] == "npm":
        partes = [base / "node_modules" / Path(ficha["paquete"]), base / "node_modules" / ".package-lock.json"]
    else:
        partes = sorted(base.glob(f"entorno/**/site-packages/{ficha['modulo']}"))
    partes = [_exe_herramienta(nombre), *partes]
    if len(partes) < 2 or not all(p.exists() for p in partes):
        return ""
    return hashlib.sha256("".join(digest_dir(p) for p in partes).encode("ascii")).hexdigest()


def _manifiesto(nombre: str) -> dict:
    try:
        dato = cargar_json(_dir_herramienta(nombre) / "tako.json")
    except (OSError, ValueError):
        return {}
    return dato if isinstance(dato, dict) else {}


def hay_herramienta(nombre: str) -> bool:
    """Barato, para la compuerta: no recalcula hashes ni ejecuta."""
    return _manifiesto(nombre).get("commit") == CATALOGO[nombre]["commit"] and _exe_herramienta(nombre).is_file()


def estado_herramienta(nombre: str) -> tuple[str, str]:
    """(estado, detalle) recalculando la huella y corriendo el programa."""
    ficha, cmd = CATALOGO[nombre], _cmd_de(nombre)
    if hay_herramienta(nombre):
        if _huella_herramienta(nombre) != _manifiesto(nombre).get("digest"):
            return "cambio", f"cambió después de instalarla: `tako externos instalar {nombre} --de-nuevo`"
        if not ficha.get("ejecuta", True):
            return "verificada", f"versión {ficha['version']} fijada"
        try:
            code, _ = _correr([*_comando(nombre), "--help"], timeout=120)
        except TakoError as e:
            return "falla", e.message
        return ("verificada", f"versión {ficha['version']} fijada, responde") if code == 0 else ("falla", f"`{cmd} --help` salió con {code}")
    if ficha.get("ejecuta", True) and _hay_cmd(cmd):
        try:
            code, salida = _correr([cmd, "--version"], timeout=120)
        except TakoError as e:
            return "falla", e.message
        if code == 0 and re.search(rf"(?<![\d.]){re.escape(ficha['version'])}(?![\d.])", salida):
            return "verificada", f"la de esta máquina, versión {ficha['version']} (no la instaló Tako)"
        return "sin_fijar", f"la de esta máquina no es la versión fijada {ficha['version']}"
    return "ausente", f"{nombre} no está instalada"


_LISTAS: dict[str, list[str]] = {}  # revalidadas en esta corrida del CLI


def ejecutable(nombre: str) -> list[str]:
    """Comando del programa, revalidado antes de usarlo. Falla si no es la versión fijada."""
    clave = f"{home_usuario()}|{nombre}"
    if clave not in _LISTAS:
        est, detalle = estado_herramienta(nombre)
        if est != "verificada":
            raise TakoError(f"{nombre}: {detalle}. Instalar: `tako externos instalar {nombre}`.")
        _LISTAS[clave] = _comando(nombre) if hay_herramienta(nombre) else [_cmd_de(nombre)]
    return _LISTAS[clave]


def _paso_herramienta(nombre: str) -> tuple[list[str], dict[str, str]]:
    ficha, base = CATALOGO[nombre], _dir_herramienta(nombre)
    if ficha["gestor"] == "npm":
        return (["npm", "install", "--prefix", str(base), "--ignore-scripts", "--no-audit", "--no-fund", f"--before={_CORTE}",
                 f"{ficha['paquete']}@{ficha['version']}"], {})
    # 3.13: yara-python no publica wheel para 3.14+ y compilarlo pide MSVC.
    return (["uv", "tool", "install", "--python", "3.13", "--exclude-newer", _CORTE,
             f"{ficha.get('distribucion') or nombre} @ git+{ficha['repo']}@{ficha['commit']}"],
            {"UV_TOOL_DIR": str(base / "entorno"), "UV_TOOL_BIN_DIR": str(base / "bin")})


def _instalar_herramienta(nombre: str) -> str:
    ficha, base = CATALOGO[nombre], _dir_herramienta(nombre)
    if not _hay_cmd(ficha["gestor"]):
        donde = "https://nodejs.org" if ficha["gestor"] == "npm" else "https://docs.astral.sh/uv/getting-started/installation/"
        raise TakoError(f"falta {ficha['gestor']} para instalar {nombre}. Tako no lo instala por su cuenta: {donde}")
    if nombre == "skillspector" and not _hay_build_tools():
        raise _error_build_tools()
    paso, env = _paso_herramienta(nombre)
    try:
        _borrar(base)
        base.mkdir(parents=True)
        _ejecutar(paso, env)
        if ficha["gestor"] == "npm":
            paquetes = cargar_json(base / "node_modules" / ".package-lock.json").get("packages") or {}
            if (paquetes.get(f"node_modules/{ficha['paquete']}") or {}).get("integrity") != ficha["integridad"]:
                raise TakoError(f"{nombre}: el paquete que se bajó no es el fijado (no coincide su hash). No se instala.")
        huella = _huella_herramienta(nombre)
        if not huella:
            raise TakoError(f"{nombre}: la instalación terminó pero no está el programa esperado.")
        guardar_json(base / "tako.json", {"nombre": nombre, "version": ficha["version"], "commit": ficha["commit"], "repo": ficha["repo"],
                                          "licencia": ficha["licencia"], "digest": huella, "cuando": ahora()})
    except (TakoError, OSError, ValueError) as error:
        _borrar(base)  # a medias no queda nada
        if not isinstance(error, TakoError):
            raise TakoError(f"{nombre}: no se pudo instalar: {error}")
        if nombre == "skillspector" and "Visual C++" in error.message:
            raise _error_build_tools() from error
        raise
    _LISTAS.pop(f"{home_usuario()}|{nombre}", None)
    return f"INSTALADA {nombre} {ficha['version']} en {base.as_posix()} (fuera del PATH). Se usa con `tako externos correr {nombre} …`"


# --- skills ---------------------------------------------------------------------------------------

def _escanear_unidad(unidad: Path, salida: Path) -> dict | None:
    code, texto = _correr([*ejecutable("skillspector"), "scan", str(unidad), "--no-llm", "--format", "json", "--output", str(salida)],
                          timeout=3600)
    # 0 = score <= 50, 1 = score > 50 con reporte válido; 2 = error del escáner.
    reporte = _leer_reporte(salida) if code in (0, 1) else None
    if reporte is None:
        try:  # el motivo queda al lado del reporte, para no adivinar después
            cola = [l for l in texto.replace("\r", "\n").splitlines() if l.strip()][-15:]
            salida.with_suffix(".err").write_text(f"exit {code}\n" + "\n".join(cola), encoding="utf-8")
        except OSError:
            pass
    return reporte


def _escanear(nombre: str, fuente: Path, acepto: bool) -> dict:
    """Una skill = un escaneo. Manda la peor; una que no se pudo escanear no pasa por limpia."""
    carpeta = home_usuario() / "escaneos" / f"{nombre}-{CATALOGO[nombre]['commit'][:12]}"
    try:
        _borrar(carpeta)
        carpeta.mkdir(parents=True)
    except OSError as error:
        raise TakoError(f"escaneo falló: no se instala ({error})")
    peor, score, hallazgos, filas, sin_escanear = "SAFE", 0.0, [], [], []
    for skill, rel in CATALOGO[nombre]["skills"].items():
        reporte = _escanear_unidad(fuente / rel, carpeta / f"{skill}.json") or {}
        reco = " ".join(str(reporte.get("recommendation") or "").replace("_", " ").split()).upper()
        try:
            puntos = float(reporte["risk_score"])
        except (TypeError, ValueError, KeyError):
            puntos = -1.0
        if reco not in _PEOR or puntos < 0:
            sin_escanear.append(skill)
            continue
        reco = "DO NOT INSTALL" if puntos > 50 else reco
        filas.append({"skill": skill, "score": puntos, "recommendation": reco})
        peor, score = max(peor, reco, key=_PEOR.__getitem__), max(score, puntos)
        hallazgos += [{**h, "path": f"{skill}/{h.get('path') or ''}"} for h in reporte.get("findings") or [] if isinstance(h, dict)]
    if not filas:
        raise TakoError("escaneo falló: no se instala")
    if sin_escanear:
        hallazgos.insert(0, {"id": "SIN-ESCANEAR", "severity": "HIGH", "path": ", ".join(sin_escanear), "message": "skill sin escanear"})
        peor = max(peor, "CAUTION", key=_PEOR.__getitem__)
    combinado = {"recommendation": peor, "risk_score": score, "findings": hallazgos, "skills": filas, "sin_escanear": sin_escanear}
    guardar_json(carpeta / "resumen.json", combinado)
    veredicto, score = _juzgar(combinado, acepto)
    return {"veredicto": veredicto, "score": _num_json(score), "escaner": CATALOGO["skillspector"]["version"],
            "riesgo_aceptado": veredicto == "CAUTION"}


def _carpetas(ctx: Ctx) -> list[str]:
    """Dónde busca skills cada runtime que usa este repo."""
    try:
        vistos = set(cargar_json(ctx.home / ".tako" / "runtime.json").get("runtimes") or {})
    except (OSError, ValueError, AttributeError):
        vistos = set()
    return ([".claude/skills"] if vistos != {"codex"} else []) + ([".agents/skills"] if "codex" in vistos else [])


def estado_skill(ctx: Ctx, item: dict) -> tuple[str, str] | None:
    """(estado, detalle) de lo que Tako instaló en este repo, o None si no instaló nada. Solo lee: la usa la compuerta."""
    from takolib.capacidades import digest_dir

    inst = item.get("instalacion")
    if not isinstance(inst, dict):
        return None
    for rel, digest in (inst.get("archivos") or {}).items():
        carpeta = ctx.project / rel
        if not (carpeta / "SKILL.md").is_file():
            return "ausente", f"falta {rel}"
        if digest_dir(carpeta) != digest:
            return "cambio", f"{rel} cambió después de instalarla"
    return "presente", f"commit {str(inst.get('commit'))[:12]}, escaneo {(inst.get('escaneo') or {}).get('veredicto')}"


def sumar_a_lee(ctx: Ctx, rol: str, lee: list[str], runtime: str = "") -> list[str]:
    """LEE con las skills especialistas de este oficio: las que el repo eligió, instaló Tako y siguen habilitadas. Una del
    catálogo que se rechazó, cambió o se revocó sale, aunque alguien la haya nombrado.

    Medido: en LEE se abren 22 de 23; nombradas solo en el pedido, 0 de 36."""
    from takolib import capacidades

    seleccion, estados = capacidades.cargar(ctx)["seleccion"], capacidades.evaluar(ctx)
    fuera: set[str] = set()
    suma: list[str] = []
    for nombre, ficha in CATALOGO.items():
        item = seleccion.get(nombre)
        if ficha["modo"] != "skill" or not isinstance(item, dict):
            continue
        if not (estados.get(nombre) or {}).get("habilitada"):
            fuera |= {f"{base}/skills/{s}/skill.md" for base in (".claude", ".agents") for s in ficha["skills"]}
            continue
        carpetas = list((item.get("instalacion") or {}).get("archivos") or {})
        for skill in (ficha.get("roles") or {}).get(rol) or []:
            propias = sorted((c for c in carpetas if c.rsplit("/", 1)[-1] == skill),
                             key=lambda c: c.startswith(".agents/") != (runtime == "codex"))
            suma += [f"{c}/SKILL.md" for c in propias[:1]]
    salida = [p for p in lee if p.casefold() not in fuera]
    vistos = {p.casefold() for p in salida}
    return salida + [p for p in suma if p.casefold() not in vistos]


def navegador_de_respaldo() -> str:
    """`msedge` si es Windows, hay Edge y no hay Chrome en ninguna de las carpetas donde lo busca Playwright. Si no, vacío."""
    if os.name != "nt":
        return ""
    bases = [Path(v) for v in (os.environ.get(k) for k in ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)")) if v]

    def hay(rel: str) -> bool:
        return any((b / rel).is_file() for b in bases)

    return "msedge" if hay("Microsoft/Edge/Application/msedge.exe") and not hay("Google/Chrome/Application/chrome.exe") else ""


def _permisos(carpeta: Path) -> dict:
    """Qué podría hacer la skill: los ejecutables que trae y las herramientas que declara."""
    ejecutables = sorted(p.relative_to(carpeta).as_posix() for p in carpeta.rglob("*")
                         if p.suffix.lower() in {".py", ".sh", ".js", ".mjs", ".cjs", ".ts", ".ps1", ".bat", ".cmd", ".exe", ".rb"})
    cabecera = (carpeta / "SKILL.md").read_text(encoding="utf-8", errors="replace").split("\n---", 1)[0]
    m = re.search(r"(?m)^allowed-tools:[ \t]*(.*)$", cabecera)
    return {"ejecutables": len(ejecutables), "ejemplos": ejecutables[:5], "herramientas": m.group(1).strip() if m else None}


def _instalar_skill(ctx: Ctx, nombre: str, item: dict, acepto: bool) -> str:
    from takolib import capacidades

    ficha = CATALOGO[nombre]
    destinos = {f"{base}/{skill}": rel for base in _carpetas(ctx) for skill, rel in ficha["skills"].items()}
    viejos = (item.get("instalacion") or {}).get("archivos") or {}
    for rel in destinos:
        carpeta = ctx.project / rel
        if carpeta.exists() and (rel not in viejos or capacidades.digest_dir(carpeta) != viejos[rel]):
            raise TakoError(f"{rel} ya existe y no es la que instaló Tako, o la cambiaste. No la piso: movela o borrala y repetí.")
    ejecutable("skillspector")
    fuente = _traer(nombre)
    armadas: list[tuple[Path, Path]] = []
    try:
        for rel in ficha["skills"].values():
            if not (fuente / rel / "SKILL.md").is_file():
                raise TakoError(f"{nombre}: el commit fijado no trae {rel}/SKILL.md.")
        antes = {rel: capacidades.digest_dir(fuente / rel) for rel in ficha["skills"].values()}
        escaneo = _escanear(nombre, fuente, acepto)
        if antes != {rel: capacidades.digest_dir(fuente / rel) for rel in antes}:
            raise TakoError(f"{nombre}: los archivos cambiaron durante el escaneo. No se instala.")
        archivos: dict[str, str] = {}
        for destino, rel in destinos.items():
            final = ctx.project / destino
            nueva = final.with_name(f".tako-{final.name}")
            armadas.append((nueva, final))
            _borrar(nueva)
            shutil.copytree(fuente / rel, nueva)
            # No entra en los commits del repo: cada persona la instala desde su origen, con la misma versión.
            (nueva / ".gitignore").write_bytes(b"*\n")
            archivos[destino] = capacidades.digest_dir(nueva)
        permisos = {skill: _permisos(fuente / rel) for skill, rel in ficha["skills"].items()}
        for nueva, final in armadas:
            _borrar(final)
            os.replace(nueva, final)
        for rel in set(viejos) - set(archivos):
            _quitar_carpeta(ctx, rel, viejos[rel])
        capacidades.anotar_instalacion(ctx, nombre, {
            "commit": ficha["commit"], "repo": ficha["repo"], "licencia": ficha["licencia"], "archivos": archivos,
            "escaneo": escaneo, "permisos": permisos, "cuando": ahora()})
    except OSError as error:
        raise TakoError(f"{nombre}: no se pudo instalar: {error}. Repetí `tako externos instalar {nombre}`.")
    finally:
        for nueva, _ in armadas:
            _borrar(nueva)
        _borrar(fuente)
    n = sum(p["ejecutables"] for p in permisos.values())
    return (f"INSTALADA {nombre} en este repo: {', '.join(archivos)} · commit {ficha['commit'][:12]} · licencia {ficha['licencia']} · "
            f"escaneo {escaneo['veredicto']} (score {escaneo['score']}) · trae {n} ejecutable(s)")


def _quitar_carpeta(ctx: Ctx, rel: str, digest: str) -> bool:
    """Borra lo que instaló Tako si sigue igual. Lo que la persona cambió no se toca."""
    from takolib.capacidades import digest_dir

    carpeta = ctx.project / rel
    if not carpeta.is_dir():
        return True
    if digest_dir(carpeta) != digest:
        return False
    _borrar(carpeta)
    return True


def quitar(ctx: Ctx, item: dict) -> list[str]:
    """Saca del repo lo que instaló Tako. Devuelve las carpetas que quedaron porque la persona las cambió."""
    inst = item.get("instalacion") if isinstance(item.get("instalacion"), dict) else {}
    return [rel for rel, digest in (inst.get("archivos") or {}).items() if not _quitar_carpeta(ctx, rel, digest)]


# --- comandos -------------------------------------------------------------------------------------

def _solo_control() -> None:
    from takolib import runtimes

    if runtimes.rol_de_la_sesion():
        raise TakoError("un oficio no instala ni quita especialistas: anotá `EXTERNO AUSENTE: <nombre>` y seguí a mano.")


def _plan(ctx: Ctx, nombre: str) -> str:
    ficha = CATALOGO[nombre]
    lineas = [f"PLAN {nombre}", f"origen: {ficha['repo']} @ {ficha['commit'][:12]}", f"licencia: {ficha['licencia']}"]
    if ficha["nota"]:
        lineas.append(f"nota: {ficha['nota']}")
    if ficha["modo"] == "herramienta":
        paso, env = _paso_herramienta(nombre)
        lineas += [f"alcance: esta máquina, en {_dir_herramienta(nombre).as_posix()}, fuera del PATH", "corre: " + _fmt(paso)]
        lineas += [f"  {k}={v}" for k, v in env.items()]
        if nombre == "skillspector" and not _hay_build_tools():
            lineas.append(f"requisito: Microsoft C++ Build Tools ({URL_BUILD_TOOLS})")
    else:
        lineas.append("alcance: solo este repo, en " + ", ".join(f"{b}/{s}" for b in _carpetas(ctx) for s in ficha["skills"]))
        lineas.append("antes se escanea cada skill con skillspector (--no-llm)")
        if estado_herramienta("skillspector")[0] != "verificada":
            lineas.append("falta el escáner, se instala primero:\n" + _plan(ctx, "skillspector"))
    return "\n".join(lineas)


def _elegida(ctx: Ctx, nombre: str) -> dict:
    from takolib import capacidades

    item = capacidades.cargar(ctx)["seleccion"].get(nombre) or {}
    if item.get("decision") != "aceptada":
        raise TakoError(f"{nombre} no está elegida en este repo: la persona la elige con `tako init --capacidades …`.")
    return item


def _instalar_uno(ctx: Ctx, nombre: str, seco: bool, acepto: bool, de_nuevo: bool) -> str:
    ficha = _exigir(nombre)
    if ficha["modo"] == "rechazada":
        raise TakoError(f"{nombre}: NO SE INSTALA. {ficha['nota']}.")
    if ficha["modo"] not in _INSTALABLES:
        raise TakoError(f"{nombre}: {ficha['nota']}.")
    item = {} if nombre == "skillspector" else _elegida(ctx, nombre)  # el escáner lo necesita cualquier otra
    motivo = REVOCADAS.get(nombre, {}).get(ficha["commit"])
    if motivo:
        raise TakoError(f"{nombre}: esta versión fue retirada: {motivo}.")
    if seco:
        return _plan(ctx, nombre)
    if ficha["modo"] == "herramienta":
        if not de_nuevo:
            est, detalle = estado_herramienta(nombre)
            if est == "verificada":
                return f"YA INSTALADA {nombre}: {detalle}"
            if est in ("cambio", "falla"):
                raise TakoError(f"{nombre}: {detalle}.")
        return _instalar_herramienta(nombre)
    inst = item.get("instalacion") or {}
    al_dia = inst.get("commit") == ficha["commit"] and {p.rsplit("/", 1)[0] for p in inst.get("archivos") or {}} == set(_carpetas(ctx))
    if al_dia and not de_nuevo and (estado_skill(ctx, item) or ("",))[0] == "presente":
        return f"YA INSTALADA {nombre}"
    partes = []
    if estado_herramienta("skillspector")[0] != "verificada":
        partes.append(_instalar_herramienta("skillspector"))
    partes.append(_instalar_skill(ctx, nombre, item, acepto))
    return "\n".join(partes)


def _cmd_instalar(ctx: Ctx, args: Args) -> str:
    from takolib import capacidades

    argv = ["externos", "instalar", *args.items]
    seco, acepto, de_nuevo = args.pop_flag("--seco"), args.pop_flag("--acepto-riesgo"), args.pop_flag("--de-nuevo")
    nombre = args.items.pop(0) if args.items else None
    args.finish()
    _solo_control()
    if nombre:
        if acepto and not seco:  # aceptar un riesgo es de la persona, igual que un gate
            from takolib import humano

            humano.exigir_humano(ctx, "riesgo", argv)
        salida = _instalar_uno(ctx, nombre, seco, acepto, de_nuevo)
    else:
        if acepto:
            raise TakoError("--acepto-riesgo va con un nombre: el riesgo se acepta de a uno.")
        elegidas = [n for n, v in capacidades.cargar(ctx)["seleccion"].items() if v.get("decision") == "aceptada" and n in CATALOGO]
        if not elegidas:
            raise TakoError("este repo no eligió ninguna: `tako init --capacidades a,b`.")
        lineas = []
        for n in elegidas:
            try:
                lineas.append(_instalar_uno(ctx, n, seco, False, de_nuevo))
            except TakoError as e:
                estado = "NO SE INSTALA" if "NO SE INSTALA" in e.message else "ESPERA TU OK" if e.message.startswith("CAUTION") else "PENDIENTE"
                lineas.append(f"{n} → {estado} ({e.message})")
        salida = "\n".join(lineas)
    if not seco:
        capacidades.revisar(ctx)
    return salida


def _cmd_quitar(ctx: Ctx, args: Args) -> str:
    from takolib import capacidades

    if not args.items:
        raise TakoError("falta el nombre: `tako externos quitar NOMBRE`.")
    nombre = args.items.pop(0)
    args.finish()
    _solo_control()
    _exigir(nombre)
    quedaron = capacidades.rechazar(ctx, nombre)
    texto = f"{nombre} ya no se usa en este repo."
    if quedaron:
        texto += f" La cambiaste después de instalarla, así que no la borré: {', '.join(quedaron)}."
    if CATALOGO[nombre]["modo"] == "herramienta" and _dir_herramienta(nombre).is_dir():
        texto += f" El programa sigue en {_dir_herramienta(nombre).as_posix()}: puede usarlo otro repo."
    return texto


def _cmd_correr(ctx: Ctx, args: Args) -> str:
    """Única puerta a una herramienta fijada: exige que el repo la haya elegido y revalida su huella."""
    if not args.items:
        raise TakoError("uso: `tako externos correr NOMBRE ARGUMENTOS…`.")
    nombre, resto = args.items[0], args.items[1:]
    if _exigir(nombre)["modo"] != "herramienta":
        raise TakoError(f"{nombre} no es un programa: se invoca como skill desde el runtime.")
    if nombre != "skillspector":
        _elegida(ctx, nombre)
    env = dict(CATALOGO[nombre].get("entorno") or {})
    if CATALOGO[nombre].get("salida_en"):
        env[CATALOGO[nombre]["salida_en"]] = str(ctx.home / ".tako" / nombre)  # delivery/ no entra a Git
    code, salida = _correr([*ejecutable(nombre), *(resto[1:] if resto[:1] == ["--"] else resto)], env=env or None)
    if code != 0:
        raise TakoError(f"{nombre} salió con {code}: {salida.strip()[-4000:]}")
    return salida or f"{nombre}: sin salida"


def _cmd_estado(ctx: Ctx, args: Args) -> tuple[str, list[dict]]:
    from takolib import capacidades

    args.finish()
    elegidas = capacidades.evaluar(ctx) if ctx.home.is_dir() else {}
    filas, lineas = [], ["nombre | versión fijada | licencia | en la máquina | en este repo"]
    for nombre, ficha in CATALOGO.items():
        fija = str(ficha.get("version") or str(ficha.get("commit") or "")[:12] or "-")
        maquina = "Tako" if ficha["modo"] == "herramienta" and hay_herramienta(nombre) else ", ".join(_checks_ok(nombre)) or "no"
        repo = elegidas[nombre]["estado"] if nombre in elegidas else "a pedido" if ficha["modo"] == "a_pedido" else "no elegida"
        filas.append({"nombre": nombre, "version": fija, "commit": ficha.get("commit"), "licencia": ficha["licencia"], "modo": ficha["modo"],
                      "maquina": maquina, "repo": repo})
        lineas.append(f"{nombre} | {fija} | {ficha['licencia']} | {maquina} | {repo}")
    return "\n".join(lineas), filas


def _cmd_recomendar(ctx: Ctx, args: Args) -> tuple[str, list[dict]]:
    """Qué sugerir para este repo según el mapa. No pregunta ni guarda nada."""
    args.finish()
    from takolib import mapa

    doc = mapa.cargar(ctx)
    stats = doc.get("stats") if isinstance(doc, dict) else None
    stats = stats if isinstance(stats, dict) else {}
    sugeridos = [("skillspector", "obligatorio: escanea toda skill nueva")]
    if set(stats.get("por_lang") or {}) & _WEB:
        sugeridos.append(("playwright-cli", "web o app: verificar AC en pantalla"))
    if stats.get("truncado") or int(stats.get("archivos") or 0) >= _REPO_GRANDE:
        sugeridos.append(("graphify", "repo grande: grafo para orientarse"))
    lineas = ["nombre | por qué"] + ([] if doc else ["(sin mapa: corré `tako mapa construir` para recomendar por stack)"])
    return "\n".join(lineas + [f"{n} | {m}" for n, m in sugeridos]), [{"nombre": n, "motivo": m} for n, m in sugeridos]


def despachar(ctx: Ctx, args: Args) -> str | tuple[str, list[dict]]:
    sub = args.items.pop(0) if args.items else ""
    if sub == "estado":
        return _cmd_estado(ctx, args)
    if sub == "recomendar":
        return _cmd_recomendar(ctx, args)
    if sub in ("pendiente", "decidir", "instalar-seleccion"):
        raise TakoError("la elección ya no es de la máquina, es de cada repo: `tako init --capacidades a,b` y después `tako externos instalar`.")
    if sub in ("instalar", "quitar", "correr"):
        if not ctx.home.is_dir():
            raise TakoError("los especialistas se eligen por repo y este no tiene el alta: `tako init`.")
        return {"instalar": _cmd_instalar, "quitar": _cmd_quitar, "correr": _cmd_correr}[sub](ctx, args)
    raise TakoError("uso: `tako externos estado|recomendar|instalar|quitar|correr`.")
