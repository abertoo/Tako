"""Aprendizaje gobernado: experiencia → candidata → prueba ejecutada contra lo vigente → promoción o descarte → vuelta atrás.

`tako aprender` propone; no activa. Una regla entra en vigor solo si el CLI corrió sus casos con y sin ella, algún caso que
antes fallaba ahora pasa y ninguno de los que pasaban se rompe. Los casos de lo ya aprendido se corren siempre. Quien
propone no evalúa: el resultado lo produce el CLI y queda atado a la generación contra la que se comparó.

Vive en delivery/oficio/<rol>/: `aprendizaje.json` es la verdad y `reglas.md` su proyección, que es lo que lee el oficio.
"""

from __future__ import annotations

import hashlib
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from takolib import constitucion
from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.modelo import ROLES
from takolib.util import ahora, cargar_json, guardar_json, guardar_texto, rel_desde, slug, sqlite_lectura

ROLES_APRENDEN = ROLES + ("control",)
TIMEOUT_CASO_S = 600
PRESUPUESTO = 0.10  # del consumo de entrega del repo; las pruebas obligatorias no cuentan acá


def _base(ctx: Ctx, rol: str) -> Path:
    if rol not in ROLES_APRENDEN:
        raise TakoError(f"rol inválido ({rol}): {' | '.join(ROLES_APRENDEN)}.")
    return ctx.home / "oficio" / rol


def _reglas_md(path: Path) -> list[str]:
    if not path.is_file():
        return []
    return [l.strip()[2:].strip() for l in path.read_text(encoding="utf-8").splitlines() if l.strip().startswith("- ")]


def cargar(ctx: Ctx, rol: str) -> dict:
    """Documento del rol. Las reglas de antes de este ciclo (solo en reglas.md) entran como legado, activas."""
    base = _base(ctx, rol)
    path = base / "aprendizaje.json"
    try:
        doc = cargar_json(path) if path.is_file() else {}
    except (OSError, ValueError) as error:
        raise TakoError(f"aprendizaje.json de {rol} no se puede leer ({type(error).__name__}): restauralo de Git.") from None
    nuevo = not doc
    doc = {"esquema": 1, "generacion": 0, "reglas": [], "candidatas": [], "historial": [], **(doc if isinstance(doc, dict) else {})}
    if nuevo:
        doc["reglas"] = [{"id": f"R-{i:04d}", "texto": t, "estado": "activa", "origen": "legado", "casos": []}
                         for i, t in enumerate(_reglas_md(base / "reglas.md"), 1)]
    return doc


def _activas(doc: dict) -> list[dict]:
    return [r for r in doc["reglas"] if r["estado"] == "activa"]


def _texto_reglas(reglas: list[dict]) -> str:
    return "# reglas de oficio (proyecto)\n\n" + "".join(f"- {r['texto']}\n" for r in reglas) if reglas else ""


def _guardar(ctx: Ctx, rol: str, doc: dict) -> None:
    base = _base(ctx, rol)
    guardar_json(base / "aprendizaje.json", doc)
    texto = _texto_reglas(_activas(doc))
    if texto or (base / "reglas.md").is_file():
        guardar_texto(base / "reglas.md", texto or "# reglas de oficio (proyecto)\n")


def _anotar(doc: dict, accion: str, **dato) -> None:
    doc["historial"].append({"cuando": ahora(), "accion": accion, **dato})


def _sesion() -> str:
    return os.environ.get("CLAUDE_CODE_SESSION_ID") or os.environ.get("CODEX_THREAD_ID") or "terminal"


def _huella(regla: str) -> str:
    return hashlib.sha256(regla.encode("utf-8")).hexdigest()[:16]


def _candidata(doc: dict, id_: str) -> dict:
    c = next((c for c in doc["candidatas"] if c["id"] == id_), None)
    if c is None:
        raise TakoError(f"no existe la candidata {id_}: `tako aprender estado --rol ROL`.")
    if c["estado"] != "candidata":
        raise TakoError(f"{id_} ya está {c['estado']}: proponé otra.")
    return c


def _casos(pares: list[str]) -> list[dict]:
    salida = []
    for par in pares:
        nombre, _, comando = par.partition("=")
        if not nombre.strip() or not comando.strip():
            raise TakoError("--caso va como nombre=comando, o nombre=agente: consigna => comando que controla $TAKO_RESPUESTA.")
        salida.append({"nombre": nombre.strip(), "comando": comando.strip()})
    return salida


def proponer(ctx: Ctx, rol: str, tipo: str, regla: str, eval_txt: str | None, reemplaza: str | None, casos: list[str],
             motivo: str | None) -> str:
    if tipo not in ("TUNE", "GROW"):
        raise TakoError("tipo inválido: TUNE (regla mala) o GROW (regla faltaba).")
    regla = " ".join(str(regla or "").split())
    if not regla:
        raise TakoError('falta --regla "…".')
    if not str(eval_txt or "").strip():
        raise TakoError('sin eval no hubo aprendizaje: pasá --eval "situación | lo que debe pasar | lo que no".')
    mal = constitucion.violacion(regla)
    if mal:
        raise TakoError(f"una regla aprendida no puede {mal}. Si hace falta cambiar eso, lo decide la persona.")
    doc, objetivo = cargar(ctx, rol), None
    if any(r["texto"].casefold() == regla.casefold() for r in _activas(doc)):
        raise TakoError("esa regla ya está activa.")
    if tipo == "TUNE":
        if not reemplaza:
            raise TakoError("TUNE cambia una regla mala: pasá --reemplaza R-NNNN (o su texto).")
        hallada = [r for r in _activas(doc) if r["id"] == reemplaza or reemplaza.casefold() in r["texto"].casefold()]
        if len(hallada) != 1:
            raise TakoError("TUNE no encontró la regla a reemplazar: si faltaba, es GROW." if not hallada else
                            f"ese texto está en varias ({', '.join(r['id'] for r in hallada)}): pasá el ID.")
        objetivo = hallada[0]["id"]
    partes = [p.strip() for p in str(eval_txt).split("|")] + ["", ""]
    c = {"id": f"C-{len(doc['candidatas']) + 1:04d}", "tipo": tipo, "regla": regla, "reemplaza": objetivo, "estado": "candidata",
         "propuesta": ahora(), "propuso": _sesion(), "motivo": motivo or "",
         "eval": {"situacion": partes[0], "debe": partes[1], "no_debe": partes[2]}, "casos": _casos(casos), "evaluacion": None}
    doc["candidatas"].append(c)
    _anotar(doc, "proponer", candidata=c["id"], regla=regla)
    _guardar(ctx, rol, doc)
    sigue = (f"Evaluala: `tako aprender evaluar {c['id']} --rol {rol}`" if c["casos"] else
             f"Le falta una prueba que se ejecute: `tako aprender evaluar {c['id']} --rol {rol} --caso nombre=COMANDO`")
    return f"{c['id']} {rol} · {tipo} · candidata, todavía no rige. {sigue}"


# ---------- evaluación ----------


def responder(ctx: Ctx, rol: str, consigna: str, reglas: str, modelo: str) -> str:
    """Una respuesta del modelo del oficio con esas reglas, en una sesión nueva, sin herramientas ni repo."""
    from takolib import contabilidad, routing, runtimes

    runtime = routing.runtime_para(ctx)
    exe = runtimes.ejecutable(runtime)
    if not exe:
        raise TakoError(f"no encuentro el ejecutable de {runtime} para correr un caso con agente.")
    prompt = (f"Sos {rol} de un equipo de software. Reglas vigentes:\n{reglas or '(ninguna)'}\n\nConsigna:\n{consigna}\n\n"
              "Contestá sin usar herramientas.")
    carpeta = tempfile.mkdtemp(prefix="tako-eval-")
    orden = ([exe, "-p", "--model", modelo, "--output-format", "stream-json", "--verbose", "--tools", ""] if runtime == runtimes.CLAUDE
             else [exe, "exec", "--json", "--skip-git-repo-check", "--sandbox", "read-only", "-c", 'approval_policy="never"', "-m", modelo, "-"])
    try:
        r = subprocess.run(orden, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=carpeta,
                           timeout=TIMEOUT_CASO_S, env=routing.despacho_env())
    except (OSError, subprocess.TimeoutExpired) as error:
        raise TakoError(f"el caso con agente no terminó: {type(error).__name__}.") from None
    finally:
        shutil.rmtree(carpeta, ignore_errors=True)
    s = runtimes.leer_salida(runtime, r.stdout)
    ruta = runtimes.transcript(runtime, s["sesion"])
    if ruta:
        importar = contabilidad.importar_claude if runtime == runtimes.CLAUDE else contabilidad.importar_codex
        importar(ctx.home, ruta, {"rol": rol, "perfil": rol, "actividad": "aprendizaje", "modelo_solicitado": modelo})
    if s["error"] or not s["final"]:
        raise TakoError(f"el caso con agente falló: {s['error'] or 'sin respuesta'}. No se cuenta como resultado.")
    return s["final"]


def _correr_caso(ctx: Ctx, rol: str, caso: dict, reglas: str, modelo: str) -> dict:
    env = {**os.environ, "TAKO_ROL": rol, "PYTHONIOENCODING": "utf-8"}
    comando = caso["comando"]
    with tempfile.TemporaryDirectory(prefix="tako-caso-") as d:
        (Path(d) / "reglas.md").write_text(reglas, encoding="utf-8")
        env["TAKO_REGLAS"] = str(Path(d) / "reglas.md")
        if comando.startswith("agente:"):
            consigna, sep, comando = comando[len("agente:"):].partition("=>")
            if not sep or not comando.strip():
                raise TakoError(f"caso {caso['nombre']}: falta `=> comando` que controle la respuesta.")
            (Path(d) / "respuesta.txt").write_text(responder(ctx, rol, consigna.strip(), reglas, modelo), encoding="utf-8")
            env["TAKO_RESPUESTA"] = str(Path(d) / "respuesta.txt")
        partes = [p.strip("\"'") for p in shlex.split(comando.strip(), posix=sys.platform != "win32")]
        t0 = time.monotonic()
        try:
            r = subprocess.run(partes, cwd=ctx.project, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT_CASO_S)
        except FileNotFoundError:
            raise TakoError(f"caso {caso['nombre']}: no encuentro {partes[0]}.") from None
        except subprocess.TimeoutExpired:
            return {"pasa": False, "exit": "timeout", "ms": TIMEOUT_CASO_S * 1000}
    return {"pasa": r.returncode == 0, "exit": r.returncode, "ms": int((time.monotonic() - t0) * 1000),
            "salida": hashlib.sha256(r.stdout + r.stderr).hexdigest()[:12]}


def _exigir_presupuesto(ctx: Ctx, casos: list[dict]) -> None:
    """Los casos con agente gastan tokens: el aprendizaje no pasa del 10 % de lo que costó entregar en este repo."""
    import sqlite3

    from takolib import contabilidad

    db = contabilidad.db_path(ctx.home)
    if not any(c["comando"].startswith("agente:") for c in casos) or not db.is_file():
        return
    suma = "SUM(COALESCE(input_no_cacheado,0)+COALESCE(output,0)+COALESCE(cache_lectura,0)+COALESCE(cache_creacion,0))"
    conn = sqlite_lectura(db, 5)
    try:
        filas = dict(conn.execute(f"SELECT actividad, {suma} FROM vigente GROUP BY actividad").fetchall())
    finally:
        conn.close()
    gastado, entrega = filas.pop("aprendizaje", 0) or 0, sum(v or 0 for v in filas.values())
    if entrega and gastado > PRESUPUESTO * entrega:
        raise TakoError(f"el aprendizaje ya usó {gastado} tokens, más del {PRESUPUESTO:.0%} de lo que costó entregar ({entrega}): "
                        "usá casos sin agente o esperá a tener más entregas.")


def evaluar(ctx: Ctx, rol: str, id_: str, extra: list[str]) -> str:
    """Corre los casos con las reglas vigentes y con la candidata. Fuera de toda transacción: puede tardar."""
    from takolib import estado, routing

    doc = cargar(ctx, rol)
    c = _candidata(doc, id_)
    casos = {x["nombre"]: x for x in c["casos"] + _casos(extra)}
    if not casos:
        raise TakoError(f"{id_} no tiene casos: pasá --caso nombre=COMANDO. Una descripción no es una prueba.")
    todos = {f"{r['id']}:{x['nombre']}": x for r in _activas(doc) for x in r.get("casos") or []} | casos
    _exigir_presupuesto(ctx, list(todos.values()))
    modelo = ""
    if any(x["comando"].startswith("agente:") for x in todos.values()):
        modelo = routing.modelo_para(ctx, rol if rol in ROLES else "constructor", routing.runtime_para(ctx))
    vigente = _texto_reglas(_activas(doc))
    nueva = _texto_reglas([r for r in _activas(doc) if r["id"] != c["reemplaza"]] + [{"texto": c["regla"]}])
    filas = []
    for nombre, caso in todos.items():
        antes, despues = (_correr_caso(ctx, rol, caso, reglas, modelo) for reglas in (vigente, nueva))
        efecto = "mejora" if despues["pasa"] and not antes["pasa"] else "rompe" if antes["pasa"] and not despues["pasa"] else "igual"
        filas.append({"caso": nombre, "antes": antes, "despues": despues, "efecto": efecto})
    cuenta = {k: sum(f["efecto"] == k for f in filas) for k in ("mejora", "rompe", "igual")}
    ev = {"cuando": ahora(), "generacion": doc["generacion"], "regla": _huella(c["regla"]), "evaluo": "tako-cli", "casos": filas}
    with estado.transaccion(ctx, "aprender"):
        doc = cargar(ctx, rol)
        _candidata(doc, id_).update(casos=list(casos.values()), evaluacion=ev)
        _anotar(doc, "evaluar", candidata=id_, **cuenta)
        _guardar(ctx, rol, doc)
    detalle = [f"  {f['caso']}: antes {'pasa' if f['antes']['pasa'] else 'falla'} → con la candidata "
               f"{'pasa' if f['despues']['pasa'] else 'falla'} ({f['efecto']})" for f in filas]
    return "\n".join([f"{id_}: mejora {cuenta['mejora']} · rompe {cuenta['rompe']} · igual {cuenta['igual']}", *detalle])


def promover(ctx: Ctx, rol: str, id_: str) -> str:
    doc = cargar(ctx, rol)
    c = _candidata(doc, id_)
    ev = c.get("evaluacion")
    if not ev:
        raise TakoError(f"{id_} no se evaluó: `tako aprender evaluar {id_} --rol {rol}`. Sin prueba ejecutada no se activa.")
    if ev["generacion"] != doc["generacion"] or ev["regla"] != _huella(c["regla"]):
        raise TakoError(f"las reglas de {rol} cambiaron desde la evaluación de {id_}: volvé a evaluar contra lo vigente.")
    mal = constitucion.violacion(c["regla"])
    if mal:
        raise TakoError(f"una regla aprendida no puede {mal}.")
    rotos = [f["caso"] for f in ev["casos"] if f["efecto"] == "rompe"]
    if rotos:
        raise TakoError(f"{id_} rompe lo que ya funcionaba ({', '.join(rotos)}): se conserva lo vigente.")
    if not any(f["efecto"] == "mejora" for f in ev["casos"]):
        raise TakoError(f"{id_} no mejora ningún caso: evidencia insuficiente, se conserva lo vigente.")
    for r in doc["reglas"]:
        if r["id"] == c["reemplaza"]:
            r.update(estado="reemplazada", hasta=ahora(), por=id_)
    nueva = {"id": f"R-{len(doc['reglas']) + 1:04d}", "texto": c["regla"], "estado": "activa", "origen": id_, "desde": ahora(),
             "casos": c["casos"], "reemplaza": c["reemplaza"]}
    doc["reglas"].append(nueva)
    doc["generacion"] += 1
    c["estado"] = "promovida"
    _anotar(doc, "promover", candidata=id_, regla=nueva["id"], generacion=doc["generacion"])
    _guardar(ctx, rol, doc)
    return (f"{nueva['id']} activa en {rol} · generación {doc['generacion']}. Vuelta atrás: "
            f"`tako aprender revertir {nueva['id']} --rol {rol} --motivo …`")


def descartar(ctx: Ctx, rol: str, id_: str, motivo: str) -> str:
    doc = cargar(ctx, rol)
    _candidata(doc, id_).update(estado="descartada", motivo_descarte=motivo)
    _anotar(doc, "descartar", candidata=id_, motivo=motivo)
    _guardar(ctx, rol, doc)
    return f"{id_} descartada: lo vigente no cambió"


def revertir(ctx: Ctx, rol: str, id_: str, motivo: str) -> str:
    doc = cargar(ctx, rol)
    r = next((r for r in _activas(doc) if r["id"] == id_), None)
    if r is None:
        raise TakoError(f"{id_} no está activa en {rol}.")
    r.update(estado="revertida", hasta=ahora(), motivo=motivo)
    previa = next((x for x in doc["reglas"] if x["id"] == r.get("reemplaza") and x["estado"] == "reemplazada"), None)
    if previa:
        previa.update(estado="activa")
    doc["generacion"] += 1  # avanza también al volver: una evaluación hecha contra lo anterior no sirve para lo de ahora
    _anotar(doc, "revertir", regla=id_, vuelve=previa["id"] if previa else None, motivo=motivo, generacion=doc["generacion"])
    _guardar(ctx, rol, doc)
    return f"{id_} revertida" + (f"; vuelve {previa['id']}" if previa else "") + f" · generación {doc['generacion']}"


def _peor_despues(antes: list[bool], despues: list[bool]) -> float:
    """Fisher de una cola: probabilidad de ver tan pocos éxitos después si la regla no empeoró nada."""
    from math import comb

    a, b, ka, kb = len(antes), len(despues), sum(antes), sum(despues)
    total = comb(a + b, ka + kb)
    return sum(comb(b, k) * comb(a, ka + kb - k) for k in range(max(0, ka + kb - a), kb + 1)) / total


def monitorear(ctx: Ctx, rol: str, quitar: bool) -> tuple[str, list[dict]]:
    """Después de promover: vuelve a correr los casos de cada regla activa y, para el Constructor, compara cuántas tareas entran de
    primera antes y después. Revertir solo con --revertir, y solo lo que falló en su propio caso: la comparación de tareas puede
    deberse a otra cosa, así que avisa y decide Control."""
    from takolib import estado, routing, seleccion

    doc = cargar(ctx, rol)
    activas = _activas(doc)
    con_casos = [r for r in activas if r.get("casos")]
    _exigir_presupuesto(ctx, [c for r in con_casos for c in r["casos"]])
    modelo = ""
    if any(c["comando"].startswith("agente:") for r in con_casos for c in r["casos"]):
        modelo = routing.modelo_para(ctx, rol if rol in ROLES else "constructor", routing.runtime_para(ctx))
    reglas, tareas, filas = _texto_reglas(activas), seleccion.muestras(ctx) if rol == seleccion.ROL else [], []
    for r in activas:
        fallan = [c["nombre"] for c in r.get("casos") or [] if not _correr_caso(ctx, rol, c, reglas, modelo)["pasa"]]
        antes = [t["exito"] for t in tareas if t["cuando"] < r.get("desde", "")]
        despues = [t["exito"] for t in tareas if t["cuando"] >= r.get("desde", "")] if r.get("desde") else []
        p = _peor_despues(antes, despues) if antes and despues else 1.0
        filas.append({"regla": r["id"], "casos": len(r.get("casos") or []), "fallan": fallan, "antes": [sum(antes), len(antes)],
                      "despues": [sum(despues), len(despues)], "p": round(p, 4),
                      "estado": "regresion" if fallan else "sospecha" if p < 0.05 else "sin casos" if not r.get("casos") else "bien"})
    with estado.transaccion(ctx, "aprender"):
        doc = cargar(ctx, rol)
        _anotar(doc, "monitorear", resultado={f["regla"]: f["estado"] for f in filas})
        _guardar(ctx, rol, doc)
        for f in filas if quitar else []:
            if f["estado"] == "regresion":
                revertir(ctx, rol, f["regla"], f"monitoreo: ya no pasa {', '.join(f['fallan'])}")
                f["estado"] = "revertida"
    lineas = [f"{f['regla']}: {f['estado']} · casos {f['casos'] - len(f['fallan'])}/{f['casos']}"
              + (f" · entran de primera {f['antes'][0]}/{f['antes'][1]} antes, {f['despues'][0]}/{f['despues'][1]} después" if f["despues"][1] else "")
              for f in filas]
    if any(f["estado"] == "regresion" for f in filas):
        lineas.append(f"Para volver atrás: `tako aprender monitorear --rol {rol} --revertir`.")
    return "\n".join(lineas) or f"{rol}: sin reglas activas", filas


def estado_rol(ctx: Ctx, rol: str) -> tuple[str, dict]:
    doc = cargar(ctx, rol)
    lineas = [f"{rol} · generación {doc['generacion']}"]
    lineas += [f"{r['id']} {r['estado']} ({r['origen']}) · {r['texto']}" for r in doc["reglas"]]
    lineas += [f"{c['id']} candidata · {c['regla']}" + ("" if c.get("evaluacion") else " · sin evaluar")
               for c in doc["candidatas"] if c["estado"] == "candidata"]
    return "\n".join(lineas) if len(lineas) > 1 else f"{rol}: sin reglas aprendidas", doc


def fijar(ctx: Ctx, rol: str, destino: Path) -> int | None:
    """Copia las reglas vigentes para un nacimiento: lo que se promueva después no le cambia las reglas a mitad de camino."""
    path = _base(ctx, rol) / "reglas.md"
    if not _reglas_md(path):
        return None
    guardar_texto(destino, path.read_text(encoding="utf-8"))
    return int(cargar(ctx, rol)["generacion"])


def herramienta(ctx: Ctx, rol: str, nombre: str, archivo: str) -> str:
    base = _base(ctx, rol)
    origen = Path(archivo)
    if not origen.is_absolute():
        origen = ctx.project / archivo
        if not origen.is_file():
            origen = Path.cwd() / archivo
    if not origen.is_file():
        raise TakoError(f"no existe {archivo}: escribí la herramienta y pasá su path.")
    destino = base / "herramientas" / (slug(nombre, 50) + origen.suffix)
    destino.parent.mkdir(parents=True, exist_ok=True)
    if origen.resolve() != destino.resolve():
        shutil.copyfile(origen, destino)
    rel = rel_desde(ctx.project, destino)
    doc = cargar(ctx, rol)
    _anotar(doc, "herramienta", nombre=nombre, archivo=rel, digest=hashlib.sha256(destino.read_bytes()).hexdigest())
    _guardar(ctx, rol, doc)
    return f"{rol} · herramienta {rel} (citála en --lee del próximo paquete)"
