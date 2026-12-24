#!/usr/bin/env python3
"""Dashboard de tokens de Tako: lee el ledger del repo y escribe un HTML local que se abre sin red.

    python delivery/dashboard/tako_dashboard.py [--abrir] [--json] [--csv] [--salida RUTA]

Corre solo: no importa Tako, no invoca modelos y abre ../.tako/contabilidad.db en modo de solo lectura.
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import html
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
import webbrowser
from datetime import datetime, timezone
from pathlib import Path

VERSION = "0.4.0"
ESQUEMA = "1"  # versión de contabilidad.db que entiende este programa
AQUI = Path(__file__).resolve().parent
BASE = AQUI.parent / ".tako" / "contabilidad.db"
LIMITE_DETALLE = 5000
PASO = 900  # 15 minutos: todas las zonas horarias actuales están alineadas a ese paso
SUMABLES = ("input_no_cacheado", "output", "cache_lectura", "cache_creacion")
CORTAS = {"input_no_cacheado": "i", "output": "o", "cache_lectura": "l", "cache_creacion": "k", "reasoning": "r"}
DIMS = {  # dimensión del cubo: cómo se lee de una observación
    "expediente": lambda o: o["expediente"], "tarea": lambda o: o["tarea"], "actividad": lambda o: o["actividad"],
    "modelo": lambda o: o["modelo_efectivo"] or o["modelo_solicitado"], "agente": lambda o: o["perfil"] or o["rol"],
    "version_perfil": lambda o: o["perfil_version"], "sesion": lambda o: o["sesion"], "ejecucion": lambda o: o["ejecucion"],
    "resultado": lambda o: o["resultado"], "fuente": lambda o: o["fuente"],
}
FILTROS = ("expediente", "tarea", "actividad", "modelo", "agente", "sesion", "resultado", "fuente")
COLUMNAS = (
    "ts", "expediente", "tarea", "actividad", "sesion", "ejecucion", "padre", "perfil", "perfil_version", "rol", "skill", "runtime",
    "proveedor", "modelo_solicitado", "modelo_efectivo", "resultado", "intento", "fuente", "procedencia", "evento_id",
    "input_no_cacheado", "cache_lectura", "cache_creacion", "output", "reasoning", "total_fuente", "total",
)


class Falla(Exception):
    pass


# --- lectura -------------------------------------------------------------------------------------------------------


def leer(base: Path) -> dict:
    """Foto del ledger en una sola transacción de lectura: {"meta", "filas", "contraste"}."""
    if not base.is_file():
        return {"meta": {}, "filas": [], "contraste": []}
    try:
        conn = sqlite3.connect(base.resolve().as_uri() + "?mode=ro", uri=True, timeout=30, isolation_level=None)
        try:
            try:
                conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
            except sqlite3.OperationalError as e:
                if "readonly" not in str(e):
                    raise
                # Un proceso murió a mitad de una escritura. SQLite la deshace al abrir con permiso de escritura; en modo ro no puede.
                conn.close()
                rw = sqlite3.connect(base.resolve().as_uri() + "?mode=rw", uri=True, timeout=30)
                try:
                    rw.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
                finally:
                    rw.close()
                conn = sqlite3.connect(base.resolve().as_uri() + "?mode=ro", uri=True, timeout=30, isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("BEGIN")
            meta = dict(tuple(f) for f in conn.execute("SELECT clave, valor FROM meta"))
            if meta.get("esquema") != ESQUEMA:
                raise Falla(f"el ledger usa el esquema {meta.get('esquema')} y este dashboard entiende el {ESQUEMA}: "
                            "actualizalo con `tako dashboard`.")
            filas = [dict(f) for f in conn.execute("SELECT * FROM vigente ORDER BY ts, seq")]
            contraste = [dict(f) for f in conn.execute("SELECT ambito, clave, MAX(total) AS total FROM contraste GROUP BY ambito, clave")]
            meta["ultima_actualizacion"] = conn.execute("SELECT MAX(registrado) FROM observacion").fetchone()[0]
        finally:
            conn.close()
    except sqlite3.Error as e:
        raise Falla(f"No se pudo leer el ledger de tokens: {e}.") from e
    segundos: dict[str, int] = {}
    for o in filas:
        texto = o["ts"][:19]
        if texto not in segundos:
            segundos[texto] = int(datetime.fromisoformat(texto).replace(tzinfo=timezone.utc).timestamp())
        o["seg"] = segundos[texto]
        o["total"], o["sin_desglose"] = totalizar(o)
    return {"meta": meta, "filas": filas, "contraste": contraste}


def totalizar(o: dict) -> tuple[int | None, int]:
    """(total, parte sin desglose). El razonamiento no entra: ya está dentro de la salida. Sin ningún dato, None."""
    partes = [o[k] for k in SUMABLES]
    conocido = sum(p for p in partes if p is not None)
    if None in partes and o["total_fuente"] is not None:
        total = max(conocido, o["total_fuente"])
        return total, total - conocido
    return (None if all(p is None for p in partes) else conocido), 0


def conciliacion(datos: dict) -> list[dict]:
    """Acumulados que informó la fuente contra lo que se observó, por sesión o hilo."""
    suma: dict[tuple, int] = {}
    for o in datos["filas"]:
        for ambito in ("sesion", "serie"):
            suma[(ambito, o[ambito])] = suma.get((ambito, o[ambito]), 0) + (o["total"] or 0)
    return [{"clave": f["clave"], "fuente": f["total"], "observado": suma.get((f["ambito"], f["clave"]), 0)} for f in datos["contraste"]]


def ficha(datos: dict) -> dict:
    m, filas = datos["meta"], datos["filas"]
    return {
        "proyecto": m.get("proyecto") or AQUI.parent.parent.name, "fecha_instalacion": m.get("fecha_instalacion"),
        "primer_evento": filas[0]["ts"] if filas else None, "ultimo_evento": filas[-1]["ts"] if filas else None,
        "ultima_actualizacion": m.get("ultima_actualizacion"), "purgado_hasta": m.get("purgado_hasta"),
        "generado": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "version": VERSION,
    }


# --- HTML ----------------------------------------------------------------------------------------------------------


def cubo(filas: list[dict]) -> tuple[dict, list[int]]:
    """Agrega sin perder exactitud: una fila por cuarto de hora y combinación de dimensiones. Los nulos van en una máscara."""
    indices: dict[str, dict] = {d: {None: 0} for d in DIMS}
    combos: dict[tuple, int] = {}
    grupos: dict[tuple, list[int]] = {}
    de_fila = []
    for o in filas:
        clave = [indices[d].setdefault(v, len(indices[d])) for d, v in ((d, leer_dim(o)) for d, leer_dim in DIMS.items())]
        mascara = sum(1 << n for n, k in enumerate(CORTAS) if o[k] is None) | (32 if o["total"] is None else 0)
        c = combos.setdefault((*clave, o["intento"] or 0, mascara), len(combos))
        de_fila.append(c)
        g = grupos.setdefault((o["seg"] // PASO, c), [0] * 7)
        g[0] += 1
        for n, k in enumerate(CORTAS, 1):
            g[n] += o[k] or 0
        g[6] += o["sin_desglose"]
    t0 = min((t for t, _ in grupos), default=0)
    columnas = list(zip(*combos)) or [()] * (len(DIMS) + 2)
    medidas = list(zip(*grupos.values())) or [()] * 7
    return {
        "paso": PASO, "t0": t0, "dims": {d: list(v) for d, v in indices.items()},
        "combos": dict(zip((*DIMS, "intento", "nulos"), columnas)),
        "t": [t - t0 for t, _ in grupos], "c": [c for _, c in grupos], **dict(zip(("n", *CORTAS.values(), "x"), medidas)),
    }, de_fila


def construir(datos: dict) -> dict:
    filas = datos["filas"]
    agregado, combo = cubo(filas)
    ultimas = range(len(filas) - 1, max(-1, len(filas) - 1 - LIMITE_DETALLE), -1)
    detalle = {"t": [filas[i]["seg"] for i in ultimas], "c": [combo[i] for i in ultimas],
               **{corta: [filas[i][k] for i in ultimas] for k, corta in (*CORTAS.items(), ("total", "total"))}}
    return {"meta": ficha(datos), "cubo": agregado, "conciliacion": conciliacion(datos),
            "detalle": {"total": len(filas), "limite": LIMITE_DETALLE, "filas": detalle}}


def en_script(objeto: object) -> str:
    """JSON que no puede cerrar su <script> ni abrir un comentario HTML."""
    texto = json.dumps(objeto, ensure_ascii=False, separators=(",", ":"))
    return re.sub("[<>&\u2028\u2029]", lambda m: f"\\u{ord(m[0]):04x}", texto)


def pagina(datos: dict) -> str:
    recurso = {}
    for nombre in ("pagina.html", "estilo.css", "nucleo.js", "vista.js"):
        try:
            recurso[nombre] = (AQUI / "recursos" / nombre).read_bytes().decode("utf-8").replace("\r\n", "\n")
        except OSError:
            raise Falla(f"falta recursos/{nombre}: reparalo con `tako dashboard`.") from None
    huella = {n: "'sha256-" + base64.b64encode(hashlib.sha256(t.encode("utf-8")).digest()).decode() + "'" for n, t in recurso.items()}
    partes = {
        "TITULO": html.escape(f"Tokens de {ficha(datos)['proyecto']}"),
        "CSP": f"default-src 'none'; script-src {huella['nucleo.js']} {huella['vista.js']}; style-src {huella['estilo.css']}; "
               "base-uri 'none'; form-action 'none'",
        "ESTILO": recurso["estilo.css"], "NUCLEO": recurso["nucleo.js"], "VISTA": recurso["vista.js"],
        "DATOS": en_script(construir(datos)),
    }
    return re.sub(r"\{\{([A-Z]+)\}\}", lambda m: partes[m[1]], recurso["pagina.html"])


# --- exportación ---------------------------------------------------------------------------------------------------


def dia_de(seg: int, zona: str) -> str:
    return (datetime.fromtimestamp(seg, timezone.utc) if zona == "utc" else datetime.fromtimestamp(seg)).strftime("%Y-%m-%d")


def instante(texto: str, zona: str) -> int:
    try:
        d = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        if d.tzinfo is None and zona == "utc":
            d = d.replace(tzinfo=timezone.utc)
        return int(d.timestamp())  # sin zona explícita: la local
    except (ValueError, OverflowError, OSError):
        raise Falla(f"la fecha {texto!r} tiene que ser como 2031-03-01 o 2031-03-01T15:30.") from None


def filtrar(filas: list[dict], args: argparse.Namespace) -> list[dict]:
    desde = instante(args.desde, args.zona) if args.desde else None
    hasta = instante(args.hasta, args.zona) if args.hasta else None
    pedidos = {d: (None if v == "sin-atribuir" else v) for d in FILTROS if (v := getattr(args, d)) is not None}
    return [o for o in filas if (desde is None or o["seg"] >= desde) and (hasta is None or o["seg"] < hasta)
            and all(DIMS[d](o) == v for d, v in pedidos.items())]


def como_json(datos: dict, filas: list[dict], args: argparse.Namespace) -> str:
    suma = lambda k: sum(o[k] or 0 for o in filas)  # noqa: E731
    dias: dict[str, int] = {}
    for o in filas:
        dia = dia_de(o["seg"], args.zona)
        dias[dia] = dias.get(dia, 0) + (o["total"] or 0)
    return json.dumps({
        "meta": ficha(datos), "zona": args.zona,
        "filtros": {k: v for k in ("desde", "hasta", *FILTROS) if (v := getattr(args, k)) is not None},
        "totales": {"observaciones": len(filas), "sin_dato": sum(o["total"] is None for o in filas),
                    **{k: suma(k) for k in (*SUMABLES, "sin_desglose", "total")}, "reasoning_incluido_en_output": suma("reasoning")},
        "por_dia": [{"dia": d, "total": t} for d, t in sorted(dias.items())],
        "conciliacion": conciliacion(datos),
        "observaciones": [{k: o[k] for k in COLUMNAS} for o in filas],
    }, ensure_ascii=False, indent=1) + "\n"


def celda(valor: object) -> object:
    """Una celda de texto que empieza como fórmula se neutraliza con un apóstrofo."""
    if isinstance(valor, str) and valor[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + valor
    return "" if valor is None else valor


def como_csv(filas: list[dict]) -> str:
    salida = io.StringIO()
    w = csv.writer(salida)
    w.writerow(COLUMNAS)
    w.writerows([celda(o[k]) for k in COLUMNAS] for o in filas)
    return salida.getvalue()


# --- comando -------------------------------------------------------------------------------------------------------


def escribir(destino: Path, texto: str, bom: bool = False) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.parent == AQUI / "salida" and not (destino.parent / ".gitignore").exists():
        (destino.parent / ".gitignore").write_text("*\n", "utf-8")
    fd, tmp = tempfile.mkstemp(prefix=destino.name + ".", suffix=".tmp", dir=str(destino.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write((b"\xef\xbb\xbf" if bom else b"") + texto.encode("utf-8"))
        for intento in range(20):
            try:
                os.replace(tmp, destino)
                return
            except PermissionError:  # en Windows, si otro programa lo tiene abierto
                if intento == 19:
                    raise
                time.sleep(0.1)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class Argumentos(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        self.exit(2, f"tako_dashboard: {message}\nAyuda: --help\n")


def argumentos(argv: list[str] | None) -> argparse.Namespace:
    p = Argumentos(prog="tako_dashboard.py", description="Genera el dashboard local de tokens de este repo.", add_help=False)
    p.add_argument("-h", "--help", action="help", help="muestra esta ayuda")
    p.add_argument("--version", action="version", version=f"tako_dashboard {VERSION}", help="muestra la versión")
    p.add_argument("--salida", metavar="RUTA", help="archivo de salida, o carpeta si pedís dos formatos; `-` imprime los datos")
    p.add_argument("--abrir", action="store_true", help="abre el HTML en el navegador")
    p.add_argument("--json", action="store_true", help="exporta las observaciones en JSON, sin generar el HTML")
    p.add_argument("--csv", action="store_true", help="exporta las observaciones en CSV, sin generar el HTML")
    p.add_argument("--zona", choices=("local", "utc"), default="local", help="zona horaria de días y fechas en la exportación")
    p.add_argument("--desde", metavar="FECHA", help="exporta desde esta fecha, incluida")
    p.add_argument("--hasta", metavar="FECHA", help="exporta hasta esta fecha, sin incluirla")
    for d in FILTROS:
        p.add_argument(f"--{d}", metavar="VALOR", help=f"exporta solo este valor de {d} (o `sin-atribuir`)")
    args = p.parse_args(argv)
    formatos = args.json + args.csv
    if not formatos and (args.salida == "-" or any(getattr(args, k) is not None for k in ("desde", "hasta", *FILTROS))):
        p.error("los filtros y `--salida -` van con --json o --csv; el HTML trae sus propios filtros.")
    if args.salida == "-" and formatos > 1:
        p.error("`--salida -` admite un solo formato.")
    if args.abrir and formatos:
        p.error("--abrir es para el HTML: no va con --json ni --csv.")
    return args


def main(argv: list[str] | None = None) -> int:
    for flujo in (sys.stdout, sys.stderr):
        flujo.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    args = argumentos(argv)
    try:
        datos = leer(BASE)
        if args.json or args.csv:
            filas = filtrar(datos["filas"], args)
            textos = {**({"json": como_json(datos, filas, args)} if args.json else {}), **({"csv": como_csv(filas)} if args.csv else {})}
        else:
            textos = {"html": pagina(datos)}
        if args.salida == "-":
            sys.stdout.buffer.write(next(iter(textos.values())).encode("utf-8"))
            return 0
        pedida = Path(args.salida).expanduser().resolve() if args.salida else AQUI / "salida"
        carpeta = not args.salida or len(textos) > 1 or pedida.is_dir()
        for formato, texto in textos.items():
            destino = pedida / f"tokens.{formato}" if carpeta else pedida
            escribir(destino, texto, bom=formato == "csv")
            print(destino)
        if not datos["filas"]:
            print("Todavía no hay consumo registrado en este repo.")
        if args.abrir:
            webbrowser.open(destino.as_uri())
    except Falla as e:
        print(f"tako_dashboard: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"tako_dashboard: no se pudo escribir la salida: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
