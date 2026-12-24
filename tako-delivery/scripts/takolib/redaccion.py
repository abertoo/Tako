"""Redacción de secretos (SEC-03). Solo librería estándar.

Todo texto que sale de Tako hacia Jira, hacia el registro de denegaciones o hacia un PAQUETE pasa por `redactar`.
Reemplaza cada secreto por `[REDACTADO:<tipo>]`. Los patrones cubren formas conocidas; no son un detector exhaustivo.

Reglas de solapamiento: cada patrón se busca sobre el texto original y gana el de mayor prioridad (orden de
`_PATRONES`). Un hallazgo que se pisa con uno ya aceptado se descarta. Así un JWT dentro de `Bearer` se informa
una sola vez, como bearer, y una clave dentro de `token=` se informa como su tipo, no como asignación.
Redactar dos veces da el mismo texto: el marcador nuevo no contiene nada que los patrones vuelvan a tomar.
"""

from __future__ import annotations

import re

_HEX64 = re.compile(r"[0-9a-fA-F]{64}")
_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")

# (tipo, patrón). El grupo "s", si existe, es el único tramo que se reemplaza; el resto se conserva.
_PATRONES: list[tuple[str, re.Pattern[str]]] = [
    ("clave_privada", re.compile(
        r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----[\s\S]*?-----END (?:[A-Z0-9]+ )*PRIVATE KEY-----")),
    ("url_con_credenciales", re.compile(
        r"[A-Za-z][A-Za-z0-9+.\-]*://(?P<s>(?!\[REDACTADO:)[^\s/@:]+:[^\s/@]+)(?=@)")),
    ("bearer", re.compile(r"\b[Bb]earer[ \t]+(?P<s>[A-Za-z0-9._~+/=\-]{20,})")),
    ("aws_access_key", re.compile(r"(?<![A-Za-z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Za-z0-9])")),
    ("github_token", re.compile(
        r"(?<![A-Za-z0-9_])(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})")),
    ("anthropic_key", re.compile(r"(?<![A-Za-z0-9])sk-ant-[A-Za-z0-9_\-]{20,}")),
    ("openai_key", re.compile(r"(?<![A-Za-z0-9])sk-(?:proj-)?(?!ant-)[A-Za-z0-9_\-]{20,}")),
    ("nvidia_key", re.compile(r"(?<![A-Za-z0-9])nvapi-[A-Za-z0-9_\-]{20,}")),
    ("jwt", re.compile(
        r"(?<![A-Za-z0-9_\-])eyJ[A-Za-z0-9_\-]{7,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")),
    ("asignacion", re.compile(
        r"[A-Za-z0-9_\-]*(?:password|passwd|secret|api_key|apikey|token|access_key)[A-Za-z0-9_\-]*"
        r"[\"']?[ \t]*[=:][ \t]*[\"']?(?!\[REDACTADO:)(?P<s>[^\s\"']{8,})",
        re.IGNORECASE)),
]


def _hallazgos(texto: str) -> list[tuple[int, int, str]]:
    """(inicio, fin, tipo) de cada secreto aceptado, en orden de aparición."""
    aceptados: list[tuple[int, int, str]] = []
    for tipo, patron in _PATRONES:
        for m in patron.finditer(texto):
            ini, fin = m.span("s") if "s" in patron.groupindex else m.span()
            if tipo == "asignacion" and (_HEX64.fullmatch(m.group("s")) or _UUID.fullmatch(m.group("s"))):
                continue  # hash o UUID: no es un secreto
            if any(ini < a_fin and a_ini < fin for a_ini, a_fin, _ in aceptados):
                continue
            aceptados.append((ini, fin, tipo))
    aceptados.sort()
    return aceptados


def redactar(texto: str) -> tuple[str, list[str]]:
    """Devuelve (texto sin secretos, tipos hallados en orden de aparición). Sin secretos, devuelve el mismo texto."""
    if not texto:
        return texto, []
    hallazgos = _hallazgos(texto)
    if not hallazgos:
        return texto, []
    partes: list[str] = []
    cursor = 0
    for ini, fin, tipo in hallazgos:
        partes.append(texto[cursor:ini])
        partes.append(f"[REDACTADO:{tipo}]")
        cursor = fin
    partes.append(texto[cursor:])
    return "".join(partes), [tipo for _, _, tipo in hallazgos]


def contiene_secreto(texto: str) -> bool:
    return bool(texto) and bool(_hallazgos(texto))
