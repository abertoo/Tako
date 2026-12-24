"""Índice local. Hashing trick dim 256, coseno. No es estado: si discute con L0, gana L0."""

from __future__ import annotations

import hashlib
import math
import re
import sqlite3

from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.util import vigentes

DIM = 256
_DIGITOS = re.compile(r"\d{6,}")
_SECRETO = re.compile(
    r"(?i)(\bcbu\b|"
    r"\b(api[_-]?key|secret|password|passwd|bearer|private[_-]?key|token)\b\s*[:=]\s*\S+|"
    r"\bsk-[A-Za-z0-9]{8,}\b|"
    r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.|"
    r"\b[a-f0-9]{32,}\b)"
)


def linea_prohibida(linea: str) -> bool:
    return bool(_DIGITOS.search(linea) or _SECRETO.search(linea))


def texto_indexable(texto: str) -> str:
    limpias = []
    for linea in str(texto).splitlines():
        if not linea.strip():
            continue
        if linea_prohibida(linea):
            continue
        limpias.append(linea.strip())
    return "\n".join(limpias)


def vectorizar(texto: str) -> list[float]:
    vector = [0.0] * DIM
    for token in re.findall(r"\w+", texto.casefold()):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        indice = int.from_bytes(digest[:2], "big") % DIM
        signo = 1.0 if digest[2] % 2 == 0 else -1.0
        vector[indice] += signo
    norma = math.sqrt(sum(x * x for x in vector))
    if norma > 0:
        vector = [x / norma for x in vector]
    return vector


def _conectar(ctx: Ctx) -> sqlite3.Connection:
    path = ctx.home / "memoria" / "index.sqlite"
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS chunks (
            id INTEGER PRIMARY KEY,
            expediente TEXT NOT NULL,
            tipo TEXT NOT NULL,
            texto TEXT NOT NULL,
            vector TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_chunks_exp ON chunks(expediente)"
    )
    return conn


def _insertar(conn: sqlite3.Connection, expediente: str, tipo: str, texto: str) -> None:
    import json

    limpio = texto_indexable(texto)
    if not limpio:
        return
    vector = vectorizar(limpio)
    conn.execute(
        "INSERT INTO chunks (expediente, tipo, texto, vector) VALUES (?, ?, ?, ?)",
        (expediente, tipo, limpio, json.dumps(vector)),
    )


def reindexar(ctx: Ctx, exp: dict) -> int:
    """Reemplaza los chunks de este expediente. Objetivo, AC, DEC lockeada, límite."""
    conn = _conectar(ctx)
    try:
        conn.execute("DELETE FROM chunks WHERE expediente = ?", (exp["id"],))
        if exp.get("objetivo"):
            _insertar(conn, exp["id"], "objetivo", str(exp["objetivo"]))
        unico = exp.get("objetivo_unico") or ""
        if unico and unico != exp.get("objetivo"):
            _insertar(conn, exp["id"], "objetivo", str(unico))
        for ac in vigentes(exp.get("aceptacion")):
            _insertar(conn, exp["id"], "ac", f"{ac.get('id')} {ac.get('texto')}")
        for dec in vigentes(exp.get("decisiones")):
            if dec.get("lockeada"):
                _insertar(conn, exp["id"], "dec", f"{dec.get('id')} {dec.get('texto')}")
        for limite in exp.get("limites") or []:
            _insertar(conn, exp["id"], "limite", str(limite))
        conn.commit()
        fila = conn.execute(
            "SELECT COUNT(*) FROM chunks WHERE expediente = ?",
            (exp["id"],),
        ).fetchone()
        return int(fila[0] if fila else 0)
    finally:
        conn.close()


def reindexar_lecciones(ctx: Ctx) -> int:
    oficio = ctx.home / "oficio"
    conn = _conectar(ctx)
    try:
        if oficio.is_dir():
            for reglas in oficio.glob("*/reglas.md"):
                rol = reglas.parent.name
                id_ = f"oficio:{rol}"
                conn.execute("DELETE FROM chunks WHERE expediente = ?", (id_,))
                for linea in reglas.read_text(encoding="utf-8").splitlines():
                    _insertar(conn, id_, "leccion", linea)
        conn.commit()
        fila = conn.execute(
            "SELECT COUNT(*) FROM chunks WHERE expediente LIKE 'oficio:%'"
        ).fetchone()
        return int(fila[0] if fila else 0)
    finally:
        conn.close()


def purgar(ctx: Ctx, id_: str) -> int:
    conn = _conectar(ctx)
    try:
        cur = conn.execute("DELETE FROM chunks WHERE expediente = ?", (id_,))
        conn.commit()
        return int(cur.rowcount or 0)
    finally:
        conn.close()


def _puntuar(consulta: list[float], vector: list[float]) -> float:
    return sum(a * b for a, b in zip(consulta, vector))


def consultar(ctx: Ctx, texto: str, k: int = 3, de: str | None = None, excluir: str | None = None,
              umbral: float = 0.25) -> list[str]:
    """Lo parecido a `texto` que `de` puede ver: lo suyo, las lecciones de oficio y lo promovido a compartido.

    AUD-07: el filtro va antes de puntuar. Lo de otro expediente no se lee, así que tampoco gasta un lugar del top k."""
    import json

    k = max(0, min(int(k), 3))
    if k == 0 or not str(texto).strip():
        return []
    consulta = vectorizar(texto_indexable(texto) or texto)
    if not any(consulta):
        return []
    filas: list[tuple[str, str, str, list[float]]] = []
    if (ctx.home / "memoria" / "index.sqlite").is_file():
        conn = _conectar(ctx)
        try:
            crudas = conn.execute("SELECT expediente, tipo, texto, vector FROM chunks WHERE expediente = ? OR expediente LIKE 'oficio:%'",
                                  (de or "",)).fetchall()
        finally:
            conn.close()
        for exp, tipo, chunk, vector_json in crudas:
            try:
                vector = json.loads(vector_json)
            except ValueError:
                continue
            if isinstance(vector, list) and len(vector) == DIM and exp != excluir:
                filas.append((exp, tipo, chunk, vector))
    filas += [(c["id"], "compartido", c["texto"], vectorizar(texto_indexable(c["texto"]))) for c in compartidos(ctx)]
    rankeadas = []
    for origen, tipo, chunk, vector in filas:
        score = _puntuar(consulta, vector)
        if score >= umbral:
            rankeadas.append((score, f"{origen} · {tipo} · {str(chunk)[:100]}".replace("\n", " ")))
    rankeadas.sort(key=lambda item: item[0], reverse=True)
    return [linea for _, linea in rankeadas[:k]]


# ---------- conocimiento compartido del repo ----------


def _compartido(ctx: Ctx) -> dict:
    from takolib.util import cargar_json

    path = ctx.home / "compartido.json"
    try:
        d = cargar_json(path) if path.is_file() else {}
    except (OSError, ValueError) as error:
        raise TakoError(f"compartido.json no se puede leer ({type(error).__name__}): restauralo de Git.") from None
    return {"esquema": 1, "items": d.get("items") if isinstance(d, dict) and isinstance(d.get("items"), list) else []}


def compartidos(ctx: Ctx) -> list[dict]:
    return [i for i in _compartido(ctx)["items"] if isinstance(i, dict) and not i.get("retirado")]


def promover(ctx: Ctx, exp: dict, item: str, motivo: str) -> str:
    """Pasa una decisión lockeada o un AC de un expediente al alcance del repo. Es la única forma de que algo cruce."""
    from takolib.util import ahora, guardar_json

    fuente = next((d for d in exp.get("decisiones") or [] if d.get("id") == item), None)
    if fuente is not None and not fuente.get("lockeada"):
        raise TakoError(f"{item} de {exp['id']} no está lockeada: solo se comparte lo decidido.")
    fuente = fuente or next((a for a in exp.get("aceptacion") or [] if a.get("id") == item), None)
    if fuente is None:
        raise TakoError(f"{exp['id']} no tiene {item}: se promueve una decisión (DEC-NN) o un criterio (AC-NN).")
    texto = str(fuente.get("texto") or "")
    if not texto_indexable(texto):
        raise TakoError(f"{item} parece tener un dato sensible: no se comparte.")
    doc = _compartido(ctx)
    ya = next((i for i in doc["items"] if i.get("texto") == texto and not i.get("retirado")), None)
    if ya:
        return f"{ya['id']} ya estaba compartido"
    id_ = f"K-{len(doc['items']) + 1:04d}"
    doc["items"].append({"id": id_, "texto": texto, "origen": f"{exp['id']}/{item}", "motivo": motivo, "promovido": ahora()})
    guardar_json(ctx.home / "compartido.json", doc)
    return f"{id_} compartido con todo el repo: {texto[:80]}"


def retirar(ctx: Ctx, id_: str, motivo: str) -> str:
    from takolib.util import ahora, guardar_json

    doc = _compartido(ctx)
    item = next((i for i in doc["items"] if i.get("id") == id_ and not i.get("retirado")), None)
    if item is None:
        raise TakoError(f"{id_} no está compartido.")
    item["retirado"] = {"cuando": ahora(), "motivo": motivo}
    guardar_json(ctx.home / "compartido.json", doc)
    return f"{id_} retirado: ningún paquete nuevo lo trae"


def exigir_id(id_: str | None) -> str:
    if not id_:
        raise TakoError("falta el ID: `tako memoria index ID` o `purge ID`.")
    return id_
