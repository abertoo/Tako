"""Migración de un delivery/ de 0.3.2 a 0.4 (lote L2-b, STATE-05).

`tako migrar` es dry-run. `--aplicar` hace backup, importa cada JSON a state.db (un documento por transacción, con
un evento `migracion`), anota lo que 0.4 no puede dar por válido, proyecta y verifica. `--rollback` restaura el
backup mientras no haya escrituras de 0.4 posteriores al corte (D-11, tramo 1); con ellas exige `--exportar-delta`
(tramo 2) y deja la reconciliación a mano.

Reglas de la migración (lo único que cambia respecto de los JSON originales):
  - nacimiento / paralelos con estado `vivo`            -> `interrumpido` (expedientes y sesion.json)
  - gates `aprobado`                                    -> se conservan; L0 suma `aprobaciones_heredadas`
  - locks                                               -> se conservan; L0 suma `migracion.locks_a_readquirir`
  - filas del ledger con fuente `medido`                -> se conservan con `legacy: true` (números intactos)
  - L0 suma `migracion` {desde, ...}; todo JSON proyectado suma `revision` (campo aditivo de 0.4)
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import sqlite3
from pathlib import Path

from takolib import estado
from takolib.ctx import Args, Ctx
from takolib.errores import TakoError
from takolib.util import ahora, guardar_texto

DESDE = "0.3.2"
ENV_CORTE = "TAKO_MIGRAR_CORTE_TRAS"  # solo pruebas: lanza CorteSimulado tras importar N documentos
ENV_CORTE_ROLLBACK = "TAKO_MIGRAR_CORTE_ROLLBACK_TRAS"  # solo pruebas: corta el rollback tras restaurar N archivos
MANIFIESTO = "MANIFEST.sha256"

# Rutas de campo que la migración cambia a propósito (todo otro cambio entre original y proyectado es un error).
PERMITIDOS = (
    re.compile(r"^(nacimiento|paralelos\[\d+\])\.estado$"),
    re.compile(r"^aprobaciones_heredadas$"),
    re.compile(r"^migracion$"),
    re.compile(r"^tokens\.ledger\[\d+\]\.legacy$"),
)


class CorteSimulado(Exception):
    """Muerte del proceso a mitad de `--aplicar` o `--rollback`, solo para pruebas."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _ts() -> str:
    return ahora().replace("-", "").replace(":", "")


# --- lectura del delivery/ de 0.3.2 ------------------------------------------------------------------------------


def _archivos(ctx: Ctx) -> list[Path]:
    """Todo delivery/ salvo .tako/, ordenado. Son los archivos que cubre el backup."""
    salida = []
    for p in sorted(ctx.home.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ctx.home)
        if rel.parts[0] == ".tako" or p.name.endswith(".tmp"):
            continue
        salida.append(p)
    return salida


def _fuentes(ctx: Ctx) -> dict[str, tuple[Path, dict]]:
    """clave -> (archivo, objeto) de expedientes, tablero y sesión, en orden estable."""
    salida: dict[str, tuple[Path, dict]] = {}
    pares = []
    carpeta = ctx.home / "expedientes"
    if carpeta.is_dir():
        pares += [(estado.clave_expediente(p.stem), p) for p in sorted(carpeta.glob("*.json"))]
    pares += [("tablero", ctx.home / "tablero.json"), ("sesion", ctx.home / "sesion.json")]
    for clave, p in pares:
        if not p.is_file():
            continue
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise TakoError(f"no se puede migrar: {p.name} no es un JSON válido ({e}). Corregilo y repetí.")
        if not isinstance(obj, dict):
            raise TakoError(f"no se puede migrar: {p.name} no es un objeto JSON.")
        salida[clave] = (p, obj)
    return salida


def _import_id(fuentes: dict[str, tuple[Path, dict]]) -> str:
    h = hashlib.sha256()
    for clave, (p, _) in sorted(fuentes.items()):
        h.update(f"{clave}\n{_sha(p.read_bytes())}\n".encode("utf-8"))
    return h.hexdigest()


# --- reglas ---------------------------------------------------------------------------------------------------------


def _interrumpir(nac: object) -> str | None:
    if isinstance(nac, dict) and nac.get("estado") == "vivo":
        nac["estado"] = "interrumpido"
        return str(nac.get("id"))
    return None


def transformar(clave: str, original: dict) -> tuple[dict, dict]:
    """(documento nuevo, resumen de lo anotado). No muta el original."""
    doc = json.loads(json.dumps(original))
    r: dict = {"nacimientos": [], "gates": [], "locks": [], "tokens": 0}
    if clave.startswith("expediente/"):
        for nac in [doc.get("nacimiento")] + list(doc.get("paralelos") or []):
            i = _interrumpir(nac)
            if i:
                r["nacimientos"].append(i)
        gates = doc.get("gates") if isinstance(doc.get("gates"), dict) else {}
        r["gates"] = [g for g, v in sorted(gates.items()) if v == "aprobado"]
        if r["gates"]:
            doc["aprobaciones_heredadas"] = [{"gate": g, "fuente": "legacy_unverified"} for g in r["gates"]]
        r["locks"] = [str(lk.get("path")) for lk in doc.get("locks") or [] if isinstance(lk, dict)]
        tokens = doc.get("tokens") if isinstance(doc.get("tokens"), dict) else {}
        for fila in tokens.get("ledger") or []:
            if isinstance(fila, dict) and fila.get("fuente") == "medido":
                fila["legacy"] = True
                r["tokens"] += 1
        doc["migracion"] = {
            "desde": DESDE,
            "nacimientos_interrumpidos": r["nacimientos"],
            "locks_a_readquirir": r["locks"],
            "filas_ledger_legacy": r["tokens"],
        }
    elif clave == "sesion":
        i = _interrumpir(doc.get("nacimiento"))
        if i:
            r["nacimientos"].append(i)
    return doc, r


def diferencias(a: object, b: object, ruta: str = "") -> list[str]:
    """Rutas donde a y b difieren (dicts y listas, recursivo)."""
    if isinstance(a, dict) and isinstance(b, dict):
        salida: list[str] = []
        for k in sorted(set(a) | set(b)):
            sub = f"{ruta}.{k}" if ruta else str(k)
            if k not in a or k not in b:
                salida.append(sub)
            else:
                salida += diferencias(a[k], b[k], sub)
        return salida
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        salida = []
        for i, (x, y) in enumerate(zip(a, b)):
            salida += diferencias(x, y, f"{ruta}[{i}]")
        return salida
    return [] if a == b else [ruta]


# --- backup y manifiesto -----------------------------------------------------------------------------------------


def _manifiesto(ctx: Ctx) -> dict[str, str]:
    return {p.relative_to(ctx.home).as_posix(): _sha(p.read_bytes()) for p in _archivos(ctx)}


def _leer_manifiesto(dir_: Path) -> dict[str, str]:
    f = dir_ / MANIFIESTO
    if not f.is_file():
        raise TakoError(f"el backup {dir_.name} no tiene {MANIFIESTO}: no se puede verificar.")
    salida = {}
    for linea in f.read_text(encoding="utf-8").splitlines():
        if linea.strip():
            sha, rel = linea.split("  ", 1)
            salida[rel] = sha
    return salida


def _verificar_backup(dir_: Path) -> dict[str, str]:
    man = _leer_manifiesto(dir_)
    for rel, sha in man.items():
        f = dir_ / "delivery" / rel
        if not f.is_file() or _sha(f.read_bytes()) != sha:
            raise TakoError(f"el backup {dir_.name} está dañado ({rel} no coincide con {MANIFIESTO}): no se restaura nada.")
    return man


def _hacer_backup(ctx: Ctx) -> Path:
    """Copia delivery/ (sin .tako/) a .tako/backup-<ts>/delivery y escribe MANIFEST.sha256. Reusa un backup completo
    que coincide con el estado actual (reintento tras un corte)."""
    actual = _manifiesto(ctx)
    base = ctx.home / ".tako"
    for previo in sorted(base.glob("backup-*")) if base.is_dir() else []:
        if previo.is_dir() and not previo.name.endswith(".tmp") and (previo / MANIFIESTO).is_file():
            if _leer_manifiesto(previo) == actual:
                return previo
    destino = base / f"backup-{_ts()}"
    n = 1
    while destino.exists():
        n += 1
        destino = base / f"backup-{_ts()}-{n}"
    tmp = destino.with_name(destino.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    for rel in actual:
        (tmp / "delivery" / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ctx.home / rel, tmp / "delivery" / rel)
    (tmp / MANIFIESTO).write_text("".join(f"{sha}  {rel}\n" for rel, sha in sorted(actual.items())), encoding="utf-8", newline="\n")
    os.replace(tmp, destino)
    return destino


# --- inventario y dry-run -------------------------------------------------------------------------------------------


def _inventario(ctx: Ctx, fuentes: dict) -> dict:
    inv: dict = {"expedientes": [], "tablero": "tablero" in fuentes, "sesion": "sesion" in fuentes, "locks": 0,
                 "nacimientos_vivos": [], "tokens_medidos": 0, "gates_aprobados": [], "archivos": len(_archivos(ctx))}
    for clave, (_, obj) in fuentes.items():
        _, r = transformar(clave, obj)
        if clave.startswith("expediente/"):
            id_ = clave.split("/", 1)[1]
            inv["expedientes"].append(id_)
            inv["locks"] += len(r["locks"])
            inv["nacimientos_vivos"] += [f"{id_}:{n}" for n in r["nacimientos"]]
            inv["tokens_medidos"] += r["tokens"]
            inv["gates_aprobados"] += [f"{id_}:{g}" for g in r["gates"]]
    return inv


def _texto_inventario(inv: dict) -> list[str]:
    def lista(xs: list) -> str:
        return ", ".join(xs) if xs else "ninguno"

    return [
        f"expedientes ({len(inv['expedientes'])}): {lista(inv['expedientes'])}",
        f"tablero.json: {'sí' if inv['tablero'] else 'no'} · sesion.json: {'sí' if inv['sesion'] else 'no'}",
        f"locks: {inv['locks']}",
        f"nacimientos vivos: {lista(inv['nacimientos_vivos'])}",
        f"filas de tokens con fuente medido: {inv['tokens_medidos']}",
        f"gates aprobados: {lista(inv['gates_aprobados'])}",
        f"archivos de delivery/ que entran al backup: {inv['archivos']}",
    ]


PLAN = [
    "backup de delivery/ (sin .tako/) en delivery/.tako/backup-<ts>/ con MANIFEST.sha256",
    "crear delivery/.tako/state.db e importar cada JSON como documento, con un evento `migracion`",
    "nacimientos vivos pasan a interrumpido",
    "gates aprobados se conservan y el L0 los anota en aprobaciones_heredadas (fuente legacy_unverified)",
    "locks se conservan y el L0 los anota en migracion.locks_a_readquirir",
    "filas de tokens medido se anotan legacy: true, sin cambiar los números",
    "registrar schema_version, migrado_desde y corte_seq; proyectar los JSON con `revision`; verificar",
]


# --- base ------------------------------------------------------------------------------------------------------------


def _abrir_para_migrar(ctx: Ctx, extra: dict | None = None) -> sqlite3.Connection:
    """Abre (o crea) state.db sin pasar por `estado.abrir`, que rechaza un delivery/ sin migrar."""
    path = estado.db_path(ctx)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        conn = estado._conectar(path, ctx.busy_ms)
        estado._inicializar(conn, ctx.busy_ms, extra)
    except sqlite3.Error as e:
        raise estado._error(e, ctx.busy_ms)
    return conn


@contextlib.contextmanager
def _tx(ctx: Ctx, conn: sqlite3.Connection):
    t = estado.Tx(ctx, conn, "migracion")
    try:
        conn.execute("BEGIN IMMEDIATE")
    except sqlite3.Error as e:
        raise estado._error(e, ctx.busy_ms)
    try:
        yield t
        conn.execute("COMMIT")
    except BaseException:
        with contextlib.suppress(sqlite3.Error):
            conn.execute("ROLLBACK")
        raise


def _meta(conn: sqlite3.Connection) -> dict:
    return dict(conn.execute("SELECT clave, valor FROM schema_meta").fetchall())


def _poner_meta(conn: sqlite3.Connection, **kv: str) -> None:
    for k, v in kv.items():
        conn.execute(
            "INSERT INTO schema_meta(clave, valor) VALUES (?, ?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor",
            (k, v),
        )


def _proyectar_todo(ctx: Ctx, conn: sqlite3.Connection) -> int:
    n = 0
    for clave, rev, texto in conn.execute("SELECT clave, revision, json FROM documento ORDER BY clave").fetchall():
        ruta = estado.ruta_proyeccion(ctx, clave)
        if estado.revision_proyeccion(ruta) != rev:
            guardar_texto(ruta, estado.texto_proyeccion(json.loads(texto), rev))
            n += 1
    return n


def _verificar(ctx: Ctx, conn: sqlite3.Connection, originales: dict[str, dict]) -> list[str]:
    """integrity_check, cadena y contenido. Devuelve los campos cambiados a propósito (clave:campo)."""
    integ = [f[0] for f in conn.execute("PRAGMA integrity_check").fetchall()]
    if integ != ["ok"]:
        raise TakoError(f"verificación: integrity_check falló ({'; '.join(integ[:3])}). `tako migrar --rollback` deshace.")
    ok, _, motivo = estado.verificar_cadena(conn)
    if not ok:
        raise TakoError(f"verificación: cadena de eventos rota ({motivo}). `tako migrar --rollback` deshace.")
    cambios: list[str] = []
    for clave, original in sorted(originales.items()):
        fila = conn.execute("SELECT revision, json FROM documento WHERE clave=?", (clave,)).fetchone()
        if not fila:
            raise TakoError(f"verificación: falta {clave} en state.db. `tako migrar --rollback` deshace.")
        doc = json.loads(fila[1])
        ruta = estado.ruta_proyeccion(ctx, clave)
        try:
            proyectado = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise TakoError(f"verificación: la proyección de {clave} no se puede leer. `tako migrar --rollback` deshace.")
        if proyectado.pop("revision", None) != fila[0] or proyectado != doc:
            raise TakoError(f"verificación: la proyección de {clave} no coincide con state.db.")
        for campo in diferencias(original, doc):
            if not any(p.match(campo) for p in PERMITIDOS):
                raise TakoError(
                    f"verificación: {clave} cambió {campo}, que la migración no debe tocar. `tako migrar --rollback` deshace."
                )
            cambios.append(f"{clave}:{campo}")
    return cambios


# --- comandos ----------------------------------------------------------------------------------------------------------


def cmd_migrar(ctx: Ctx, args: Args):
    aplicar = args.pop_flag("--aplicar")
    rollback = args.pop_flag("--rollback")
    delta = args.pop_flag("--exportar-delta")
    args.pop_flag("--dry-run")
    args.finish()
    if aplicar and rollback:
        raise TakoError("`--aplicar` y `--rollback` no van juntos.")
    if delta and not rollback:
        raise TakoError("`--exportar-delta` solo acompaña a `--rollback`.")
    if rollback:
        return _rollback(ctx, delta)
    return _aplicar(ctx) if aplicar else _dry_run(ctx)


def _situacion(ctx: Ctx) -> str:
    """'nada' | 'pendiente' | 'en_curso' | 'completa' | 'v04'."""
    meta = estado.meta_migracion(ctx)
    if meta.get("migracion_estado") == "completa":
        return "completa"
    if meta.get("migracion_estado") == "en_curso":
        return "en_curso"
    if "schema_version" in meta:
        return "v04"
    return "pendiente" if estado._hay_json_032(ctx) else "nada"


def _dry_run(ctx: Ctx):
    sit = _situacion(ctx)
    if sit in ("completa", "v04"):
        meta = estado.meta_migracion(ctx)
        extra = f" (desde {meta['migrado_desde']}, corte en el evento {meta.get('corte_seq')})" if sit == "completa" else ""
        return f"este delivery/ ya es 0.4{extra}: no hay nada que migrar."
    if sit == "nada":
        return "no hay un delivery/ de 0.3.2 acá (sin expedientes, tablero ni sesión): no hay nada que migrar."
    fuentes = _fuentes(ctx)
    inv = _inventario(ctx, fuentes)
    cab = "MIGRACIÓN INTERRUMPIDA (retomable)" if sit == "en_curso" else "DRY-RUN de la migración 0.3.2 -> 0.4 (no se escribió nada)"
    lineas = [cab, "encontré:"] + ["  " + t for t in _texto_inventario(inv)] + ["voy a hacer:"] + ["  - " + p for p in PLAN]
    lineas.append("para aplicar: `tako migrar --aplicar` · para deshacer antes de escribir con 0.4: `tako migrar --rollback`.")
    return "\n".join(lineas), {"dry_run": True, "situacion": sit, **inv}


def _aplicar(ctx: Ctx):
    sit = _situacion(ctx)
    if sit == "v04":
        raise TakoError("este delivery/ ya es 0.4 y no viene de una migración: no hay nada que migrar.")
    if sit == "nada":
        raise TakoError("no hay un delivery/ de 0.3.2 acá: no hay nada que migrar.")
    if sit == "completa":
        return _ya_migrado(ctx)

    fuentes = _fuentes(ctx)
    import_id = _import_id(fuentes)
    inv = _inventario(ctx, fuentes)

    if sit == "en_curso":  # reintento: la base ya tiene lo importado hasta el corte
        conn = _abrir_para_migrar(ctx)
        meta = _meta(conn)
        if meta.get("import_id") != import_id:
            conn.close()
            raise TakoError(
                "los JSON de delivery/ cambiaron desde la migración interrumpida: no se puede retomar sin duplicar. "
                "`tako migrar --rollback` restaura el backup y se vuelve a empezar."
            )
        backup = ctx.home / ".tako" / meta["backup"]
        _verificar_backup(backup)
    else:
        backup = _hacer_backup(ctx)
        _verificar_backup(backup)
        conn = _abrir_para_migrar(ctx, {
            "migracion_estado": "en_curso", "migrado_desde": DESDE, "import_id": import_id,
            "backup": backup.name, "migracion_inicio": ahora(),
        })
        meta = _meta(conn)
        if meta.get("import_id") != import_id:  # carrera con otro `--aplicar`
            conn.close()
            raise TakoError("otra migración está en curso sobre este delivery/: esperá que termine.")

    try:
        corte_n = int(os.environ.get(ENV_CORTE) or 0)
        importados = 0
        for clave, (_, original) in fuentes.items():
            doc, _ = transformar(clave, original)
            with _tx(ctx, conn) as tx:
                if tx.existe(clave):
                    continue  # ya importado en una corrida anterior: idempotente
                tx.escribir(clave, doc)
                tx.volcar()
            importados += 1
            if corte_n and importados >= corte_n:
                raise CorteSimulado(f"corte simulado tras {importados} documentos")
        with _tx(ctx, conn) as tx:
            _fijar_contador(ctx, tx, list(fuentes))
            corte = conn.execute("SELECT MAX(seq) FROM evento WHERE comando='migracion'").fetchone()[0] or 0
            _poner_meta(conn, schema_version=estado.SCHEMA_VERSION, migrado_desde=DESDE, corte_seq=str(corte),
                        migrado_en=ahora(), migracion_estado="completa")
        _proyectar_todo(ctx, conn)
        cambios = _verificar(ctx, conn, {c: o for c, (_, o) in fuentes.items()})
        meta = _meta(conn)
    finally:
        conn.close()

    lineas = [
        f"migrado a 0.4: {len(fuentes)} documentos ({importados} importados en esta corrida), corte en el evento {meta['corte_seq']}.",
        f"backup: delivery/.tako/{backup.name}/ (verificado con {MANIFIESTO}).",
        f"nacimientos vivos pasados a interrumpido: {len(inv['nacimientos_vivos'])} · gates aprobados heredados "
        f"(legacy_unverified): {len(inv['gates_aprobados'])} · locks a re-adquirir: {inv['locks']} · "
        f"filas de tokens marcadas legacy: {inv['tokens_medidos']}.",
        "verificado: integrity_check ok, cadena de eventos ok, cada documento coincide con el original salvo "
        "nacimiento.estado, aprobaciones_heredadas, migracion, tokens.ledger[].legacy y `revision`.",
        "para deshacer, mientras no escribas con 0.4: `tako migrar --rollback`.",
    ]
    return "\n".join(lineas), {"migrado": True, "corte_seq": int(meta["corte_seq"]), "backup": backup.name,
                               "importados": importados, "cambios": cambios, **inv}


def _fijar_contador(ctx: Ctx, tx: estado.Tx, claves: list[str]) -> None:
    from takolib import store

    prefijo, _ = store.nomenclatura(ctx)
    mayor = 0
    for c in claves:
        m = re.fullmatch(rf"{re.escape(prefijo)}-(\d+)", c.split("/", 1)[1]) if c.startswith("expediente/") else None
        if m:
            mayor = max(mayor, int(m.group(1)))
    if mayor:
        tx.subir_contador("expediente", mayor)


def _ya_migrado(ctx: Ctx):
    """Segundo `--aplicar`: no importa nada. Rehace proyecciones atrasadas (corte entre commit y proyección)."""
    conn = _abrir_para_migrar(ctx)
    try:
        meta = _meta(conn)
        n = _proyectar_todo(ctx, conn)
    finally:
        conn.close()
    extra = f" Se rehicieron {n} proyecciones atrasadas." if n else ""
    return (f"ya migrado (desde {meta.get('migrado_desde')}, corte en el evento {meta.get('corte_seq')}): no hay nada que "
            f"importar.{extra}"), {"migrado": False, "corte_seq": int(meta.get("corte_seq") or 0), "reproyectadas": n}


def _soltar_alta(ctx: Ctx) -> str:
    """Un repo que nació en una candidata anterior de 0.4 no tiene backup de 0.3.2: los datos son los mismos y lo único que rc.14 no
    sabe leer es el registro del alta. Se aparta y el plugin anterior vuelve a andar. Lo trabajado queda."""
    copia = ctx.home / ".tako" / f"alta.rollback-{_ts()}.json"
    conn = estado.abrir(ctx)
    try:
        conn.execute("BEGIN IMMEDIATE")
        fila = conn.execute("SELECT json FROM documento WHERE clave='alta'").fetchone()
        if not fila:
            conn.execute("ROLLBACK")
            return "no hay nada que revertir: este repo no vino de 0.3.2 y no tiene alta."
        guardar_texto(copia, fila[0])
        conn.execute("DELETE FROM documento WHERE clave='alta'")
        conn.execute("COMMIT")
    except sqlite3.Error as e:
        raise TakoError(f"no se pudo apartar el alta ({e}): no cambió nada.") from e
    finally:
        conn.close()
    with contextlib.suppress(OSError):
        estado.ruta_proyeccion(ctx, "alta").unlink()
    return (f"alta apartada en {ctx.home.name}/.tako/{copia.name}: los expedientes quedan como están y ya los puede leer 0.4.0-rc.14. "
            "Instalá esa versión del plugin. Si seguís con esta, `tako init` arma el alta de nuevo.")


# --- rollback ------------------------------------------------------------------------------------------------------------


def _rollback(ctx: Ctx, exportar_delta: bool):
    meta = estado.meta_migracion(ctx)
    if not meta.get("backup"):
        if estado._hay_json_032(ctx) and not estado.existe(ctx):
            return "no hay nada que revertir: delivery/ sigue siendo el de 0.3.2 (sin state.db)."
        if "schema_version" in meta and meta.get("migracion_estado") != "en_curso":
            return _soltar_alta(ctx)
        raise TakoError("no hay una migración que revertir (state.db no registra backup).")
    backup = ctx.home / ".tako" / meta["backup"]
    man = _verificar_backup(backup)  # antes de tocar nada
    corte = int(meta.get("corte_seq") or 0)
    posteriores: list = []
    actuales: dict = {}
    if meta.get("migracion_estado") == "completa":
        conn = estado._conectar(estado.db_path(ctx), ctx.busy_ms, solo_lectura=True)
        try:
            posteriores = conn.execute(
                "SELECT seq, ts, comando, clave, revision, doc_hash FROM evento WHERE seq > ? ORDER BY seq", (corte,)
            ).fetchall()
            for fila_ev in posteriores:
                fila = conn.execute("SELECT revision, json FROM documento WHERE clave=?", (fila_ev[3],)).fetchone()
                if fila:
                    actuales[fila_ev[3]] = (fila[0], fila[1])
        finally:
            conn.close()

    ts = _ts()
    delta = None
    if posteriores:
        if not exportar_delta:
            claves = sorted({p[3] for p in posteriores})
            raise TakoError(
                f"hubo {len(posteriores)} escrituras de 0.4 después de la migración (documentos: {', '.join(claves)}): "
                "restaurar el backup las perdería. Corré `tako migrar --rollback --exportar-delta` para guardarlas en "
                "delivery/.tako/delta-<ts>.jsonl y reconciliarlas a mano."
            )
        delta = ctx.home / ".tako" / f"delta-{ts}.jsonl"
        lineas = [json.dumps({"tipo": "evento", "seq": s, "ts": t, "comando": c, "clave": k, "revision": r, "doc_hash": dh},
                             ensure_ascii=False) for s, t, c, k, r, dh in posteriores]
        lineas += [json.dumps({"tipo": "documento_actual", "clave": k, "revision": r, "json": json.loads(j)}, ensure_ascii=False)
                   for k, (r, j) in sorted(actuales.items())]
        guardar_texto(delta, "\n".join(lineas) + "\n")

    # 1. lo que no estaba en el backup se aparta (no se borra); 2. se restaura; 3. se verifica; 4. se aparta la base.
    extras = [p for p in _archivos(ctx) if p.relative_to(ctx.home).as_posix() not in man]
    apartados = ctx.home / ".tako" / f"rollback-extras-{ts}"
    for p in extras:
        dest = apartados / p.relative_to(ctx.home)
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.replace(p, dest)
    corte_rb = int(os.environ.get(ENV_CORTE_ROLLBACK) or 0)
    restaurados = 0
    for rel, sha in sorted(man.items()):
        destino = ctx.home / rel
        if destino.is_file() and _sha(destino.read_bytes()) == sha:
            continue
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name(destino.name + ".rb.tmp")
        shutil.copyfile(backup / "delivery" / rel, tmp)
        os.replace(tmp, destino)
        restaurados += 1
        if corte_rb and restaurados >= corte_rb:
            raise CorteSimulado(f"corte simulado del rollback tras {restaurados} archivos")
    if _manifiesto(ctx) != man:
        raise TakoError("el rollback no dejó delivery/ igual al backup: revisá delivery/.tako/ (state.db sigue en su lugar).")
    base = estado.db_path(ctx)
    for sufijo in ("", "-wal", "-shm", "-journal"):
        f = base.with_name(base.name + sufijo)
        if f.exists():
            os.replace(f, base.with_name(f"{base.name}{sufijo}.rollback-{ts}"))
    lineas = [
        f"rollback hecho: delivery/ quedó como estaba antes de migrar ({len(man)} archivos verificados con {MANIFIESTO}).",
        f"state.db quedó apartada como delivery/.tako/state.db.rollback-{ts} (no se borra).",
    ]
    if extras:
        lineas.append(f"{len(extras)} archivos que no estaban en el backup se apartaron en delivery/.tako/{apartados.name}/.")
    if delta:
        lineas.append(
            f"ATENCIÓN: {len(posteriores)} escrituras de 0.4 posteriores al corte se guardaron en delivery/.tako/{delta.name}. "
            "El delivery/ restaurado no las tiene: reconciliá a mano los expedientes afectados."
        )
    return "\n".join(lineas), {"rollback": True, "restaurados": restaurados, "delta": delta.name if delta else None,
                               "eventos_posteriores": len(posteriores), "extras": len(extras)}
