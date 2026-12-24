"""Alta del repo: `tako init`, su diagnóstico y la compuerta READY.

El estado no es una bandera que alguien prende: se calcula cada vez con evidencia vigente (`evaluar`). Lo que se guarda
(documento `alta` de state.db) son las decisiones ya tomadas, la evidencia que costó conseguir (la verificación de Jira)
y el historial. Solo READY habilita operaciones de entrega; diagnosticar, configurar, reparar, migrar y guardar lo hecho
se puede siempre, para que el alta no bloquee su propia reparación.
"""

from __future__ import annotations

import hashlib
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from takolib import capacidades, estado, icm, jira, perfiles, runtimes, ubicacion
from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.util import ahora, cargar_json, guardar_json, parse_iso

DOC = "alta"
READY = "READY"
ESTADOS = ("descubrimiento", "migracion", "inicializacion", "instalacion", "validacion", "reparacion", "bloqueo", READY)
VIGENCIA_JIRA_H = 24  # config.jira.vigencia_horas la cambia

# Fronteras donde un corte deja el alta a medias. TAKO_FAULT=alta:<punto> la corta ahí (solo pruebas).
PUNTOS = ("identidad", "base", "jira", "inventario", "capacidades", "mapa", "instrucciones", "dashboard")

# Comandos que corren sin READY. Lista blanca: un comando nuevo nace bloqueado.
SIN_READY = frozenset({
    "init", "arranque", "doctor", "migrar", "jira", "externos", "capacidades", "perfiles", "modelos", "mapa", "dashboard", "hooks",  # alta y reparación
    "get", "guia", "tablero", "tokens", "auditoria", "context", "features", "memoria", "conocer", "economia",  # lectura y relevamiento
    "checkpoint", "pause", "bitacora", "handshake", "heartbeat", "unlock", "abandonar",  # conservar o soltar lo que hay
})
_JIRA_CONFIGURA = frozenset({"", "proyecto", "setup", "probar", "mapear", "campos", "ver", "buscar", "comentarios", "cola", "reglas", "reconciliar"})


class Corte(Exception):
    """Corte simulado entre dos pasos."""


def _punto(nombre: str) -> None:
    if os.environ.get("TAKO_FAULT") == f"alta:{nombre}":
        raise Corte(nombre)


def version_plugin(ctx: Ctx) -> str:
    try:
        return str(cargar_json(ctx.plugin / ".claude-plugin" / "plugin.json").get("version") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def _aqui(ctx: Ctx) -> str:
    """Huella de la ubicación: un repo copiado o movido no arrastra la evidencia del original."""
    return hashlib.sha256(os.path.normcase(str(ctx.project.resolve())).encode("utf-8")).hexdigest()[:16]


def leer(ctx: Ctx) -> dict:
    """Documento `alta`. Dentro de una transacción lee la base; afuera, la proyección. {} si no hay."""
    if ctx.tx is not None:
        return ctx.tx.leer(DOC) or {}
    try:
        doc = cargar_json(ctx.home / ".tako" / "alta.json")
    except (OSError, ValueError):
        return {}
    if isinstance(doc, dict):
        doc.pop("revision", None)
        return doc
    return {}


def _cambiar(ctx: Ctx, cambio) -> dict:
    with estado.transaccion(ctx, "alta") as tx:
        doc = tx.leer(DOC) or {}
        cambio(doc)
        tx.escribir(DOC, doc)
        return doc


def _config(ctx: Ctx) -> dict:
    try:
        d = cargar_json(ctx.home / "config.json")
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _proyecto_jira(ctx: Ctx) -> str:
    p = str((_config(ctx).get("jira") or {}).get("proyecto") or "").strip()
    return "" if p == jira.SIN_JIRA else p


# ---------- evidencia por requisito (sin red y barato: lo usan la compuerta y los hooks) ----------


def _req(id_: str, ok: bool, detalle: str, reparar: str = "", codigo: str = "") -> dict:
    return {"id": id_, "ok": ok, "detalle": detalle, "reparar": "" if ok else reparar, "codigo": codigo}


def _raiz(ctx: Ctx, doc: dict) -> dict:
    if not doc.get("instalacion") or not (ctx.home / "config.json").is_file():
        return _req("raiz", False, "el alta no terminó de crear la base", "`tako init`")
    if doc.get("aqui") != _aqui(ctx):
        return _req("raiz", False, "este repo se movió o se copió desde otra carpeta", "`tako init` confirma la identidad acá")
    return _req("raiz", True, f"{ctx.home.name}/ en {ctx.project}")


def _vencida(ctx: Ctx, ev: dict) -> bool:
    try:
        horas = float((_config(ctx).get("jira") or {}).get("vigencia_horas") or VIGENCIA_JIRA_H)
        return datetime.now(timezone.utc) - parse_iso(str(ev.get("verificado_en"))) > timedelta(hours=horas)
    except (TypeError, ValueError):
        return True


def _jira(ctx: Ctx, doc: dict) -> dict:
    if not _proyecto_jira(ctx):
        return _req("jira", False, "falta el proyecto de Jira", "`tako init --jira CLAVE`", "sin_proyecto")
    # N5-04: la sesión propia de un oficio corre sin el token a propósito (`routing.despacho_env`). Lo verificó quien la abrió;
    # acá se mira que esa verificación siga en pie, no que el oficio tenga una credencial que no debe tener.
    oficio = runtimes.nacimiento_de_la_sesion() is not None
    faltan = [v for v in jira.VARIABLES if not os.environ.get(v)]
    if faltan and not oficio:
        return _req("jira", False, f"faltan credenciales: {', '.join(faltan)}",
                    "la persona las define en el entorno del usuario (nunca en el chat ni en el repo) y abre una sesión nueva", "sin_credenciales")
    ev = (doc.get("evidencia") or {}).get("jira") or {}
    if ev.get("caido"):
        return _req("jira", False, f"Jira no responde: {ev['caido'].get('motivo')}", "se revalida solo con el próximo comando; `tako init` lo fuerza", "caido")
    if not ev:
        return _req("jira", False, "la conexión con Jira no se verificó", "`tako init`", "sin_verificar")
    if not oficio and ev.get("huella") != jira.huella(ctx):
        return _req("jira", False, "cambió el sitio, la cuenta o el proyecto desde la última verificación", "`tako init`", "cambio")
    if not ev.get("ok"):
        p = (ev.get("problemas") or [{}])[0]
        otros = len(ev.get("problemas") or []) - 1
        return _req("jira", False, str(p.get("detalle") or "la verificación no pasó") + (f" (y {otros} más)" if otros > 0 else ""),
                    str(p.get("reparar") or "`tako init`"), "caido" if ev.get("transitorio") else "problema")
    if _vencida(ctx, ev):
        return _req("jira", False, "la verificación de Jira venció", "`tako init`", "vencida")
    return _req("jira", True, f"{(ev.get('proyecto') or {}).get('key')} en {ev.get('endpoint')}, verificado {ev.get('verificado_en')}")


def _inventario(ctx: Ctx) -> dict:
    from takolib import inventario

    if not inventario.cargar(ctx):
        return _req("inventario", False, "falta el inventario del repo", "`tako init`")
    if not inventario.vigente(ctx):
        return _req("inventario", False, "cambiaron los archivos de configuración del repo", "`tako init`", "obsoleto")
    return _req("inventario", True, "vigente")


def _capacidades(ctx: Ctx) -> dict:
    if not capacidades.cargar(ctx)["decidido"]:
        return _req("capacidades", False, "falta elegir los especialistas de este repo", "`tako init --capacidades a,b|recomendadas|ninguna`", "sin_decision")
    estados = capacidades.evaluar(ctx)
    malas = {n: r for n, r in estados.items() if r["obligatoria"] and not r["habilitada"]}
    if malas:
        return _req("capacidades", False, "obligatorias sin validar: " + "; ".join(f"{n} ({r['detalle']})" for n, r in malas.items()),
                    "instalala (`tako externos instalar NOMBRE`) y corré `tako init`, o sacala de --obligatorias", "ausente")
    off = [n for n, r in estados.items() if not r["habilitada"]]
    if not off:
        return _req("capacidades", True, f"{len(estados)} elegidas, todas instaladas")
    # N9-32 (corrida 16): «1 elegidas; inhabilitadas: playwright-cli» se leyó como instalada, y el Verificador no tuvo navegador.
    return _req("capacidades", True, f"{len(estados) - len(off)} de {len(estados)} elegidas instaladas. NO INSTALADAS, no se usan: "
                f"{', '.join(off)} (`tako externos instalar NOMBRE`)")


def _mapa(ctx: Ctx) -> dict:
    from takolib import mapa

    v = mapa.vigencia(ctx)
    if not v["existe"]:
        return _req("mapa", False, "falta el mapa del código", "`tako init`")
    n = len(v["agregados"]) + len(v["borrados"]) + len(v["cambiados"])
    if not v["vigente"]:
        return _req("mapa", False, f"el código cambió en {n} archivo(s) desde el último mapa", "`tako mapa actualizar` (solo rehace lo que cambió)", "obsoleto")
    return _req("mapa", True, "vigente")


def _instrucciones(ctx: Ctx) -> dict:
    faltan = icm.faltantes(ctx)
    if faltan:
        return _req("instrucciones", False, f"faltan {', '.join(faltan[:4])}", "`tako init`")
    choques = icm.conflictos(ctx)
    return _req("instrucciones", True, "al día" if not choques else f"editados a mano, no se pisan: {', '.join(choques)}")


def _perfiles(ctx: Ctx) -> dict:
    from takolib import routing

    faltan = perfiles.falta(ctx)
    if faltan:
        return _req("perfiles", False, f"faltan perfiles base: {', '.join(faltan)}", "`tako init`")
    try:
        pol = routing.politica(ctx)
    except TakoError as e:
        return _req("perfiles", False, e.message, "corregí `routing` en config.json con `tako modelos`")
    return _req("perfiles", True, f"8 roles base, modelos en modo {pol['modo']}")


def _dashboard(ctx: Ctx) -> dict:
    from takolib import contabilidad

    d = contabilidad.estado_dashboard(ctx)
    if not d["instalado"] or d["faltantes"]:
        return _req("dashboard", False, "falta el programa del dashboard en el repo", "`tako init`")
    return _req("dashboard", True, f"versión {d['version']}" + ("" if d["vigente"] else " (hay una más nueva)"))


def _runtime(ctx: Ctx) -> dict:
    try:
        vistos = cargar_json(ctx.home / ".tako" / "runtime.json").get("runtimes") or {}
    except (OSError, ValueError, AttributeError):
        vistos = {}
    v, aqui = version_plugin(ctx), _aqui(ctx)
    activos = [n for n, r in vistos.items() if r.get("version") == v and r.get("aqui") == aqui]
    if activos:
        return _req("runtime", True, f"plugin {v} activo en {', '.join(activos)}")
    return _req("runtime", False, f"todavía no se vio el plugin {v} activo en una sesión de este repo",
                "abrí (o reabrí) Claude Code o Codex acá y mandá un mensaje: los hooks lo registran solos")


def evaluar(ctx: Ctx) -> dict:
    """{estado, requisitos:[{id, ok, detalle, reparar}], siguiente}. No escribe ni usa la red."""
    if not ubicacion.es_tako(ctx.home):
        return {"estado": "descubrimiento", "requisitos": [_req("raiz", False, "este repo no tiene el alta de Tako", "`tako init`")], "siguiente": "`tako init`"}
    if estado.necesita_migracion(ctx):
        return {"estado": "migracion", "requisitos": [_req("raiz", False, "la instalación es de 0.3.2", "`tako init --migrar` (guarda un backup antes)")],
                "siguiente": "`tako init --migrar`"}
    doc = leer(ctx)
    raiz = _raiz(ctx, doc)
    if not raiz["ok"] and not doc:
        return {"estado": "inicializacion", "requisitos": [raiz], "siguiente": raiz["reparar"]}
    reqs = [raiz, _jira(ctx, doc), _inventario(ctx), _capacidades(ctx), _mapa(ctx), _instrucciones(ctx), _perfiles(ctx), _dashboard(ctx), _runtime(ctx)]
    malos = [r for r in reqs if not r["ok"]]
    return {"estado": _estado(doc, malos), "requisitos": reqs, "siguiente": malos[0]["reparar"] if malos else None}


def _estado(doc: dict, malos: list[dict]) -> str:
    if not malos:
        return READY
    ids = {r["id"] for r in malos}
    if any(r["codigo"] == "caido" for r in malos):
        return "bloqueo"
    if ids == {"runtime"}:
        return "validacion"
    if any(r["id"] == "capacidades" and r["codigo"] == "ausente" for r in malos) and ids <= {"capacidades", "runtime"}:
        return "instalacion"
    return "reparacion" if doc.get("ready_desde") else "inicializacion"


def _anotar(ctx: Ctx, r: dict) -> None:
    """Persiste el cambio de estado, con su historial. Sin cambio no escribe."""
    doc = leer(ctx)
    if not doc or doc.get("estado") == r["estado"]:
        return

    def cambio(d: dict) -> None:
        motivo = "; ".join(f"{q['id']}: {q['detalle']}" for q in r["requisitos"] if not q["ok"])[:300]
        d["historial"] = ((d.get("historial") or []) + [{"cuando": ahora(), "de": d.get("estado"), "a": r["estado"], "motivo": motivo}])[-50:]
        d["estado"], d["motivo"] = r["estado"], motivo
        if r["estado"] == READY:
            d.setdefault("ready_desde", ahora())

    _cambiar(ctx, cambio)


# ---------- compuerta ----------


SOLO_LEER = frozenset({"get", "tablero", "tokens", "auditoria", "doctor"})


def solo_lee(nombre: str, items: list[str]) -> bool:
    """N9-53 (corrida 25): leer el tablero no verifica el alta, no la reescribe y no sale a la red."""
    return nombre in SOLO_LEER or (nombre == "evidencia" and items[:1] == ["lista"])


def requiere_ready(nombre: str, items: list[str]) -> bool:
    if nombre == "lab" and items[:1] == ["mcp"]:
        return False  # lo abre `tako lab` para una lente, que corre sin credenciales; ese comando ya pasó por la compuerta
    if nombre == "jira":
        return (items[0] if items else "") not in _JIRA_CONFIGURA or "--reintentar" in items
    return nombre not in SIN_READY


def _texto_bloqueo(r: dict) -> str:
    malo = next(q for q in r["requisitos"] if not q["ok"])
    return f"el alta de Tako está en {r['estado']}: {malo['detalle']}. Reparar: {malo['reparar']}. Diagnóstico: `tako arranque` (alta: `tako init`)."


def exigir(ctx: Ctx, red: bool = True) -> None:
    """Levanta si el repo no está READY. Antes repara solo lo que no necesita decisiones: revalida Jira con red si era lo
    único caído o vencido, y actualiza el mapa y el inventario con lo que cambió en el código."""
    r = evaluar(ctx)
    malos = {q["id"]: q for q in r["requisitos"] if not q["ok"]}
    if malos and set(malos) <= {"jira", "mapa", "inventario"}:
        # N9-53 (corrida 25): «cambio» (otro sitio, cuenta o proyecto) no se repara solo. Un comando corrido con las
        # variables de otro Jira re-verificaba contra ese sitio y re-apuntaba el alta del proyecto. Eso es `tako init`.
        if "jira" in malos and red and malos["jira"]["codigo"] in ("caido", "vencida", "problema", "sin_verificar"):
            _verificar_jira(ctx)
        if "mapa" in malos or "inventario" in malos:
            _actualizar_conocimiento(ctx)
        r = evaluar(ctx)
    _anotar(ctx, r)
    if r["estado"] != READY:
        raise TakoError(_texto_bloqueo(r))


def puede_enviar(ctx: Ctx) -> bool:
    return leer(ctx).get("estado") == READY


def motivo_hook(ctx: Ctx) -> str | None:
    """Para los hooks, que no pueden tardar ni usar la red: el último estado guardado, más lo que se ve al instante."""
    if not ubicacion.es_tako(ctx.home):
        return "este repo no tiene el alta de Tako: `tako init`."
    doc = leer(ctx)
    if doc.get("estado") != READY:
        return f"el alta de Tako está en {doc.get('estado') or 'inicializacion'}: {doc.get('motivo') or 'sin terminar'}. `tako arranque` dice cómo seguir."
    for q in (_raiz(ctx, doc), _jira(ctx, doc), _runtime(ctx)):
        if not q["ok"] and q["codigo"] != "vencida":  # el vencimiento lo resuelve el próximo comando del CLI
            return f"{q['detalle']}. Reparar: {q['reparar']}."
    return None


def jira_caido(ctx: Ctx, motivo: str) -> None:
    """Un envío encontró a Jira caído o sin credenciales válidas: se bloquea el avance y se conserva todo."""
    if not leer(ctx):
        return

    def cambio(d: dict) -> None:
        d.setdefault("evidencia", {}).setdefault("jira", {})["caido"] = {"motivo": str(motivo)[:200], "cuando": ahora()}

    _cambiar(ctx, cambio)
    _anotar(ctx, evaluar(ctx))


def anotar_runtime(ctx: Ctx, data: dict, runtime: str = "claude-code") -> None:
    """Lo llama cada hook: prueba de que el plugin está activo en este repo, y recibo de las skills que cargó."""
    if not (ctx.home / ".tako").is_dir():
        return
    path = ctx.home / ".tako" / "runtime.json"
    try:
        doc = cargar_json(path) if path.is_file() else {}
    except (OSError, ValueError):
        doc = {}
    doc = doc if isinstance(doc, dict) else {}
    cambio = False
    nuevo = {"version": version_plugin(ctx), "aqui": _aqui(ctx), "sesion": str(data.get("session_id") or "-")}
    previo = (doc.get("runtimes") or {}).get(runtime) or {}
    if {k: previo.get(k) for k in nuevo} != nuevo:
        doc.setdefault("runtimes", {})[runtime] = {**nuevo, "cuando": ahora()}
        cambio = True
    if data.get("tool_name") == "Skill":
        skill = str((data.get("tool_input") or {}).get("skill") or "").split(":")[-1].strip().casefold()
        if skill and skill not in (doc.get("skills") or {}):
            doc.setdefault("skills", {})[skill] = ahora()
            cambio = True
    if cambio:
        guardar_json(path, doc)


# ---------- declinar ----------


def _declinados() -> Path:
    from takolib.externos import home_usuario

    return home_usuario() / "declinados.json"


def _clave_declinado(raiz: Path) -> str:
    return hashlib.sha256(os.path.normcase(str(raiz.resolve())).encode("utf-8")).hexdigest()[:16]


def declinado(raiz: Path) -> bool:
    try:
        return _clave_declinado(raiz) in cargar_json(_declinados())
    except (OSError, ValueError, TypeError):
        return False


def _marcar_declinado(raiz: Path, si: bool) -> None:
    """Solo la huella de la ruta: evita insistir en ese repo. No dice nada sobre los demás."""
    try:
        d = cargar_json(_declinados())
    except (OSError, ValueError):
        d = {}
    d = d if isinstance(d, dict) else {}
    clave = _clave_declinado(raiz)
    if si:
        d[clave] = ahora()
    elif clave in d:
        d.pop(clave)
    else:
        return
    guardar_json(_declinados(), d)


# ---------- pasos del alta ----------


def _verificar_jira(ctx: Ctx) -> dict:
    """Consulta Jira fuera de la transacción y después guarda evidencia y esquema. Si está caído, conserva la última
    verificación buena y anota la caída."""
    ev = jira.verificar(ctx)
    faltan_tipos = [p for p in ev.get("problemas") or [] if str(p.get("codigo")).startswith("tipo")]
    if faltan_tipos and not ev.get("transitorio") and ev.get("mapeo_propuesto"):
        jira.aplicar_mapeo(ctx, ev["mapeo_propuesto"])  # etiquetas sobre tipos que ya existen: no crea nada en Jira
        ev = jira.verificar(ctx)

    def cambio(d: dict) -> None:
        evid = d.setdefault("evidencia", {})
        previa = evid.get("jira") or {}
        if ev.get("transitorio") and previa.get("ok"):
            motivo = str((ev.get("problemas") or [{}])[0].get("detalle") or "sin respuesta")
            evid["jira"] = {**previa, "caido": {"motivo": motivo[:200], "cuando": ahora()}}
        else:
            evid["jira"] = ev

    _cambiar(ctx, cambio)
    if ev.get("ok"):
        cfg = _config(ctx)
        j = dict(cfg.get("jira") or {})
        nom = ev.get("nomenclatura") or {}
        j.update({k: ev[k] for k in ("tipos", "estados", "tareas", "links", "campos", "esquema") if k in ev})
        if nom.get("prefijo"):
            j["nomenclatura"] = {"prefijo": nom["prefijo"], "digitos": int(nom.get("digitos") or 4)}
            j["max_id"] = max(int(nom.get("max") or 0), int(j.get("max_id") or 0))
        if j != cfg.get("jira"):
            guardar_json(ctx.home / "config.json", cfg | {"jira": j})
    return ev


def _actualizar_conocimiento(ctx: Ctx) -> None:
    from takolib import inventario, mapa

    if not inventario.cargar(ctx) or not inventario.vigente(ctx):
        inventario.guardar(ctx, inventario.relevar(ctx))
    v = mapa.vigencia(ctx)
    if not v["existe"]:
        mapa.construir(ctx)
    elif not v["vigente"]:
        mapa.actualizar(ctx)


def _fijar_jira(ctx: Ctx, clave: str, prefijo: str | None) -> None:
    clave = clave.strip().upper()
    if clave == jira.SIN_JIRA:
        raise TakoError("Jira es obligatorio en 0.4: pasá la clave del proyecto (`--jira CLAVE`).")
    if not re.fullmatch(r"[A-Z][A-Z0-9_]+", clave):
        raise TakoError(f"clave de proyecto inválida ({clave}): letras mayúsculas y números, ej. ABC.")
    cfg = _config(ctx)
    j = dict(cfg.get("jira") or {})
    if j.get("proyecto") not in (None, "", clave):
        j["proyecto_anterior"] = j["proyecto"]  # no se pierde qué había: "-" o la clave vieja
        for k in ("tipos", "estados", "tareas", "links", "campos", "esquema", "mapeo", "nomenclatura"):
            j.pop(k, None)
    j["proyecto"] = clave
    if prefijo:
        j["nomenclatura"] = {"prefijo": prefijo.strip().upper(), "digitos": int((j.get("nomenclatura") or {}).get("digitos") or 4)}
    if j != cfg.get("jira"):
        guardar_json(ctx.home / "config.json", cfg | {"jira": j})


def iniciar(ctx: Ctx, op: dict) -> dict:
    """Corre el alta hasta donde se puede. Repetirla retoma y repara; no duplica ni vuelve a preguntar.

    op: proyecto, jira, prefijo, etiquetas (van en todo issue que cree Tako), capacidades (lista | 'recomendadas' | 'ninguna' | None), obligatorias, agregar, migrar.
    """
    from takolib import contabilidad, inventario, store
    from takolib.ctx import Args

    if op.get("jira") == jira.SIN_JIRA:
        raise TakoError("Jira es obligatorio en 0.4: pasá la clave del proyecto (`--jira CLAVE`).")
    notas: list[str] = []
    if ubicacion.es_tako(ctx.home) and estado.necesita_migracion(ctx):
        from takolib.migrar import cmd_migrar

        salida = cmd_migrar(ctx, Args(["--aplicar"] if op.get("migrar") else []))
        notas.append(salida[0] if isinstance(salida, tuple) else str(salida))
        if not op.get("migrar"):
            return {**evaluar(ctx), "notas": notas, "preguntas": ["¿Migro esta instalación de 0.3.2? Guarda un backup antes: `tako init --migrar`."]}
    _marcar_declinado(ctx.project, False)
    (ctx.home / ".tako").mkdir(parents=True, exist_ok=True)  # primero la marca: un corte acá ya se reconoce como propio
    _punto("identidad")
    nueva = not (ctx.home / "config.json").is_file()
    store.init_delivery(ctx, op.get("proyecto"))
    if nueva:  # solo un repo nuevo arranca en advisory; uno que ya existía conserva su política
        guardar_json(ctx.home / "config.json", _config(ctx) | {"routing": {"modo": "advisory"}})
    if not _config(ctx).get("id"):
        guardar_json(ctx.home / "config.json", _config(ctx) | {"id": uuid.uuid4().hex})

    def identidad(d: dict) -> None:
        if not d.get("instalacion") or d.get("aqui") != _aqui(ctx):
            if d.get("instalacion"):
                notas.append("el repo se movió o se copió: identidad de instalación nueva")
                d["instalacion_anterior"] = d["instalacion"]
            d.update(instalacion=uuid.uuid4().hex, aqui=_aqui(ctx), instalado=ahora(), version_original=d.get("version_original") or version_plugin(ctx))
        d.update(esquema=1, proyecto=_config(ctx).get("id"), version=version_plugin(ctx))
        d.setdefault("estado", "inicializacion")

    doc = _cambiar(ctx, identidad)
    contabilidad.iniciar(ctx.home, str(_config(ctx).get("proyecto") or ctx.project.name), doc.get("instalado"))
    _punto("base")

    if op.get("jira"):
        _fijar_jira(ctx, op["jira"], op.get("prefijo"))
    if op.get("etiquetas") is not None:
        malas = [e for e in op["etiquetas"] if not re.fullmatch(r"[^\s,]{1,255}", e)]
        if malas:
            raise TakoError(f"--etiquetas: Jira no acepta espacios ({', '.join(malas)}).")
        cfg = _config(ctx)
        guardar_json(ctx.home / "config.json", cfg | {"jira": {**(cfg.get("jira") or {}), "etiquetas": op["etiquetas"]}})
    if _proyecto_jira(ctx) and all(os.environ.get(v) for v in jira.VARIABLES):
        _verificar_jira(ctx)
    _punto("jira")
    _actualizar_conocimiento(ctx)
    _punto("inventario")

    pedidas = op.get("capacidades")
    if pedidas is not None or op.get("agregar"):
        if pedidas == "recomendadas":
            pedidas = [r["nombre"] for r in inventario.recomendar(inventario.cargar(ctx) or {})]
        elif pedidas == "ninguna":
            pedidas = []
        elif pedidas is None:
            pedidas = [n for n, v in capacidades.cargar(ctx)["seleccion"].items() if v.get("origen") == "catalogo" and v.get("decision") == "aceptada"]
        capacidades.decidir(ctx, list(pedidas), list(op.get("obligatorias") or []), list(op.get("agregar") or []))
    else:
        capacidades.revisar(ctx)
    _punto("capacidades")
    perfiles.asegurar_base(ctx)
    _punto("mapa")
    with estado.transaccion(ctx, "alta"):  # dos altas a la vez no se pisan al escribir las instrucciones ni el programa
        for ruta, res in icm.generar(ctx).items():
            if res == "conflicto":
                notas.append(f"{ruta}: alguien editó el bloque generado; no lo piso (borralo si querés que Tako lo rehaga)")
        _punto("instrucciones")
        contabilidad.instalar_dashboard(ctx)
    _punto("dashboard")
    _actualizar_conocimiento(ctx)  # las instrucciones recién escritas también son parte del repo
    r = evaluar(ctx)
    _anotar(ctx, r)
    return {**r, "notas": notas, "preguntas": preguntas(ctx)}


def preguntas(ctx: Ctx) -> list[str]:
    """Solo lo que decide la persona y todavía no contestó."""
    from takolib import inventario

    salida = []
    if not _proyecto_jira(ctx):
        salida.append("¿Cuál es la clave del proyecto de Jira de este repo? → `tako init --jira CLAVE`")
    if not capacidades.cargar(ctx)["decidido"]:
        recs = inventario.recomendar(inventario.cargar(ctx) or {})
        detalle = "; ".join(f"{r['nombre']} ({r['motivo']}; {r['procedencia']}; {r['alcance']})" for r in recs) or "no hay recomendaciones para este repo"
        salida.append(f"¿Qué especialistas usa este repo? Recomendados: {detalle} → `tako init --capacidades recomendadas|a,b|ninguna` "
                      "(marcá los indispensables con `--obligatorias a`; sumá una skill tuya con `--agregar nombre=RUTA`)")
    return salida


def texto(r: dict) -> str:
    lineas = [f"ALTA {r['estado']}"]
    lineas += [f"{'✓' if q['ok'] else '✗'} {q['id']}: {q['detalle']}" + ("" if q["ok"] else f" → {q['reparar']}") for q in r["requisitos"]]
    lineas += [f"· {n}" for n in r.get("notas") or []]
    if r.get("preguntas"):
        lineas += ["PREGUNTAS"] + [f"{i}. {p}" for i, p in enumerate(r["preguntas"], 1)]
    elif r.get("siguiente"):
        lineas.append(f"PASO SIGUIENTE {r['siguiente']}")
    return "\n".join(lineas)
