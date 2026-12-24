"""Ledger durable de tokens en delivery/.tako/contabilidad.db, aparte de state.db para no competir por su lock.

Qué se guarda: una observación por consumo informado por la fuente (un mensaje de Claude Code, una respuesta de Codex),
con su atribución y cinco contadores. Nunca prompts, respuestas, código, rutas ni secretos; tampoco importes.

Reglas de cálculo:
- total = input_no_cacheado + output + cache_lectura + cache_creacion. `reasoning` ya está dentro de `output`.
- NULL es «la fuente no lo informó», distinto de 0. Si falta alguna categoría y la fuente dio un total, vale ese total.
- Un `agregado` (hook del Agent, acumulado de Codex) no se suma si su serie ya tiene `solicitud` con el detalle.
- Los acumulados de la fuente van a `contraste`: sirven para conciliar y nunca se suman.

Las tablas son append-only. Corregir agrega un registro que reemplaza a otro; la vista `vigente` muestra lo que cuenta.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import sqlite3
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Iterator

from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.estado import politica_journal
from takolib.redaccion import contiene_secreto
from takolib.util import ahora, guardar_texto, parse_iso, sqlite_lectura

ESQUEMA_VERSION = "1"
ACTIVIDADES = ("coordinacion", "ejecucion", "testing", "recuperacion", "aprendizaje", "otro")
FUENTES = ("medido", "declarado", "estimado", "legado", "desconocido")
RESULTADOS = ("exito", "fracaso", "bloqueo", "interrumpido")
ALCANCES = ("solicitud", "agregado")
SUMABLES = ("input_no_cacheado", "output", "cache_lectura", "cache_creacion")
CATEGORIAS = (*SUMABLES, "reasoning")
CONTADORES = (*CATEGORIAS, "total_fuente")
TEXTOS = (
    "expediente", "tarea", "actividad", "sesion", "ejecucion", "padre", "perfil", "perfil_version", "rol", "skill",
    "runtime", "proveedor", "modelo_solicitado", "modelo_efectivo", "resultado", "procedencia", "serie",
)
_CAMPOS = ("evento_id", "ts", *TEXTOS, "intento", "fuente", "alcance", *CONTADORES)
_COLUMNAS = ("evento_id", "proyecto", "instalacion", "registrado", *_CAMPOS[1:], "reemplaza", "motivo")
TOPE = 10**12  # un contador mayor no es un consumo posible; además mantiene exactas las sumas en JavaScript

_ESQUEMA = (
    "CREATE TABLE IF NOT EXISTS meta (clave TEXT PRIMARY KEY, valor TEXT NOT NULL){strict}",
    """CREATE TABLE IF NOT EXISTS observacion (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    evento_id TEXT NOT NULL UNIQUE,
    proyecto TEXT NOT NULL, instalacion TEXT NOT NULL, registrado TEXT NOT NULL, ts TEXT NOT NULL,
    """ + ", ".join(f"{t} TEXT" for t in TEXTOS) + """,
    intento INTEGER,
    fuente TEXT NOT NULL CHECK (fuente IN ('medido','declarado','estimado','legado','desconocido')),
    alcance TEXT NOT NULL CHECK (alcance IN ('solicitud','agregado')),
    """ + ", ".join(f"{k} INTEGER CHECK ({k} >= 0)" for k in CONTADORES) + """,
    reemplaza TEXT UNIQUE REFERENCES observacion(evento_id),
    motivo TEXT
){strict}""",
    "CREATE INDEX IF NOT EXISTS observacion_ts ON observacion(ts)",
    "CREATE INDEX IF NOT EXISTS observacion_serie ON observacion(serie, alcance)",
    "CREATE INDEX IF NOT EXISTS observacion_sesion ON observacion(sesion)",
    """CREATE TABLE IF NOT EXISTS resultado_ejecucion (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, ejecucion TEXT NOT NULL, ts TEXT NOT NULL,
    resultado TEXT NOT NULL CHECK (resultado IN ('exito','fracaso','bloqueo','interrumpido'))
){strict}""",
    "CREATE INDEX IF NOT EXISTS resultado_por_ejecucion ON resultado_ejecucion(ejecucion, seq)",
    """CREATE TABLE IF NOT EXISTS contraste (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, evento_id TEXT NOT NULL UNIQUE,
    ambito TEXT NOT NULL CHECK (ambito IN ('serie','sesion')), clave TEXT NOT NULL, ts TEXT NOT NULL,
    """ + ", ".join(f"{k} INTEGER" for k in CATEGORIAS) + """, total INTEGER NOT NULL
){strict}""",
    "CREATE INDEX IF NOT EXISTS contraste_clave ON contraste(ambito, clave, total)",
    """CREATE TABLE IF NOT EXISTS cursor_lectura (
    archivo TEXT PRIMARY KEY, identidad TEXT NOT NULL, offset INTEGER NOT NULL, huella TEXT NOT NULL,
    estado TEXT NOT NULL, ts TEXT NOT NULL
){strict}""",
    *(
        f"CREATE TRIGGER IF NOT EXISTS {t}_sin_{op.lower()} BEFORE {op} ON {t}{cuando} "
        f"BEGIN SELECT RAISE(ABORT, '{t} es append-only'); END"
        for t in ("observacion", "resultado_ejecucion", "contraste")
        for op, cuando in (
            ("UPDATE", ""),
            ("DELETE", " WHEN NOT EXISTS (SELECT 1 FROM meta WHERE clave='purga_en_curso')"),
        )
    ),
    "CREATE VIEW IF NOT EXISTS vigente AS SELECT o.seq, o.evento_id, o.proyecto, o.instalacion, o.registrado, o.ts, "
    + ", ".join(f"o.{t}" for t in TEXTOS if t != "resultado")
    + """, COALESCE((SELECT r.resultado FROM resultado_ejecucion r WHERE r.ejecucion = o.ejecucion
                  ORDER BY r.seq DESC LIMIT 1), o.resultado) AS resultado,
    o.intento, o.fuente, o.alcance, """
    + ", ".join(f"o.{k}" for k in CONTADORES)
    + """ FROM observacion o
    WHERE NOT EXISTS (SELECT 1 FROM observacion n WHERE n.reemplaza = o.evento_id)
      AND NOT (o.alcance = 'agregado' AND o.serie IS NOT NULL
               AND EXISTS (SELECT 1 FROM observacion s WHERE s.serie = o.serie AND s.alcance = 'solicitud'))""",
)


# --- base ----------------------------------------------------------------------------------------------------------


def db_path(home: str | Path) -> Path:
    return Path(home) / ".tako" / "contabilidad.db"


def _ocupada(e: sqlite3.Error) -> bool:
    return isinstance(e, sqlite3.OperationalError) and ("locked" in str(e) or "busy" in str(e))


def _crear(conn: sqlite3.Connection, proyecto: str) -> None:
    """Esquema y meta inicial. Se llama con la base recién abierta; tolera que otro proceso gane la carrera."""
    quiere = politica_journal()
    if str(conn.execute("PRAGMA journal_mode").fetchone()[0]).upper() != quiere:
        conn.execute(f"PRAGMA journal_mode={quiere}")
    fila = None
    with contextlib.suppress(sqlite3.OperationalError):  # «no such table»: base nueva. Si está ocupada, decide el BEGIN
        fila = conn.execute("SELECT valor FROM meta WHERE clave='esquema'").fetchone()
    if fila is None:
        strict = " STRICT" if sqlite3.sqlite_version_info >= (3, 37, 0) else ""
        conn.execute("BEGIN IMMEDIATE")
        try:
            for sentencia in _ESQUEMA:
                conn.execute(sentencia.replace("{strict}", strict))
            conn.executemany("INSERT OR IGNORE INTO meta(clave, valor) VALUES (?, ?)", (
                ("esquema", ESQUEMA_VERSION), ("creada", ahora()), ("instalacion", str(uuid.uuid4())), ("proyecto", proyecto)))
            conn.execute("COMMIT")
        except BaseException:
            with contextlib.suppress(sqlite3.Error):
                conn.execute("ROLLBACK")
            raise
        fila = conn.execute("SELECT valor FROM meta WHERE clave='esquema'").fetchone()
    if fila[0] != ESQUEMA_VERSION:
        raise TakoError(f"contabilidad.db tiene esquema {fila[0]} y esta versión de Tako usa {ESQUEMA_VERSION}: actualizá el plugin.")


@contextlib.contextmanager
def _transaccion(home: str | Path, busy_ms: int) -> Iterator[sqlite3.Connection]:
    path = db_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=busy_ms / 1000, isolation_level=None)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA synchronous=FULL")
        limite = time.monotonic() + busy_ms / 1000
        while True:
            try:
                _crear(conn, _limpiar(Path(home).resolve().parent.name) or "proyecto")
                break
            except sqlite3.OperationalError as e:  # el cambio de journal no espera el lock por su cuenta
                if not _ocupada(e) or time.monotonic() >= limite:
                    raise
                time.sleep(0.05)
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            with contextlib.suppress(sqlite3.Error):
                conn.execute("ROLLBACK")
            raise
    except sqlite3.Error as e:
        if _ocupada(e):
            raise TakoError(f"el ledger de tokens está ocupado (más de {busy_ms / 1000:g} s): reintentá.") from e
        raise TakoError(f"el ledger de tokens (.tako/contabilidad.db) falló: {e}.") from e
    finally:
        conn.close()


@contextlib.contextmanager
def _lectura(home: str | Path, busy_ms: int) -> Iterator[sqlite3.Connection | None]:
    """Una única transacción de lectura, en modo ro. None si todavía no hay base."""
    path = db_path(home)
    if not path.is_file():
        yield None
        return
    try:
        conn = sqlite_lectura(path, busy_ms / 1000, isolation_level=None)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("BEGIN")
            # N8-02: otro proceso puede haber creado el archivo y no el esquema todavía. Es lo mismo que no tener base.
            listo = conn.execute("SELECT 1 FROM sqlite_master WHERE name='meta'").fetchone()
            yield conn if listo else None
        finally:
            conn.close()
    except sqlite3.Error as e:
        raise TakoError(f"no se pudo leer el ledger de tokens: {e}.") from e


def _meta(conn: sqlite3.Connection) -> dict[str, str]:
    return {f["clave"]: f["valor"] for f in conn.execute("SELECT clave, valor FROM meta")}


def _poner_meta(conn: sqlite3.Connection, clave: str, valor: str, pisar: bool = True) -> None:
    conn.execute(f"INSERT OR {'REPLACE' if pisar else 'IGNORE'} INTO meta(clave, valor) VALUES (?, ?)", (clave, valor))


def iniciar(home: str | Path, proyecto: str | None = None, fecha_instalacion: str | None = None, *, busy_ms: int = 30000) -> dict:
    """Crea la base si falta y fija la fecha de instalación. Una fecha ya registrada no cambia nunca.

    `fecha_instalacion=None` significa desconocida: se guarda así, y el dashboard muestra el primer registro verificable.
    """
    with _transaccion(home, busy_ms) as conn:
        if proyecto:
            _poner_meta(conn, "proyecto", _limpiar(proyecto) or "proyecto")
        if fecha_instalacion:
            _poner_meta(conn, "fecha_instalacion", _iso(_instante(fecha_instalacion)), pisar=False)
    return leer_meta(home)


def leer_meta(home: str | Path, *, busy_ms: int = 5000) -> dict:
    """{} si no hay base."""
    with _lectura(home, busy_ms) as conn:
        if conn is None:
            return {}
        m = _meta(conn)
        primero, ultimo = conn.execute("SELECT MIN(ts), MAX(ts) FROM vigente").fetchone()
        return {
            "esquema": m.get("esquema"), "proyecto": m.get("proyecto"), "instalacion": m.get("instalacion"),
            "creada": m.get("creada"), "fecha_instalacion": m.get("fecha_instalacion"),
            "primer_evento": primero, "ultimo_evento": ultimo,
            "ultima_actualizacion": conn.execute("SELECT MAX(registrado) FROM observacion").fetchone()[0],
            "retencion_dias": int(m["retencion_dias"]) if m.get("retencion_dias") else None,
            "purgado_hasta": m.get("purgado_hasta"),
        }


# --- validación ----------------------------------------------------------------------------------------------------

_RUTA = re.compile(r"[A-Za-z]:[\\/]|\\|(?:^|[\s'\"(=:])~?/(?:[\w.\-]+/|[\w.\-]+$)|file://", re.I)


def _limpiar(valor: object) -> str | None:
    """Identificador corto tal cual. Una ruta, un secreto o un texto largo se cambia por su hash: el consumo no se pierde."""
    if valor is None or valor == "":
        return None
    texto = str(valor)
    if len(texto) > 200 or any(ord(c) < 32 for c in texto) or _RUTA.search(texto) or contiene_secreto(texto):
        return "omitido:" + hashlib.sha256(texto.encode("utf-8", "replace")).hexdigest()[:12]
    return texto


def _instante(valor: object) -> datetime:
    try:
        d = parse_iso(str(valor).strip())
        d = d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)
        if not 2000 <= d.year <= 2200:
            raise ValueError
    except (ValueError, OverflowError):
        raise TakoError(f"la fecha ({str(valor)[:40]}) tiene que ser ISO 8601.") from None
    return d


def _iso(d: datetime, ms: bool = False) -> str:
    return d.isoformat(timespec="milliseconds" if ms else "seconds").replace("+00:00", "Z")


def _contador(valor: object) -> int | None:
    """Entero ≥ 0 informado por una fuente externa; cualquier otra cosa es desconocida."""
    if isinstance(valor, bool) or not isinstance(valor, int) or not 0 <= valor <= TOPE:
        return None
    return valor


def _validar(o: object) -> dict:
    if not isinstance(o, dict):
        raise TakoError("cada observación tiene que ser un diccionario.")
    ajenos = set(o) - set(_CAMPOS) - {"proyecto", "instalacion"}
    if ajenos:
        raise TakoError(f"la observación trae campos que el ledger no guarda: {', '.join(sorted(ajenos))}.")
    evento = o.get("evento_id")
    if not isinstance(evento, str) or not evento.strip():
        raise TakoError("la observación no tiene evento_id.")
    fila: dict = {"evento_id": _limpiar(evento), "ts": _iso(_instante(o.get("ts") or ahora()), ms=True)}
    for campo in TEXTOS:
        fila[campo] = _limpiar(o.get(campo))
    for campo, validos in (("actividad", ACTIVIDADES), ("resultado", RESULTADOS)):
        if fila[campo] is not None and fila[campo] not in validos:
            raise TakoError(f"{campo} inválido ({fila[campo]}): {' | '.join(validos)}.")
    fila["fuente"], fila["alcance"] = o.get("fuente"), o.get("alcance") or "solicitud"
    if fila["fuente"] not in FUENTES:
        raise TakoError(f"fuente inválida ({fila['fuente']}): {' | '.join(FUENTES)}.")
    if fila["alcance"] not in ALCANCES:
        raise TakoError(f"alcance inválido ({fila['alcance']}): {' | '.join(ALCANCES)}.")
    for campo in (*CONTADORES, "intento"):
        v = o.get(campo)
        if v is not None and _contador(v) is None:
            raise TakoError(f"{campo} tiene que ser un entero ≥ 0 o faltar.")
        fila[campo] = v
    if fila["reasoning"] is not None and fila["output"] is not None and fila["reasoning"] > fila["output"]:
        raise TakoError("reasoning está incluido en output: no puede ser mayor.")
    if total_de(fila) is None:
        fila["fuente"] = "desconocido"
    elif fila["fuente"] == "desconocido":
        raise TakoError("una observación de fuente desconocida no lleva contadores.")
    return fila


def total_de(o: dict) -> int | None:
    """Total sin contar dos veces un subconjunto. None si no hay ningún dato."""
    valores = [o.get(k) for k in SUMABLES]
    conocido = sum(v for v in valores if v is not None)
    if None not in valores:
        return conocido
    if o.get("total_fuente") is not None:
        return max(conocido, o["total_fuente"])
    return None if all(v is None for v in valores) else conocido


# --- escritura -----------------------------------------------------------------------------------------------------


def _insertar(conn: sqlite3.Connection, meta: dict, fila: dict, reemplaza: str | None = None, motivo: str | None = None) -> None:
    datos = {**fila, "proyecto": meta["proyecto"], "instalacion": meta["instalacion"], "registrado": ahora(),
             "reemplaza": reemplaza, "motivo": motivo}
    conn.execute(f"INSERT INTO observacion({', '.join(_COLUMNAS)}) VALUES ({', '.join('?' * len(_COLUMNAS))})",
                 [datos[k] for k in _COLUMNAS])


def _cadena(conn: sqlite3.Connection, evento_id: str) -> list[sqlite3.Row]:
    """El registro y los que lo fueron reemplazando; el último es el vigente. [] si no existe."""
    fila = conn.execute("SELECT * FROM observacion WHERE evento_id=?", (evento_id,)).fetchone()
    cadena = []
    while fila is not None:
        cadena.append(fila)
        fila = conn.execute("SELECT * FROM observacion WHERE reemplaza=?", (fila["evento_id"],)).fetchone()
    return cadena


def _fusionar(vieja: dict, nueva: dict) -> dict:
    """Misma identidad leída dos veces: máximo por contador (el streaming crece) y se completa lo que faltaba."""
    calidad = {f: n for n, f in enumerate(reversed(FUENTES))}
    if calidad[nueva["fuente"]] > calidad[vieja["fuente"]]:
        contadores = {k: nueva[k] for k in CONTADORES}
        fuente = nueva["fuente"]
    else:
        misma = nueva["fuente"] == vieja["fuente"]
        contadores = {k: max((v for v in (vieja[k], nueva[k] if misma else None) if v is not None), default=None)
                      for k in CONTADORES}
        fuente = vieja["fuente"]
    textos = {k: vieja[k] if vieja[k] is not None else nueva[k] for k in (*TEXTOS, "intento")}
    return {"evento_id": vieja["evento_id"], "ts": vieja["ts"], "alcance": vieja["alcance"], "fuente": fuente, **textos, **contadores}


def _registrar(conn: sqlite3.Connection, filas: Iterable[dict]) -> dict:
    meta = _meta(conn)
    cuenta = {"nuevas": 0, "duplicadas": 0, "revisadas": 0, "omitidas": 0}
    corte = meta.get("purgado_hasta")
    for fila in filas:
        if corte and fila["ts"] < corte:
            cuenta["omitidas"] += 1
            continue
        cadena = _cadena(conn, fila["evento_id"])
        if not cadena:
            _insertar(conn, meta, fila)
            cuenta["nuevas"] += 1
            continue
        vigente = {k: cadena[-1][k] for k in _CAMPOS}
        if not any(f["motivo"] for f in cadena):  # una corrección a mano no la deshace una relectura
            unida = _fusionar(vigente, fila)
            if unida != vigente:
                unida["evento_id"] = f"{fila['evento_id']}#r{len(cadena)}"
                _insertar(conn, meta, unida, reemplaza=vigente["evento_id"])
                cuenta["revisadas"] += 1
                continue
        cuenta["duplicadas"] += 1
    return cuenta


def registrar(home: str | Path, observaciones: Iterable[dict], *, busy_ms: int = 30000) -> dict:
    """Guarda observaciones en una sola transacción. Repetir un `evento_id` no suma: si trae más datos, lo revisa.

    Devuelve {"nuevas", "duplicadas", "revisadas", "omitidas"}; omitidas son las anteriores a una purga.
    Una observación inválida rechaza el lote entero con TakoError.
    """
    crudas = list(observaciones)
    filas = [_validar(o) for o in crudas]
    if not filas:
        return {"nuevas": 0, "duplicadas": 0, "revisadas": 0, "omitidas": 0}
    with _transaccion(home, busy_ms) as conn:
        meta = _meta(conn)
        for o in crudas:
            for k in ("instalacion", "proyecto"):
                if o.get(k) is not None and o[k] != meta[k]:
                    raise TakoError(f"la observación es de otra {k}: cada repo tiene su propio ledger.")
        return _registrar(conn, filas)


def corregir(home: str | Path, evento_id: str, cambios: dict, motivo: str, *, busy_ms: int = 30000) -> str:
    """Agrega un registro que reemplaza al vigente de `evento_id`. El original queda. Devuelve el ID nuevo."""
    if not str(motivo or "").strip():
        raise TakoError("la corrección necesita un motivo.")
    with _transaccion(home, busy_ms) as conn:
        cadena = _cadena(conn, evento_id)
        if not cadena:
            raise TakoError(f"no existe la observación {evento_id}.")
        if any(f["motivo"] for f in cadena[1:]):
            raise TakoError(f"{evento_id} ya fue corregida: corregí {cadena[-1]['evento_id']}.")
        previa = cadena[-1]
        fila = _validar({**{k: previa[k] for k in _CAMPOS}, **cambios, "evento_id": previa["evento_id"] + "#c"})
        _insertar(conn, _meta(conn), fila, reemplaza=previa["evento_id"], motivo=_limpiar(motivo))
        return fila["evento_id"]


def registrar_resultado(home: str | Path, ejecucion: str, resultado: str, *, ts: str | None = None, busy_ms: int = 30000) -> bool:
    """Asocia éxito o fracaso a todo el consumo de una ejecución, pasado y futuro. Vale el último. False si no cambió."""
    clave = _limpiar(ejecucion)
    if not clave:
        raise TakoError("falta la ejecución.")
    if resultado not in RESULTADOS:
        raise TakoError(f"resultado inválido ({resultado}): {' | '.join(RESULTADOS)}.")
    cuando = _iso(_instante(ts or ahora()))
    with _transaccion(home, busy_ms) as conn:
        previo = conn.execute("SELECT resultado FROM resultado_ejecucion WHERE ejecucion=? ORDER BY seq DESC LIMIT 1", (clave,)).fetchone()
        if previo and previo[0] == resultado:
            return False
        conn.execute("INSERT INTO resultado_ejecucion(ejecucion, ts, resultado) VALUES (?, ?, ?)", (clave, cuando, resultado))
        return True


def uso_de_ejecucion(home: str | Path, ejecucion: str, *, busy_ms: int = 5000) -> dict | None:
    """Consumo medido de una ejecución {in, out, cache_read, cache_creation, modelo}. None si no hay nada medido."""
    if not db_path(home).is_file():
        return None
    try:
        conn = sqlite_lectura(db_path(home), busy_ms / 1000)
    except sqlite3.Error:
        return None
    try:
        f = conn.execute("SELECT COUNT(*), SUM(input_no_cacheado), SUM(output), SUM(cache_lectura), SUM(cache_creacion), MAX(modelo_efectivo) "
                         "FROM vigente WHERE ejecucion=? AND fuente='medido'", (ejecucion,)).fetchone()
    except sqlite3.Error:
        return None
    finally:
        conn.close()
    if not f or not f[0] or f[1] is None or f[2] is None:
        return None
    return {"in": f[1], "out": f[2], "cache_read": f[3], "cache_creation": f[4], "modelo": f[5]}


def uso_de_rol(home: str | Path, expediente: str, rol: str, *, busy_ms: int = 5000) -> dict | None:
    """N9-11: consumo medido de un rol en un expediente (Control, que no nace por `tako nacer`). None si no hay."""
    if not db_path(home).is_file():
        return None
    try:
        conn = sqlite_lectura(db_path(home), busy_ms / 1000)
    except sqlite3.Error:
        return None
    try:
        f = conn.execute("SELECT COUNT(*), SUM(input_no_cacheado), SUM(output), SUM(cache_lectura), SUM(cache_creacion), MAX(modelo_efectivo) "
                         "FROM vigente WHERE expediente=? AND rol=? AND fuente='medido'", (expediente, rol)).fetchone()
    except sqlite3.Error:
        return None
    finally:
        conn.close()
    if not f or not f[0] or f[1] is None or f[2] is None:
        return None
    return {"in": f[1], "out": f[2], "cache_read": f[3] or 0, "cache_creation": f[4] or 0, "modelo": f[5]}


def configurar_retencion(home: str | Path, dias: int | None, *, busy_ms: int = 30000) -> None:
    """Guarda la política. No borra nada: eso lo hace `aplicar_retencion` con `confirmar=True`."""
    if dias is not None and (not _contador(dias)):
        raise TakoError("la retención es un número de días mayor que 0, o None para conservar todo.")
    with _transaccion(home, busy_ms) as conn:
        _poner_meta(conn, "retencion_dias", str(dias or ""))


def aplicar_retencion(home: str | Path, *, confirmar: bool = False, ahora: str | None = None, busy_ms: int = 30000) -> dict:
    """Informa cuántas observaciones vencieron; con `confirmar=True` las borra. Nada en Tako la llama solo."""
    with _transaccion(home, busy_ms) as conn:
        dias = _meta(conn).get("retencion_dias")
        if not dias:
            return {"retencion_dias": None, "vencidas": 0, "borradas": 0}
        base = _instante(ahora) if ahora else datetime.now(timezone.utc)
        corte = _iso(base - timedelta(days=int(dias)), ms=True)
        vencidas = conn.execute("SELECT COUNT(*) FROM vigente WHERE ts < ?", (corte,)).fetchone()[0]
        borradas = 0
        if confirmar and vencidas:
            _poner_meta(conn, "purga_en_curso", "1")
            conn.execute("DELETE FROM observacion WHERE ts < ?", (corte,))
            conn.execute("DELETE FROM meta WHERE clave='purga_en_curso'")
            _poner_meta(conn, "purgado_hasta", corte)
            borradas = vencidas
        return {"retencion_dias": int(dias), "corte": corte, "vencidas": vencidas, "borradas": borradas}


# --- normalizadores por proveedor ----------------------------------------------------------------------------------


def normalizar_claude(uso: object) -> dict | None:
    """`message.usage` de Claude. `input_tokens` no incluye caché; `thinking_tokens` está dentro de `output_tokens`."""
    if not isinstance(uso, dict):
        return None
    creacion = _contador(uso.get("cache_creation_input_tokens"))
    partes = uso.get("cache_creation")
    if creacion is None and isinstance(partes, dict):
        ttl = [v for v in (_contador(partes.get(f"ephemeral_{t}_input_tokens")) for t in ("5m", "1h")) if v is not None]
        creacion = sum(ttl) if ttl else None
    salida = _contador(uso.get("output_tokens"))
    detalle = uso.get("output_tokens_details")
    pensado = _contador(detalle.get("thinking_tokens")) if isinstance(detalle, dict) else None
    return {
        "input_no_cacheado": _contador(uso.get("input_tokens")),
        "output": salida,
        "reasoning": pensado if salida is None or pensado is None or pensado <= salida else None,
        "cache_lectura": _contador(uso.get("cache_read_input_tokens")),
        "cache_creacion": creacion,
        "total_fuente": None,
    }


def normalizar_codex(uso: object) -> dict | None:
    """`usage` de Codex. `input_tokens` ya incluye la caché leída y escrita, y `output_tokens` el razonamiento."""
    if not isinstance(uso, dict):
        return None
    entrada, salida = _contador(uso.get("input_tokens")), _contador(uso.get("output_tokens"))
    leida, escrita = _contador(uso.get("cached_input_tokens")), _contador(uso.get("cache_write_input_tokens"))
    pensado = _contador(uso.get("reasoning_output_tokens"))
    total = _contador(uso.get("total_tokens"))
    nueva = None
    if entrada is not None and leida is not None:
        nueva = entrada - leida - (escrita or 0)
    if nueva is None or nueva < 0:  # sin la caché no se puede partir el input: se conserva solo el total
        nueva = leida = escrita = None
        if total is None and entrada is not None and salida is not None:
            total = entrada + salida
    return {
        "input_no_cacheado": nueva, "output": salida,
        "reasoning": pensado if salida is None or pensado is None or pensado <= salida else None,
        "cache_lectura": leida, "cache_creacion": escrita, "total_fuente": total,
    }


def observacion_hook_agente(tool_response: object, contexto: dict | None = None) -> dict | None:
    """Uso que trae el hook PostToolUse del Agent. Es un agregado: deja de sumar cuando se importa el transcript.

    None si la respuesta no trae uso (agente en segundo plano) o no identifica al agente.
    """
    if not isinstance(tool_response, dict) or not isinstance(tool_response.get("agentId"), str):
        return None
    uso = normalizar_claude(tool_response.get("usage")) or dict.fromkeys(CONTADORES)
    uso["total_fuente"] = _contador(tool_response.get("totalTokens"))
    if total_de(uso) is None:
        return None
    agente, modelo = tool_response["agentId"], tool_response.get("resolvedModel")
    return {"ejecucion": agente, "modelo_efectivo": modelo if isinstance(modelo, str) else None, "runtime": "claude-code",
            "proveedor": "anthropic", **_con_valor(contexto), "evento_id": f"claude-agente:{agente}",
            "serie": f"claude:{agente}", "alcance": "agregado", "fuente": "medido", "procedencia": "hook", **uso}


# --- importadores --------------------------------------------------------------------------------------------------


def _con_valor(contexto: dict | None) -> dict:
    return {k: v for k, v in (contexto or {}).items() if v is not None}


def _huella(fh, offset: int) -> str:
    """Comienzo y final de lo ya leído: si cambian, el archivo se reescribió y hay que releerlo entero."""
    fh.seek(0)
    h = hashlib.sha256(fh.read(min(4096, offset)))
    fh.seek(max(0, offset - 256))
    h.update(fh.read(min(256, offset)))
    return h.hexdigest()


class _Lector:
    """Líneas JSON nuevas de un JSONL desde el último cursor. Lee fuera de la transacción."""

    def __init__(self, home: str | Path, ruta: str | Path, busy_ms: int) -> None:
        self.ruta = Path(ruta)
        self.archivo = hashlib.sha256(os.path.normcase(os.path.realpath(self.ruta)).encode("utf-8", "replace")).hexdigest()
        self.offset, self.estado, self.lineas, self.identidad, self.huella = 0, {}, [], "", ""
        if not self.ruta.is_file():
            return
        with _lectura(home, busy_ms) as conn:
            previo = conn and conn.execute("SELECT * FROM cursor_lectura WHERE archivo=?", (self.archivo,)).fetchone()
        with self.ruta.open("rb") as fh:
            st = os.fstat(fh.fileno())
            self.identidad = f"{st.st_dev}:{st.st_ino}"
            if (previo and previo["identidad"] == self.identidad and st.st_size >= previo["offset"]
                    and _huella(fh, previo["offset"]) == previo["huella"]):
                self.offset, self.estado = previo["offset"], json.loads(previo["estado"])
            fh.seek(self.offset)
            for cruda in fh:
                dato = None
                with contextlib.suppress(ValueError):
                    dato = json.loads(cruda)
                if not cruda.endswith(b"\n") and not isinstance(dato, dict):
                    break  # línea a medio escribir: se lee en la próxima pasada
                self.offset += len(cruda)
                if isinstance(dato, dict):
                    self.lineas.append(dato)
            self.huella = _huella(fh, self.offset)

    def guardar(self, conn: sqlite3.Connection) -> None:
        if self.identidad:
            conn.execute(
                "INSERT INTO cursor_lectura VALUES (?,?,?,?,?,?) ON CONFLICT(archivo) DO UPDATE SET identidad=excluded.identidad, "
                "offset=excluded.offset, huella=excluded.huella, estado=excluded.estado, ts=excluded.ts "
                "WHERE excluded.identidad<>identidad OR excluded.huella<>huella AND excluded.offset>=offset OR excluded.offset>offset",
                (self.archivo, self.identidad, self.offset, self.huella, json.dumps(self.estado), ahora()))


class _Filtro:
    """Deja afuera lo anterior a la instalación y lo que ocurrió dentro de otro repo con su propio Tako."""

    def __init__(self, home: str | Path, desde: str | None, busy_ms: int) -> None:
        self.home = Path(home).resolve()
        meta = leer_meta(home, busy_ms=busy_ms)
        self.corte = _instante(desde or meta.get("fecha_instalacion") or meta.get("creada") or ahora())
        self.previas = self.ajenas = 0
        self._cwd: dict[str, bool] = {}

    def es_ajena(self, cwd: object) -> bool:
        if not isinstance(cwd, str) or not cwd:
            return False
        if cwd not in self._cwd:
            self._cwd[cwd] = self._otro_repo(Path(cwd))
        return self._cwd[cwd]

    def _otro_repo(self, cwd: Path) -> bool:
        if not cwd.is_absolute():
            return False
        for carpeta in (cwd, *cwd.parents):
            for nombre in {"delivery", self.home.name}:
                with contextlib.suppress(OSError):
                    if (carpeta / nombre / ".tako").is_dir():
                        return (carpeta / nombre).resolve() != self.home
        return False

    def admite(self, ts: object, cwd: object = None) -> bool:
        if self.es_ajena(cwd):
            self.ajenas += 1
            return False
        with contextlib.suppress(TakoError):
            if ts and _instante(ts) < self.corte:
                self.previas += 1
                return False
        return True


def _contrastar(conn: sqlite3.Connection, ambito: str, clave: str, uso: dict, ts: str) -> bool:
    """Guarda un acumulado de la fuente. False si ya estaba."""
    total = total_de(uso)
    clave = _limpiar(clave) or ""
    antes = conn.total_changes
    conn.execute(
        f"INSERT OR IGNORE INTO contraste(evento_id, ambito, clave, ts, {', '.join(CATEGORIAS)}, total) "
        f"VALUES (?,?,?,?,{','.join('?' * len(CATEGORIAS))},?)",
        (f"{ambito}:{clave}:{total}", ambito, clave, _iso(_instante(ts), ms=True), *(uso[k] for k in CATEGORIAS), total))
    return conn.total_changes > antes


_AJENAS_AL_TOTAL = ("advisor_message", "compaction")  # iteraciones que Claude no incluye en los contadores del mensaje


def _leer_claude(lector: _Lector, filtro: _Filtro, contexto: dict, contexto_agentes: dict) -> tuple[list[dict], list[tuple]]:
    """(observaciones, acumulados de sesión). Claude Code repite `message.id` en varias líneas: queda el máximo."""
    de_agente = lector.ruta.name.startswith("agent-")
    por_id: dict[str, dict] = {}
    acumulados: dict[str, tuple] = {}
    ultimo_ts = None
    for n, dato in enumerate(lector.lineas):
        ultimo_ts = dato.get("timestamp") or ultimo_ts
        sesion = dato.get("sessionId") if isinstance(dato.get("sessionId"), str) else None
        if dato.get("type") == "cost-state" and sesion and isinstance(dato.get("modelUsage"), dict):
            acumulados[sesion] = (sesion, _sumar_modelos(dato["modelUsage"]), ultimo_ts or ahora())
            continue
        msg = dato.get("message")
        if dato.get("type") != "assistant" or not isinstance(msg, dict) or msg.get("model") == "<synthetic>":
            continue
        uso = normalizar_claude(msg.get("usage"))
        if uso is None:
            continue
        if not filtro.admite(dato.get("timestamp"), dato.get("cwd")):
            lector.estado["parcial"] = True
            continue
        agente = dato.get("agentId") if isinstance(dato.get("agentId"), str) else None
        ctx = contexto if de_agente or not agente else contexto_agentes.get(agente) or {}
        base = {
            "ejecucion": agente or sesion, "padre": sesion if agente else None, "sesion": sesion,
            "modelo_efectivo": msg.get("model"), "modelo_solicitado": dato.get("requestedModel"),
            "runtime": "claude-code", "proveedor": "anthropic", "ts": dato.get("timestamp") or ultimo_ts,
            **_con_valor(ctx), "serie": f"claude:{agente or sesion}" if agente or sesion else None,
            "alcance": "solicitud", "fuente": "medido", "procedencia": "transcript",
        }
        mid = msg.get("id") or dato.get("uuid") or f"{lector.archivo[:16]}:{lector.offset}:{n}"
        candidatas = [(f"claude:{mid}", base, uso)]
        for i, it in enumerate(msg["usage"].get("iterations") or []):
            if isinstance(it, dict) and it.get("type") in _AJENAS_AL_TOTAL:
                extra = {**base, "modelo_efectivo": it.get("model") or base["modelo_efectivo"]}
                candidatas.append((f"claude:{mid}:{it['type']}{i}", extra, normalizar_claude(it)))
        for evento, datos, u in candidatas:
            fila = _validar({**datos, "evento_id": evento, **u})
            por_id[evento] = _fusionar(por_id[evento], fila) if evento in por_id else fila
    return list(por_id.values()), list(acumulados.values())


def _sumar_modelos(uso_por_modelo: dict) -> dict:
    nombres = {"input_no_cacheado": "inputTokens", "output": "outputTokens", "reasoning": "thinkingTokens",
               "cache_lectura": "cacheReadInputTokens", "cache_creacion": "cacheCreationInputTokens"}
    filas = [u for u in uso_por_modelo.values() if isinstance(u, dict)]
    uso = {k: sum(_contador(f.get(n)) or 0 for f in filas) for k, n in nombres.items()}
    return {**uso, "total_fuente": None}


def importar_claude(
    home: str | Path, ruta: str | Path, contexto: dict | None = None, *, subagentes: bool = False,
    contexto_agentes: dict[str, dict] | None = None, desde: str | None = None, busy_ms: int = 30000,
) -> dict:
    """Importa lo nuevo de un transcript de Claude Code (sesión principal o `agent-<id>.jsonl`).

    `contexto` atribuye lo que se lee en esta pasada (expediente, tarea, actividad, rol, ejecucion…). Con `subagentes=True`
    recorre también `<sesión>/subagents/`, y cada agente toma su propio `contexto_agentes[agentId]`: sin él, queda sin
    atribuir. Solo entran mensajes posteriores a la instalación (o a `desde`) y que no sean de otro repo con Tako.
    Devuelve las cuentas de `registrar` más `previas`, `ajenas` y `archivos`.
    """
    ruta = Path(ruta)
    agentes = contexto_agentes or {}
    trabajos = [(ruta, contexto or {})]
    if subagentes:
        for p in sorted((ruta.parent / ruta.stem / "subagents").rglob("agent-*.jsonl")):
            trabajos.append((p, agentes.get(p.stem[len("agent-"):]) or {}))
    filtro = _Filtro(home, desde, busy_ms)
    leidos = []
    for p, ctx in trabajos:
        lector = _Lector(home, p, busy_ms)
        if lector.lineas:
            leidos.append((lector, *_leer_claude(lector, filtro, ctx, agentes)))
    cuenta = {"nuevas": 0, "duplicadas": 0, "revisadas": 0, "omitidas": 0}
    if leidos:
        with _transaccion(home, busy_ms) as conn:
            for lector, filas, acumulados in leidos:
                for k, v in _registrar(conn, filas).items():
                    cuenta[k] += v
                if not lector.estado.get("parcial"):  # si una parte quedó afuera, el acumulado de la sesión no es comparable
                    for sesion, uso, ts in acumulados:
                        _contrastar(conn, "sesion", sesion, uso, ts)
                lector.guardar(conn)
    return {**cuenta, "previas": filtro.previas, "ajenas": filtro.ajenas, "archivos": len(leidos)}


def _acumulado_codex(conn: sqlite3.Connection, hilo: str, uso: dict, base: dict) -> dict | None:
    """NEW-14: un acumulado por hilo se convierte en el delta contra el acumulado anterior. None si no aporta consumo."""
    serie, total = f"codex:{hilo}", total_de(uso)
    if total is None:
        return None
    filas = conn.execute("SELECT * FROM contraste WHERE ambito='serie' AND clave=? ORDER BY total", (_limpiar(serie),)).fetchall()
    if not _contrastar(conn, "serie", serie, uso, base["ts"]) or any(f["total"] > total for f in filas):
        return None  # repetido, o llegó tarde y el acumulado siguiente ya lo contó
    previo = filas[-1] if filas else dict.fromkeys(CATEGORIAS, 0) | {"total": 0}
    delta = {k: None if uso[k] is None or previo[k] is None else uso[k] - previo[k] for k in CATEGORIAS}
    if any(v is not None and v < 0 for v in delta.values()):
        delta = dict.fromkeys(CATEGORIAS)  # el desglose no es comparable; el total sí
    return _validar({**base, **delta, "total_fuente": total - previo["total"], "evento_id": f"codex-acumulado:{hilo}:{total}",
                     "serie": serie, "alcance": "agregado", "fuente": "medido"})


def importar_codex(home: str | Path, ruta: str | Path, contexto: dict | None = None, *, desde: str | None = None,
                   busy_ms: int = 30000) -> dict:
    """Importa la salida de `codex exec --json` o el rollout del hilo (`~/.codex/sessions/**/rollout-*.jsonl`).

    `turn.completed` y `token_count` son acumulados por hilo: suman solo su delta, y dejan de sumar si el rollout del
    mismo hilo aporta una observación por respuesta. La salida de exec no trae modelo ni hora: pasalos en `contexto`
    (`modelo_solicitado`, `ts`). Devuelve lo mismo que `importar_claude` más `hilo`.
    """
    filtro = _Filtro(home, desde, busy_ms)
    lector = _Lector(home, ruta, busy_ms)
    cuenta = {"nuevas": 0, "duplicadas": 0, "revisadas": 0, "omitidas": 0}
    est, ctx = lector.estado, _con_valor(contexto)
    pasos: list[tuple[str, dict, dict]] = []
    for dato in lector.lineas:
        tipo = dato.get("type")
        p = dato.get("payload") if isinstance(dato.get("payload"), dict) else {}
        crudo, clase, respuesta = None, "acumulado", None
        if tipo == "thread.started":
            est["hilo"] = dato.get("thread_id")
        elif tipo == "session_meta":
            est["hilo"] = p.get("id") or p.get("session_id")
            est["ajeno"] = filtro.es_ajena(p.get("cwd"))
        elif tipo == "turn_context" and isinstance(p.get("model"), str):
            est["modelo"] = p["model"]
        elif tipo == "turn.completed":
            crudo = dato.get("usage")
        elif tipo == "event_msg" and p.get("type") == "token_count" and isinstance(p.get("info"), dict):
            crudo = p["info"].get("total_token_usage")
        elif tipo == "token_usage_record":
            crudo, clase, respuesta = p.get("usage"), "respuesta", p.get("response_id")
            est["hilo"] = p.get("thread_id") or est.get("hilo")
        uso = normalizar_codex(crudo)
        hilo = est.get("hilo")
        if uso is None or not isinstance(hilo, str):
            continue
        if est.get("ajeno"):
            filtro.ajenas += 1
            continue
        if not filtro.admite(dato.get("timestamp")):
            est["parcial"] = True
            continue
        if clase == "acumulado" and est.get("parcial"):
            continue  # el acumulado arrastra consumo anterior a la instalación
        modelo = p.get("model") if isinstance(p.get("model"), str) else est.get("modelo")
        base = {"ejecucion": hilo, "sesion": hilo, "modelo_efectivo": modelo, "runtime": "codex", "proveedor": "openai",
                "ts": ahora(), "procedencia": "rollout" if p else "codex-exec", **ctx}
        if dato.get("timestamp"):
            base["ts"] = dato["timestamp"]
        if clase == "respuesta":
            identidad = respuesta or f"{hilo}:{p.get('turn_id')}:{json.dumps(p.get('thread_token_usage') or crudo, sort_keys=True)}"
            base.update(evento_id=f"codex:{identidad if respuesta else hashlib.sha256(identidad.encode()).hexdigest()}",
                        serie=f"codex:{hilo}", alcance="solicitud", fuente="medido", **uso)
            base = _validar(base)
        pasos.append((clase, uso, base))
    if lector.lineas:
        with _transaccion(home, busy_ms) as conn:
            for clase, uso, base in pasos:
                fila = base if clase == "respuesta" else _acumulado_codex(conn, est["hilo"], uso, base)
                if fila is None:
                    cuenta["duplicadas"] += 1
                    continue
                for k, v in _registrar(conn, [fila]).items():
                    cuenta[k] += v
            lector.guardar(conn)
    return {**cuenta, "previas": filtro.previas, "ajenas": filtro.ajenas, "archivos": int(bool(lector.lineas)), "hilo": est.get("hilo")}


# --- conciliación --------------------------------------------------------------------------------------------------


def conciliar(home: str | Path, *, busy_ms: int = 5000) -> dict:
    """Compara lo observado con los totales que informó cada fuente.

    Cada diferencia es {ambito, clave, observado, fuente, diferencia}: `observacion` (contra su total), `serie` (un agente
    o un hilo contra su agregado o acumulado) y `sesion` (contra el acumulado de Claude Code). Una diferencia negativa en
    `sesion` es consumo que el runtime cobró sin dejar mensaje, como la compactación: se declara y no se suma.
    """
    with _lectura(home, busy_ms) as conn:
        vacio = {"observaciones": 0, "con_total_fuente": 0, "sin_contraste": 0, "desconocidas": 0, "total_observado": 0,
                 "diferencias": [], "conciliado": None, "purgado_hasta": None}
        if conn is None:
            return vacio
        filas = conn.execute(f"SELECT evento_id, serie, sesion, alcance, {', '.join(CONTADORES)} FROM vigente ORDER BY seq").fetchall()
        contrastes = conn.execute("SELECT ambito, clave, MAX(total) AS total FROM contraste GROUP BY ambito, clave").fetchall()
        agregados = conn.execute(
            "SELECT o.* FROM observacion o WHERE o.alcance='agregado' AND o.serie IS NOT NULL "
            "AND NOT EXISTS (SELECT 1 FROM observacion n WHERE n.reemplaza=o.evento_id) "
            "AND EXISTS (SELECT 1 FROM observacion s WHERE s.serie=o.serie AND s.alcance='solicitud')").fetchall()
        purgado = _meta(conn).get("purgado_hasta")
    salida = dict(vacio, observaciones=len(filas), purgado_hasta=purgado, diferencias=[])
    por: dict[tuple[str, str | None], int] = {}
    fuente: dict[tuple[str, str], int] = {}
    for f in contrastes:
        fuente[(f["ambito"], f["clave"])] = f["total"]
    acumulados = set(fuente)
    for f in agregados:
        clave = ("serie", f["serie"])
        if clave not in acumulados:
            fuente[clave] = fuente.get(clave, 0) + (total_de(dict(f)) or 0)

    def anotar(ambito: str, clave: str, observado: int, informado: int) -> None:
        if observado != informado:
            salida["diferencias"].append({"ambito": ambito, "clave": clave, "observado": observado, "fuente": informado,
                                          "diferencia": observado - informado})

    for f in map(dict, filas):
        total = total_de(f)
        if total is None:
            salida["desconocidas"] += 1
        salida["total_observado"] += total or 0
        for ambito, clave in (("serie", f["serie"]), ("sesion", f["sesion"])):
            por[(ambito, clave)] = por.get((ambito, clave), 0) + (total or 0)
        if f["total_fuente"] is not None:
            salida["con_total_fuente"] += 1
            anotar("observacion", f["evento_id"], total or 0, f["total_fuente"])
        elif ("serie", f["serie"]) not in fuente and ("sesion", f["sesion"]) not in fuente:
            salida["sin_contraste"] += 1
    for (ambito, clave), informado in sorted(fuente.items()):
        anotar(ambito, clave, por.get((ambito, clave), 0), informado)
    # Sin un total de la fuente no hay nada que conciliar: es None, no un «sí».
    salida["conciliado"] = not salida["diferencias"] if salida["con_total_fuente"] or fuente else None
    return salida


# --- dashboard copiado al repo -------------------------------------------------------------------------------------

MANIFIESTO = ".tako-manifiesto.json"
PROGRAMA = "tako_dashboard.py"
SUFIJO_NUEVO = ".tako-nuevo"
IGNORAR_SALIDA = "# Datos generados por el dashboard de Tako: no van a Git.\n*\n"


def _origen_dashboard(ctx: Ctx) -> dict[str, str]:
    """{ruta relativa: texto a instalar}. Normaliza finales de línea: un .sh con CRLF no corre y un .cmd los necesita."""
    raiz = ctx.plugin / "dashboard"
    archivos = {}
    for p in sorted(raiz.rglob("*")) if raiz.is_dir() else []:
        rel = p.relative_to(raiz)
        if p.is_file() and not {"__pycache__", "salida"} & set(rel.parts) and not rel.name.startswith("."):
            texto = p.read_bytes().decode("utf-8").replace("\r\n", "\n")
            archivos[rel.as_posix()] = texto.replace("\n", "\r\n") if p.suffix == ".cmd" else texto
    if PROGRAMA not in archivos:
        raise TakoError("el plugin no trae el dashboard: reinstalá Tako.")
    return archivos


def _digest(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _digest_archivo(p: Path) -> str | None:
    return _digest(p.read_bytes()) if p.is_file() else None


def _version_dashboard(texto: str) -> str | None:
    m = re.search(r'^VERSION = "([^"]+)"', texto, re.M)
    return m.group(1) if m else None


def _manifiesto(destino: Path) -> dict:
    with contextlib.suppress(OSError, ValueError):
        m = json.loads((destino / MANIFIESTO).read_text("utf-8"))
        if isinstance(m, dict) and isinstance(m.get("archivos"), dict):
            return m
    return {"version": None, "archivos": {}}


def estado_dashboard(ctx: Ctx) -> dict:
    """{"instalado", "version", "vigente", "modificados", "faltantes"}. No escribe nada.

    `modificados` son archivos que cambió la persona. `vigente` es False si falta un archivo o si hay una versión nueva,
    aunque el archivo esté personalizado.
    """
    destino, origen = ctx.home / "dashboard", _origen_dashboard(ctx)
    bases = _manifiesto(destino)["archivos"]
    modificados, faltantes, vigente = [], [], True
    for rel, texto in origen.items():
        actual, nuevo, base = _digest_archivo(destino / rel), _digest(texto.encode("utf-8")), bases.get(rel)
        if actual is None:
            faltantes.append(rel)
        elif actual != nuevo:
            if actual != base:
                modificados.append(rel)
            vigente = vigente and actual != base and base == nuevo
    programa = destino / PROGRAMA
    return {
        "instalado": programa.is_file(),
        "version": _version_dashboard(programa.read_text("utf-8", "replace")) if programa.is_file() else None,
        "vigente": vigente and not faltantes, "modificados": modificados, "faltantes": faltantes,
    }


def instalar_dashboard(ctx: Ctx) -> dict:
    """Copia, repara o actualiza `<home>/dashboard/`. Devuelve {"version", "escritos", "pendientes"}.

    Un archivo que la persona cambió no se pisa: si hay versión nueva, queda al lado como `*.tako-nuevo` y sale en
    `pendientes`. Los archivos que Tako no instaló no se tocan.
    """
    destino, origen = ctx.home / "dashboard", _origen_dashboard(ctx)
    bases = dict(_manifiesto(destino)["archivos"])
    escritos, pendientes = [], []
    for rel, texto in origen.items():
        archivo, nuevo = destino / rel, _digest(texto.encode("utf-8"))
        costado = archivo.with_name(archivo.name + SUFIJO_NUEVO)
        actual = _digest_archivo(archivo)
        if actual is None or (actual != nuevo and actual == bases.get(rel)):
            guardar_texto(archivo, texto)
            if archivo.suffix == ".sh":
                archivo.chmod(0o755)
            escritos.append(rel)
            actual = nuevo
        if actual == nuevo:
            bases[rel] = nuevo
            if _digest_archivo(costado) == nuevo:
                costado.unlink()
        elif bases.get(rel) != nuevo:
            if _digest_archivo(costado) != nuevo:
                guardar_texto(costado, texto)
            pendientes.append(rel)
    ignorar = destino / "salida" / ".gitignore"
    if not ignorar.is_file():
        guardar_texto(ignorar, IGNORAR_SALIDA)
    version = _version_dashboard(origen[PROGRAMA])
    manifiesto = {"version": version, "archivos": {k: v for k, v in sorted(bases.items()) if k in origen}}
    if manifiesto != _manifiesto(destino):
        guardar_texto(destino / MANIFIESTO, json.dumps(manifiesto, ensure_ascii=False, indent=2) + "\n")
    return {"version": version, "escritos": escritos, "pendientes": pendientes}
