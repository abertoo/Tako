"""Subcomandos del CLI. Cada handler recibe (ctx, Args) y devuelve el texto a imprimir (o (texto, obj))."""

from __future__ import annotations

import json
import re
from pathlib import Path

from takolib import aprobaciones, auditoria, aprendizaje, checkpoint as cp, estado, contratos, evidencia, garantias, jira, locks, mascara, memoria, nacimiento, paquete as pq
from takolib import hooks as hk
from takolib import humano
from takolib.ctx import Args, Ctx
from takolib.errores import TakoError
from takolib.estados import (
    anotar_bloqueo,
    exigir_abierto,
    reemplazar_bitacora,
    set_gate,
    transicionar,
    validar_ciclo,
    validar_operacion,
    validar_tamano,
)
from takolib.cli_alta import cmd_arranque, cmd_capacidades, cmd_dashboard, cmd_init
from takolib.modelo import AREAS, ORIGENES, ROLES, TAREA_ESTADOS, TERMINALES
from takolib.siguiente import archivista_aplica, proxima
from takolib.store import (
    cargar_expediente,
    cargar_sesion,
    cargar_tablero,
    fijar_activo,
    guardar_documento_expediente,
    guardar_expediente,
    guardar_sesion,
    init_delivery,
    listar_expedientes,
    nuevo_expediente,
    resolver_id,
    tope,
)
from takolib.tokens import fuente_manual, registrar, texto_proyecto, texto_tokens
from takolib.util import ahora, guardar_json, normalizar, partir_comas, partir_pipe, se_pisan, vigentes


def _exp(ctx: Ctx, args: Args) -> dict:
    return cargar_expediente(ctx, resolver_id(ctx, args.pop_id()))


def _rutas(lista: list[str]) -> list[str]:
    """N9-54 (corrida 26): `tako lock T-01 --write "src/**,public/**"` se aceptaba y después los hooks negaban
    `src/nombres.js`, porque el lock cubre carpetas y rutas, no patrones. `carpeta/**` y `carpeta/*` son la carpeta;
    cualquier otro comodín se rechaza acá, antes de nacer a nadie."""
    salida = []
    for p in lista:
        q = p.strip().replace("\\", "/")
        while q.endswith(("/**", "/*")):
            q = q.rsplit("/", 1)[0]
        if any(c in q for c in "*?[") or q in ("", "**"):
            raise TakoError(f"`{p}` es un patrón: el lock cubre carpetas (`src`) y archivos (`src/a.js`), no comodines.")
        salida.append(q)
    return salida


def _mismo_texto(a: object, b: object) -> bool:
    norma = lambda x: " ".join(str(x or "").casefold().split()).rstrip(" .;:")  # noqa: E731
    return bool(norma(a)) and norma(a) == norma(b)


def _siguiente_item(lista: list[dict], prefijo: str) -> str:
    mayor = 0
    for item in lista:
        m = re.fullmatch(rf"{prefijo}-(\d+)", str(item.get("id") or ""))
        if m:
            mayor = max(mayor, int(m.group(1)))
    return f"{prefijo}-{mayor + 1:02d}"


def _texto_libre(args: Args, nombre: str = "--texto") -> str:
    """Texto por flag o posicional (lo que quede)."""
    valor = args.pop_val(nombre)
    if valor is None and args.items and not args.items[0].startswith("--"):
        valor = " ".join(args.items)
        args.items = []
    if not str(valor or "").strip():
        raise TakoError('falta el texto: `tako add ac "…"`.')
    return str(valor).strip()


# ---------- ciclo de vida ----------


def cmd_new(ctx: Ctx, args: Args):
    titulo = args.pop_val("--titulo", required=True)
    pedido = args.pop_val("--pedido", required=True)
    origen = args.pop_val("--origen") or "nueva"
    padre = args.pop_val("--padre")
    cola = args.pop_flag("--cola")
    args.finish()
    from takolib.store import activo_abierto

    activo = activo_abierto(ctx) if cola and not padre else None
    if activo and " ".join(pedido.split()).casefold() == " ".join(str(activo.get("pedido_original") or "").split()).casefold():
        import sys

        sys.stderr.write(f"aviso: es el mismo pedido de {activo['id']}. Si es una parte, va con `tako partir`, que los deja vinculados.\n")
    if origen not in ORIGENES:
        raise TakoError(f"origen inválido ({origen}): {' | '.join(ORIGENES)}.")
    if origen == "retrabajo" and not padre:
        raise TakoError("retrabajo pide --padre ID (el expediente hecha que se reabre).")
    if padre:
        padre_exp = cargar_expediente(ctx, padre)
    exp = nuevo_expediente(ctx, titulo, pedido, origen, padre)
    guardar_expediente(ctx, exp, en_cola=True if cola else None)
    if padre:
        padre_exp = cargar_expediente(ctx, padre)
        if exp["id"] not in padre_exp.get("hijos", []):
            padre_exp.setdefault("hijos", []).append(exp["id"])
            # El padre puede estar hecha (congelado): hijos es el único campo que se le agrega.
            guardar_documento_expediente(ctx, padre_exp)
    if not cola:
        fijar_activo(ctx, exp["id"])
    return exp["id"], {"id": exp["id"], "cola": cola}


def cmd_activo(ctx: Ctx, args: Args):
    id_ = args.pop_id()
    forzar, motivo = _forzar(args)
    args.finish()
    if id_:
        exp = cargar_expediente(ctx, id_)
        yo = locks.sesion_explicita()
        ses = cargar_sesion(ctx)
        dueno = ses.get("dueño")
        if yo and dueno and dueno != yo and locks.trabajo_vivo(ctx, dueno):
            if not forzar:
                raise TakoError(
                    f"la sesión {dueno} tiene trabajo vivo (nacimiento o lease) en {ses.get('expediente_activo')}: "
                    'no se le cambia el activo. `tako activo ID --forzar --motivo "…"` si hace falta.'
                )
            estado_tx = ctx.tx
            if estado_tx is not None:
                estado_tx.comando = "activo_forzado"
            auditoria.registrar(ctx.home, tipo="forzado", comando="activo", actor="control", sesion=yo,
                                motivo=f"activo {id_} sobre la sesión {dueno}: {motivo}", entrada=id_)
        fijar_activo(ctx, id_)
        if yo and dueno != yo:
            ses = cargar_sesion(ctx)
            ses["dueño"] = yo
            guardar_sesion(ctx, ses)
        if exp.get("estado") not in TERMINALES:
            guardar_expediente(ctx, exp, en_cola=False)
        return f"activo {id_}"
    activo = cargar_sesion(ctx).get("expediente_activo")
    return str(activo or "sin expediente activo")


def cmd_get(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    campo = args.items.pop(0) if args.items else None
    args.finish()
    valor: object = exp
    if campo:
        partes = campo.split(".")
        partes[0] = {"ac": "aceptacion", "dec": "decisiones"}.get(partes[0], partes[0])  # L11
        for parte in partes:
            if isinstance(valor, dict) and parte in valor:
                valor = valor[parte]
            else:
                raise TakoError(f"no existe el campo {campo} en {exp['id']}.")
    if isinstance(valor, (dict, list)):
        return json.dumps(valor, ensure_ascii=False, indent=2), valor
    return ("" if valor is None else str(valor)), valor


_ESCALARES = (
    "estado", "operacion", "tamano", "ciclo", "turno", "objetivo", "objetivo_unico", "paso_actual",
    "guardian_trigger", "titulo", "origen", "padre", "ciclo_salteado",
)


def _bool(valor: str) -> bool:
    if valor.casefold() in ("true", "si", "sí", "1", "yes"):
        return True
    if valor.casefold() in ("false", "no", "0"):
        return False
    raise TakoError(f"valor booleano inválido ({valor}): si | no.")


def cmd_set(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    exigir_abierto(exp)
    pares = list(args.items)
    args.items = []
    if not pares:
        raise TakoError("falta campo=valor: `tako set operacion=fix-defect tamano=chica`.")
    hechos = []
    a_despliegue = False
    for par in pares:
        if "=" not in par:
            raise TakoError(f"`{par}` no es campo=valor.")
        campo, valor = par.split("=", 1)
        campo, valor = campo.strip(), valor.strip()
        if campo not in _ESCALARES:
            raise TakoError(
                f"`tako set` no toca {campo}: escalares = {', '.join(_ESCALARES)}. "
                "Listas con `tako add`, gates con `tako gate`, bitácora con `tako bitacora`."
            )
        if campo == "estado":
            previo = exp.get("estado")
            transicionar(exp, valor, ctx_info={"project": ctx.project})
            if valor == "pendiente_despliegue" and previo != valor:
                exp["runbook"] = runbook(ctx)  # L8: el comentario de Jira; falla (sin guardar) si proyecto.md no tiene los comandos
                a_despliegue = True
        elif campo == "operacion":
            validar_operacion(valor)
            exp["operacion"] = valor
        elif campo == "tamano":
            validar_tamano(valor)
            exp["tamano"] = valor
        elif campo == "ciclo":
            validar_ciclo(valor)
            exp["ciclo"] = valor
        elif campo == "ciclo_salteado":
            validar_ciclo(valor)
            if valor not in exp.setdefault("ciclos_salteados", []):
                exp["ciclos_salteados"].append(valor)
        elif campo == "guardian_trigger":
            exp[campo] = _bool(valor)
        elif campo == "origen":
            if valor not in ORIGENES:
                raise TakoError(f"origen inválido ({valor}): {' | '.join(ORIGENES)}.")
            exp["origen"] = valor
        elif campo == "padre":
            cargar_expediente(ctx, valor)
            exp["padre"] = valor
        else:
            exp[campo] = valor or None if campo in ("turno", "paso_actual") else valor
        hechos.append(f"{campo}={valor}")
    guardar_expediente(ctx, exp)
    if a_despliegue:
        # N9-34 (corrida 17): con G2 aprobado la pieza no se escribe más, pero los locks seguían hasta `hecha` y el
        # expediente siguiente del mismo pedido esperó 7,5 minutos a que venciera un lease. Una correctiva los vuelve a tomar.
        locks.soltar(ctx, exp, None)
        hechos.append("locks sueltos")
    if exp.get("estado") == "hecha":
        _al_cerrar(ctx, exp)
    return f"{exp['id']} " + " ".join(hechos)


def _al_cerrar(ctx: Ctx, exp: dict) -> None:
    # De una tarea hecha quedan objetivo, AC, DEC y lección en el índice. No el plan ni el diff.
    try:
        memoria.reindexar(ctx, exp)
        memoria.reindexar_lecciones(ctx)
    except Exception:
        pass
    cp.tomar_foto(ctx, "etapa")
    # N9-18 (triviales de rc.15 y rc.16): la sesión se apagó con el expediente en pendiente_despliegue y dejó HALT.
    # La persona lo cerró después, y el pedido siguiente arrancó con un HALT que ya no protegía nada.
    if cp.hay_halt(ctx):
        from takolib.modelo import TERMINALES
        from takolib.store import listar_expedientes

        if not any(e.get("estado") not in TERMINALES for e in listar_expedientes(ctx) if e.get("id") != exp.get("id")):
            cp.path_halt(ctx).unlink(missing_ok=True)


def cmd_hecha(ctx: Ctx, args: Args):
    """L8: pendiente_despliegue → hecha. Solo el usuario, después de probar el runbook. Suelta los locks."""
    argv = ["hecha", *args.items]
    exp = _exp(ctx, args)
    if args.pop_flag("--auto"):
        raise TakoError("hecha no admite --auto: la confirma el usuario después de probar (`tako hecha --probado`).")
    probado = args.pop_flag("--probado")
    args.finish()
    transicionar(exp, "hecha", probado=probado)
    if probado:
        humano.exigir_humano(ctx, "hecha", argv)  # GOV-01: confirmar que se probó lo decide la persona
    locks.soltar(ctx, exp, None)  # guarda
    _al_cerrar(ctx, exp)
    return f"{exp['id']} hecha"


def _mide(exp: dict, crudo: str | None) -> list[str]:
    """Los AC que el plan mide con una T, y por ella en su ola."""
    ids, hay = partir_comas(crudo), [str(a.get("id")) for a in vigentes(exp.get("aceptacion"))]
    for ac in ids:
        if ac not in hay:
            raise TakoError(f"--mide {ac}: no existe ese AC en el L0 (`tako get aceptacion`).")
    return ids


def cmd_add(ctx: Ctx, args: Args):
    id_ = args.pop_id()
    if not args.items:
        raise TakoError("falta el tipo: req | ac | dec | sup | limite | tarea.")
    tipo = args.items.pop(0)
    if id_ is None:
        id_ = args.pop_id()
    exp = cargar_expediente(ctx, resolver_id(ctx, id_))
    exigir_abierto(exp)
    if tipo == "tarea":
        ola = args.pop_val("--ola") or "1"
        pieza = args.pop_val("--pieza", required=True)
        criterio = args.pop_val("--criterio", required=True)
        depende = partir_comas(args.pop_val("--depende"))
        writes = [normalizar(ctx.project, p) for p in _rutas(partir_comas(args.pop_val("--write")))]
        reads = [normalizar(ctx.project, p) for p in partir_comas(args.pop_val("--read"))]
        pedido_id = args.pop_val("--id")
        mide = _mide(exp, args.pop_val("--mide"))
        maqueta = args.pop_val("--maqueta")
        args.finish()
        if maqueta is not None:
            maqueta = normalizar(ctx.project, maqueta)
            if Path(maqueta).is_absolute() or not (ctx.project / maqueta).is_file():
                raise TakoError(f"--maqueta {maqueta}: tiene que ser un archivo del repo.")
            if maqueta not in reads:
                reads.append(maqueta)
        if not ola.isdigit() or int(ola) < 1:
            raise TakoError("--ola es un entero ≥ 1.")
        ids = [t.get("id") for t in exp.get("tareas") or []]
        for dep in depende:
            if dep not in ids:
                raise TakoError(f"--depende {dep}: no existe esa T.")
        for t in exp.get("tareas") or []:
            if t.get("ola") != int(ola) or t["id"] in depende:
                continue
            pisa = [w for w in writes for o in t.get("files_write") or [] if se_pisan(ctx.project, w, o)]
            if pisa:
                raise TakoError(
                    f"{pisa[0]} ya es write de {t['id']} en la ola {ola}: en serie, con `--depende {t['id']}`."
                )
        if pedido_id is not None:
            if not re.fullmatch(r"T-\d{2,}", pedido_id) or pedido_id in ids:
                raise TakoError(f"--id {pedido_id}: tiene que ser T-NN y no existir.")
        nuevo = pedido_id or _siguiente_item(exp.get("tareas") or [], "T")
        if nuevo in depende:
            raise TakoError(f"{nuevo} no puede depender de sí misma.")
        tarea_nueva = {
            "id": nuevo, "ola": int(ola), "depende": depende, "pieza": pieza, "criterio": criterio,
            "files_write": writes, "files_read": reads, "estado": "pendiente", **({"mide": mide} if mide else {}),
            **({"maqueta": maqueta} if maqueta else {}),
        }
        garantias.exigir_sin_ciclos([*(exp.get("tareas") or []), tarea_nueva])
        exp.setdefault("tareas", []).append(tarea_nueva)
        # Una T nueva (p. ej. mitigación) cambia la pieza: el Guardián vuelve a correr.
        exp["guardian_corrio"] = False
        exp.pop("guardian_veredicto", None)
        guardar_expediente(ctx, exp)
        return nuevo
    nuevo_explicito = args.pop_flag("--nuevo") if tipo in ("req", "sup", "dec") else False
    lockear = args.pop_flag("--lock") if tipo == "dec" else False
    requiere = args.pop_flag("--requiere-aprobacion") if tipo == "dec" else False
    texto = _texto_libre(args)
    args.finish()
    if tipo == "limite":
        exp.setdefault("limites", []).append(texto)
        guardar_expediente(ctx, exp)
        return f"limite {len(exp['limites'])}"
    mapa = {
        "req": ("requisitos", "REQ"), "ac": ("aceptacion", "AC"),
        "dec": ("decisiones", "DEC"), "sup": ("supuestos", "SUP"),
    }
    if tipo not in mapa:
        raise TakoError(f"tipo inválido ({tipo}): req | ac | dec | sup | limite | tarea.")
    campo, prefijo = mapa[tipo]
    nuevo = _siguiente_item(exp.get(campo) or [], prefijo)
    texto = re.sub(rf"^\s*{prefijo}-\d+\s*[:.\-]?\s*", "", texto)  # J7: el id lo pone el CLI
    # N9-40 (corrida 19): `cerrar` ya había cargado los REQ y SUP del Definidor y Control los volvió a cargar;
    # quedaron duplicados sin forma de quitarlos. El mismo texto no se agrega dos veces.
    igual = next((x for x in vigentes(exp.get(campo)) if _mismo_texto(x.get("texto"), texto)), None)
    if igual is not None:
        return f"{igual.get('id')} (ya estaba, no se duplica)"
    oficio = {"req": "definidor", "sup": "definidor", "dec": "disenador"}.get(tipo)
    del_contrato = [str(x.get("id")) for x in vigentes(exp.get(campo)) if oficio and x.get("fuente") == oficio]
    if del_contrato and not nuevo_explicito:
        # N9-59 (corrida 28): Control encadenó `cerrar` y `add req` sin leer el aviso, y volvió a cargar los REQ del
        # Definidor con otras palabras; el texto distinto pasó como nuevo y quedaron duplicados. N9-68 (corrida 31):
        # lo mismo con las DEC que `cerrar` del Diseñador ya había cargado.
        raise TakoError(f"{', '.join(del_contrato)} ya vienen del contrato del {'Diseñador' if tipo == 'dec' else 'Definidor'} (`tako get {campo}`). "
                        f"Si este {prefijo} es otro (por ejemplo, de una respuesta de la persona): `tako add {tipo} --nuevo \"…\"`; "
                        f"si reemplaza a uno: `tako retirar {prefijo}-NN --motivo \"…\"` y después `--nuevo`.")
    item = {"id": nuevo, "texto": texto}
    if tipo == "dec":
        item["lockeada"] = lockear
        item["requiere_aprobacion"] = requiere  # GOV-03: bloquea planeada/en_curso/pendiente_despliegue hasta `tako aprobar DEC-NN`
    exp.setdefault(campo, []).append(item)
    guardar_expediente(ctx, exp)
    return nuevo


def cmd_dec_lock(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    exigir_abierto(exp)
    if not args.items:
        raise TakoError("falta el id: `tako dec-lock DEC-01`.")
    dec_id = args.items.pop(0)
    args.finish()
    for dec in exp.get("decisiones") or []:
        if dec.get("id") == dec_id:
            dec["lockeada"] = True
            guardar_expediente(ctx, exp)
            return f"{dec_id} lockeada"
    raise TakoError(f"no existe {dec_id}: `tako add dec \"…\"` primero.")


_CAMPO_DE = {"REQ": "requisitos", "AC": "aceptacion", "SUP": "supuestos", "DEC": "decisiones"}


def cmd_retirar(ctx: Ctx, args: Args):
    """N9-49 (corrida 23): un AC reemplazado en G0 seguía exigido por el Verificador y por G2, y el expediente quedó
    bloqueado. También sirve para un REQ o SUP duplicado (N9-40). Lo retirado no se borra: queda con su motivo, deja de
    exigirse y de mostrarse, y como cambia el contenido de G0, esa aprobación vuelve a pedirse a la persona."""
    exp = _exp(ctx, args)
    exigir_abierto(exp)
    motivo = args.pop_val("--motivo")
    por = args.pop_val("--por")
    if not args.items:
        raise TakoError('uso: `tako retirar AC-07 --motivo "…" [--por AC-17]`.')
    item_id = args.items.pop(0)
    args.finish()
    if not (motivo or "").strip():
        raise TakoError("retirar pide --motivo: queda en el expediente y en la bitácora.")
    prefijo = item_id.split("-", 1)[0].upper()
    campo = _CAMPO_DE.get(prefijo)
    if campo is None:
        raise TakoError(f"{item_id}: se retiran REQ, AC, SUP o DEC.")
    item = next((x for x in exp.get(campo) or [] if x.get("id") == item_id), None)
    if item is None:
        raise TakoError(f"no existe {item_id}.")
    if item.get("retirado"):
        raise TakoError(f"{item_id} ya está retirado ({item.get('motivo_retiro')}).")
    if por and not any(x.get("id") == por for x in vigentes(exp.get(campo))):
        raise TakoError(f"--por {por}: no hay un {prefijo} vigente con ese id.")
    if campo == "aceptacion" and len(vigentes(exp.get(campo))) <= 1:
        raise TakoError("no se retira el único AC vigente: agregá el que lo reemplaza primero (`tako add ac …`).")
    item.update({"retirado": True, "motivo_retiro": " ".join(motivo.split()), "retirado_por": por, "retirado_en": ahora()})
    reemplazar_bitacora(exp, f"retiro {item_id}" + (f" (lo reemplaza {por})" if por else ""), " ".join(motivo.split()), "", int(tope(ctx, "bitacora")))
    guardar_expediente(ctx, exp)
    aviso = ""
    if campo == "aceptacion" and (exp.get("gates") or {}).get("g0") == "aprobado":
        aviso = " G0 cambió: la persona lo aprueba de nuevo (`tako gate g0 solicitar`)."
    return f"{item_id} retirado" + (f" (lo reemplaza {por})" if por else "") + "." + aviso


def cmd_tarea(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    exigir_abierto(exp)
    nuevas_deps, mide = args.pop_val("--depende"), args.pop_val("--mide")
    if mide is not None:
        cual = args.items.pop(0) if args.items else None
        tarea = next((t for t in exp.get("tareas") or [] if t.get("id") == cual), None)
        args.finish()
        if tarea is None or nuevas_deps is not None:
            raise TakoError("uso: `tako tarea T-01 --mide AC-01,AC-02`, con una T que exista.")
        tarea["mide"] = _mide(exp, mide)
        guardar_expediente(ctx, exp)
        return f"{tarea['id']} mide {', '.join(tarea['mide']) or '-'}"
    if nuevas_deps is not None:
        if not args.items:
            raise TakoError("uso: `tako tarea T-01 --depende T-02,T-03`.")
        tarea_id = args.items.pop(0)
        args.finish()
        deps = partir_comas(nuevas_deps)
        tareas = exp.get("tareas") or []
        ids = [t.get("id") for t in tareas]
        if tarea_id not in ids:
            raise TakoError(f"no existe {tarea_id}.")
        for dep in deps:
            if dep not in ids:
                raise TakoError(f"--depende {dep}: no existe esa T.")
        if tarea_id in deps:
            raise TakoError(f"{tarea_id} no puede depender de sí misma.")
        candidatas = [{**t, "depende": deps} if t.get("id") == tarea_id else t for t in tareas]
        garantias.exigir_sin_ciclos(candidatas)
        for t in tareas:
            if t.get("id") == tarea_id:
                t["depende"] = deps
        guardar_expediente(ctx, exp)
        return f"{tarea_id} depende {','.join(deps) or '-'}"
    if len(args.items) < 2:
        raise TakoError("uso: `tako tarea T-01 pendiente|lista|entra`.")
    tarea_id, estado = args.items.pop(0), args.items.pop(0)
    args.finish()
    if estado not in TAREA_ESTADOS:
        raise TakoError(f"estado de tarea inválido ({estado}): {' | '.join(TAREA_ESTADOS)}.")
    for tarea in exp.get("tareas") or []:
        if tarea.get("id") == tarea_id:
            if estado == "entra" and tarea.get("veredicto") != "ENTRA":
                raise TakoError(
                    f"{tarea_id} no tiene ENTRA del Verificador (último: {tarea.get('veredicto') or 'sin medir'}): "
                    "nacé al Verificador y cerralo con su informe."
                )
            tarea["estado"] = estado
            ola = [t for t in exp.get("tareas") or [] if t.get("ola") == tarea.get("ola")]
            # D-C: las vueltas son de cada T; que una T o una ola entre no reinicia las de las otras.
            guardar_expediente(ctx, exp)
            return f"{tarea_id} {estado}"
    raise TakoError(f"no existe {tarea_id}.")


def cmd_mascara(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    exigir_abierto(exp)
    ui = args.pop_flag("--ui-datos")
    cambia = args.pop_flag("--cambia-ac")
    i = args.items.index("--trigger") if "--trigger" in args.items else None
    nombres = partir_comas(args.items.pop(i + 1)) if i is not None and i + 1 < len(args.items) and not args.items[i + 1].startswith("--") else []
    nombres = [n.casefold() for n in nombres]
    if set(nombres) - set(pq.SUPERFICIES):
        raise TakoError(f"--trigger va con una o más de: {', '.join(pq.SUPERFICIES)}.")
    trigger = args.pop_flag("--trigger")
    deps = args.pop_flag("--dependencias")
    args.finish()
    m = mascara.calcular(exp.get("operacion"), exp.get("tamano"), ui, cambia, trigger, deps)
    exp["mascara"] = m
    exp["guardian_trigger"] = trigger
    exp["guardian_superficies"] = nombres
    from takolib import lab_evidencia, lab_mundo

    exp["campana"] = lab_evidencia.nivel_campana(exp)  # sale de la misma máscara: no se pide nada nuevo
    exp["lab_activo"] = lab_mundo.raiz(ctx).is_dir()
    guardar_expediente(ctx, exp)
    corren = [r for r in ROLES if m[r] in ("si", "trigger")]
    cortos = [r for r in ROLES if m[r] == "corto"]
    texto = (
        f"MÁSCARA {exp['id']} corre: {', '.join(corren) or '-'}"
        + (f" · corto (lo hace Control): {', '.join(cortos)}" if cortos else "")
        + f" · no corre: {', '.join(r for r in ROLES if m[r] == 'no') or '-'}"
        + f" · guardian_trigger={'si' if trigger else 'no'} · ensayo={exp['campana']}"
    )
    return texto, m


def _gate_valido(gate: str) -> str:
    if gate not in ("g0", "g1", "g2"):
        raise TakoError("gate inválido: usá g0, g1 o g2.")
    return gate


def _decidir(ctx: Ctx, exp: dict, pedidos: list[str], decision: str, accion: str, argv: list[str], motivo: str) -> str:
    """Aprobar, saltear o rechazar gates o DEC. Se revisan todos y después se pasa una vez por `humano.exigir_humano`: o valen todos,
    o no se toca ninguno."""
    exigir_abierto(exp)
    objetos = [aprobaciones.validar_objeto(exp, o) for o in pedidos]
    if len(objetos) > 1 and ("g2" in objetos or len(set(objetos)) != len(objetos)):
        raise TakoError("g2 se aprueba solo, con el trabajo ya medido." if "g2" in objetos else "hay un gate repetido.")
    previas = {o: _revisar_decision(ctx, exp, o, decision, motivo) for o in objetos}
    quien = humano.exigir_humano(ctx, accion, argv)
    for objeto in objetos:
        aprobaciones.registrar(exp, objeto, decision, quien, motivo, project=ctx.project, por=(previas[objeto] or {}).get("solicitado_por", "control"))
        exp["gates_auto"] = [g for g in exp.get("gates_auto") or [] if g != objeto]  # una persona aprobó: ya no es --auto
    guardar_expediente(ctx, exp)
    return f"{exp['id']} " + " ".join(f"{o}={decision}" for o in objetos) + f" ({quien.get('fuente')}, {quien.get('nivel')})"


def _revisar_decision(ctx: Ctx, exp: dict, objeto: str, decision: str, motivo: str) -> dict | None:
    if decision == "salteado":
        no = aprobaciones.saltear_permitido(exp, objeto)
        if no:
            raise TakoError(no)
    if decision == "rechazado" and not motivo:
        raise TakoError('rechazar pide --motivo "…".')
    pend = aprobaciones.solicitud_pendiente(exp, objeto)
    if pend is not None and decision in ("aprobado", "salteado") and pend.get("digest") != aprobaciones.digest(exp, objeto, ctx.project):
        raise TakoError(
            f"{objeto} cambió desde que se pidió la aprobación: Control corre `tako gate {objeto} solicitar` "
            "de nuevo y después aprobás lo que quedó."
        )
    return pend


def _gate_vacio(exp: dict, gate: str) -> str | None:
    """N9-12 (corrida 5): G0 se pidió con «0 límite(s) · AC: -» mientras el Definidor seguía abierto. La persona
    aprobaría una definición que no existe."""
    if gate == "g0":
        abiertos = [n.get("id") for n in cp.pendientes(exp) if n.get("rol") in ("definidor", "disenador")]
        if abiertos:
            return (f"g0 se pide con la definición cerrada: {', '.join(map(str, abiertos))} sigue abierto. "
                    "Cerralo (`tako cerrar`) y volcá sus AC antes de pedir G0.")
        if not vigentes(exp.get("aceptacion")):
            return "g0 sin AC: no hay definición que aprobar. Cargalos (`tako add ac \"…\"`) y pedí G0."
    if gate == "g1" and not exp.get("tareas"):
        return "g1 sin tareas: no hay plan que aprobar. `tako add tarea …` y pedí G1."
    return None


def cmd_gate(ctx: Ctx, args: Args):
    argv = ["gate", *args.items]
    exp = _exp(ctx, args)
    auto = args.pop_flag("--auto")
    resumen = args.pop_val("--resumen")
    reabrir = args.pop_flag("--reabrir")
    motivo = " ".join(str(args.pop_val("--motivo") or "").split())
    if len(args.items) == 1:  # consulta: no cambia nada
        gate = args.items.pop(0)
        args.finish()
        _gate_valido(gate)
        ok, por_que = aprobaciones.vigente(exp, gate, ctx.project)
        return f"{exp['id']} {gate}={exp.get('gates', {}).get(gate)} · " + ("aprobación vigente" if ok else por_que)
    if len(args.items) < 2:
        raise TakoError("uso: `tako gate g0|g1|g2` (consulta) o `tako gate gN solicitar|pendiente [--resumen \"…\"]` "
                        "(aprobar: `tako aprobar gN`).")
    gate, valor = args.items.pop(0), args.items.pop(0)
    args.finish()
    _gate_valido(gate)
    if valor == "pendiente":
        exigir_abierto(exp)
        ok, _ = aprobaciones.vigente(exp, gate, ctx.project)
        if ok and not reabrir:
            raise TakoError(
                f"{gate} ya está aprobado por la persona y vigente: `tako gate {gate}` lo consulta sin cambiarlo. "
                f"Reabrirlo anula esa aprobación: `tako gate {gate} pendiente --reabrir --motivo \"…\"`."
            )
        if reabrir and not motivo:
            raise TakoError("--reabrir exige --motivo: queda en el historial de aprobaciones.")
        if not ok and not reabrir and exp.get("gates", {}).get(gate) == "pendiente":
            # Ya está pendiente: no hay nada que reabrir. Registrar "reabierta" anularía una solicitud abierta
            # y la persona dejaría de verla (ensayo 5 de la rc.3).
            abiertas = [r for r in exp.get("aprobaciones") or [] if r.get("objeto") == gate]
            espera = " · solicitud abierta, esperando a la persona" if abiertas and abiertas[-1].get("decision") == "solicitada" else ""
            return f"{exp['id']} {gate}=pendiente (sin cambios){espera}"
    if valor == "solicitar":
        if auto:
            raise TakoError("--auto no acompaña a `solicitar`.")
        exigir_abierto(exp)
        vacio = _gate_vacio(exp, gate)
        if vacio:
            raise TakoError(vacio)
        if gate == "g2":
            # Ensayo 8 (rc.7): G2 pedido antes del empaque. Al cerrar el empaque cambió el digest y la persona
            # tuvo que aprobar dos veces. G2 se pide con el cierre completo, que es lo que la persona aprueba.
            faltan = garantias.precondiciones(exp, "pendiente_despliegue", {"project": ctx.project})
            if faltan:
                raise TakoError(
                    "g2 se pide con el cierre completo (lo que cambie después anula la aprobación): " + "; ".join(faltan)
                    + ". Seguí con eso (`tako siguiente`) y pedí G2 al final; no marques g2 pendiente."
                )
        if gate == "g1" and (sueltos := evidencia.sin_asignar(exp)):
            raise TakoError(f"el plan no dice en qué ola se mide {', '.join(sueltos)}: `tako tarea T-0N --mide AC-01,AC-02` "
                            "(uno que cruza varias T va en una de la última ola).")
        reg = aprobaciones.solicitar(exp, gate, por="control", project=ctx.project, texto=resumen or "")
        guardar_expediente(ctx, exp)
        pedido = gate
        if gate == "g1" and aprobaciones.solicitud_pendiente(exp, "g0") is not None:
            pedido = "g0 g1"  # las dos esperan a la persona: un solo comando
        return (
            f"{exp['id']} {gate} solicitado ({reg['id']}): {aprobaciones.resumen(exp, gate, ctx.project)}\n"
            f"Esperá a la persona. Aprueba {humano.para_terminal(f'tako aprobar {pedido}', ctx.project)}. "
            f"Si esta sesión de Claude Code pide permisos, también puede confirmar el pedido cuando corras `tako aprobar {pedido}`; "
            "en una sesión que no los pide (bypassPermissions, dontAsk, `claude -p`) no lo corras: el hook lo niega. Control no aprueba."
        )
    if valor not in ("pendiente", "aprobado", "salteado"):
        raise TakoError(f"valor de gate inválido ({valor}): solicitar, pendiente, aprobado o salteado.")
    if auto and valor != "aprobado":
        raise TakoError("--auto solo acompaña a `aprobado`.")
    set_gate(exp, gate, valor)  # reglas de 0.3.2: g2 nunca se saltea, g0 no en estándar/grande, expediente abierto
    if valor == "pendiente":
        aprobaciones.registrar(exp, gate, "reabierta", {"fuente": "cli", "nivel": "ninguno", "sujeto": "control"},
                               motivo or "gate pendiente", project=ctx.project)
        exp["gates"][gate] = "pendiente"
        marcas = [g for g in exp.get("gates_auto") or [] if g != gate]
        exp["gates_auto"] = marcas
        guardar_expediente(ctx, exp)
        return f"{exp['id']} {gate}=pendiente"
    if auto:
        from takolib import delegacion

        salida = delegacion.aprobar(ctx, exp, gate)
        guardar_expediente(ctx, exp)
        return salida
    # Forma vieja: alias de `tako aprobar gN` (pasa por la persona).
    salida = _decidir(ctx, exp, [gate], valor, "aprobar", argv, "alias tako gate")
    return salida


def _flujo_decidir(ctx: Ctx, args: Args, nombre: str, decision: str) -> str:
    argv = [nombre, *args.items]
    exp = _exp(ctx, args)
    motivo = " ".join(str(args.pop_val("--motivo") or "").split())
    saltear = args.pop_flag("--saltear") if nombre == "aprobar" else False
    if not args.items:
        raise TakoError(f"uso: `tako {nombre} g0|g1|g2|DEC-NN" + (" [--saltear]" if nombre == "aprobar" else "") + ' --motivo "…"`.')
    objetos = [args.items.pop(0)]
    while nombre == "aprobar" and args.items and not args.items[0].startswith("-"):
        objetos.append(args.items.pop(0))
    args.finish()
    if saltear:
        decision = "salteado"
    return _decidir(ctx, exp, objetos, decision, nombre, argv, motivo)


def cmd_aprobar(ctx: Ctx, args: Args):
    """La persona aprueba g0|g1|g2|DEC-NN (GOV-02). `--saltear` reemplaza al viejo `gate g0 salteado`."""
    return _flujo_decidir(ctx, args, "aprobar", "aprobado")


def cmd_rechazar(ctx: Ctx, args: Args):
    return _flujo_decidir(ctx, args, "rechazar", "rechazado")


def cmd_autonomia(ctx: Ctx, args: Args):
    """Quién aprueba los gates. G2 siempre la persona; G0 y G1 se pueden delegar por adelantado para tareas de bajo riesgo."""
    from takolib import delegacion

    argv = ["autonomia", *args.items]
    sub = args.items.pop(0) if args.items and not args.items[0].startswith("--") else None
    if sub == "delegar":
        return delegacion.delegar(ctx, args, argv)
    args.finish()
    if sub is None:
        return "autonomia usuario · " + delegacion.texto(ctx)
    if sub == "total":
        raise TakoError("no hay autonomía total: G2 lo decide siempre la persona. G0 y G1 de bajo riesgo: `tako autonomia delegar`.")
    if sub != "usuario":
        raise TakoError("uso: `tako autonomia [usuario]` o `tako autonomia delegar [--gates g0,g1] [--tamanos trivial,chica] [--dias 30] [--max 20]`.")
    humano.exigir_humano(ctx, "autonomia", argv)  # cambiar quién aprueba lo decide la persona; consultarlo no
    delegacion.retirar(ctx)
    return "autonomia usuario · " + delegacion.texto(ctx)


def cmd_causa(ctx: Ctx, args: Args):
    from takolib import causa

    exp = _exp(ctx, args)
    pares = [(tipo, args.pop_val(f"--{tipo}")) for tipo in causa.TIPOS]
    compartida = args.pop_val("--compartida")
    args.finish()
    pares = [(t, k) for t, k in pares if k]
    if not pares:
        c = exp.get("causa")
        if not c:
            return f"{exp['id']}: nace del pedido de la persona. Si resuelve algo que ya está en Jira: `tako causa --requisito CLAVE | --defecto CLAVE`."
        return f"{exp['id']}: {c['tipo']} {', '.join(c['keys'])} · {c['justificacion']}", c
    if len(pares) > 1:
        raise TakoError("una sola: --requisito o --defecto.")
    exigir_abierto(exp)
    salida = causa.fijar(ctx, exp, pares[0][0], pares[0][1].strip().upper(), compartida)
    guardar_expediente(ctx, exp)
    return salida, exp["causa"]


def _modelos_politica(ctx: Ctx, args: Args, sub: str, argv: list[str]):
    """`recomendar` solo lee. `delegar` y `modo` cambian quién decide el modelo: los corre la persona."""
    from takolib import routing, seleccion

    if sub == "recomendar":
        args.finish()
        return seleccion.recomendar(ctx, routing.modelo_para(ctx, seleccion.ROL))
    if sub == "modo":
        modo = args.items.pop(0) if args.items else ""
        args.finish()
        if modo not in routing.MODOS_ACTIVOS:
            raise TakoError("uso: `tako modelos modo manual|advisory`. Para delegar: `tako modelos delegar MODELO`.")
        quien = humano.exigir_humano(ctx, "modelos", argv)
        texto = seleccion.volver(ctx, modo)
    else:
        modo, crudos = args.pop_val("--modo") or "delegated", [args.pop_val(f) or v for f, v in (("--explorar", "0.2"), ("--margen", "0.05"), ("--mejora", "0.2"))]
        modelo = args.items.pop(0) if args.items and not args.items[0].startswith("--") else ""
        args.finish()
        try:
            explorar, margen, mejora = (float(x) for x in crudos)
        except ValueError:
            raise TakoError("--explorar, --margen y --mejora son números entre 0 y 1.") from None
        pol = routing.politica(ctx)
        if not modelo or not routing._utilizable(pol, modelo):
            raise TakoError(f"{modelo or 'falta el modelo'}: primero la persona lo prueba con `tako modelos probar MODELO`.")
        if modelo == routing.modelo_para(ctx, seleccion.ROL):
            raise TakoError(f"{modelo} ya es el modelo del Constructor.")
        quien = humano.exigir_humano(ctx, "modelos", argv)
        texto = seleccion.delegar(ctx, modelo, modo, explorar, margen, mejora, quien)
    auditoria.registrar(ctx.home, tipo="routing", comando=f"modelos {sub}", actor=quien.get("sujeto") or "persona", motivo=texto)
    return texto


def cmd_modelos(ctx: Ctx, args: Args):
    """A4/C2: los modelos los define la persona por proyecto y cada uno se habilita después de una prueba.
    `tako modelos` consulta; `probar`, `asignar` y `quitar` los corre la persona."""
    from takolib import routing
    from takolib.modelo import ROLES
    from takolib.util import cargar_json, guardar_json

    argv = ["modelos", *args.items]
    sub = args.items.pop(0) if args.items else None
    if sub in ("recomendar", "delegar", "modo"):
        return _modelos_politica(ctx, args, sub, argv)
    runtime = args.pop_val("--runtime") or "claude-code"
    resto = list(args.items)
    args.items.clear()
    path = ctx.home / "config.json"
    data = cargar_json(path) if path.is_file() else {}
    if not isinstance(data, dict):
        data = {}
    registro = data.get("modelos_habilitados") if isinstance(data.get("modelos_habilitados"), dict) else None

    if sub is None:
        pol = routing.politica(ctx)
        from takolib import seleccion

        lineas = [f"modo {pol['modo']}" + (f" · alternativa {d['alternativa']}, {d['tareas']} tareas por lado y clase"
                                           if (d := seleccion.delegacion(ctx)) else "")]
        lineas += [f"promovido en {c}: {a['modelo']} (antes {a['de']})" for c, a in seleccion.estado(ctx)["activos"].items()]
        if registro is None:
            lineas.append("sin registro: los oficios usan la lista fija (opus, sonnet, haiku) sin prueba. "
                          "La persona habilita cada modelo con `tako modelos probar <modelo>`.")
        else:
            for alias, e in sorted(registro.items()):
                lineas.append(f"habilitado {alias} · {e.get('runtime')} · {e.get('resuelto')} · probado {e.get('probado_en')}")
            if not registro:
                lineas.append("registro vacío: ningún oficio puede nacer hasta que la persona pruebe un modelo.")
        habil = {k.casefold() for k in (registro or {})}
        codex = ((data.get("runtimes") or {}).get("codex") or {}).get("modelos") or {}
        lineas += [f"codex · {rol}: {m}" for rol, m in codex.items()]
        for rol in ROLES:
            m = pol["defaults_por_oficio"].get(rol)
            marca = "" if registro is None else (" (probado)" if str(m).casefold() in habil else " (SIN PROBAR)")
            lineas.append(f"{rol}: {m}{marca} [{pol['origen_por_oficio'].get(rol)}]")
        return "\n".join(lineas)

    if sub == "probar":
        if len(resto) != 1:
            raise TakoError("uso: `tako modelos probar <modelo> [--runtime claude-code|codex]`.")
        modelo = resto[0].strip()
        quien = humano.exigir_humano(ctx, "modelos", argv)  # habilitar un modelo amplía lo permitido (IMR-02)
        r = routing.correr_prueba(modelo, runtime)
        if not r["ok"]:
            auditoria.registrar(ctx.home, tipo="modelo_prueba", comando="modelos probar", actor=quien.get("sujeto") or "persona",
                                motivo=f"{modelo} ({runtime}) no pasó: {r['motivo']}")
            raise TakoError(f"{modelo} no queda habilitado: {r['motivo']}")
        registro = dict(registro or {})
        registro[modelo] = {"runtime": runtime, "resuelto": r.get("resuelto"), "version_runtime": r.get("version_runtime"),
                            "probado_en": ahora(), "fuente": quien.get("fuente")}
        data["modelos_habilitados"] = registro
        guardar_json(path, data)
        auditoria.registrar(ctx.home, tipo="modelo_habilitado", comando="modelos probar", actor=quien.get("sujeto") or "persona",
                            motivo=f"{modelo} ({runtime}) respondió como {r.get('resuelto')}")
        pol = routing.politica(ctx)
        sin = [] if runtime == "codex" else [f"{rol} {m}" for rol, m in pol["defaults_por_oficio"].items()
               if str(m).casefold() not in {k.casefold() for k in registro}]
        aviso = f" Oficios con un modelo sin probar: {', '.join(sin)}." if sin else ""
        return f"{modelo} habilitado ({r.get('resuelto')}, {r.get('version_runtime') or runtime}).{aviso}"

    if sub == "asignar":
        if len(resto) != 2 or (resto[0] not in ROLES and not (resto[0] == "todos" and runtime == "codex")):
            raise TakoError(f"uso: `tako modelos asignar <rol> <modelo> [--runtime codex]`; rol: {' | '.join(ROLES)} (o `todos`, en codex).")
        rol, modelo = resto[0], resto[1].strip()
        if runtime == "codex":
            if (registro or {}).get(modelo, {}).get("runtime") != "codex":
                raise TakoError(f"{modelo} no está habilitado en Codex: primero `tako modelos probar {modelo} --runtime codex`.")
            quien = humano.exigir_humano(ctx, "modelos", argv)
            destino = data.setdefault("runtimes", {}).setdefault("codex", {}).setdefault("modelos", {})
            destino.update({x: modelo for x in (ROLES if rol == "todos" else (rol,))})
            guardar_json(path, data)
            auditoria.registrar(ctx.home, tipo="modelo_asignado", comando="modelos asignar", actor=quien.get("sujeto") or "persona",
                                motivo=f"codex {rol}: {modelo}")
            return f"codex · {rol}: {modelo}"
        if registro is None or modelo.casefold() not in {k.casefold() for k in registro}:
            raise TakoError(f"{modelo} no está habilitado: primero `tako modelos probar {modelo}`.")
        quien = humano.exigir_humano(ctx, "modelos", argv)
        modelos = data.get("modelos") if isinstance(data.get("modelos"), dict) else {}
        previo = modelos.get(rol)
        modelos[rol] = modelo
        data["modelos"] = modelos
        guardar_json(path, data)
        auditoria.registrar(ctx.home, tipo="modelo_asignado", comando="modelos asignar", actor=quien.get("sujeto") or "persona",
                            motivo=f"{rol}: {previo} -> {modelo}")
        return f"{rol}: {modelo}. Los nacimientos abiertos conservan su modelo; al re-nacer, `--cambiar-modelo` lo acepta."

    if sub == "quitar":
        if len(resto) != 1:
            raise TakoError("uso: `tako modelos quitar <modelo>`.")
        modelo = resto[0].strip()
        clave = next((k for k in (registro or {}) if k.casefold() == modelo.casefold()), None)
        if clave is None:
            raise TakoError(f"{modelo} no está en el registro de modelos habilitados.")
        pol = routing.politica(ctx)
        usan = [rol for rol, m in pol["defaults_por_oficio"].items() if str(m).casefold() == modelo.casefold()]
        if usan:
            raise TakoError(f"{modelo} lo usan {', '.join(usan)}: asignales otro con `tako modelos asignar <rol> <modelo>` antes de quitarlo.")
        quien = humano.exigir_humano(ctx, "modelos", argv)
        registro = dict(registro)
        registro.pop(clave)
        data["modelos_habilitados"] = registro
        guardar_json(path, data)
        auditoria.registrar(ctx.home, tipo="modelo_quitado", comando="modelos quitar", actor=quien.get("sujeto") or "persona",
                            motivo=modelo)
        return f"{modelo} quitado del registro."

    raise TakoError("uso: `tako modelos [probar <modelo> | asignar <rol> <modelo> | quitar <modelo>]`.")


def cmd_bitacora(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    paso = args.pop_val("--paso") or ""
    quedo = args.pop_val("--quedo") or ""
    siguiente = args.pop_val("--siguiente") or ""
    args.finish()
    if not (paso or quedo or siguiente):
        b = exp.get("bitacora") or {}
        lineas = [f"QUÉ PASÓ: {l}" for l in b.get("paso") or []]
        lineas += [f"QUÉ QUEDÓ: {l}" for l in b.get("quedo") or []]
        lineas.append(f"SIGUIENTE: {b.get('siguiente') or '-'}")
        return "\n".join(lineas)
    reemplazar_bitacora(exp, paso, quedo, siguiente, int(tope(ctx, "bitacora")))
    guardar_expediente(ctx, exp)
    return f"{exp['id']} bitácora actualizada"


def cmd_artefacto(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    exigir_abierto(exp)
    if len(args.items) < 2:
        raise TakoError("uso: `tako artefacto CLAVE PATH`.")
    clave_, path = args.items.pop(0), args.items.pop(0)
    args.finish()
    rel = normalizar(ctx.project, path)
    if not (ctx.project / rel).is_file():
        raise TakoError(f"no existe {rel}: guardá el archivo antes de registrarlo.")
    exp.setdefault("artefactos", {})[clave_] = rel
    guardar_expediente(ctx, exp)
    return f"{clave_} → {rel}"


def _quitar_de_la_cola(ctx: Ctx, exp: dict) -> None:
    # enviar al final del comando haría POST del Expediente; este paso no escribe en Jira.
    if not jira.proyecto_jira(ctx):
        return
    cola = jira._cola(ctx)
    id_ = exp.get("id")
    if not id_ or id_ not in cola:
        return
    cola.pop(id_, None)
    guardar_json(jira._cola_path(ctx), cola)


def cmd_siguiente(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    args.finish()
    etapa, razon = proxima(exp)
    if not (exp.get("jira") or {}).get("feature") and archivista_aplica(exp, ctx):
        _quitar_de_la_cola(ctx, exp)
    if exp.get("estado") == "bloqueada":
        return f"ESPERAR: bloqueada ({exp.get('bloqueo') or 'pausa'})", {"etapa": "esperar"}
    gate = cp.gate_pendiente(exp)
    if gate:
        falta = f" sin pedido registrado: `tako gate {gate} solicitar`" if cp.sin_pedido(exp, gate) else ""
        return f"ESPERAR: gate {gate} pendiente{falta}", {"etapa": "esperar"}
    return f"{etapa}: {razon}", {"etapa": etapa, "razon": razon}


# ---------- paquete / nacimiento ----------


def _args_paquete(args: Args):
    rol = args.pop_val("--rol", required=True)
    tarea = args.pop_val("--tarea")
    hacer = args.pop_val("--hacer", required=True)
    lee = partir_comas(args.pop_val("--lee"))
    caminos = args.pop_val("--caminos")
    nudo = None
    quorum = False
    if "--quorum" in args.items:
        i = args.items.index("--quorum")
        if i + 1 < len(args.items) and not args.items[i + 1].startswith("--"):
            nudo = args.pop_val("--quorum")
        else:
            args.pop_flag("--quorum")
        quorum = True
        if not nudo:
            nudo = hacer
    return rol, tarea, hacer, lee, quorum, nudo, caminos


def cmd_paquete(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    rol, tarea, hacer, lee, quorum, nudo, caminos = _args_paquete(args)
    args.finish()
    lee_n = [normalizar(ctx.project, p) for p in lee]
    _, path = pq.escribir(ctx, exp, rol, hacer, lee_n, tarea, nudo if quorum else None, caminos, "P")
    return path


def _atar_nacimiento(ctx: Ctx, id_: str, nac_id: str, rol: str, tarea: str | None, quorum: bool) -> None:
    """STATE-06: un nacimiento vivo pertenece a una sesión; STATE-02: sus leases pasan a ser del nacimiento."""
    fresco = cargar_expediente(ctx, id_)
    yo = locks.sesion_actual(ctx)
    cambio = False
    for nac in cp.nacimientos(fresco):
        if nac.get("id") == nac_id and nac.get("sesion") != yo:
            nac["sesion"] = yo
            cambio = True
    if rol == "constructor" and tarea and not quorum:
        cambio = locks.vincular(ctx, fresco, tarea, nac_id) or cambio
    if cambio:
        guardar_documento_expediente(ctx, fresco)


def cmd_nacer(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    paso = args.pop_val("--paso")
    paralelo = args.pop_flag("--paralelo")
    cambiar_modelo = args.pop_flag("--cambiar-modelo")
    motivo_modelo = args.pop_val("--motivo")
    runtime, perfil = args.pop_val("--runtime"), args.pop_val("--perfil")
    rol, tarea, hacer, lee, quorum, nudo, caminos = _args_paquete(args)
    args.finish()
    out = nacimiento.nacer(
        ctx, exp, rol, paso, tarea, hacer, lee, paralelo, quorum, nudo, caminos, cambiar_modelo, motivo_modelo, runtime, perfil
    )
    _atar_nacimiento(ctx, exp["id"], out["nacimiento"], rol, tarea, quorum)
    if rol == "archivista":
        fresco = cargar_expediente(ctx, exp["id"])
        if not (fresco.get("jira") or {}).get("feature"):
            _quitar_de_la_cola(ctx, fresco)
    return _texto_nacer(out, rol), out


def _texto_nacer(out: dict, rol: str) -> str:
    texto = (
        f"NACIMIENTO {out['nacimiento']} {rol}{' (re-nace, mismo paquete)' if out['renace'] else ''}\n"
        f"PAQUETE {out['paquete']}\n"
    )
    if out["runtime"] == "claude-code":
        texto += f"subagent_type {out['subagent_type']}\nmodel {out['model']}\nprompt PAQUETE: {out['paquete']}"
    else:  # ese runtime no da un subagente limpio: el oficio corre en una sesión propia
        texto += f"runtime {out['runtime']} · model {out['model']}\nSIGUE `tako despachar {out['nacimiento']}`"
    if out.get("aviso_modelo"):
        texto += f"\nAVISO modelo: {out['aviso_modelo']}"
    return texto


def cmd_despachar(ctx: Ctx, args: Args):
    """Abre una sesión propia para un nacimiento vivo. Puede tardar: no toma el lock mientras corre."""
    from takolib import despacho

    exp = _exp(ctx, args)
    sin_nativo = args.pop_flag("--sin-objetivo-nativo")
    nac_id = args.items.pop(0) if args.items else None
    args.finish()
    return despacho.despachar(ctx, exp["id"], nac_id, nativo=not sin_nativo)


def cmd_validar(ctx: Ctx, args: Args):
    id_ = args.pop_id()
    rol = args.pop_val("--rol", required=True)
    if not args.items:
        raise TakoError("falta el archivo: `tako validar --rol R ARCHIVO` (o `-` para stdin).")
    archivo = args.items.pop(0)
    args.finish()
    exp = None
    try:
        exp = cargar_expediente(ctx, resolver_id(ctx, id_))
    except TakoError:
        exp = None
    texto = contratos.leer_archivo(archivo, ctx.project)
    huecos = contratos.validar(rol, texto, exp, project=ctx.project if rol == "constructor" else None)
    from takolib import lab

    huecos += lab.problemas(ctx)
    if huecos:
        raise TakoError("contrato de " + rol + " con huecos: " + "; ".join(huecos) + ".")
    return f"contrato de {rol} válido", {"ok": True}


def _forzar(args: Args) -> tuple[bool, str]:
    forzar = args.pop_flag("--forzar")
    motivo = " ".join(str(args.pop_val("--motivo") or "").split())
    if forzar and not motivo:
        raise TakoError('--forzar pide --motivo "…".')
    if motivo and not forzar:
        raise TakoError("--motivo solo va con --forzar.")
    return forzar, motivo


def _exigir_sesion_del_nacimiento(ctx: Ctx, exp: dict, clave_: str | None, nac_id: str | None, forzar: bool, motivo: str) -> None:
    """STATE-06: una sesión no cierra el nacimiento de otra sin `--forzar --motivo`. Solo se exige con identidad
    explícita (CLAUDE_CODE_SESSION_ID): sin ella no se distingue una sesión de otra."""
    yo = locks.sesion_explicita()
    if not yo:
        return
    try:
        nac = nacimiento._buscar(exp, nac_id, clave_)
    except TakoError:
        return  # el error de "qué nacimiento" lo da `cerrar`
    dueno = nac.get("sesion")
    if not dueno or dueno == yo:
        return
    if not forzar:
        raise TakoError(
            f"el nacimiento {nac.get('id')} ({nac.get('rol')}) es de la sesión {dueno}: no lo cierra otra sesión. "
            '`tako cerrar … --forzar --motivo "…"` si esa sesión murió.'
        )
    if ctx.tx is not None:
        ctx.tx.comando = "cerrar_forzado"
    auditoria.registrar(ctx.home, tipo="forzado", comando="cerrar", actor="control", sesion=yo,
                        motivo=f"cerrar {nac.get('id')} de la sesión {dueno}: {motivo}", entrada=nac.get("id"))


def cmd_cerrar(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    clave_ = args.pop_val("--artefacto")
    archivo = args.pop_val("--archivo")
    ent = args.pop_val("--in")
    sal = args.pop_val("--out")
    nac_id = args.pop_val("--nacimiento")
    forzar, motivo = _forzar(args)
    args.finish()
    _exigir_sesion_del_nacimiento(ctx, exp, clave_, nac_id, forzar, motivo)
    for nombre, valor in (("--in", ent), ("--out", sal)):
        if valor is not None and not valor.isdigit():
            raise TakoError(f"{nombre} es un entero ≥ 0.")
    era_archivista = any(n.get("rol") == "archivista" for n in cp.pendientes(exp))
    texto = nacimiento.cerrar(
        ctx, exp, clave_, archivo,
        int(ent) if ent is not None else None,
        int(sal) if sal is not None else None,
        nac_id,
        forzar=forzar,
        motivo_forzado=motivo,
    )
    if era_archivista:
        fresco = cargar_expediente(ctx, exp["id"])
        if not (fresco.get("jira") or {}).get("feature"):
            _quitar_de_la_cola(ctx, fresco)
    return texto


# ---------- locks, vueltas, bloqueo ----------


def cmd_lock(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    if not args.items or args.items[0].startswith("--"):
        raise TakoError("uso: `tako lock T-01 [--write a,b] [--read c] [--ttl SEGUNDOS]`.")
    tarea_id = args.items.pop(0)
    w = args.pop_val("--write")
    r = args.pop_val("--read")
    ttl_txt = args.pop_val("--ttl")
    args.finish()
    if ttl_txt is not None and not ttl_txt.isdigit():
        raise TakoError("--ttl es un entero de segundos > 0.")
    writes = _rutas(partir_comas(w)) if w is not None else None
    reads = _rutas(partir_comas(r)) if r is not None else None
    locks.tomar(ctx, exp, tarea_id, writes, reads, int(ttl_txt) if ttl_txt is not None else None)
    exp = cargar_expediente(ctx, exp["id"])
    return f"lock {tarea_id}: " + ", ".join(
        f"{lk['modo']} {lk['path']} #{lk.get('fencing', '-')} hasta {lk.get('expira', '-')}"
        for lk in exp.get("locks") or [] if lk.get("tarea") == tarea_id
    )


def cmd_unlock(ctx: Ctx, args: Args):
    argv = ["unlock", *args.items]
    exp = _exp(ctx, args)
    forzar, motivo = _forzar(args)
    tarea_id = args.items.pop(0) if args.items else None
    args.finish()
    if forzar:
        humano.exigir_humano(ctx, "unlock_forzado", argv)
    locks.liberar(ctx, exp, tarea_id, forzar, motivo)
    if forzar:
        auditoria.registrar(ctx.home, tipo="forzado", comando="unlock", actor="control",
                            sesion=locks.sesion_actual(ctx), motivo=f"unlock {exp['id']} {tarea_id or '(todos)'}: {motivo}",
                            entrada=f"{exp['id']} {tarea_id or ''}")
    return f"unlock {exp['id']} {tarea_id or '(todos)'}"


def cmd_auditoria(ctx: Ctx, args: Args):
    """Lee delivery/.tako/denegaciones.jsonl (ADV-09). Solo lee."""
    n = args.pop_val("--ultimas")
    args.finish()
    if n is not None and (not n.isdigit() or int(n) < 1):
        raise TakoError("--ultimas es un entero ≥ 1.")
    filas = auditoria.leer(ctx.home, int(n) if n else None)
    return auditoria.texto(filas), {"denegaciones": filas}


def _vueltas_del_expediente(exp: dict) -> int:
    """D-C (Director, 14/12): el tope cuenta por T. `vueltas` del expediente queda como la mayor de sus T,
    para el paquete, el quórum en TECHO y los lectores de 0.3.2."""
    return max([int(t.get("vueltas") or 0) for t in exp.get("tareas") or []] or [0])


def _ampliar_vueltas(ctx: Ctx, exp: dict, tarea: dict, extra: str, causa: str | None, estrategia: str | None, argv: list[str]):
    """Presupuesto adicional después del tope: finito, con la causa diagnosticada y una estrategia distinta, y autorizado."""
    limite = _limite_vueltas(ctx, tarea)
    if int(tarea.get("vueltas") or 0) < limite:
        raise TakoError(f"{tarea['id']} todavía tiene vueltas ({tarea.get('vueltas') or 0} de {limite}): el extra se pide al agotarlas.")
    if extra not in ("1", "2", "3"):
        raise TakoError("--extra va entre 1 y 3 vueltas.")
    for nombre, valor, pista in (("--causa", causa, "por qué fallaron las anteriores"), ("--estrategia", estrategia, "qué se hace distinto")):
        if not str(valor or "").strip():
            raise TakoError(f'falta {nombre} "…": {pista}.')
    previos = tarea.setdefault("presupuesto", [])
    if any(p["estrategia"].strip().casefold() == estrategia.strip().casefold() for p in previos):
        raise TakoError("esa estrategia ya se probó en esta T: hace falta una distinta.")
    quien = humano.exigir_humano(ctx, "vuelta_extra", argv)
    previos.append({"vueltas": int(extra), "causa": causa.strip(), "estrategia": estrategia.strip(), "cuando": ahora(), "autoriza": quien})
    if exp.get("estado") == "bloqueada" and str(exp.get("bloqueo") or "").startswith("TECHO"):
        exp.update(estado=exp.get("estado_previo") or "en_curso", bloqueo=None, estado_previo=None)
    guardar_expediente(ctx, exp)
    return f"{tarea['id']}: tope {limite + int(extra)} por presupuesto extra de {extra}. Estrategia: {estrategia.strip()}", tarea["presupuesto"]


def _limite_vueltas(ctx: Ctx, tarea: dict) -> int:
    return int(tope(ctx, "vueltas")) + sum(int(p.get("vueltas") or 0) for p in tarea.get("presupuesto") or [])


def cmd_vuelta(ctx: Ctx, args: Args):
    argv = ["vuelta", *args.items]
    exp = _exp(ctx, args)
    tarea_id = args.pop_val("--tarea")
    extra, causa, estrategia = (args.pop_val(f) for f in ("--extra", "--causa", "--estrategia"))
    args.finish()
    exigir_abierto(exp)
    tareas = exp.get("tareas") or []
    if tarea_id is None:
        abiertas = [t for t in tareas if t.get("estado") not in ("entra", "abandonada")]
        if len(abiertas) != 1:
            ids = ", ".join(str(t.get("id")) for t in abiertas) or "ninguna"
            raise TakoError(f"¿de qué T es la vuelta? `tako vuelta --tarea T-0N` (sin entrar: {ids}).")
        tarea = abiertas[0]
    else:
        tarea = next((t for t in tareas if t.get("id") == tarea_id), None)
        if tarea is None:
            raise TakoError(f"no existe {tarea_id}.")
    if extra is not None:
        return _ampliar_vueltas(ctx, exp, tarea, extra, causa, estrategia, argv)
    limite = _limite_vueltas(ctx, tarea)
    n = int(tarea.get("vueltas") or 0) + 1
    tarea["vueltas"] = n
    exp["vueltas"] = _vueltas_del_expediente(exp)
    if n >= limite:
        _techo(ctx, exp, n, str(tarea.get("id")))
        return (f"{tarea.get('id')} vueltas={n} TECHO: expediente bloqueada. Mostrá lo mejor, los huecos y la causa, y preguntá. "
                f"Seguir exige otra estrategia y lo autoriza la persona: `tako vuelta --tarea {tarea.get('id')} --extra N --causa … --estrategia …`.",
                {"tarea": tarea.get("id"), "vueltas": n, "techo": True})
    guardar_expediente(ctx, exp)
    return (f"{tarea.get('id')} vueltas={n} (tope {limite} por T): vuelve a Ejecutar, misma ola, misma T.",
            {"tarea": tarea.get("id"), "vueltas": n, "techo": False})


def _techo(ctx: Ctx, exp: dict, n: int, tarea_id: str | None = None) -> None:
    if exp.get("estado") != "bloqueada":
        exp["estado_previo"] = exp.get("estado")
    de = f" de {tarea_id}" if tarea_id else ""
    exp["bloqueo"] = f"TECHO{de}: ¿cerramos así, recortamos AC o otra vuelta excepcional?"
    transicionar(exp, "bloqueada")
    anotar_bloqueo(exp, f"TECHO tras {n} vueltas{de}", int(tope(ctx, "bitacora")))
    guardar_expediente(ctx, exp)


def cmd_evidencia(ctx: Ctx, args: Args):
    """QA-02: `registrar` corre el comando y guarda E-nnnn; `repetir` corre de nuevo los vencidos; `lista` e `invalidar` administran.

    `evidencia` es comando de lectura para el CLI (no toma el lock al empezar): el comando de prueba corre sin
    lock y `evidencia.registrar` guarda en una transacción corta; `invalidar` abre la suya."""
    accion = args.items.pop(0) if args.items else ""
    if accion not in ("registrar", "repetir", "lista", "invalidar"):
        raise TakoError(evidencia.USO)
    comando: list[str] = []
    if accion == "registrar":
        args.items, comando = evidencia.separar_comando(args.items)
    exp = _exp(ctx, args)
    if accion == "lista":
        return evidencia.correr_lista(ctx, exp, args)
    exigir_abierto(exp)
    if accion == "registrar":
        return evidencia.correr_registrar(ctx, exp, args, comando)
    if accion == "repetir":
        return evidencia.correr_repetir(ctx, exp, args)
    from takolib import estado

    with estado.transaccion(ctx, "evidencia"):
        exp = cargar_expediente(ctx, exp["id"])
        salida = evidencia.correr_invalidar(ctx, exp, args)
        guardar_expediente(ctx, exp)
    return salida


def cmd_correctiva(ctx: Ctx, args: Args):
    """PLAN-06 parcial (S10): un AC falló en `verificando`. T nueva en la última ola, G2 reabierto, de vuelta a en_curso."""
    exp = _exp(ctx, args)
    hallazgo = args.pop_val("--hallazgo")
    ac = args.pop_val("--ac", required=not hallazgo)
    criterio = " ".join(str(args.pop_val("--criterio", required=not hallazgo) or "").split())
    if hallazgo:  # D1: un N4 del Lab vuelve a construir solo, con el mismo tope de vueltas que cualquier tarea
        from takolib import lab

        propio, h = lab.correctiva(ctx, exp, hallazgo)
        criterio = criterio or propio
        ac = ac or (h["viola"] if str(h["viola"]).startswith("AC-") else hallazgo)
    desde = args.pop_val("--desde")
    files, defecto = args.pop_val("--files"), args.pop_val("--defecto")
    args.finish()
    exigir_abierto(exp)
    if exp.get("estado") not in ("verificando", "pendiente_despliegue"):
        raise TakoError(f"correctiva solo en `verificando`, si un AC falló al medir, o en `pendiente_despliegue`, si falló al probarlo (estado {exp.get('estado')}).")
    if defecto and not re.fullmatch(r"[A-Z][A-Z0-9_]+-\d+", defecto):
        raise TakoError("--defecto va con la clave del Defect en Jira.")
    if not hallazgo and ac not in [str(a.get("id")) for a in vigentes(exp.get("aceptacion"))]:
        raise TakoError(f"no existe {ac} en el L0: `tako get aceptacion`.")
    if hallazgo and not files:
        raise TakoError("con --hallazgo hace falta --files a,b: qué archivos corrige la tarea.")
    if not criterio:
        raise TakoError('falta --criterio "…": qué tiene que cumplir la T correctiva.')
    ref = None
    if desde is not None:
        ref = evidencia.referencia(exp, desde)
        if ref is None:
            raise TakoError(f"no existe {desde}: `tako evidencia lista`.")
        if ref.get("ac") != ac:
            raise TakoError(f"{desde} es de {ref.get('ac')}, no de {ac}.")
    origen_t = next((t for t in exp.get("tareas") or [] if ref and t.get("id") == ref.get("tarea")), None)
    # D-C: la correctiva es otra vuelta de lo que falló. Hereda el contador de la T de origen, o de las
    # correctivas anteriores del mismo AC, más uno.
    previas = [t for t in exp.get("tareas") or [] if t is origen_t or (t.get("origen") == "correctiva" and t.get("ac") == ac)]
    n = max([int(t.get("vueltas") or 0) for t in previas] or [0]) + 1
    limite = int(tope(ctx, "vueltas"))
    if n >= limite:  # la correctiva también cuenta vuelta; en el tope bloquea igual que `tako vuelta`
        if origen_t is not None:
            origen_t["vueltas"] = n
        exp["vueltas"] = max(_vueltas_del_expediente(exp), n)
        _techo(ctx, exp, n, str(origen_t.get("id")) if origen_t is not None else ac)
        return f"vueltas={n} TECHO: expediente bloqueada, sin T correctiva. Mostrá lo mejor + los huecos y preguntá.", {"vueltas": n, "techo": True}
    vivas = [t for t in exp.get("tareas") or [] if t.get("estado") != "abandonada"]
    ola = max([int(t.get("ola") or 1) for t in vivas] or [1])
    writes = [normalizar(ctx.project, p) for p in _rutas(partir_comas(files))] if files else list((origen_t or {}).get("files_write") or [])
    nuevo = _siguiente_item(exp.get("tareas") or [], "T")
    maqueta = next((t["maqueta"] for t in reversed(previas) if t.get("maqueta")), None)
    exp.setdefault("tareas", []).append({
        "id": nuevo, "ola": ola, "depende": [], "pieza": f"correctiva {ac}", "criterio": criterio,
        "files_write": writes, "files_read": [maqueta] if maqueta else [], "estado": "pendiente",
        **({"maqueta": maqueta} if maqueta else {}), "origen": "correctiva", "ac": ac, "evidencia_fallida": desde, "vueltas": n, **({"hallazgo": hallazgo} if hallazgo else {}),
    })
    exp["vueltas"] = _vueltas_del_expediente(exp)
    if defecto and defecto not in exp.setdefault("defectos", []):
        exp["defectos"].append(defecto)  # el envío lo vincula, y se cierra cuando la persona prueba
    if origen_t is not None:
        locks.soltar(ctx, exp, str(origen_t["id"]))  # la T que falló cede sus archivos a la correctiva
    invalidadas = evidencia.invalidar_de_ac(ctx.project, exp, ac, f"correctiva {nuevo}")
    reabierto = False
    regs = [r for r in aprobaciones._registros(exp, "g2") if r.get("decision") in aprobaciones._RESOLUCIONES]
    if regs and regs[-1].get("decision") in ("aprobado", "salteado"):
        aprobaciones.registrar(exp, "g2", "reabierta", None, f"correctiva {nuevo} sobre {ac}", ctx.project)
        reabierto = True
    exp["estado"] = "en_curso"  # sin `transicionar`: sumar la T cambió el digest de G1 y esta vuelta no abre G1 de nuevo
    exp["ciclo"], exp["turno"] = "ejecutar", "constructor"
    exp["guardian_corrio"] = False
    exp.pop("guardian_veredicto", None)
    if hallazgo:
        exp.pop("lab", None)  # lo corregido se vuelve a ensayar: la próxima campaña dice si quedó bien
    guardar_expediente(ctx, exp)
    return (
        f"{nuevo} correctiva de {ac} en la ola {ola} (vueltas={n}, tope {limite}); estado en_curso"
        + (f"; invalidadas {', '.join(invalidadas)}" if invalidadas else "")
        + ("; G2 reabierto" if reabierto else "")
        + f". Siguiente: `tako lock {nuevo}` y R-NACER del Constructor.",
        {"tarea": nuevo, "ola": ola, "vueltas": n, "techo": False, "invalidadas": invalidadas, "g2_reabierto": reabierto},
    )


def cmd_bloquear(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    exigir_abierto(exp)
    pregunta = args.pop_val("--pregunta", required=True)
    recomendado = args.pop_val("--recomendado")
    args.finish()
    if not str(recomendado or "").strip():  # L7: FALTAN DATOS lleva qué recomienda Control
        raise TakoError('falta --recomendado "…": qué harías vos y por qué, en una línea.')
    if exp.get("estado") != "bloqueada":
        exp["estado_previo"] = exp.get("estado")
    exp["bloqueo"] = " ".join(f"{pregunta} · RECOMENDADO: {recomendado}".split())
    transicionar(exp, "bloqueada")
    anotar_bloqueo(exp, exp["bloqueo"], int(tope(ctx, "bitacora")))
    guardar_expediente(ctx, exp)
    return f"{exp['id']} bloqueada: {exp['bloqueo']}"


def cmd_desbloquear(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    respuesta = args.pop_val("--respuesta")
    args.finish()
    if exp.get("estado") != "bloqueada":
        raise TakoError(f"{exp['id']} no está bloqueada (estado {exp.get('estado')}).")
    pregunta = str(exp.get("bloqueo") or "").strip()
    if pregunta and not str(respuesta or "").strip():
        # N9-50 (corrida 23): Control desbloqueó sin que la persona respondiera y anotó una DEC como si ella la hubiera
        # tomado. Un bloqueo con pregunta se suelta con la respuesta literal; sin respuesta, se espera.
        raise TakoError(f'el bloqueo tiene una pregunta para la persona («{pregunta[:160]}»): desbloqueá con su respuesta '
                        'literal (`tako desbloquear --respuesta "…"`). Si no respondió, esperá: no decidas por ella.')
    if pregunta:
        exp.setdefault("respuestas_bloqueo", []).append(
            {"pregunta": pregunta, "respuesta": " ".join(str(respuesta).split()), "T": ahora(), "fuente": "chat, transcrita por Control"})
        reemplazar_bitacora(exp, "desbloqueo", f"respuesta de la persona: {' '.join(str(respuesta).split())}", "", int(tope(ctx, "bitacora")))
    previo = exp.get("estado_previo") or "nueva"
    exp["estado"] = previo
    exp["bloqueo"] = None
    exp["estado_previo"] = None
    guardar_expediente(ctx, exp)
    return f"{exp['id']} vuelve a {previo}, paso {exp.get('paso_actual') or '-'}: reanudar esa etapa, no Entrada."


def cmd_pause(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    args.finish()
    exigir_abierto(exp)
    if exp.get("estado") != "bloqueada":
        exp["estado_previo"] = exp.get("estado")
        exp["bloqueo"] = None
        transicionar(exp, "bloqueada", via_pause=True)
    exp["turno"] = None
    guardar_expediente(ctx, exp)
    cp.tomar_foto(ctx, "manual")
    return f"{exp['id']} en pausa (bloqueada sin pregunta). Seguir: `tako desbloquear`."


def cmd_abandonar(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    args.finish()
    exigir_abierto(exp)
    locks.soltar(ctx, exp, None)
    exp = cargar_expediente(ctx, exp["id"])
    for nac in cp.pendientes(exp):
        nac["estado"] = "cerrado"
    exp["estado"] = "abandonada"
    exp["turno"] = None
    guardar_expediente(ctx, exp)
    try:
        memoria.purgar(ctx, exp["id"])
    except Exception:
        pass
    return f"{exp['id']} abandonada. Locks sueltos. Nadie más nace."


def _titulo_corto(texto: str, tope: int = 80) -> str:
    """Hasta `tope` caracteres, cortado en un borde de palabra y con `…` si se cortó."""
    texto = " ".join(str(texto).split())
    if len(texto) <= tope:
        return texto
    corte = texto[: tope - 1]
    if " " in corte:
        corte = corte.rsplit(" ", 1)[0]
    return corte.rstrip(" ,;:.-") + "…"


def cmd_partir(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    exigir_abierto(exp)
    objetivos = args.pop_all("--objetivo")
    titulos = args.pop_all("--titulo")
    args.finish()
    if len(objetivos) < 2:
        raise TakoError("partir pide dos o más --objetivo (frases que se puedan fallar). Con uno no se parte.")
    if titulos and len(titulos) != len(objetivos):
        raise TakoError(f"--titulo va uno por --objetivo, en el mismo orden ({len(objetivos)}), o ninguno.")
    # T5 (rc.7): el padre deja de llamarse como el pedido entero y ningún título se corta a mitad de palabra.
    titulos = [t.strip() for t in titulos] or [_titulo_corto(o) for o in objetivos]
    exp["objetivo_unico"] = objetivos[0]
    exp["titulo"] = titulos[0]
    guardar_expediente(ctx, exp)
    hijos = []
    for objetivo, titulo in zip(objetivos[1:], titulos[1:]):
        hijo = nuevo_expediente(ctx, titulo, objetivo, "nueva", exp["id"])
        hijo["objetivo_unico"] = objetivo
        # rc.12: el hijo conserva el pedido literal del usuario; su objetivo es el recorte.
        hijo["pedido_original"] = exp.get("pedido_original") or hijo.get("pedido_original")
        guardar_expediente(ctx, hijo, en_cola=True)
        hijos.append(hijo["id"])
        exp = cargar_expediente(ctx, exp["id"])
        exp.setdefault("hijos", []).append(hijo["id"])
        guardar_expediente(ctx, exp)
    return (
        f"{exp['id']} queda con: {objetivos[0]}\nen cola: " + ", ".join(hijos),
        {"padre": exp["id"], "cola": hijos},
    )


def cmd_quorum(ctx: Ctx, args: Args):
    exp = _exp(ctx, args)
    exigir_abierto(exp)
    nudo = args.pop_val("--nudo", required=True)
    voces = partir_comas(args.pop_val("--voces", required=True))
    camino = args.pop_val("--camino", required=True)
    techo = args.pop_flag("--techo")
    args.finish()
    if not 2 <= len(voces) <= 3:
        raise TakoError("quórum es de 2 o 3 voces. Nunca 7.")
    for voz in voces:
        if voz not in ROLES:
            raise TakoError(f"voz inválida ({voz}): {' | '.join(ROLES)}.")
    if len(set(voces)) != len(voces) and not (techo or int(exp.get("vueltas") or 0) >= int(tope(ctx, "vueltas"))):
        raise TakoError("dos voces del mismo oficio solo en TECHO (y máximo dos constructores).")
    ciclo = exp.get("ciclo") or "entrada"
    por = exp.setdefault("quorum_por_etapa", {})
    en_techo = techo or int(exp.get("vueltas") or 0) >= int(tope(ctx, "vueltas"))
    if int(por.get(ciclo) or 0) >= 1 and not en_techo:
        raise TakoError(f"ya hubo un quórum en la etapa {ciclo}: tope 1 por etapa salvo TECHO.")
    por[ciclo] = int(por.get(ciclo) or 0) + 1
    exp["quorum"] = {"nudo": nudo, "voces": voces, "camino": camino, "etapa": ciclo}
    guardar_expediente(ctx, exp)
    return f"quórum registrado ({ciclo}): {camino}"


# ---------- tokens, tablero, checkpoint ----------


def cmd_tokens(ctx: Ctx, args: Args):
    if args.pop_flag("--proyecto"):
        args.finish()
        tab = cargar_tablero(ctx)
        return texto_proyecto(tab), tab.get("tokens_proyecto")
    id_ = args.pop_id()
    if args.items and args.items[0] == "add":
        args.items.pop(0)
        if id_ is None:
            id_ = args.pop_id()
        area = args.pop_val("--area", required=True)
        ent = args.pop_val("--in") or "0"
        sal = args.pop_val("--out") or "0"
        fuente = args.pop_val("--fuente") or fuente_manual()
        args.finish()
        if fuente not in (fuente_manual(), "desconocido"):
            raise TakoError(f"--fuente: lo que se declara a mano es {fuente_manual()} (o desconocido), no {fuente}.")
        if area not in AREAS:
            raise TakoError(f"área inválida ({area}): {' | '.join(AREAS)}.")
        if not (ent.isdigit() and sal.isdigit()):
            raise TakoError("--in y --out son enteros ≥ 0.")
        exp = cargar_expediente(ctx, resolver_id(ctx, id_))
        tab = cargar_tablero(ctx)
        if fuente == "desconocido":
            registrar(ctx, exp, tab, area, None, None, None, fuente)
        else:
            registrar(ctx, exp, tab, area, None, int(ent), int(sal), fuente)
        guardar_expediente(ctx, exp, tab=tab)
        return f"{exp['id']} {area} {fuente} in={ent} out={sal}"
    args.finish()
    exp = cargar_expediente(ctx, resolver_id(ctx, id_))
    from takolib import contabilidad, medicion

    texto = texto_tokens(exp)
    control = contabilidad.uso_de_rol(ctx.home, exp["id"], "control")
    if control:  # N9-11: Control no pasa por `cerrar`; se mide aparte y se muestra aparte, sin sumarlo dos veces
        total = sum(int(control.get(k) or 0) for k in ("in", "out", "cache_read", "cache_creation"))
        texto += (f"\ncontrol (sesión principal, medido hasta el último turno, fuera del total de oficios) in={control['in']} "
                  f"out={control['out']} cache_read={control['cache_read']} cache_creation={control['cache_creation']} "
                  f"total={total} modelo={control.get('modelo') or '-'}")
    # N9-22 (corrida 8): un oficio cortado por el límite de la cuenta y renacido con otro id nunca se cierra, y su
    # consumo (~194 mil tokens) no tenía fila. Se mide igual: se muestra aparte, sin sumarlo al total de oficios.
    cerrados = {str(f.get("nacimiento_id")) for f in (exp.get("tokens") or {}).get("ledger") or []}
    cortados = {}
    for nac in cp.nacimientos(exp):
        if nac.get("estado") != "interrumpido" or str(nac.get("id")) in cerrados:
            continue
        uso = contabilidad.uso_de_ejecucion(ctx.home, medicion.ejecucion_de(exp["id"], str(nac["id"])))
        if uso:
            total = sum(int(uso.get(k) or 0) for k in ("in", "out", "cache_read", "cache_creation"))
            cortados[str(nac["id"])] = {**uso, "total": total}
            texto += (f"\n{nac['id']} {nac.get('rol')} cortado sin cerrar (medido, fuera del total de oficios) in={uso['in']} "
                      f"out={uso['out']} total={total} modelo={uso.get('modelo') or '-'}")
    return texto, {**(exp.get("tokens") or {}), **({"control": control} if control else {}), **({"cortados": cortados} if cortados else {})}


def cmd_tablero(ctx: Ctx, args: Args):
    args.finish()
    tab = cargar_tablero(ctx)
    activo = cargar_sesion(ctx).get("expediente_activo")
    lineas = ["TABLERO"]
    abiertos = tab.get("abiertos") or []
    if not abiertos:
        lineas.append("abiertos: -")
    for fila in abiertos:
        marca = "*" if fila.get("id") == activo else " "
        en_cola = " (cola)" if fila.get("id") in (tab.get("cola") or []) else ""
        lineas.append(
            f"{marca} {fila.get('id')} {fila.get('estado')} ciclo={fila.get('ciclo') or '-'} "
            f"turno={fila.get('turno') or '-'}{en_cola}"
        )
    lineas.append("cola: " + (", ".join(tab.get("cola") or []) or "-"))
    lks = tab.get("locks_globales") or []
    lineas.append("locks:" + ("" if lks else " -"))
    for lk in lks:
        lineas.append(f"  {lk.get('modo')} {lk.get('path')} → {lk.get('id')} {lk.get('tarea')}")
    total = (tab.get("tokens_proyecto") or {}).get("total") or {}
    lineas.append(f"tokens_proyecto: {total.get('total', 0)}")
    if cp.hay_halt(ctx):
        lineas.append("HALT presente: `tako restart`")
    return "\n".join(lineas), tab


_RUNBOOK_EXPLICACION = "Lo que el usuario corre al final"
_RUNBOOK_NO_MARCADOR = ("<…>", "<...>")


def runbook(ctx: Ctx) -> str:
    """L7: TE TOCA sale de `## Comandos del repo` en delivery/proyecto.md, con los valores reales."""
    path = ctx.home / "proyecto.md"
    texto = path.read_text(encoding="utf-8") if path.is_file() else ""
    m = re.search(r"^## Comandos del repo[ \t]*\n(.*?)(?=^## |\Z)", texto, re.S | re.M)
    if not m or not m.group(1).strip():
        raise TakoError(
            "delivery/proyecto.md no tiene `## Comandos del repo`: preguntale al usuario los comandos una vez y guardalos ahí."
        )
    # T1 (rc.7): la explicación de la plantilla ("Lo que el usuario corre al final… Mientras quede un `<…>`…")
    # no es un comando ni un marcador pendiente: no sale en TE TOCA ni hace fallar el runbook.
    lineas = [l for l in m.group(1).strip().splitlines() if not l.startswith(_RUNBOOK_EXPLICACION)]
    cuerpo = "\n".join(lineas).strip()
    faltan = [l.strip() for l in cuerpo.splitlines()
              if re.search(r"tu-dominio", l) or any(x not in _RUNBOOK_NO_MARCADOR for x in re.findall(r"<[^>\n]+>", l))]
    if faltan:
        raise TakoError(
            "faltan valores en `## Comandos del repo` (preguntalos una vez y guardalos; un paso que no aplica a "
            "este repo, como migraciones o backend en una web estática, se borra): " + " | ".join(faltan)
        )
    choques = _versiones_que_no_cierran(ctx.project, cuerpo)
    if choques:
        raise TakoError(
            "`## Comandos del repo` no coincide con lo que declara el repo: " + " | ".join(choques)
            + ". Corregí el runbook con la versión del repo (no la de memoria)."
        )
    return "TE TOCA\n" + cuerpo


def _version_minima(texto: str) -> tuple[int, ...] | None:
    m = re.search(r"(\d+)(?:\.(\d+))?", texto or "")
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2))) if m.group(2) is not None else (int(m.group(1)),)


def _versiones_que_no_cierran(project: Path, cuerpo: str) -> list[str]:
    """T10 (rc.12): en la corrida ciega 3 el runbook pedía «Node.js 18» y el repo declaraba engines.node >=20.
    Compara las versiones que nombra el runbook con package.json (engines.node) y pyproject.toml
    (requires-python). Solo marca un runbook que pide MENOS de lo que el repo exige."""
    choques: list[str] = []
    try:
        engines = (json.loads((project / "package.json").read_text(encoding="utf-8")).get("engines") or {}).get("node")
    except (OSError, ValueError, AttributeError):
        engines = None
    minimo = _version_minima(str(engines)) if engines else None
    if minimo:
        for n in re.findall(r"\bNode(?:\.?js)?\s*(?:v|versi[oó]n\s*|>=\s*|≥\s*)?(\d+)", cuerpo, re.I):
            if (int(n),) < minimo[:1]:
                choques.append(f"pide Node {n} y package.json exige engines.node «{engines}»")
                break
    try:
        py = re.search(r'(?m)^\s*requires-python\s*=\s*["\']([^"\']+)', (project / "pyproject.toml").read_text(encoding="utf-8"))
    except OSError:
        py = None
    minimo = _version_minima(py.group(1)) if py else None
    if minimo and len(minimo) == 2:
        for a, b in re.findall(r"\bPython\s*(\d+)\.(\d+)", cuerpo, re.I):
            if (int(a), int(b)) < minimo:
                choques.append(f"pide Python {a}.{b} y pyproject.toml exige requires-python «{py.group(1)}»")
                break
    return choques


def cmd_runbook(ctx: Ctx, args: Args):
    args.finish()
    return runbook(ctx)


def cmd_checkpoint(ctx: Ctx, args: Args):
    motivo = args.pop_val("--motivo") or "manual"
    forzar = args.pop_flag("--forzar")
    args.finish()
    return cp.checkpoint(ctx, motivo, forzar=forzar)


def cmd_restart(ctx: Ctx, args: Args):
    id_ = args.pop_id()
    seco = args.pop_flag("--seco")
    proyecto = args.pop_val("--proyecto")
    args.finish()
    aviso, _ = ("", None) if seco else jira.bajar(ctx, proyecto)  # solo aquí: los hooks no bajan (DEC-02)
    if not ctx.home.is_dir():
        raise TakoError((aviso + "\n" if aviso else "") + "este repo no tiene el alta de Tako: corré `tako init`.")
    if not seco:
        from takolib import despacho

        despacho.recuperar_todo(ctx)
    texto, datos = cp.restart(ctx, id_, seco=seco)
    if aviso:
        datos["jira"] = aviso
    return (aviso + "\n" + texto if aviso else texto), datos


def cmd_context(ctx: Ctx, args: Args):
    usado = args.pop_val("--used")
    limite = args.pop_val("--limit")
    args.finish()
    if usado is None and limite is None:
        import os

        from takolib import contexto

        filas = contexto.en_vivo(ctx.home, os.environ.get("CLAUDE_CODE_SESSION_ID") or cargar_sesion(ctx).get("dueño"))
        return contexto.texto_en_vivo(filas), {"agentes": filas}
    if usado is None or limite is None:
        raise TakoError("--used y --limit van juntos; sin ninguno, `tako context` muestra el consumo en vivo.")
    try:
        return cp.contexto(ctx, float(usado), float(limite))
    except ValueError:
        raise TakoError("--used y --limit son números.")


def _leer_stdin() -> str:
    import sys

    try:
        if sys.stdin is None or sys.stdin.isatty():
            return ""
        return sys.stdin.read()
    except Exception:
        return ""


def _handshake_del_oficio(ctx: Ctx, exp: dict | None, rol: str, tarea: str | None) -> str:
    """El HANDSHAKE es el mensaje final del oficio, leído de su transcript. En la corrida 5 Control lo sacaba de
    ~/.claude con un script propio para pasarlo por stdin."""
    from takolib import handshake, procedencia

    if exp is None:
        raise TakoError("no hay expediente activo: `tako activo ID`.")
    nac = handshake.nacimiento_de(exp, rol, tarea)
    if nac is None:
        raise TakoError(f"no hay un {rol}{' de ' + tarea if tarea else ''} vivo o cortado del que leer el traspaso.")
    rutas = procedencia.transcripts(cargar_sesion(ctx), str(exp["id"]), str(nac["id"]), exp)
    final = procedencia.texto_final(rutas[-1]) if rutas else None
    if not final:
        raise TakoError(f"no encuentro el mensaje final de {nac['id']}: pasalo por stdin o con --archivo PATH.")
    return final


def cmd_handshake(ctx: Ctx, args: Args):
    from takolib import handshake
    from takolib.store import activo_abierto

    sub = args.items.pop(0) if args.items else None
    if sub == "listar":
        args.finish()
        texto, datos = handshake.texto_listado(ctx)
        return texto, datos
    if sub != "guardar":
        raise TakoError("uso: `tako handshake guardar --rol R [--tarea T-01] [--del-oficio | --archivo PATH]` | `tako handshake listar`.")
    rol = args.pop_val("--rol", required=True)
    tarea = args.pop_val("--tarea")
    archivo = args.pop_val("--archivo")
    del_oficio = args.pop_flag("--del-oficio")
    args.finish()
    exp = activo_abierto(ctx)
    if del_oficio:
        texto = _handshake_del_oficio(ctx, exp, rol, tarea)
    elif archivo:
        # Con --archivo no se espera stdin (evita colgarse si la terminal lo deja abierto).
        texto = contratos.leer_archivo(archivo, ctx.project)
    else:
        texto = _leer_stdin()
    if not str(texto).strip():
        raise TakoError("handshake vacío: `--del-oficio`, por stdin o con --archivo PATH.")
    if exp is not None and tarea and tarea not in [t.get("id") for t in exp.get("tareas") or []]:
        raise TakoError(f"no existe {tarea}: revisá el id de la T.")
    nac = handshake.nacimiento_de(exp, rol, tarea) if rol != "control" else None
    salida = handshake.guardar(ctx, exp, rol, tarea, str(texto), nac)
    if nac is None:
        return salida, {"texto": salida}
    try:
        out = handshake.renacer(ctx, exp, nac)
    except TakoError as error:
        t = f" --tarea {nac['tarea']}" if nac.get("tarea") else ""
        salida += (f"\nEl resumen quedó guardado y el reemplazo NO nació: {error.message}\nCuando se resuelva: `tako nacer --rol {rol} "
                   f"--paso {nac.get('paso') or '-'}{t} --hacer \"seguir\"`")
        return salida, {"texto": salida, "renace": False}
    _atar_nacimiento(ctx, exp["id"], out["nacimiento"], rol, nac.get("tarea"), bool(nac.get("quorum")))
    salida += "\n" + _texto_nacer(out, rol)
    return salida, {"texto": salida, **out}


def cmd_heartbeat(ctx: Ctx, args: Args):
    args.finish()
    return cp.heartbeat(ctx)


# ---------- memoria, aprendizaje, hooks, doctor ----------


def cmd_memoria(ctx: Ctx, args: Args):
    if not args.items:
        raise TakoError("uso: `tako memoria index [ID] | query \"texto\" [-k 3] | purge ID | promover [ID] DEC-NN --motivo M | retirar K-NNNN --motivo M`.")
    sub = args.items.pop(0)
    if sub == "index":
        exp = _exp(ctx, args)
        args.finish()
        n = memoria.reindexar(ctx, exp)
        m = memoria.reindexar_lecciones(ctx)
        return f"{exp['id']}: {n} chunks · lecciones de oficio: {m}"
    if sub == "query":
        k = args.pop_val("-k") or "3"
        texto = " ".join(args.items)
        args.items = []
        if not texto.strip():
            raise TakoError('falta el texto: `tako memoria query "…"`.')
        hits = memoria.consultar(ctx, texto, int(k) if k.isdigit() else 3, de=cargar_sesion(ctx).get("expediente_activo"))
        return ("\n".join(hits) if hits else "sin precedente"), hits
    if sub == "purge":
        id_ = memoria.exigir_id(args.pop_id())
        args.finish()
        return f"{id_}: {memoria.purgar(ctx, id_)} chunks borrados"
    if sub in ("promover", "retirar"):
        motivo = args.pop_val("--motivo")
        exp = _exp(ctx, args) if sub == "promover" else None
        item = args.items.pop(0) if args.items else ""
        args.finish()
        if not str(motivo or "").strip():
            raise TakoError(f"falta --motivo: `tako memoria {sub} …` queda registrado.")
        return memoria.promover(ctx, exp, item, motivo) if exp else memoria.retirar(ctx, item, motivo)
    raise TakoError(f"subcomando inválido ({sub}): index | query | purge | promover | retirar.")


def cmd_aprender(ctx: Ctx, args: Args):
    """Propone una regla; `evaluar`, `promover`, `descartar`, `revertir` y `estado` llevan su ciclo."""
    sub = args.items.pop(0) if args.items and not args.items[0].startswith("--") else "proponer"
    rol = args.pop_val("--rol", required=True)
    casos, motivo = args.pop_all("--caso"), args.pop_val("--motivo")
    if sub == "proponer":
        tipo, regla = args.pop_val("--tipo", required=True), args.pop_val("--regla", required=True)
        eval_txt, reemplaza = args.pop_val("--eval"), args.pop_val("--reemplaza")
        if args.pop_flag("--upstream"):
            raise TakoError("--upstream se retiró: lo que aprende un repo es solo de ese repo.")
        args.finish()
        with estado.transaccion(ctx, "aprender"):
            return aprendizaje.proponer(ctx, rol, tipo.upper(), regla, eval_txt, reemplaza, casos, motivo)
    if sub == "estado":
        args.finish()
        return aprendizaje.estado_rol(ctx, rol)
    if sub == "monitorear":
        revertir = args.pop_flag("--revertir")
        args.finish()
        return aprendizaje.monitorear(ctx, rol, revertir)
    if sub not in ("evaluar", "promover", "descartar", "revertir") or not args.items:
        raise TakoError("uso: `tako aprender --rol R --tipo GROW|TUNE --regla … --eval … [--caso n=CMD]` · "
                        "`tako aprender evaluar|promover|descartar C-NNNN --rol R` · `tako aprender revertir R-NNNN --rol R --motivo …`.")
    id_ = args.items.pop(0)
    args.finish()
    if sub == "evaluar":
        return aprendizaje.evaluar(ctx, rol, id_, casos)
    if sub != "promover" and not str(motivo or "").strip():
        raise TakoError("falta --motivo: queda en el historial.")
    with estado.transaccion(ctx, "aprender"):
        return aprendizaje.promover(ctx, rol, id_) if sub == "promover" else getattr(aprendizaje, sub)(ctx, rol, id_, motivo)


def cmd_perfiles(ctx: Ctx, args: Args):
    from takolib import perfiles

    sub = args.items.pop(0) if args.items else ""
    if sub in ("", "ver"):
        id_ = args.items.pop(0) if sub and args.items else None
        args.finish()
        return perfiles.texto(ctx, id_)
    rol, archivo, en, motivo = (args.pop_val(f) for f in ("--rol", "--archivo", "--en", "--motivo"))
    revocar = args.pop_flag("--revocar")
    ids, args.items = args.items, []
    if sub not in ("crear", "actualizar", "volver", "retirar", "fusionar") or not ids:
        raise TakoError("uso: `tako perfiles [ver ID]` · `crear ID --rol R --archivo F` · `actualizar ID --archivo F` · `volver ID VERSION` · "
                        "`retirar ID [--revocar]` · `fusionar A B --en C`; los cambios piden --motivo.")
    if not str(motivo or "").strip():
        raise TakoError("falta --motivo: qué evidencia de desempeño justifica el cambio.")
    if sub in ("crear", "actualizar"):
        path = ctx.project / str(archivo or "")
        if not archivo or not path.is_file():
            raise TakoError("falta --archivo con el texto del perfil (ruta desde la raíz del repo).")
        if sub == "crear" and not rol:
            raise TakoError("falta --rol: un perfil especializa uno de los ocho roles base.")
        return perfiles.publicar(ctx, ids[0], rol if sub == "crear" else None, path.read_text(encoding="utf-8"), motivo)
    if sub == "volver":
        if len(ids) != 2 or not ids[1].lstrip("v").isdigit():
            raise TakoError("uso: `tako perfiles volver ID VERSION --motivo …`.")
        return perfiles.volver(ctx, ids[0], int(ids[1].lstrip("v")), motivo)
    if sub == "retirar":
        return perfiles.retirar(ctx, ids[0], motivo, revocar)
    if not en:
        raise TakoError("falta --en con el nombre del perfil nuevo.")
    return perfiles.fusionar(ctx, ids, en, motivo)


def cmd_herramienta(ctx: Ctx, args: Args):
    rol = args.pop_val("--rol", required=True)
    nombre = args.pop_val("--nombre", required=True)
    archivo = args.pop_val("--archivo", required=True)
    args.finish()
    return aprendizaje.herramienta(ctx, rol, nombre, archivo)


def _cmd_guia(ctx: Ctx, args: Args):
    from takolib import guia

    return guia.cmd_guia(ctx, args)


def cmd_hooks(ctx: Ctx, args: Args):
    accion = args.items.pop(0) if args.items else "estado"
    args.finish()
    bandera = ctx.home / ".hooks_off"
    if accion == "off":
        bandera.write_text("off\n", encoding="utf-8")
    elif accion == "on":
        if bandera.is_file():
            bandera.unlink()
    elif accion != "estado":
        raise TakoError("uso: `tako hooks on|off|estado`.")
    return (
        f"hooks {hk.estado_interruptor(ctx)} (solo telemetría; "
        "los hooks de autorización siguen activos: P0 no se desactiva)"
    )


def cmd_doctor(ctx: Ctx, args: Args):
    args.finish()
    problemas: list[str] = []
    for nombre in ("expedientes", "artefactos", "ledger", "memoria", "oficio"):
        if not (ctx.home / nombre).is_dir():
            problemas.append(f"falta delivery/{nombre}/ (`tako init`)")
    exps = listar_expedientes(ctx)
    ids_abiertos = set()
    for exp in exps:
        if exp.get("_roto"):
            problemas.append(f"{exp.get('id')}: json roto")
            continue
        if exp.get("estado") not in TERMINALES:
            ids_abiertos.add(exp["id"])
        for nac in cp.pendientes(exp):
            problemas.append(
                f"{exp['id']}: nacimiento {nac.get('id')} {nac.get('rol')} {nac.get('estado')} sin cerrar "
                "(`tako restart`)"
            )
        if exp.get("estado") in TERMINALES and exp.get("locks"):
            problemas.append(f"{exp['id']}: {exp.get('estado')} con locks (`tako unlock {exp['id']}`)")
        for clave_, path in (exp.get("artefactos") or {}).items():
            if not (ctx.project / str(path)).is_file():
                problemas.append(f"{exp['id']}: artefacto {clave_} apunta a {path}, que no existe")
    tab = cargar_tablero(ctx)
    for lk in tab.get("locks_globales") or []:
        if lk.get("id") not in ids_abiertos:
            problemas.append(f"lock huérfano {lk.get('path')} de {lk.get('id')} (`tako unlock {lk.get('id')}`)")
    ses = cargar_sesion(ctx)
    activo = ses.get("expediente_activo")
    if activo and activo not in {e.get("id") for e in exps}:
        problemas.append(f"sesion.json apunta a {activo}, que no existe (`tako activo ID`)")
    if cp.hay_halt(ctx):
        problemas.append("HALT presente (`tako restart`)")
    avisos: list[str] = []
    try:
        migrar, ilegible = estado.necesita_migracion(ctx), None
    except TakoError as e:
        migrar, ilegible = False, e.message
    base: dict = {"existe": False}
    if ilegible:
        problemas.append(ilegible + " Los expedientes siguen legibles en delivery/expedientes/; no borres la base")
    elif migrar:
        problemas.append(estado.MSG_MIGRAR.rstrip("."))
    elif not estado.existe(ctx):
        problemas.append("falta delivery/.tako/state.db (`tako init`)")
    else:
        base = estado.diagnostico(ctx)
        problemas += base["problemas"]
        avisos += base["avisos"]
    nube = estado.carpeta_sincronizada(ctx)
    if nube:
        avisos.append(
            f"delivery/ está en una carpeta sincronizada ({nube}): SQLite no es seguro sobre carpetas de sincronización; "
            "movela a un disco local o excluí delivery/.tako de la sincronización"
        )
    datos = {"estado": base, "avisos": avisos}
    if not problemas:
        linea = f"OK · {len(exps)} expedientes · {len(ids_abiertos)} abiertos · hooks {hk.estado_interruptor(ctx)}"
        if base.get("existe"):
            linea += f" · sqlite {base['sqlite']} {base['journal_mode']} · integridad {base['integridad']} · {base['eventos']} eventos"
        return "\n".join([linea] + [f"aviso: {a}" for a in avisos]), {"ok": True} | datos
    return "PROBLEMAS\n" + "\n".join("- " + p for p in problemas) + "".join(f"\n- aviso: {a}" for a in avisos), {"ok": False, "problemas": problemas} | datos


def cmd_mapa(ctx: Ctx, args: Args):
    try:
        from takolib import mapa
    except ImportError:
        raise TakoError("el módulo de mapa no está instalado en este plugin.")
    sub = args.items.pop(0) if args.items else "resumen"
    if sub == "construir":
        args.finish()
        datos = mapa.construir(ctx)
        return f"mapa: {len(datos.get('archivos') or {})} archivos → delivery/mapa/mapa.json", datos.get("stats")
    if sub in ("estado", "actualizar"):
        args.finish()
        v = mapa.vigencia(ctx)
        if sub == "actualizar" and not v["vigente"]:
            mapa.actualizar(ctx)
        cambios = [f"{k}: {', '.join(v[k][:8])}" + (f" y {len(v[k]) - 8} más" if len(v[k]) > 8 else "")
                   for k in ("agregados", "cambiados", "borrados") if v[k]]
        cabeza = "no hay mapa" if not v["existe"] else "mapa vigente" if v["vigente"] else "mapa desactualizado"
        if sub == "actualizar":
            cabeza = "nada que actualizar" if v["vigente"] else "mapa actualizado"
        if v["flujos_obsoletos"]:
            cambios.append("flujos que citan archivos que ya no están: " + ", ".join(str(f) for f in v["flujos_obsoletos"]))
        return "\n".join([cabeza] + cambios), v
    if sub == "flujos":
        if len(args.items) % 2:
            raise TakoError("uso: `tako mapa flujos NOMBRE DESCRIPCION [NOMBRE DESCRIPCION…]`.")
        pares: list[dict] = []
        while args.items:
            pares.append({"nombre": args.items.pop(0), "descripcion": args.items.pop(0)})
        lista = mapa.poner_flujos(ctx, pares)
        return "\n".join(f"{f['nombre']} · {f['descripcion']}" for f in lista), lista
    if sub == "resumen":
        args.finish()
        lineas = mapa.resumen(ctx)
        return "\n".join(lineas), lineas
    if sub == "buscar":
        k = args.pop_val("-k") or "10"
        texto = " ".join(args.items)
        args.items = []
        lineas = mapa.buscar(ctx, texto, int(k) if k.isdigit() else 10)
        return ("\n".join(lineas) or "sin resultados"), lineas
    if sub == "vecinos":
        if not args.items:
            raise TakoError("uso: `tako mapa vecinos PATH`.")
        path = args.items.pop(0)
        args.finish()
        v = mapa.vecinos(ctx, normalizar(ctx.project, path))
        return (
            "importa: " + (", ".join(v.get("importa") or []) or "-")
            + "\nimportado_por: " + (", ".join(v.get("importado_por") or []) or "-")
        ), v
    if sub == "impacto":
        if not args.items:
            raise TakoError("uso: `tako mapa impacto PATH[,PATH]`.")
        paths = [normalizar(ctx.project, p) for p in partir_comas(args.items.pop(0))]
        args.finish()
        lineas = mapa.impacto(ctx, paths)
        return ("\n".join(lineas) or "sin dependientes"), lineas
    if sub == "choques":
        id_ = args.pop_id()
        if len(args.items) < 2:
            raise TakoError("uso: `tako mapa choques T-01 T-02`.")
        a, b = args.items.pop(0), args.items.pop(0)
        args.finish()
        exp = cargar_expediente(ctx, resolver_id(ctx, id_))
        tareas = {t.get("id"): t for t in exp.get("tareas") or []}
        if a not in tareas or b not in tareas:
            raise TakoError("esas T no existen en el expediente.")
        lineas = mapa.choques(
            ctx,
            tareas[a].get("files_write") or [], tareas[a].get("files_read") or [],
            tareas[b].get("files_write") or [], tareas[b].get("files_read") or [],
        )
        return ("\n".join(lineas) or f"sin choques entre {a} y {b}"), lineas
    if sub == "lee":
        k = args.pop_val("-k") or "8"
        texto = " ".join(args.items)
        args.items = []
        lineas = mapa.sugerir_lee(ctx, texto, int(k) if k.isdigit() else 8)
        return ("\n".join(lineas) or "sin candidatos"), lineas
    if sub == "diff":
        args.finish()
        d = mapa.diff(ctx)
        return (
            f"nuevos {len(d.get('nuevos') or [])}: {', '.join((d.get('nuevos') or [])[:15]) or '-'}\n"
            f"cambiados {len(d.get('cambiados') or [])}: {', '.join((d.get('cambiados') or [])[:15]) or '-'}\n"
            f"borrados {len(d.get('borrados') or [])}: {', '.join((d.get('borrados') or [])[:15]) or '-'}"
        ), d
    raise TakoError("uso: `tako mapa construir|actualizar|estado|flujos|resumen|buscar|vecinos|impacto|choques|lee|diff`.")


def cmd_lab(ctx: Ctx, args: Args):
    from takolib import lab

    return lab.despachar(ctx, args)


def cmd_economia(ctx: Ctx, args: Args):
    from takolib import economia

    return economia.despachar(ctx, args)


def cmd_conocer(ctx: Ctx, args: Args):
    from takolib import conocimiento

    return conocimiento.despachar(ctx, args)


def cmd_reorganizar(ctx: Ctx, args: Args):
    from takolib import reorganizar

    return reorganizar.despachar(ctx, args)


def cmd_externos(ctx: Ctx, args: Args):
    from takolib import externos

    return externos.despachar(ctx, args)


def cmd_git(ctx: Ctx, args: Args):
    from takolib import git

    accion = args.items.pop(0) if args.items else ""
    if accion == "config":
        return git.configurar(ctx, args)
    if accion not in ("rama", "commit", "push"):
        raise TakoError(git.USO)
    exp = _exp(ctx, args)
    exigir_abierto(exp)
    salida = git.despachar(ctx, accion, args, exp)
    guardar_expediente(ctx, exp)
    return salida


def cmd_jira(ctx: Ctx, args: Args):
    return jira.despachar(ctx, args)


def _flujos_del_mapa(ctx: Ctx) -> list[dict]:
    try:
        from takolib import mapa
    except ImportError:
        return []
    doc = mapa.cargar(ctx)
    if not isinstance(doc, dict):
        return []
    crudos = doc.get("flujos")
    if not isinstance(crudos, list):
        return []
    salida: list[dict] = []
    for item in crudos:
        if not isinstance(item, dict):
            continue
        nombre = item.get("nombre")
        if not isinstance(nombre, str) or not nombre.strip():
            continue
        nombre = nombre.strip()
        desc = item.get("descripcion") if isinstance(item.get("descripcion"), str) else ""
        salida.append({"nombre": nombre, "descripcion": desc})
    return salida


def cmd_feature(ctx: Ctx, args: Args):
    """Confirma la propuesta. No crea ni edita un issue."""
    exp = _exp(ctx, args)
    exigir_abierto(exp)
    sub = args.items.pop(0) if args.items else ""
    if sub != "confirmar" or not args.items:
        raise TakoError("uso: `tako feature confirmar KEY|nuevo`.")
    valor = args.items.pop(0)
    args.finish()
    j = exp.get("jira") if isinstance(exp.get("jira"), dict) else {}
    if j.get("feature"):
        _quitar_de_la_cola(ctx, exp)
        return f"jira.feature sigue {j['feature']}"
    arte = (exp.get("artefactos") or {}).get("antecedentes")
    path = ctx.project / str(arte or "")
    if not arte or not path.is_file():
        raise TakoError("no hay propuesta: falta el artefacto antecedentes.")
    propuesto = contratos.leer_propuesto(path.read_text(encoding="utf-8"))
    exp["jira"] = j
    if valor.casefold() == "nuevo":
        j["confirmado"] = "nuevo"
        j.pop("feature", None)
        guardar_expediente(ctx, exp)
        _quitar_de_la_cola(ctx, exp)
        return "jira.feature queda sin key"
    if propuesto == "nuevo" or propuesto != valor:
        raise TakoError(f"{valor} no es la key de FEATURE PROPUESTO.")
    j.pop("confirmado", None)
    j["feature"] = valor
    guardar_expediente(ctx, exp)
    _quitar_de_la_cola(ctx, exp)
    return f"jira.feature {valor}"


def cmd_features(ctx: Ctx, args: Args):
    sub = args.items.pop(0) if args.items else ""
    if sub == "proponer":
        args.finish()
        flujos = _flujos_del_mapa(ctx)
        texto = "\n".join(f"{f['nombre']} · {f['descripcion']}" for f in flujos)
        return texto, flujos
    if sub == "confirmar":
        nombres = args.pop_all("--flujo")
        args.finish()
        return jira.confirmar_features(ctx, nombres)
    raise TakoError("uso: `tako features proponer` | `tako features confirmar --flujo NOMBRE`.")


def _cmd_migrar(ctx: Ctx, args: Args):
    from takolib import migrar

    return migrar.cmd_migrar(ctx, args)


COMANDOS = {
    "init": cmd_init, "capacidades": cmd_capacidades, "dashboard": cmd_dashboard, "new": cmd_new, "activo": cmd_activo, "get": cmd_get, "set": cmd_set, "add": cmd_add,
    "dec-lock": cmd_dec_lock, "retirar": cmd_retirar, "tarea": cmd_tarea, "mascara": cmd_mascara, "gate": cmd_gate,
    "bitacora": cmd_bitacora, "artefacto": cmd_artefacto, "siguiente": cmd_siguiente, "paquete": cmd_paquete,
    "nacer": cmd_nacer, "despachar": cmd_despachar, "validar": cmd_validar, "cerrar": cmd_cerrar, "lock": cmd_lock, "unlock": cmd_unlock,
    "vuelta": cmd_vuelta, "bloquear": cmd_bloquear, "desbloquear": cmd_desbloquear, "partir": cmd_partir,
    "quorum": cmd_quorum, "pause": cmd_pause, "abandonar": cmd_abandonar, "tokens": cmd_tokens,
    "tablero": cmd_tablero, "checkpoint": cmd_checkpoint, "restart": cmd_restart, "context": cmd_context,
    "heartbeat": cmd_heartbeat, "handshake": cmd_handshake, "memoria": cmd_memoria, "aprender": cmd_aprender, "perfiles": cmd_perfiles,
    "herramienta": cmd_herramienta, "guia": _cmd_guia, "hooks": cmd_hooks, "doctor": cmd_doctor, "migrar": _cmd_migrar, "arranque": cmd_arranque, "mapa": cmd_mapa, "autonomia": cmd_autonomia, "modelos": cmd_modelos,
    "externos": cmd_externos, "jira": cmd_jira, "git": cmd_git, "feature": cmd_feature, "features": cmd_features,
    "runbook": cmd_runbook, "hecha": cmd_hecha, "aprobar": cmd_aprobar, "rechazar": cmd_rechazar,
    "evidencia": cmd_evidencia, "correctiva": cmd_correctiva, "conocer": cmd_conocer, "economia": cmd_economia, "reorganizar": cmd_reorganizar, "causa": cmd_causa, "lab": cmd_lab,
}

COMANDOS["auditoria"] = cmd_auditoria  # de lectura: pendiente sumarlo a estado.COMANDOS_LECTURA

# ADV-09: todo rechazo de un comando que muta queda en denegaciones.jsonl. El error sigue su camino intacto.
AUDITADOS = (
    "set", "gate", "nacer", "cerrar", "lock", "unlock", "activo", "hecha", "desbloquear", "abandonar",
    "vuelta", "bloquear", "quorum", "pause", "partir", "aprobar", "rechazar", "autonomia", "correctiva", "modelos", "reorganizar",
)


def _auditar(nombre: str, fn):
    def envuelto(ctx: Ctx, args: Args):
        entrada = " ".join(args.items)
        try:
            return fn(ctx, args)
        except TakoError as error:
            try:
                auditoria.registrar(
                    ctx.home, tipo="denegacion", comando=nombre, actor="control",
                    sesion=locks.sesion_explicita(), motivo=error.message, entrada=f"{nombre} {entrada}",
                )
            except Exception:
                pass
            raise

    envuelto.__name__ = fn.__name__
    return envuelto


for _nombre in AUDITADOS:
    COMANDOS[_nombre] = _auditar(_nombre, COMANDOS[_nombre])

SIN_DELIVERY = ("guia", "init", "arranque", "externos", "jira")
