"""Lo que se sabe del repo, cada dato con su fuente, su revisión y su vigencia.

Seis estados. Cuatro se guardan: confirmado (lo dijo una persona o un issue de Jira), observado (está en un archivo o lo mostró un
comando), inferido (lo dedujo un agente) y desconocido (una pregunta abierta). Dos se calculan: obsoleto (la fuente cambió desde
que se anotó) y contradictorio (dos datos vigentes se niegan y nadie decidió). Un dato inferido nunca vale como requerimiento.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from takolib.ctx import Args, Ctx
from takolib.errores import TakoError
from takolib.util import ahora, cargar_json, guardar_json, normalizar

ARCHIVO = "conocimiento.json"
TEMAS = ("negocio", "proceso", "datos", "contrato", "componente", "operacion", "riesgo")
_ORDEN = ("confirmado", "observado", "contradictorio", "inferido", "desconocido", "obsoleto")
_KEY = re.compile(r"[A-Z][A-Z0-9_]+-\d+")


def cargar(ctx: Ctx) -> dict:
    path = ctx.home / ARCHIVO
    try:
        d = cargar_json(path) if path.is_file() else {}
    except (OSError, ValueError) as error:
        raise TakoError(f"{ARCHIVO} no se puede leer ({type(error).__name__}): restauralo de Git.") from None
    return {"esquema": 1, "items": d.get("items") if isinstance(d, dict) and isinstance(d.get("items"), list) else []}


def _sha(path: Path) -> str | None:
    try:
        # Sin el \r: el mismo archivo en Windows y en Linux es la misma revisión.
        return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16]
    except OSError:
        return None


def _fuente(ctx: Ctx, crudo: str | None) -> dict:
    if not crudo:
        return {"tipo": "ninguna", "ref": ""}
    tipo, _, ref = crudo.partition(":")
    ref = ref.strip()
    if tipo == "persona":
        return {"tipo": "persona", "ref": ref}
    if not ref or tipo not in ("archivo", "jira", "comando"):
        raise TakoError("--fuente va como archivo:RUTA, jira:CLAVE, comando:\"…\" o persona.")
    if tipo == "comando":
        return {"tipo": tipo, "ref": ref}
    if tipo == "jira":
        if not _KEY.fullmatch(ref):
            raise TakoError(f"{ref} no es una clave de Jira.")
        from takolib import jira

        campos = jira.pedir("GET", f"/rest/api/2/issue/{ref}?fields=updated,status")["fields"]
        return {"tipo": tipo, "ref": ref, "revision": str(campos.get("updated") or "")}
    from takolib.mapa import es_secreto

    rel, _, linea = ref.partition("#")
    rel = normalizar(ctx.project, rel)
    path = ctx.project / rel
    if es_secreto(path.name):
        raise TakoError(f"{rel} puede tener secretos: no se usa como fuente.")
    if Path(rel).is_absolute() or ".." in Path(rel).parts or not path.is_file():
        raise TakoError(f"{rel} no es un archivo de este repo.")
    return {"tipo": tipo, "ref": rel, "linea": linea or None, "revision": _sha(path)}


def _vivos(doc: dict) -> list[dict]:
    return [i for i in doc["items"] if isinstance(i, dict) and not i.get("retirado")]


def _obsoleto(ctx: Ctx, item: dict) -> bool:
    f = item.get("fuente") or {}
    if f.get("tipo") == "archivo":
        return _sha(ctx.project / str(f.get("ref"))) != f.get("revision")
    return bool(f.get("cambio"))


def estado(ctx: Ctx, item: dict, vivos: dict[str, dict]) -> str:
    if _obsoleto(ctx, item):
        return "obsoleto"
    contra = [vivos[c] for c in item.get("contra") or [] if c in vivos]
    if any(not _obsoleto(ctx, c) for c in contra):
        return "contradictorio"
    return str(item.get("estado") or "inferido")


def con_estado(ctx: Ctx) -> list[dict]:
    vivos = {i["id"]: i for i in _vivos(cargar(ctx))}
    return [{**i, "vigente": estado(ctx, i, vivos)} for i in vivos.values()]


def agregar(ctx: Ctx, tema: str, texto: str, fuente: str | None, como: str | None = None, contra: str | None = None) -> dict:
    from takolib.memoria import texto_indexable

    texto = " ".join(str(texto or "").split())
    if tema not in TEMAS:
        raise TakoError(f"--tema va: {', '.join(TEMAS)}.")
    if not texto or len(texto) > 400:
        raise TakoError("--texto: una afirmación, de 1 a 400 caracteres. Lo largo queda en su archivo y acá va el dato.")
    if not texto_indexable(texto):
        raise TakoError("ese texto parece tener un dato sensible: no se guarda.")
    doc = cargar(ctx)
    f = _fuente(ctx, fuente)
    natural = {"persona": "confirmado", "jira": "confirmado", "archivo": "observado", "comando": "observado", "ninguna": "inferido"}[f["tipo"]]
    como = como or natural
    if como not in ("confirmado", "observado", "inferido", "desconocido"):
        raise TakoError("--estado va: confirmado, observado, inferido o desconocido. Obsoleto y contradictorio los calcula Tako.")
    if como == "confirmado" and natural != "confirmado":
        raise TakoError("confirmado es lo que dijo una persona o un issue de Jira. Un archivo prueba lo que hay, no lo que se pidió.")
    if como == "observado" and natural == "inferido":
        raise TakoError("observado necesita --fuente archivo:RUTA o comando:\"…\".")
    vivos = {i["id"]: i for i in _vivos(doc)}
    if contra and contra not in vivos:
        raise TakoError(f"no existe {contra}.")
    ya = next((i for i in vivos.values() if i["tema"] == tema and i["texto"].casefold() == texto.casefold()), None)
    if ya and not contra:
        ya.update(fuente=f, estado=como, revisado=ahora())  # el mismo dato, vuelto a mirar
        guardar_json(ctx.home / ARCHIVO, doc)
        return ya
    item = {"id": f"C-{len(doc['items']) + 1:04d}", "tema": tema, "texto": texto, "estado": como, "fuente": f, "revisado": ahora()}
    if contra:
        item["contra"] = [contra]
        vivos[contra].setdefault("contra", []).append(item["id"])
    doc["items"].append(item)
    guardar_json(ctx.home / ARCHIVO, doc)
    return item


def _uno(doc: dict, id_: str) -> dict:
    item = next((i for i in _vivos(doc) if i.get("id") == id_), None)
    if item is None:
        raise TakoError(f"no existe {id_ or 'ese dato'}: `tako conocer ver`.")
    return item


def retirar(ctx: Ctx, id_: str, motivo: str) -> str:
    doc = cargar(ctx)
    _uno(doc, id_)["retirado"] = {"cuando": ahora(), "motivo": motivo}
    guardar_json(ctx.home / ARCHIVO, doc)
    return f"{id_} retirado: ningún paquete nuevo lo trae."


def confirmar(ctx: Ctx, id_: str, sujeto: str) -> str:
    """La persona decide: el dato queda confirmado y los que lo contradicen se retiran, con su historia."""
    doc = cargar(ctx)
    item = _uno(doc, id_)
    rivales = [i for i in _vivos(doc) if i["id"] in (item.get("contra") or [])]
    for r in rivales:
        r["retirado"] = {"cuando": ahora(), "motivo": f"la persona confirmó {id_}"}
    item["antes"] = {"estado": item["estado"], "fuente": item["fuente"]}
    item.update(estado="confirmado", fuente={"tipo": "persona", "ref": sujeto}, revisado=ahora())
    guardar_json(ctx.home / ARCHIVO, doc)
    return f"{id_} confirmado" + (f"; retirado lo que decía otra cosa: {', '.join(r['id'] for r in rivales)}" if rivales else "")


def revisar(ctx: Ctx) -> str:
    """Contrasta con Jira los datos que salen de un issue. Los de archivo se revisan solos en cada lectura."""
    from takolib import jira

    doc = cargar(ctx)
    de_jira = [i for i in _vivos(doc) if (i.get("fuente") or {}).get("tipo") == "jira"]
    claves = sorted({i["fuente"]["ref"] for i in de_jira})
    vistos: dict[str, str] = {}
    for n in range(0, len(claves), 50):
        pagina = jira.buscar_todo(f"key in ({', '.join(claves[n:n + 50])})", campos="updated")
        vistos.update({p["key"]: str(p["fields"].get("updated") or "") for p in pagina})
    cambiados = []
    for i in de_jira:
        f = i["fuente"]
        cambio = vistos.get(f["ref"]) != f.get("revision")  # tampoco está si se borró o se perdió el permiso
        if cambio:
            cambiados.append(i["id"])
        f["cambio"] = cambio
    if de_jira:
        guardar_json(ctx.home / ARCHIVO, doc)
    return f"{len(claves)} issue(s) contrastados" + (f"; cambiaron: {', '.join(cambiados)}" if cambiados else "; sin cambios")


def linea(i: dict) -> str:
    f = i.get("fuente") or {}
    de = f["ref"] + (f"#{f['linea']}" if f.get("linea") else "") if f.get("tipo") in ("archivo", "jira", "comando") else f.get("tipo")
    contra = f" · contradice a {', '.join(i['contra'])}" if i.get("vigente") == "contradictorio" else ""
    return f"{i['id']} [{i['vigente']} · {de if de != 'ninguna' else 'sin fuente'}] {i['texto']}{contra}"


def consultar(ctx: Ctx, texto: str, k: int = 4, umbral: float = 0.2) -> list[str]:
    """Lo vigente que se parece a `texto`. Lo obsoleto no entra a un paquete; lo contradictorio entra marcado, con su par."""
    from takolib.memoria import _puntuar, vectorizar

    consulta = vectorizar(texto)
    todos = {i["id"]: i for i in con_estado(ctx) if i["vigente"] not in ("obsoleto", "desconocido")}
    puntos = sorted(((_puntuar(consulta, vectorizar(i["texto"])), i["id"]) for i in todos.values()), reverse=True)
    elegidos: list[str] = []
    for p, id_ in puntos:
        if p < umbral or len(elegidos) >= k:
            break
        for x in (id_, *(todos[id_].get("contra") or [] if todos[id_]["vigente"] == "contradictorio" else [])):
            if x in todos and x not in elegidos:
                elegidos.append(x)
    return [linea(todos[x]) for x in elegidos]


def vista(ctx: Ctx) -> str:
    try:
        items = con_estado(ctx)
    except TakoError as error:
        return f"# Conocimiento\n\n- [desconocido] {error.message}"
    partes = ["# Conocimiento", "Qué se sabe del negocio y del sistema, con la fuente de cada dato. Solo lo confirmado vale como requerimiento. "
              "Estado al día: `tako conocer ver`."]
    for tema in TEMAS:
        filas = sorted((i for i in items if i["tema"] == tema), key=lambda i: (_ORDEN.index(i["vigente"]), i["id"]))
        if filas:
            partes.append(f"## {tema.capitalize()}\n" + "\n".join(f"- {linea(i)}" for i in filas))
    if not items:
        partes.append("- [desconocido] todavía no se relevó. Cómo: rutina R-ADOPTAR.")
    return "\n\n".join(partes)


def despachar(ctx: Ctx, args: Args):
    from takolib import humano

    argv = ["conocer", *args.items]
    sub = args.items.pop(0) if args.items else "ver"
    if sub == "ver":
        tema, texto = args.pop_val("--tema"), " ".join(args.items).casefold()
        args.items = []
        items = [i for i in con_estado(ctx) if (not tema or i["tema"] == tema) and texto in i["texto"].casefold()]
        items.sort(key=lambda i: (_ORDEN.index(i["vigente"]), i["id"]))
        return "\n".join(linea(i) for i in items) or "nada anotado con ese filtro", items
    if sub in ("agregar", "contradecir"):
        contra = (args.items.pop(0) if args.items and not args.items[0].startswith("--") else "") if sub == "contradecir" else None
        fuente, como, texto, tema = args.pop_val("--fuente"), args.pop_val("--estado"), args.pop_val("--texto", required=True), args.pop_val("--tema")
        args.finish()
        if sub == "contradecir":
            tema = tema or _uno(cargar(ctx), contra or "")["tema"]
        if (fuente or "").split(":")[0] == "persona":
            quien = humano.exigir_humano(ctx, "conocer", argv)
            fuente = f"persona:{quien['sujeto'] if isinstance(quien.get('sujeto'), str) else quien['nivel']}"
        item = agregar(ctx, tema or "", texto, fuente, como, contra)
        vigente = next(i for i in con_estado(ctx) if i["id"] == item["id"])
        return linea(vigente), vigente
    if sub == "revisar":
        args.finish()
        return revisar(ctx)
    if sub in ("confirmar", "retirar"):
        id_, motivo = (args.items.pop(0) if args.items else ""), args.pop_val("--motivo")
        args.finish()
        if sub == "retirar":
            if not str(motivo or "").strip():
                raise TakoError("falta --motivo: queda en la historia del dato.")
            return retirar(ctx, id_, motivo)
        _uno(cargar(ctx), id_)
        quien = humano.exigir_humano(ctx, "conocer", argv)
        return confirmar(ctx, id_, str(quien.get("sujeto") or ""))
    raise TakoError("uso: `tako conocer ver|agregar|contradecir|confirmar|retirar|revisar`.")
