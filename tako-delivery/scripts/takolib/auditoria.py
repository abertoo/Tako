"""Registro append-only de denegaciones (ADV-09): delivery/.tako/denegaciones.jsonl.

Una línea JSON por denegación de un hook de autorización (exit 2), por rechazo de un comando que muta
(transición, gate, lock, unlock…) y por una acción forzada (`--forzar --motivo`). Es tamper-evidence, no
protección: el archivo se abre en modo append y se fsync-ea, y `pre_write`/`pre_bash` lo tratan como estado de
Tako, pero un intérprete con código en línea puede reescribirlo (LIMITE de SEC-01/02).

`registrar` nunca levanta: un fallo del registro no puede cambiar el código de salida del hook ni del comando.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from takolib.redaccion import redactar
from takolib.util import ahora

NOMBRE = "denegaciones.jsonl"
TOPE_MOTIVO = 500


def ruta(home: Path) -> Path:
    return home / ".tako" / NOMBRE


def hash_entrada(texto: object) -> str:
    return hashlib.sha256(str(texto or "").encode("utf-8", "replace")).hexdigest()


def registrar(
    home: Path | None,
    *,
    tipo: str = "denegacion",
    evento: str | None = None,
    comando: str | None = None,
    actor: str = "control",
    sesion: str | None = None,
    motivo: str = "",
    entrada: object = None,
) -> bool:
    """Agrega una línea. True si quedó escrita; False si no se pudo (y se anota en hooks.log, sin levantar)."""
    try:
        if home is None:
            return False
        # SEC-03: todo texto libre pasa por redactar antes de tocar el archivo (el hash de la entrada no es texto).
        linea = {
            "ts": ahora(),
            "tipo": tipo,
            "evento": evento and redactar(str(evento))[0],
            "comando": comando and redactar(str(comando))[0],
            "actor": redactar(actor or "control")[0],
            "sesion": sesion and redactar(str(sesion))[0] or None,
            "motivo": redactar(" ".join(str(motivo).split()))[0][:TOPE_MOTIVO],
            "hash_entrada": hash_entrada(entrada),
        }
        destino = ruta(home)
        destino.parent.mkdir(parents=True, exist_ok=True)
        datos = (json.dumps(linea, ensure_ascii=False) + "\n").encode("utf-8")
        fd = os.open(str(destino), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, datos)
            os.fsync(fd)
        finally:
            os.close(fd)
        return True
    except Exception as error:
        try:
            if home is not None:
                with (home / "hooks.log").open("a", encoding="utf-8") as fh:
                    fh.write(f"{ahora()} auditoria no pudo registrar: {type(error).__name__}: {error}\n")
        except Exception:
            pass
        return False


def leer(home: Path, ultimas: int | None = None) -> list[dict]:
    destino = ruta(home)
    if not destino.is_file():
        return []
    filas: list[dict] = []
    for linea in destino.read_text(encoding="utf-8", errors="replace").splitlines():
        if not linea.strip():
            continue
        try:
            dato = json.loads(linea)
        except ValueError:
            dato = {"ts": None, "tipo": "ilegible", "motivo": linea[:TOPE_MOTIVO]}
        filas.append(dato if isinstance(dato, dict) else {"tipo": "ilegible", "motivo": str(dato)[:TOPE_MOTIVO]})
    return filas[-ultimas:] if ultimas else filas


def texto(filas: list[dict]) -> str:
    if not filas:
        return "sin denegaciones registradas."
    salida = []
    for f in filas:
        donde = f.get("evento") or f.get("comando") or "-"
        salida.append(
            f"{f.get('ts') or '-'} {f.get('tipo') or '-'} {donde} actor={f.get('actor') or '-'} "
            f"sesion={f.get('sesion') or '-'} · {f.get('motivo') or ''}"
        )
    return "\n".join(salida)
