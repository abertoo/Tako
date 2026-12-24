"""Por qué existe un expediente: un Requirement sin cumplir, un Defect abierto o el pedido de la persona.

Sin causa declarada vale el pedido, y Tako crea el Requirement con los criterios que se acuerden. Con un Requirement o un Defect que ya
existe, el expediente se vincula a ese: no se crea otro ni se tocan sus textos. Una causa no puede estar en dos expedientes abiertos.
"""

from __future__ import annotations

import hashlib
import re

from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.util import ahora

TIPOS = {"requisito": "Requirement", "defecto": "Defect"}
_KEY = re.compile(r"[A-Z][A-Z0-9_]+-\d+")


def _campos(ctx: Ctx) -> list[str]:
    """Descripción y criterios de aceptación. Puede haber más de un campo con ese nombre: se miran todos."""
    from takolib import jira

    return ["description"] + sorted(c["id"] for c in jira.pedir("GET", "/rest/api/2/field") or [] if c.get("name") == jira.AC)


def revision(campos: dict, ids: list[str]) -> str:
    return hashlib.sha256("\0".join(" ".join(str(campos.get(i) or "").split()) for i in ids).encode("utf-8")).hexdigest()[:16]


def leer(ctx: Ctx, key: str) -> tuple[dict, str]:
    """(campos del issue, revisión de sus textos)."""
    from takolib import jira

    ids = _campos(ctx)
    f = (jira.pedir("GET", f"/rest/api/2/issue/{key}?fields=summary,status,issuetype,issuelinks,{','.join(ids)}") or {}).get("fields") or {}
    return f, revision(f, ids)


def texto_de(ctx: Ctx, f: dict) -> str:
    return "\n".join(str(f.get(i)).strip() for i in _campos(ctx) if f.get(i))


def keys(exp: dict) -> list[str]:
    return list((exp.get("causa") or {}).get("keys") or {})


def fijar(ctx: Ctx, exp: dict, tipo: str, key: str, compartida: str | None) -> str:
    """Comprueba la causa contra Jira y contra los demás expedientes. El caller guarda el expediente."""
    from takolib import jira, store
    from takolib.estados import TERMINALES

    if not _KEY.fullmatch(key):
        raise TakoError(f"{key} no es una clave de Jira.")
    previa = exp.get("causa") or {}
    if previa.get("keys") and previa.get("tipo") != tipo:
        raise TakoError(f"{exp['id']} ya nació de un {previa['tipo']}: un expediente tiene una sola clase de causa.")
    f, rev = leer(ctx, key)
    visto, estado = (f.get("issuetype") or {}).get("name"), (f.get("status") or {}).get("name") or ""
    if not jira.es_tipo(ctx, key, visto, TIPOS[tipo]):
        raise TakoError(f"{key} es {visto}, no {TIPOS[tipo]}.")
    categoria = ((f.get("status") or {}).get("statusCategory") or {}).get("key")
    if estado.lower() in jira.CERRADOS or categoria == "done":
        raise TakoError(f"{key} está {estado}: no hay nada pendiente ahí. Si volvió a fallar, primero se reabre en Jira.")
    otros = [e["id"] for e in store.listar_expedientes(ctx) if e["id"] != exp["id"] and e.get("estado") not in TERMINALES and key in keys(e)]
    propio = (exp.get("jira") or {}).get("key")
    for l in f.get("issuelinks") or []:
        o = l.get("outwardIssue") or l.get("inwardIssue") or {}
        of = o.get("fields") or {}
        cerrado = ((of.get("status") or {}).get("statusCategory") or {}).get("key") == "done" or \
            str((of.get("status") or {}).get("name") or "").lower() in jira.CERRADOS
        if o.get("key") != propio and not cerrado and jira.es_tipo(ctx, o.get("key"), (of.get("issuetype") or {}).get("name"), "Expediente"):
            otros.append(o["key"])
    if otros and not compartida:
        raise TakoError(f"{key} ya lo está resolviendo {', '.join(dict.fromkeys(otros))}. Seguí ese, o repetí con --compartida \"qué parte hace cada uno\".")
    c = exp.setdefault("causa", {"tipo": tipo, "keys": {}, "justificacion": ""})
    c.update(tipo=tipo, justificacion=c.get("justificacion") or str(f.get("summary") or ""))
    c.setdefault("keys", {})[key] = {"revision": rev, "desde": ahora(), **({"compartida": compartida} if otros else {})}
    cuerpo = texto_de(ctx, f)
    return f"{exp['id']} nace de {key} ({TIPOS[tipo]}, {estado}): {f.get('summary')}\n{cuerpo[:1500] or '(sin descripción ni criterios)'}"


def cambiadas(ctx: Ctx, exp: dict) -> list[tuple[str, str, str]]:
    """[(key, texto de ahora, revisión de ahora)] de las causas que alguien editó desde que se vincularon."""
    salida = []
    for key, dato in ((exp.get("causa") or {}).get("keys") or {}).items():
        f, rev = leer(ctx, key)
        if rev != dato.get("revision"):
            salida.append((key, texto_de(ctx, f), rev))
    return salida
