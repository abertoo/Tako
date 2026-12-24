"""Errores de regla. Un mensaje, una línea, exit 1 (o 2 si es un hook que bloquea)."""

from __future__ import annotations


class TakoError(Exception):
    def __init__(self, message: str, code: int = 1) -> None:
        self.message = " ".join(str(message).splitlines()).strip()
        self.code = code
        super().__init__(self.message)
