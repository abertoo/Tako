"""El paquete con el que nace un oficio. Empieza por el objetivo de esta ejecución.

Manda el presupuesto en tokens: el paquete, su anexo y todo lo que LEE obliga a leer tienen que entrar en el contexto del
modelo con lugar para el sistema, la skill, el trabajo, el razonamiento y la respuesta. Si no entra, no se recorta nada:
se frena y se replanifica. El tope de líneas es solo de presentación: pasado, las DEC y los SUP van a un anexo.
"""

from __future__ import annotations

from takolib import contratos
from takolib.redaccion import redactar
from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.modelo import DEVOLVE, DEVOLVE_SIN_FEATURE, ROLES
from takolib.store import tope
from takolib.util import ahora, guardar_texto, rel_desde, vigentes


def _ultimas_bitacora(exp: dict, n: int = 5) -> list[str]:
    planas: list[str] = []
    bitacora = exp.get("bitacora") or {}
    for linea in bitacora.get("paso") or []:
        planas.append(f"paso: {linea}")
    for linea in bitacora.get("quedo") or []:
        planas.append(f"quedo: {linea}")
    siguiente = bitacora.get("siguiente") or ""
    if str(siguiente).strip():
        planas.append(f"siguiente: {siguiente}")
    if not planas:
        return ["-"]
    return planas[-n:]


def _siguientes_id(prefijo: str, existentes: list[str]) -> str:
    import re

    mayor = 0
    for item in existentes:
        match = re.fullmatch(rf"{prefijo}-(\d+)", item)
        if match:
            mayor = max(mayor, int(match.group(1)))
    return f"{prefijo}-{mayor + 1:04d}"


def nuevo_id_paquete(ctx: Ctx, exp: dict, prefijo: str) -> str:
    carpeta = ctx.home / "artefactos" / exp["id"] / "paquetes"
    existentes: list[str] = []
    if carpeta.is_dir():
        existentes = [p.stem for p in carpeta.glob(f"{prefijo}-*.md")]
    nacimiento = exp.get("nacimiento") or {}
    if isinstance(nacimiento, dict) and nacimiento.get("id"):
        existentes.append(str(nacimiento["id"]))
    return _siguientes_id(prefijo, existentes)


SUPERFICIES = ("auth", "pagos", "pii", "dinero", "secretos", "permisos")


def armar_texto(
    ctx: Ctx,
    exp: dict,
    rol: str,
    hacer: str,
    lee: list[str],
    tarea: str | None,
    nudo: str | None,
    caminos: str | None,
    escribi: str | None = None,
    anexo: str | None = None,
    objetivo: dict | None = None,
    identidad: str = "",
) -> str:
    """Con `anexo`, las DEC lockeadas y los SUP van por id y su texto completo queda en ese archivo (lectura
    obligatoria del oficio). AC y límites nunca salen del paquete: son lo que la persona aprobó en G0."""
    if rol not in ROLES:
        raise TakoError(
            "rol inválido: archivista, definidor, disenador, planificador, constructor, "
            "verificador, guardian o liberador."
        )
    if not str(hacer).strip():
        raise TakoError('falta --hacer "…": el paquete tiene que decir qué hacer ahora.')

    gates = exp.get("gates") or {}
    gate_txt = ",".join(
        f"{nombre}={gates.get(nombre)}"
        for nombre in ("g0", "g1", "g2")
        if gates.get(nombre)
    ) or "-"
    ciclo = exp.get("ciclo") or "-"
    turno = rol
    operacion = exp.get("operacion") or "-"
    tamano = exp.get("tamano") or "-"

    lineas = [
        "PAQUETE",
        f"{exp['id']} / {exp.get('estado')} / {ciclo} / {turno} / {operacion} / {tamano} / {gate_txt}",
        "",
    ]
    if objetivo:
        lineas += ["OBJETIVO PRINCIPAL", objetivo["texto"], *(f"- {c}" for c in objetivo["criterios"] if rol == "constructor"),
                   "IDENTIDAD", identidad, ""]
    lineas += ["OBJETIVO", (exp.get("objetivo") or exp.get("objetivo_unico") or "-")]
    pedido = " ".join(str(exp.get("pedido_original") or "").split())
    if rol == "definidor" and pedido and pedido != " ".join(str(lineas[-1]).split()):
        # rc.12: el Definidor contrasta los AC con el pedido literal (corrida ciega 3: el Medio Cielo y el cierre
        # de la tirada no estaban ni en AC ni en FUERA DE ALCANCE).
        lineas += ["PEDIDO (literal del usuario; lo que no cubre este objetivo va a FUERA DE ALCANCE)", pedido]
    lineas.append("LIMITES")
    limites = exp.get("limites") or []
    if limites:
        lineas.extend(f"- {item}" for item in limites)
    else:
        lineas.append("-")
    lineas.append("AC")
    aceptacion = vigentes(exp.get("aceptacion"))
    if aceptacion:
        lineas.extend(f"{ac.get('id')} {ac.get('texto')}" for ac in aceptacion)
    else:
        lineas.append("-")
    decs = [d for d in vigentes(exp.get("decisiones")) if d.get("lockeada")]
    supuestos = vigentes(exp.get("supuestos"))
    if anexo:
        lineas.append(f"DEC LOCKEADAS ({len(decs)}, texto completo en ANEXO)")
        lineas.append(", ".join(str(d.get("id")) for d in decs) or "-")
        lineas.append(f"SUP ({len(supuestos)}, texto completo en ANEXO)")
        lineas.append(", ".join(str(x.get("id")) for x in supuestos) or "-")
    else:
        lineas.append("DEC LOCKEADAS")
        if decs:
            lineas.extend(f"{d.get('id')} {d.get('texto')}" for d in decs)
        else:
            lineas.append("-")
        lineas.append("SUP")
        if supuestos:
            lineas.extend(f"{x.get('id')} {x.get('texto')}" for x in supuestos)
        else:
            lineas.append("-")
    lineas.append("QUE PASO")
    lineas.extend(_ultimas_bitacora(exp))
    lineas.append("QUE TENES QUE HACER AHORA")
    lineas.extend(str(hacer).splitlines() or ["-"])
    if tarea:
        detalle = next((t for t in exp.get("tareas") or [] if t.get("id") == tarea), None)
        if detalle is None:
            raise TakoError(f"no existe {tarea}: `tako add tarea …`.")
        lineas.append(f"TAREA {tarea} · ola {detalle.get('ola')} · {detalle.get('pieza')}")
        lineas.append(f"criterio de hecho: {detalle.get('criterio')}")
        lineas.append("files_write: " + (", ".join(detalle.get("files_write") or []) or "-"))
        lineas.append("files_read: " + (", ".join(detalle.get("files_read") or []) or "-"))
        if int(detalle.get("vueltas") or 0) > 0:
            extra = detalle.get("presupuesto") or []
            lineas.append(f"vuelta {detalle.get('vueltas')} de {int(tope(ctx, 'vueltas')) + sum(p['vueltas'] for p in extra)} de esta T "
                          "(viene de NO ENTRA: leé el REPLANTEO MINIMO en LEE)")
            if extra:
                lineas.append(f"ESTRATEGIA NUEVA, obligatoria: {extra[-1]['estrategia']} · causa hallada: {extra[-1]['causa']}. "
                              "No repitas lo que ya falló.")
    if rol == "verificador" and not tarea and not nudo:  # N7-06: si mide varias, el cierre exige que las nombre
        medidas = [t for t in exp.get("tareas") or [] if t.get("estado") == "lista"]
        if len(medidas) > 1:
            lineas.append("MEDÍS ESTAS TAREAS, nombrá cada una en COBERTURA: " + "; ".join(f"{t['id']} {t.get('pieza')}" for t in medidas))
    if rol == "verificador" and not nudo:
        from takolib.evidencia import ultima_ola

        if ultima_ola(exp) and len({t.get("ola") for t in exp.get("tareas") or []}) > 1:
            # N9-69 (corrida 31): el Verificador de la última ola marcó «fuera de ola» los AC de la ola 1 y hubo que
            # nacer tres para la misma ola. La skill tiene la regla, pero el paquete no decía que esta era la última.
            lineas.append("ÚLTIMA OLA: COBERTURA nombra cada AC del L0, uno por línea, con una E-nnnn vigente. Ninguno va "
                          "«fuera de ola»: los de olas anteriores citan la evidencia que ya tienen (`tako evidencia lista`).")
        lineas += _medicion(ctx, exp, tarea)
    if rol == "guardian" and exp.get("guardian_trigger"):
        que = ", ".join(exp.get("guardian_superficies") or [])
        lineas.append(f"TRIGGER: {que or 'sin nombrar. Mirá las seis superficies: ' + ', '.join(SUPERFICIES)}")
    if rol == "liberador":
        lineas.append(_linea_guardian(exp))
    lineas.append("LEE")
    if anexo:
        lineas.append(f"{anexo} (ANEXO: leelo entero antes de empezar; DEC y SUP valen igual que si estuvieran acá)")
    obligatorios = [p for p in lee if not p.startswith(CONSULTA)]
    consulta = [p[len(CONSULTA):] for p in lee if p.startswith(CONSULTA)]
    if obligatorios:
        lineas.extend(obligatorios)
    else:
        lineas.append("-")
    if consulta:
        # N9-29 (corrida 14): data/ciudades.js (~160 mil tokens) estaba en files_write y el Constructor de la
        # correctiva no podía nacer. Un archivo así no lo lee entero nadie; se consulta.
        lineas.append("CONSULTA (archivos de la tarea demasiado grandes para leerlos enteros: no los abras de una vez; "
                      "buscá con Grep o leé por partes con offset y limit lo que la tarea toca)")
        lineas.extend(f"{p} (~{tokens_archivo(ctx, p)} tokens)" for p in consulta)
    if rol in ("constructor", "verificador"):
        lineas += _verificacion(ctx)
        maqueta = next((t.get("maqueta") for t in exp.get("tareas") or [] if t.get("id") == tarea), None)
        if maqueta and rol == "constructor" and not nudo:
            # Va acá y no en la skill: interfaz.md se abrió en 14 de 127 corridas, y medir algo no alcanzaba (6 de 11 NO ENTRA).
            lineas.append(f"MAQUETA {maqueta}: antes de LISTO, por cada pantalla de tu T y cada ancho del AC, compará contra ella tamaño y "
                          "peso del texto, espacio, alto y color. En DESVIOS: qué elementos comparaste y qué difiere")
    lineas.append("NO LEAS")
    lineas.append("chat, skills que LEE no liste ni pida la tuya, otros expedientes, olas que no tocan")
    lineas.append("DEVOLVE")
    devolve = DEVOLVE[rol]
    if rol == "archivista" and contratos.pide_propuesta(exp):
        devolve += DEVOLVE_SIN_FEATURE
        from takolib import jira

        proyecto = jira.proyecto_jira(ctx)
        if proyecto:
            devolve += f" · proyecto {proyecto}"
    lineas.append(devolve)
    if escribi:
        lineas.append(f"ESCRIBI tu contrato en {escribi} (Write) y devolvelo también como mensaje final")

    from takolib.memoria import consultar

    consulta = " ".join(
        parte
        for parte in (exp.get("objetivo"), exp.get("objetivo_unico"), hacer)
        if parte
    )
    memoria = consultar(ctx, consulta, k=3, de=exp["id"], excluir=exp["id"]) if consulta.strip() else []
    if memoria:
        lineas.append("MEMORIA")
        lineas.extend(memoria[:3])
    from takolib import conocimiento

    sabido = conocimiento.consultar(ctx, consulta) if consulta.strip() else []
    if sabido:
        lineas.append("LO QUE SE SABE DEL REPO (solo lo confirmado vale como requerimiento; lo contradictorio se pregunta)")
        lineas.extend(sabido)
    if nudo:
        lineas.append("QUORUM")
        lineas.append(f"NUDO {nudo}")
        if caminos:
            lineas.append(f"CAMINOS {caminos}")

    texto = redactar("\n".join(lineas) + "\n")[0]  # SEC-03: el oficio no recibe secretos del expediente
    limite = int(tope(ctx, "paquete"))
    if len(texto.splitlines()) > limite and not anexo and ((exp.get("decisiones") or []) or (exp.get("supuestos") or [])):
        raise PaqueteLargo(f"paquete supera las {limite} líneas")
    return texto


def _medicion(ctx: Ctx, exp: dict, tarea: str | None) -> list[str]:
    """Qué AC le tocan a esta medición según el plan, cuáles ya tienen evidencia para citar y cuáles vencieron."""
    from takolib import evidencia

    if exp.get("operacion") == "definir-solo":
        return []
    propios, lineas = evidencia.asignados(exp, tarea), []
    vale, vencidas = evidencia.balance(ctx.project, exp, ctx.home)
    if propios:
        resto = "" if evidencia.ultima_ola(exp) else ". Los demás no se miden acá: «fuera de ola»"
        lineas.append("AC DE ESTA OLA, según el plan: " + ", ".join(propios) + resto)
    if vale:
        lineas.append("YA CON EVIDENCIA VIGENTE: se cita, no se repite, salvo un AC que el informe anterior dejó en no: "
                      + ", ".join(f"{ac} {e}" for ac, e in vale.items()))
    if vencidas:
        lineas.append("VENCIDA por un cambio posterior: " + ", ".join(f"{r['ac']} {r['id']}" for r in vencidas) + ". Si el diff no toca "
                      "lo que el AC mira, `tako evidencia repetir --ac …` corre el mismo comando y citás la nueva; si lo toca, medilo entero")
    return lineas


def _verificacion(ctx: Ctx) -> list[str]:
    """Cómo se prueba este repo, con la fuente. Un comando inferido se marca: hay que confirmarlo antes de citarlo."""
    from takolib import inventario

    inv = inventario.cargar(ctx) or {}
    cmds = [f"`{c['comando']}` ({c['fuente']}{'' if c.get('confianza') == 'declarado' else ', inferido: confirmalo'})"
            for c in ((inv.get("comandos") or {}).get("probar") or [])[:3]]
    lineas = ["VERIFICACION", "Pruebas del repo: " + ("; ".join(cmds) or "ninguna declarada; definí la tuya para este criterio")]
    herramientas = _herramientas_elegidas(ctx)
    if herramientas:
        # N9-39 (corrida 19): playwright-cli estaba instalado por Tako fuera del PATH; el Constructor y el Verificador
        # corrieron `which playwright-cli`, no lo encontraron y probaron la interfaz con guiones propios.
        from takolib import externos

        otro = externos.navegador_de_respaldo() if "playwright-cli" in herramientas else ""
        lineas.append("Especialistas instalados (no están en el PATH, no los busques con which): "
                      + "; ".join(f"{n} → `tako externos correr {n} -- …`"
                                  + (f" (acá no hay Chrome: `open <url> --browser={otro}`)" if otro and n == "playwright-cli" else "")
                                  for n in herramientas))
    return lineas


def _herramientas_elegidas(ctx: Ctx) -> list[str]:
    """Programas que el repo eligió y el alta verificó. Lee lo registrado; no corre nada."""
    try:
        from takolib import capacidades, externos

        seleccion = capacidades.cargar(ctx).get("seleccion") or {}
        return [n for n, d in seleccion.items() if isinstance(d, dict) and d.get("decision") == "aceptada"
                and (d.get("comprobacion") or {}).get("estado") == "verificada"
                and (externos.CATALOGO.get(n) or {}).get("modo") == "herramienta"]
    except Exception:
        return []


RESERVAS = {"sistema y skill": 30000, "trabajo": 40000, "razonamiento": 16000, "respuesta": 16000}


def estimar_tokens(texto: str | bytes) -> int:
    """Cota alta sin tokenizador: un token cada 3 bytes. Sirve para no pasarse, no para contabilizar consumo."""
    return (len(texto if isinstance(texto, bytes) else texto.encode("utf-8")) + 2) // 3


def presupuesto(ctx: Ctx) -> int:
    from takolib import contexto

    ventana = contexto._config(ctx.home).get("ventana")
    ventana = int(ventana) if isinstance(ventana, (int, float)) and ventana > 0 else contexto.VENTANA_DEFAULT
    return max(0, ventana - sum(RESERVAS.values()))


CONSULTA = "consulta:"


def umbral_consulta(ctx: Ctx) -> int:
    """Tokens a partir de los cuales un archivo de la tarea se consulta en vez de leerse entero (N9-29)."""
    return min(20_000, max(1, presupuesto(ctx) // 4))


def tokens_archivo(ctx: Ctx, rel: str) -> int:
    p = ctx.project / rel
    return (p.stat().st_size + 2) // 3 if p.is_file() else 0


def exigir_que_entre(ctx: Ctx, paquete: str, anexo: str, lee: list[str]) -> dict:
    """Suma lo obligatorio. Si no entra, dice qué pesa y cómo replanificar; nunca trunca. Lo marcado `consulta:` no es
    obligatorio: es un archivo de la tarea demasiado grande para leerlo entero (N9-29)."""
    pesos = [("el paquete", estimar_tokens(paquete) + estimar_tokens(anexo))]
    for rel in lee:
        if rel.startswith(CONSULTA):
            continue
        p = ctx.project / rel
        if p.is_file():
            pesos.append((rel, (p.stat().st_size + 2) // 3))
    total, tope_tokens = sum(n for _, n in pesos), presupuesto(ctx)
    if total > tope_tokens:
        mayores = ", ".join(f"{n} (~{t})" for n, t in sorted(pesos, key=lambda x: -x[1])[:3])
        raise TakoError(f"lo obligatorio no entra en el contexto: ~{total} tokens y hay lugar para {tope_tokens}. Lo que más pesa: "
                        f"{mayores}. No se recorta: acotá --lee o files_read, o partí la tarea (`tako partir`, `tako add tarea`).")
    return {"tokens_estimados": total, "presupuesto": tope_tokens}


def _linea_guardian(exp: dict) -> str:
    """T3 (rc.7): el Liberador lee del paquete si el Guardián correspondía. Sin esta línea, un Guardián que no
    corrió porque la máscara no lo pedía parecía "callado" y el Liberador lo marcaba como hueco."""
    from takolib.garantias import _mascara, _rol_exigido

    valor = _mascara(exp, "guardian")
    trigger = "si" if exp.get("guardian_trigger") else "no"
    if not _rol_exigido(exp, "guardian"):
        return f"GUARDIAN no aplica: máscara guardian={valor}, guardian_trigger={trigger}. Sin trigger no corre: no es un hueco."
    veredicto = exp.get("guardian_veredicto") or ("sin veredicto" if exp.get("guardian_corrio") else "no corrió")
    return f"GUARDIAN exigido (máscara guardian={valor}, guardian_trigger={trigger}): {veredicto}"


class PaqueteLargo(TakoError):
    pass


def texto_anexo(exp: dict) -> str:
    lineas = [f"ANEXO del paquete · {exp['id']}", "", "DEC LOCKEADAS"]
    decs = [d for d in vigentes(exp.get("decisiones")) if d.get("lockeada")]
    lineas.extend(f"{d.get('id')} {d.get('texto')}" for d in decs) if decs else lineas.append("-")
    lineas += ["", "SUP"]
    sups = vigentes(exp.get("supuestos"))
    lineas.extend(f"{x.get('id')} {x.get('texto')}" for x in sups) if sups else lineas.append("-")
    return redactar("\n".join(lineas) + "\n")[0]


def escribir(
    ctx: Ctx,
    exp: dict,
    rol: str,
    hacer: str,
    lee: list[str],
    tarea: str | None,
    nudo: str | None,
    caminos: str | None,
    prefijo_id: str,
    modelo: str = "",
    perfil: dict | None = None,
    runtime: str = "",
) -> tuple[str, str]:
    from takolib import externos, objetivos

    id_ = nuevo_id_paquete(ctx, exp, prefijo_id)
    objetivo = objetivos.de_ejecucion(exp, rol, tarea, id_) if not nudo else None
    intento = 1 + sum(1 for t in exp.get("tareas") or [] if t.get("id") == tarea for e in t.get("ejecuciones") or [] if e.get("rol") == rol)
    perfil_txt = f"{perfil['id']} v{perfil['version']}" if perfil else rol
    identidad = (f"{objetivos.jerarquia(exp, objetivo)} · perfil {perfil_txt} · intento {intento} · objetivo {objetivo['revision']}"
                 + (f" · modelo {modelo}" if modelo else "")) if objetivo else ""
    # L12: el L2 (no Constructor) escribe su contrato; Control pasa el path a validar/cerrar.
    escribi = None
    if rol != "constructor":
        escribi = rel_desde(ctx.project, ctx.home / "artefactos" / exp["id"] / f"{id_}-{rol}.md")
    destino = ctx.home / "artefactos" / exp["id"] / "paquetes" / f"{id_}.md"
    # Perfil y reglas se copian al nacer: una versión nueva no le cambia las instrucciones a quien ya está trabajando.
    from takolib import aprendizaje

    lee = list(lee) if nudo else externos.sumar_a_lee(ctx, rol, lee, runtime)
    if perfil:
        copia = destino.with_name(f"{id_}-perfil.md")
        guardar_texto(copia, f"# Perfil {perfil['id']} v{perfil['version']}\n\n{perfil['texto']}")
        lee.append(rel_desde(ctx.project, copia))
    copia = destino.with_name(f"{id_}-reglas.md")
    if aprendizaje.fijar(ctx, rol, copia) is not None:
        lee.append(rel_desde(ctx.project, copia))
    cuerpo_anexo = ""
    try:
        texto = armar_texto(ctx, exp, rol, hacer, lee, tarea, nudo, caminos, escribi, objetivo=objetivo, identidad=identidad)
    except PaqueteLargo:
        # Un expediente estándar con muchas DEC y SUP no cabe en el tope (corrida ciega 1 de la rc.5).
        # AC y límites quedan en el paquete; DEC y SUP pasan a un anexo de lectura obligatoria.
        anexo = destino.with_name(f"{id_}-anexo.md")
        texto = armar_texto(ctx, exp, rol, hacer, lee, tarea, nudo, caminos, escribi,
                            anexo=rel_desde(ctx.project, anexo), objetivo=objetivo, identidad=identidad)
        cuerpo_anexo = texto_anexo(exp)
    exigir_que_entre(ctx, texto, cuerpo_anexo, lee)
    if cuerpo_anexo:
        guardar_texto(anexo, cuerpo_anexo)
    guardar_texto(destino, texto)
    return id_, rel_desde(ctx.project, destino)


def marcar_hora() -> str:
    return ahora()
