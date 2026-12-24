"""`tako lab`: la campaña de ensayo de un expediente, de los mundos al pasaporte."""

from __future__ import annotations

import concurrent.futures
import json
import re
import subprocess
from pathlib import Path

from takolib import lab_evidencia as ev, lab_gateway as gw, lab_mundo as mundo
from takolib.ctx import Args, Ctx
from takolib.errores import TakoError
from takolib.util import ahora, cargar_json, guardar_json, guardar_texto

PARALELAS = 2  # sesiones a la vez; `config.lab.paralelas` lo cambia
VUELTAS_LAB = 3


def _cfg(ctx: Ctx) -> dict:
    try:
        d = cargar_json(ctx.home / "config.json").get("lab")
    except (OSError, ValueError, AttributeError):
        d = None
    return d if isinstance(d, dict) else {}


# --- alta del Lab ---------------------------------------------------------------------------------

def detectar(ctx: Ctx) -> list[dict]:
    """Qué contratos se pueden proponer mirando el inventario. Propone; no inventa un arranque que no vio."""
    from takolib import inventario

    inv = inventario.cargar(ctx) or {}
    interfaz, comandos = inv.get("interfaz") or {}, inv.get("comandos") or {}
    arranques = [str(c.get("comando")) for c in comandos.get("ejecutar") or []]
    salida = []
    for clave, adaptador in (("web", "web"), ("api", "api")):
        if interfaz.get(clave):
            salida.append({"adaptador": adaptador, "por": ", ".join(str(x) for x in interfaz.get("evidencia") or [])[:200], "arranque": arranques[:1]})
    if not salida:
        salida.append({"adaptador": "cli", "por": "no se vio una interfaz web ni una API", "arranque": arranques[:1]})
    return salida


def init(ctx: Ctx) -> str:
    """Crea `delivery/lab/` con su repo privado. El producto no lo ve: su .gitignore es una lista blanca que no lo incluye."""
    base = mundo.raiz(ctx)
    for d in ("mundos", "escenarios", "campanas", "regresion"):
        (base / d).mkdir(parents=True, exist_ok=True)
    if not (base / ".git").is_dir():
        subprocess.run(["git", "init", "-q"], cwd=base, check=False, capture_output=True, stdin=subprocess.DEVNULL)
    rastreado = en_el_producto(ctx)
    if rastreado:
        raise TakoError(f"el repo del producto versiona {rastreado[0]}: sacalo con `git rm -r --cached {ctx.home.name}/lab` antes de seguir.")
    lineas = [f"{ctx.home.name}/lab listo, con su propio repo Git privado (conviene un remoto privado como respaldo)."]
    if not mundo.listar(ctx):
        lineas.append("Falta declarar un mundo en lab/mundos/<id>.json. Detectado:")
        for p in detectar(ctx):
            lineas.append(f"  {p['adaptador']} ({p['por'] or 'sin evidencia'})" + (f" · arranque visto: {p['arranque'][0]}" if p["arranque"] else " · no se vio cómo arranca"))
        lineas.append("Los cuatro contratos (mundo, adaptador, oráculo y población) están en skills/fases/references/lab.md.")
    return "\n".join(lineas)


def en_el_producto(ctx: Ctx) -> list[str]:
    r = subprocess.run(["git", "ls-files", "--stage", "--", f"{ctx.home.name}/lab"], cwd=ctx.project, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", stdin=subprocess.DEVNULL)
    return [l.split("\t", 1)[-1] for l in r.stdout.splitlines() if l.strip()] if r.returncode == 0 else []


def problemas(ctx: Ctx) -> list[str]:
    """Lo que `tako validar` y el cierre miran del Lab. Vacío si no se usa."""
    if not mundo.raiz(ctx).is_dir():
        return []
    salida = [f"el producto versiona el Lab ({x}): es privado" for x in en_el_producto(ctx)[:1]] + [f"regresión alterada: {x}" for x in ev.sellos_rotos(ctx)]
    for revisar in (lambda: ev.poblacion(ctx), lambda: [mundo.cargar(ctx, i) for i in mundo.listar(ctx)]):
        try:
            revisar()
        except TakoError as e:
            salida.append(e.message)
    return salida


def guardar_version(ctx: Ctx, mensaje: str) -> None:
    """Commit en el repo privado del Lab. Nunca en el del producto."""
    base = mundo.raiz(ctx)
    if not (base / ".git").is_dir():
        return
    for orden in (["add", "-A"], ["-c", "user.name=Tako Lab", "-c", "user.email=lab@tako.invalid", "-c", "commit.gpgsign=false", "commit", "-q", "-m", mensaje]):
        subprocess.run(["git", *orden], cwd=base, capture_output=True, stdin=subprocess.DEVNULL)


# --- campaña --------------------------------------------------------------------------------------

def de_expediente(ctx: Ctx, exp_id: str) -> list[dict]:
    salida = []
    for p in sorted((mundo.raiz(ctx) / "campanas").glob("CP-*/campana.json")):
        d = cargar_json(p)
        if d.get("expediente") == exp_id:
            salida.append(d)
    return salida


def vigente(ctx: Ctx, exp_id: str) -> dict:
    todas = de_expediente(ctx, exp_id)
    if not todas:
        raise TakoError(f"{exp_id} no tiene una campaña: `tako lab plan`.")
    return todas[-1]


def anotar_en_expediente(ctx: Ctx, exp_id: str, d: dict) -> None:
    """Lo que el flujo necesita saber: qué campaña es y qué bloquea. El detalle queda en el Lab."""
    from takolib import estado, store

    with estado.transaccion(ctx, "lab"):
        exp = store.cargar_expediente(ctx, exp_id)
        exp["lab"] = {"campana": d.get("id"), "nivel": d["nivel"], "estado": d["estado"], "consolidada": bool(d.get("consolidada") or not d.get("id")),
                      "bloqueantes": [f"{d['id']}/{h['id']}" for h in d["hallazgos"] if ev.es_bloqueante(h)]}
        store.guardar_expediente(ctx, exp)


def _tokens(d: dict) -> int:
    return sum(s.get("tokens") or 0 for s in d.get("sesiones") or [])


def ensayar(ctx: Ctx, cp: str, solo: list[str]) -> str:
    """Corre las lentes pendientes. Corta las opcionales si ya no aparece nada nuevo, y todas si se pasa el techo de tokens."""
    from takolib import lab_sesion

    d = ev.cargar(ctx, cp)
    ya = [l for l in d["lentes"] if l["estado"] in ("pendiente", "cortada") and (not solo or l["lente"] in solo)]
    if solo and {l["lente"] for l in ya} != set(solo):
        raise TakoError(f"lentes pendientes de {cp}: {', '.join(l['lente'] for l in d['lentes'] if l['estado'] in ('pendiente', 'cortada')) or 'ninguna'}.")
    tandas = [[l for l in ya if l["lente"] != "critico" and not l["opcional"]], *[[l] for l in ya if l["opcional"] and l["lente"] != "critico"],
              [l for l in ya if l["lente"] == "critico"]]
    limite = None
    for tanda in filter(None, tandas):
        d = ev.cargar(ctx, cp)
        motivo = None
        if _tokens(d) >= int(_cfg(ctx).get("tope_tokens") or d["tope_tokens"]):
            motivo = "techo de tokens de la campaña"
        elif not solo and all(l["opcional"] for l in tanda) and tanda[0]["lente"] != "critico" and ev.saturada(d):
            motivo = "saturación: las dos últimas lentes no encontraron nada nuevo"
        if motivo or limite:
            for l in tanda:
                ev.cambiar(ctx, cp, lambda d, n=l["lente"]: ev._lente(d, n).update(estado="no ensayada", motivo=motivo or limite))
            continue
        with concurrent.futures.ThreadPoolExecutor(int(_cfg(ctx).get("paralelas") or PARALELAS)) as pool:
            for r in pool.map(lambda l: lab_sesion.abrir(ctx, cp, l["lente"], "critica" if l["lente"] == "critico" else "ensayo"), tanda):
                if r["limite"]:
                    limite = r["motivo"]
    if limite:
        for l in ev.cargar(ctx, cp)["lentes"]:
            if l["estado"] == "no ensayada" and l.get("motivo") == limite:
                ev.cambiar(ctx, cp, lambda d, n=l["lente"]: ev._lente(d, n).update(estado="pendiente"))
    guardar_version(ctx, f"{cp}: ensayo")
    return texto(ev.cargar(ctx, cp)) + (f"\nSE CORTÓ: {limite}. Nada se perdió: repetí `tako lab ensayar {cp}`." if limite else f"\nSIGUE `tako lab consolidar {cp}`")


def consolidar(ctx: Ctx, cp: str) -> str:
    """El oráculo dictamina y pide las repeticiones; después se repite por código lo que se midió solo (oráculo del escenario, axe)."""
    from takolib import lab_sesion

    d = ev.cargar(ctx, cp)
    if not any(l["estado"] == "terminada" for l in d["lentes"]):
        raise TakoError(f"{cp} no tiene ninguna lente terminada: `tako lab ensayar {cp}`.")
    for h in d["hallazgos"]:
        if h["estado"] == "abierto" and h["nivel"] == "N3" and h.get("comprobacion") and not h["repeticiones"]:
            ev.repetir(ctx, cp, h["id"])
    if d["nivel"] >= "C2" or any(h["nivel"] == "N2" and h["estado"] == "abierto" for h in d["hallazgos"]):
        r = lab_sesion.abrir(ctx, cp, "campana", "oraculo")
        if not r["ok"]:
            raise TakoError(f"el oráculo se cortó: {r['motivo']}. Repetí `tako lab consolidar {cp}`.")

    def cerrar(d: dict) -> None:
        d["estado"] = "con bloqueantes" if any(ev.es_bloqueante(h) for h in d["hallazgos"]) else "sin bloqueantes"
        d["consolidada"] = ahora()

    d = ev.cambiar(ctx, cp, lambda d: cerrar(d))
    anotar_en_expediente(ctx, d["expediente"], d)
    guardar_version(ctx, f"{cp}: consolidación")
    blo = [h for h in d["hallazgos"] if ev.es_bloqueante(h)]
    sigue = f"SIGUE `tako correctiva --hallazgo {cp}/{blo[0]['id']}`" if blo else "SIGUE `tako lab pasaporte`"
    return texto(d) + f"\n{'BLOQUEANTES' if blo else 'SIN BLOQUEANTES'}\n{sigue}"


def regresion_de(ctx: Ctx, cp: str, id_: str) -> str:
    """Una sesión escribe la prueba y otra la acepta. Las dos con un oficio distinto y sin ver la conversación de la otra."""
    from takolib import lab_sesion

    motivo = ev.sigue(ctx, cp, id_)
    if motivo:
        raise TakoError(f"{id_} sigue en el proyecto de hoy ({motivo}): primero se corrige, después se fija.")
    r = lab_sesion.abrir(ctx, cp, "campana", "compilar", id_)
    prueba = f"RG-{cp[3:]}-{id_[2:]}"
    if not (mundo.raiz(ctx) / "regresion" / "propuestas" / f"{prueba}.json").is_file():
        raise TakoError(f"no salió una prueba para {id_}: {r['motivo'] or (ev.cargar(ctx, cp).get('cierres') or {}).get('compilar:campana') or 'sin motivo'}")
    r = lab_sesion.abrir(ctx, cp, "campana", "aceptar", prueba)
    guardar_version(ctx, f"{prueba}")
    if (mundo.raiz(ctx) / "regresion" / f"{prueba}.json").is_file():
        return f"{prueba} aceptada y sellada: {cargar_json(mundo.raiz(ctx) / 'regresion' / f'{prueba}.json')['titulo']}"
    raise TakoError(f"{prueba} no se aceptó: {r['motivo'] or (ev.cargar(ctx, cp).get('cierres') or {}).get('aceptar:campana') or 'sin motivo'}")


def texto(d: dict) -> str:
    l = [f"{d.get('id', 'sin campaña')} · {d['expediente']} · {d['nivel']} · {d['estado']} · {_tokens(d)} tokens"] + [f"  aviso: {a}" for a in d.get("avisos") or []]
    for x in d["lentes"]:
        l.append(f"  {x['lente']} [{x['mundo']}]: {x['estado']}" + (f" · {x['resultado']}" if x.get("resultado") else "") + (f" · {x['cuadrante']}" if x.get("cuadrante") else "")
                 + (f" · CONTAMINADA ({x['contaminada']})" if x.get("contaminada") else "") + (f" · {x['motivo']}" if x.get("motivo") and x["estado"] != "terminada" else ""))
    for h in d["hallazgos"]:
        if h["estado"] != "duplicado":
            rep = f" · se repite {sum(r['falla'] for r in h['repeticiones'])}/{len(h['repeticiones'])}" if h["repeticiones"] else ""
            clase = "BLOQUEANTE" if ev.es_bloqueante(h) else "pregunta de producto" if ev.es_pregunta(h) else h["estado"]
            l.append(f"  {h['id']} {h['nivel']} {h['tipo']} · {clase}{f' · viola ' + h['viola'] if h.get('viola') else ''}{rep} · {h['observado'][:160]}")
    return "\n".join(l)


def correctiva(ctx: Ctx, exp: dict, ref: str) -> tuple[str, dict]:
    """(criterio, hallazgo) para la T que corrige un N4. Cuenta vueltas por hallazgo, con el mismo tope que cualquier tarea (D1)."""
    m = re.fullmatch(r"(CP-\d{3})/(H-\d{2})", ref or "")
    if not m:
        raise TakoError("--hallazgo va como CP-001/H-02.")
    d = ev.cargar(ctx, m.group(1))
    h = ev.hallazgo(d, m.group(2))
    if d["expediente"] != exp["id"]:
        raise TakoError(f"{ref} es de {d['expediente']}.")
    if not ev.es_bloqueante(h):
        raise TakoError(f"{ref} no vuelve a construcción: es {h['nivel']}" + (", sin nada acordado que contradiga: es una pregunta de producto" if ev.es_pregunta(h) else f" ({h['estado']})") + ".")
    return f"{h['esperado']} (viola {h['viola']}; {ref}). Tiene que cumplirse: {json.dumps(h['comprobacion'], ensure_ascii=False)}", h


# --- pasaporte y escapes --------------------------------------------------------------------------

_PROHIBIDO = re.compile(r"(?i)satisfacci[oó]n|libre de (?:defectos|errores|bugs)|aprobad[oa] por (?:la )?ia|100 ?% (?:probado|cubierto)")
_OBLIGATORIO = ("## Pruebas permanentes", "## Escenarios", "## Personas", "## Mundos", "## Hallazgos", "## Defectos silenciosos", "## Recorridos", "## Preguntas de producto",
                "## Límites", "## Consumo", "Synthetic UAT", "Aceptación humana: PENDIENTE", "## Guía para probarlo")


def validar_pasaporte(t: str) -> None:
    falta = [x for x in _OBLIGATORIO if x not in t]
    if falta:
        raise TakoError(f"pasaporte incompleto: falta {', '.join(falta)}.")
    if m := _PROHIBIDO.search(t):
        raise TakoError(f"el pasaporte no puede decir «{m.group(0)}»: un ensayo sintético no lo prueba.")


def pasaporte(ctx: Ctx, exp: dict) -> Path:
    campanas = de_expediente(ctx, exp["id"])
    d = campanas[-1] if campanas else ev.planear(ctx, exp, str(_cfg(ctx).get("campana_minima") or "C0"))
    vivos = [h for h in d["hallazgos"] if h["estado"] != "duplicado"]
    por = {n: [h for h in vivos if h["nivel"] == n] for n in ("N5", "N4", "N3", "N2", "N1", "N0")}
    esc = {l["escenario"]["id"]: l["escenario"] for l in d["lentes"]}
    hechos = {l["escenario"]["id"] for l in d["lentes"] if l["estado"] == "terminada"}
    personas = {(l["persona"] or {}).get("id") or "sin declarar": (l["persona"] or {}).get("procedencia", {}).get("nivel", "supuesto") for l in d["lentes"] if l["estado"] == "terminada"}
    pruebas = [cargar_json(p) for p in sorted((mundo.raiz(ctx) / "regresion").glob("*.json"))]
    corridas = ev.regresion(ctx) if pruebas else []
    n4 = len(por["N4"]) + len(por["N5"])

    def lista(xs: list, vacio: str) -> str:
        return "\n".join(f"- {x}" for x in xs) or f"- {vacio}"

    anteriores = [c for c in campanas[:-1] if c.get("lentes")]
    cambios = [f"{r['lente']}: " + (", ".join(f"{k} {a}→{b}" for k, (a, b) in r["cambio"].items()) or "igual") + ("" if r["comparable"] else " (cambió el mundo, la persona o el escenario: no es comparable)")
               for r in (ev.comparar_recorridos(ctx, anteriores[-1]["id"], d["id"]) if anteriores and d.get("id") else [])]
    t = f"""# Pasaporte de calidad · {exp['id']}

{exp.get('titulo') or ''} · campaña {d.get('id') or 'no hubo'} ({d['nivel']}, {d['estado']}) · {ahora()[:10]}

**Synthetic UAT.** Lo ensayaron agentes, no personas. **Aceptación humana: PENDIENTE**

{lista(d.get('avisos') or [], 'sin avisos')}

## Pruebas permanentes
{lista([f"{r['id']} {'pasa' if r['pasa'] else 'FALLA: ' + r['motivo']} · {r['titulo']}" for r in corridas], 'ninguna')}

## Escenarios
Planificados {len(esc)}, ensayados {len(hechos)}. Lo no planificado no se probó.
{lista([f"{i} ({e['clase']}{', ' + e['fuente'] if e.get('fuente') else ''}): {e['objetivo']}" + ('' if i in hechos else ' · NO ENSAYADO') for i, e in esc.items()], 'ninguno')}

## Personas
{lista([f'{i}: {n}' for i, n in personas.items()], 'ninguna')}

## Mundos
{lista(sorted({f"{l['mundo']}@{mundo.cargar(ctx, l['mundo'])['revision']}" for l in d['lentes']}), 'ninguno')}

## Hallazgos
{lista([f"{n}: {len(hs)}" + (' · ' + ', '.join(h['id'] for h in hs) if hs else '') for n, hs in por.items()], '')}
Defectos comprobados y repetidos: {n4}. Corregidos {sum(h['estado'] == 'corregido' for h in vivos)}, abiertos {sum(ev.es_bloqueante(h) for h in vivos)}.

## Defectos silenciosos
{lista([f"{l['lente']}: la persona creyó que salió bien y el sistema quedó mal" for l in d['lentes'] if l.get('cuadrante') == 'defecto-silencioso'], 'ninguno visto')}

## Recorridos
{lista(cambios, 'no hay una campaña anterior para comparar')}

## Preguntas de producto
{lista([f"{h['id']}: {h['observado']}" for h in vivos if ev.es_pregunta(h) or (h['nivel'] in ('N1', 'N2') and h['estado'] == 'abierto')], 'ninguna')}

## Límites
- Un agente no se cansa, no se distrae y lee todo: lo que le cuesta a una persona puede no aparecer acá.
- Lentes sin ensayar: {', '.join(f"{l['lente']} ({l.get('motivo') or l['estado']})" for l in d['lentes'] if l['estado'] != 'terminada') or 'ninguna'}.
- Lentes contaminadas: {', '.join(l['lente'] for l in d['lentes'] if l.get('contaminada')) or 'ninguna'}.

## Consumo
{_tokens(d)} tokens en la campaña{f', {_tokens(d) // n4} por defecto comprobado' if n4 else ''}.

## Guía para probarlo
{lista([f"Probá: {e['objetivo']}" for e in esc.values()] + [f"Mirá {h['id']}: {h['observado'][:200]}" for h in vivos if h['estado'] == 'abierto'][:6], 'no hubo campaña: probá el objetivo del expediente')}

Si encontrás algo que no está acá: `tako lab escape --desc "…"`.
"""
    validar_pasaporte(t)
    destino = ctx.home / "artefactos" / exp["id"] / "pasaporte.md"
    guardar_texto(destino, t)
    return destino


PREGUNTAS = ("escenario", "acciones", "perfil", "ignorado", "herramienta", "humana", "automatizable")


def _calidad(ctx: Ctx) -> list[dict]:
    p = mundo.raiz(ctx) / "calidad.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.is_file() else []


def escape(ctx: Ctx, exp: dict, desc: str, anticipado: str | None, respuestas: dict[str, str]) -> str:
    """Un problema que encontró una persona. Si el Lab ya lo había visto, cuenta como anticipado."""
    if not desc.strip():
        raise TakoError("falta --desc: qué encontró la persona, en sus palabras.")
    if anticipado:
        m = re.fullmatch(r"(CP-\d{3})/(H-\d{2})", anticipado)
        if not m:
            raise TakoError("--anticipado va como CP-001/H-02.")
        ev.hallazgo(ev.cargar(ctx, m.group(1)), m.group(2))
    filas = _calidad(ctx)
    fila = {"id": f"ESC-{sum(f['clase'] == 'escape' for f in filas) + 1:04d}", "clase": "escape", "expediente": exp["id"], "cuando": ahora(), "descripcion": desc.strip()[:600],
            "anticipado": anticipado, **{p: respuestas.get(p) or "sin contestar" for p in PREGUNTAS}}
    path = mundo.raiz(ctx) / "calidad.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(fila, ensure_ascii=False) + "\n")
    faltan = [p for p in PREGUNTAS if not respuestas.get(p)]
    return f"{fila['id']} registrado" + (f". Sin contestar: {', '.join(faltan)}" if faltan else "") + f"\n{metricas(ctx)}"


def metricas(ctx: Ctx) -> str:
    esc = [f for f in _calidad(ctx) if f["clase"] == "escape"]
    if not esc:
        return "sin problemas reportados por personas: la tasa de anticipación no se puede calcular"
    ant, hum = sum(bool(f["anticipado"]) for f in esc), sum(str(f["humana"]).lower().startswith("s") for f in esc)
    return f"tasa de anticipación {ant}/{len(esc)} · dificultades propias de una persona {hum}/{len(esc)}"


# --- comandos -------------------------------------------------------------------------------------

def _exp(ctx: Ctx, args: Args) -> dict:
    from takolib.store import cargar_expediente, resolver_id

    return cargar_expediente(ctx, resolver_id(ctx, args.pop_id()))


def _cp(ctx: Ctx, args: Args) -> str:
    if args.items and re.fullmatch(r"CP-\d{3}", args.items[0]):
        return args.items.pop(0)
    return vigente(ctx, _exp(ctx, args)["id"])["id"]


def despachar(ctx: Ctx, args: Args):
    from takolib import runtimes

    sub = args.items.pop(0) if args.items else "estado"
    if sub == "mcp":
        from takolib import lab_mcp

        args.finish()
        raise SystemExit(lab_mcp.servir(ctx))
    if runtimes.rol_de_la_sesion() and sub not in ("estado", "regresion"):
        raise TakoError("la campaña la corre Control, no un oficio.")
    if sub == "init":
        args.finish()
        return init(ctx)
    if sub == "mundo":
        id_ = args.items.pop(0) if args.items else None
        args.finish()
        if not id_:
            return "\n".join(f"{m['id']}@{m['revision']} · {m['adaptador']} · consultas: {', '.join(m.get('consultas') or {}) or 'ninguna: sin oráculo del estado'}"
                             for m in (mundo.cargar(ctx, i) for i in mundo.listar(ctx))) or "no hay mundos declarados: `tako lab init`"
        with mundo.abrir(ctx, mundo.cargar(ctx, id_)) as c:
            return f"{c.nombre} levanta, responde y se baja.\n" + "\n".join(f"{k}: {v[:200]}" for k, v in c.estado().items())
    if sub == "plan":
        completa = args.pop_flag("--completa")
        exp = _exp(ctx, args)
        args.finish()
        init(ctx)
        previas = de_expediente(ctx, exp["id"])
        solo = {l for h in previas[-1]["hallazgos"] if h["nivel"] in ("N4", "N5") and h.get("viola") for l in h["lentes"]} if previas and not completa else None
        d = ev.planear(ctx, exp, str(_cfg(ctx).get("campana_minima") or "C0"), solo)
        if d.get("id"):
            criterios = "\n".join(f"{a['id']} {a['texto']}" for a in exp.get("aceptacion") or [])
            d = ev.cambiar(ctx, d["id"], lambda x: x.update(criterios=criterios))
        anotar_en_expediente(ctx, exp["id"], d)
        return texto(d), d
    if sub == "estado":
        todas = [cargar_json(p) for p in sorted((mundo.raiz(ctx) / "campanas").glob("CP-*/campana.json"))]
        if args.items and args.items[0].startswith("CP-"):
            cp = args.items.pop(0)
            args.finish()
            d = ev.cargar(ctx, cp)
            return texto(d), d
        args.finish()
        return "\n".join(f"{d['id']} · {d['expediente']} · {d['nivel']} · {d['estado']}" for d in todas) or "sin campañas", todas
    if sub == "ensayar":
        cp = _cp(ctx, args)
        solo, args.items = args.items, []
        return ensayar(ctx, cp, solo)
    if sub == "consolidar":
        cp = _cp(ctx, args)
        args.finish()
        return consolidar(ctx, cp)
    if sub in ("repetir", "fijar"):
        comp, viola = args.pop_val("--comprobacion"), args.pop_val("--viola")
        m = re.fullmatch(r"(CP-\d{3})/(H-\d{2})", args.items.pop(0) if args.items else "")
        args.finish()
        if not m:
            raise TakoError(f"uso: `tako lab {sub} CP-001/H-02`.")
        if sub == "fijar":
            return regresion_de(ctx, *m.groups())
        try:
            h = ev.repetir(ctx, m.group(1), m.group(2), json.loads(comp) if comp else None, viola)
        except ValueError as e:
            if isinstance(e, TakoError):
                raise
            raise TakoError("--comprobacion es un JSON.") from None
        return f"{h['id']}: {h['nivel']} · se repite {sum(r['falla'] for r in h['repeticiones'])}/{len(h['repeticiones'])}" + (f" · {h['nota']}" if h.get("nota") else ""), h
    if sub == "regresion":
        args.finish()
        filas = ev.regresion(ctx)
        malas = [f for f in filas if not f["pasa"]]
        salida = "\n".join(f"{f['id']} {'pasa' if f['pasa'] else 'FALLA · ' + f['motivo']} · {f['titulo']}" for f in filas) or "no hay regresiones selladas"
        if malas:
            raise TakoError(f"{len(malas)} de {len(filas)} regresiones fallan:\n{salida}")
        return salida, filas
    if sub == "recorridos":
        a, b = (args.items.pop(0) if args.items else "" for _ in range(2))
        args.finish()
        filas = ev.comparar_recorridos(ctx, a, b)
        return "\n".join(f"{f['lente']}{'' if f['comparable'] else ' (no comparable)'}: {f['cambio'] or 'igual'}" for f in filas) or "ninguna lente en común", filas
    if sub == "pasaporte":
        exp = _exp(ctx, args)
        args.finish()
        p = pasaporte(ctx, exp)
        return f"PASAPORTE {p.relative_to(ctx.project).as_posix()}"
    if sub == "escape":
        desc, ant = args.pop_val("--desc") or "", args.pop_val("--anticipado")
        respuestas = {p: args.pop_val(f"--{p}") or "" for p in PREGUNTAS}
        exp = _exp(ctx, args)
        args.finish()
        salida = escape(ctx, exp, desc, ant, respuestas)
        guardar_version(ctx, "escape")
        return salida
    if sub == "metricas":
        args.finish()
        return metricas(ctx)
    if sub == "limpiar":
        args.finish()
        return f"borradas {len(mundo.limpiar(ctx, todas=True))} corridas que habían quedado"
    raise TakoError("uso: `tako lab init|mundo|plan|ensayar|consolidar|estado|repetir|fijar|regresion|recorridos|pasaporte|escape|metricas|limpiar`.")
