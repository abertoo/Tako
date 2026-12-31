"""R-NACER: pasos 1–4 (`nacer`) y 7–10 (`cerrar`). El despacho del subagente lo hace Control."""

from __future__ import annotations

import re

from takolib import checkpoint as cp
from takolib import alta, auditoria, contratos, discrepancias, evidencia, garantias, medicion, objetivos as obj, perfiles, routing, runtimes
from takolib import paquete as pq
from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.estados import exigir_abierto
from takolib.locks import writes_sin_lock
from takolib.mascara import rol_puede_nacer
from takolib.modelo import ROLES
from takolib.siguiente import archivista_aplica
from takolib.store import (
    cargar_config,
    cargar_sesion,
    cargar_tablero,
    guardar_expediente,
    guardar_sesion,
)
from takolib.tokens import fuente_manual, registrar
from takolib.util import ahora, guardar_texto, normalizar

PLUGIN = "tako-delivery"
ROLES_DE_EJECUCION = ("constructor", "verificador", "guardian", "liberador")  # nacen con el estado en en_curso o verificando

_CLAVE_DEL_ROL = {"definidor": "definicion", "disenador": "contratos", "planificador": "plan", "verificador": "verificacion",
                  "liberador": "empaque", "archivista": "antecedentes"}


def clave_canonica(nac: dict) -> str:
    """Clave de artefactos donde el resto del flujo busca el contrato de este oficio (N9-38)."""
    rol = str(nac.get("rol") or "")
    if rol == "constructor" and nac.get("tarea"):
        return f"construccion-{nac['tarea']}"
    return _CLAVE_DEL_ROL.get(rol, rol)



def _jira_responde(feature: str) -> None:
    """Lectura liviana del Feature. Solo la hace `tako nacer` (CLI): los hooks nunca tocan la red."""
    from takolib import jira

    jira.pedir("GET", f"/rest/api/2/issue/{feature}?fields=summary")


def _jira_vivo(ctx: Ctx) -> None:
    """Una búsqueda con maxResults=1. Si no responde, nacer saltea la propuesta."""
    from takolib import jira

    proyecto = jira.proyecto_jira(ctx)
    if not proyecto:
        raise TakoError("sin jira.proyecto")
    jira.buscar(f"project = {proyecto}", maximo=1, campos="summary")


def _propuesta_pendiente(exp: dict) -> bool:
    jira_l0 = exp.get("jira") if isinstance(exp.get("jira"), dict) else {}
    if jira_l0.get("feature") or jira_l0.get("confirmado") == "nuevo":
        return False
    return bool((exp.get("artefactos") or {}).get("antecedentes"))


def _validar_requirements(ctx: Ctx, proyecto: str, texto: str) -> None:
    from takolib import jira

    cuerpo = contratos._bloque(texto, "REQUIREMENTS RELACIONADOS") or ""
    keys = contratos._KEY_EN.findall(cuerpo)
    if not keys:
        if "no hay" not in cuerpo.casefold():
            raise TakoError("REQUIREMENTS RELACIONADOS tiene que decir que no hay.")
        return
    try:
        # Solo las citadas: pedir todas traía 50 y un Requirement vigente más viejo parecía inexistente.
        issues = jira.buscar(
            f"project = {proyecto} AND {jira.jql_tipo(ctx, 'Requirement')} AND key in ({', '.join(dict.fromkeys(keys))})",
            campos="summary,status,issuetype",
        ) or []
    except Exception as error:
        if getattr(error, "status", None) == 400:  # Jira rechaza la consulta si una clave no existe
            raise TakoError(f"REQUIREMENTS RELACIONADOS cita una clave que no existe en {proyecto}: {', '.join(keys)}.") from error
        raise TakoError("Jira no responde al validar requirements: no se escribe jira.feature.") from error
    vigentes: set[str] = set()
    useless: set[str] = set()
    for issue in issues:
        if not isinstance(issue, dict) or not issue.get("key"):
            continue
        fields = issue.get("fields") or {}
        estado = fields.get("status") if isinstance(fields.get("status"), dict) else {}
        key = str(issue["key"])
        if str(estado.get("name") or "").casefold() == "useless":
            useless.add(key)
        else:
            vigentes.add(key)
    for key in keys:
        if key in useless:
            raise TakoError(f"REQUIREMENTS RELACIONADOS trae un Requirement Useless ({key}).")
        if key not in vigentes:
            raise TakoError(
                f"REQUIREMENTS RELACIONADOS {key} no es un Requirement vigente de {proyecto}."
            )


def _validar_propuesta(ctx: Ctx, exp: dict, texto: str) -> None:
    """Key de jira.features o Epic del proyecto. Si no, no se guarda y no se escribe jira.feature."""
    from takolib import jira
    from takolib.jira import JiraError

    proyecto = jira.proyecto_jira(ctx) or ""
    propuesto = contratos.leer_propuesto(texto)
    if propuesto != "nuevo":
        claves = {v for v in jira.features_de(ctx).values() if v}
        if propuesto not in claves:
            try:
                visto = jira.ver(propuesto)
            except JiraError as error:
                if error.status == 0 or error.status >= 500:
                    raise TakoError("Jira no responde al validar la key: no se escribe jira.feature.") from error
                raise TakoError(
                    f"FEATURE PROPUESTO {propuesto} no está en jira.features ni es un Epic de {proyecto}."
                ) from error
            except Exception as error:
                raise TakoError("Jira no responde al validar la key: no se escribe jira.feature.") from error
            if not jira.es_tipo(ctx, propuesto, visto.get("tipo"), "Epic") or not propuesto.startswith(proyecto + "-"):
                raise TakoError(
                    f"FEATURE PROPUESTO {propuesto} no está en jira.features ni es un Epic de {proyecto}."
                )
    _validar_requirements(ctx, proyecto, texto)


def _misma_consigna(nac: dict, rol: str, tarea: str | None, quorum: bool) -> bool:
    return (
        nac.get("rol") == rol
        and (nac.get("tarea") or None) == (tarea or None)
        and bool(nac.get("quorum")) == quorum
    )


def _lee_minimo(ctx: Ctx, exp: dict, rol: str, tarea: str | None, lee: list[str], quorum: bool) -> list[str]:
    """Lo que el rol necesita sí o sí para no devolver un hueco evitable. Control suma lo demás con --lee."""
    if quorum:
        return lee
    arte = exp.get("artefactos") or {}
    tareas = exp.get("tareas") or []
    extra: list[str] = []
    piezas: dict[str, list[str]] = {}

    def artefactos(*prefijos: str) -> None:
        for clave_, path in arte.items():
            if str(clave_).startswith(prefijos):
                extra.append(str(path))

    if rol in ("definidor", "disenador") and exp.get("padre"):
        # N9-28 (corrida 12): el Definidor de CAO-0002, que continúa CAO-0001, no tenía el diseño del padre y supuso la web.
        try:
            from takolib.store import cargar_expediente

            previo = (cargar_expediente(ctx, str(exp["padre"])).get("artefactos") or {}).get("contratos")
            if previo:
                extra.append(str(previo))
        except Exception:
            pass
    if rol == "definidor":
        artefactos("antecedentes")
    elif rol == "disenador":
        artefactos("definicion", "antecedentes")
    elif rol == "planificador":
        artefactos("definicion", "contratos")
    elif rol == "constructor":
        artefactos("contratos")
        for t in tareas:
            if t.get("id") == tarea:
                extra.extend(t.get("files_read") or [])
                extra.extend(p for p in t.get("files_write") or [] if (ctx.project / p).is_file())
        if any(t.get("id") == tarea and int(t.get("vueltas") or 0) > 0 for t in tareas):
            artefactos("verificacion")  # D-C: la T vuelve de un NO ENTRA
    elif rol == "verificador":
        medir = [t for t in tareas if t.get("estado") == "lista"] or [t for t in tareas if t.get("id") == tarea]
        for t in medir:
            artefactos(f"construccion-{t.get('id')}")
            extra.extend(p for p in t.get("files_write") or [] if (ctx.project / p).is_file())
            extra.extend(t.get("files_read") or [])  # L10
            extra.extend(piezas.setdefault(str(t.get("id")), _piezas_construidas(ctx, exp, t)))
        artefactos("contratos")
    elif rol == "guardian":
        # N9-36 (corrida 17): con files_write por carpeta no entraba ningún archivo y el Guardián nació sin la pieza.
        # N9-42 (corrida 20): el informe solo no alcanza; van los archivos que lista en PIEZAS.
        artefactos("contratos", "construccion")
        for t in tareas:
            extra.extend(p for p in t.get("files_write") or [] if (ctx.project / p).is_file())
            extra.extend(piezas.setdefault(str(t.get("id")), _piezas_construidas(ctx, exp, t)))
    elif rol == "liberador":
        artefactos("verificacion", "guardian", "construccion")
    de_la_tarea = {normalizar(ctx.project, p).casefold() for t in tareas for p in (t.get("files_write") or []) + (t.get("files_read") or [])}
    de_la_tarea |= {p.casefold() for lista in piezas.values() for p in lista}
    umbral = pq.umbral_consulta(ctx)
    salida: list[str] = []
    vistos: set[str] = set()
    for path in [*lee, *extra]:
        n = path if path.startswith(pq.CONSULTA) else normalizar(ctx.project, path)
        clave_ = n.removeprefix(pq.CONSULTA).casefold()
        if clave_ in vistos:
            continue
        vistos.add(clave_)
        # N9-29: un archivo de la tarea que no entra leído entero va como consulta, aunque Control lo nombre en --lee.
        # Lo demás (artefactos, contratos, un documento que no es de la tarea) sigue obligatorio y frena si no entra.
        if not n.startswith(pq.CONSULTA) and clave_ in de_la_tarea and pq.tokens_archivo(ctx, n) > umbral:
            n = pq.CONSULTA + n
        salida.append(n)
    return salida[:25]


def _piezas_construidas(ctx: Ctx, exp: dict, tarea: dict) -> list[str]:
    """Archivos que el Constructor de la T declaró en PIEZAS y que existen (N9-42). Sin informe, nada."""
    rel = (exp.get("artefactos") or {}).get(f"construccion-{tarea.get('id')}")
    if not rel or not (ctx.project / rel).is_file():
        return []
    try:
        texto = (ctx.project / rel).read_text(encoding="utf-8")
    except OSError:
        return []
    salida = []
    for p in contratos.leer_piezas(texto):
        n = normalizar(ctx.project, p)
        if n and not n.startswith("/") and (ctx.project / n).is_file():
            salida.append(n)
    return salida


_MARCAS_RETOME = ("RETOMO (", "ACTUALIZACION DE ESTADO (")


def _sumar_retome(ctx: Ctx, nac: dict, hacer: str | None) -> None:
    """N9-43 (corrida 21): el paquete renacido no decía que hubo un corte. Los Constructores encontraron la pieza hecha
    y devolvieron BLOQUEO «criterio ya verdadero». Ahora el paquete lo dice, con lo que Control agregó en --hacer. Si el
    oficio dejó un traspaso, va su resumen; uno nuevo reemplaza al anterior, no se apilan."""
    from takolib import handshake

    path = ctx.project / str(nac.get("paquete") or "")
    if not path.is_file():
        return
    lineas = [l for l in path.read_text(encoding="utf-8").splitlines()]
    i = next((k for k, l in enumerate(lineas) if l.startswith(_MARCAS_RETOME)), None)
    if i is not None:  # un renacimiento anterior: se reemplaza
        fin = next((k for k in range(i + 1, len(lineas)) if lineas[k] in ("LEE",)), len(lineas))
        del lineas[i:fin]
    bloque = handshake.bloque_de_estado(ctx, nac) or [
              f"{_MARCAS_RETOME[0]}renacimiento {nac.get('renacimientos') or 1} tras un corte)",
              "El nacimiento anterior de este paquete se cortó. Puede haber trabajo hecho: mirá `git status` y los archivos de "
              "la tarea antes de empezar, y no rehagas lo que ya está bien. Si el criterio ya se cumple con lo que hay, no es "
              "BLOQUEO: devolvé tu contrato normal (el Constructor, LISTO PARA VERIFICAR con las PIEZAS que ya están)."]
    if hacer and hacer.strip():
        bloque.append("Control agrega: " + " ".join(hacer.split()))
    k = lineas.index("LEE") if "LEE" in lineas else len(lineas)
    lineas[k:k] = bloque
    guardar_texto(path, "\n".join(lineas) + "\n")


def _sumar_lee(ctx: Ctx, nac: dict, lee: list[str]) -> None:
    """Al re-nacer con --lee (p. ej. un handshake), el mismo paquete suma esos paths a su LEE. Una skill especialista que
    desde entonces se rechazó, cambió o se revocó sale."""
    from takolib import externos

    path = ctx.project / str(nac.get("paquete") or "")
    if not path.is_file():
        return
    lineas = path.read_text(encoding="utf-8").splitlines()
    if "LEE" not in lineas:
        return
    i = lineas.index("LEE")
    fin = lineas.index("NO LEAS") if "NO LEAS" in lineas[i:] else len(lineas)
    fin = next((k for k in range(i + 1, fin) if lineas[k] == "VERIFICACION" or lineas[k].startswith("CONSULTA (")), fin)  # N9-29: lo obligatorio va antes
    actuales = {l.casefold() for l in lineas[i + 1 : fin]}
    nuevos = []
    for p in lee:
        n = normalizar(ctx.project, p)
        if n and n.casefold() not in actuales:
            actuales.add(n.casefold())
            nuevos.append(n)
    antes = [l for l in lineas[i + 1 : fin] if l != "-"]
    lista = [*antes, *nuevos] if nac.get("quorum") else externos.sumar_a_lee(ctx, str(nac.get("rol")), [*antes, *nuevos], str(nac.get("runtime") or ""))
    if lista == antes:
        return
    lineas[i + 1 : fin] = lista or ["-"]
    guardar_texto(path, "\n".join(lineas) + "\n")


def nacer(
    ctx: Ctx,
    exp: dict,
    rol: str,
    paso: str | None,
    tarea: str | None,
    hacer: str,
    lee: list[str],
    paralelo: bool,
    quorum: bool,
    nudo: str | None,
    caminos: str | None,
    cambiar_modelo: bool = False,
    motivo_modelo: str | None = None,
    runtime: str | None = None,
    perfil: str | None = None,
) -> dict:
    alta.exigir(ctx, red=False)
    exigir_abierto(exp)
    if rol not in ROLES:
        raise TakoError(f"rol inválido ({rol}): {' | '.join(ROLES)}.")
    if cp.hay_halt(ctx):
        raise TakoError("hay HALT (corte anterior): corré `tako restart` antes de nacer a nadie.")
    if exp.get("estado") == "bloqueada":
        raise TakoError(
            "expediente bloqueada: no nace nadie. Esperá la respuesta y `tako desbloquear`."
        )
    ajeno = discrepancias.motivo_bloqueo(exp)
    if ajeno:
        raise TakoError(ajeno)
    gate = cp.gate_pendiente(exp)
    if gate:
        raise TakoError(
            f"gate {gate} pendiente: no nace nadie hasta `tako gate {gate} aprobado` (o el rechazo)."
        )
    estado = exp.get("estado")
    definir_solo = rol == "verificador" and exp.get("operacion") == "definir-solo"
    if rol in ROLES_DE_EJECUCION and not quorum and not definir_solo and estado in ("nueva", "definiendo", "planeada"):
        # Sin esto el estado queda atrás de la etapa y G2 no puede pasar a pendiente_despliegue (TK-DEL-0037).
        raise TakoError(
            f"{rol} no nace con estado={estado}: caminá el estado primero "
            "(`tako set estado=en_curso ciclo=ejecutar turno=constructor` en E4, "
            "`tako set estado=verificando ciclo=verificar turno=verificador` en E5)."
        )
    valor = (exp.get("mascara") or {}).get(rol, "no")
    motivo = rol_puede_nacer(valor, bool(exp.get("guardian_trigger")), quorum)
    if motivo:
        raise TakoError(f"{rol} no nace: {motivo}.")
    if rol == "archivista" and not quorum and not archivista_aplica(exp, ctx):
        raise TakoError(
            "archivista no nace: sin credenciales JIRA_*, sin jira.proyecto, máscara apagada, o Jira no respondió."
        )
    if rol == "archivista" and not quorum:
        try:
            feature = (exp.get("jira") or {}).get("feature")
            if feature:
                _jira_responde(str(feature))
            else:
                _jira_vivo(ctx)
        except Exception:
            exp["archivista_salteado"] = True
            guardar_expediente(ctx, exp)
            raise TakoError("archivista no nace: Jira no responde; seguí con el Definidor.")
    if rol == "definidor" and not quorum and not exp.get("archivista_corrio") and archivista_aplica(exp, ctx):
        raise TakoError("definidor no nace: el archivista va primero (`tako nacer --rol archivista`) y se cierra con `tako cerrar`.")
    if rol == "definidor" and not quorum and _propuesta_pendiente(exp):
        raise TakoError(
            "definidor no nace: `tako feature confirmar` la key de FEATURE PROPUESTO, "
            "o `tako feature confirmar nuevo`, antes de nacer al Definidor."
        )
    if not quorum and not paso:
        raise TakoError("falta --paso (E1.4, E4.4, …): es el punto de retome si se corta.")
    if tarea:
        ids = [t.get("id") for t in exp.get("tareas") or []]
        if tarea not in ids:
            raise TakoError(f"no existe {tarea}: `tako add tarea …` o revisá el id.")
    if rol == "constructor" and not quorum:
        if not tarea:
            raise TakoError("el constructor nace con una T: pasá --tarea T-0N.")
        from takolib import aprobaciones

        # N9-56 (corrida 27): `tako lock --write` amplió los files_write de T-01, ya aprobada en G1, y el Constructor
        # nació y construyó antes de que la persona aprobara el plan nuevo.
        nuevos = aprobaciones.ampliados_sin_aprobar(exp, tarea)
        if nuevos and not aprobaciones.vigente(exp, "g1", ctx.project)[0]:
            raise TakoError(f"el constructor no nace: {tarea} escribe ahora {', '.join(nuevos)}, que G1 no aprobó. "
                            "`tako gate g1 solicitar` y que la persona apruebe el plan nuevo.")
        garantias.exigir_dependencias(exp, tarea)  # ADV-02/PLAN-02: no nace con la dependencia sin medir
        faltan = writes_sin_lock(ctx, exp, tarea)
        if faltan:
            raise TakoError(
                f"{tarea} tiene files_write sin lock ({', '.join(faltan)}): `tako lock {tarea}` primero."
            )
        declarados = [
            t for t in exp.get("tareas") or [] if t.get("id") == tarea
        ][0].get("files_write") or []
        if not declarados:
            raise TakoError(
                f"{tarea} no declara files_write: sin lista de archivos la T no nace "
                f"(`tako lock {tarea} --write a,b`)."
            )

    # Re-nacimiento tras un corte: mismo rol, misma T, mismo paquete.
    for nac in cp.nacimientos(exp):
        if nac.get("estado") == "interrumpido" and _misma_consigna(nac, rol, tarea, quorum):
            from takolib import despacho

            sigue = despacho.recuperar(ctx, exp, nac)
            if sigue:
                raise TakoError(sigue)
            nac["estado"] = "vivo"
            nac["T"] = ahora()
            nac["renacimientos"] = int(nac.get("renacimientos") or 0) + 1
            cambio_obj = _revisar_objetivo(ctx, exp, nac)
            exp["turno"] = rol
            _sumar_lee(ctx, nac, [p for p in lee if normalizar(ctx.project, p) != nac.get("traspaso")])  # ese va incluido
            _sumar_retome(ctx, nac, hacer)
            aviso = _renacer_modelo(ctx, exp, nac, rol, cambiar_modelo, motivo_modelo)
            if cambio_obj:
                aviso = f"{aviso} {cambio_obj}" if aviso else cambio_obj
            guardar_expediente(ctx, exp)
            cp.tomar_foto(ctx, "manual")
            return _salida(ctx, exp, nac, renace=True, aviso_modelo=aviso)

    vivos = cp.vivos(exp)
    mismo = next((n for n in vivos if _misma_consigna(n, rol, tarea, quorum)), None)
    from takolib.store import cargar_sesion

    con_agente = mismo and any(isinstance(a, dict) and (a.get("expediente"), a.get("nacimiento")) == (exp["id"], mismo.get("id"))
                               for a in (cargar_sesion(ctx).get("agentes") or {}).values())
    if cambiar_modelo and mismo and not con_agente and (mismo.get("despacho") or {}).get("estado") != "corriendo":
        # N7-11: renació con el modelo viejo, nadie lo está corriendo todavía y la persona aceptó el cambio
        aviso = _renacer_modelo(ctx, exp, mismo, rol, True, motivo_modelo)
        guardar_expediente(ctx, exp)
        return _salida(ctx, exp, mismo, renace=True, aviso_modelo=aviso)
    if vivos and not (paralelo or quorum):
        otro = vivos[0]
        raise TakoError(
            f"ya hay un nacimiento vivo ({otro.get('id')} {otro.get('rol')}): "
            "`tako cerrar` primero, o --paralelo si es otra T de la misma ola sin choque de archivos."
        )
    colgados = [n for n in cp.nacimientos(exp) if n.get("estado") == "interrumpido"]
    if colgados and not (paralelo or quorum):
        otro = colgados[0]
        raise TakoError(
            f"hay un nacimiento interrumpido ({otro.get('rol')} {otro.get('tarea') or '-'}): "
            "re-nacé ese mismo rol y T (`tako restart` te lo dice) antes de abrir otro."
        )

    lee_n = _lee_minimo(ctx, exp, rol, tarea, [normalizar(ctx.project, p) for p in lee], quorum)
    lock = routing.lock_para_nacimiento(ctx, rol, runtime, exp, None if quorum else _tarea(exp, tarea))  # IMR-02: el modelo queda fijo al nacer
    fijado = perfiles.para_nacer(ctx, perfil, rol)
    id_, path = pq.escribir(
        ctx, exp, rol, hacer, lee_n, tarea, nudo if quorum else None, caminos, "N", lock["modelo"], fijado,
        runtime=lock.get("runtime") or runtimes.CLAUDE,
    )
    if rol == "constructor" and not quorum and tarea:
        for t in exp.get("tareas") or []:
            if t.get("id") == tarea:
                t["nacio"] = True  # garantias: una T pendiente que nunca nació no entra a una ola iniciada
    nac = {
        "id": id_,
        "rol": rol,
        "tarea": tarea,
        "paso": paso,
        "T": ahora(),
        "estado": "vivo",
        "paquete": path,
        "quorum": quorum,
        "modelo_lock": lock,
        "runtime": lock.get("runtime") or runtimes.CLAUDE,
        "objetivo": {**obj.de_ejecucion(exp, rol, tarea, id_), "mecanismo": "paquete", "estado": "vigente"},
        "hacer": hacer, "lee": lee_n,
        "perfil": fijado["id"] if fijado else rol, "perfil_version": fijado["version"] if fijado else 1,
    }
    obj.anotar_intento(exp, nac)
    principal = exp.get("nacimiento")
    if isinstance(principal, dict) and principal.get("estado") in ("vivo", "interrumpido"):
        exp.setdefault("paralelos", []).append(nac)
    else:
        exp["nacimiento"] = nac
    if not quorum:
        exp["turno"] = rol
        exp["paso_actual"] = paso
    guardar_expediente(ctx, exp)
    cp.tomar_foto(ctx, "manual")
    return _salida(ctx, exp, nac, renace=False)


def _revisar_objetivo(ctx: Ctx, exp: dict, nac: dict) -> str | None:
    """Al retomar se comprueba que el objetivo siga siendo el mismo. Si cambiaron los criterios o el alcance, el paquete
    viejo ya no sirve: se rehace con la revisión nueva y la anterior queda anotada."""
    previo = nac.get("objetivo")
    if not isinstance(previo, dict) or nac.get("quorum"):
        return None
    actual = obj.de_ejecucion(exp, nac["rol"], nac.get("tarea"), nac["id"])
    if actual["revision"] == previo.get("revision"):
        return None
    _, path = pq.escribir(ctx, exp, nac["rol"], nac.get("hacer") or "seguir con el objetivo actualizado", nac.get("lee") or [],
                          nac.get("tarea"), None, None, "N", (nac.get("modelo_lock") or {}).get("modelo") or "", runtime=str(nac.get("runtime") or ""))
    nac.setdefault("objetivos_previos", []).append({"revision": previo.get("revision"), "hasta": ahora(), "paquete": nac.get("paquete")})
    nac["objetivo"], nac["paquete"] = {**actual, "mecanismo": "paquete", "estado": "vigente"}, path
    return f"el objetivo cambió ({previo.get('revision')} → {actual['revision']}): paquete nuevo en {path}, releé los archivos."


def _tarea(exp: dict, id_: str | None) -> dict | None:
    return next((t for t in exp.get("tareas") or [] if id_ and t.get("id") == id_), None)


def _renacer_modelo(
    ctx: Ctx, exp: dict, nac: dict, rol: str, cambiar: bool, motivo: str | None
) -> str | None:
    """Al re-nacer se conserva el lock original aunque config.json haya cambiado. Si la política dice otro modelo,
    se avisa; aceptarlo exige `--cambiar-modelo --motivo`, y el cambio queda en el nacimiento y en la auditoría."""
    actual = routing.lock_para_nacimiento(ctx, rol, nac.get("runtime"), exp, None if nac.get("quorum") else _tarea(exp, nac.get("tarea")))
    previo = nac.get("modelo_lock")
    if not isinstance(previo, dict):
        nac["modelo_lock"] = actual  # nacimiento de antes del routing: se fija ahora
        return None
    if previo.get("modelo") == actual["modelo"]:
        if cambiar:
            raise TakoError(f"--cambiar-modelo: la política ya dice {actual['modelo']}, no hay cambio que aceptar.")
        return None
    if not cambiar:
        return (
            f"la política ahora dice {actual['modelo']} para {rol}, pero {nac.get('id')} nació con "
            f"{previo.get('modelo')}: se conserva el lock original. Para aceptar el cambio: "
            "`tako nacer … --cambiar-modelo --motivo \"…\"`."
        )
    if not (motivo or "").strip():
        raise TakoError("--cambiar-modelo pide --motivo: el cambio de modelo queda registrado.")
    nac.setdefault("modelo_cambios", []).append(
        {"T": ahora(), "de": previo.get("modelo"), "a": actual["modelo"], "motivo": motivo.strip()}
    )
    nac["modelo_lock"] = actual
    auditoria.registrar(
        ctx.home, tipo="cambio_modelo", comando="nacer", actor="control",
        motivo=f"{nac.get('id')} {rol}: {previo.get('modelo')} -> {actual['modelo']}: {motivo.strip()}",
    )
    return f"modelo cambiado de {previo.get('modelo')} a {actual['modelo']} (registrado)."


def _salida(ctx: Ctx, exp: dict, nac: dict, renace: bool, aviso_modelo: str | None = None) -> dict:
    lock = nac.get("modelo_lock") if isinstance(nac.get("modelo_lock"), dict) else None
    modelo = lock["modelo"] if lock and lock.get("modelo") else routing.modelo_para(ctx, nac["rol"])
    salida = {
        "expediente": exp["id"],
        "nacimiento": nac["id"],
        "paquete": nac["paquete"],
        "subagent_type": f"{PLUGIN}:{nac['rol']}",
        "model": modelo,
        "renace": renace,
        "runtime": nac.get("runtime") or runtimes.CLAUDE,
        "objetivo": (nac.get("objetivo") or {}).get("texto"),
        "prompt": f"PAQUETE: {nac['paquete']}\nLeé tu paquete y devolvé tu contrato.",
    }
    if aviso_modelo:
        salida["aviso_modelo"] = aviso_modelo
    return salida


def _volcar_pantallas(exp: dict, texto: str) -> None:
    """Cierre de `contratos`: la sección PANTALLAS queda como la lista de la pieza. Sin líneas, no pisa."""
    pantallas = contratos.leer_pantallas(texto)
    if pantallas:
        exp["pantallas"] = pantallas


_ITEM_DEFINICION = re.compile(r"^\s*(?:[-*]\s*)?\**(REQ|SUP)-(\d+)\**\s*[:.\-\u2014]?\s*(.+?)\s*$")
_SECCIONES_DEFINIDOR = ("OBJETIVO", "FUERA DE ALCANCE", "REQUISITOS", "CRITERIOS", "SUPUESTOS", "DECISIONES A LOCKEAR", "HUECOS DEL USUARIO")


def _volcar_definicion(exp: dict, texto: str) -> list[str]:
    """N9-31 (corrida 16): el Definidor escribió REQ y SUP, Control se los mostró a la persona y el expediente quedó con
    `requisitos: []` y `supuestos: []` (la ficha de Jira mostraba «Supuestos:» vacío). Al cerrar la definición, lo que
    falta se carga del contrato. Si Control ya los cargó, no se pisan."""
    seccion, hallados = "", {"REQ": [], "SUP": []}
    for linea in texto.splitlines():
        cabeza = linea.strip().strip("#*: ").upper()
        if cabeza in _SECCIONES_DEFINIDOR:
            seccion = cabeza
            continue
        m = _ITEM_DEFINICION.match(linea)
        if m and ((m.group(1) == "REQ" and seccion == "REQUISITOS") or (m.group(1) == "SUP" and seccion == "SUPUESTOS")):
            hallados[m.group(1)].append(m.group(3))
    cargados = []
    for prefijo, campo in (("REQ", "requisitos"), ("SUP", "supuestos")):
        if hallados[prefijo] and not exp.get(campo):
            exp[campo] = [{"id": f"{prefijo}-{i:02d}", "texto": x, "fuente": "definidor"} for i, x in enumerate(hallados[prefijo], 1)]
            cargados.append(f"{prefijo}-01 a {prefijo}-{len(hallados[prefijo]):02d}")
    return cargados


_DEC_LINEA = re.compile(r"^\s*(?:[-*]\s*)?\**(DEC-\d+)\**\s*(?:\([^)]*\))?\s*[:.\-\u2014]?\s*(.+?)\s*$")
_CABEZA = re.compile(r"^\s*#*\s*[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ ]{3,}(?:\s|$)")


def _volcar_decisiones(exp: dict, texto: str) -> list[str]:
    """N9-51 (corrida 23): las DEC del diseño del tarot no llegaron al expediente ni a Jira, y Tako no lo exigió. Al
    cerrar `contratos`, las DEC de la sección DECISIONES que el expediente no tiene se cargan lockeadas, con su id."""
    en, nuevas, choques = False, [], []
    actuales = {str(d.get("id")): d for d in exp.get("decisiones") or []}
    for linea in texto.splitlines():
        if linea.strip().upper().startswith("DECISIONES"):
            en = True
            continue
        if en and _CABEZA.match(linea) and not linea.strip().upper().startswith("DEC-"):
            break
        m = _DEC_LINEA.match(linea) if en else None
        if not m:
            continue
        id_, cuerpo = m.group(1), m.group(2)
        previa = actuales.get(id_)
        if previa is None:
            item = {"id": id_, "texto": cuerpo, "lockeada": True, "requiere_aprobacion": False, "fuente": "disenador"}
            exp.setdefault("decisiones", []).append(item)
            actuales[id_] = item
            nuevas.append(id_)
        elif " ".join(str(previa.get("texto") or "").split()).casefold() != " ".join(cuerpo.split()).casefold():
            choques.append(id_)
    avisos = []
    if nuevas:
        avisos.append(f"Cargué del diseño {', '.join(nuevas)}, lockeadas: no las cargues de nuevo.")
    if choques:
        avisos.append(f"{', '.join(choques)} ya existían con otro texto y no se pisaron: revisá cuál vale.")
    return avisos


def _volcar_corridas(exp: dict, texto: str) -> None:
    """Cierre del Verificador: cada EJECUCION se suma ya terminada. Sin la sección, la lista sigue igual."""
    nuevas = contratos.leer_corridas(texto)
    if not nuevas:
        return
    previas = exp.get("corridas")
    exp["corridas"] = (previas if isinstance(previas, list) else []) + nuevas


def _buscar(exp: dict, nac_id: str | None, clave: str | None = None) -> dict:
    candidatos = cp.pendientes(exp)
    if not nac_id and clave and len(candidatos) > 1:
        # L11: `--artefacto construccion-T-05` elige el nacimiento de esa T.
        por_t = [n for n in candidatos if n.get("tarea") and f"-{clave}".endswith(f"-{n['tarea']}")]
        if len(por_t) == 1:
            return por_t[0]
    if nac_id:
        for nac in candidatos:
            if nac.get("id") == nac_id:
                return nac
        raise TakoError(f"no hay nacimiento abierto con id {nac_id}: `tako get nacimiento`.")
    if not candidatos:
        raise TakoError("no hay nacimiento vivo que cerrar: `tako nacer` primero.")
    if len(candidatos) > 1:
        ids = ", ".join(str(n.get("id")) for n in candidatos)
        raise TakoError(f"hay varios nacimientos abiertos ({ids}): pasá --nacimiento ID.")
    return candidatos[0]


def cerrar(
    ctx: Ctx,
    exp: dict,
    clave: str | None,
    archivo: str | None,
    entrada: int | None,
    salida: int | None,
    nac_id: str | None,
    forzar: bool = False,
    motivo_forzado: str = "",
) -> str:
    exigir_abierto(exp)
    nac = _buscar(exp, nac_id, clave)
    motivo = perfiles.revocado(ctx, nac)
    if motivo:
        raise TakoError(f"{nac['id']}: {motivo}. Nacé de nuevo con otro perfil.")
    aviso = ""
    if archivo:
        rel = normalizar(ctx.project, archivo)
        aviso = _procedencia(ctx, exp, nac, rel, forzar, motivo_forzado)
        if not (ctx.project / rel).is_file():
            raise TakoError(
                f"no existe {rel} y {nac['id']} no tiene un transcript vinculado del que leerlo: reintentar no lo cambia. "
                "Si el oficio sigue corriendo, esperalo; si no arrancó, lanzalo con su paquete."
            )
        texto = (ctx.project / rel).read_text(encoding="utf-8")
        if not nac.get("quorum"):
            # QA-01/ADV-04: el mismo validador que `tako validar`. Inválido → error y el nacimiento sigue vivo.
            huecos = contratos.validar(str(nac.get("rol")), texto, exp, project=ctx.project, tarea=nac.get("tarea"))
            if huecos:
                raise TakoError(f"contrato de {nac.get('rol')} con huecos: " + "; ".join(huecos) + ".")
        if nac.get("rol") == "archivista":
            if contratos.pide_propuesta(exp):
                _validar_propuesta(ctx, exp, texto)
        objetivos = _tareas_del_veredicto(exp, nac, texto)
        # N9-38 (corrida 18): `cerrar --nacimiento N --archivo X` sin --artefacto guardaba el contrato del Diseñador como
        # «disenador-N-0002» y el flujo seguía en «no hay contratos». Sin clave, va a la canónica del rol.
        if not clave and not nac.get("quorum"):
            clave = clave_canonica(nac)
        exp.setdefault("artefactos", {})[clave or f"{nac['rol']}-{nac['id']}"] = rel
        if nac.get("rol") == "disenador" and clave == "contratos":
            _volcar_pantallas(exp, texto)
            dec_avisos = _volcar_decisiones(exp, texto)
            if dec_avisos:
                aviso = (aviso + " " if aviso else "") + " ".join(dec_avisos)
        elif nac.get("rol") == "definidor" and not nac.get("quorum"):
            volcados = _volcar_definicion(exp, texto)
            if volcados:
                aviso = (aviso + " " if aviso else "") + (f"Cargué del contrato {' y '.join(volcados)}: no los cargues de nuevo con "
                                                          "`tako add` (el mismo texto no se duplica).")
        elif nac.get("rol") == "verificador":
            _volcar_corridas(exp, texto)
        _guardar_veredicto(exp, nac, texto, objetivos)
        nac["bloqueo"] = bool(re.search(r"(?m)^\s*BLOQUEO\b", texto)) and "LISTO PARA VERIFICAR" not in texto and nac["rol"] == "constructor"
    elif clave:
        raise TakoError("--artefacto pide --archivo PATH.")

    ses = cargar_sesion(ctx)
    pend = ses.get("tokens_pendientes") or {}
    if not isinstance(pend, dict):
        pend = {}
    area = "quorum" if nac.get("quorum") else nac["rol"]
    tab = cargar_tablero(ctx)
    dato = pend.get(nac["id"]) if isinstance(pend.get(nac["id"]), dict) else {}
    if dato.get("fuente") not in ("medido_transcript", "medido_hook"):  # una sesión propia no pasa por los hooks de Control
        from takolib import contabilidad

        medido = contabilidad.uso_de_ejecucion(ctx.home, medicion.ejecucion_de(exp["id"], str(nac["id"])))
        if medido:
            dato = {**dato, **medido, "fuente": "medido_transcript"}
    lock = nac.get("modelo_lock") if isinstance(nac.get("modelo_lock"), dict) else {}
    modelo = dato.get("modelo") or lock.get("modelo")
    if entrada is not None or salida is not None:
        # Lo que entra por flags se declara, no se mide (TA-EXT): nunca como medido.
        registrar(
            ctx, exp, tab, area, nac["id"], int(entrada or 0), int(salida or 0), fuente_manual(),
            modelo=modelo, discrepante=bool(dato.get("discrepante")),
        )
        fuente = fuente_manual()
    elif dato.get("fuente") in ("medido_transcript", "medido_hook"):
        fuente = dato["fuente"]
        registrar(
            ctx, exp, tab, area, nac["id"], dato.get("in"), dato.get("out"), fuente,
            modelo=modelo, cache_read=dato.get("cache_read"), cache_creation=dato.get("cache_creation"),
            discrepante=bool(dato.get("discrepante")),
        )
    else:
        registrar(
            ctx, exp, tab, area, nac["id"], None, None, "desconocido",
            modelo=modelo, discrepante=bool(dato.get("discrepante")),
        )
        fuente = "desconocido"
    if nac["id"] in pend:
        del pend[nac["id"]]
        ses["tokens_pendientes"] = pend or None
        guardar_sesion(ctx, ses)

    nac["estado"] = "cerrado"
    _cerrar_objetivo(ctx, exp, nac)
    if nac.get("rol") == "archivista" and not nac.get("quorum"):
        exp["archivista_corrio"] = True
    if nac.get("rol") == "guardian" and not nac.get("quorum"):
        exp["guardian_corrio"] = True
    # Un paralelo cerrado no queda colgando en la lista.
    exp["paralelos"] = [n for n in exp.get("paralelos") or [] if n.get("estado") != "cerrado"]
    if not exp["paralelos"]:
        exp.pop("paralelos", None)
    guardar_expediente(ctx, exp, tab=tab)
    cp.tomar_foto(ctx, "manual")
    return f"cerrado {nac['id']} {nac['rol']} tokens={fuente}" + (f"\n{aviso}" if aviso else "")


def _procedencia(ctx: Ctx, exp: dict, nac: dict, rel: str, forzar: bool, motivo: str) -> str:
    """N9-06: el contrato que se cierra es el del oficio. Sin archivo, se escribe desde su mensaje final; con archivo,
    tiene que coincidir con lo que el oficio escribió o dijo. Deja `nac["procedencia"]` y devuelve un aviso."""
    from takolib import procedencia

    if nac.get("quorum"):
        return ""
    destino = ctx.project / rel
    r = procedencia.cotejar(ctx, exp, nac, destino, cargar_sesion(ctx))
    estado_ = r["estado"]
    if estado_ == "escribir":
        guardar_texto(destino, r["texto"])
        nac["procedencia"] = "mensaje final"
        return f"CONTRATO {rel} escrito desde el mensaje final de {nac['id']}"
    if estado_ in ("coincide", "sin_cotejo"):
        nac["procedencia"] = r.get("origen") or "sin cotejo"
        return ""
    problema = (f"{rel} no es el contrato que dejó {nac['id']} ({nac.get('rol')}): {r.get('detalle')}"
                if estado_ == "distinto" else f"{nac['id']} ({nac.get('rol')}) no dejó contrato: {r.get('detalle')}")
    if not forzar:
        salida = (f"Borrá {rel} y `tako cerrar` lo escribe tal cual desde el oficio" if estado_ == "distinto"
                  else "renacelo con el mismo paquete (`tako restart`)")
        raise TakoError(f"{problema}. Un contrato de oficio no se edita: si está mal, NO ENTRA o un nacimiento nuevo. "
                        f"{salida}; si de verdad hace falta, `--forzar --motivo \"…\"`, que queda en la auditoría.")
    auditoria.registrar(ctx.home, tipo="forzado", comando="cerrar", actor="control",
                        motivo=f"contrato {rel} de {nac['id']}: {problema}. Motivo: {motivo}", entrada=nac.get("id"))
    nac["procedencia"] = "forzado"
    return f"AVISO {problema}. Quedó en la auditoría como forzado."


def _cerrar_objetivo(ctx: Ctx, exp: dict, nac: dict) -> None:
    """El objetivo se da por cumplido por lo que se entregó, no porque el oficio terminó. Para el Constructor, entregar no
    alcanza: su ejecución es un éxito o un fracaso cuando el Verificador mide la tarea."""
    from takolib import contabilidad

    bloqueo = bool(nac.get("bloqueo")) or nac.get("veredicto") == "BLOQUEO"
    if isinstance(nac.get("objetivo"), dict):
        nac["objetivo"]["estado"] = "bloqueado" if bloqueo else "cumplido"
    obj.cerrar_intento(exp, nac, "bloqueo" if bloqueo else "entregado", ahora())

    def resultado(id_: str, r: str) -> None:
        try:
            contabilidad.registrar_resultado(ctx.home, medicion.ejecucion_de(exp["id"], id_), r, busy_ms=1500)
        except Exception:
            pass  # el ledger no frena un cierre; `tako dashboard` se pone al día

    if nac.get("rol") != "constructor" or bloqueo:
        resultado(nac["id"], "bloqueo" if bloqueo else "exito")
    if nac.get("rol") == "verificador" and nac.get("veredicto") in ("ENTRA", "NO ENTRA") and not nac.get("quorum"):
        for tarea in exp.get("tareas") or []:
            if tarea.get("veredicto") != nac["veredicto"]:
                continue
            # N9-15 (corrida 6): un NO ENTRA de la ola marca fracaso a los Constructores de todas sus T. Si después la
            # T entra sin una construcción nueva, aquel fracaso era de otra T: la última ejecución pasa a éxito.
            corregibles = ("entregado", "fracaso") if nac["veredicto"] == "ENTRA" else ("entregado",)
            ultima = next((e for e in reversed(tarea.get("ejecuciones") or [])
                           if e.get("rol") == "constructor" and e.get("estado") in corregibles), None)
            if ultima is not None:
                ultima["estado"] = "exito" if nac["veredicto"] == "ENTRA" else "fracaso"
                resultado(ultima["id"], ultima["estado"])


def _tareas_del_veredicto(exp: dict, nac: dict, texto: str) -> list[str]:
    """Regla ADV-05: el veredicto del Verificador solo se registra en las T que mide.

    Con `--tarea`, esa T. Sin `--tarea`: las T `lista` que el informe nombra; si no nombra
    ninguna, solo se acepta cuando hay una única T `lista`; con varias se rechaza."""
    if nac.get("rol") != "verificador" or nac.get("quorum"):
        return []
    if nac.get("tarea"):
        return [str(nac["tarea"])]
    listas = [str(t.get("id")) for t in exp.get("tareas") or [] if t.get("estado") == "lista"]
    nombradas = [i for i in listas if re.search(rf"(?<![\w-]){re.escape(i)}(?!\d)", texto)]
    if nombradas:
        return nombradas
    if len(listas) > 1:
        raise TakoError(
            f"el informe no nombra qué T mide ({', '.join(listas)}): nacé al Verificador con `--tarea T-0N` "
            "o nombrá cada T cubierta en COBERTURA."
        )
    return listas


def _guardar_veredicto(exp: dict, nac: dict, texto: str, objetivos: list[str] | None = None) -> None:
    """L5: el veredicto queda en el nacimiento, en las T medidas (solo ellas) y en el expediente (Guardián)."""
    rol = nac.get("rol")
    if rol not in contratos.VEREDICTOS or nac.get("quorum"):
        return
    encontrados = contratos._veredictos(texto, contratos.VEREDICTOS[rol])
    if not encontrados:
        return
    v = encontrados[0]
    nac["veredicto"] = v
    if rol == "verificador":
        for t in exp.get("tareas") or []:
            if t.get("id") in (objetivos or []):
                t["veredicto"] = v
        if v == "ENTRA":
            evidencia.marcar_citadas(exp, texto, str(nac.get("id")))
    elif rol == "guardian":
        exp["guardian_veredicto"] = v
