"""Comparar dos modelos para un oficio con datos de este repo, y cambiar solo si alcanza la evidencia.

Qué se compara. La unidad es una tarea del Constructor: es el único oficio cuyo resultado lo mide otro (el Verificador). Éxito es que
entró en la primera medición. Los tokens de la tarea incluyen todos sus reintentos, y cuentan para el modelo con el que empezó.

Cuándo se cambia. Las dos condiciones, por clase de tarea:
- calidad: el límite inferior (95 %, una cola, Newcombe) de la diferencia de éxito está por encima de -margen;
- consumo: ahorra al menos `mejora` en tokens por éxito, y el límite inferior del ahorro (bootstrap) es mayor que cero.

Cuántas tareas hacen falta se fija al delegar, antes de ver un dato, con potencia 0,8 (DP-04). Se decide una sola vez, con las primeras
n de cada lado: mirar en cada tarea y frenar cuando conviene daría falsos positivos. Sin ese n hay abstención y sigue la política vigente.
Solo valen tareas sorteadas: si el modelo lo eligió alguien, la diferencia puede ser de la tarea y no del modelo.
"""

from __future__ import annotations

import hashlib
import math
import random
from statistics import NormalDist

from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.util import ahora, cargar_json, guardar_json

ARCHIVO = "routing.json"
ROL = "constructor"
CONFIANZA, POTENCIA, EXITO_BASE = 0.95, 0.80, 0.85  # EXITO_BASE: supuesto para dimensionar, conservador
MARGENES = (0.05, 0.10)
_Z = NormalDist().inv_cdf(CONFIANZA)


def tareas_necesarias(margen: float) -> int:
    z = _Z + NormalDist().inv_cdf(POTENCIA)
    return math.ceil(2 * z * z * EXITO_BASE * (1 - EXITO_BASE) / margen ** 2)


def estado(ctx: Ctx) -> dict:
    try:
        d = cargar_json(ctx.home / ARCHIVO) if (ctx.home / ARCHIVO).is_file() else {}
    except (OSError, ValueError):
        raise TakoError(f"{ARCHIVO} no se puede leer: restauralo de Git.") from None
    d = d if isinstance(d, dict) else {}
    return {"esquema": 1, "generacion": int(d.get("generacion") or 0), "activos": d.get("activos") or {}, "historial": d.get("historial") or []}


def clase_de(exp: dict) -> str:
    op = str(exp.get("operacion") or "")
    tipo = "arreglo" if op.startswith("fix") else "cambio" if op.startswith(("add", "change", "build")) else "otro"
    return f"{tipo}/{exp.get('tamano') or 'sin-tamano'}"


def muestras(ctx: Ctx) -> list[dict]:
    """Una por tarea medida: {clase, modelo, exito, tokens, sorteo, cuando}. `tokens` es None si falta medir algún intento."""
    from takolib import contabilidad, medicion, store

    salida = []
    for exp in store.listar_expedientes(ctx):
        for t in exp.get("tareas") or []:
            ejs = [e for e in t.get("ejecuciones") or [] if e.get("rol") == ROL]
            if not ejs or ejs[0].get("estado") not in ("exito", "fracaso"):
                continue  # un bloqueo o un corte no dice nada del modelo
            usos = [contabilidad.uso_de_ejecucion(ctx.home, medicion.ejecucion_de(exp["id"], e["id"])) for e in ejs]
            tokens = None if any(u is None for u in usos) else sum((u[k] or 0) for u in usos for k in ("in", "out", "cache_read", "cache_creation"))
            salida.append({"clase": clase_de(exp), "modelo": str(ejs[0].get("modelo") or ""), "exito": ejs[0]["estado"] == "exito",
                           "tokens": tokens, "sorteo": bool(ejs[0].get("sorteo")), "cuando": str(ejs[0].get("desde") or "")})
    return sorted(salida, key=lambda m: m["cuando"])


def _wilson(x: int, n: int) -> tuple[float, float]:
    p, z2 = x / n, _Z * _Z
    centro, ancho = (p + z2 / (2 * n)) / (1 + z2 / n), _Z / (1 + z2 / n) * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))
    return centro - ancho, centro + ancho


def _diferencia_minima(xa: int, na: int, xv: int, nv: int) -> float:
    """Límite inferior de (éxito alternativa - éxito vigente), Newcombe híbrido."""
    pa, pv = xa / na, xv / nv
    return pa - pv - math.sqrt((pa - _wilson(xa, na)[0]) ** 2 + (_wilson(xv, nv)[1] - pv) ** 2)


def _por_exito(filas: list[dict]) -> float:
    ok = sum(f["exito"] for f in filas)
    return sum(f["tokens"] for f in filas) / ok if ok else math.inf


def _ahorro_minimo(alt: list[dict], vig: list[dict], vueltas: int = 2000) -> float:
    azar, ahorros = random.Random(20261219), []  # semilla fija: los mismos datos dan siempre la misma decisión
    for _ in range(vueltas):
        a, v = _por_exito(azar.choices(alt, k=len(alt))), _por_exito(azar.choices(vig, k=len(vig)))
        ahorros.append(1 - a / v if math.isfinite(v) and math.isfinite(a) else -math.inf if math.isfinite(v) else 0.0)
    return sorted(ahorros)[int((1 - CONFIANZA) * vueltas)]


def comparar(filas: list[dict], vigente: str, alternativa: str, n: int, margen: float, mejora: float) -> dict:
    """{decision: cambiar|conservar|abstencion, motivo, …}. Usa solo las primeras `n` de cada lado."""
    medibles = [f for f in filas if f["tokens"] is not None]
    vig, alt = ([f for f in medibles if f["modelo"] == m][:n] for m in (vigente, alternativa))
    r = {"vigente": vigente, "alternativa": alternativa, "n": {"vigente": len(vig), "alternativa": len(alt), "necesarias": n},
         "margen": margen, "mejora": mejora}
    if min(len(vig), len(alt)) < n:
        return r | {"decision": "abstencion", "motivo": f"hay {len(alt)} tareas con {alternativa} y {len(vig)} con {vigente}; hacen falta {n} de cada una"}
    xa, xv = sum(f["exito"] for f in alt), sum(f["exito"] for f in vig)
    dif, ta, tv = _diferencia_minima(xa, n, xv, n), _por_exito(alt), _por_exito(vig)
    ahorro = 1 - ta / tv if math.isfinite(ta) and math.isfinite(tv) else 0.0
    r |= {"exito": {"vigente": xv / n, "alternativa": xa / n}, "diferencia_minima": round(dif, 4), "ahorro": round(ahorro, 4)}
    if dif <= -margen:
        return r | {"decision": "conservar", "motivo": f"no se descarta que {alternativa} entre {margen:.0%} menos de las veces"}
    if ahorro < mejora or _ahorro_minimo(alt, vig) <= 0:
        return r | {"decision": "conservar", "motivo": f"{alternativa} ahorra {ahorro:.0%}, sin llegar al {mejora:.0%} pedido con certeza"}
    return r | {"decision": "cambiar", "motivo": f"{alternativa} entra igual (dentro del {margen:.0%}) y ahorra {ahorro:.0%} de tokens por éxito"}


# --- política -------------------------------------------------------------------------------------

def delegacion(ctx: Ctx) -> dict | None:
    try:
        d = (cargar_json(ctx.home / "config.json").get("routing") or {}).get("delegacion")
    except (OSError, ValueError, AttributeError):
        return None
    return d if isinstance(d, dict) and d.get("alternativa") else None


def _sortea(exp: dict, tarea: str, explorar: float) -> bool:
    """Sorteo repetible: la misma tarea da siempre lo mismo, también después de un corte."""
    h = int.from_bytes(hashlib.sha256(f"{exp['id']}/{tarea}/{exp.get('creado') or ''}".encode("utf-8")).digest()[:8], "big")
    return h / 2 ** 64 < explorar


def elegir(ctx: Ctx, modo: str, exp: dict, tarea: dict, vigente: str) -> dict | None:
    """Modelo para esta tarea si la persona lo delegó. None: rige la política de siempre."""
    d = delegacion(ctx)
    if not d or exp.get("guardian_trigger") or int(tarea.get("vueltas") or 0) > 0:
        return None  # con dinero, datos personales o seguridad no se experimenta; un reintento tampoco
    clase, est = clase_de(exp), estado(ctx)
    activo = est["activos"].get(clase) or {}
    actual, otra = (activo["modelo"], vigente) if activo and activo.get("de") == vigente else (vigente, d["alternativa"])
    if actual == otra:
        return None
    if activo and modo == "delegated":
        return {"modelo": actual, "motivo": f"promovido para {clase}", "clase": clase}
    desde = str(activo.get("desde") or d["desde"])
    filas = [m for m in muestras(ctx) if m["sorteo"] and m["clase"] == clase and m["cuando"] >= desde]
    r = comparar(filas, actual, otra, int(d["tareas"]), float(d["margen"]), float(d["mejora"]))
    cerrada = any(h.get("clase") == clase and h.get("desde") == desde and h.get("decision") == "conservar" for h in est["historial"])
    if r["decision"] != "abstencion" and not cerrada:
        est["generacion"] += 1
        est["historial"].append({**r, "clase": clase, "desde": desde, "cuando": ahora(), "generacion": est["generacion"]})
        if r["decision"] == "cambiar":
            actual = otra
            est["activos"][clase] = {"modelo": otra, "de": vigente, "desde": ahora()} if otra != vigente else {}
            if not est["activos"][clase]:
                del est["activos"][clase]
        guardar_json(ctx.home / ARCHIVO, est)
        return {"modelo": actual, "motivo": r["motivo"], "clase": clase}
    if cerrada:
        return {"modelo": actual, "motivo": "comparación terminada: se conservó", "clase": clase} if activo else None
    return {"modelo": otra if _sortea(exp, str(tarea.get("id")), float(d["explorar"])) else actual, "motivo": "sorteo", "sorteo": True, "clase": clase}


def recomendar(ctx: Ctx, vigente: str) -> tuple[str, list[dict]]:
    """Lo que dicen los datos, sin cambiar nada. Lo que no salió de un sorteo se informa, pero no alcanza para recomendar."""
    d = delegacion(ctx) or {"margen": MARGENES[0], "mejora": 0.2}
    n = int(d.get("tareas") or tareas_necesarias(d["margen"]))
    todas, filas, lineas = muestras(ctx), [], []
    for clase in sorted({m["clase"] for m in todas}):
        de_clase = [m for m in todas if m["clase"] == clase]
        for otra in sorted({m["modelo"] for m in de_clase} - {vigente, ""}):
            r = comparar([m for m in de_clase if m["sorteo"]], vigente, otra, n, d["margen"], d["mejora"]) | {"clase": clase}
            filas.append(r)
            verbo = {"cambiar": "RECOMENDADO", "conservar": "CONSERVAR", "abstencion": "ABSTENCIÓN"}[r["decision"]]
            lineas.append(f"{clase} · {vigente} → {otra}: {verbo} · {r['motivo']}")
            sueltas = [m for m in de_clase if m["modelo"] == otra and not m["sorteo"]]
            if sueltas:
                lineas.append(f"  además, {len(sueltas)} sin sorteo ({sum(m['exito'] for m in sueltas)} entraron de primera): no cuentan como prueba")
    if not filas:
        lineas.append(f"ABSTENCIÓN: ninguna tarea medida con otro modelo que {vigente}. Sigue la política vigente.")
    return "\n".join(lineas), filas


def delegar(ctx: Ctx, alternativa: str, modo: str, explorar: float, margen: float, mejora: float, quien: dict) -> str:
    if modo not in ("delegated", "adaptive"):
        raise TakoError("--modo va: delegated o adaptive.")
    if margen not in MARGENES:
        raise TakoError(f"--margen va: {' o '.join(str(m) for m in MARGENES)}.")
    if not 0 < explorar <= 0.5 or not 0.1 <= mejora <= 0.9:
        raise TakoError("--explorar va de 0.01 a 0.5 y --mejora de 0.1 a 0.9.")
    path = ctx.home / "config.json"
    data = cargar_json(path) if path.is_file() else {}
    n = tareas_necesarias(margen)
    data["routing"] = {"modo": modo, "delegacion": {
        "rol": ROL, "alternativa": alternativa, "explorar": explorar, "margen": margen, "mejora": mejora, "tareas": n,
        "confianza": CONFIANZA, "potencia": POTENCIA, "desde": ahora(), "persona": quien.get("sujeto"), "fuente": quien.get("fuente")}}
    guardar_json(path, data)
    return (f"{modo}: {explorar:.0%} de las tareas sin riesgo del Constructor, por sorteo, van a {alternativa}. Se cambia con {n} tareas medidas "
            f"de cada modelo por clase; hasta entonces sigue la política vigente. Con pocas tareas por mes puede no llegar nunca.")


def volver(ctx: Ctx, modo: str) -> str:
    """A manual o advisory: se termina la delegación y los oficios usan otra vez los modelos asignados."""
    path = ctx.home / "config.json"
    data = cargar_json(path) if path.is_file() else {}
    data["routing"] = {"modo": modo}
    guardar_json(path, data)
    est = estado(ctx)
    if est["activos"]:
        est["generacion"] += 1
        est["historial"].append({"decision": "volver", "motivo": f"la persona pasó a {modo}", "retirados": est["activos"], "cuando": ahora(),
                                 "generacion": est["generacion"]})
        est["activos"] = {}
        guardar_json(ctx.home / ARCHIVO, est)
    return f"routing: {modo}. Los oficios usan los modelos asignados."
