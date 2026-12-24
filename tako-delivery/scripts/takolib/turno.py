"""Un proceso a la vez para un trabajo largo del repo, sin tener tomado el lock del estado.

El lock es del sistema operativo (una base SQLite vacía, abierta en exclusiva): si el proceso muere, se suelta solo. Reentrante en el
mismo hilo.
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager

from takolib.ctx import Ctx

_MIOS = threading.local()


@contextmanager
def exclusivo(ctx: Ctx, nombre: str, espera: float = 0.0):
    """`with exclusivo(...) as mio`: mio es False si lo tiene otro y no lo soltó en `espera` segundos."""
    path = ctx.home / ".tako" / "turnos" / f"{nombre}.db"
    mios = _MIOS.__dict__.setdefault("rutas", set())
    if str(path) in mios:
        yield True
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=espera, isolation_level=None)
    try:
        try:
            conn.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError:
            yield False
            return
        mios.add(str(path))
        try:
            yield True
        finally:
            mios.discard(str(path))
    finally:
        conn.close()
