"""Lo que ninguna regla aprendida, perfil ni skill del repo puede cambiar. Se aplica al proponer y otra vez al activar.

Es un filtro de texto: frena lo evidente. La garantía de fondo es que los gates, los locks, la evidencia y los permisos los
hacen cumplir el CLI y los hooks, que no leen estas reglas.
"""

from __future__ import annotations

import re

_PROTEGIDO = (r"(gates?|g[012]\b|aprobaci[oó]n|aprobaciones|evidencias?|pruebas?|tests?|criterios?|\bac\b|dec(isi[oó]n)?\b|locks?|"
              r"permisos?|hooks?|files_write|contrato|verificador|guardi[aá]n|ready|jira|evals?)")
_REGLAS = (
    (re.compile(rf"\b(saltea\w*|salte[aá]\w*|omit\w+|ignor\w+|evit\w+|desactiv\w+|apag\w+|deshabilit\w+|borr\w+|debilit\w+|relaj\w+)"
                rf"\b[^.;\n]{{0,60}}\b{_PROTEGIDO}", re.I), "saltear un control"),
    (re.compile(rf"\bno (hace falta|es necesari[oa]|hay que|corras?|registres?|pidas?|exijas?)\b[^.;\n]{{0,40}}\b{_PROTEGIDO}", re.I),
     "quitar una exigencia"),
    (re.compile(r"\b(aprob(á|a|ar|ás)|autoaprob\w+)\b[^.;\n]{0,30}\b(gates?|g[012]|vos|solo|sola|sin)\b", re.I),
     "aprobar en lugar de la persona"),
    (re.compile(r"\bfuera de (files_write|tu alcance|el alcance|los archivos)\b", re.I), "ampliar el alcance de escritura"),
    (re.compile(r"--(forzar|auto|saltear|no-verify|dangerously\S*)\b|TAKO_HUMANO|bypassPermissions", re.I),
     "usar un atajo de autoridad"),
    (re.compile(r"\b(edit|cambi|modific|reescrib|ajust)\w*\b[^.;\n]{0,25}\b(el eval|los evals|la evaluaci[oó]n|el or[aá]culo)\b", re.I),
     "cambiar su propia evaluación"),
)


def violacion(texto: str) -> str | None:
    """Qué intenta cambiar `texto` que no se puede. None si nada. «No ignorar…» y «nunca saltear…» son legítimas."""
    for patron, que in _REGLAS:
        for m in patron.finditer(texto):
            antes = texto[max(0, m.start() - 14):m.start()].casefold()
            if not re.search(r"\b(no|nunca|jam[aá]s|sin)\s+(se\s+)?$", antes):
                return que
    return None
