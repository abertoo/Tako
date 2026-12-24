"""Mundos del Experience Lab: el sistema corriendo en una copia del proyecto, con datos conocidos y sin red externa.

Un mundo es un JSON en `delivery/lab/mundos/`. Levantarlo copia el proyecto a una carpeta propia, lo prepara y lo siembra; esa copia queda de
base. Cada corrida usa una copia de la base, así que restaurar es volver a copiar y dos lentes no se molestan. Los archivos del usuario no
se tocan nunca.

LIMITE: la red se corta en el navegador y por variables de proxy. Un programa que ignore el proxy puede salir: no es un sandbox del sistema
operativo. Al mundo no le llega ninguna credencial del entorno.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.util import ahora, cargar_json, guardar_json, sqlite_lectura

ADAPTADORES = ("web", "api", "cli", "batch")
CON_SERVIDOR = ("web", "api")
_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
_CAMPOS = {"id", "revision", "adaptador", "descripcion", "preparar", "semilla", "arranque", "salud", "comando", "entorno", "cuentas", "consultas",
           "aislamiento", "espera_s"}
_SECRETA = re.compile(r"(?i)(token|secret|passw|clave|api_?key|credential|private|auth)")
_PASAN = {"PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL", "NUMBER_OF_PROCESSORS",
          "PROCESSOR_ARCHITECTURE", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA", "LD_LIBRARY_PATH", "JAVA_HOME", "VIRTUAL_ENV"}


def raiz(ctx: Ctx) -> Path:
    return ctx.home / "lab"


def temporal(ctx: Ctx) -> Path:
    return ctx.home / ".tako" / "lab"


def validar(m: object) -> dict:
    """Levanta con el primer problema. Un secreto literal no entra a un mundo: va por `secreto_env`."""
    from takolib.redaccion import contiene_secreto

    if not isinstance(m, dict) or not _ID.fullmatch(str(m.get("id") or "")):
        raise TakoError("mundo: falta `id` (minúsculas, números y guiones).")
    sobra = set(m) - _CAMPOS
    if sobra:
        raise TakoError(f"mundo {m['id']}: campos desconocidos: {', '.join(sorted(sobra))}.")
    if m.get("adaptador") not in ADAPTADORES:
        raise TakoError(f"mundo {m['id']}: `adaptador` va: {', '.join(ADAPTADORES)}.")
    if not isinstance(m.get("revision"), int) or m["revision"] < 1:
        raise TakoError(f"mundo {m['id']}: `revision` es un entero desde 1 y sube con cada cambio.")
    if m["adaptador"] in CON_SERVIDOR and not (m.get("arranque") and "{puerto}" in m["arranque"]):
        raise TakoError(f"mundo {m['id']}: `arranque` tiene que usar {{puerto}}: cada corrida levanta en uno libre.")
    if m["adaptador"] not in CON_SERVIDOR and not m.get("comando"):
        raise TakoError(f"mundo {m['id']}: falta `comando`, el programa que se ensaya.")
    for c in m.get("cuentas") or []:
        if not isinstance(c, dict) or set(c) - {"rol", "usuario", "secreto_env"} or not re.fullmatch(r"[A-Z][A-Z0-9_]*", str(c.get("secreto_env") or "")):
            raise TakoError(f"mundo {m['id']}: una cuenta lleva rol, usuario y `secreto_env`, el nombre de la variable. Nunca la clave.")
    for k, v in (m.get("entorno") or {}).items():
        if _SECRETA.search(k) and v and not str(v).startswith("falso-"):
            raise TakoError(f"mundo {m['id']}: `entorno.{k}` parece un secreto. Va en `cuentas` como secreto_env, o un valor de mentira que empiece con falso-.")
    sin_falsos = {**m, "cuentas": None, "entorno": {k: v for k, v in (m.get("entorno") or {}).items() if not str(v).startswith("falso-")}}
    if contiene_secreto(json.dumps(sin_falsos, ensure_ascii=False)):
        raise TakoError(f"mundo {m['id']}: trae algo con forma de secreto.")
    for n, q in (m.get("consultas") or {}).items():
        clases = [k for k in ("sqlite", "archivo", "comando") if q.get(k)] if isinstance(q, dict) else []
        if len(clases) != 1 or (clases == ["sqlite"] and not re.match(r"(?is)^\s*(select|with|pragma table_info)\b", str(q.get("sql") or ""))):
            raise TakoError(f"mundo {m['id']}: la consulta {n} lleva sqlite con un SELECT, archivo o comando. El oráculo solo lee.")
    return m


def cargar(ctx: Ctx, id_: str) -> dict:
    if not _ID.fullmatch(id_ or ""):
        raise TakoError("falta el mundo: `tako lab mundo` los lista.")
    path = raiz(ctx) / "mundos" / f"{id_}.json"
    if not path.is_file():
        raise TakoError(f"no hay mundo {id_} en {ctx.home.name}/lab/mundos/.")
    try:
        m = validar(cargar_json(path))
    except (OSError, ValueError) as error:
        if isinstance(error, TakoError):
            raise
        raise TakoError(f"mundo {id_}: no se puede leer ({type(error).__name__}).") from None
    if m["id"] != id_:
        raise TakoError(f"mundo {id_}: el archivo dice id {m['id']}.")
    return m


def listar(ctx: Ctx) -> list[str]:
    return sorted(p.stem for p in (raiz(ctx) / "mundos").glob("*.json"))


# --- copia y base ---------------------------------------------------------------------------------

def _archivos(proyecto: Path, home: str) -> list[str]:
    r = subprocess.run(["git", "ls-files", "-z", "-co", "--exclude-standard"], cwd=proyecto, capture_output=True, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise TakoError("el Lab necesita un repo Git: copia solo lo que Git ve, para no arrastrar secretos ni dependencias sueltas.")
    from takolib.mapa import es_secreto

    rels = [x for x in r.stdout.decode("utf-8", "surrogateescape").split("\0") if x]
    return [x for x in rels if not x.startswith((home + "/", ".git/", ".claude/", ".agents/")) and not es_secreto(Path(x).name)]


def _borrar(path: Path) -> None:
    from takolib.externos import _borrar as borrar

    for intento in range(20):  # Windows suelta los archivos un momento después de que muere el proceso
        try:
            borrar(path)
            return
        except OSError:
            if intento == 19:
                raise
            time.sleep(0.25)


def entorno(m: dict, carpeta: Path) -> dict[str, str]:
    """Lo mínimo para correr. Ni tokens ni cuentas del usuario; la salida a internet, a un proxy que no existe."""
    hogar = carpeta.parent / "hogar"
    hogar.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k.upper() in _PASAN}
    env |= {"HOME": str(hogar), "USERPROFILE": str(hogar), "APPDATA": str(hogar), "LOCALAPPDATA": str(hogar), "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "TAKO_LAB": "1"}
    env |= {k: "http://127.0.0.1:9" for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")}
    env |= {"NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}
    env |= {str(k): str(v) for k, v in (m.get("entorno") or {}).items()}
    for c in m.get("cuentas") or []:
        if os.environ.get(c["secreto_env"]):
            env[c["secreto_env"]] = os.environ[c["secreto_env"]]
    return env


def _correr(m: dict, comando: str, carpeta: Path, segundos: int = 600, entrada: str | None = None) -> tuple[int, str]:
    """Comandos declarados por el proyecto en su mundo: van con la shell, como en su CI."""
    try:
        r = subprocess.run(comando, shell=True, cwd=carpeta, env=entorno(m, carpeta), capture_output=True, timeout=segundos,
                           input=(entrada or "").encode("utf-8"))
        return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace").replace("\r\n", "\n")
    except subprocess.TimeoutExpired:
        return -1, f"tardó más de {segundos} s"


def preparar(ctx: Ctx, m: dict, origen: Path | None = None) -> Path:
    """Copia del proyecto (o de `origen`) ya preparada y sembrada. No se usa para correr: de acá salen las corridas."""
    base = temporal(ctx) / "b" / uuid.uuid4().hex[:8]
    destino = base / "p"
    destino.mkdir(parents=True)
    fuente = origen or ctx.project
    try:
        for rel in _archivos(fuente, ctx.home.name) if origen is None else [p.relative_to(origen).as_posix() for p in origen.rglob("*") if p.is_file()]:
            if (fuente / rel).is_file() and not (fuente / rel).is_symlink():
                (destino / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(fuente / rel, destino / rel)
        for etapa in ("preparar", "semilla"):
            for c in m.get(etapa) or []:
                code, salida = _correr(m, c, destino)
                if code != 0:
                    raise TakoError(f"mundo {m['id']}: falló `{c}` ({etapa}): {salida.strip()[-400:]}")
    except BaseException:
        _borrar(base)
        raise
    return base


def _puerto() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Corrida:
    """Un mundo en marcha. Se usa con `with`: al salir baja lo que levantó y borra su copia."""

    def __init__(self, ctx: Ctx, m: dict, base: Path, propia: bool = False) -> None:
        self.ctx, self.m, self.base, self.propia = ctx, m, base, propia
        self.id = uuid.uuid4().hex[:8]
        self.dir = temporal(ctx) / "c" / self.id
        self.carpeta, self.proc, self.url, self.puerto = self.dir / "p", None, "", 0

    @property
    def nombre(self) -> str:
        return f"{self.m['id']}@{self.m['revision']}"

    def __enter__(self) -> "Corrida":
        try:
            self._levantar()
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_) -> None:
        self._bajar()
        _borrar(self.dir)
        if self.propia:
            _borrar(self.base)

    def restaurar(self) -> None:
        self._bajar()
        _borrar(self.dir)
        self._levantar()

    def _levantar(self) -> None:
        shutil.copytree(self.base / "p", self.carpeta)
        guardar_json(self.dir / "corrida.json", {"mundo": self.nombre, "dueno": os.getpid(), "base": self.base.name if self.propia else None, "desde": ahora()})
        if self.m["adaptador"] not in CON_SERVIDOR:
            return
        self.puerto = _puerto()
        self.url = f"http://127.0.0.1:{self.puerto}"
        self._salida = (self.dir / "servidor.log").open("wb")
        self.proc = subprocess.Popen(self.m["arranque"].replace("{puerto}", str(self.puerto)), shell=True, cwd=self.carpeta,
                                     env=entorno(self.m, self.carpeta), stdin=subprocess.DEVNULL, stdout=self._salida, stderr=subprocess.STDOUT,
                                     start_new_session=sys.platform != "win32")
        guardar_json(self.dir / "corrida.json", {"mundo": self.nombre, "dueno": os.getpid(), "base": self.base.name if self.propia else None,
                                                "pid": self.proc.pid, "url": self.url, "desde": ahora()})
        limite = time.time() + float(self.m.get("espera_s") or 60)
        while time.time() < limite:
            if self.proc.poll() is not None:
                raise TakoError(f"mundo {self.m['id']}: el servidor se cerró al arrancar: {self.log()}")
            try:
                urllib.request.build_opener(urllib.request.ProxyHandler({})).open(self.url + str(self.m.get("salud") or "/"), timeout=3).close()
                return
            except urllib.error.HTTPError as e:
                if e.code < 500:
                    return
            except (OSError, ValueError):
                pass
            time.sleep(0.15)
        raise TakoError(f"mundo {self.m['id']}: no respondió en {self.m.get('salud') or '/'}: {self.log()}")

    def log(self) -> str:
        try:
            return (self.dir / "servidor.log").read_bytes().decode("utf-8", "replace").strip()[-400:]
        except OSError:
            return ""

    def _bajar(self) -> None:
        from takolib.despacho import _matar

        if self.proc is not None:
            if self.proc.poll() is None:
                _matar(self.proc)
            self.proc.wait(timeout=30)
            self._salida.close()
            self.proc = None

    def consultar(self, nombre: str) -> str:
        """Estado real del mundo, por una consulta declarada. La base se abre en solo lectura."""
        q = (self.m.get("consultas") or {}).get(nombre)
        if not q:
            raise TakoError(f"el mundo {self.m['id']} no declara la consulta {nombre}: {', '.join(self.m.get('consultas') or {}) or 'no tiene ninguna'}.")
        if q.get("sqlite"):
            path = self._dentro(q["sqlite"])
            if not path.is_file():
                return "(la base no existe)"
            try:
                conn = sqlite_lectura(path, 10)
            except sqlite3.Error as e:
                return f"(error: {e})"
            try:
                filas = conn.execute(q["sql"]).fetchmany(200)
            except sqlite3.Error as e:
                return f"(error: {e})"
            finally:
                conn.close()
            return "\n".join(" | ".join("NULL" if v is None else str(v) for v in f) for f in filas)
        if q.get("archivo"):
            path = self._dentro(q["archivo"])
            return path.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n")[:20000].rstrip("\n") if path.is_file() else "(el archivo no existe)"
        code, salida = _correr(self.m, q["comando"], self.carpeta, 120)
        return f"{salida.strip()[:20000]}" + (f"\n(salió con {code})" if code else "")

    def _dentro(self, rel: str) -> Path:
        path = (self.carpeta / rel).resolve()
        if self.carpeta.resolve() not in path.parents:
            raise TakoError(f"la consulta mira fuera del mundo: {rel}.")
        return path

    def estado(self) -> dict[str, str]:
        return {n: self.consultar(n) for n in self.m.get("consultas") or {}}


def abrir(ctx: Ctx, m: dict, origen: Path | None = None) -> Corrida:
    return Corrida(ctx, m, preparar(ctx, m, origen), propia=True)


def version_anterior(ctx: Ctx, commit: str, destino: Path) -> Path:
    """El proyecto como estaba en `commit`, en una carpeta aparte. Es el mutante contra el que se valida una regresión."""
    import io
    import tarfile

    r = subprocess.run(["git", "archive", "--format=tar", commit], cwd=ctx.project, capture_output=True, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise TakoError(f"no existe el commit {commit}.")
    destino.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tar:
        for x in tar.getmembers():  # sale de nuestro propio repo, pero igual nada escapa de la carpeta
            if x.isfile() and not Path(x.name).is_absolute() and ".." not in Path(x.name).parts and not x.name.startswith(ctx.home.name + "/"):
                (destino / x.name).parent.mkdir(parents=True, exist_ok=True)
                (destino / x.name).write_bytes(tar.extractfile(x).read())
    return destino


def limpiar(ctx: Ctx, todas: bool = False) -> list[str]:
    """Baja y borra lo que quedó de una corrida cuyo dueño murió (el runtime mata al servidor del Lab al cerrar la sesión). Con `todas`,
    también las de un dueño vivo. Solo toca procesos que anotó Tako y que siguen siendo los mismos."""
    from takolib.despacho import _proceso_vivo

    quedo = []
    for d in sorted((temporal(ctx) / "c").glob("*")) if (temporal(ctx) / "c").is_dir() else []:
        try:
            dato = cargar_json(d / "corrida.json")
        except (OSError, ValueError):
            dato = {}
        if not todas and (_proceso_vivo(dato.get("dueno")) or not dato and time.time() - d.stat().st_mtime < 120):
            continue  # la está usando otra lente, o recién la crea
        pid = dato.get("pid")
        if _proceso_vivo(pid) and _responde(dato.get("url")):  # el puerto confirma que ese pid es el nuestro
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=30)
            else:
                import signal

                os.killpg(pid, signal.SIGKILL)
        try:
            _borrar(d)
            if dato.get("base"):
                _borrar(temporal(ctx) / "b" / str(dato["base"]))
            quedo.append(d.name)
        except OSError:
            pass
    if todas:
        shutil.rmtree(temporal(ctx) / "b", ignore_errors=True)
    return quedo


def _responde(url: object) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", int(str(url).rsplit(":", 1)[1])), timeout=2):
            return True
    except (OSError, ValueError, IndexError):
        return False
