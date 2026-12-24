"""Lectura y escritura de delivery/. El tablero se sincroniza al guardar un L0."""

from __future__ import annotations

import re
from pathlib import Path

from takolib import aprobaciones, estado, jira
from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.modelo import (
    MODELOS_DEFAULT,
    TERMINALES,
    TOPES_DEFAULT,
    TRIGGERS_DEFAULT,
    expediente_vacio,
    sesion_vacia,
    tablero_vacio,
)
from takolib.util import ahora, cargar_json, cargar_texto, guardar_json, guardar_texto


def cargar_config(ctx: Ctx) -> dict:
    path = ctx.home / "config.json"
    data = cargar_json(path) if path.is_file() else {}
    if not isinstance(data, dict):
        data = {}
    modelos = dict(MODELOS_DEFAULT)
    if isinstance(data.get("modelos"), dict):
        modelos.update(data["modelos"])
    topes = dict(TOPES_DEFAULT)
    if isinstance(data.get("topes"), dict):
        topes.update(data["topes"])
    triggers = data.get("guardian_triggers") or list(TRIGGERS_DEFAULT)
    return {
        "proyecto": data.get("proyecto") or "",
        "modelos": modelos,
        "topes": topes,
        "guardian_triggers": list(triggers),
        "autonomia": data.get("autonomia") if data.get("autonomia") in ("usuario", "total") else "usuario",
    }


def tope(ctx: Ctx, nombre: str) -> int | float:
    return cargar_config(ctx)["topes"][nombre]


def _leer(ctx: Ctx, clave: str) -> object:
    """Documento de estado. Dentro de una transacción lee la base; fuera, la proyección JSON (hooks, lecturas).

    Devuelve None si no existe. La proyección trae `revision`, un campo aditivo que no es parte del documento.
    """
    if ctx.tx is not None:
        return ctx.tx.leer(clave)
    path = estado.ruta_proyeccion(ctx, clave)
    if not path.is_file():
        return None
    data = cargar_json(path)
    if isinstance(data, dict):
        data.pop("revision", None)
    return data


def _existe(ctx: Ctx, clave: str) -> bool:
    if ctx.tx is not None:
        return ctx.tx.existe(clave)
    return estado.ruta_proyeccion(ctx, clave).is_file()


def _escribir(ctx: Ctx, clave: str, obj: dict) -> None:
    with estado.transaccion(ctx, "implicito") as tx:  # fuera de un comando, una transacción de un solo guardado
        tx.escribir(clave, obj)


def cargar_tablero(ctx: Ctx) -> dict:
    data = _leer(ctx, "tablero")
    if data is None:
        return tablero_vacio()
    if not isinstance(data, dict):
        raise TakoError("tablero.json no es un objeto: corré `tako init` de nuevo en un delivery limpio.")
    base = tablero_vacio()
    base.update(data)
    if not isinstance(base.get("abiertos"), list):
        base["abiertos"] = []
    if not isinstance(base.get("cola"), list):
        base["cola"] = []
    if not isinstance(base.get("locks_globales"), list):
        base["locks_globales"] = []
    if not isinstance(base.get("tokens_proyecto"), dict):
        base["tokens_proyecto"] = tablero_vacio()["tokens_proyecto"]
    return base


def guardar_tablero(ctx: Ctx, tab: dict) -> None:
    _escribir(ctx, "tablero", tab)


def cargar_sesion(ctx: Ctx) -> dict:
    data = _leer(ctx, "sesion")
    if not isinstance(data, dict):
        return sesion_vacia()
    base = sesion_vacia()
    base.update(data)
    return base


def guardar_sesion(ctx: Ctx, ses: dict) -> None:
    """Solo sesion.json. sesion.md lo escribe el checkpoint."""
    _escribir(ctx, "sesion", ses)


def path_expediente(ctx: Ctx, id_: str) -> Path:
    """Ruta de la PROYECCIÓN del expediente. Para saber si existe usá `existe_expediente`."""
    return ctx.home / "expedientes" / f"{id_}.json"


def existe_expediente(ctx: Ctx, id_: str) -> bool:
    return _existe(ctx, estado.clave_expediente(id_))


def nomenclatura(ctx: Ctx) -> tuple[str, int]:
    """(prefijo, dígitos) de config.jira.nomenclatura, que detecta `tako jira setup`; sin ella, la sugerencia de Tako."""
    try:
        n = cargar_json(ctx.home / "config.json")["jira"]["nomenclatura"]
        return str(n["prefijo"]), int(n.get("digitos") or 4)
    except Exception:
        return "TK-DEL", 4


def siguiente_id(ctx: Ctx) -> str:
    mayor = 0
    prefijo, digitos = nomenclatura(ctx)
    carpeta = ctx.home / "expedientes"
    if ctx.tx is not None:  # la base es la verdad; el contador no retrocede aunque se borre un expediente
        mayor = ctx.tx.contador("expediente")
        for clave in ctx.tx.claves("expediente/"):
            match = re.fullmatch(rf"{re.escape(prefijo)}-(\d+)", clave.split("/", 1)[1])
            if match:
                mayor = max(mayor, int(match.group(1)))
    elif carpeta.is_dir():
        for path in carpeta.glob(f"{prefijo}-*.json"):
            match = re.fullmatch(rf"{re.escape(prefijo)}-(\d+)", path.stem)
            if match:
                mayor = max(mayor, int(match.group(1)))
    try:  # el mayor visto en Jira al bajar (restart); sin red acá
        mayor = max(mayor, int(cargar_json(ctx.home / "config.json")["jira"]["max_id"]))
    except Exception:
        pass
    return f"{prefijo}-{mayor + 1:0{digitos}d}"


def nuevo_expediente(
    ctx: Ctx,
    titulo: str,
    pedido: str,
    origen: str,
    padre: str | None,
) -> dict:
    from takolib import alta

    alta.exigir(ctx, red=False)
    config = cargar_config(ctx)
    proyecto = config.get("proyecto") or ctx.project.name
    momento = ahora()
    return expediente_vacio(
        siguiente_id(ctx),
        str(proyecto),
        titulo,
        pedido,
        origen,
        padre,
        momento,
    )


def cargar_expediente(ctx: Ctx, id_: str) -> dict:
    if not existe_expediente(ctx, id_):
        raise TakoError(f"no existe {id_}: `tako tablero` lista los abiertos.")
    data = _leer(ctx, estado.clave_expediente(id_))
    if not isinstance(data, dict):
        raise TakoError(f"{id_} no es un objeto json: no lo toques a mano, usá `tako`.")
    return data


def listar_expedientes(ctx: Ctx) -> list[dict]:
    if ctx.tx is not None:
        return [ctx.tx.leer(c) for c in ctx.tx.claves("expediente/")]
    carpeta = ctx.home / "expedientes"
    if not carpeta.is_dir():
        return []
    salida: list[dict] = []
    for path in sorted(carpeta.glob(f"{nomenclatura(ctx)[0]}-*.json")):
        try:
            data = cargar_json(path)
        except Exception:
            salida.append({"id": path.stem, "_roto": True})
            continue
        if isinstance(data, dict):
            salida.append(data)
        else:
            salida.append({"id": path.stem, "_roto": True})
    return salida


def _sync(tab: dict, exp: dict, en_cola: bool | None) -> None:
    tab["abiertos"] = [fila for fila in tab["abiertos"] if fila.get("id") != exp["id"]]
    if exp.get("estado") not in TERMINALES:
        tab["abiertos"].append(
            {
                "id": exp["id"],
                "estado": exp.get("estado"),
                "ciclo": exp.get("ciclo"),
                "turno": exp.get("turno"),
            }
        )
    else:
        tab["cola"] = [item for item in tab["cola"] if item != exp["id"]]
    if en_cola is True and exp.get("estado") not in TERMINALES:
        if exp["id"] not in tab["cola"]:
            tab["cola"].append(exp["id"])
    elif en_cola is False:
        tab["cola"] = [item for item in tab["cola"] if item != exp["id"]]


def guardar_expediente(
    ctx: Ctx,
    exp: dict,
    tab: dict | None = None,
    en_cola: bool | None = None,
) -> None:
    with estado.transaccion(ctx, "implicito"):  # expediente y tablero van juntos o no van
        exp["actualizado"] = ahora()
        aprobaciones.espejo(exp, ctx.project)  # gates = espejo derivado de las aprobaciones vigentes
        guardar_documento_expediente(ctx, exp)
        if tab is None:
            tab = cargar_tablero(ctx)
        _sync(tab, exp, en_cola)
        guardar_tablero(ctx, tab)
        try:
            jira.encolar(ctx, exp["id"])  # sin red; la cola nunca rompe un guardado
        except Exception:
            pass


def guardar_documento_expediente(ctx: Ctx, exp: dict) -> None:
    """Escribe el L0 tal cual, sin tocar tablero ni cola (el padre congelado, las claves de Jira, `jira bajar`)."""
    with estado.transaccion(ctx, "implicito") as tx:
        tx.escribir(estado.clave_expediente(exp["id"]), exp)
        prefijo = nomenclatura(ctx)[0]
        match = re.fullmatch(rf"{re.escape(prefijo)}-(\d+)", str(exp["id"]))
        if match:
            tx.subir_contador("expediente", int(match.group(1)))


def guardar_jira_expediente(ctx: Ctx, id_: str, j: dict, feature_visto: object = None) -> None:
    """Pone exp["jira"] sobre la versión VIGENTE del L0: el envío a Jira corre fuera del lock y no pisa lo demás."""
    with estado.transaccion(ctx, "jira-envio"):
        exp = cargar_expediente(ctx, id_)
        vigente = (exp.get("jira") or {}).get("feature")
        if vigente and vigente != feature_visto and j.get("feature") == feature_visto:
            j["feature"] = vigente  # lo asignaron mientras se enviaba
        exp["jira"] = j
        guardar_documento_expediente(ctx, exp)


def resolver_id(ctx: Ctx, id_: str | None) -> str:
    if id_:
        return id_
    ses = cargar_sesion(ctx)
    activo = ses.get("expediente_activo")
    if not activo:
        raise TakoError("no hay expediente activo: pasá el ID o `tako activo ID`.")
    return str(activo)


def fijar_activo(ctx: Ctx, id_: str) -> None:
    cargar_expediente(ctx, id_)
    ses = cargar_sesion(ctx)
    ses["expediente_activo"] = id_
    guardar_sesion(ctx, ses)


def activo_abierto(ctx: Ctx) -> dict | None:
    """Expediente activo que no está hecha ni abandonada. None si no hay."""
    ses = cargar_sesion(ctx)
    id_ = ses.get("expediente_activo")
    if not id_:
        return None
    if not existe_expediente(ctx, str(id_)):
        return None
    try:
        exp = cargar_expediente(ctx, str(id_))
    except TakoError:
        return None
    if exp.get("estado") in TERMINALES:
        return None
    return exp


def asegurar_dirs(ctx: Ctx) -> None:
    for nombre in ("expedientes", "artefactos", "ledger", "memoria", "oficio"):
        (ctx.home / nombre).mkdir(parents=True, exist_ok=True)


def escribir_proyecto(ctx: Ctx, nombre: str) -> None:
    destino = ctx.home / "proyecto.md"
    if destino.is_file():
        return
    template = ctx.plugin / "templates" / "proyecto.md"
    if template.is_file():
        texto = template.read_text(encoding="utf-8")
    else:
        texto = (
            f"# {nombre}\n\n"
            "Hechos durables. No negociables, células, stack.\n\n"
            "## no negociables\n\n"
            "## celulas\n\n"
            "## stack\n"
        )
    guardar_texto(destino, texto if texto.endswith("\n") else texto + "\n")


def gitignore_texto(sin_jira: bool) -> str:
    """Lista blanca: se versiona solo lo durable. Sin Jira, expedientes y artefactos son la única copia."""
    lineas = ["*", "!.gitignore", "!config.json", "!proyecto.md", "!oficio/", "!oficio/**",
              "!capacidades.json", "!perfiles.json", "!perfiles/", "!perfiles/**", "!compartido.json", "!conocimiento.json", "!routing.json", "!INDICE.md", "!vistas/", "!vistas/**"]
    if sin_jira:
        lineas += ["!expedientes/", "!expedientes/**", "!artefactos/", "!artefactos/**", "!evidencia/", "!evidencia/**"]
    return "\n".join([*lineas, "*.tmp"]) + "\n"  # lo que deja a medias un proceso cortado


def escribir_gitignore(ctx: Ctx) -> None:
    path_cfg = ctx.home / "config.json"
    cfg = cargar_json(path_cfg) if path_cfg.is_file() else {}
    proyecto = str(((cfg if isinstance(cfg, dict) else {}).get("jira") or {}).get("proyecto") or "").strip()
    texto = gitignore_texto(proyecto == jira.SIN_JIRA)
    path = ctx.home / ".gitignore"
    if not path.is_file() or cargar_texto(path) != texto:
        guardar_texto(path, texto)


def _completar(data: dict, base: dict) -> bool:
    """Agrega las claves de base que faltan, sin pisar nada. True si cambió algo."""
    cambio = False
    for k, v in base.items():
        if k not in data:
            data[k] = v
            cambio = True
        elif isinstance(v, dict) and isinstance(data[k], dict):
            cambio = _completar(data[k], v) or cambio
    return cambio


def init_delivery(ctx: Ctx, proyecto: str | None) -> None:
    ctx.home.mkdir(parents=True, exist_ok=True)
    asegurar_dirs(ctx)
    nombre = proyecto or ctx.project.name or "proyecto"
    config_path = ctx.home / "config.json"
    template = ctx.plugin / "templates" / "config.json"
    if not template.is_file():
        raise TakoError("falta templates/config.json del plugin: no puedo crear delivery/.")
    base = cargar_json(template)
    if not isinstance(base, dict):
        raise TakoError("templates/config.json no es un objeto.")
    if not config_path.is_file():
        guardar_json(config_path, base | {"proyecto": nombre})
    else:  # migración: un config viejo recibe las claves nuevas sin perder las suyas
        data = cargar_json(config_path)
        if isinstance(data, dict) and _completar(data, base):
            guardar_json(config_path, data)
    escribir_proyecto(ctx, nombre)
    escribir_gitignore(ctx)
    with estado.transaccion(ctx, "init"):  # crea state.db; rechaza un delivery/ de 0.3.2 antes de tocar nada
        if not _existe(ctx, "tablero"):
            guardar_tablero(ctx, tablero_vacio())
        if not _existe(ctx, "sesion"):
            guardar_sesion(ctx, sesion_vacia())
    sesion_md = ctx.home / "sesion.md"
    if not sesion_md.is_file():
        guardar_texto(sesion_md, "# sesión\n\nsin checkpoint\n")
