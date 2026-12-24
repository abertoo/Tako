"""Mover archivos de un repo existente sin romperlo y con vuelta atrás.

`plan` no toca nada: valida el mapa origen→destino, encuentra cada referencia y separa las que Tako sabe reescribir de las que no.
Con una sola que no sepa, el lote no se aplica: se achica el mapa. `aplicar` lo autoriza la persona; guarda copia de cada archivo,
mueve, reescribe, vuelve a correr las mismas pruebas y compara las dependencias. Si algo no da igual, restaura solo su lote.

LIMITE CONOCIDO: reescribe imports de Python y JavaScript/TypeScript, links de Markdown y rutas escritas completas. No mueve código de
otros lenguajes. Una ruta armada en tiempo de ejecución no se ve: por eso las pruebas son obligatorias.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from takolib import turno
from takolib.ctx import Args, Ctx
from takolib.errores import TakoError
from takolib.util import ahora, cargar_json, clave, guardar_json, normalizar

_PY, _JS, _MD = (".py", ".pyi"), (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts"), (".md", ".mdx", ".markdown")
_SIN_SOPORTE = (".go", ".rs", ".java", ".kt", ".cs", ".rb", ".php", ".c", ".h", ".cpp", ".hpp", ".swift", ".scala")
_VEDADO = (".git", ".github", ".claude", ".agents", ".codex", "node_modules")
_TOPE_TEXTO = 2_000_000
_RE_JS = re.compile(r"""(\bfrom\s*|\bimport\s*\(?\s*|\brequire\s*\(\s*|\b(?:jest|vi)\.mock\s*\(\s*)(['"])([^'"\n]+)\2""")
_RE_MD = re.compile(r"(\]\(\s*<?)([^)\s>#?]+)")


def _dir(ctx: Ctx) -> Path:
    return ctx.home / ".tako" / "reorganizaciones"


def _git(ctx: Ctx, *args: str) -> str:
    r = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=ctx.project, capture_output=True, text=True, encoding="utf-8",
                       stdin=subprocess.DEVNULL)
    if r.returncode:
        raise TakoError(f"git {args[0]} falló: {(r.stderr or r.stdout).strip()[-300:]}")
    return r.stdout


def _sha(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def _versionados(ctx: Ctx) -> list[str]:
    home = ctx.home.name + "/"
    return [f for f in _git(ctx, "ls-files", "-z").split("\0") if f and not f.startswith(home)]


def _sucios(ctx: Ctx) -> set[str]:
    sucios: set[str] = set()
    partes = _git(ctx, "status", "--porcelain", "-z", "--untracked-files=no").split("\0")
    i = 0
    while i < len(partes):
        if partes[i]:
            sucios.add(partes[i][3:])
            if partes[i][0] == "R":  # en un renombre, el origen va en el campo siguiente
                i += 1
                sucios.add(partes[i])
        i += 1
    return sucios


def _texto(path: Path) -> str | None:
    """Texto UTF-8 tal cual está, con sus saltos de línea. None si es binario, enorme o de otra codificación."""
    try:
        if path.is_symlink() or path.stat().st_size > _TOPE_TEXTO:
            return None
        crudo = path.read_bytes()
        return None if b"\0" in crudo else crudo.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


# --- mapa origen → destino ------------------------------------------------------------------------

def _expandir(ctx: Ctx, pares: list[tuple[str, str]], archivos: list[str]) -> tuple[dict[str, str], dict[str, str]]:
    """(archivo → archivo, carpeta → carpeta). Rechaza lo que pisa, lo que sale del repo y lo que no es de este lote."""
    from takolib.mapa import es_secreto

    mover: dict[str, str] = {}
    carpetas: dict[str, str] = {}
    for crudo_o, crudo_d in pares:
        o, d = normalizar(ctx.project, crudo_o).strip("/"), normalizar(ctx.project, crudo_d).strip("/")
        for r in (o, d):
            partes = PurePosixPath(r).parts
            if not partes or r == "." or ".." in partes or Path(r).is_absolute() or partes[0] in (*_VEDADO, ctx.home.name):
                raise TakoError(f"no se puede mover {r or crudo_o}: tiene que ser una ruta del repo fuera de {', '.join(_VEDADO)} y {ctx.home.name}.")
        if o in archivos:
            lote = {o: d}
        else:
            lote = {a: d + a[len(o):] for a in archivos if a.startswith(o + "/")}
            carpetas[o] = d
        if not lote:
            raise TakoError(f"{o} no está en Git: solo se mueve lo que tiene historia y vuelta atrás.")
        for a, b in lote.items():
            if mover.get(a, b) != b:
                raise TakoError(f"{a} aparece dos veces con destinos distintos.")
            mover[a] = b
    mover = {a: b for a, b in mover.items() if a != b}
    if not mover:
        raise TakoError("el mapa no mueve nada.")
    ocupados = {clave(ctx.project, a) for a in archivos if a not in mover}
    destinos: dict[str, str] = {}
    for a, b in mover.items():
        k = clave(ctx.project, b, True)
        if k in destinos:
            raise TakoError(f"{a} y {destinos[k]} irían al mismo lugar: {b}.")
        destinos[k] = a
        if clave(ctx.project, b) in ocupados or ((ctx.project / b).exists() and b not in mover):
            raise TakoError(f"{b} ya existe: no se pisa.")
        if es_secreto(PurePosixPath(a).name):
            raise TakoError(f"{a} puede tener secretos: movelo vos.")
        if a.endswith(_SIN_SOPORTE):
            raise TakoError(f"{a}: Tako no reescribe referencias de ese lenguaje, así que no lo mueve.")
    return mover, carpetas


# --- reescritura ----------------------------------------------------------------------------------

def _py_modulo(rel: str) -> list[str]:
    partes = rel.rsplit(".", 1)[0].split("/")
    return partes[:-1] if partes[-1] == "__init__" else partes


def _reescribir_py(ctx: Ctx, rel: str, texto: str, mover: dict[str, str], por_clave: dict[str, str]) -> tuple[str, list[str]]:
    """Cada import que toca un módulo movido se vuelve a escribir absoluto, con la misma raíz que ya usaba."""
    from takolib import mapa

    try:
        arbol = ast.parse(texto)
    except (SyntaxError, ValueError):
        return texto, [f"{rel}: no se puede leer como Python"]
    huecos: list[str] = []
    cambios: list[tuple[int, int, str]] = []
    lineas = texto.splitlines(keepends=True)

    def nuevo(parts: list[str], real: str) -> list[str] | None:
        """Nombre del módulo en su destino, quitándole la raíz (src/, backend/…) que el import no nombraba."""
        viejo, fin = _py_modulo(real), _py_modulo(mover.get(real, real))
        raiz = viejo[: len(viejo) - len(parts)]
        return fin[len(raiz):] if viejo[len(raiz):] == parts and fin[: len(raiz)] == raiz and len(fin) > len(raiz) else None

    for nodo in ast.walk(arbol):
        if not isinstance(nodo, (ast.Import, ast.ImportFrom)):
            continue
        hits = (mapa._py_import if isinstance(nodo, ast.Import) else lambda n, p, k: mapa._py_from(rel, n, p, k))(nodo, ctx.project, por_clave)
        relativo = isinstance(nodo, ast.ImportFrom) and nodo.level > 0
        if not any(h in mover for h in hits) and not (relativo and rel in mover and hits):
            continue
        donde = f"{rel}:{nodo.lineno}"
        if nodo.lineno != nodo.end_lineno and not isinstance(nodo, ast.ImportFrom):
            huecos.append(f"{donde}: import en varias líneas")
            continue
        nombres = [f"{a.name} as {a.asname}" if a.asname else a.name for a in nodo.names]
        if isinstance(nodo, ast.Import):
            partes = []
            for a, n in zip(nodo.names, nombres):
                parts = a.name.split(".")
                real = mapa._py_abs(parts, ctx.project, por_clave)
                if real not in mover:
                    partes.append(n)
                    continue
                fin = nuevo(parts, real)
                # Sin `as`, el código usa el nombre completo en cada llamada: cambiar solo el import lo rompería.
                if not fin or (not a.asname and len(parts) > 1) or (not a.asname and fin != parts and len(fin) > 1):
                    huecos.append(f"{donde}: `import {a.name}` sin alias")
                    fin = None
                    break
                partes.append(f"{'.'.join(fin)} as {a.asname or parts[-1]}")
            else:
                cambios.append(_tramo(lineas, nodo, "import " + ", ".join(partes)))
            continue
        base = (rel.split("/")[:-1][: len(rel.split("/")) - nodo.level] if relativo else []) + (nodo.module.split(".") if nodo.module else [])
        buscar = mapa._py_hit if relativo else mapa._py_abs
        grupos: dict[str, list[str]] = {}
        for a, n in zip(nodo.names, nombres):
            sub = None if a.name == "*" else buscar(base + [a.name], ctx.project, por_clave)
            real = sub or buscar(base, ctx.project, por_clave)
            if not real:
                huecos.append(f"{donde}: no se sabe de dónde sale {a.name}")
                break
            parts = base + ([a.name] if sub else [])
            if relativo:
                parts = _sin_raiz(ctx, parts)
                if parts is None:
                    huecos.append(f"{donde}: import relativo sin una raíz clara")
                    break
            fin = nuevo(parts, real)
            if not fin or (sub and len(fin) < 2):
                huecos.append(f"{donde}: el módulo quedaría fuera de su raíz")
                break
            if sub:
                alias = a.asname or a.name
                n = fin[-1] if fin[-1] == alias else f"{fin[-1]} as {alias}"
                fin = fin[:-1]
            grupos.setdefault(".".join(fin), []).append(n)
        else:
            sangria = re.match(r"[ \t]*", lineas[nodo.lineno - 1]).group()
            eol = "\r\n" if lineas[nodo.lineno - 1].endswith("\r\n") else "\n"
            cambios.append(_tramo(lineas, nodo, (eol + sangria).join(f"from {m} import {', '.join(ns)}" for m, ns in grupos.items())))
    for ini, fin, t in sorted(cambios, reverse=True):
        texto = texto[:ini] + t + texto[fin:]
    return texto, huecos


def _sin_raiz(ctx: Ctx, parts: list[str]) -> list[str] | None:
    """Ruta de carpetas → nombre importable: desde la raíz del paquete, la primera carpeta que tiene __init__.py."""
    for n in range(1, len(parts)):
        if (ctx.project.joinpath(*parts[:n]) / "__init__.py").is_file():
            return parts[n - 1:]
    return None


def _tramo(lineas: list[str], nodo: ast.AST, nuevo: str) -> tuple[int, int, str]:
    """(inicio, fin, texto) en caracteres. ast cuenta columnas en bytes UTF-8."""
    def pos(l: int, c: int) -> int:
        return sum(len(x) for x in lineas[: l - 1]) + len(lineas[l - 1].encode("utf-8")[:c].decode("utf-8"))

    return pos(nodo.lineno, nodo.col_offset), pos(nodo.end_lineno, nodo.end_col_offset), nuevo


def _resolver(desde: str, spec: str) -> str | None:
    partes = desde.split("/")[:-1]
    for seg in spec.split("/"):
        if seg == "..":
            if not partes:
                return None
            partes.pop()
        elif seg not in ("", "."):
            partes.append(seg)
    return "/".join(partes)


def _reescribir_js(ctx: Ctx, rel: str, texto: str, mover: dict[str, str], por_clave: dict[str, str]) -> tuple[str, list[str]]:
    from takolib.mapa import _js_spec

    final, huecos = mover.get(rel, rel), []

    def cambiar(m: re.Match) -> str:
        spec = m.group(3)
        relativo = spec.startswith(("./", "../")) or spec in (".", "..")
        real = _js_spec(rel, spec + "/" if spec in (".", "..") else spec, ctx.project, por_clave)
        if not real:
            # ./estilos.css o ./datos.json: también se mueven o quedan atrás.
            directo = _resolver(rel, spec) if relativo else None
            real = directo if directo and (ctx.project / directo).is_file() else None
            if relativo and not real and rel in mover:
                huecos.append(f"{rel}: no encuentro `{spec}`")
        if not real or (real not in mover and not (relativo and rel in mover)):
            return m.group(0)
        nuevo = mover.get(real, real)
        nombre = PurePosixPath(spec).name
        if not re.search(r"\.[A-Za-z]+$", nombre) or nombre == PurePosixPath(real).stem:  # el import no llevaba extensión
            if PurePosixPath(nuevo).suffix in _JS:
                nuevo = nuevo[: -len(PurePosixPath(nuevo).suffix)]
            if PurePosixPath(nuevo).name == "index" and nombre != "index":
                nuevo = nuevo[: -len("/index")]
        if relativo:
            r = os.path.relpath(nuevo, os.path.dirname(final) or ".").replace("\\", "/")
            nuevo = r if r.startswith(".") else "./" + r
        elif spec.startswith("@/"):
            if not nuevo.startswith("src/"):
                huecos.append(f"{rel}: `{spec}` quedaría fuera de src/")
                return m.group(0)
            nuevo = "@/" + nuevo[4:]
        return f"{m.group(1)}{m.group(2)}{nuevo}{m.group(2)}"

    return _RE_JS.sub(cambiar, texto), huecos


def _reescribir_md(ctx: Ctx, rel: str, texto: str, mover: dict[str, str], carpetas: dict[str, str]) -> str:
    final = mover.get(rel, rel)

    def cambiar(m: re.Match) -> str:
        ref = m.group(2)
        if re.match(r"[a-zA-Z][\w+.-]*:|/|#", ref):
            return m.group(0)
        real = _resolver(rel, ref)
        if not real or not (ctx.project / real).exists():
            return m.group(0)
        nuevo = mover.get(real) or carpetas.get(real) or real
        if nuevo == real and final == rel:
            return m.group(0)
        r = os.path.relpath(nuevo, os.path.dirname(final) or ".").replace("\\", "/")
        return m.group(1) + r + ("/" if ref.endswith("/") else "")

    return _RE_MD.sub(cambiar, texto)


def _reescribir_rutas(texto: str, mover: dict[str, str], carpetas: dict[str, str]) -> str:
    """Rutas completas escritas en CI, configuración, scripts y documentos. La más larga gana."""
    pares = sorted(({**carpetas, **mover}).items(), key=lambda p: -len(p[0]))
    pares = [(a, b) for a, b in pares if "/" in a]  # un nombre suelto (`utils.py`) puede ser cualquier cosa
    if not pares:
        return texto
    patron = re.compile(r"(?<![\w.\-/\\])(\./)?(" + "|".join(re.escape(a) for a, _ in pares) + r")(?![\w\-]|\.\w)")
    tabla = dict(pares)
    return patron.sub(lambda m: (m.group(1) or "") + tabla[m.group(2)], texto)


def _sospechas(rel: str, texto: str, mover: dict[str, str], carpetas: dict[str, str]) -> list[str]:
    """Menciones que no se tocan pero conviene mirar: nombre suelto y ruta con puntos dentro de un texto."""
    salida = []
    for a in mover:
        nombre = PurePosixPath(a).name
        punteada = ".".join(_py_modulo(a)) if a.endswith(_PY) else ""
        for buscado in (nombre, punteada if punteada.count(".") else ""):
            if not buscado or (buscado == nombre and ("/" in a and a in texto)):
                continue
            m = re.search(rf"(?<![\w./\-]){re.escape(buscado)}(?![\w\-])", texto)
            if m:
                salida.append(f"{rel}:{texto.count(chr(10), 0, m.start()) + 1} menciona {buscado}")
    return salida


def _calcular(ctx: Ctx, mover: dict[str, str], carpetas: dict[str, str], archivos: list[str]) -> tuple[dict[str, str], list[str], list[str]]:
    """({archivo: texto nuevo}, pendientes que impiden aplicar, menciones para mirar)."""
    por_clave = {clave(ctx.project, a): a for a in archivos}
    cambios, pendientes, sospechas = {}, [], []
    for rel in archivos:
        texto = _texto(ctx.project / rel)
        if texto is None:
            continue
        nuevo, huecos = texto, []
        if rel.endswith(_PY):
            nuevo, huecos = _reescribir_py(ctx, rel, texto, mover, por_clave)
            huecos = [] if huecos and "como Python" in huecos[0] and rel not in mover else huecos
        elif rel.endswith(_JS):
            nuevo, huecos = _reescribir_js(ctx, rel, texto, mover, por_clave)
        elif rel.endswith(_MD):
            nuevo = _reescribir_md(ctx, rel, texto, mover, carpetas)
        nuevo = _reescribir_rutas(nuevo, mover, carpetas)
        pendientes += huecos
        if nuevo != texto:
            cambios[rel] = nuevo
        sospechas += _sospechas(rel, nuevo, mover, carpetas)
    return cambios, pendientes, sospechas


# --- comprobación ---------------------------------------------------------------------------------

def _pruebas(ctx: Ctx, dadas: list[str]) -> list[str]:
    from takolib import inventario

    if dadas:
        return dadas
    inv = inventario.cargar(ctx) or {}
    declaradas = [str(c["comando"]) for c in (inv.get("comandos") or {}).get("probar") or [] if c.get("confianza") == "declarado"]
    if not declaradas:
        raise TakoError("no hay un comando de pruebas declarado: sin pruebas no se puede saber si mover rompió algo. Pasalo con --prueba \"…\".")
    return declaradas


def _correr_pruebas(ctx: Ctx, comandos: list[str]) -> list[dict]:
    salida = []
    for c in comandos:
        try:  # es el comando del propio repo, declarado o dado por la persona: corre con la shell, como en su CI
            r = subprocess.run(c, shell=True, cwd=ctx.project, capture_output=True, timeout=1800, stdin=subprocess.DEVNULL)
            code, texto = r.returncode, (r.stdout + r.stderr).decode("utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            code, texto = -1, "tardó más de 30 minutos"
        m = re.findall(r"(?i)\bran (\d+) tests?|\b(\d+) (?:tests? )?passed|^ℹ pass (\d+)|^# pass (\d+)", texto, re.MULTILINE)
        salida.append({"comando": c, "codigo": code, "pasaron": max((int(x) for g in m for x in g if x), default=None), "cola": texto.strip()[-600:]})
    return salida


def _paquetes_nuevos(ctx: Ctx, mover: dict[str, str]) -> list[str]:
    """`__init__.py` que faltarían: una carpeta nueva dentro de un paquete Python también tiene que ser paquete."""
    nuevos: set[str] = set()
    for b in mover.values():
        if b.endswith(_PY):
            dentro = False
            for d in reversed([p for p in PurePosixPath(b).parents if str(p) != "."]):
                init = f"{d}/__init__.py"
                if (ctx.project / init).is_file() or init in mover.values():
                    dentro = True
                elif dentro and not (ctx.project / d).is_dir():
                    nuevos.add(init)
    return sorted(nuevos)


def _aristas(ctx: Ctx, mover: dict[str, str]) -> list[list[str]]:
    """Dependencias entre archivos, con los nombres finales. Mover no puede agregar ni perder ninguna. Las de un
    `__init__.py` vacío no cuentan: son la carpeta, no código."""
    from takolib import mapa

    doc = mapa.construir(ctx)
    return sorted([mover.get(a, a), mover.get(b, b)] for a, e in (doc.get("archivos") or {}).items() for b in e.get("importa") or []
                  if not (b.endswith("/__init__.py") and not (ctx.project / b).read_bytes().strip()))


# --- ciclo ----------------------------------------------------------------------------------------

def _cargar(ctx: Ctx, id_: str) -> dict:
    if not re.fullmatch(r"R-\d{4}", id_ or ""):
        raise TakoError("falta el número: `tako reorganizar ver` los lista.")
    try:
        return cargar_json(_dir(ctx) / id_ / "plan.json")
    except (OSError, ValueError):
        raise TakoError(f"no existe {id_}: `tako reorganizar ver`.") from None


def _guardar(ctx: Ctx, plan: dict) -> None:
    guardar_json(_dir(ctx) / plan["id"] / "plan.json", plan)


def _ocupado(ctx: Ctx, tocados: set[str]) -> None:
    """Ni cambios sin commitear de otro, ni archivos que una tarea abierta tiene tomados."""
    from takolib import store

    ajenos = sorted(tocados & _sucios(ctx))
    if ajenos:
        raise TakoError(f"hay cambios sin commitear en archivos del lote: {', '.join(ajenos[:5])}. Commitealos o guardalos antes.")
    locks = [str(l.get("path")) for e in store.listar_expedientes(ctx) for l in e.get("locks") or [] if isinstance(l, dict)]
    claves = {clave(ctx.project, t) for t in tocados}
    tomados = [p for p in locks if clave(ctx.project, p) in claves]
    if tomados:
        raise TakoError(f"una tarea abierta tiene tomado {tomados[0]}: cerrala antes de mover archivos.")


def planear(ctx: Ctx, pares: list[tuple[str, str]], motivo: str, pruebas: list[str]) -> dict:
    if not motivo.strip():
        raise TakoError("falta --motivo: qué mejora mover estos archivos.")
    archivos = _versionados(ctx)
    mover, carpetas = _expandir(ctx, pares, archivos)
    cambios, pendientes, sospechas = _calcular(ctx, mover, carpetas, archivos)
    tocados = set(mover) | set(cambios)
    _ocupado(ctx, tocados)
    _dir(ctx).mkdir(parents=True, exist_ok=True)
    n = 1 + max((int(p.name[2:]) for p in _dir(ctx).glob("R-[0-9][0-9][0-9][0-9]")), default=0)
    plan = {"esquema": 1, "id": f"R-{n:04d}", "estado": "planeado", "motivo": motivo, "cuando": ahora(), "pares": [list(p) for p in pares],
            "mover": mover, "crea": _paquetes_nuevos(ctx, mover), "reescribe": sorted(cambios), "pendientes": pendientes, "mirar": sospechas[:50],
            "antes": {t: _sha(ctx.project / t) for t in sorted(tocados)}, "pruebas": _pruebas(ctx, pruebas) if not pendientes else pruebas}
    _guardar(ctx, plan)
    return plan


def texto_plan(plan: dict) -> str:
    l = [f"{plan['id']} · {plan['estado']} · {plan['motivo']}", f"MUEVE {len(plan['mover'])}"]
    l += [f"  {a} → {b}" for a, b in list(plan["mover"].items())[:40]] + (["  …"] if len(plan["mover"]) > 40 else [])
    l.append(f"REESCRIBE referencias en {len(plan['reescribe'])}: " + (", ".join(plan["reescribe"][:15]) or "-"))
    if plan.get("crea"):
        l.append("CREA vacíos: " + ", ".join(plan["crea"]))
    if plan["pendientes"]:
        l += [f"NO SE PUEDE APLICAR: {len(plan['pendientes'])} referencia(s) que Tako no sabe reescribir"] + [f"  {p}" for p in plan["pendientes"][:20]]
        l.append("Sacá esos archivos del mapa o resolvé la referencia como una tarea aparte.")
    else:
        l.append("PRUEBA antes y después: " + " ; ".join(plan["pruebas"]))
    if plan["mirar"]:
        l += ["MIRÁ (no se tocan)"] + [f"  {m}" for m in plan["mirar"][:15]]
    if plan["estado"] == "planeado" and not plan["pendientes"]:
        l.append(f"Lo aplica la persona: `tako reorganizar aplicar {plan['id']}`.")
    for r in plan.get("resultado") or []:
        l.append(f"  {r}")
    return "\n".join(l)


def _restaurar(ctx: Ctx, plan: dict) -> None:
    """Vuelve a poner los bytes guardados y saca lo que creó este lote. Nada más."""
    copia = _dir(ctx) / plan["id"] / "antes"
    destinos = {*plan["mover"].values(), *plan.get("crea", [])}
    for rel in destinos - set(plan["antes"]):
        (ctx.project / rel).unlink(missing_ok=True)
    for rel in plan["antes"]:
        destino = ctx.project / rel
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(copia / rel, destino)
        shutil.copymode(copia / rel, destino)
    _podar(ctx, destinos)


def _podar(ctx: Ctx, rutas) -> None:
    """Carpetas que quedaron vacías. rmdir no borra una que tenga algo."""
    for d in sorted({p for r in rutas for p in PurePosixPath(r).parents if str(p) != "."}, key=lambda p: -len(p.parts)):
        carpeta = ctx.project / d
        shutil.rmtree(carpeta / "__pycache__", ignore_errors=True)
        try:
            carpeta.rmdir()
        except OSError:
            pass


@contextmanager
def _turno(ctx: Ctx):
    with turno.exclusivo(ctx, "reorganizar") as mio:
        if not mio:
            raise TakoError("hay otra reorganización en curso en este repo.")
        yield


def aplicar(ctx: Ctx, id_: str) -> dict:
    with _turno(ctx):
        return _aplicar(ctx, id_)


def _aplicar(ctx: Ctx, id_: str) -> dict:
    plan = _cargar(ctx, id_)
    if plan["estado"] == "aplicando":
        _restaurar(ctx, plan)  # un corte lo dejó a medias
        plan["estado"] = "planeado"
        _guardar(ctx, plan)
    if plan["estado"] != "planeado":
        raise TakoError(f"{id_} está {plan['estado']}.")
    if plan["pendientes"]:
        raise TakoError(f"{id_} tiene referencias sin resolver: no se aplica.\n" + "\n".join(plan["pendientes"][:10]))
    archivos = _versionados(ctx)
    mover, carpetas = _expandir(ctx, [tuple(p) for p in plan["pares"]], archivos)
    cambios, pendientes, _ = _calcular(ctx, mover, carpetas, archivos)
    ahora_es = {t: _sha(ctx.project / t) for t in sorted(set(mover) | set(cambios))}
    if mover != plan["mover"] or ahora_es != plan["antes"] or pendientes:
        raise TakoError(f"el repo cambió desde que se hizo {id_}: volvé a planear.")
    _ocupado(ctx, set(ahora_es))

    linea_base = _correr_pruebas(ctx, plan["pruebas"])
    rotas = [p["comando"] for p in linea_base if p["codigo"] != 0]
    if rotas:
        raise TakoError(f"las pruebas ya fallaban antes de mover ({'; '.join(rotas)}): primero arreglalas.\n{linea_base[0]['cola'][-300:]}")
    aristas = _aristas(ctx, mover)
    if {t: _sha(ctx.project / t) for t in ahora_es} != ahora_es:
        raise TakoError("las pruebas modifican archivos del lote: no se puede garantizar la vuelta atrás.")

    copia = _dir(ctx) / id_ / "antes"
    shutil.rmtree(copia, ignore_errors=True)
    for rel in plan["antes"]:
        (copia / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ctx.project / rel, copia / rel)
    plan["estado"] = "aplicando"
    _guardar(ctx, plan)
    problemas: list[str] = []
    try:
        for rel, texto in cambios.items():
            (ctx.project / rel).write_bytes(texto.encode("utf-8"))
        # En dos pasos: así A→B y B→A en el mismo lote no se pisan.
        for i, a in enumerate(mover):
            os.replace(ctx.project / a, ctx.project / f"{a}.tako-{i}")
        for i, (a, b) in enumerate(mover.items()):
            (ctx.project / b).parent.mkdir(parents=True, exist_ok=True)
            os.replace(ctx.project / f"{a}.tako-{i}", ctx.project / b)
        for rel in plan["crea"]:
            (ctx.project / rel).touch(exist_ok=False)
        _podar(ctx, mover)
        plan["despues"] = {r: _sha(ctx.project / r) for r in sorted({*(mover.get(t, t) for t in plan["antes"]), *plan["crea"]})}
        if _aristas(ctx, {}) != aristas:
            problemas.append("cambiaron las dependencias entre archivos")
        for viejo, nuevo in zip(linea_base, _correr_pruebas(ctx, plan["pruebas"])):
            if nuevo["codigo"] != 0:
                problemas.append(f"`{nuevo['comando']}` falla: {nuevo['cola'][-400:]}")
            elif viejo["pasaron"] != nuevo["pasaron"]:
                problemas.append(f"`{nuevo['comando']}`: antes pasaban {viejo['pasaron']} pruebas y ahora {nuevo['pasaron']}")
    except BaseException as error:
        for i, a in enumerate(mover):
            (ctx.project / f"{a}.tako-{i}").unlink(missing_ok=True)
        _restaurar(ctx, plan)
        plan.update(estado="planeado", resultado=[f"se cortó y se restauró: {type(error).__name__}"])
        _guardar(ctx, plan)
        raise
    from takolib import mapa

    if problemas:
        _restaurar(ctx, plan)
        mapa.construir(ctx)
        plan.update(estado="revertido", resultado=problemas)
    else:
        plan.update(estado="aplicado", resultado=[f"{p['comando']}: {p['pasaron'] if p['pasaron'] is not None else 'sin conteo de'} pruebas, igual que antes"
                                                 for p in linea_base], aplicado=ahora())
    _guardar(ctx, plan)
    return plan


def deshacer(ctx: Ctx, id_: str) -> dict:
    with _turno(ctx):
        return _deshacer(ctx, id_)


def _deshacer(ctx: Ctx, id_: str) -> dict:
    plan = _cargar(ctx, id_)
    if plan["estado"] not in ("aplicado", "aplicando"):
        raise TakoError(f"{id_} está {plan['estado']}: no hay nada que deshacer.")
    if plan["estado"] == "aplicado":
        tocados = [r for r, sha in plan["despues"].items() if _sha(ctx.project / r) != sha]
        vueltos = [r for r in plan["mover"] if r not in plan["despues"] and (ctx.project / r).exists()]
        if tocados or vueltos:
            raise TakoError(f"cambiaron después de mover: {', '.join((tocados + vueltos)[:5])}. Deshacer pisaría ese trabajo: revertilo con Git.")
    _restaurar(ctx, plan)
    from takolib import mapa

    mapa.construir(ctx)
    plan.update(estado="deshecho", deshecho=ahora())
    _guardar(ctx, plan)
    return plan


def despachar(ctx: Ctx, args: Args):
    from takolib import humano, runtimes

    argv = ["reorganizar", *args.items]
    sub = args.items.pop(0) if args.items else "ver"
    if sub == "ver":
        id_ = args.items.pop(0) if args.items else None
        args.finish()
        if id_:
            plan = _cargar(ctx, id_)
            return texto_plan(plan), plan
        planes = [cargar_json(p) for p in sorted(_dir(ctx).glob("R-*/plan.json"))]
        return "\n".join(f"{p['id']} · {p['estado']} · mueve {len(p['mover'])} · {p['motivo']}" for p in planes) or "ninguna", planes
    if runtimes.rol_de_la_sesion():
        raise TakoError("reorganizar el repo no es de un oficio: lo plantea Control y lo aprueba la persona.")
    if sub == "plan":
        motivo, pruebas, pares = args.pop_val("--motivo") or "", args.pop_all("--prueba"), args.pop_all("--mover")
        archivo = args.pop_val("--archivo")
        args.finish()
        crudos = [tuple(x.strip() for x in p.split("=", 1)) for p in pares]
        if archivo:
            try:
                crudos += [(str(a), str(b)) for a, b in json.loads(Path(archivo).read_text(encoding="utf-8")).items()]
            except (OSError, ValueError, AttributeError):
                raise TakoError("--archivo: un JSON {\"origen\": \"destino\"}.") from None
        if not crudos or any(len(p) != 2 or not all(p) for p in crudos):
            raise TakoError("uso: `tako reorganizar plan --mover origen=destino [--mover …] --motivo \"…\" [--prueba \"…\"]`.")
        plan = planear(ctx, crudos, motivo, pruebas)
        return texto_plan(plan), plan
    if sub in ("aplicar", "deshacer"):
        id_ = args.items.pop(0) if args.items else ""
        args.finish()
        _cargar(ctx, id_)
        humano.exigir_humano(ctx, "reorganizar", argv)
        plan = (aplicar if sub == "aplicar" else deshacer)(ctx, id_)
        if plan["estado"] == "revertido":
            raise TakoError(f"{id_}: mover rompía algo y se restauró todo.\n" + "\n".join(plan["resultado"]))
        cierre = "Los cambios quedaron sin commitear: revisalos y commitealos aparte de cualquier cambio de negocio." if sub == "aplicar" else ""
        return (texto_plan(plan) + "\n" + cierre).strip(), plan
    raise TakoError("uso: `tako reorganizar plan|ver|aplicar|deshacer`.")
