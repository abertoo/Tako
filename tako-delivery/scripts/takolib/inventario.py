"""Inventario determinista del repo: qué stack, comandos, CI, pruebas, datos e instrucciones de IA hay.

Solo lee archivos. No ejecuta nada del repo, no usa la red. Cada dato lleva el archivo de donde sale
(`fuente`). Un comando sin fuente no existe: lo `declarado` sale de un script, un Makefile, un tox o un CI;
lo `inferido` sale de una convención con el archivo que la delata. Lo que no se pudo saber va a `desconocido`.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import re
from pathlib import Path

from takolib import mapa
from takolib.ctx import Ctx
from takolib.util import ahora, cargar_json, guardar_json

try:  # Python 3.11+
    import tomllib as _tomllib
except ImportError:  # 3.10: lector mínimo propio
    _tomllib = None

_ESQUEMA = 1
_TOPE_LECTURA = 2 * 1024 * 1024
_CLASES = ("instalar", "probar", "construir", "ejecutar", "lint")

_LANG_EXT = {
    ".py": "python", ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".ts": "typescript", ".tsx": "typescript", ".mts": "typescript", ".cts": "typescript",
    ".go": "go", ".rs": "rust", ".java": "java", ".kt": "kotlin", ".rb": "ruby", ".php": "php",
    ".cs": "csharp", ".swift": "swift", ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp", ".hpp": "cpp",
    ".sh": "shell", ".sql": "sql", ".html": "html", ".css": "css", ".scss": "css", ".vue": "vue", ".svelte": "svelte",
}

_CONFIG_NOMBRES = frozenset({
    "package.json", "pyproject.toml", "setup.py", "setup.cfg", "pipfile", "tox.ini", "pytest.ini", "noxfile.py",
    "makefile", "justfile", "cargo.toml", "go.mod", "go.work", "pnpm-workspace.yaml", "lerna.json", "nx.json",
    "turbo.json", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml", "dockerfile",
    ".gitlab-ci.yml", "azure-pipelines.yml", "jenkinsfile", "bitbucket-pipelines.yml", ".travis.yml",
    "schema.prisma", "alembic.ini", "pom.xml", "build.gradle", "build.gradle.kts", "gemfile", "composer.json",
    "tsconfig.json", ".nvmrc", ".python-version", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock",
    "bun.lockb", "uv.lock", "poetry.lock", "npm-shrinkwrap.json", "conftest.py",
})
_CONFIG_PREFIJOS = ("openapi.", "swagger.", "playwright.config.", "vitest.config.", "jest.config.", "cypress.config.")
_IA_NOMBRES = frozenset({"agents.md", "claude.md", "gemini.md", ".cursorrules", ".windsurfrules"})

_FW_JS = {
    # nombre del paquete -> (nombre en el stack, tipo)
    "react": ("react", "framework"), "vue": ("vue", "framework"), "svelte": ("svelte", "framework"),
    "next": ("next", "framework"), "nuxt": ("nuxt", "framework"), "@angular/core": ("angular", "framework"),
    "solid-js": ("solid", "framework"), "preact": ("preact", "framework"), "astro": ("astro", "framework"),
    "@remix-run/react": ("remix", "framework"), "express": ("express", "framework"),
    "fastify": ("fastify", "framework"), "koa": ("koa", "framework"), "@nestjs/core": ("nestjs", "framework"),
    "hono": ("hono", "framework"), "vite": ("vite", "herramienta"), "webpack": ("webpack", "herramienta"),
    "typescript": ("typescript", "lenguaje"), "tailwindcss": ("tailwindcss", "libreria"),
    "jest": ("jest", "herramienta"), "vitest": ("vitest", "herramienta"), "mocha": ("mocha", "herramienta"),
    "@playwright/test": ("playwright", "herramienta"), "playwright": ("playwright", "herramienta"),
    "cypress": ("cypress", "herramienta"), "eslint": ("eslint", "herramienta"), "prisma": ("prisma", "libreria"),
    "@prisma/client": ("prisma", "libreria"), "mongoose": ("mongoose", "libreria"), "typeorm": ("typeorm", "libreria"),
    "sequelize": ("sequelize", "libreria"),
}
_FW_PY = {
    "django": "framework", "flask": "framework", "fastapi": "framework", "starlette": "framework",
    "tornado": "framework", "sanic": "framework", "aiohttp": "framework", "djangorestframework": "framework",
    "sqlalchemy": "libreria", "pytest": "herramienta", "ruff": "herramienta", "flake8": "herramienta",
    "mypy": "herramienta", "black": "herramienta", "pylint": "herramienta", "alembic": "herramienta",
}
_WEB_JS = {"react", "vue", "svelte", "next", "nuxt", "angular", "solid", "preact", "astro", "remix"}
_API_JS = {"express", "fastify", "koa", "nestjs", "hono"}
_API_PY = {"fastapi", "flask", "starlette", "tornado", "sanic", "aiohttp", "djangorestframework"}
_MOTOR_DEP = {
    "psycopg2": "postgresql", "psycopg2-binary": "postgresql", "psycopg": "postgresql", "asyncpg": "postgresql",
    "pg": "postgresql", "mysqlclient": "mysql", "pymysql": "mysql", "mysql2": "mysql", "mysql-connector-python": "mysql",
    "pymongo": "mongodb", "mongoose": "mongodb", "mongodb": "mongodb", "redis": "redis", "ioredis": "redis",
    "better-sqlite3": "sqlite", "sqlite3": "sqlite", "aiosqlite": "sqlite",
}
_MOTOR_IMAGEN = (
    ("postgres", "postgresql"), ("mariadb", "mariadb"), ("mysql", "mysql"), ("mongo", "mongodb"),
    ("redis", "redis"), ("mssql", "sqlserver"), ("sqlserver", "sqlserver"),
)
_MOTOR_PRISMA = {"postgresql": "postgresql", "postgres": "postgresql", "mysql": "mysql", "sqlite": "sqlite",
                 "mongodb": "mongodb", "sqlserver": "sqlserver"}
_RE_URL_DB = re.compile(r"\b(postgres(?:ql)?|mysql|sqlite|mongodb)(?:\+\w+)?://", re.I)

_MAKE_CLASE = {
    "probar": {"test", "tests", "check", "unittest", "pytest"},
    "construir": {"build", "compile", "package", "dist"},
    "lint": {"lint", "format-check", "fmt-check", "check-style"},
    "ejecutar": {"run", "dev", "start", "serve"},
    "instalar": {"install", "setup", "deps", "bootstrap"},
}
_RE_INSTALAR = re.compile(
    r"^(npm (ci|install|i)\b|yarn( install)?\s*$|yarn install|pnpm (install|i)\b|bun install|pip3? install|"
    r"python3? -m pip install|poetry install|uv (sync|pip install)|bundle install|go mod download|cargo fetch|"
    r"composer install|dotnet restore)"
)
_RE_LINT = re.compile(r"\b(lint|ruff|flake8|pylint|mypy|eslint|clippy|golangci-lint|rubocop|tsc --noemit)\b", re.I)
_RE_PROBAR = re.compile(r"\b(test|tests|pytest|unittest|jest|vitest|mocha|rspec|phpunit|tox|nox)\b", re.I)
_RE_CONSTRUIR = re.compile(r"\b(build|compile|webpack|tsc)\b", re.I)


# --- lectura tolerante ---------------------------------------------------------------------------


def _leer(path: Path) -> str | None:
    """Texto de un archivo. utf-8 y, si no, latin-1: nunca levanta. None si no se pudo o es binario."""
    try:
        if path.stat().st_size > _TOPE_LECTURA:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in data[:8192]:
        return None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")


class _Roto(Exception):
    pass


def _json(texto: str) -> dict:
    try:
        obj = json.loads(texto)
    except ValueError as error:
        raise _Roto(f"JSON inválido: {error}")
    if not isinstance(obj, dict):
        raise _Roto("JSON inválido: no es un objeto")
    return obj


def _sin_comentario(linea: str) -> str:
    comilla = ""
    for i, c in enumerate(linea):
        if comilla:
            if c == comilla:
                comilla = ""
        elif c in "\"'":
            comilla = c
        elif c == "#" and (i == 0 or linea[i - 1] in " \t"):
            return linea[:i]
    return linea


def _cortar_nivel(texto: str, sep: str = ",") -> list[str]:
    partes: list[str] = []
    actual: list[str] = []
    prof = 0
    comilla = ""
    for c in texto:
        if comilla:
            actual.append(c)
            if c == comilla:
                comilla = ""
            continue
        if c in "\"'":
            comilla = c
        elif c in "[{":
            prof += 1
        elif c in "]}":
            prof -= 1
        if c == sep and prof == 0:
            partes.append("".join(actual).strip())
            actual = []
        else:
            actual.append(c)
    resto = "".join(actual).strip()
    if resto:
        partes.append(resto)
    return [p for p in partes if p]


def _toml_valor(texto: str) -> object:
    t = texto.strip()
    if not t:
        raise _Roto("TOML inválido: valor vacío")
    if t[0] in "\"'":
        if len(t) < 2 or t[-1] != t[0]:
            raise _Roto("TOML inválido: cadena sin cerrar")
        interior = t[1:-1]
        if t[0] == '"':
            try:
                return json.loads(t)
            except ValueError:
                return interior
        return interior
    if t[0] == "[":
        if not t.endswith("]"):
            raise _Roto("TOML inválido: lista sin cerrar")
        return [_toml_valor(p) for p in _cortar_nivel(t[1:-1])]
    if t[0] == "{":
        if not t.endswith("}"):
            raise _Roto("TOML inválido: tabla sin cerrar")
        salida: dict = {}
        for par in _cortar_nivel(t[1:-1]):
            if "=" not in par:
                raise _Roto("TOML inválido: tabla en línea")
            k, v = par.split("=", 1)
            _toml_poner(salida, _toml_clave(k), _toml_valor(v))
        return salida
    if t in ("true", "false"):
        return t == "true"
    try:
        return int(t.replace("_", ""))
    except ValueError:
        pass
    try:
        return float(t.replace("_", ""))
    except ValueError:
        return t


def _toml_clave(texto: str) -> list[str]:
    claves: list[str] = []
    for parte in _cortar_nivel(texto.strip(), "."):
        p = parte.strip()
        if len(p) >= 2 and p[0] in "\"'" and p[-1] == p[0]:
            p = p[1:-1]
        claves.append(p)
    if not claves or any(not c for c in claves):
        raise _Roto("TOML inválido: clave vacía")
    return claves


def _toml_poner(destino: dict, claves: list[str], valor: object) -> None:
    for c in claves[:-1]:
        sig = destino.setdefault(c, {})
        if isinstance(sig, list):
            sig = sig[-1]
        if not isinstance(sig, dict):
            raise _Roto("TOML inválido: clave repetida")
        destino = sig
    destino[claves[-1]] = valor


def _toml_minimo(texto: str) -> dict:
    """Lector mínimo y tolerante: tablas, [[listas]], cadenas, números, bools, listas y tablas en línea."""
    raiz: dict = {}
    actual = raiz
    lineas = texto.splitlines()
    i = 0
    while i < len(lineas):
        linea = _sin_comentario(lineas[i]).strip()
        i += 1
        if not linea:
            continue
        if linea.startswith("["):
            doble = linea.startswith("[[")
            cierre = "]]" if doble else "]"
            if not linea.endswith(cierre):
                raise _Roto("TOML inválido: encabezado sin cerrar")
            claves = _toml_clave(linea[2:-2] if doble else linea[1:-1])
            actual = raiz
            for c in claves[:-1]:
                sig = actual.setdefault(c, {})
                actual = sig[-1] if isinstance(sig, list) else sig
            if doble:
                lista = actual.setdefault(claves[-1], [])
                if not isinstance(lista, list):
                    raise _Roto("TOML inválido: tabla repetida")
                lista.append({})
                actual = lista[-1]
            else:
                actual = actual.setdefault(claves[-1], {})
                if not isinstance(actual, dict):
                    raise _Roto("TOML inválido: tabla repetida")
            continue
        if "=" not in linea:
            raise _Roto("TOML inválido: línea sin '='")
        k, v = linea.split("=", 1)
        v = v.strip()
        if v.startswith(('"""', "'''")):
            marca = v[:3]
            cuerpo = v[3:]
            if marca in cuerpo:
                v = '"' + cuerpo.split(marca)[0] + '"'
            else:
                acum = [cuerpo]
                while i < len(lineas):
                    fila = lineas[i]
                    i += 1
                    if marca in fila:
                        acum.append(fila.split(marca)[0])
                        break
                    acum.append(fila)
                v = json.dumps("\n".join(acum))
        else:
            while v[:1] in ("[", "{") and sum(v.count(c) for c in "[{") > sum(v.count(c) for c in "]}") and i < len(lineas):
                v += " " + _sin_comentario(lineas[i]).strip()
                i += 1
        _toml_poner(actual, _toml_clave(k), _toml_valor(v))
    return raiz


def _toml(texto: str) -> dict:
    if _tomllib is not None:
        try:
            return _tomllib.loads(texto)
        except Exception as error:
            raise _Roto(f"TOML inválido: {error}")
    return _toml_minimo(texto)


def _yaml_error(texto: str) -> str | None:
    """Chequeo liviano de forma (no es un parser): tabs de sangría y corchetes sin cerrar fuera de bloques."""
    bloque_hasta: int | None = None
    abiertos = 0
    for n, cruda in enumerate(texto.splitlines(), 1):
        if not cruda.strip():
            continue
        sangria = len(cruda) - len(cruda.lstrip(" \t"))
        if bloque_hasta is not None:
            if sangria > bloque_hasta:
                continue
            bloque_hasta = None
        if "\t" in cruda[:sangria]:
            return f"tabulación en la sangría (línea {n})"
        linea = _sin_comentario(cruda).rstrip()
        if re.search(r"(?:^|[\s:-])[|>][+-]?\d*$", linea):
            bloque_hasta = sangria
        comilla = ""
        for c in linea:
            if comilla:
                if c == comilla:
                    comilla = ""
            elif c in "\"'":
                comilla = c
            elif c in "[{":
                abiertos += 1
            elif c in "]}":
                abiertos -= 1
    if abiertos != 0:
        return "corchetes sin cerrar"
    return None


def _yaml_comandos(texto: str, claves: tuple[str, ...]) -> list[str]:
    """Valores de las claves dadas (`run:`, `script:`…): en la misma línea, en bloque `|` o como lista `- cmd`."""
    lineas = texto.splitlines()
    patron = re.compile(r"^(\s*)(-\s+)?(" + "|".join(claves) + r"):\s*(.*?)\s*$")
    salida: list[str] = []

    def limpiar(valor: str) -> str:
        v = _sin_comentario(valor).strip()
        if len(v) >= 2 and v[0] in "\"'" and v[-1] == v[0]:
            v = v[1:-1]
        return v.strip()

    i = 0
    while i < len(lineas):
        m = patron.match(lineas[i])
        i += 1
        if not m:
            continue
        col = len(m.group(1)) + (len(m.group(2)) if m.group(2) else 0)
        valor = m.group(4)
        if re.fullmatch(r"[|>][+-]?\d*(\s*#.*)?", valor):
            acum: list[str] = []
            while i < len(lineas) and (not lineas[i].strip() or len(lineas[i]) - len(lineas[i].lstrip()) > col):
                acum.append(lineas[i])
                i += 1
            previo = ""
            for fila in acum:
                f = fila.strip()
                if not f or f.startswith("#"):
                    continue
                if previo:
                    f = previo + " " + f
                    previo = ""
                if f.endswith("\\"):
                    previo = f[:-1].strip()
                    continue
                salida.append(f)
            if previo:
                salida.append(previo)
        elif valor == "" or valor.startswith("#"):
            while i < len(lineas) and (not lineas[i].strip() or len(lineas[i]) - len(lineas[i].lstrip()) > col):
                fila = lineas[i].strip()
                i += 1
                if fila.startswith("- "):
                    v = limpiar(fila[2:])
                    if v and not re.fullmatch(r"[|>][+-]?", v):
                        salida.append(v)
        elif valor.startswith("["):
            salida.extend(limpiar(p) for p in _cortar_nivel(valor.strip("[]")) if limpiar(p))
        else:
            v = limpiar(valor)
            if v:
                salida.append(v)
    return salida


def _yaml_lista(texto: str, clave: str) -> list[str]:
    """Items `- x` bajo `clave:` en un YAML plano (pnpm-workspace, go.work no)."""
    salida: list[str] = []
    en = False
    for linea in texto.splitlines():
        sin = _sin_comentario(linea).rstrip()
        if not sin.strip():
            continue
        if re.match(rf"^{re.escape(clave)}:\s*$", sin):
            en = True
            continue
        if en:
            m = re.match(r"^\s*-\s+(.*)$", sin)
            if m:
                v = m.group(1).strip().strip("\"'")
                if v:
                    salida.append(v)
            elif not sin.startswith(" "):
                en = False
    return salida


# --- helpers de ubicación -------------------------------------------------------------------------


def _es_config(rel: str) -> bool:
    nombre = rel.rsplit("/", 1)[-1].casefold()
    if nombre in _CONFIG_NOMBRES:
        return True
    if nombre.startswith("requirements") and nombre.endswith(".txt"):
        return True
    if nombre.startswith(_CONFIG_PREFIJOS):
        return True
    if rel.startswith(".github/workflows/") and nombre.endswith((".yml", ".yaml")):
        return True
    return rel == ".circleci/config.yml"


def _acepta_config(nombre: str) -> bool:
    n = nombre.casefold()
    return n in _CONFIG_NOMBRES or n.startswith(("requirements",) + _CONFIG_PREFIJOS) or n.endswith((".yml", ".yaml"))


def _es_ia(rel: str) -> bool:
    nombre = rel.rsplit("/", 1)[-1].casefold()
    if nombre in _IA_NOMBRES:
        return True
    return rel == ".github/copilot-instructions.md" or rel.startswith((".codex/", ".cursor/rules/"))


def _huella_de(project: Path, rels: list[str]) -> str:
    h = hashlib.sha256()
    for rel in sorted(rels):
        try:
            data = (project / rel).read_bytes()
        except OSError:
            data = b"<ilegible>"
        h.update(rel.encode("utf-8") + b"\0" + hashlib.sha256(data).hexdigest().encode() + b"\n")
    return h.hexdigest()


def _configs_en_disco(ctx: Ctx) -> list[str]:
    return [rel for rel, _e in mapa.recorrer(ctx, ctx.project, ".", _acepta_config) if _es_config(rel)]


def _dir(rel: str) -> str:
    return rel.rsplit("/", 1)[0] if "/" in rel else "."


def _unir(directorio: str, nombre: str) -> str:
    return nombre if directorio == "." else f"{directorio}/{nombre}"


def _glob_dir(patron: str, directorio: str) -> bool:
    patron = patron.strip().strip("/").removeprefix("./")
    if patron.startswith("!"):
        return False
    if "**" in patron:
        rx = re.escape(patron).replace(r"\*\*/", "(?:.*/)?").replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
        return re.fullmatch(rx, directorio) is not None
    return fnmatch.fnmatchcase(directorio, patron) and patron.count("/") == directorio.count("/")


# --- git ------------------------------------------------------------------------------------------


def _git(project: Path) -> dict:
    vacio = {"repo": False, "commits": False, "rama": None, "remoto": False}
    punto = project / ".git"
    try:
        if punto.is_file():
            texto = _leer(punto) or ""
            m = re.match(r"gitdir:\s*(.+)", texto.strip())
            if not m:
                return vacio
            gitdir = Path(m.group(1).strip())
            gitdir = gitdir if gitdir.is_absolute() else (project / gitdir)
        elif punto.is_dir():
            gitdir = punto
        else:
            return vacio
        comun = gitdir
        cd = _leer(gitdir / "commondir")
        if cd and cd.strip():
            c = Path(cd.strip())
            comun = c if c.is_absolute() else (gitdir / c)
        head = (_leer(gitdir / "HEAD") or "").strip()
        rama = None
        commits = False
        m = re.match(r"ref:\s*refs/heads/(.+)", head)
        if m:
            rama = m.group(1).strip()
            ref = (_leer(comun / "refs" / "heads" / rama) or "").strip()
            commits = bool(ref)
            if not commits:
                packed = _leer(comun / "packed-refs") or ""
                commits = any(l.strip().endswith(" refs/heads/" + rama) for l in packed.splitlines())
        elif re.fullmatch(r"[0-9a-f]{40,64}", head):
            commits = True
        cfg = _leer(comun / "config") or ""
        remoto = re.search(r'(?m)^\s*\[remote\s+"', cfg) is not None
        return {"repo": True, "commits": commits, "rama": rama, "remoto": remoto}
    except OSError:
        return vacio


# --- relevamiento ---------------------------------------------------------------------------------


class _Acumulador:
    def __init__(self, ctx: Ctx, rels: list[str]) -> None:
        self.ctx = ctx
        self.rels = rels
        self.conjunto = set(rels)
        self.stack: list[dict] = []
        self.paquetes: list[dict] = []
        self.comandos: dict[str, list[dict]] = {c: [] for c in _CLASES}
        self.ci: list[dict] = []
        self.frameworks: list[str] = []
        self.motores: set[str] = set()
        self.evidencia_web: list[str] = []
        self.evidencia_api: list[str] = []
        self.desconocido: list[str] = []
        self.deps_py: dict[str, str] = {}
        self.pytest_fuente: str | None = None

    def leer(self, rel: str) -> str | None:
        texto = _leer(self.ctx.project / rel)
        if texto is None:
            self.desconocido.append(f"{rel}: no se pudo leer (binario, muy grande o sin permiso)")
        return texto

    def roto(self, rel: str, error: _Roto) -> None:
        self.desconocido.append(f"{rel}: no se pudo interpretar ({error})")

    def agregar_stack(self, nombre: str, tipo: str, fuente: str, version: str | None = None) -> None:
        for s in self.stack:
            if s["nombre"] == nombre:
                if s["version"] is None and version:
                    s["version"] = version
                    s["fuente"] = fuente
                return
        self.stack.append({"nombre": nombre, "tipo": tipo, "fuente": fuente, "version": version})

    def agregar_comando(self, clase: str, comando: str, fuente: str, confianza: str) -> None:
        comando = comando.strip()
        if not comando:
            return
        if any(c["comando"] == comando for c in self.comandos[clase]):
            return
        self.comandos[clase].append({"comando": comando, "fuente": fuente, "confianza": confianza})

    def agregar_paquete(self, ruta: str, nombre: str, gestor: str) -> None:
        item = {"ruta": ruta, "nombre": nombre, "gestor": gestor}
        if item not in self.paquetes:
            self.paquetes.append(item)

    def agregar_framework(self, nombre: str) -> None:
        if nombre not in self.frameworks:
            self.frameworks.append(nombre)


def _gestor_node(acc: _Acumulador, directorio: str, pkg: dict, raiz_pnpm: bool) -> tuple[str, str | None]:
    """(gestor, lock que lo delata) para un package.json."""
    for d in {directorio, "."}:
        for nombre, g in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lock", "bun"), ("bun.lockb", "bun"),
                          ("package-lock.json", "npm"), ("npm-shrinkwrap.json", "npm")):
            if _unir(d, nombre) in acc.conjunto:
                return g, _unir(d, nombre)
    campo = str(pkg.get("packageManager") or "")
    for g in ("pnpm", "yarn", "bun", "npm"):
        if campo.startswith(g):
            return g, None
    if raiz_pnpm:
        return "pnpm", "pnpm-workspace.yaml"
    return "npm", None


def _comando_script(gestor: str, directorio: str, nombre: str) -> str:
    if directorio == ".":
        return f"{gestor} run {nombre}"
    if gestor == "pnpm":
        return f"pnpm --dir {directorio} run {nombre}"
    if gestor == "yarn":
        return f"yarn --cwd {directorio} run {nombre}"
    if gestor == "bun":
        return f"bun --cwd {directorio} run {nombre}"
    return f"npm --prefix {directorio} run {nombre}"


def _clase_script(nombre: str) -> str | None:
    base = nombre.split(":", 1)[0]
    if base == "test":
        return "probar"
    if base == "build":
        return "construir"
    if base in ("lint", "typecheck"):
        return "lint"
    if base in ("dev", "start", "serve"):
        return "ejecutar"
    return None


def _node(acc: _Acumulador) -> None:
    raiz_pnpm = "pnpm-workspace.yaml" in acc.conjunto
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1] == "package.json"]:
        texto = acc.leer(rel)
        if texto is None:
            continue
        try:
            pkg = _json(texto)
        except _Roto as error:
            acc.roto(rel, error)
            continue
        directorio = _dir(rel)
        gestor, lock = _gestor_node(acc, directorio, pkg, raiz_pnpm)
        nombre = str(pkg.get("name") or (directorio if directorio != "." else acc.ctx.project.name))
        acc.agregar_paquete(directorio, nombre, gestor)
        scripts = pkg.get("scripts") if isinstance(pkg.get("scripts"), dict) else {}
        for sname in scripts:
            clase = _clase_script(str(sname))
            if clase:
                acc.agregar_comando(clase, _comando_script(gestor, directorio, str(sname)), rel, "declarado")
        if scripts or any(isinstance(pkg.get(k), dict) for k in ("dependencies", "devDependencies")):
            if directorio == "." or not any(c["comando"] == f"{gestor} install" for c in acc.comandos["instalar"]):
                acc.agregar_comando("instalar", f"{gestor} install", lock or rel, "inferido")
        deps: dict = {}
        for campo in ("dependencies", "devDependencies", "peerDependencies"):
            if isinstance(pkg.get(campo), dict):
                deps.update(pkg[campo])
        for dep, ver in deps.items():
            if dep in _FW_JS:
                nom, tipo = _FW_JS[dep]
                acc.agregar_stack(nom, tipo, rel, str(ver))
                if nom in ("jest", "vitest", "mocha", "playwright", "cypress"):
                    acc.agregar_framework(nom)
                if nom in _WEB_JS:
                    acc.evidencia_web.append(f"{rel}: {nom}")
                if nom in _API_JS:
                    acc.evidencia_api.append(f"{rel}: {nom}")
            if dep in _MOTOR_DEP:
                acc.motores.add(_MOTOR_DEP[dep])
        engines = pkg.get("engines") if isinstance(pkg.get("engines"), dict) else {}
        if engines.get("node"):
            acc.agregar_stack("node", "runtime", rel, str(engines["node"]))
        if "typescript" in deps or any(r.endswith("tsconfig.json") for r in acc.rels):
            acc.agregar_stack("typescript", "lenguaje", rel if "typescript" in deps else "tsconfig.json", None)


def _req_nombre(linea: str) -> tuple[str, str] | None:
    s = _sin_comentario(linea).strip()
    if not s or s.startswith(("-", "git+", "http")):
        return None
    m = re.match(r"([A-Za-z0-9][A-Za-z0-9_.\-]*)\s*(?:\[[^\]]*\])?\s*(.*)", s)
    if not m:
        return None
    return m.group(1).lower().replace("_", "-"), m.group(2).split(";")[0].strip()


def _python(acc: _Acumulador) -> None:
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1] == "pyproject.toml"]:
        texto = acc.leer(rel)
        if texto is None:
            continue
        try:
            doc = _toml(texto)
        except _Roto as error:
            acc.roto(rel, error)
            continue
        directorio = _dir(rel)
        proyecto = doc.get("project") if isinstance(doc.get("project"), dict) else {}
        tool = doc.get("tool") if isinstance(doc.get("tool"), dict) else {}
        poetry = tool.get("poetry") if isinstance(tool.get("poetry"), dict) else {}
        gestor = "pip"
        if poetry:
            gestor = "poetry"
        elif "uv" in tool or _unir(directorio, "uv.lock") in acc.conjunto:
            gestor = "uv"
        elif "pdm" in tool:
            gestor = "pdm"
        nombre = proyecto.get("name") or poetry.get("name")
        if nombre:
            acc.agregar_paquete(directorio, str(nombre), gestor)
        version = proyecto.get("requires-python")
        deps = proyecto.get("dependencies") if isinstance(proyecto.get("dependencies"), list) else []
        extras = proyecto.get("optional-dependencies") if isinstance(proyecto.get("optional-dependencies"), dict) else {}
        grupos = doc.get("dependency-groups") if isinstance(doc.get("dependency-groups"), dict) else {}
        todas = [str(d) for d in deps]
        for lista in list(extras.values()) + list(grupos.values()):
            if isinstance(lista, list):
                todas.extend(str(d) for d in lista if isinstance(d, str))
        pdeps = poetry.get("dependencies") if isinstance(poetry.get("dependencies"), dict) else {}
        for d, v in pdeps.items():
            if d == "python":
                version = version or str(v)
            else:
                todas.append(f"{d} {v if isinstance(v, str) else ''}")
        acc.agregar_stack("python", "lenguaje", rel, str(version) if version else None)
        for d in todas:
            par = _req_nombre(d)
            if par:
                acc.deps_py.setdefault(par[0], par[1])
                _dep_py(acc, par[0], par[1], rel)
        if "pytest" in tool:
            acc.pytest_fuente = acc.pytest_fuente or rel
        if gestor == "poetry":
            acc.agregar_comando("instalar", "poetry install", rel, "inferido")
        elif gestor == "uv":
            acc.agregar_comando("instalar", "uv sync", rel, "inferido")
        elif nombre:
            acc.agregar_comando("instalar", "pip install -e .", rel, "inferido")
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1].casefold().startswith("requirements") and r.endswith(".txt")]:
        texto = acc.leer(rel)
        if texto is None:
            continue
        for linea in texto.splitlines():
            par = _req_nombre(linea)
            if par:
                acc.deps_py.setdefault(par[0], par[1])
                _dep_py(acc, par[0], par[1], rel)
        acc.agregar_comando("instalar", f"pip install -r {rel}", rel, "inferido")
        if "python" not in {s["nombre"] for s in acc.stack}:
            acc.agregar_stack("python", "lenguaje", rel, None)
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1] in ("Pipfile", "setup.py", "setup.cfg")]:
        acc.agregar_stack("python", "lenguaje", rel, None)
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1] == ".python-version"]:
        texto = (_leer(acc.ctx.project / rel) or "").strip()
        if texto:
            acc.agregar_stack("python", "lenguaje", rel, texto.splitlines()[0])
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1] in ("pytest.ini", "conftest.py")]:
        acc.pytest_fuente = acc.pytest_fuente or rel


def _dep_py(acc: _Acumulador, nombre: str, version: str, fuente: str) -> None:
    if nombre in _FW_PY:
        acc.agregar_stack(nombre, _FW_PY[nombre], fuente, version or None)
        if nombre == "pytest":
            acc.pytest_fuente = acc.pytest_fuente or fuente
        if nombre in _API_PY:
            acc.evidencia_api.append(f"{fuente}: {nombre}")
        if nombre == "django":
            acc.evidencia_web.append(f"{fuente}: django")
    if nombre in _MOTOR_DEP:
        acc.motores.add(_MOTOR_DEP[nombre])


def _otros_gestores(acc: _Acumulador) -> None:
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1] == "Cargo.toml"]:
        texto = acc.leer(rel)
        if texto is None:
            continue
        try:
            doc = _toml(texto)
        except _Roto as error:
            acc.roto(rel, error)
            continue
        paquete = doc.get("package") if isinstance(doc.get("package"), dict) else None
        if paquete and paquete.get("name"):
            acc.agregar_paquete(_dir(rel), str(paquete["name"]), "cargo")
        acc.agregar_stack("rust", "lenguaje", rel, str(paquete.get("rust-version") or paquete.get("edition") or "") or None if paquete else None)
        deps = doc.get("dependencies") if isinstance(doc.get("dependencies"), dict) else {}
        for d in deps:
            if d in ("axum", "actix-web", "rocket", "warp"):
                acc.evidencia_api.append(f"{rel}: {d}")
                acc.agregar_stack(d, "framework", rel, None)
        acc.agregar_comando("construir", "cargo build", rel, "inferido")
        acc.agregar_comando("probar", "cargo test", rel, "inferido")
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1] == "go.mod"]:
        texto = acc.leer(rel)
        if texto is None:
            continue
        mod = re.search(r"(?m)^module\s+(\S+)", texto)
        ver = re.search(r"(?m)^go\s+(\S+)", texto)
        if not mod:
            acc.desconocido.append(f"{rel}: no se pudo interpretar (sin línea module)")
            continue
        acc.agregar_paquete(_dir(rel), mod.group(1), "go")
        acc.agregar_stack("go", "lenguaje", rel, ver.group(1) if ver else None)
        for pista in ("gin-gonic/gin", "labstack/echo", "gofiber/fiber", "gorilla/mux", "go-chi/chi"):
            if pista in texto:
                acc.evidencia_api.append(f"{rel}: {pista}")
        acc.agregar_comando("construir", "go build ./...", rel, "inferido")
        acc.agregar_comando("probar", "go test ./...", rel, "inferido")
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1] == "go.work"]:
        texto = acc.leer(rel)
        if texto is not None and not re.search(r"(?m)^\s*(go|use)\b", texto):
            acc.desconocido.append(f"{rel}: no se pudo interpretar (sin directivas)")
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1] == "pom.xml"]:
        texto = acc.leer(rel) or ""
        m = re.search(r"<artifactId>([^<]+)</artifactId>", texto)
        acc.agregar_paquete(_dir(rel), m.group(1) if m else _dir(rel), "maven")
        acc.agregar_stack("java", "lenguaje", rel, None)
        if "spring-boot-starter-web" in texto:
            acc.evidencia_api.append(f"{rel}: spring-boot-starter-web")
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1] in ("build.gradle", "build.gradle.kts")]:
        acc.agregar_paquete(_dir(rel), _dir(rel) if _dir(rel) != "." else acc.ctx.project.name, "gradle")
        acc.agregar_stack("java", "lenguaje", rel, None)
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1] == "Gemfile"]:
        acc.agregar_paquete(_dir(rel), _dir(rel) if _dir(rel) != "." else acc.ctx.project.name, "bundler")
        acc.agregar_stack("ruby", "lenguaje", rel, None)
        acc.agregar_comando("instalar", "bundle install", rel, "inferido")
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1] == "composer.json"]:
        texto = acc.leer(rel)
        if texto is None:
            continue
        try:
            pkg = _json(texto)
        except _Roto as error:
            acc.roto(rel, error)
            continue
        acc.agregar_paquete(_dir(rel), str(pkg.get("name") or _dir(rel)), "composer")
        acc.agregar_stack("php", "lenguaje", rel, None)


def _workspaces(acc: _Acumulador) -> None:
    """Workspaces declarados: si un manifiesto cae en uno, su gestor es el de la raíz."""
    patrones: list[tuple[str, str]] = []
    raiz = acc.ctx.project / "package.json"
    if "package.json" in acc.conjunto:
        try:
            pkg = _json(_leer(raiz) or "")
            ws = pkg.get("workspaces")
            if isinstance(ws, dict):
                ws = ws.get("packages")
            if isinstance(ws, list):
                patrones.extend(("package.json", str(p)) for p in ws)
        except _Roto:
            pass  # ya quedó en desconocido
    if "pnpm-workspace.yaml" in acc.conjunto:
        texto = acc.leer("pnpm-workspace.yaml")
        if texto is not None:
            error = _yaml_error(texto)
            if error:
                acc.desconocido.append(f"pnpm-workspace.yaml: no se pudo interpretar ({error})")
            else:
                patrones.extend(("pnpm-workspace.yaml", p) for p in _yaml_lista(texto, "packages"))
    if "go.work" in acc.conjunto:
        texto = _leer(acc.ctx.project / "go.work") or ""
        for m in re.finditer(r"(?m)^\s*(?:use\s+)?(\./\S+)\s*$", texto):
            patrones.append(("go.work", m.group(1)))
    if "Cargo.toml" in acc.conjunto:
        try:
            doc = _toml(_leer(acc.ctx.project / "Cargo.toml") or "")
            miembros = (doc.get("workspace") or {}).get("members") if isinstance(doc.get("workspace"), dict) else None
            if isinstance(miembros, list):
                patrones.extend(("Cargo.toml", str(p)) for p in miembros)
        except _Roto:
            pass
    if not patrones:
        return
    for p in acc.paquetes:
        if p["ruta"] == ".":
            continue
        for fuente, patron in patrones:
            if _glob_dir(patron, p["ruta"]):
                if fuente == "pnpm-workspace.yaml":
                    p["gestor"] = "pnpm"
                break


def _make(acc: _Acumulador) -> None:
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1].casefold() in ("makefile",)]:
        texto = acc.leer(rel)
        if texto is None:
            continue
        directorio = _dir(rel)
        for m in re.finditer(r"(?m)^([A-Za-z0-9_][A-Za-z0-9_.-]*)\s*:(?!=)", texto):
            objetivo = m.group(1)
            for clase, nombres in _MAKE_CLASE.items():
                if objetivo in nombres:
                    prefijo = "make" if directorio == "." else f"make -C {directorio}"
                    acc.agregar_comando(clase, f"{prefijo} {objetivo}", rel, "declarado")
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1] == "tox.ini"]:
        texto = acc.leer(rel)
        if texto is not None and re.search(r"(?m)^\[(testenv|tox)", texto):
            acc.agregar_comando("probar", "tox", rel, "declarado")
            acc.agregar_framework("tox")
    for rel in [r for r in acc.rels if r.rsplit("/", 1)[-1] == "justfile"]:
        texto = acc.leer(rel) or ""
        for m in re.finditer(r"(?m)^([A-Za-z0-9_-]+)\s*:", texto):
            for clase, nombres in _MAKE_CLASE.items():
                if m.group(1) in nombres:
                    acc.agregar_comando(clase, f"just {m.group(1)}", rel, "declarado")


def _clasificar_ci(comando: str) -> str | None:
    c = comando.strip()
    if _RE_INSTALAR.search(c):
        return "instalar"
    if _RE_LINT.search(c):
        return "lint"
    if _RE_PROBAR.search(c):
        return "probar"
    if _RE_CONSTRUIR.search(c):
        return "construir"
    return None


def _ci(acc: _Acumulador) -> None:
    for rel in acc.rels:
        nombre = rel.rsplit("/", 1)[-1]
        sistema = None
        if rel.startswith(".github/workflows/") and nombre.endswith((".yml", ".yaml")):
            sistema = "github-actions"
        elif nombre == ".gitlab-ci.yml":
            sistema = "gitlab-ci"
        elif rel == ".circleci/config.yml":
            sistema = "circleci"
        elif nombre == "azure-pipelines.yml":
            sistema = "azure-pipelines"
        elif nombre == "bitbucket-pipelines.yml":
            sistema = "bitbucket-pipelines"
        elif nombre == ".travis.yml":
            sistema = "travis"
        elif nombre == "Jenkinsfile":
            sistema = "jenkins"
        if not sistema:
            continue
        texto = acc.leer(rel)
        comandos: list[str] = []
        if texto is not None:
            if sistema == "jenkins":
                comandos = [m.group(1).strip() for m in re.finditer(r"""\b(?:sh|bat)\s*\(?\s*['"]([^'"\n]+)['"]""", texto)]
            else:
                error = _yaml_error(texto)
                if error:
                    acc.desconocido.append(f"{rel}: no se pudo interpretar ({error})")
                else:
                    comandos = _yaml_comandos(texto, ("run", "command", "script", "before_script", "install", "bash", "pwsh"))
        acc.ci.append({"archivo": rel, "sistema": sistema, "comandos": comandos})
        for c in comandos:
            clase = _clasificar_ci(c)
            if clase:
                acc.agregar_comando(clase, c, rel, "declarado")


_DIRS_PRUEBAS = ("tests", "test", "__tests__", "spec", "e2e", "cypress")


def _pruebas(acc: _Acumulador) -> dict:
    carpetas: set[str] = set()
    for rel in acc.rels:
        partes = rel.split("/")[:-1]
        for i, p in enumerate(partes):
            if p.casefold() in _DIRS_PRUEBAS:
                carpetas.add("/".join(partes[: i + 1]))
                break
    unittest_fuente = None
    for rel in acc.rels:
        if rel.endswith(".py") and re.search(r"(^|/)(tests?|__tests__)/", rel) and (rel.rsplit("/", 1)[-1].startswith("test") or rel.endswith("_test.py")):
            texto = _leer(acc.ctx.project / rel) or ""
            if re.search(r"\bimport unittest\b|\bfrom unittest\b|unittest\.TestCase", texto):
                unittest_fuente = rel
                break
    if unittest_fuente:
        acc.agregar_framework("unittest")
        acc.agregar_comando("probar", "python -m unittest discover", unittest_fuente, "inferido")
    if acc.pytest_fuente:
        acc.agregar_framework("pytest")
        acc.agregar_comando("probar", "python -m pytest", acc.pytest_fuente, "inferido")
    for rel in acc.rels:
        nombre = rel.rsplit("/", 1)[-1].casefold()
        for prefijo, fw in (("playwright.config.", "playwright"), ("vitest.config.", "vitest"), ("jest.config.", "jest"),
                            ("cypress.config.", "cypress")):
            if nombre.startswith(prefijo):
                acc.agregar_framework(fw)
        if nombre.endswith("_test.go"):
            acc.agregar_framework("go-test")
    return {"frameworks": sorted(acc.frameworks), "carpetas": sorted(carpetas)}


def _datos(acc: _Acumulador) -> dict:
    migraciones: set[str] = set()
    for rel in acc.rels:
        partes = rel.split("/")
        for i, p in enumerate(partes[:-1]):
            if p.casefold() in ("migrations", "migrate", "alembic"):
                migraciones.add("/".join(partes[: i + 1]))
                break
        nombre = partes[-1].casefold()
        if nombre == "alembic.ini":
            migraciones.add(rel)
        if nombre.endswith((".db", ".sqlite", ".sqlite3")):
            acc.motores.add("sqlite")
        if nombre.startswith(("docker-compose", "compose")) and nombre.endswith((".yml", ".yaml")):
            texto = acc.leer(rel) or ""
            for m in re.finditer(r"(?m)^\s*image:\s*['\"]?([^\s'\"]+)", texto):
                imagen = m.group(1).casefold().rsplit("/", 1)[-1]
                for pista, motor in _MOTOR_IMAGEN:
                    if pista in imagen:
                        acc.motores.add(motor)
                        break
        if nombre == "schema.prisma":
            texto = acc.leer(rel) or ""
            m = re.search(r'provider\s*=\s*"([^"]+)"', texto)
            if m and m.group(1).casefold() in _MOTOR_PRISMA:
                acc.motores.add(_MOTOR_PRISMA[m.group(1).casefold()])
        if nombre == "alembic.ini":
            texto = acc.leer(rel) or ""
            m = _RE_URL_DB.search(texto)
            if m:
                acc.motores.add(_MOTOR_PRISMA.get(m.group(1).casefold(), m.group(1).casefold()))
    return {"migraciones": sorted(migraciones), "motores": sorted(acc.motores)}


def _interfaz(acc: _Acumulador) -> dict:
    web = list(acc.evidencia_web)
    api = list(acc.evidencia_api)
    for rel in acc.rels:
        nombre = rel.rsplit("/", 1)[-1].casefold()
        if nombre == "index.html" and rel.count("/") <= 1:
            web.append(rel)
        elif nombre.endswith((".tsx", ".jsx", ".vue", ".svelte")) and len(web) < 20:
            web.append(rel)
        elif nombre.split(".")[0] in ("openapi", "swagger") and nombre.endswith((".yaml", ".yml", ".json")):
            api.append(rel)
        elif nombre.endswith(".proto"):
            api.append(rel)
    if "flask" in acc.deps_py and any("/templates/" in "/" + r for r in acc.rels):
        web.append("flask con templates/")
    web = sorted(set(web))[:10]
    api = sorted(set(api))[:10]
    return {"web": bool(web), "api": bool(api), "evidencia": web + [e for e in api if e not in web]}


def _lenguajes(rels: list[str]) -> dict:
    cuenta: dict[str, int] = {}
    for rel in rels:
        nombre = rel.rsplit("/", 1)[-1]
        punto = nombre.rfind(".")
        if punto <= 0:
            continue
        lang = _LANG_EXT.get(nombre[punto:].lower())
        if lang:
            cuenta[lang] = cuenta.get(lang, 0) + 1
    return {k: cuenta[k] for k in sorted(cuenta)}


def relevar(ctx: Ctx) -> dict:
    """Inventario del repo. Solo lee. Nunca levanta por un archivo roto: lo manda a `desconocido`."""
    listado = mapa.recorrer(ctx, ctx.project, ".", None)
    rels = [rel for rel, _e in listado]
    acc = _Acumulador(ctx, rels)
    lenguajes = _lenguajes(rels)
    _node(acc)
    _python(acc)
    _otros_gestores(acc)
    _workspaces(acc)
    _make(acc)
    _ci(acc)
    pruebas = _pruebas(acc)
    datos = _datos(acc)
    interfaz = _interfaz(acc)
    # Lenguajes vistos solo por extensión: una entrada con el primer archivo como fuente.
    presentes = {s["nombre"] for s in acc.stack}
    for lang in ("python", "javascript", "typescript", "go", "rust", "java", "kotlin", "ruby", "php", "csharp", "swift"):
        if lang in lenguajes and lang not in presentes:
            fuente = next(r for r in rels if _LANG_EXT.get(Path(r).suffix.lower()) == lang)
            acc.agregar_stack(lang, "lenguaje", fuente, None)
    for clase in _CLASES:
        acc.comandos[clase].sort(key=lambda c: (c["confianza"] != "declarado", c["fuente"], c["comando"]))
    vacio = not rels
    desconocido = list(acc.desconocido)
    if vacio:
        desconocido.append("repositorio vacío: no hay archivos para relevar")
    else:
        if not acc.stack:
            desconocido.append("stack: no hay manifiestos ni código reconocible")
        for clase, etiqueta in (("probar", "cómo probar"), ("construir", "cómo construir"), ("ejecutar", "cómo ejecutar"),
                                ("instalar", "cómo instalar")):
            if not acc.comandos[clase]:
                desconocido.append(f"{etiqueta}: ningún script, Makefile, CI ni convención lo declara")
    configs = [r for r in rels if _es_config(r)]
    return {
        "esquema": _ESQUEMA,
        "generado": ahora(),
        "huella": _huella_de(ctx.project, configs),
        "lenguajes": lenguajes,
        "stack": sorted(acc.stack, key=lambda s: (s["tipo"] != "lenguaje", s["nombre"])),
        "paquetes": sorted(acc.paquetes, key=lambda p: (p["ruta"], p["gestor"], p["nombre"])),
        "comandos": acc.comandos,
        "ci": acc.ci,
        "pruebas": pruebas,
        "datos": datos,
        "interfaz": interfaz,
        "instrucciones_ia": sorted(r for r in rels if _es_ia(r)),
        "git": _git(ctx.project),
        "vacio": vacio,
        "desconocido": desconocido,
    }


# --- persistencia ---------------------------------------------------------------------------------


def _ruta(ctx: Ctx) -> Path:
    return ctx.home / "inventario.json"


def guardar(ctx: Ctx, inv: dict) -> None:
    guardar_json(_ruta(ctx), inv)


def cargar(ctx: Ctx) -> dict | None:
    path = _ruta(ctx)
    if not path.is_file():
        return None
    try:
        obj = cargar_json(path)
    except Exception:
        return None
    if not isinstance(obj, dict) or obj.get("esquema") != _ESQUEMA:
        return None
    return obj


def vigente(ctx: Ctx) -> bool:
    """¿La huella de los archivos de configuración sigue siendo la del inventario guardado? No releva todo."""
    inv = cargar(ctx)
    if inv is None:
        return False
    return _huella_de(ctx.project, _configs_en_disco(ctx)) == inv.get("huella")


# --- recomendaciones ------------------------------------------------------------------------------

_ALCANCE = {
    "skillspector": "Control: escanea toda skill, comando o plugin nuevo antes de activarlo",
    "playwright-cli": "Verificador: mirar en pantalla los AC de una app web",
    "axe-core": "Experience Lab: reglas de accesibilidad en cada ensayo",
    "graphify": "Control y Planificador: orientarse en un repo grande",
}
_REPO_GRANDE = 1000  # mismo umbral que `tako externos recomendar`


def recomendar(inv: dict) -> list[dict]:
    """Especialistas del catálogo que conviene ofrecer, cada uno atado a un dato del inventario.

    Mismo criterio que `tako externos recomendar`: skillspector siempre primero (obligatorio); playwright-cli si hay
    web (JavaScript, TypeScript o una interfaz web); graphify si el repo pasa de 1000 archivos de código."""
    from takolib.externos import CATALOGO

    def ficha(nombre: str, motivo: str, obligatoria: bool) -> dict:
        datos = CATALOGO.get(nombre, {})
        return {
            "nombre": nombre,
            "motivo": motivo,
            "procedencia": str(datos.get("repo") or ""),
            "alcance": _ALCANCE.get(nombre, ""),
            "obligatoria": obligatoria,
        }

    salida = [ficha("skillspector", "obligatorio: escanea toda skill nueva antes de activarla", True)]
    lenguajes = inv.get("lenguajes") if isinstance(inv.get("lenguajes"), dict) else {}
    stack = inv.get("stack") if isinstance(inv.get("stack"), list) else []
    interfaz = inv.get("interfaz") if isinstance(inv.get("interfaz"), dict) else {}
    web = [s for s in stack if isinstance(s, dict) and s.get("nombre") in _WEB_JS]
    if web:
        motivo = f"web: {web[0]['nombre']} en {web[0].get('fuente')}; verificar los AC en pantalla"
    elif interfaz.get("web") and interfaz.get("evidencia"):
        motivo = f"web: {interfaz['evidencia'][0]}; verificar los AC en pantalla"
    elif lenguajes.get("javascript") or lenguajes.get("typescript"):
        n = int(lenguajes.get("javascript") or 0) + int(lenguajes.get("typescript") or 0)
        motivo = f"{n} archivos JavaScript/TypeScript: verificar los AC en pantalla"
    else:
        motivo = ""
    if motivo and "playwright-cli" in CATALOGO:
        salida.append(ficha("playwright-cli", motivo, False))
    total = sum(int(v) for v in lenguajes.values() if isinstance(v, int))
    if total >= _REPO_GRANDE and "graphify" in CATALOGO:
        salida.append(ficha("graphify", f"repo grande: {total} archivos de código; un grafo ayuda a orientarse", False))
    return salida
