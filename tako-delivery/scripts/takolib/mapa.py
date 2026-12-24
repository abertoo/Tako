"""Índice del repo: archivos, símbolos e imports. No es estado: si discute con el disco, gana el disco.

El sha1 reusa simbolos e importa. importado_por se recalcula siempre. Un importador
cuyo byte no cambió se vuelve a resolver solo si aparecieron o desaparecieron archivos de su lenguaje.
`vigencia` compara el mapa con el disco por contenido (tam y mtime_ns solo evitan releer) y `actualizar`
reextrae lo obsoleto con el mismo resultado que construir desde cero.
"""

from __future__ import annotations

import ast
import hashlib
import os
import re
import time
from pathlib import Path

from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.util import ahora, cargar_json, clave, guardar_json, normalizar, partir_comas

_TOPE_BYTES = 400 * 1024
_MSG_SIN_MAPA = "no hay mapa: corré `tako mapa construir`."
_SKIP_DIRS = frozenset(
    {
        ".git",
        "node_modules",
        "dist",
        "build",
        ".venv",
        "venv",
        "__pycache__",
        ".next",
        ".expo",
        "coverage",
    }
)
_LANGS = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".mts": "typescript",
    ".cts": "typescript",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".sql": "sql",
}
_JS_EXT = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")
_DRIVE = re.compile(r"^[A-Za-z]:/")
_TOKENS = re.compile(r"[0-9A-Za-z_]+")

_RE_JS_FROM = re.compile(
    r"""\b(?:import|export)\b[^;{]*?(?:\{[^}]*\})?\s*from\s*['"]([^'"]+)['"]"""
)
_RE_JS_SIDE = re.compile(r"""\bimport\s*['"]([^'"]+)['"]""")
_RE_JS_REQUIRE = re.compile(r"""\brequire\s*\(\s*['"]([^'"]+)['"]\s*\)""")
_RE_JS_DYN = re.compile(r"""\bimport\s*\(\s*['"]([^'"]+)['"]\s*\)""")
_RE_JS_FN = re.compile(
    r"""(?m)^[ \t]*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s+([A-Za-z_$][\w$]*)\s*\("""
)
_RE_JS_CLASS = re.compile(
    r"""(?m)^[ \t]*(?:export\s+)?(?:default\s+)?class\s+([A-Za-z_$][\w$]*)"""
)
_RE_JS_ARROW = re.compile(
    r"""(?m)^[ \t]*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^\n=]+)?=\s*(?:async\s+)?(?:function\b|(?:\([^)\n]*\)|[A-Za-z_$][\w$]*)\s*=>)"""
)
_RE_JS_EXPORT_CONST = re.compile(
    r"""(?m)^[ \t]*export\s+(?:const|let|var)\s+([A-Za-z_$][\w$]*)\b"""
)
_RE_JS_EXPORT_BLOCK = re.compile(r"""\bexport\s*\{([^}]+)\}(?!\s*from)""")
_RE_JS_EXPORT_NAME = re.compile(
    r"""([A-Za-z_$][\w$]*)(?:\s+as\s+([A-Za-z_$][\w$]*))?"""
)

_RE_GO_FUNC = re.compile(
    r"""(?m)^func\s+(?:\(([^)]*)\)\s+)?([A-Za-z_]\w*)\s*(?:\[|\()"""
)
_RE_GO_TIPO = re.compile(
    r"""(?m)^type\s+([A-Za-z_]\w*)\s+(?:struct|interface)\b"""
)
_RE_GO_IMPORT = re.compile(
    r'(?m)^[ \t]*import\s+(?:[.\w]+\s+)?"([^"]+)"'
)
_RE_GO_BLOQUE = re.compile(r"""(?m)^[ \t]*import\s*\((.*?)\)""", re.S)
_RE_GO_SPEC = re.compile(r'''"([^"]+)"''')

_RE_RS_SIM = re.compile(
    r"""(?m)^[ \t]*(?:pub(?:\([^)]*\))?\s+)?(?:(?:async|unsafe|const)\s+)*(fn|struct|enum|trait|type)\s+([A-Za-z_]\w*)"""
)
_RE_RS_MOD = re.compile(
    r"""(?m)^[ \t]*(?:pub(?:\([^)]*\))?\s+)?mod\s+([A-Za-z_]\w*)\s*;"""
)
_RE_RS_USE = re.compile(
    r"""(?m)^[ \t]*(?:pub(?:\([^)]*\))?\s+)?use\s+([^;]+);"""
)

_RE_JAVA_TIPO = re.compile(
    r"""(?m)^[ \t]*(?:(?:public|protected|private|abstract|final|static|sealed|strictfp)\s+)*(class|interface|enum|record)\s+([A-Za-z_]\w*)"""
)
_RE_JAVA_MET = re.compile(
    r"""(?m)^[ \t]*(?:(?:public|protected|private|static|final|abstract|synchronized|native|default|strictfp)\s+)+([A-Za-z_][\w<>\[\]]*)\s+([A-Za-z_]\w*)\s*\("""
)
_RE_JAVA_IMPORT = re.compile(
    r"""(?m)^[ \t]*import\s+(static\s+)?([A-Za-z_][\w.]*)\s*;"""
)
_JAVA_NO_METODO = frozenset({"class", "interface", "enum", "record"})
_JAVA_BASES = ("", "src", "src/main/java", "src/test/java")

_RE_SQL = re.compile(
    r"""(?is)\bcreate\s+(?:or\s+replace\s+)?(?:temp(?:orary)?\s+)?"""
    r"""(table|view|function|policy)\s+(?:if\s+not\s+exists\s+)?"""
    r"""(?:(?:"[^"]+"|\[[^\]]+\]|[A-Za-z_]\w*)\s*\.\s*)?"""
    r"""(?:"([^"]+)"|\[([^\]]+)\]|([A-Za-z_]\w*))"""
)
_SQL_TIPO = {
    "table": "tabla",
    "view": "vista",
    "function": "funcion",
    "policy": "policy",
}


class _Regla:
    def __init__(self, neg: bool, solo_dir: bool, sin_barra: bool, ancla: str, regex: re.Pattern) -> None:
        self.neg = neg
        self.solo_dir = solo_dir
        self.sin_barra = sin_barra
        self.ancla = ancla
        self.regex = regex


def _ruta(ctx: Ctx) -> Path:
    return ctx.home / "mapa" / "mapa.json"


def _linea(texto: str, inicio: int) -> int:
    return texto.count("\n", 0, inicio) + 1


def _contar_lineas(data: bytes) -> int:
    if not data:
        return 0
    normal = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    total = normal.count(b"\n")
    if not normal.endswith(b"\n"):
        total += 1
    return total


def _tokens(texto: str) -> list[str]:
    return [t for t in _TOKENS.findall(texto.casefold()) if len(t) >= 3]


def _home_rel(ctx: Ctx) -> str | None:
    try:
        rel = ctx.home.resolve().relative_to(ctx.project.resolve())
    except ValueError:
        return None
    if rel == Path("."):
        return None
    return rel.as_posix()


def _compilar_patron(patron: str) -> re.Pattern:
    i = 0
    n = len(patron)
    partes: list[str] = []
    while i < n:
        if patron.startswith("**/", i):
            partes.append("(?:.*/)?")
            i += 3
            continue
        if patron.startswith("**", i):
            partes.append(".*")
            i += 2
            continue
        ch = patron[i]
        if ch == "*":
            partes.append("[^/]*")
        elif ch == "?":
            partes.append("[^/]")
        else:
            partes.append(re.escape(ch))
        i += 1
    return re.compile("".join(partes) + r"\Z")


def _leer_gitignore(directorio: Path, ancla: str) -> list[_Regla]:
    archivo = directorio / ".gitignore"
    try:
        if not archivo.is_file() or archivo.is_symlink():
            return []
        texto = archivo.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    reglas: list[_Regla] = []
    for cruda in texto.splitlines():
        linea = cruda.strip()
        if not linea or linea.startswith("#"):
            continue
        neg = linea.startswith("!")
        if neg:
            linea = linea[1:].strip()
        if not linea:
            continue
        solo_dir = linea.endswith("/")
        if solo_dir:
            linea = linea.rstrip("/")
        anclado = linea.startswith("/")
        if anclado:
            linea = linea[1:]
        if not linea:
            continue
        sin_barra = ("/" not in linea) and not anclado
        try:
            regex = _compilar_patron(linea)
        except re.error:
            continue
        reglas.append(_Regla(neg, solo_dir, sin_barra, ancla, regex))
    return reglas


def _reglas_hasta(project: Path, raiz_rel: str) -> list[_Regla]:
    reglas = _leer_gitignore(project, "")
    actual = ""
    if raiz_rel and raiz_rel != ".":
        for parte in raiz_rel.split("/"):
            actual = f"{actual}/{parte}" if actual else parte
            reglas.extend(_leer_gitignore(project / actual, actual))
    return reglas


def _coincide(regla: _Regla, rel: str, es_dir: bool) -> bool:
    if regla.solo_dir and not es_dir:
        return False
    if regla.ancla:
        prefijo = regla.ancla + "/"
        if rel == regla.ancla:
            local = ""
        elif rel.startswith(prefijo):
            local = rel[len(prefijo) :]
        else:
            return False
    else:
        local = rel
    if regla.sin_barra:
        base = local.rsplit("/", 1)[-1]
        return regla.regex.fullmatch(base) is not None
    return regla.regex.fullmatch(local) is not None


def _ignorado(rel: str, es_dir: bool, reglas: list[_Regla]) -> bool:
    malo = False
    for regla in reglas:
        if _coincide(regla, rel, es_dir):
            malo = not regla.neg
    return malo


def _bajo_home(rel: str, home_rel: str | None) -> bool:
    if not home_rel:
        return False
    return rel == home_rel or rel.startswith(home_rel + "/")


def _resolver_raiz(ctx: Ctx, raiz: str | Path | None) -> tuple[Path, str]:
    project = ctx.project.resolve()
    if raiz is None:
        if not project.is_dir():
            raise TakoError("no existe la raiz .")
        return project, "."
    texto = str(raiz).strip()
    candidato = Path(texto)
    if not candidato.is_absolute():
        candidato = ctx.project / candidato
    if not candidato.is_dir():
        raise TakoError(f"no existe la raiz {texto}.")
    try:
        rel = candidato.resolve().relative_to(project)
    except ValueError:
        raise TakoError("la raiz queda fuera del repo.")
    campo = rel.as_posix()
    if campo in ("", "."):
        return candidato.resolve(), "."
    return candidato.resolve(), campo


_SECRETO_PREFIJOS = (".env", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "credentials", "service-account", ".npmrc", ".pypirc", ".netrc")
_SECRETO_SUFIJOS = (".pem", ".key", ".pfx", ".p12", ".jks", ".keystore", ".ppk", ".kdbx")


def es_secreto(nombre: str) -> bool:
    """Archivos que nunca se indexan ni se leen, estén o no en .gitignore."""
    n = nombre.casefold()
    return n.startswith(_SECRETO_PREFIJOS) or n.endswith(_SECRETO_SUFIJOS)


def recorrer(ctx: Ctx, base: Path, raiz_rel: str, aceptar=None) -> list[tuple[str, os.DirEntry]]:
    """Archivos del repo que pasan los filtros de carpeta, .gitignore y secretos. Sin leer contenido.

    `aceptar(nombre)` recorta por nombre antes de mirar .gitignore. Devuelve (ruta relativa, DirEntry)."""
    project_res = ctx.project.resolve()
    home_rel = _home_rel(ctx)
    ancla = "" if raiz_rel == "." else raiz_rel
    pila: list[tuple[str, str, list[_Regla]]] = [(str(base), ancla, _reglas_hasta(ctx.project, ancla))]
    salida: list[tuple[str, os.DirEntry]] = []
    while pila:
        directorio, rel, reglas = pila.pop()
        try:
            with os.scandir(directorio) as it:
                entradas = list(it)
        except OSError:
            continue
        for entrada in entradas:
            try:
                if entrada.is_symlink():
                    continue
                nombre = entrada.name
                rel_e = f"{rel}/{nombre}" if rel else nombre
                if entrada.is_dir(follow_symlinks=False):
                    if nombre in _SKIP_DIRS or _bajo_home(rel_e, home_rel) or _ignorado(rel_e, True, reglas):
                        continue
                    try:
                        Path(entrada.path).resolve().relative_to(project_res)
                    except (ValueError, OSError):
                        continue
                    pila.append((entrada.path, rel_e, reglas + _leer_gitignore(Path(entrada.path), rel_e)))
                elif entrada.is_file(follow_symlinks=False):
                    if es_secreto(nombre) or _bajo_home(rel_e, home_rel):
                        continue
                    if aceptar is not None and not aceptar(nombre):
                        continue
                    if _ignorado(rel_e, False, reglas):
                        continue
                    salida.append((rel_e, entrada))
            except OSError:
                continue
    salida.sort(key=lambda t: t[0])
    return salida


def _candidatos(ctx: Ctx, base: Path, raiz_rel: str) -> list[tuple[str, str, int, int, str]]:
    """(rel, lang, tam, mtime_ns, ruta) de los archivos de código que caben, sin leerlos."""
    encontrados = []
    for rel, entrada in recorrer(ctx, base, raiz_rel, lambda n: os.path.splitext(n)[1].lower() in _LANGS):
        try:
            st = entrada.stat()
        except OSError:
            continue
        if st.st_size > _TOPE_BYTES:
            continue
        lang = _LANGS[os.path.splitext(entrada.name)[1].lower()]
        encontrados.append((rel, lang, st.st_size, st.st_mtime_ns, entrada.path))
    return encontrados


_RECIENTE_NS = 100_000_000


def _piezas(ctx: Ctx, base: Path, raiz_rel: str, tope: int, previos: dict[str, dict], atajo: bool):
    """Piezas del repo con sha. Con `atajo`, un archivo con el mismo tamaño y mtime_ns que el mapa no se relee."""
    piezas: list[dict] = []
    truncado = False
    for rel, lang, tam, mtime, ruta in _candidatos(ctx, base, raiz_rel):
        prev = previos.get(clave(ctx.project, rel)) if atajo else None
        data = None
        if (
            isinstance(prev, dict)
            and isinstance(prev.get("sha1"), str)
            and prev.get("tam") == tam
            and prev.get("mtime_ns") == mtime
            and isinstance(prev.get("lineas"), int)
        ):
            sha, lineas = prev["sha1"], prev["lineas"]
        else:
            # N8-01: si se escribió recién, otro cambio puede caer en el mismo tic del reloj y tener la misma fecha (16 ms en
            # Windows). Se guarda sin fecha: la próxima vez se relee. Es lo que hace Git con su índice.
            if mtime > time.time_ns() - _RECIENTE_NS:
                mtime = 0
            try:
                data = Path(ruta).read_bytes()
            except OSError:
                continue
            if b"\x00" in data[:8192]:
                continue
            sha, lineas = hashlib.sha1(data).hexdigest(), _contar_lineas(data)
        if len(piezas) >= tope:
            truncado = True
            break
        piezas.append({"rel": rel, "lang": lang, "tam": tam, "mtime_ns": mtime, "sha1": sha, "lineas": lineas, "data": data, "ruta": ruta})
    return piezas, truncado


def _listar(
    ctx: Ctx,
    base: Path,
    raiz_rel: str,
    con_bytes: bool,
) -> list[tuple[str, str, str, int, bytes]]:
    piezas, _t = _piezas(ctx, base, raiz_rel, 10**9, {}, False)
    return [(p["rel"], p["sha1"], p["lang"], p["lineas"], p["data"] if con_bytes else b"") for p in piezas]

def _agregar(simbolos: list[dict], vistos: set[tuple], nombre: str, tipo: str, linea: int) -> None:
    if not nombre:
        return
    llave = (nombre, tipo, linea)
    if llave in vistos:
        return
    vistos.add(llave)
    simbolos.append({"n": nombre, "t": tipo, "l": linea})


def _py_hit(parts: list[str], project: Path, por_clave: dict[str, str]) -> str | None:
    if not parts:
        return None
    base = "/".join(parts)
    for cand in (base + ".py", base + "/__init__.py"):
        hit = por_clave.get(clave(project, cand))
        if hit:
            return hit
    return None


def _py_abs(parts: list[str], project: Path, por_clave: dict[str, str]) -> str | None:
    hit = _py_hit(parts, project, por_clave)
    if hit or not parts or parts[0] == "src":
        return hit
    hit = _py_hit(["src", *parts], project, por_clave)
    if hit:
        return hit
    # Raíz de paquete que no es la del repo (scripts/, backend/app/…): vale si el sufijo es único.
    base = clave(project, "/".join(parts))
    colas = ("/" + base + ".py", "/" + base + "/__init__.py")
    candidatos = [real for k, real in por_clave.items() if k.endswith(colas)]
    return candidatos[0] if len(candidatos) == 1 else None


def _py_from(rel: str, nodo: ast.ImportFrom, project: Path, por_clave: dict[str, str]) -> list[str]:
    hits: list[str] = []
    if nodo.level == 0:
        parts = nodo.module.split(".") if nodo.module else []
        hit = _py_abs(parts, project, por_clave) if parts else None
        if hit:
            hits.append(hit)
        for alias in nodo.names:
            if alias.name == "*":
                continue
            sub = _py_abs(parts + [alias.name], project, por_clave)
            if sub:
                hits.append(sub)
        return hits
    dir_parts = rel.split("/")[:-1]
    subir = nodo.level - 1
    if subir > len(dir_parts):
        return []
    base = dir_parts[: len(dir_parts) - subir] if subir else list(dir_parts)
    if nodo.module:
        parts = base + nodo.module.split(".")
        hit = _py_hit(parts, project, por_clave)
        if hit:
            hits.append(hit)
        for alias in nodo.names:
            if alias.name == "*":
                continue
            sub = _py_hit(parts + [alias.name], project, por_clave)
            if sub:
                hits.append(sub)
        return hits
    for alias in nodo.names:
        if alias.name == "*":
            continue
        sub = _py_hit(base + [alias.name], project, por_clave)
        if sub:
            hits.append(sub)
    return hits


def _py_import(nodo: ast.Import, project: Path, por_clave: dict[str, str]) -> list[str]:
    hits: list[str] = []
    for alias in nodo.names:
        parts = alias.name.split(".")
        hit = None
        for n in range(len(parts), 0, -1):
            hit = _py_abs(parts[:n], project, por_clave)
            if hit:
                break
        if hit:
            hits.append(hit)
    return hits


def _extraer_python(texto: str, rel: str, project: Path, por_clave: dict[str, str]) -> tuple[list[dict], list[str]]:
    try:
        arbol = ast.parse(texto)
    except (SyntaxError, ValueError):
        return [], []
    simbolos: list[dict] = []
    importa: list[str] = []
    vistos: set[tuple] = set()

    def visitar(nodo: ast.AST, clases: list[str]) -> None:
        if isinstance(nodo, ast.ClassDef):
            _agregar(simbolos, vistos, nodo.name, "clase", nodo.lineno)
            for hijo in nodo.body:
                visitar(hijo, clases + [nodo.name])
            return
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
            nombre = ".".join(clases + [nodo.name]) if clases else nodo.name
            _agregar(simbolos, vistos, nombre, "funcion", nodo.lineno)
            for hijo in nodo.body:
                visitar(hijo, clases)
            return
        if isinstance(nodo, ast.ImportFrom):
            importa.extend(_py_from(rel, nodo, project, por_clave))
        elif isinstance(nodo, ast.Import):
            importa.extend(_py_import(nodo, project, por_clave))
        for hijo in ast.iter_child_nodes(nodo):
            visitar(hijo, clases)

    visitar(arbol, [])
    return simbolos, importa


def _blanquear_c(texto: str) -> str:
    chars = list(texto)
    n = len(chars)
    i = 0
    while i < n:
        c = chars[i]
        nxt = chars[i + 1] if i + 1 < n else ""
        if c == "/" and nxt == "/":
            while i < n and chars[i] != "\n":
                chars[i] = " "
                i += 1
            continue
        if c == "/" and nxt == "*":
            chars[i] = " "
            chars[i + 1] = " "
            i += 2
            while i < n:
                if chars[i] == "*" and i + 1 < n and chars[i + 1] == "/":
                    chars[i] = " "
                    chars[i + 1] = " "
                    i += 2
                    break
                if chars[i] != "\n":
                    chars[i] = " "
                i += 1
            continue
        if c in "'\"`":
            cita = c
            i += 1
            while i < n:
                if chars[i] == "\\":
                    i += 2
                    continue
                if chars[i] == "\n" and cita != "`":
                    break
                if chars[i] == cita:
                    i += 1
                    break
                i += 1
            continue
        i += 1
    return "".join(chars)


def _js_buscar(rel_sin: str, project: Path, por_clave: dict[str, str]) -> str | None:
    lower = rel_sin.lower()
    if any(lower.endswith(ext) for ext in _JS_EXT):
        return por_clave.get(clave(project, rel_sin))
    for ext in _JS_EXT:
        hit = por_clave.get(clave(project, rel_sin + ext))
        if hit:
            return hit
    base = rel_sin.rstrip("/")
    for ext in _JS_EXT:
        hit = por_clave.get(clave(project, f"{base}/index{ext}"))
        if hit:
            return hit
    return None


def _js_spec(archivo: str, spec: str, project: Path, por_clave: dict[str, str]) -> str | None:
    spec = spec.strip()
    if not spec or spec.startswith("node:"):
        return None
    if spec.startswith("/") or _DRIVE.match(spec):
        return None
    if spec.startswith("@/"):
        return _js_buscar("src/" + spec[2:], project, por_clave)
    if spec.startswith("./") or spec.startswith("../"):
        partes = archivo.split("/")[:-1]
        for seg in spec.split("/"):
            if seg in ("", "."):
                continue
            if seg == "..":
                if not partes:
                    return None
                partes.pop()
                continue
            partes.append(seg)
        if not partes:
            return None
        return _js_buscar("/".join(partes), project, por_clave)
    if spec.startswith("src/") or "/" in spec:
        return _js_buscar(spec, project, por_clave)
    return None


def _tipo_js(nombre: str) -> str:
    if nombre[:1].isupper() and any(c.islower() for c in nombre):
        return "componente"
    return "funcion"


def _extraer_js(texto: str, rel: str, project: Path, por_clave: dict[str, str]) -> tuple[list[dict], list[str]]:
    limpio = _blanquear_c(texto)
    simbolos: list[dict] = []
    vistos: set[tuple] = set()
    for match in _RE_JS_FN.finditer(limpio):
        _agregar(simbolos, vistos, match.group(1), _tipo_js(match.group(1)), _linea(limpio, match.start()))
    for match in _RE_JS_CLASS.finditer(limpio):
        _agregar(simbolos, vistos, match.group(1), "clase", _linea(limpio, match.start()))
    for match in _RE_JS_ARROW.finditer(limpio):
        _agregar(simbolos, vistos, match.group(1), _tipo_js(match.group(1)), _linea(limpio, match.start()))
    nombres = {s["n"] for s in simbolos}
    for match in _RE_JS_EXPORT_CONST.finditer(limpio):
        nombre = match.group(1)
        if nombre in nombres:
            continue
        _agregar(simbolos, vistos, nombre, "export", _linea(limpio, match.start()))
        nombres.add(nombre)
    for match in _RE_JS_EXPORT_BLOCK.finditer(limpio):
        linea = _linea(limpio, match.start())
        for parte in match.group(1).split(","):
            parte = re.sub(r"^\s*type\s+", "", parte.strip())
            encontrado = _RE_JS_EXPORT_NAME.match(parte)
            if not encontrado:
                continue
            nombre = encontrado.group(2) or encontrado.group(1)
            if nombre in nombres:
                continue
            _agregar(simbolos, vistos, nombre, "export", linea)
            nombres.add(nombre)
    specs: list[str] = []
    for regex in (_RE_JS_FROM, _RE_JS_SIDE, _RE_JS_REQUIRE, _RE_JS_DYN):
        specs.extend(m.group(1) for m in regex.finditer(limpio))
    importa: list[str] = []
    for spec in specs:
        hit = _js_spec(rel, spec, project, por_clave)
        if hit:
            importa.append(hit)
    return simbolos, importa


def _go_mod(project: Path) -> str | None:
    archivo = project / "go.mod"
    try:
        if not archivo.is_file() or archivo.is_symlink():
            return None
        texto = archivo.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    match = re.search(r"(?m)^module\s+(\S+)", texto)
    return match.group(1) if match else None


def _go_en_dir(dir_rel: str, por_clave: dict[str, str]) -> list[str]:
    hits: list[str] = []
    for path in por_clave.values():
        if not path.endswith(".go") or path.endswith("_test.go"):
            continue
        padre = path.rsplit("/", 1)[0] if "/" in path else ""
        if padre == dir_rel:
            hits.append(path)
    return hits


def _go_rel(archivo: str, spec: str) -> str | None:
    partes = archivo.split("/")[:-1]
    for seg in spec.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if not partes:
                return None
            partes.pop()
            continue
        partes.append(seg)
    return "/".join(partes)


def _extraer_go(
    texto: str,
    rel: str,
    project: Path,
    por_clave: dict[str, str],
    modulo: str | None,
) -> tuple[list[dict], list[str]]:
    limpio = _blanquear_c(texto)
    simbolos: list[dict] = []
    vistos: set[tuple] = set()
    for match in _RE_GO_FUNC.finditer(limpio):
        recv = match.group(1)
        nombre = match.group(2)
        if recv:
            tipo = re.search(r"([A-Za-z_]\w*)\s*$", recv.replace("*", " "))
            if tipo:
                nombre = f"{tipo.group(1)}.{nombre}"
        _agregar(simbolos, vistos, nombre, "funcion", _linea(limpio, match.start()))
    for match in _RE_GO_TIPO.finditer(limpio):
        _agregar(simbolos, vistos, match.group(1), "clase", _linea(limpio, match.start()))
    specs: list[str] = [m.group(1) for m in _RE_GO_IMPORT.finditer(limpio)]
    for bloque in _RE_GO_BLOQUE.finditer(limpio):
        specs.extend(m.group(1) for m in _RE_GO_SPEC.finditer(bloque.group(1)))
    importa: list[str] = []
    for spec in specs:
        dir_rel: str | None = None
        if spec.startswith("./") or spec.startswith("../"):
            dir_rel = _go_rel(rel, spec)
        elif modulo and (spec == modulo or spec.startswith(modulo + "/")):
            dir_rel = "" if spec == modulo else spec[len(modulo) + 1 :]
        if dir_rel is None:
            continue
        importa.extend(_go_en_dir(dir_rel, por_clave))
    return simbolos, importa


def _rs_dir(archivo: str) -> str:
    partes = archivo.split("/")
    nombre = partes[-1]
    padre = "/".join(partes[:-1])
    if nombre in ("mod.rs", "lib.rs", "main.rs"):
        return padre
    if nombre.endswith(".rs"):
        stem = nombre[:-3]
        return f"{padre}/{stem}" if padre else stem
    return padre


def _rs_hit(base: str, project: Path, por_clave: dict[str, str]) -> str | None:
    for cand in (base + ".rs", base + "/mod.rs"):
        hit = por_clave.get(clave(project, cand))
        if hit:
            return hit
    return None


def _expandir_use(texto: str) -> list[str]:
    texto = texto.strip()
    if "{" not in texto:
        texto = re.sub(r"\s+as\s+[A-Za-z_]\w*\s*$", "", texto).strip()
        return [texto] if texto else []
    pre, _, post = texto.partition("{")
    interior, _, _ = post.partition("}")
    pre = pre.strip().strip(":")
    salidas: list[str] = []
    for parte in interior.split(","):
        parte = re.sub(r"\s+as\s+[A-Za-z_]\w*\s*$", "", parte.strip()).strip()
        if not parte:
            continue
        completo = f"{pre}::{parte}" if pre else parte
        salidas.extend(_expandir_use(completo))
    return salidas


def _rs_use(spec: str, archivo: str, project: Path, por_clave: dict[str, str], tiene_src: bool) -> str | None:
    segs = [s.strip() for s in spec.split("::")]
    segs = [s for s in segs if s]
    if not segs:
        return None
    if segs[0] in ("std", "core", "alloc"):
        return None
    mod_dir = _rs_dir(archivo)
    if segs[0] == "crate":
        base = "src" if tiene_src else ""
        segs = segs[1:]
    elif segs[0] == "super":
        partes = mod_dir.split("/") if mod_dir else []
        while segs and segs[0] == "super":
            if partes:
                partes.pop()
            segs = segs[1:]
        base = "/".join(p for p in partes if p)
    elif segs[0] == "self":
        base = mod_dir
        segs = segs[1:]
    else:
        return None
    mejor = None
    acc = base
    for seg in segs:
        if not seg or seg == "self":
            continue
        acc = f"{acc}/{seg}" if acc else seg
        hit = _rs_hit(acc, project, por_clave)
        if hit:
            mejor = hit
    return mejor


def _extraer_rust(
    texto: str,
    rel: str,
    project: Path,
    por_clave: dict[str, str],
    tiene_src: bool,
) -> tuple[list[dict], list[str]]:
    limpio = _blanquear_c(texto)
    simbolos: list[dict] = []
    vistos: set[tuple] = set()
    for match in _RE_RS_SIM.finditer(limpio):
        tipo = "funcion" if match.group(1) == "fn" else "clase"
        _agregar(simbolos, vistos, match.group(2), tipo, _linea(limpio, match.start()))
    importa: list[str] = []
    mod_dir = _rs_dir(rel)
    for match in _RE_RS_MOD.finditer(limpio):
        nombre = match.group(1)
        base = f"{mod_dir}/{nombre}" if mod_dir else nombre
        hit = _rs_hit(base, project, por_clave)
        if hit:
            importa.append(hit)
    for match in _RE_RS_USE.finditer(limpio):
        for spec in _expandir_use(match.group(1)):
            hit = _rs_use(spec, rel, project, por_clave, tiene_src)
            if hit:
                importa.append(hit)
    return simbolos, importa


def _java_hit(parts: list[str], project: Path, por_clave: dict[str, str]) -> str | None:
    if not parts:
        return None
    rel = "/".join(parts) + ".java"
    for base in _JAVA_BASES:
        cand = f"{base}/{rel}" if base else rel
        hit = por_clave.get(clave(project, cand))
        if hit:
            return hit
    return None


def _extraer_java(texto: str, project: Path, por_clave: dict[str, str]) -> tuple[list[dict], list[str]]:
    limpio = _blanquear_c(texto)
    eventos: list[tuple[int, str, str, int]] = []
    for match in _RE_JAVA_TIPO.finditer(limpio):
        eventos.append((match.start(), "tipo", match.group(2), _linea(limpio, match.start())))
    for match in _RE_JAVA_MET.finditer(limpio):
        if match.group(1) in _JAVA_NO_METODO:
            continue
        eventos.append((match.start(), "met", match.group(2), _linea(limpio, match.start())))
    eventos.sort()
    simbolos: list[dict] = []
    vistos: set[tuple] = set()
    clase = ""
    for _, kind, nombre, linea in eventos:
        if kind == "tipo":
            _agregar(simbolos, vistos, nombre, "clase", linea)
            clase = nombre
        else:
            calificado = f"{clase}.{nombre}" if clase else nombre
            _agregar(simbolos, vistos, calificado, "funcion", linea)
    importa: list[str] = []
    for match in _RE_JAVA_IMPORT.finditer(limpio):
        partes = [p for p in match.group(2).split(".") if p and p != "*"]
        hit = _java_hit(partes, project, por_clave)
        if not hit and len(partes) > 1:
            hit = _java_hit(partes[:-1], project, por_clave)
        if hit:
            importa.append(hit)
    return simbolos, importa


def _blanquear_sql(texto: str) -> str:
    chars = list(texto)
    n = len(chars)
    i = 0
    while i < n:
        c = chars[i]
        nxt = chars[i + 1] if i + 1 < n else ""
        if c == "-" and nxt == "-":
            while i < n and chars[i] != "\n":
                chars[i] = " "
                i += 1
            continue
        if c == "/" and nxt == "*":
            chars[i] = " "
            chars[i + 1] = " "
            i += 2
            while i < n:
                if chars[i] == "*" and i + 1 < n and chars[i + 1] == "/":
                    chars[i] = " "
                    chars[i + 1] = " "
                    i += 2
                    break
                if chars[i] != "\n":
                    chars[i] = " "
                i += 1
            continue
        if c == "'":
            i += 1
            while i < n:
                if chars[i] == "'" and i + 1 < n and chars[i + 1] == "'":
                    i += 2
                    continue
                if chars[i] == "'":
                    i += 1
                    break
                i += 1
            continue
        if c == "$":
            j = i + 1
            while j < n and (chars[j].isalnum() or chars[j] == "_"):
                j += 1
            if j < n and chars[j] == "$":
                tag = "".join(chars[i : j + 1])
                fin = texto.find(tag, j + 1)
                if fin != -1:
                    for k in range(i, fin + len(tag)):
                        if chars[k] != "\n":
                            chars[k] = " "
                    i = fin + len(tag)
                    continue
        i += 1
    return "".join(chars)


def _extraer_sql(texto: str) -> tuple[list[dict], list[str]]:
    limpio = _blanquear_sql(texto)
    simbolos: list[dict] = []
    vistos: set[tuple] = set()
    for match in _RE_SQL.finditer(limpio):
        tipo = _SQL_TIPO.get(match.group(1).lower())
        nombre = match.group(2) or match.group(3) or match.group(4)
        if not tipo or not nombre:
            continue
        _agregar(simbolos, vistos, nombre, tipo, _linea(limpio, match.start()))
    return simbolos, []


def _extraer(
    lang: str,
    texto: str,
    rel: str,
    project: Path,
    por_clave: dict[str, str],
    modulo: str | None,
    tiene_src: bool,
) -> tuple[list[dict], list[str]]:
    if lang == "python":
        return _extraer_python(texto, rel, project, por_clave)
    if lang in ("javascript", "typescript"):
        return _extraer_js(texto, rel, project, por_clave)
    if lang == "go":
        return _extraer_go(texto, rel, project, por_clave, modulo)
    if lang == "rust":
        return _extraer_rust(texto, rel, project, por_clave, tiene_src)
    if lang == "java":
        return _extraer_java(texto, project, por_clave)
    if lang == "sql":
        return _extraer_sql(texto)
    return [], []


def _norm_sims(simbolos: object) -> list[dict]:
    if not isinstance(simbolos, list):
        return []
    vistos: set[tuple] = set()
    salida: list[dict] = []
    for sim in simbolos:
        if not isinstance(sim, dict):
            continue
        nombre = sim.get("n")
        tipo = sim.get("t")
        if not isinstance(nombre, str) or not isinstance(tipo, str) or not nombre:
            continue
        try:
            linea = int(sim.get("l"))
        except (TypeError, ValueError):
            continue
        llave = (nombre, tipo, linea)
        if llave in vistos:
            continue
        vistos.add(llave)
        salida.append({"n": nombre, "t": tipo, "l": linea})
    salida.sort(key=lambda s: (s["l"], s["n"], s["t"]))
    return salida


def _filtrar_importa(
    project: Path,
    rel: str,
    importa: object,
    por_clave: dict[str, str],
) -> list[str]:
    if not isinstance(importa, list):
        return []
    propio = clave(project, rel)
    vistos: set[str] = set()
    salida: list[str] = []
    for dest in importa:
        if not isinstance(dest, str):
            continue
        c = clave(project, dest)
        canon = por_clave.get(c)
        if not canon or c == propio or canon in vistos:
            continue
        vistos.add(canon)
        salida.append(canon)
    salida.sort()
    return salida


def _norm_flujos(crudos: object) -> list[dict]:
    """nombre con las mismas mayúsculas; la descripción vacía se queda. Un nombre repetido no se agrega."""
    if not isinstance(crudos, list):
        return []
    salida: list[dict] = []
    vistos: set[str] = set()
    for item in crudos:
        if not isinstance(item, dict):
            continue
        nombre = item.get("nombre")
        if not isinstance(nombre, str) or not nombre.strip():
            continue
        nombre = nombre.strip()
        if nombre in vistos:
            continue
        vistos.add(nombre)
        desc = item.get("descripcion")
        salida.append({"nombre": nombre, "descripcion": desc if isinstance(desc, str) else ""})
    return salida


_TOPE_DEFECTO = 5000
_ESQUEMA = 2


def _familia(lang: str) -> str:
    return "javascript" if lang in ("javascript", "typescript") else lang


def _previos_de(ctx: Ctx, viejo: dict | None) -> dict[str, dict]:
    previos: dict[str, dict] = {}
    if viejo:
        for path, entrada in viejo["archivos"].items():
            if isinstance(entrada, dict):
                previos[clave(ctx.project, str(path))] = entrada
    return previos


def _tope_de(viejo: dict) -> int:
    tope = viejo.get("tope")
    if isinstance(tope, int) and tope >= 0:
        return tope
    stats = viejo.get("stats") if isinstance(viejo.get("stats"), dict) else {}
    if stats.get("truncado"):
        return len(viejo["archivos"])
    return _TOPE_DEFECTO


def _armar(ctx: Ctx, campo: str, base: Path, tope: int, viejo: dict | None, atajo: bool) -> dict:
    tope = max(tope, 0)
    previos = _previos_de(ctx, viejo)
    piezas, truncado = _piezas(ctx, base, campo, tope, previos, atajo)
    por_clave = {clave(ctx.project, p["rel"]): p["rel"] for p in piezas}
    tiene_src = any(p == "src" or p.startswith("src/") for p in por_clave.values())
    modulo = _go_mod(ctx.project)
    # Qué lenguajes pueden resolver distinto sus imports: los de los archivos que aparecieron o desaparecieron.
    afectados: set[str] | None = set()
    if viejo is None or viejo.get("esquema") != _ESQUEMA:
        afectados = None  # mapa sin marca (o inexistente): se reextrae todo una vez
    else:
        actuales = set(por_clave)
        langs = {p["rel"]: p["lang"] for p in piezas}
        for c, rel in por_clave.items():
            if c not in previos:
                afectados.add(_familia(langs[rel]))
        for c, prev in previos.items():
            if c not in actuales:
                afectados.add(_familia(str(prev.get("lang"))))
        if viejo.get("go_mod") != modulo:
            afectados.add("go")
        if viejo.get("tiene_src") != tiene_src:
            afectados.add("rust")
    salidas: dict[str, dict] = {}
    reusados = 0
    extraidos = 0
    for p in piezas:
        rel = p["rel"]
        prev = previos.get(clave(ctx.project, rel))
        if (
            afectados is not None
            and isinstance(prev, dict)
            and prev.get("sha1") == p["sha1"]
            and isinstance(prev.get("simbolos"), list)
            and isinstance(prev.get("importa"), list)
            and _familia(p["lang"]) not in afectados
        ):
            simbolos: object = prev["simbolos"]
            importa: object = prev["importa"]
            reusados += 1
        else:
            data = p["data"]
            if data is None:
                try:
                    data = Path(p["ruta"]).read_bytes()
                except OSError:
                    data = b""
            texto = data.decode("utf-8-sig", errors="replace")
            simbolos, importa = _extraer(p["lang"], texto, rel, ctx.project, por_clave, modulo, tiene_src)
            extraidos += 1
        salidas[rel] = {
            "lang": p["lang"],
            "lineas": p["lineas"],
            "sha1": p["sha1"],
            "tam": p["tam"],
            "mtime_ns": p["mtime_ns"],
            "simbolos": _norm_sims(simbolos),
            "importa": _filtrar_importa(ctx.project, rel, importa, por_clave),
            "importado_por": [],
        }
    for rel, entrada in salidas.items():
        for dest in entrada["importa"]:
            salidas[dest]["importado_por"].append(rel)
    for entrada in salidas.values():
        entrada["importado_por"] = sorted(set(entrada["importado_por"]))
    por_lang: dict[str, int] = {}
    for entrada in salidas.values():
        por_lang[entrada["lang"]] = por_lang.get(entrada["lang"], 0) + 1
    doc = {
        "esquema": _ESQUEMA,
        "generado": ahora(),
        "raiz": campo,
        "tope": tope,
        "go_mod": modulo,
        "tiene_src": tiene_src,
        "archivos": {p: salidas[p] for p in sorted(salidas)},
        "stats": {
            "archivos": len(salidas),
            "lineas": sum(e["lineas"] for e in salidas.values()),
            "por_lang": {nombre: por_lang[nombre] for nombre in sorted(por_lang)},
            "reusados": reusados,
            "extraidos": extraidos,
            "truncado": truncado,
        },
    }
    if isinstance(viejo, dict) and "flujos" in viejo:
        doc["flujos"] = _norm_flujos(viejo.get("flujos"))
    return doc


def construir(ctx: Ctx, raiz: str | Path | None = None, max_archivos: int = _TOPE_DEFECTO) -> dict:
    base, campo = _resolver_raiz(ctx, raiz)
    doc = _armar(ctx, campo, base, max_archivos, cargar(ctx), False)
    guardar_json(_ruta(ctx), doc)
    return doc


def _sin_tiempos(doc: dict) -> dict:
    return {k: v for k, v in doc.items() if k not in ("generado", "stats")}


def actualizar(ctx: Ctx) -> dict:
    """Reextrae solo lo obsoleto y recalcula las relaciones. Da lo mismo que construir desde cero."""
    viejo = cargar(ctx)
    if viejo is None:
        return construir(ctx)
    raiz = viejo.get("raiz") or "."
    base, campo = _resolver_raiz(ctx, None if raiz in (".", "") else str(raiz))
    doc = _armar(ctx, campo, base, _tope_de(viejo), viejo, True)
    if _sin_tiempos(doc) == _sin_tiempos(viejo) and viejo.get("esquema") == _ESQUEMA:
        viejo["stats"] = doc["stats"]
        return viejo  # nada cambió: no se reescribe
    guardar_json(_ruta(ctx), doc)
    return doc


_RE_RUTA = re.compile(r"[\w./\\-]+\.\w+")


def _flujos_obsoletos(ctx: Ctx, mapa: dict) -> list[str]:
    """Flujos (texto humano) que citan un archivo de código que ya no existe. No se borran."""
    salida: list[str] = []
    for flujo in mapa.get("flujos") or []:
        if not isinstance(flujo, dict):
            continue
        texto = f"{flujo.get('nombre', '')} {flujo.get('descripcion', '')}"
        for token in _RE_RUTA.findall(texto):
            if Path(token).suffix.lower() not in _LANGS:
                continue
            rel = normalizar(ctx.project, token)
            try:
                if (ctx.project / rel).is_file():
                    continue
            except OSError:
                pass
            salida.append(str(flujo.get("nombre")))
            break
    return salida


def _comparar(ctx: Ctx, mapa: dict) -> dict:
    raiz = mapa.get("raiz") or "."
    base, campo = _resolver_raiz(ctx, None if raiz in (".", "") else str(raiz))
    guardado = {clave(ctx.project, str(p)): (str(p), e) for p, e in mapa["archivos"].items()}
    piezas, truncado = _piezas(ctx, base, campo, _tope_de(mapa), {c: e for c, (_p, e) in guardado.items()}, True)
    disco = {clave(ctx.project, p["rel"]): p for p in piezas}
    agregados = sorted(p["rel"] for c, p in disco.items() if c not in guardado)
    borrados = sorted(path for c, (path, _e) in guardado.items() if c not in disco)
    cambiados = sorted(
        p["rel"]
        for c, p in disco.items()
        if c in guardado and str((guardado[c][1] or {}).get("sha1", "")) != p["sha1"]
    )
    return {"agregados": agregados, "borrados": borrados, "cambiados": cambiados, "truncado": truncado}


def vigencia(ctx: Ctx) -> dict:
    """¿El mapa guardado sigue diciendo la verdad? Por contenido; tamaño y mtime_ns solo evitan releer."""
    mapa = cargar(ctx)
    if mapa is None:
        return {
            "existe": False, "vigente": False, "agregados": [], "borrados": [], "cambiados": [],
            "generado": None, "truncado": False, "flujos_obsoletos": [],
        }
    c = _comparar(ctx, mapa)
    vigente = not (c["agregados"] or c["borrados"] or c["cambiados"])
    return {
        "existe": True,
        "vigente": vigente,
        "agregados": c["agregados"],
        "borrados": c["borrados"],
        "cambiados": c["cambiados"],
        "generado": mapa.get("generado"),
        "truncado": c["truncado"],
        "flujos_obsoletos": _flujos_obsoletos(ctx, mapa),
    }

def poner_flujos(ctx: Ctx, flujos: list[dict]) -> list[dict]:
    """Reemplaza mapa.flujos. No toca jira.features ni la cola."""
    doc = cargar(ctx)
    if doc is None:
        raise TakoError(_MSG_SIN_MAPA)
    doc["flujos"] = _norm_flujos(flujos)
    guardar_json(_ruta(ctx), doc)
    return doc["flujos"]


def cargar(ctx: Ctx) -> dict | None:
    path = _ruta(ctx)
    if not path.is_file():
        return None
    try:
        obj = cargar_json(path)
    except Exception:
        return None
    if not isinstance(obj, dict) or not isinstance(obj.get("archivos"), dict):
        return None
    return obj


def _exigir(ctx: Ctx) -> dict:
    mapa = cargar(ctx)
    if mapa is None:
        raise TakoError(_MSG_SIN_MAPA)
    return mapa


def _indice(ctx: Ctx, mapa: dict) -> dict[str, str]:
    return {clave(ctx.project, p): p for p in mapa["archivos"]}


def _ubicar(ctx: Ctx, mapa: dict, raw: str) -> str:
    hit = _indice(ctx, mapa).get(clave(ctx.project, raw))
    if not hit:
        raise TakoError(f"no está en el mapa: {normalizar(ctx.project, raw)}.")
    return hit


def _rutas(valor: object) -> list[str]:
    if valor is None:
        return []
    if isinstance(valor, str):
        return partir_comas(valor)
    return [str(v) for v in valor if str(v).strip()]


def _canons(ctx: Ctx, indice: dict[str, str], valor: object) -> list[str]:
    salida: list[str] = []
    vistos: set[str] = set()
    for raw in _rutas(valor):
        hit = indice.get(clave(ctx.project, raw))
        if not hit or hit in vistos:
            continue
        vistos.add(hit)
        salida.append(hit)
    return salida


def _vecinos_de(entrada: object, campo: str) -> list[str]:
    if not isinstance(entrada, dict):
        return []
    valor = entrada.get(campo) or []
    if not isinstance(valor, list):
        return []
    return [v for v in valor if isinstance(v, str)]


def _alcanzar(mapa: dict, origen: str, campo: str, profundidad: int) -> list[str]:
    if profundidad < 1:
        return []
    vistos = {origen}
    frontera = [origen]
    orden: list[str] = []
    for _ in range(profundidad):
        siguiente: list[str] = []
        for nodo in frontera:
            for vec in _vecinos_de(mapa["archivos"].get(nodo), campo):
                if vec in vistos or vec not in mapa["archivos"]:
                    continue
                vistos.add(vec)
                orden.append(vec)
                siguiente.append(vec)
        frontera = siguiente
    return sorted(orden)


def resumen(ctx: Ctx, max_lineas: int = 40) -> list[str]:
    mapa = _exigir(ctx)
    if max_lineas < 1:
        return []
    archivos = mapa["archivos"]
    lineas = [
        f"{len(archivos)} archivos · {sum(int(a.get('lineas') or 0) for a in archivos.values() if isinstance(a, dict))} lineas"
    ]
    por_lang: dict[str, int] = {}
    por_carpeta: dict[str, int] = {}
    for path, entrada in archivos.items():
        if not isinstance(entrada, dict):
            continue
        lang = str(entrada.get("lang") or "?")
        por_lang[lang] = por_lang.get(lang, 0) + 1
        por_carpeta[path.split("/")[0] if "/" in path else "."] = (
            por_carpeta.get(path.split("/")[0] if "/" in path else ".", 0) + 1
        )
    if por_lang:
        langs = sorted(por_lang.items(), key=lambda kv: (-kv[1], kv[0]))
        lineas.append("lenguajes: " + ", ".join(f"{nombre} {n}" for nombre, n in langs))
    if por_carpeta:
        carps = sorted(por_carpeta.items(), key=lambda kv: (-kv[1], kv[0]))
        lineas.append("carpetas: " + ", ".join(f"{nombre} {n}" for nombre, n in carps))
    centrales = sorted(
        ((p, e) for p, e in archivos.items() if isinstance(e, dict)),
        key=lambda kv: (-len(_vecinos_de(kv[1], "importado_por")), kv[0]),
    )
    for path, entrada in centrales:
        n = len(_vecinos_de(entrada, "importado_por"))
        if n <= 0:
            break
        lineas.append(f"{path} · {n} importan")
        if len(lineas) >= max_lineas:
            break
    return lineas[:max_lineas]


def buscar(ctx: Ctx, texto: str, k: int = 10) -> list[str]:
    mapa = _exigir(ctx)
    if k < 0:
        k = 0
    consulta = (texto or "").strip()
    if not consulta or k == 0:
        return []
    qf = consulta.casefold()
    toks = _tokens(consulta)
    mejor: dict[str, tuple[int, str, int]] = {}
    for path, entrada in mapa["archivos"].items():
        if not isinstance(entrada, dict):
            continue
        base = path.rsplit("/", 1)[-1]
        score_arch = 0
        if qf in path.casefold():
            score_arch = 50
        elif toks and all(t in path.casefold() for t in toks):
            score_arch = 30
        if score_arch:
            linea_arch = f"{path}:1 {base} (archivo)"
            previo = mejor.get(linea_arch)
            if previo is None or score_arch > previo[0]:
                mejor[linea_arch] = (score_arch, path, 1)
        sims = entrada.get("simbolos") or []
        if not isinstance(sims, list):
            sims = []
        for sim in sims:
            if not isinstance(sim, dict):
                continue
            nombre = str(sim.get("n") or "")
            tipo = str(sim.get("t") or "")
            if not nombre:
                continue
            try:
                nlinea = int(sim.get("l") or 1)
            except (TypeError, ValueError):
                nlinea = 1
            nf = nombre.casefold()
            score = 0
            if nf == qf:
                score = 100
            elif qf in nf:
                score = 80
            elif toks and all(t in nf for t in toks):
                score = 70
            elif toks and any(t in nf for t in toks):
                score = 40
            if not score:
                continue
            linea = f"{path}:{nlinea} {nombre} ({tipo})"
            previo = mejor.get(linea)
            if previo is None or score > previo[0]:
                mejor[linea] = (score, path, nlinea)
    orden = sorted(mejor.items(), key=lambda kv: (-kv[1][0], kv[1][1], kv[1][2], kv[0]))
    return [linea for linea, _meta in orden[:k]]


def vecinos(ctx: Ctx, path: str, profundidad: int = 1) -> dict:
    mapa = _exigir(ctx)
    origen = _ubicar(ctx, mapa, path)
    if profundidad < 1:
        return {"importa": [], "importado_por": []}
    return {
        "importa": _alcanzar(mapa, origen, "importa", profundidad),
        "importado_por": _alcanzar(mapa, origen, "importado_por", profundidad),
    }


def impacto(ctx: Ctx, paths: list[str] | str, profundidad: int = 2, tope: int = 40) -> list[str]:
    mapa = _exigir(ctx)
    if profundidad < 1 or tope <= 0:
        return []
    indice = _indice(ctx, mapa)
    semillas = _canons(ctx, indice, paths)
    if not semillas:
        return []
    vistos = set(semillas)
    frontera = list(semillas)
    profundidad_de: dict[str, int] = {}
    for d in range(1, profundidad + 1):
        siguiente: list[str] = []
        for nodo in frontera:
            for vec in _vecinos_de(mapa["archivos"].get(nodo), "importado_por"):
                if vec in vistos or vec not in mapa["archivos"]:
                    continue
                vistos.add(vec)
                profundidad_de[vec] = d
                siguiente.append(vec)
        frontera = siguiente
    orden = sorted(profundidad_de.items(), key=lambda kv: (kv[1], kv[0]))
    return [p for p, _d in orden[:tope]]


def _lineas_choque(
    escribe: str,
    importa_lado: str,
    escrituras: list[str],
    otros: set[str],
    archivos: dict,
    project: Path,
) -> list[str]:
    lineas: list[str] = []
    for w in escrituras:
        for dep in _vecinos_de(archivos.get(w), "importado_por"):
            if dep not in otros:
                continue
            if clave(project, dep) == clave(project, w):
                continue
            lineas.append(f"{escribe} escribe {w}; {importa_lado} lo importa desde {dep}")
    return lineas


def choques(
    ctx: Ctx,
    writes_a: list[str] | str,
    reads_a: list[str] | str,
    writes_b: list[str] | str,
    reads_b: list[str] | str,
) -> list[str]:
    mapa = _exigir(ctx)
    indice = _indice(ctx, mapa)
    wa = _canons(ctx, indice, writes_a)
    ra = _canons(ctx, indice, reads_a)
    wb = _canons(ctx, indice, writes_b)
    rb = _canons(ctx, indice, reads_b)
    archivos = mapa["archivos"]
    lineas = _lineas_choque("A", "B", wa, set(wb + rb), archivos, ctx.project)
    lineas.extend(_lineas_choque("B", "A", wb, set(wa + ra), archivos, ctx.project))
    return sorted(set(lineas))


def sugerir_lee(ctx: Ctx, texto: str, k: int = 8) -> list[str]:
    mapa = _exigir(ctx)
    if k <= 0:
        return []
    archivos = mapa["archivos"]
    consulta = (texto or "").strip()
    if not consulta:
        orden = sorted(
            (p for p, e in archivos.items() if isinstance(e, dict)),
            key=lambda p: (-len(_vecinos_de(archivos[p], "importado_por")), p),
        )
        return orden[:k]
    toks = _tokens(consulta)
    if not toks:
        return []
    puntajes: list[tuple[int, int, str]] = []
    for path, entrada in archivos.items():
        if not isinstance(entrada, dict):
            continue
        blob = path.casefold()
        sims = entrada.get("simbolos") or []
        if isinstance(sims, list):
            for sim in sims:
                if isinstance(sim, dict):
                    blob += " " + str(sim.get("n") or "").casefold()
        hits = sum(1 for t in toks if t in blob)
        if hits == 0:
            continue
        central = min(len(_vecinos_de(entrada, "importado_por")), 5)
        puntajes.append((hits, central, path))
    puntajes.sort(key=lambda t: (-t[0], -t[1], t[2]))
    return [p for _h, _c, p in puntajes[:k]]


def diff(ctx: Ctx) -> dict:
    c = _comparar(ctx, _exigir(ctx))
    return {"nuevos": c["agregados"], "cambiados": c["cambiados"], "borrados": c["borrados"]}
