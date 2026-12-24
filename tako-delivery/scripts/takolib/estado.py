"""Motor de estado transaccional (0.4, STATE-01): base SQLite en delivery/.tako/state.db.

La base es la verdad de expedientes, tablero y sesión. Los JSON de siempre (delivery/expedientes/*.json,
tablero.json, sesion.json) son proyecciones con el mismo formato de 0.3.2 más un campo aditivo `revision`:
los hooks, la statusline y el modo sin Jira siguen leyéndolos.

Un comando que muta corre dentro de `with transaccion(ctx, comando)`: BEGIN IMMEDIATE cubre todo el
leer-modificar-escribir, así dos procesos nunca pisan el mismo documento. Antes del COMMIT se proyecta a los JSON.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import sqlite3
import time
from pathlib import Path

from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.util import ahora, guardar_texto, sqlite_lectura

SCHEMA_VERSION = "2"  # formato de delivery/: 0.3.2 era JSON sin versión; 0.4 es la 2
BUSY_CLI_MS = 30000
BUSY_HOOK_MS = 2000
GENESIS = "0" * 64
MSG_MIGRAR = "este delivery/ es de 0.3.2: corré `tako migrar` (dry-run) y `tako migrar --aplicar`."

# Solo estos comandos leen sin tomar el lock de escritura. Todo lo demás corre en transacción.
COMANDOS_LECTURA = frozenset({"get", "tablero", "doctor", "mapa", "externos", "migrar", "auditoria", "evidencia",
                              "init", "arranque", "capacidades", "dashboard", "despachar", "aprender", "reorganizar", "economia", "lab"})  # migrar e init abren sus propias transacciones

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS schema_meta (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
){strict};
CREATE TABLE IF NOT EXISTS documento (
    clave TEXT PRIMARY KEY,
    revision INTEGER NOT NULL,
    json TEXT NOT NULL,
    actualizado TEXT NOT NULL
){strict};
CREATE TABLE IF NOT EXISTS evento (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    comando TEXT NOT NULL,
    clave TEXT NOT NULL,
    revision INTEGER NOT NULL,
    doc_hash TEXT NOT NULL,
    hash_prev TEXT NOT NULL,
    hash TEXT NOT NULL
){strict};
CREATE TABLE IF NOT EXISTS contador (
    nombre TEXT PRIMARY KEY,
    valor INTEGER NOT NULL
){strict};
CREATE TRIGGER IF NOT EXISTS evento_sin_update BEFORE UPDATE ON evento
BEGIN SELECT RAISE(ABORT, 'evento es append-only'); END;
CREATE TRIGGER IF NOT EXISTS evento_sin_delete BEFORE DELETE ON evento
BEGIN SELECT RAISE(ABORT, 'evento es append-only'); END;
"""


# --- política de versión ---------------------------------------------------------------------------------------


def politica_journal(version: tuple[int, int, int] | None = None) -> str:
    """WAL solo en versiones con el bug WAL-reset corregido (3.51.3+, 3.50.7+, 3.44.6+); si no, DELETE."""
    v = tuple(version if version is not None else sqlite3.sqlite_version_info)[:3]
    if v >= (3, 51, 3):
        return "WAL"
    if v[:2] == (3, 50) and v[2] >= 7:
        return "WAL"
    if v[:2] == (3, 44) and v[2] >= 6:
        return "WAL"
    return "DELETE"


def _strict(version: tuple[int, int, int] | None = None) -> bool:
    return tuple(version if version is not None else sqlite3.sqlite_version_info)[:3] >= (3, 37, 0)


# --- rutas y detección de formato --------------------------------------------------------------------------------


def db_path(ctx: Ctx) -> Path:
    return ctx.home / ".tako" / "state.db"


def existe(ctx: Ctx) -> bool:
    return db_path(ctx).is_file()


def meta_migracion(ctx: Ctx) -> dict:
    """schema_meta de state.db; {} si no hay base o todavía no tiene esquema. Una base que está y no se puede leer es un error:
    tomarla por «no tiene esquema» hacía pasar el repo por uno de 0.3.2 (N9-03)."""
    if not existe(ctx):
        return {}
    try:
        conn = sqlite_lectura(db_path(ctx), ctx.busy_ms / 1000, isolation_level=None)
        try:
            return dict(conn.execute("SELECT clave, valor FROM schema_meta").fetchall())
        finally:
            conn.close()
    except sqlite3.Error as e:
        if "no such table" in str(e):
            return {}
        raise TakoError(f"no se pudo leer {ctx.home.name}/.tako/state.db ({e}): no se tocó nada. Si está ocupada, reintentá; si sigue, "
                        "`tako doctor`.") from e


def _hay_json_032(ctx: Ctx) -> bool:
    h = ctx.home
    if (h / "tablero.json").is_file() or (h / "sesion.json").is_file():
        return True
    carpeta = h / "expedientes"
    return carpeta.is_dir() and any(carpeta.glob("*.json"))


def necesita_migracion(ctx: Ctx) -> bool:
    """True si hay un delivery/ de 0.3.2 (estado en JSON) sin migrar, o una migración empezada que no terminó.

    Un delivery/ de 0.3.2 siempre tiene tablero.json (lo crea `tako init`) o expedientes/*.json. Un config.json
    solo (p. ej. de `tako jira setup` antes de `tako init`) no cuenta. Una state.db con `migracion_estado=en_curso`
    (corte a mitad de `tako migrar --aplicar`) o sin esquema tampoco es usable: se termina con `tako migrar --aplicar`.
    """
    if existe(ctx):
        meta = meta_migracion(ctx)
        if meta.get("migracion_estado") == "en_curso":
            return True
        return "schema_version" not in meta and _hay_json_032(ctx)
    return _hay_json_032(ctx)


def ruta_proyeccion(ctx: Ctx, clave: str) -> Path:
    if clave == "tablero":
        return ctx.home / "tablero.json"
    if clave == "sesion":
        return ctx.home / "sesion.json"
    if clave == "alta":
        return ctx.home / ".tako" / "alta.json"
    if clave.startswith("expediente/"):
        return ctx.home / "expedientes" / f"{clave.split('/', 1)[1]}.json"
    raise TakoError(f"clave de documento desconocida: {clave}")


def clave_expediente(id_: str) -> str:
    return f"expediente/{id_}"


def texto_documento(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def texto_proyeccion(obj: dict, revision: int) -> str:
    return json.dumps({**obj, "revision": revision}, ensure_ascii=False, indent=2) + "\n"


_REV = re.compile(rb'"revision":\s*(\d+)\s*\}\s*$')


def revision_proyeccion(path: Path) -> int | None:
    """Revisión escrita en la proyección (cola del archivo), o None si falta o no se puede leer."""
    try:
        with path.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            tam = fh.tell()
            fh.seek(max(0, tam - 96))
            m = _REV.search(fh.read())
    except OSError:
        return None
    return int(m.group(1)) if m else None


# --- conexión ------------------------------------------------------------------------------------------------------


def _hash(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _hash_evento(prev: str, ts: str, comando: str, clave: str, revision: int, doc_hash: str) -> str:
    return _hash("\n".join([prev, ts, comando, clave, str(revision), doc_hash]))


def _ocupado(e: sqlite3.Error) -> bool:
    return isinstance(e, sqlite3.OperationalError) and ("locked" in str(e) or "busy" in str(e))


def _error(e: sqlite3.Error, busy_ms: int) -> TakoError:
    if _ocupado(e):
        return TakoError(f"el estado está ocupado por otro comando de tako (más de {busy_ms // 1000} s): reintentá.")
    return TakoError(f"el estado (delivery/.tako/state.db) falló: {e}. Corré `tako doctor`.")


def _conectar(path: Path, busy_ms: int, solo_lectura: bool = False) -> sqlite3.Connection:
    if solo_lectura:
        conn = sqlite_lectura(path, busy_ms / 1000, isolation_level=None)
    else:
        conn = sqlite3.connect(str(path), timeout=busy_ms / 1000, isolation_level=None)
    conn.execute(f"PRAGMA busy_timeout={int(busy_ms)}")
    conn.execute("PRAGMA synchronous=FULL")
    return conn


def _inicializar(conn: sqlite3.Connection, busy_ms: int, extra: dict | None = None) -> None:
    """Crea el esquema si falta y deja journal_mode según la política. Tolera la carrera de dos creadores."""
    limite = time.monotonic() + busy_ms / 1000
    while True:
        try:
            quiere = politica_journal()
            actual = str(conn.execute("PRAGMA journal_mode").fetchone()[0]).upper()
            if actual != quiere:
                conn.execute(f"PRAGMA journal_mode={quiere}")
            try:  # camino rápido: la base ya está lista, sin tomar el lock de escritura
                if conn.execute("SELECT 1 FROM schema_meta WHERE clave='schema_version'").fetchone():
                    return
            except sqlite3.OperationalError as e:
                if _ocupado(e):
                    raise
            conn.execute("BEGIN IMMEDIATE")
            try:
                for sentencia in _sentencias(_ESQUEMA.format(strict=" STRICT" if _strict() else "")):
                    conn.execute(sentencia)
                ya = conn.execute("SELECT 1 FROM schema_meta WHERE clave='schema_version'").fetchone()
                if not ya:
                    for k, v in (
                        ("schema_version", SCHEMA_VERSION),
                        ("sqlite_version", sqlite3.sqlite_version),
                        ("journal_mode", quiere),
                        ("creado", ahora()),
                        *(extra or {}).items(),
                    ):
                        conn.execute("INSERT INTO schema_meta(clave, valor) VALUES (?, ?)", (k, v))
                conn.execute("COMMIT")
            except BaseException:
                with contextlib.suppress(sqlite3.Error):
                    conn.execute("ROLLBACK")
                raise
            return
        except sqlite3.OperationalError as e:
            if _ocupado(e) and time.monotonic() < limite:
                time.sleep(0.05)
                continue
            raise


def _sentencias(script: str) -> list[str]:
    """Parte el esquema en sentencias; los triggers llevan `;` interno hasta su END."""
    salida: list[str] = []
    actual: list[str] = []
    en_trigger = False
    for linea in script.strip().splitlines():
        actual.append(linea)
        if linea.startswith("CREATE TRIGGER"):
            en_trigger = True
        if en_trigger:
            if linea.rstrip().endswith("END;"):
                salida.append("\n".join(actual).rstrip().rstrip(";"))
                actual, en_trigger = [], False
        elif linea.rstrip().endswith(";"):
            salida.append("\n".join(actual).rstrip().rstrip(";"))
            actual = []
    return salida


def abrir(ctx: Ctx, crear: bool = True) -> sqlite3.Connection:
    """Conexión de escritura. Crea delivery/.tako/state.db en un delivery/ vacío; rechaza uno de 0.3.2."""
    if necesita_migracion(ctx):
        raise TakoError(MSG_MIGRAR)
    path = db_path(ctx)
    if not path.is_file():
        if not crear:
            raise TakoError("no hay delivery/.tako/state.db: corré `tako init`.")
        path.parent.mkdir(parents=True, exist_ok=True)
    visto = str(meta_migracion(ctx).get("schema_version") or "")
    if visto.isdigit() and int(visto) > int(SCHEMA_VERSION):
        raise TakoError(f"esta base la escribió una versión de Tako más nueva (formato {visto}, este plugin entiende "
                        f"{SCHEMA_VERSION}): actualizá el plugin. No se tocó nada.")
    try:
        conn = _conectar(path, ctx.busy_ms)
        _inicializar(conn, ctx.busy_ms)
    except sqlite3.Error as e:
        raise _error(e, ctx.busy_ms)
    return conn


def abrir_lectura(ctx: Ctx, busy_ms: int = BUSY_HOOK_MS) -> sqlite3.Connection | None:
    """Conexión de solo lectura (doctor, verificación). None si no hay base."""
    if not existe(ctx):
        return None
    try:
        return _conectar(db_path(ctx), busy_ms, solo_lectura=True)
    except sqlite3.Error as e:
        raise _error(e, busy_ms)


# --- transacción ---------------------------------------------------------------------------------------------------


class Tx:
    """Una transacción de escritura abierta. Sus métodos son la única vía a la base."""

    def __init__(self, ctx: Ctx, conn: sqlite3.Connection, comando: str) -> None:
        self.ctx = ctx
        self.conn = conn
        self.comando = comando
        self.buffer: dict[str, str] = {}  # clave → texto pendiente: se vuelca una sola vez, al final del comando
        self.sucios: dict[str, int] = {}  # clave → revisión nueva, pendiente de proyectar
        self.regeneradas: list[str] = []  # proyecciones atrasadas que se rehicieron al empezar

    # lectura
    def existe(self, clave: str) -> bool:
        if clave in self.buffer:
            return True
        return self.conn.execute("SELECT 1 FROM documento WHERE clave=?", (clave,)).fetchone() is not None

    def leer(self, clave: str) -> dict | None:
        if clave in self.buffer:
            return json.loads(self.buffer[clave])
        fila = self.conn.execute("SELECT json FROM documento WHERE clave=?", (clave,)).fetchone()
        return json.loads(fila[0]) if fila else None

    def revision(self, clave: str) -> int:
        fila = self.conn.execute("SELECT revision FROM documento WHERE clave=?", (clave,)).fetchone()
        return int(fila[0]) if fila else 0

    def claves(self, prefijo: str = "") -> list[str]:
        filas = self.conn.execute(
            "SELECT clave FROM documento WHERE clave >= ? AND clave < ? ORDER BY clave",
            (prefijo, prefijo + "\U0010ffff"),
        ).fetchall()
        return sorted({f[0] for f in filas} | {c for c in self.buffer if c.startswith(prefijo)})

    def contador(self, nombre: str) -> int:
        fila = self.conn.execute("SELECT valor FROM contador WHERE nombre=?", (nombre,)).fetchone()
        return int(fila[0]) if fila else 0

    def subir_contador(self, nombre: str, valor: int) -> None:
        self.conn.execute(
            "INSERT INTO contador(nombre, valor) VALUES (?, ?) "
            "ON CONFLICT(nombre) DO UPDATE SET valor=excluded.valor WHERE excluded.valor > contador.valor",
            (nombre, valor),
        )

    # escritura
    def escribir(self, clave: str, obj: dict) -> None:
        """Deja el documento pendiente. Al final del comando se vuelca con revision+1 y UN evento, y solo si
        el texto final difiere del guardado (un documento que vuelve a su estado inicial no genera revisión)."""
        self.buffer[clave] = texto_documento(obj)

    def volcar(self) -> None:
        for clave, texto in sorted(self.buffer.items()):
            self._volcar(clave, texto)
        self.buffer.clear()

    def _volcar(self, clave: str, texto: str) -> bool:
        fila = self.conn.execute("SELECT revision, json FROM documento WHERE clave=?", (clave,)).fetchone()
        if fila and fila[1] == texto:
            return False
        rev = (int(fila[0]) if fila else 0) + 1
        ts = ahora()
        self.conn.execute(
            "INSERT INTO documento(clave, revision, json, actualizado) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(clave) DO UPDATE SET revision=excluded.revision, json=excluded.json, "
            "actualizado=excluded.actualizado",
            (clave, rev, texto, ts),
        )
        prev_fila = self.conn.execute("SELECT hash FROM evento ORDER BY seq DESC LIMIT 1").fetchone()
        prev = prev_fila[0] if prev_fila else GENESIS
        doc_hash = _hash(texto)
        self.conn.execute(
            "INSERT INTO evento(ts, comando, clave, revision, doc_hash, hash_prev, hash) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (ts, self.comando, clave, rev, doc_hash, prev, _hash_evento(prev, ts, self.comando, clave, rev, doc_hash)),
        )
        self.sucios[clave] = rev
        return True

    # proyección
    def _proyectar(self, clave: str) -> None:
        fila = self.conn.execute("SELECT revision, json FROM documento WHERE clave=?", (clave,)).fetchone()
        if fila:
            guardar_texto(ruta_proyeccion(self.ctx, clave), texto_proyeccion(json.loads(fila[1]), int(fila[0])))

    def _apartar_ajena(self, clave: str) -> None:
        """DP-15: un JSON sin `revision` lo escribió otro cliente (0.3.2) o una persona. La base manda, pero antes de
        pisarlo se guarda en .tako/ajenos/ para que nadie pierda trabajo en silencio. `tako doctor` lo avisa."""
        path = ruta_proyeccion(self.ctx, clave)
        try:
            datos = path.read_bytes()
        except OSError:
            return
        destino = self.ctx.home / ".tako" / "ajenos" / f"{clave.replace('/', '-')}-{hashlib.sha256(datos).hexdigest()[:12]}.json"
        destino.parent.mkdir(parents=True, exist_ok=True)
        if not destino.exists():
            destino.write_bytes(datos)

    def regenerar_atrasadas(self) -> None:
        """Rehace toda proyección cuya revisión no coincide con la de la base (corte entre proyectar y commit)."""
        for clave, rev in self.conn.execute("SELECT clave, revision FROM documento").fetchall():
            visto = revision_proyeccion(ruta_proyeccion(self.ctx, clave))
            if visto != rev:
                if visto is None:
                    self._apartar_ajena(clave)
                self._proyectar(clave)
                self.regeneradas.append(clave)

    def proyectar(self) -> None:
        self.volcar()
        for clave in self.sucios:
            self._proyectar(clave)


@contextlib.contextmanager
def transaccion(ctx: Ctx, comando: str):
    """BEGIN IMMEDIATE alrededor de todo el comando. Reentrante: dentro de una transacción devuelve la misma."""
    if ctx.tx is not None:
        yield ctx.tx
        return
    ctx.home.mkdir(parents=True, exist_ok=True)
    conn = abrir(ctx)
    tx = Tx(ctx, conn, comando)
    try:
        try:
            conn.execute("BEGIN IMMEDIATE")
        except sqlite3.Error as e:
            raise _error(e, ctx.busy_ms)
        ctx.tx = tx
        try:
            tx.regenerar_atrasadas()
            try:
                yield tx
            except TakoError:
                # Error de dominio: 0.3.2 conserva lo ya guardado antes de rechazar (p. ej. `archivista_salteado`).
                tx.proyectar()
                conn.execute("COMMIT")
                raise
            tx.proyectar()
            conn.execute("COMMIT")
        except sqlite3.Error as e:
            with contextlib.suppress(sqlite3.Error):
                conn.execute("ROLLBACK")
            raise _error(e, ctx.busy_ms)
        except BaseException:
            with contextlib.suppress(sqlite3.Error):
                conn.execute("ROLLBACK")
            raise
    finally:
        ctx.tx = None
        conn.close()


# --- verificación (doctor y tests) ---------------------------------------------------------------------------------


def verificar_cadena(conn: sqlite3.Connection) -> tuple[bool, int, str]:
    """(ok, eventos, motivo). Recalcula la cadena de hash y cruza cada documento con su último evento."""
    prev = GENESIS
    n = 0
    ultimo: dict[str, tuple[int, str]] = {}
    for seq, ts, comando, clave, rev, doc_hash, hash_prev, hash_ in conn.execute(
        "SELECT seq, ts, comando, clave, revision, doc_hash, hash_prev, hash FROM evento ORDER BY seq"
    ):
        n += 1
        if hash_prev != prev:
            return False, n, f"evento {seq}: hash_prev no encadena con el anterior"
        if _hash_evento(hash_prev, ts, comando, clave, rev, doc_hash) != hash_:
            return False, n, f"evento {seq}: el hash no corresponde a su contenido"
        prev = hash_
        ultimo[clave] = (rev, doc_hash)
    for clave, rev, texto in conn.execute("SELECT clave, revision, json FROM documento"):
        if ultimo.get(clave) != (rev, _hash(texto)):
            return False, n, f"documento {clave}: no coincide con su último evento (modificado fuera de tako)"
    return True, n, ""


def diagnostico(ctx: Ctx) -> dict:
    """Estado de la base para `tako doctor`. Solo lee."""
    datos: dict = {"existe": existe(ctx), "problemas": [], "avisos": []}
    if not datos["existe"]:
        return datos
    conn = abrir_lectura(ctx)
    try:
        meta = dict(conn.execute("SELECT clave, valor FROM schema_meta").fetchall())
        datos["sqlite"] = sqlite3.sqlite_version
        datos["journal_mode"] = str(conn.execute("PRAGMA journal_mode").fetchone()[0]).upper()
        datos["journal_esperado"] = politica_journal()
        datos["schema_version"] = meta.get("schema_version")
        integ = [f[0] for f in conn.execute("PRAGMA integrity_check").fetchall()]
        datos["integridad"] = "ok" if integ == ["ok"] else "; ".join(integ[:3])
        if integ != ["ok"]:
            datos["problemas"].append(f"state.db: integrity_check falló ({datos['integridad']})")
        if datos["journal_mode"] != datos["journal_esperado"]:
            datos["avisos"].append(
                f"journal_mode {datos['journal_mode']} y la política para SQLite {sqlite3.sqlite_version} es "
                f"{datos['journal_esperado']}"
            )
        ok, n, motivo = verificar_cadena(conn)
        datos["eventos"] = n
        if not ok:
            datos["problemas"].append(f"state.db: cadena de eventos rota ({motivo})")
        docs = conn.execute("SELECT clave, revision FROM documento ORDER BY clave").fetchall()
        datos["documentos"] = len(docs)
        for clave, rev in docs:
            r = revision_proyeccion(ruta_proyeccion(ctx, clave))
            if r != rev:
                datos["problemas"].append(
                    f"proyección de {clave} atrasada o ausente (revisión {r if r is not None else '-'} vs {rev}): "
                    "el próximo comando que muta la regenera"
                )
        ajenos = sorted((ctx.home / ".tako" / "ajenos").glob("*.json"))
        if ajenos:
            datos["avisos"].append(
                f"{len(ajenos)} archivo(s) en {ctx.home.name}/.tako/ajenos/: los escribió otro cliente de Tako (¿0.3.2 en otra "
                "máquina?) o una mano. La base no los tomó: revisá si traen trabajo que falte y borralos"
            )
        claves = {c for c, _ in docs}
        carpeta = ctx.home / "expedientes"
        if carpeta.is_dir():
            for p in sorted(carpeta.glob("*.json")):
                if clave_expediente(p.stem) not in claves:
                    datos["problemas"].append(f"expedientes/{p.name} no está en state.db (¿editado a mano?)")
    except sqlite3.Error as e:
        datos["problemas"].append(f"state.db: no se pudo leer ({e})")
    finally:
        conn.close()
    return datos


_SINCRONIZADAS = re.compile(r"onedrive|dropbox|google ?drive|icloud|\bbox( sync)?\b|megasync|syncthing|nextcloud", re.I)


def carpeta_sincronizada(ctx: Ctx) -> str | None:
    """Nombre del servicio si delivery/ vive en una carpeta de OneDrive, Dropbox, etc.; None si no."""
    ruta = str(ctx.home.resolve())
    for var in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
        base = os.environ.get(var)
        if base and ruta.lower().startswith(str(Path(base)).lower()):
            return "OneDrive"
    for parte in Path(ruta).parts:
        m = _SINCRONIZADAS.search(parte)
        if m:
            return m.group(0)
    return None
