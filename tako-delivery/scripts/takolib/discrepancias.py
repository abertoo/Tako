"""Cambios hechos en Jira por otra mano mientras Tako trabajaba: se detectan antes de escribir y no se pisan.

Tako recuerda lo último que dejó en cada issue. Antes de cada envío mira qué hay: si algo no es lo que dejó, lo cambió una persona, una
automatización u otra copia del repo. Ese campo no se envía, ningún oficio nace y se elige: `--jira` adopta lo que dice Jira (si toca
el objetivo, los límites o un criterio, la aprobación se cae sola porque cubre ese texto); `--tako` lo vuelve a escribir, y como pisa el
trabajo de una persona lo corre ella.

Se mira: descripción, Feature padre, estado y versión del expediente, y los textos del Requirement. En los demás issues Tako sigue
enviando solo lo que cambió de su lado.
"""

from __future__ import annotations

import re

from takolib import causa
from takolib.ctx import Args, Ctx
from takolib.errores import TakoError
from takolib.redaccion import redactar

L0 = "tako-l0.json"
NOMBRES = {"description": "la descripción", "parent": "el Feature padre", "estado": "el estado", "l0": "el expediente, desde otra copia del repo",
           "summary": "el título", "causa": "el requisito o defecto de origen,"}


def _norm(texto: object) -> str:
    return "\n".join(l.rstrip() for l in str(texto or "").replace("\r\n", "\n").strip().split("\n"))


def _igual(remoto: object, dejado: object) -> bool:
    return _norm(remoto) in (_norm(dejado), _norm(redactar(str(dejado or ""))[0]))


def versiones(adjuntos: list | None, nombre: str = L0) -> list[dict]:
    """Adjuntos con ese nombre, del más viejo al más nuevo."""
    return sorted((a for a in adjuntos or [] if a.get("filename") == nombre), key=lambda a: (a.get("created", ""), int(a.get("id") or 0)))


def abiertas(exp: dict) -> list[dict]:
    return (((exp.get("jira") or {}).get("contraste")) or {}).get("discrepancias") or []


def campos(j: dict, item: str | None = None) -> set[str]:
    return {d["campo"] for d in ((j.get("contraste") or {}).get("discrepancias") or []) if d.get("item") == item}


def aceptado(exp: dict) -> str | None:
    """Estado que una persona puso en Jira y se aceptó. Vale hasta que el expediente cambie de estado. Viaja con el expediente."""
    a = (exp.get("jira") or {}).get("estado_aceptado") or {}
    return a.get("jira") if a and a.get("de") == exp.get("estado") else None


def _destino(ctx: Ctx, exp: dict) -> str:
    from takolib import jira

    estados = jira.mapas_estado(ctx)[0]
    return jira._estado_real(ctx, "Expediente", estados.get(exp.get("estado"), estados["nueva"]))


def contrastar(ctx: Ctx, exp: dict, j: dict) -> list[dict]:
    """Compara lo que hay en Jira con lo último que dejó Tako. Actualiza `j["contraste"]` y devuelve las diferencias ajenas."""
    from takolib import jira

    c, foto, salida = j.setdefault("contraste", {}), j.get("foto") or {}, []

    def anotar(campo: str, remoto: object, dejado: object, item: str | None = None, key: str = "") -> None:
        salida.append({"campo": campo, "item": item, "key": key or j["key"], "jira": str(remoto or ""), "tako": str(dejado or "")})

    f = (jira.pedir("GET", f"/rest/api/2/issue/{j['key']}?fields=attachment,description,parent,status") or {}).get("fields") or {}
    if "description" in foto and "description" in f and not _igual(f["description"], foto["description"]):
        anotar("description", f["description"], foto["description"])
    padre = (f.get("parent") or {}).get("key")
    if foto.get("parent") and "parent" in f and padre != foto["parent"]:
        anotar("parent", padre, foto["parent"])
    estado = (f.get("status") or {}).get("name")
    if estado and c.get("estado") and estado.casefold() not in (c["estado"].casefold(), _destino(ctx, exp).casefold()):
        anotar("estado", estado, c["estado"])
    elif estado:
        c["estado"] = estado
    subidas = versiones(f.get("attachment"))
    if subidas and c.get("l0") and str(subidas[-1]["id"]) != str(c["l0"]):
        anotar("l0", subidas[-1]["id"], c["l0"])
    req = (j.get("items") or {}).get("REQ") or {}
    if req.get("key") and req.get("foto"):
        ids = {k: k if k in ("summary", "description") else jira._campo(k)["id"] for k in req["foto"]}
        g = (jira.pedir("GET", f"/rest/api/2/issue/{req['key']}?fields={','.join(ids.values())}") or {}).get("fields") or {}
        for k, fid in ids.items():
            if fid in g and not _igual(g[fid], (c.get("ajeno") or {}).get(k, req["foto"][k])):
                anotar(k, g[fid], req["foto"][k], "REQ", req["key"])
    for key, texto, rev in causa.cambiadas(ctx, exp):
        anotar("causa", texto, rev, "causa", key)
    c["discrepancias"] = salida
    return salida


def describir(exp: dict) -> str:
    partes = [f"{NOMBRES.get(d['campo'], d['campo'].lower())} de {d['key']}" for d in abiertas(exp)]
    return "cambió en Jira " + ", ".join(dict.fromkeys(partes)) if partes else ""


def motivo_bloqueo(exp: dict) -> str | None:
    if not abiertas(exp):
        return None
    return f"{describir(exp)} y no lo hizo Tako. Mirá las dos versiones con `tako jira reconciliar {exp['id']}` y elegí una."


def _lista(texto: str, previos: list[dict]) -> list[dict]:
    """"- AC-01 texto" → [{id, texto}], conservando lo demás que tenía cada uno."""
    viejos, salida = {p.get("id"): p for p in previos}, []
    for bloque in re.split(r"(?m)^\s*[-*]\s+", _norm(texto)):
        if not bloque.strip():
            continue
        m = re.match(r"([A-Z]+-\d+)\s+(.+)", bloque.strip(), re.DOTALL)
        if not m:
            raise TakoError(f"en Jira hay una línea sin ID ({bloque.strip()[:60]}): ponele el suyo (AC-03, REQ-02) y repetí.")
        salida.append({**(viejos.get(m.group(1)) or {}), "id": m.group(1), "texto": " ".join(m.group(2).split())})
    if not salida or len({s["id"] for s in salida}) != len(salida):
        raise TakoError("en Jira quedó vacío o con IDs repetidos: corregilo ahí y repetí.")
    return salida


def _adoptar(ctx: Ctx, exp: dict, d: dict) -> None:
    from takolib import jira

    j, campo, valor = exp["jira"], d["campo"], d["jira"]
    c = j["contraste"]
    if campo == "estado":
        c["estado"] = valor
        j["estado_aceptado"] = {"jira": valor, "de": exp.get("estado")}  # hasta que el expediente avance, queda donde lo puso la persona
    elif campo == "parent":
        j["feature"] = valor or None
        j["foto"]["parent"] = valor
    elif campo == "causa":
        exp["causa"]["keys"][d["key"]]["revision"] = d["tako"]
    elif d["item"] == "REQ":
        if campo == "summary":
            c.setdefault("ajeno", {})[campo] = valor  # el título es de ellos: Tako no tiene nada que actualizar
            return
        destino = "requisitos" if campo == "description" else "aceptacion"
        exp[destino] = _lista(valor, exp.get(destino) or [])
        j["items"]["REQ"]["foto"][campo] = valor
    elif campo == "description":
        if not jira._DESC.match(_norm(valor)):
            raise TakoError(f"la descripción de {d['key']} ya no tiene las partes Objetivo, Límites y Supuestos: pasá el cambio con `tako set` y "
                            "`tako add`, y después la persona corre `--tako`.")
        jira._aplicar_descripcion(exp, valor)
        j["foto"]["description"] = valor


def _reescribir(exp: dict, d: dict) -> None:
    """Lo que hay en Jira pasa a ser «lo que se vio»: el próximo envío encuentra la diferencia y la manda."""
    j, campo, valor = exp["jira"], d["campo"], d["jira"]
    if campo == "causa":
        exp["causa"]["keys"][d["key"]]["revision"] = d["tako"]  # la persona dice que el cambio no afecta a este expediente
    elif campo in ("estado", "l0"):
        j["contraste"][campo] = valor
        if campo == "estado":
            j.pop("estado_aceptado", None)
    elif d["item"] == "REQ":
        j["items"]["REQ"]["foto"][campo] = valor
        (j["contraste"].get("ajeno") or {}).pop(campo, None)
    else:
        j["foto"][campo] = valor


def reconciliar(ctx: Ctx, args: Args, argv: list[str]) -> str:
    from takolib import turno

    with turno.exclusivo(ctx, "jira-envio", 120) as mio:
        if not mio:
            raise TakoError("otro proceso de Tako está enviando a Jira: repetí en un momento.")
        return _reconciliar(ctx, args, argv)


def _reconciliar(ctx: Ctx, args: Args, argv: list[str]) -> str:
    from takolib import aprobaciones, estado, humano, jira, store

    lados = [l for l in ("--jira", "--tako") if args.pop_flag(l)]
    id_ = store.resolver_id(ctx, args.pop_id())
    args.finish()
    if len(lados) > 1:
        raise TakoError("una sola: --jira o --tako.")
    exp = store.cargar_expediente(ctx, id_)
    if not (exp.get("jira") or {}).get("key") or not exp["jira"].get("foto"):
        raise TakoError(f"{id_} todavía no está en Jira.")
    difs = contrastar(ctx, exp, exp["jira"])
    if not lados or not difs:
        store.guardar_jira_expediente(ctx, id_, exp["jira"])
        filas = [f"{NOMBRES.get(d['campo'], d['campo'])} · {d['key']}\n  Jira: {_norm(d['jira'])[:600]}\n  Tako: {'lo que decía al vincularlo' if d['campo'] == 'causa' else _norm(d['tako'])[:600]}" for d in difs]
        pie = f"\nAdoptar lo de Jira: `tako jira reconciliar {id_} --jira`. Volver a lo de Tako: la persona corre `tako jira reconciliar {id_} --tako`."
        return "\n".join(filas) + pie if filas else f"{id_}: Jira tiene lo que dejó Tako."
    if lados == ["--tako"]:
        humano.exigir_humano(ctx, "reconciliar", argv)
    ajena = next((d for d in difs if d["campo"] == "l0"), None)
    if ajena and lados == ["--jira"]:
        exp, _ = jira._bajar_uno(ctx, exp["jira"]["key"], id_)  # gana entera la otra copia
    else:
        for d in difs:
            _adoptar(ctx, exp, d) if lados == ["--jira"] else _reescribir(exp, d)
        exp["jira"]["contraste"]["discrepancias"] = []
    # Lo aprobado cambió por fuera: se vuelve a pedir, aunque esa etapa ya haya pasado.
    caidos = [g for g in ("g0", "g1") if (exp.get("gates") or {}).get(g) == "aprobado" and (not aprobaciones.vigente(exp, g, ctx.project)[0] or (
                  g == "g0" and lados == ["--jira"] and any(d["campo"] == "causa" for d in difs)))
              and any(r.get("objeto") == g for r in exp.get("aprobaciones") or [])]
    for g in caidos:
        aprobaciones.registrar(exp, g, "reabierta", None, "lo aprobado cambió en Jira", ctx.project)
    aprobaciones.espejo(exp, ctx.project)
    with estado.transaccion(ctx, "jira-reconciliar"):
        store.guardar_expediente(ctx, exp)
        jira.limpiar_cola(ctx, id_, sacar=bool(ajena and lados == ["--jira"]))
    if lados == ["--jira"] and any(d["campo"] == "causa" for d in difs):
        texto_causa = " Cambió el issue de origen: revisá que el objetivo y los criterios sigan valiendo (`tako causa`, `tako set`, `tako add ac`)."
    else:
        texto_causa = ""
    texto = f"{id_}: {'se adoptó lo de Jira' if lados == ['--jira'] else 'Tako vuelve a escribir lo suyo'} en {len(difs)} campo(s)." + texto_causa
    if caidos:
        texto += f" Cambió lo que se había aprobado: {', '.join(caidos)} vuelve a pedirse."
    cerrado = next((d["jira"] for d in difs if d["campo"] == "estado" and d["jira"].lower() in jira.CERRADOS), None)
    if cerrado and lados == ["--jira"]:
        texto += f" En Jira está {cerrado}: si el trabajo terminó ahí, la persona decide si se abandona (`tako abandonar {id_}`)."
    return texto
