"""IO atómico, reloj UTC y paths comparables entre Windows y POSIX."""

from __future__ import annotations

import json
import os
import re
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

_DRIVE = re.compile(r"^[A-Za-z]:/")


def ahora() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def parse_iso(texto: str) -> datetime:
    return datetime.fromisoformat(texto.replace("Z", "+00:00"))


def forzar_utf8() -> None:
    import sys

    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigurar = getattr(stream, "reconfigure", None)
        if reconfigurar is None:
            continue
        try:
            reconfigurar(encoding="utf-8")
        except Exception:
            pass


def _reemplazar(tmp: str, destino: Path, intentos: int = 80) -> None:
    """os.replace con reintentos: en Windows falla con PermissionError si un lector tiene el destino abierto."""
    for n in range(intentos):
        try:
            os.replace(tmp, destino)
            return
        except PermissionError:
            if n == intentos - 1:
                raise
            time.sleep(min(0.01 * (n + 1), 0.1))


def guardar_texto(path: Path, texto: str) -> None:
    """Escritura atómica: tmp en el mismo directorio + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(
        prefix=path.name + ".",
        suffix=".tmp",
        dir=str(path.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(texto)
            fh.flush()
            os.fsync(fh.fileno())
        _reemplazar(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def sqlite_lectura(path: Path, espera_s: float, **kw):
    """Conexión de solo lectura que sirve también después de un corte (N9-03). Si un proceso murió a mitad de una escritura queda un
    diario, y SQLite tiene que deshacerla antes de leer: en modo `ro` no puede y falla para siempre. Se abre una vez con permiso de
    escritura para que la deshaga; no cambia nada más."""
    import sqlite3

    path = Path(path).resolve()
    for recuperada in (False, True):
        conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=espera_s, **kw)
        try:
            conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
            return conn
        except sqlite3.OperationalError as e:
            conn.close()
            if recuperada or "readonly" not in str(e):
                raise
        except BaseException:
            conn.close()
            raise
        conn = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=espera_s)
        try:
            conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
        finally:
            conn.close()


def guardar_json(path: Path, obj: object) -> None:
    guardar_texto(path, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def cargar_json(path: Path, intentos: int = 80) -> object:
    """N9-19: en Windows, abrir un archivo justo mientras otro proceso lo reemplaza da PermissionError. Las escrituras
    ya reintentaban (`_reemplazar`); la lectura no, y uno de seis `tako init` simultáneos se cayó leyendo config.json."""
    for n in range(intentos):
        try:
            with path.open(encoding="utf-8") as fh:
                return json.load(fh)
        except PermissionError:
            if n == intentos - 1 or not path.exists():
                raise
            time.sleep(min(0.01 * (n + 1), 0.1))


def cargar_texto(path: Path, intentos: int = 80) -> str:
    """N9-63: lo mismo que `cargar_json` para un texto. Un `tako init` de seis simultáneos se cayó leyendo
    delivery/.gitignore mientras otro lo reemplazaba (intermitente desde rc.16)."""
    for n in range(intentos):
        try:
            return path.read_text(encoding="utf-8")
        except PermissionError:
            if n == intentos - 1 or not path.exists():
                raise
            time.sleep(min(0.01 * (n + 1), 0.1))
    raise AssertionError("inalcanzable")


def append_jsonl(path: Path, obj: object) -> None:
    previo = ""
    if path.is_file():
        previo = path.read_text(encoding="utf-8")
        if previo and not previo.endswith("\n"):
            previo += "\n"
    linea = json.dumps(obj, ensure_ascii=False) + "\n"
    guardar_texto(path, previo + linea)


def normalizar(project: Path, raw: str) -> str:
    """Barras a `/`, sin `.` ni `..`. Adentro del proyecto queda relativa; afuera queda absoluta (AUD-12: sin la barra
    inicial, `/tmp/x` parecía `tmp/x` del proyecto) o, si era relativa, con sus `..` adelante."""
    texto = str(raw).strip().strip('"').strip("'").replace("\\", "/")
    es_abs = texto.startswith("/") or bool(_DRIVE.match(texto))
    if es_abs:
        try:
            candidato = Path(str(raw).strip().strip('"').strip("'"))
            rel = candidato.resolve().relative_to(project.resolve())
            texto = rel.as_posix()
            es_abs = False
        except Exception:
            # Sigue absoluto (con `/`). No matchea `delivery/...` y queda afuera.
            pass
    partes: list[str] = []
    for parte in texto.split("/"):
        if parte in ("", "."):
            continue
        if parte == "..":
            if partes and partes[-1] != ".." and not _DRIVE.match(partes[-1] + "/"):
                partes.pop()
            elif not es_abs:
                partes.append("..")
            continue
        partes.append(parte)
    raiz = "/" if es_abs and texto.startswith("/") else ""
    return raiz + "/".join(partes)


def clave(project: Path, raw: str, insensitive: bool | None = None) -> str:
    """Clave de comparación. En Windows no distingue mayúsculas."""
    normal = normalizar(project, raw)
    if insensitive is None:
        insensitive = os.name == "nt"
    if insensitive:
        return normal.casefold()
    return normal


def misma_clave(
    project: Path,
    a: str,
    b: str,
    insensitive: bool | None = None,
) -> bool:
    return clave(project, a, insensitive) == clave(project, b, insensitive)


def cubre(project: Path, lock_path: str, path: str) -> bool:
    """Un lock sobre `src/dinero` (o `src/dinero/`) cubre todo lo que cuelga de esa carpeta."""
    a = clave(project, lock_path)
    b = clave(project, path)
    return a == b or (a != "" and b.startswith(a + "/"))


# T8 (rc.12): el lock de dependencias va con su manifiesto. Quien puede escribir el manifiesto puede escribir su lock.
LOCK_DE = {
    "package-lock.json": "package.json", "npm-shrinkwrap.json": "package.json", "yarn.lock": "package.json",
    "pnpm-lock.yaml": "package.json", "bun.lock": "package.json", "bun.lockb": "package.json",
    "poetry.lock": "pyproject.toml", "uv.lock": "pyproject.toml", "pdm.lock": "pyproject.toml",
    "Pipfile.lock": "Pipfile", "Cargo.lock": "Cargo.toml", "Gemfile.lock": "Gemfile",
    "composer.lock": "composer.json", "go.sum": "go.mod",
}
# Carpetas que genera un gestor de paquetes o una herramienta: no son piezas de la T. `.playwright-cli` la deja el
# especialista que Tako recomienda (corrida ciega 5), y el Constructor tiene que poder borrarla.
DIRS_DEPENDENCIAS = frozenset({"node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", "vendor/bundle", ".playwright-cli"})


def permitido_por(project: Path, files_write: list[str], path: str) -> bool:
    """`path` cae dentro de files_write, o es el lock de un manifiesto que está en files_write."""
    if any(cubre(project, fw, path) for fw in files_write if fw):
        return True
    normal = normalizar(project, path)
    nombre = normal.rsplit("/", 1)[-1]
    if nombre in LOCK_DE:
        manifiesto = (normal.rsplit("/", 1)[0] + "/" if "/" in normal else "") + LOCK_DE[nombre]
        return any(cubre(project, fw, manifiesto) for fw in files_write if fw)
    return False


def se_pisan(project: Path, a: str, b: str) -> bool:
    return cubre(project, a, b) or cubre(project, b, a)


def rel_desde(project: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(project.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def partir_comas(texto: str | None) -> list[str]:
    if not texto:
        return []
    return [parte.strip() for parte in str(texto).split(",") if parte.strip()]


def partir_pipe(texto: str | None) -> list[str]:
    if not texto or not str(texto).strip():
        return []
    return [parte.strip() for parte in str(texto).split("|") if parte.strip()]


def lineas_bitacora(bitacora: dict) -> int:
    total = len(bitacora.get("paso") or []) + len(bitacora.get("quedo") or [])
    siguiente = bitacora.get("siguiente") or ""
    if str(siguiente).strip():
        total += len(partir_pipe(str(siguiente)))
    return total


def slug(texto: str, tope: int = 40) -> str:
    import unicodedata

    normal = unicodedata.normalize("NFKD", texto)
    sin_marcas = "".join(c for c in normal if not unicodedata.combining(c))
    limpio = re.sub(r"[^a-z0-9]+", "-", sin_marcas.casefold()).strip("-")
    recorte = limpio[:tope].strip("-")
    return recorte or "regla"


def objetivo_de(exp: dict) -> str:
    """El objetivo que se muestra afuera: `objetivo` o, si está vacío, `objetivo_unico`."""
    return str(exp.get("objetivo") or exp.get("objetivo_unico") or "").strip()


def asegurar_bucket(mapa: dict, area: str) -> dict:
    from takolib.modelo import bucket_tokens

    actual = mapa.get(area)
    if not isinstance(actual, dict):
        actual = bucket_tokens()
        mapa[area] = actual
    actual.setdefault("in", 0)
    actual.setdefault("out", 0)
    actual.setdefault("total", 0)
    actual.setdefault("desconocidos", 0)
    return actual


def vigentes(items: object) -> list[dict]:
    """REQ, AC, SUP o DEC que no se retiraron (`tako retirar`, N9-49). Lo retirado queda en el expediente, con motivo."""
    return [i for i in (items if isinstance(items, list) else []) if isinstance(i, dict) and not i.get("retirado")]
