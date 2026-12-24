"""Evidence Engine del Lab: campañas, hallazgos, niveles N0–N5, regresiones selladas y recorridos. Acá no decide ningún modelo.

N0 hipótesis · N1 observación · N2 con traza · N3 comprobado una vez por el código · N4 se repite en al menos 2 de 3 mundos restaurados · N5 hay
una prueba permanente, aceptada por otro, que pasa contra lo corregido y falla contra el build que tenía el defecto.

Un N4 vuelve a construcción solo si viola algo acordado: un criterio (AC), una regla de experiencia (F1 a F3), un invariante (INV) o
accesibilidad (WCAG). Lo que se repite pero no viola nada es una pregunta de producto, no un defecto.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import tarfile
from pathlib import Path

from takolib import lab_gateway as gw, lab_mundo as mundo
from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.util import ahora, cargar_json, guardar_json

TIPOS = ("defecto", "friccion", "a11y", "consistencia", "observacion")
RESULTADOS = ("completo", "completo-con-friccion", "abandonado", "bloqueado", "presupuesto")
FUENTE = re.compile(r"AC-\d+|F[1-3]|INV-\d+|WCAG-[a-z0-9.-]+")
REPETICIONES, MINIMO = 3, 2

# lente: (perfil, acceso, qué busca)
LENTES = {
    "usuario-principal": ("lab-usuario", "ciego", "Sos la persona del perfil y querés lograr tu objetivo, como lo harías un día cualquiera."),
    "explorador": ("lab-usuario", "ciego", "Lográ el objetivo una vez y después probá caminos que una persona real tomaría por error: volver atrás, repetir, datos raros, cancelar a mitad."),
    "primer-uso": ("lab-usuario", "ciego", "Es la primera vez que ves este sistema y nadie te explicó nada. Anotá cada momento en que no sabés qué hacer."),
    "segundo-perfil": ("lab-usuario", "ciego", "Sos la otra persona que usa el sistema, con otras costumbres."),
    "a11y": ("lab-a11y", "ciego", "Usalo solo con el teclado (acción `tecla`) y con lo que leería un lector de pantalla: roles y nombres. Un campo que solo tiene placeholder no tiene rótulo."),
    "funcional": ("lab-funcional", "contratos", "Recorré los criterios de a uno, con sus bordes: vacío, límite, repetido, inválido."),
    "critico": ("lab-critico", "contratos", "Juzgá la experiencia que muestran las trazas de las otras lentes. Tus hallazgos son opiniones: N0 o N1."),
}
CIEGAS = {l for l, (_, a, _) in LENTES.items() if a == "ciego"}

CAMPANAS = {
    "C1": {"lentes": ["usuario-principal", "explorador"], "a11y": True, "tokens": 1_500_000, "pasos": 40},
    "C2": {"lentes": ["usuario-principal", "explorador", "primer-uso", "segundo-perfil", "funcional", "critico"], "a11y": True, "tokens": 5_000_000, "pasos": 60},
    "C3": {"lentes": ["usuario-principal", "explorador", "primer-uso", "segundo-perfil", "funcional", "critico"], "a11y": True, "tokens": 8_000_000, "pasos": 80},
}
OPCIONALES = {"primer-uso", "segundo-perfil", "critico"}


def nivel_campana(exp: dict, minima: str = "C0") -> str:
    """C0 a C3 desde la máscara que ya existe. No se le pide ningún dato nuevo a nadie."""
    op, tam = str(exp.get("operacion") or ""), exp.get("tamano")
    if op == "build-mvp":
        n = "C3"
    elif op not in ("add-feature", "change-feature"):
        n = "C0"
    else:
        n = "C1" if tam in ("trivial", "chica") else "C2"
        if exp.get("guardian_trigger"):
            n = "C3"
    return max(n, minima)


# --- población y escenarios -----------------------------------------------------------------------

_DEMOGRAFIA = re.compile(r"(?i)\b(edad|años|joven\w*|adult\w* mayor\w*|anciano?s?|abuel\w*|jubilad\w*|mujer\w*|hombre\w*|var[oó]n\w*|g[eé]nero|femenin\w*|masculin\w*|"
                         r"nacionalidad|raza|etnia|religi[oó]n)\b")


def poblacion(ctx: Ctx) -> dict[str, dict]:
    path = mundo.raiz(ctx) / "poblacion.json"
    if not path.is_file():
        return {}
    try:
        perfiles = cargar_json(path)["perfiles"]
    except (OSError, ValueError, KeyError, TypeError):
        raise TakoError("poblacion.json no se puede leer: {\"perfiles\": [...]}") from None
    return {p["id"]: p for p in map(validar_perfil, perfiles)}


def validar_perfil(p: object) -> dict:
    if not isinstance(p, dict) or not re.fullmatch(r"P-\d{2}", str(p.get("id") or "")):
        raise TakoError("población: cada perfil lleva `id` P-NN.")
    pr = p.get("procedencia") or {}
    if pr.get("nivel") not in ("observado", "declarado", "supuesto") or not pr.get("fuente"):
        raise TakoError(f"población {p['id']}: falta `procedencia` con nivel (observado, declarado o supuesto) y fuente.")
    if not p.get("conocimiento") or not p.get("comportamiento"):
        raise TakoError(f"población {p['id']}: falta `conocimiento` o `comportamiento`.")
    conducta = " ".join(str(p.get(k) or "") for k in ("comportamiento", "conocimiento", "errores", "restricciones"))
    if pr["nivel"] == "supuesto" and (m := _DEMOGRAFIA.search(conducta)):
        raise TakoError(f"población {p['id']}: la conducta sale de «{m.group(0)}» sin una fuente que lo sostenga. Describí lo que hace y sabe, no quién es.")
    return p


def validar_escenario(e: object) -> dict:
    if not isinstance(e, dict) or not re.fullmatch(r"ES-\d{2}", str(e.get("id") or "")):
        raise TakoError("escenarios: cada uno lleva `id` ES-NN.")
    if e.get("clase") not in ("obligatorio", "derivado") or not str(e.get("objetivo") or "").strip():
        raise TakoError(f"{e['id']}: falta `clase` (obligatorio o derivado) u `objetivo`, en palabras de quien usa el sistema.")
    if e.get("fuente") and not FUENTE.fullmatch(str(e["fuente"])):
        raise TakoError(f"{e['id']}: `fuente` es un AC, F1 a F3, INV-NN o WCAG-…; sin fuente, lo que falle es una pregunta de producto.")
    if e["clase"] == "obligatorio" and not e.get("fuente"):
        raise TakoError(f"{e['id']}: un escenario obligatorio sale de algo acordado: poné su `fuente`.")
    e["oraculo"] = [gw.validar_comprobacion(c) for c in e.get("oraculo") or []]
    return e


def escenarios(ctx: Ctx, exp_id: str) -> list[dict]:
    path = mundo.raiz(ctx) / "escenarios" / f"{exp_id}.json"
    if not path.is_file():
        return []
    try:
        lista = cargar_json(path)["escenarios"]
    except (OSError, ValueError, KeyError, TypeError):
        raise TakoError(f"escenarios/{exp_id}.json no se puede leer: {{\"escenarios\": [...]}}") from None
    return [validar_escenario(e) for e in lista]


# --- campaña --------------------------------------------------------------------------------------

def carpeta(ctx: Ctx, cp: str) -> Path:
    if not re.fullmatch(r"CP-\d{3}", cp or ""):
        raise TakoError("falta la campaña (CP-NNN): `tako lab estado`.")
    return mundo.raiz(ctx) / "campanas" / cp


def cargar(ctx: Ctx, cp: str) -> dict:
    try:
        return cargar_json(carpeta(ctx, cp) / "campana.json")
    except (OSError, ValueError):
        raise TakoError(f"no existe la campaña {cp}.") from None


def cambiar(ctx: Ctx, cp: str, cambio) -> dict:
    """Lee, cambia y guarda con el turno de la campaña: las lentes corren en paralelo, cada una en su proceso."""
    from takolib import turno

    with turno.exclusivo(ctx, f"lab-{cp}", 30) as mio:
        if not mio:
            raise TakoError(f"{cp} está ocupada: repetí.")
        d = cargar(ctx, cp)
        r = cambio(d)
        guardar_json(carpeta(ctx, cp) / "campana.json", d)
        return d if r is None else r


def planear(ctx: Ctx, exp: dict, minima: str = "C0", solo: set[str] | None = None) -> dict:
    """Arma la campaña del expediente con los mundos y escenarios que haya. Lo que falta se dice; no bloquea (TXL-01)."""
    ids = mundo.listar(ctx)
    mundos = [mundo.cargar(ctx, i) for i in ids]
    nivel = nivel_campana(exp, minima)
    base = {"esquema": 1, "expediente": exp["id"], "nivel": nivel, "creada": ahora(), "lentes": [], "hallazgos": [], "estado": "planeada", "avisos": []}
    if nivel == "C0":
        return base | {"estado": "no aplica", "avisos": ["por la operación y el tamaño no corre una campaña; las regresiones selladas sí (`tako lab regresion`)"]}
    if not mundos:
        return base | {"estado": "sin mundo", "avisos": ["ENSAYO AUSENTE: no hay un mundo declarado. No bloquea; el pasaporte lo dice. Crear uno: `tako lab init`"]}
    c, esc, pob = CAMPANAS[nivel], escenarios(ctx, exp["id"]), poblacion(ctx)
    if not esc:
        base["avisos"].append("no hay escenarios escritos: se ensaya el objetivo del expediente, sin oráculo declarado")
        esc = [{"id": "ES-00", "clase": "obligatorio", "fuente": next((a["id"] for a in exp.get("aceptacion") or []), None),
                "objetivo": exp.get("objetivo") or exp.get("objetivo_unico") or exp.get("titulo"), "oraculo": []}]
    if nivel >= "C2" and not any(e["oraculo"] for e in esc):
        base["avisos"].append("ningún escenario tiene oráculo: un defecto que el sistema no muestra solo lo puede ver la lente oráculo")
    lentes = list(c["lentes"]) + (["a11y"] if c["a11y"] and any(m["adaptador"] == "web" for m in mundos) else [])
    if solo:  # vuelta de una corrección: se repiten las lentes que vieron el problema y la principal
        lentes = [l for l in lentes if l in solo or l == "usuario-principal"]
        base["avisos"].append(f"vuelta de una corrección: se repiten {', '.join(lentes)}")
    personas, orden = list(pob.values()), {"segundo-perfil": 1}
    for l in lentes:
        e = esc[len(base["lentes"]) % len(esc)] if l in ("explorador", "funcional", "segundo-perfil") else esc[0]
        m = next((x for x in mundos if x["id"] == e.get("mundo")), mundos[0] if l != "a11y" else next(x for x in mundos if x["adaptador"] == "web"))
        p = next((x for x in personas if x["id"] == e.get("perfil")), personas[min(orden.get(l, 0), len(personas) - 1)] if personas else None)
        base["lentes"].append({"lente": l, "perfil": LENTES[l][0], "escenario": e, "mundo": m["id"], "persona": p, "opcional": l in OPCIONALES,
                               "pasos": c["pasos"], "estado": "pendiente"})
    n = 1 + max((int(p.name[3:]) for p in (mundo.raiz(ctx) / "campanas").glob("CP-[0-9][0-9][0-9]")), default=0)
    base |= {"id": f"CP-{n:03d}", "tope_tokens": c["tokens"], "builds": f"CP-{n:03d}.tar.gz"}
    carpeta(ctx, base["id"]).mkdir(parents=True)
    guardar_build(ctx, base["id"])
    guardar_json(carpeta(ctx, base["id"]) / "campana.json", base)
    return base


def _build(ctx: Ctx, cp: str) -> Path:
    return mundo.temporal(ctx) / "builds" / f"{cp}.tar.gz"


def guardar_build(ctx: Ctx, cp: str) -> None:
    """El proyecto tal como se ensayó, aunque no esté commiteado. Contra esto tiene que fallar la regresión de lo que se encuentre."""
    destino = _build(ctx, cp)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(destino, "w:gz") as tar:
        for rel in mundo._archivos(ctx.project, ctx.home.name):
            if (ctx.project / rel).is_file() and not (ctx.project / rel).is_symlink():
                tar.add(ctx.project / rel, arcname=rel, recursive=False)


def abrir_build(ctx: Ctx, cp: str, destino: Path) -> Path:
    if not _build(ctx, cp).is_file():
        raise TakoError(f"no está el build de {cp} en esta máquina: sin él no se puede validar una regresión.")
    with tarfile.open(_build(ctx, cp)) as tar:
        for x in tar.getmembers():
            if x.isfile() and not Path(x.name).is_absolute() and ".." not in Path(x.name).parts:
                (destino / x.name).parent.mkdir(parents=True, exist_ok=True)
                (destino / x.name).write_bytes(tar.extractfile(x).read())
    return destino


# --- hallazgos ------------------------------------------------------------------------------------

def _lente(d: dict, nombre: str) -> dict:
    l = next((x for x in d["lentes"] if x["lente"] == nombre), None)
    if l is None:
        raise TakoError(f"{d['id']} no tiene la lente {nombre}.")
    return l


def anotar(ctx: Ctx, cp: str, lente: str, *, tipo: str, esperado: str, observado: str, desde: int | None, hasta: int | None,
           comprobacion: dict | None = None, viola: str | None = None, origen: str = "agente") -> dict:
    """Suma un hallazgo. Con un tramo real de la traza es N2; sin él, una observación (N1); de una lente sin mundo, opinión (N0)."""
    if tipo not in TIPOS:
        raise TakoError(f"`tipo` va: {', '.join(TIPOS)}.")
    if not esperado.strip() or not observado.strip():
        raise TakoError("un hallazgo dice qué se esperaba y qué pasó.")
    if viola and not FUENTE.fullmatch(viola):
        raise TakoError("`viola` es un AC, F1 a F3, INV-NN o WCAG-….")
    if comprobacion:
        gw.validar_comprobacion(comprobacion)
    n = {e["n"] for e in gw.leer_traza(carpeta(ctx, cp) / lente / "traza.jsonl")}
    tramo = isinstance(desde, int) and isinstance(hasta, int) and desde <= hasta and {desde, hasta} <= n

    def sumar(d: dict) -> dict:
        l = _lente(d, lente)
        nivel = "N0" if lente == "critico" else "N2" if tramo and not l.get("contaminada") else "N1"
        h = {"id": f"H-{len(d['hallazgos']) + 1:02d}", "nivel": nivel, "tipo": tipo, "lentes": [lente], "esperado": esperado.strip()[:600],
             "observado": observado.strip()[:600], "traza": [desde, hasta] if tramo else None, "comprobacion": comprobacion, "viola": viola,
             "escenario": l["escenario"]["id"], "origen": origen, "repeticiones": [], "estado": "abierto", "cuando": ahora()}
        d["hallazgos"].append(h)
        return h

    return cambiar(ctx, cp, sumar)


def hallazgo(d: dict, id_: str) -> dict:
    h = next((x for x in d["hallazgos"] if x["id"] == id_), None)
    if h is None:
        raise TakoError(f"{d['id']} no tiene {id_}.")
    return h


def unir(ctx: Ctx, cp: str, queda: str, otro: str) -> dict:
    """Dos lentes vieron lo mismo. Coincidir sube la prioridad, no el nivel."""
    def cambio(d: dict) -> dict:
        a, b = hallazgo(d, queda), hallazgo(d, otro)
        if a is b:
            raise TakoError("son el mismo.")
        a["lentes"] = list(dict.fromkeys(a["lentes"] + b["lentes"]))
        b.update(estado="duplicado", de=queda)
        return a

    return cambiar(ctx, cp, cambio)


def repetir(ctx: Ctx, cp: str, id_: str, comprobacion: dict | None = None, viola: str | None = None, veces: int = REPETICIONES) -> dict:
    """Repite los pasos en `veces` mundos restaurados y mira si la comprobación falla. Es lo único que sube a N3 y N4."""
    d = cargar(ctx, cp)
    h = hallazgo(d, id_)
    comp = comprobacion or h.get("comprobacion")
    viola = viola or h.get("viola")
    if viola and not FUENTE.fullmatch(viola):
        raise TakoError("`viola` es un AC, F1 a F3, INV-NN o WCAG-….")
    if not h.get("traza"):
        raise TakoError(f"{id_} es {h['nivel']}: no tiene un tramo de traza que se pueda repetir.")
    if not comp:
        raise TakoError(f"{id_} no tiene comprobación: decí qué tiene que cumplirse (consulta, texto, consola o axe).")
    gw.validar_comprobacion(comp)
    lente = _lente(d, h["lentes"][0])
    pasos = gw.codigos(gw.leer_traza(carpeta(ctx, cp) / lente["lente"] / "traza.jsonl"), h["traza"][1])
    if not pasos:
        raise TakoError(f"{id_}: en ese tramo no hay ninguna acción para repetir.")
    destino = mundo.temporal(ctx) / "fuente" / f"{cp}-{id_}"
    if destino.exists():
        mundo._borrar(destino)
    destino.mkdir(parents=True)
    filas = []
    try:
        with mundo.abrir(ctx, mundo.cargar(ctx, lente["mundo"]), abrir_build(ctx, cp, destino)) as c:
            for i in range(max(1, min(veces, 10))):
                sitio = carpeta(ctx, cp) / "repeticiones" / f"{id_}-{len(h['repeticiones']) + i + 1}"
                r = gw.repetir(ctx, c, sitio, pasos, [comp], {"campana": cp, "lente": f"repeticion-{id_}", "perfil": "-"})
                falla = r["completo"] and not r["resultados"][0]["ok"]
                filas.append({"falla": falla, "completo": r["completo"], "mundo": c.nombre, "real": r["resultados"][0]["real"] if r["completo"] else r["motivo"],
                              "digest_traza": hashlib.sha256((sitio / "traza.jsonl").read_bytes()).hexdigest()[:16]})
    finally:
        mundo._borrar(destino)

    def cambio(d: dict) -> dict:
        h = hallazgo(d, id_)
        h.update(comprobacion=comp, viola=viola)
        h["repeticiones"] += filas
        fallas, completas = sum(f["falla"] for f in filas), sum(f["completo"] for f in filas)
        if h["tipo"] == "friccion" and not viola:
            h["nota"] = "una fricción sin algo acordado que viole no pasa de N2: otra persona quizá lo habría logrado"
        elif len(filas) >= REPETICIONES and fallas * REPETICIONES >= MINIMO * len(filas):
            h["nivel"] = "N4"
        elif fallas:
            h["nivel"] = "N3"
        else:
            h["nota"] = "no se repitió" if completas else "los pasos no se pudieron repetir"
            if completas:
                h["estado"] = "no se confirma"
        return h

    return cambiar(ctx, cp, cambio)


def es_bloqueante(h: dict) -> bool:
    return h["nivel"] == "N4" and bool(h.get("viola")) and h["estado"] == "abierto"


def es_pregunta(h: dict) -> bool:
    """Se comprobó, pero no contradice nada acordado (P4)."""
    return h["nivel"] in ("N3", "N4") and not h.get("viola") and h["estado"] == "abierto"


def cerrar_lente(ctx: Ctx, cp: str, lente: str, resultado: str, final: dict, contaminada: str | None = None) -> dict:
    """Al terminar: corre los oráculos del escenario, suma lo que midió axe y ubica el resultado en la matriz de dos oráculos."""
    if resultado not in RESULTADOS:
        raise TakoError(f"RESULTADO va: {', '.join(RESULTADOS)}.")
    d = cargar(ctx, cp)
    l = _lente(d, lente)
    traza = gw.leer_traza(carpeta(ctx, cp) / lente / "traza.jsonl")
    ultimo = max((e["n"] for e in traza if e["codigo"]), default=None)
    oraculo = final.get("oraculo") or []
    sistema = None if not oraculo else all(o["ok"] for o in oraculo)
    logro = resultado.startswith("completo")
    cuadrante = None if sistema is None else {(True, True): "exito", (True, False): "defecto-silencioso", (False, True): "defecto-experiencia",
                                               (False, False): "defecto-funcional"}[(logro, sistema)]

    def cambio(d: dict) -> None:
        x = _lente(d, lente)
        x.update(estado="terminada", resultado=resultado, cuadrante=cuadrante, recorrido=recorrido(traza), hasta=ahora())
        if contaminada:
            x["contaminada"] = contaminada
            for h in d["hallazgos"]:
                if h["lentes"][0] == lente and h["nivel"] > "N1":
                    h.update(nivel="N1", nota=f"lente contaminada: {contaminada}")

    cambiar(ctx, cp, cambio)
    if logro or ultimo:  # solo cuenta el oráculo si la persona llegó a hacer algo
        for o in oraculo:
            if not o["ok"] and logro:
                h = anotar(ctx, cp, lente, tipo="defecto", esperado=f"el sistema queda como dice el escenario: {json.dumps(o['comprobacion'], ensure_ascii=False)[:300]}",
                           observado=f"quedó: {o['real'][:300]}", desde=traza[0]["n"] if traza else None, hasta=ultimo, comprobacion=o["comprobacion"],
                           viola=l["escenario"].get("fuente"), origen="oraculo")
                cambiar(ctx, cp, lambda d, i=h["id"]: hallazgo(d, i).update(nivel="N1" if contaminada else "N3"))
    for v in final.get("axe") or []:
        ya = next((h for h in cargar(ctx, cp)["hallazgos"] if (h.get("comprobacion") or {}).get("regla") == v["regla"]), None)
        if ya:
            cambiar(ctx, cp, lambda d, i=ya["id"]: hallazgo(d, i).update(lentes=list(dict.fromkeys(hallazgo(d, i)["lentes"] + [lente]))))
            continue
        h = anotar(ctx, cp, lente, tipo="a11y", esperado=v["ayuda"], observado=f"{v['impacto']}: {', '.join(v['donde'])}", desde=traza[0]["n"], hasta=ultimo or traza[-1]["n"],
                   comprobacion={"tipo": "axe", "regla": v["regla"]}, viola=f"WCAG-{v['regla']}", origen="axe")
        cambiar(ctx, cp, lambda d, i=h["id"]: hallazgo(d, i).update(nivel="N3"))
    return cargar(ctx, cp)


def saturada(d: dict, k: int = 2) -> bool:
    """Las últimas k lentes terminadas no trajeron ningún hallazgo que no estuviera."""
    fin = sorted((l for l in d["lentes"] if l["estado"] == "terminada"), key=lambda l: l["hasta"])[-k:]
    unicos = {h["lentes"][0] for h in d["hallazgos"] if h["estado"] != "duplicado" and h["nivel"] != "N0"}
    return len(fin) == k and not any(l["lente"] in unicos for l in fin)


# --- recorrido ------------------------------------------------------------------------------------

def recorrido(traza: list[dict]) -> dict:
    acciones = [e for e in traza if e["op"] in ("Interact", "Navigate")]
    hechas = [e["codigo"] for e in acciones if e["codigo"]]
    return {"acciones": len(acciones), "hechas": len(hechas), "errores": sum(bool(e["error"]) for e in acciones),
            "denegadas": sum(bool(e["denegado"]) for e in acciones), "reintentos": sum(a == b for a, b in zip(hechas, hechas[1:])),
            "observaciones": sum(e["op"] == "Observe" for e in traza)}


def comparar_recorridos(ctx: Ctx, antes: str, despues: str) -> list[dict]:
    """Mismo tipo de lente, mundo y persona en dos campañas. Si cambió alguno de los tres, no es comparable y se dice."""
    a, b = ({l["lente"]: l for l in cargar(ctx, cp)["lentes"] if l.get("recorrido")} for cp in (antes, despues))
    salida = []
    for n in sorted(set(a) & set(b)):
        def firma(l: dict) -> tuple:
            return l["mundo"], (l.get("persona") or {}).get("id"), (l.get("persona") or {}).get("revision"), l["escenario"]["id"]

        salida.append({"lente": n, "comparable": firma(a[n]) == firma(b[n]),
                       "cambio": {k: [a[n]["recorrido"][k], b[n]["recorrido"][k]] for k in a[n]["recorrido"] if a[n]["recorrido"][k] != b[n]["recorrido"].get(k)}})
    return salida


# --- regresiones ----------------------------------------------------------------------------------

def _sellos(ctx: Ctx) -> dict:
    try:
        return cargar_json(mundo.raiz(ctx) / "sellos.json")
    except (OSError, ValueError):
        return {}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def proponer_regresion(ctx: Ctx, cp: str, id_: str, pasos: list[int] | None, comprobaciones: list[dict], titulo: str, autor: str) -> dict:
    """Prueba permanente de un N4. Se valida sola: pasa contra el proyecto de hoy y falla contra el build que tenía el defecto (TXL-14)."""
    d = cargar(ctx, cp)
    h = hallazgo(d, id_)
    if h["nivel"] != "N4":
        raise TakoError(f"{id_} es {h['nivel']}: una regresión se escribe de un N4.")
    comps = [gw.validar_comprobacion(c) for c in comprobaciones]
    if h["comprobacion"] not in comps:
        raise TakoError(f"la prueba tiene que conservar la comprobación que encontró el defecto: {json.dumps(h['comprobacion'], ensure_ascii=False)}")
    lente = _lente(d, h["lentes"][0])
    traza = [e for e in gw.leer_traza(carpeta(ctx, cp) / lente["lente"] / "traza.jsonl") if e["codigo"] and e["n"] <= h["traza"][1]]
    elegidos = [e["codigo"] for e in traza if pasos is None or e["n"] in pasos]
    if not elegidos or (pasos and not set(pasos) <= {e["n"] for e in traza}):
        raise TakoError(f"`pasos` son números de la traza con acción: {', '.join(str(e['n']) for e in traza)}.")
    m = mundo.cargar(ctx, lente["mundo"])
    prueba = {"esquema": 1, "id": f"RG-{cp[3:]}-{id_[2:]}", "titulo": titulo.strip()[:160] or h["esperado"][:160], "hallazgo": f"{cp}/{id_}",
              "expediente": d["expediente"], "viola": h.get("viola"), "mundo": m["id"], "mundo_revision": m["revision"], "pasos": elegidos, "comprobaciones": comps}
    hoy = _validar_contra(ctx, prueba, None)
    antes = _validar_contra(ctx, prueba, cp)
    if not hoy["pasa"]:
        raise TakoError(f"la prueba no pasa contra el proyecto de hoy: {hoy['motivo']}. Si el defecto sigue, primero se corrige.")
    if antes["pasa"]:
        raise TakoError("la prueba pasa también contra el build que tenía el defecto: no lo detecta. Falta un paso o una comprobación.")
    if not antes["completo"]:
        raise TakoError(f"contra el build con el defecto no llega a la comprobación ({antes['motivo']}): falla por un paso que ahí no existe y no porque detecte el "
                        "defecto. Cortá los pasos justo antes y comprobá en ese punto.")
    prueba["validacion"] = {"cuando": ahora(), "hoy": "pasa", "build_con_defecto": antes["motivo"][:300], "propuso": autor}
    destino = mundo.raiz(ctx) / "regresion" / "propuestas" / f"{prueba['id']}.json"
    guardar_json(destino, prueba)
    return prueba


def sigue(ctx: Ctx, cp: str, id_: str) -> str | None:
    """Si el defecto todavía se ve en el proyecto de hoy, lo que se ve. Sin modelos: son los mismos pasos. Si la corrección cambió el
    camino (ahora pide confirmar), los pasos viejos no llegan al final y no se sabe: lo resuelve quien escribe la prueba."""
    d = cargar(ctx, cp)
    h = hallazgo(d, id_)
    if h["nivel"] != "N4" or not h.get("comprobacion"):
        raise TakoError(f"{id_} es {h['nivel']}: una regresión se escribe de un N4.")
    l = _lente(d, h["lentes"][0])
    pasos = gw.codigos(gw.leer_traza(carpeta(ctx, cp) / l["lente"] / "traza.jsonl"), h["traza"][1])
    r = _validar_contra(ctx, {"id": f"{cp}-{id_}", "mundo": l["mundo"], "pasos": pasos, "comprobaciones": [h["comprobacion"]]}, None)
    return r["motivo"] if r["completo"] and not r["pasa"] else None


def motivo_rechazo(ctx: Ctx, id_: str) -> str:
    try:
        return str(cargar_json(mundo.raiz(ctx) / "regresion" / "rechazadas" / f"{id_}.json")["rechazada"]["motivo"])
    except (OSError, ValueError, KeyError):
        return ""


def _validar_contra(ctx: Ctx, prueba: dict, cp: str | None) -> dict:
    m = mundo.cargar(ctx, prueba["mundo"])
    destino = mundo.temporal(ctx) / "fuente" / f"{prueba['id']}-{cp or 'hoy'}"
    if destino.exists():
        mundo._borrar(destino)
    destino.mkdir(parents=True)
    try:
        with mundo.abrir(ctx, m, abrir_build(ctx, cp, destino) if cp else None) as c:
            r = gw.repetir(ctx, c, mundo.temporal(ctx) / "trazas" / f"{prueba['id']}-{cp or 'hoy'}", prueba["pasos"], prueba["comprobaciones"],
                           {"campana": "regresion", "lente": prueba["id"], "perfil": "-"})
    finally:
        mundo._borrar(destino)
    mal = [x["real"] for x in r["resultados"] if not x["ok"]]
    return {"completo": r["completo"], "pasa": r["completo"] and not mal, "motivo": r["motivo"] or ("; ".join(mal)[:400] and f"no se cumple; había: {'; '.join(mal)[:400]}")}


def aceptar(ctx: Ctx, id_: str, aceptador: str, motivo: str) -> dict:
    """La acepta otra ejecución, no la que la escribió. Al aceptarla se sella: un cambio posterior se nota."""
    origen = mundo.raiz(ctx) / "regresion" / "propuestas" / f"{id_}.json"
    if not re.fullmatch(r"RG-\d{3}-\d{2}", id_) or not origen.is_file():
        raise TakoError(f"no hay una propuesta {id_}.")
    prueba = cargar_json(origen)
    if prueba["validacion"]["propuso"] == aceptador:
        raise TakoError("quien escribió la prueba no la acepta.")
    prueba["aceptada"] = {"por": aceptador, "cuando": ahora(), "motivo": motivo.strip()[:300]}
    destino = mundo.raiz(ctx) / "regresion" / f"{id_}.json"
    guardar_json(destino, prueba)
    guardar_json(mundo.raiz(ctx) / "sellos.json", _sellos(ctx) | {f"regresion/{id_}.json": {"sha256": _sha(destino), "aceptado_por": aceptador, "fecha": ahora()}})
    origen.unlink()
    cp, h = prueba["hallazgo"].split("/")
    if (carpeta(ctx, cp) / "campana.json").is_file():
        cambiar(ctx, cp, lambda d: hallazgo(d, h).update(nivel="N5", estado="corregido", regresion=id_))
    return prueba


def rechazar(ctx: Ctx, id_: str, quien: str, motivo: str) -> None:
    origen = mundo.raiz(ctx) / "regresion" / "propuestas" / f"{id_}.json"
    if not origen.is_file():
        raise TakoError(f"no hay una propuesta {id_}.")
    prueba = cargar_json(origen) | {"rechazada": {"por": quien, "cuando": ahora(), "motivo": motivo.strip()[:300]}}
    guardar_json(mundo.raiz(ctx) / "regresion" / "rechazadas" / f"{id_}.json", prueba)
    origen.unlink()


def sellos_rotos(ctx: Ctx) -> list[str]:
    base, sellos = mundo.raiz(ctx), _sellos(ctx)
    rotos = [f"{rel}: {'falta' if not (base / rel).is_file() else 'cambió después de aceptarse'}" for rel, s in sellos.items()
             if not (base / rel).is_file() or _sha(base / rel) != s.get("sha256")]
    return rotos + [f"regresion/{p.name}: no está sellada" for p in sorted((base / "regresion").glob("*.json")) if f"regresion/{p.name}" not in sellos]


def regresion(ctx: Ctx) -> list[dict]:
    """Corre las pruebas selladas contra el proyecto de hoy. Sin modelos."""
    rotos = sellos_rotos(ctx)
    if rotos:
        raise TakoError("hay regresiones alteradas: " + "; ".join(rotos) + ". No se corre sobre pruebas que alguien cambió.")
    return [{"id": p.stem, "titulo": cargar_json(p)["titulo"], **_validar_contra(ctx, cargar_json(p), None)}
            for p in sorted((mundo.raiz(ctx) / "regresion").glob("*.json"))]


def borrar_builds(ctx: Ctx) -> None:
    shutil.rmtree(mundo.temporal(ctx) / "builds", ignore_errors=True)
