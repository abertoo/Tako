"""Ledger caliente (tope) + jsonl frío. Desconocido no inventa consumo."""

from __future__ import annotations

from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.ledger import FUENTES, nueva_fila, por_fuente_de, texto_por_fuente
from takolib.modelo import AREAS
from takolib.store import tope
from takolib.util import ahora, append_jsonl, asegurar_bucket


FUENTE_MANUAL = "declarado_manual"


def fuente_manual() -> str:
    """Fuente de todo lo que entra por flags (`--in/--out`, `tokens add`): se declara, no se mide."""
    return FUENTE_MANUAL


def _sumar(bucket: dict, fila: dict) -> None:
    for campo in ("in", "out", "cache_read", "cache_creation", "total"):
        bucket[campo] = int(bucket.get(campo) or 0) + int(fila.get(campo) or 0)


def registrar(
    ctx: Ctx,
    exp: dict,
    tab: dict,
    area: str,
    nacimiento_id: str | None,
    entrada: int | None,
    salida: int | None,
    fuente: str,
    etapa: str | None = None,
    *,
    modelo: str | None = None,
    cache_read: int | None = None,
    cache_creation: int | None = None,
    discrepante: bool = False,
) -> dict:
    if area not in AREAS:
        raise TakoError(
            f"área inválida ({area}): {' | '.join(AREAS)}."
        )
    if fuente == "medido":
        raise TakoError(f"fuente medido ya no existe: {' | '.join(FUENTES)}. Lo autodeclarado es {FUENTE_MANUAL}.")
    if fuente not in FUENTES or fuente == "legacy":
        raise TakoError(f"fuente inválida ({fuente}): {' | '.join(f for f in FUENTES if f != 'legacy')}.")

    fila = nueva_fila(
        etapa=etapa if etapa is not None else exp.get("ciclo"),
        area=area,
        nacimiento_id=nacimiento_id,
        fuente=fuente,
        entrada=entrada,
        salida=salida,
        cache_read=cache_read,
        cache_creation=cache_creation,
        modelo=modelo,
        discrepante=discrepante,
    )
    ledger = exp["tokens"]["ledger"]
    ledger.append(fila)
    limite = int(tope(ctx, "ledger_caliente"))
    frio = ctx.home / "ledger" / f"{exp['id']}.ledger.jsonl"
    while len(ledger) > limite:
        vieja = ledger.pop(0)
        append_jsonl(frio, vieja)
    por_fuente_de(exp["tokens"], fila)
    tok_p = tab.setdefault("tokens_proyecto", {})
    por_fuente_de(tok_p, fila)

    if fuente != "desconocido":
        _sumar(exp["tokens"]["total"], fila)
        _sumar(asegurar_bucket(exp["tokens"]["por_area"], area), fila)
        total_p = tok_p.setdefault("total", {"in": 0, "out": 0, "total": 0})
        _sumar(total_p, fila)
        por_area = tok_p.setdefault("por_area", {})
        _sumar(asegurar_bucket(por_area, area), fila)
    else:
        asegurar_bucket(exp["tokens"]["por_area"], area)["desconocidos"] += 1
        por_area = tok_p.setdefault("por_area", {})
        asegurar_bucket(por_area, area)["desconocidos"] += 1
    return fila


def _txt(v: object) -> str:
    return "-" if v is None else str(v)


def texto_tokens(exp: dict) -> str:
    lineas = [exp["id"]]
    total = exp["tokens"]["total"]
    lineas.append(
        f"total in={total.get('in', 0)} out={total.get('out', 0)} total={total.get('total', 0)}"
    )
    lineas.extend(texto_por_fuente(exp["tokens"]))
    for area, bucket in (exp["tokens"].get("por_area") or {}).items():
        lineas.append(
            f"{area} in={bucket.get('in', 0)} out={bucket.get('out', 0)} "
            f"total={bucket.get('total', 0)} desconocidos={bucket.get('desconocidos', 0)}"
        )
    for fila in exp["tokens"].get("ledger") or []:
        lineas.append(
            f"{fila.get('cuando')} {fila.get('etapa') or '-'} {fila.get('area')} "
            f"{fila.get('nacimiento_id') or '-'} in={_txt(fila.get('in'))} out={_txt(fila.get('out'))} "
            f"fuente={fila.get('fuente')} modelo={fila.get('modelo') or '-'}"
            + (" DISCREPANTE" if fila.get("discrepante") else "")
        )
    return "\n".join(lineas)


def texto_proyecto(tab: dict) -> str:
    tok = tab.get("tokens_proyecto") or {}
    total = tok.get("total") or {}
    lineas = [
        "proyecto",
        f"total in={total.get('in', 0)} out={total.get('out', 0)} total={total.get('total', 0)}",
    ]
    lineas.extend(texto_por_fuente(tok))
    for area, bucket in (tok.get("por_area") or {}).items():
        lineas.append(
            f"{area} in={bucket.get('in', 0)} out={bucket.get('out', 0)} "
            f"total={bucket.get('total', 0)} desconocidos={bucket.get('desconocidos', 0)}"
        )
    return "\n".join(lineas)
