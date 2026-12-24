"""R-LOCK / R-UNLOCK con lease y fencing (0.4, STATE-02/06, ADV-03).

Niega write/write y write/read. read/read pasa. Cada lock es un lease:
  {path, id, tarea, modo, dueño: {sesion, nacimiento}, adquirido, expira, ttl, fencing}
`fencing` sale del contador global 'fencing' de state.db: sube con cada adquisición y no retrocede aunque se
borre la fila. Un lease vencido lo puede tomar otro (el viejo token queda sin efecto: ya no está vigente en el
tablero) y `pre_write` solo deja escribir con un lease vigente de la T que corre. Un lock sin `fencing` es de
0.3.2 (sin dueño ni TTL): se trata como vigente hasta que se vuelva a lockear.

LIMITE: el destino de un lock es un archivo del repo que escribe la herramienta Write de Claude Code, que no
verifica tokens. El fencing se comprueba en `pre_write` (hook) y en la transacción de state.db, nada más.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from takolib import estado
from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.store import (
    cargar_expediente,
    cargar_sesion,
    cargar_tablero,
    guardar_documento_expediente,
    guardar_expediente,
    guardar_tablero,
)
from takolib.util import cargar_json, clave, cubre, normalizar, se_pisan

TTL_DEFAULT = 1800  # 30 min; config.json: {"locks": {"ttl_segundos": N}}
ENV_SESION = "CLAUDE_CODE_SESSION_ID"
TOPE_EVENTOS = 50


# --- reloj y TTL ---------------------------------------------------------------------------------------------------


def _ahora() -> datetime:
    """Reloj del módulo; los tests lo reemplazan para vencer un lease sin dormir."""
    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def _parse(texto: object) -> datetime | None:
    try:
        return datetime.fromisoformat(str(texto).replace("Z", "+00:00"))
    except ValueError:
        return None


def ttl_default(ctx: Ctx) -> int:
    try:
        valor = int(cargar_json(ctx.home / "config.json")["locks"]["ttl_segundos"])
        return valor if valor > 0 else TTL_DEFAULT
    except Exception:
        return TTL_DEFAULT


def es_lease(lk: dict) -> bool:
    return lk.get("fencing") is not None


def vencido(lk: dict, ahora: datetime | None = None) -> bool:
    """Un lock sin `expira` (0.3.2) no vence."""
    limite = _parse(lk.get("expira")) if lk.get("expira") else None
    return limite is not None and limite <= (ahora or _ahora())


def sesion_actual(ctx: Ctx) -> str | None:
    """Identidad de quien corre el CLI: CLAUDE_CODE_SESSION_ID (POC-017); si no, el dueño fijado en sesion.json."""
    explicita = os.environ.get(ENV_SESION)
    if explicita:
        return explicita
    return cargar_sesion(ctx).get("dueño") or None


def sesion_explicita() -> str | None:
    return os.environ.get(ENV_SESION) or None


def _dueno_sesion(lk: dict) -> str | None:
    d = lk.get("dueño")
    return (d.get("sesion") if isinstance(d, dict) else None) or None


def _mismo_dueno(lk: dict, yo: str | None) -> bool:
    """Propio si alguno de los dos no tiene identidad: sin identidad no se distingue una sesión de otra."""
    otro = _dueno_sesion(lk)
    return yo is None or otro is None or otro == yo


def _nacimientos(exp: dict) -> list[dict]:
    salida = [exp["nacimiento"]] if isinstance(exp.get("nacimiento"), dict) else []
    salida += [n for n in exp.get("paralelos") or [] if isinstance(n, dict)]
    return salida


def constructores_vivos(exp: dict) -> list[dict]:
    return [n for n in _nacimientos(exp) if n.get("rol") == "constructor" and n.get("estado") == "vivo" and not n.get("quorum")]


def _tarea(exp: dict, tarea_id: str) -> dict:
    for tarea in exp.get("tareas") or []:
        if tarea.get("id") == tarea_id:
            return tarea
    raise TakoError(
        f"no existe {tarea_id}: `tako add tarea --ola N --pieza … --criterio …`."
    )


def _choque(nuevo: str, viejo: str) -> str | None:
    if nuevo == "read" and viejo == "read":
        return None
    if nuevo == "write" and viejo == "write":
        return "write/write"
    return "write/read"


def _mismo(a: dict, b: dict) -> bool:
    return (
        a.get("id") == b.get("id")
        and a.get("tarea") == b.get("tarea")
        and a.get("modo") == b.get("modo")
        and a.get("path") == b.get("path")
    )


def _lease(ctx: Ctx, exp: dict, tarea_id: str, path: str, modo: str, ttl: int, sesion: str | None) -> dict:
    tx = ctx.tx  # tomar corre dentro de su transacción
    token = tx.contador("fencing") + 1
    tx.subir_contador("fencing", token)
    vivo = next((n for n in constructores_vivos(exp) if n.get("tarea") == tarea_id), None)
    ahora = _ahora()
    return {
        "path": path,
        "id": exp["id"],
        "tarea": tarea_id,
        "modo": modo,
        "dueño": {"sesion": sesion, "nacimiento": vivo.get("id") if vivo else None},
        "adquirido": _iso(ahora),
        "expira": _iso(ahora + timedelta(seconds=ttl)),
        "ttl": ttl,
        "fencing": token,
    }


def _quitar_de_su_exp(ctx: Ctx, exp: dict, lk: dict) -> None:
    if lk.get("id") == exp["id"]:
        exp["locks"] = [x for x in exp.get("locks") or [] if not _mismo({**x, "id": exp["id"]}, lk)]
        return
    try:
        otro = cargar_expediente(ctx, str(lk.get("id")))
    except TakoError:
        return
    otro["locks"] = [x for x in otro.get("locks") or [] if not _mismo({**x, "id": otro["id"]}, lk)]
    guardar_documento_expediente(ctx, otro)


def _declarar(ctx: Ctx, exp: dict, tarea_id: str, writes: list[str], reads: list[str]) -> None:
    """Lo que se lockea queda declarado en la T: es lo que el hook le deja escribir al Constructor."""
    for tarea in exp.get("tareas") or []:
        if tarea.get("id") == tarea_id:
            for p in writes:
                n = normalizar(ctx.project, p)
                if n not in tarea.setdefault("files_write", []):
                    tarea["files_write"].append(n)
            for p in reads:
                n = normalizar(ctx.project, p)
                if n not in tarea.setdefault("files_read", []):
                    tarea["files_read"].append(n)


def tomar(
    ctx: Ctx,
    exp: dict,
    tarea_id: str,
    writes: list[str] | None,
    reads: list[str] | None,
    ttl: int | None = None,
) -> None:
    """Toma los leases de la T. Corre dentro de la transacción del comando (BEGIN IMMEDIATE): dos `tako lock`
    sobre el mismo path se serializan y el segundo ve el lease del primero."""
    from takolib.estados import exigir_abierto

    exigir_abierto(exp)
    tarea = _tarea(exp, tarea_id)
    explicito = writes is not None or reads is not None
    if writes is None and reads is None:
        writes = list(tarea.get("files_write") or [])
        reads = list(tarea.get("files_read") or [])
    writes_n = [normalizar(ctx.project, p) for p in (writes or [])]
    reads_n = [normalizar(ctx.project, p) for p in (reads or [])]
    if not writes_n and not reads_n:
        raise TakoError(
            f"{tarea_id} no tiene paths: pasá --write/--read o completalos en la T."
        )
    if ttl is not None and ttl <= 0:
        raise TakoError("--ttl es un entero de segundos > 0.")

    with estado.transaccion(ctx, "lock") as tx:
        pedidos: list[tuple[str, str]] = [(p, "write") for p in writes_n]
        pedidos += [(p, "read") for p in reads_n]
        tab = cargar_tablero(ctx)
        ahora = _ahora()
        yo = sesion_actual(ctx)
        vencidos: list[dict] = []

        for path, modo in pedidos:
            for lk in tab.get("locks_globales") or []:
                if not se_pisan(ctx.project, lk.get("path") or "", path):
                    continue
                mismo_exp = lk.get("id") == exp["id"]
                misma_tarea = lk.get("tarea") == tarea_id
                if mismo_exp and misma_tarea and lk.get("modo") == modo:
                    if es_lease(lk) and not vencido(lk, ahora) and not _mismo_dueno(lk, yo):
                        raise TakoError(
                            f"write/write en {path}: {tarea_id} tiene lease vigente de la sesión "
                            f"{_dueno_sesion(lk)} (vence {lk.get('expira')}). "
                            "Otra sesión no lo toma: esperá el vencimiento o `tako unlock --forzar --motivo …`."
                        )
                    continue
                if mismo_exp and modo == "read" and lk.get("tarea") in (tarea.get("depende") or []):
                    previa = next((t for t in exp.get("tareas") or [] if t.get("id") == lk.get("tarea")), {})
                    if previa.get("estado") in ("lista", "entra"):
                        continue  # L10: la T de la que dependo ya escribió; le cede el read
                if _choque(modo, str(lk.get("modo"))) is None:
                    continue
                if vencido(lk, ahora):
                    if not (mismo_exp and misma_tarea) and not any(_mismo(lk, v) for v in vencidos):
                        vencidos.append(lk)  # lease vencido: se puede tomar; el token viejo queda sin efecto
                    continue
                tipo = _choque(modo, str(lk.get("modo")))
                dueno = lk.get("id")
                raise TakoError(
                    f"{tipo} en {path}: lo tiene {dueno} ({lk.get('tarea')}, {lk.get('modo')}"
                    + (f", lease #{lk.get('fencing')} vence {lk.get('expira')}" if es_lease(lk) else "")
                    + "). No es paralelo (R-PARALELO): esperá `tako unlock` o recortá la T."
                )

        if vencidos:
            tx.comando = "lock_recuperado"  # el evento de la cadena dice que se tomó un lease vencido
            for lk in vencidos:
                tab["locks_globales"] = [x for x in tab["locks_globales"] if not _mismo(x, lk)]
                _quitar_de_su_exp(ctx, exp, lk)
            exp.setdefault("eventos_lock", []).append({
                "ts": _iso(ahora), "tipo": "lock_recuperado", "tarea": tarea_id, "sesion": yo,
                "vencidos": [
                    {"path": v.get("path"), "id": v.get("id"), "tarea": v.get("tarea"), "fencing": v.get("fencing"),
                     "dueño": v.get("dueño")}
                    for v in vencidos
                ],
            })
            exp["eventos_lock"] = exp["eventos_lock"][-TOPE_EVENTOS:]

        ttl_s = ttl or ttl_default(ctx)
        for path, modo in pedidos:
            cpath = clave(ctx.project, path)
            existente = next(
                (
                    lk for lk in exp.get("locks") or []
                    if lk.get("tarea") == tarea_id and lk.get("modo") == modo
                    and clave(ctx.project, lk.get("path") or "") == cpath
                ),
                None,
            )
            if existente is not None and es_lease(existente) and not vencido(existente, ahora):
                if ttl is not None:  # re-lockear con --ttl renueva; sin --ttl no toca nada
                    nueva_exp = _iso(ahora + timedelta(seconds=ttl_s))
                    existente["expira"], existente["ttl"] = nueva_exp, ttl_s
                    for g in tab["locks_globales"]:
                        if _mismo(g, existente):
                            g["expira"], g["ttl"] = nueva_exp, ttl_s
                continue
            nuevo = _lease(ctx, exp, tarea_id, path, modo, ttl_s, yo)
            if existente is not None:  # vencido o de 0.3.2: se reemplaza con un token nuevo
                viejo = dict(existente)
                exp["locks"] = [x for x in exp["locks"] if x is not existente]
                tab["locks_globales"] = [x for x in tab["locks_globales"] if not _mismo({**x}, {**viejo, "id": exp["id"]})]
            exp.setdefault("locks", []).append(dict(nuevo))
            tab["locks_globales"].append(dict(nuevo))
        if explicito:
            _declarar(ctx, exp, tarea_id, writes_n, reads_n)
        guardar_expediente(ctx, exp, tab=tab)


def soltar(ctx: Ctx, exp: dict, tarea_id: str | None) -> None:
    """Suelta sin preguntar (cierre, abandono, hecha). También en hecha/abandonada: un lock colgado traba al resto.
    `tako unlock` pasa por `liberar`, que sí mira el dueño."""
    if tarea_id is None:
        exp["locks"] = []
    else:
        _tarea(exp, tarea_id)
        exp["locks"] = [
            lk for lk in (exp.get("locks") or []) if lk.get("tarea") != tarea_id
        ]
    tab = cargar_tablero(ctx)

    def mantener(lk: dict) -> bool:
        if lk.get("id") != exp["id"]:
            return True
        if tarea_id is None:
            return False
        return lk.get("tarea") != tarea_id

    tab["locks_globales"] = [lk for lk in tab.get("locks_globales") or [] if mantener(lk)]
    guardar_expediente(ctx, exp, tab=tab)


def liberar(ctx: Ctx, exp: dict, tarea_id: str | None, forzar: bool = False, motivo: str | None = None) -> list[dict]:
    """`tako unlock`. Sin --forzar suelta solo leases propios o vencidos; con --forzar --motivo, cualquiera, y deja
    evento (comando `unlock_forzado` en la cadena + `eventos_lock` en el expediente). Devuelve lo soltado."""
    if tarea_id is not None:
        _tarea(exp, tarea_id)
    motivo = " ".join(str(motivo or "").split())
    if forzar and not motivo:
        raise TakoError('--forzar pide --motivo "…": por qué se suelta un lease que no es tuyo.')
    if motivo and not forzar:
        raise TakoError("--motivo solo va con --forzar.")
    with estado.transaccion(ctx, "unlock") as tx:
        ahora = _ahora()
        yo = sesion_actual(ctx)
        candidatos = [lk for lk in exp.get("locks") or [] if tarea_id is None or lk.get("tarea") == tarea_id]
        ajenos = [
            lk for lk in candidatos
            if es_lease(lk) and not vencido(lk, ahora) and not _mismo_dueno(lk, yo)
        ]
        if ajenos and not forzar:
            detalle = ", ".join(
                f"{lk.get('tarea')} {lk.get('path')} (sesión {_dueno_sesion(lk)}, vence {lk.get('expira')})"
                for lk in ajenos
            )
            raise TakoError(
                f"lease vigente de otra sesión: {detalle}. Esperá el vencimiento o "
                '`tako unlock --forzar --motivo "…"`.'
            )
        recuperados = [lk for lk in candidatos if es_lease(lk) and vencido(lk, ahora)]
        if forzar:
            tx.comando = "unlock_forzado"
        elif recuperados:
            tx.comando = "unlock_recuperado"
        if forzar or recuperados:
            exp.setdefault("eventos_lock", []).append({
                "ts": _iso(ahora),
                "tipo": "unlock_forzado" if forzar else "unlock_recuperado",
                "motivo": motivo or "lease vencido",
                "sesion": yo,
                "tarea": tarea_id,
                "leases": [
                    {"path": lk.get("path"), "tarea": lk.get("tarea"), "modo": lk.get("modo"),
                     "fencing": lk.get("fencing"), "dueño": lk.get("dueño"), "expira": lk.get("expira")}
                    for lk in candidatos
                ],
            })
            exp["eventos_lock"] = exp["eventos_lock"][-TOPE_EVENTOS:]
        soltar(ctx, exp, tarea_id)
        return candidatos


def vincular(ctx: Ctx, exp: dict, tarea_id: str, nacimiento_id: str) -> bool:
    """`tako nacer` del Constructor: los leases de su T pasan a ser de ese nacimiento. True si cambió algo.
    El llamador guarda `exp`; acá se actualiza también el tablero."""
    cambio = False
    tab = cargar_tablero(ctx)
    for lista in (exp.get("locks") or [], tab.get("locks_globales") or []):
        for lk in lista:
            if lk.get("id") in (None, exp["id"]) and lk.get("tarea") == tarea_id and es_lease(lk):
                d = lk.setdefault("dueño", {})
                if isinstance(d, dict) and d.get("nacimiento") != nacimiento_id:
                    d["nacimiento"] = nacimiento_id
                    cambio = True
    if cambio:
        guardar_tablero(ctx, tab)
    return cambio


def renovar(ctx: Ctx, sesion: str | None = None) -> int:
    """Heartbeat: extiende los leases vigentes del nacimiento vivo de esta sesión. Cuenta los renovados.

    Solo renueva lo que no venció (un vencido se retoma con `tako lock`) y solo cuando queda menos de la mitad
    del TTL, para no escribir en cada herramienta."""
    from takolib.store import activo_abierto

    exp = activo_abierto(ctx)
    if exp is None:
        return 0
    vivas = {n.get("tarea"): n.get("id") for n in constructores_vivos(exp) if n.get("tarea")}
    if not vivas:
        return 0
    ahora = _ahora()

    def toca(lk: dict) -> bool:
        if not es_lease(lk) or vencido(lk, ahora) or lk.get("tarea") not in vivas:
            return False
        if sesion is not None and _dueno_sesion(lk) not in (None, sesion):
            return False
        limite = _parse(lk.get("expira"))
        ttl = int(lk.get("ttl") or TTL_DEFAULT)
        sin_nac = not (lk.get("dueño") or {}).get("nacimiento")
        return sin_nac or (limite is not None and (limite - ahora).total_seconds() < ttl / 2)

    if not any(toca(lk) for lk in exp.get("locks") or []):
        return 0
    n = 0
    with estado.transaccion(ctx, "heartbeat"):
        fresco = cargar_expediente(ctx, exp["id"])
        tab = cargar_tablero(ctx)
        vivas = {x.get("tarea"): x.get("id") for x in constructores_vivos(fresco) if x.get("tarea")}
        for lista in (fresco.get("locks") or [], tab.get("locks_globales") or []):
            for lk in lista:
                if lk.get("id") not in (None, fresco["id"]) or not toca(lk):
                    continue
                ttl = int(lk.get("ttl") or TTL_DEFAULT)
                lk["expira"] = _iso(ahora + timedelta(seconds=ttl))
                lk.setdefault("dueño", {})["nacimiento"] = vivas.get(lk.get("tarea"))
                if lista is fresco.get("locks"):
                    n += 1
        if n:
            guardar_documento_expediente(ctx, fresco)
            guardar_tablero(ctx, tab)
    return n


def trabajo_vivo(ctx: Ctx, sesion: str) -> bool:
    """La sesión tiene un nacimiento vivo o un lease vigente en el expediente activo: no se le pisa el activo."""
    from takolib.store import activo_abierto

    exp = activo_abierto(ctx)
    if exp is None:
        return False
    if any(n.get("estado") == "vivo" and n.get("sesion") == sesion for n in _nacimientos(exp)):
        return True
    ahora = _ahora()
    return any(
        es_lease(lk) and not vencido(lk, ahora) and _dueno_sesion(lk) == sesion for lk in exp.get("locks") or []
    )


def verificar_escritura(ctx: Ctx, exp: dict, path: str) -> bool | str | None:
    """`pre_write` del Constructor: True si puede escribir `path`; un str con el motivo si hay leases que lo cubren
    pero ninguno sirve (el hook sale con 2); None si ningún lease del expediente lo cubre.

    Exige un lease write vigente de la T que corre (nacimiento vivo del Constructor), con el fencing vigente en
    el tablero y del nacimiento que corre. El lock de otra T del mismo expediente no sirve."""
    vivos = constructores_vivos(exp)
    vivas = {n.get("tarea"): n.get("id") for n in vivos if n.get("tarea")}
    propios = [
        lk for lk in exp.get("locks") or []
        if lk.get("modo") == "write" and cubre(ctx.project, lk.get("path") or "", path)
    ]
    tab_locks = cargar_tablero(ctx).get("locks_globales") or []
    ahora = _ahora()
    motivo: str | None = None
    for lk in propios:
        if lk.get("tarea") not in vivas:
            continue
        if not es_lease(lk):
            return True  # lock de 0.3.2: sin dueño ni token
        if vencido(lk, ahora):
            motivo = (
                f"el lease de {lk.get('tarea')} sobre {lk.get('path')} venció ({lk.get('expira')}): "
                f"devolvé BLOQUEO; Control lo retoma con `tako lock {lk.get('tarea')}`."
            )
            continue
        vigente = any(
            _mismo(g, {**lk, "id": exp["id"]}) and g.get("fencing") == lk.get("fencing") for g in tab_locks
        )
        if not vigente:
            motivo = (
                f"el lease #{lk.get('fencing')} de {lk.get('tarea')} sobre {lk.get('path')} ya no es el vigente "
                "(lo tomó otro): devolvé BLOQUEO."
            )
            continue
        nac = (lk.get("dueño") or {}).get("nacimiento")
        if nac and nac != vivas[lk.get("tarea")]:
            motivo = (
                f"el lease de {lk.get('tarea')} es del nacimiento {nac} y corre {vivas[lk.get('tarea')]}: "
                f"Control lo reasigna con `tako lock {lk.get('tarea')}`."
            )
            continue
        return True
    if motivo:
        return motivo
    if propios:
        dueños = ", ".join(sorted({str(lk.get("tarea")) for lk in propios}))
        corre = ", ".join(sorted(str(t) for t in vivas)) or "ninguna"
        return (
            f"{path} está lockeado por {dueños} y la T que corre es {corre}: cada T escribe solo lo suyo. "
            "Si hace falta, devolvé BLOQUEO nombrando el archivo."
        )
    return None


def writes_sin_lock(ctx: Ctx, exp: dict, tarea_id: str) -> list[str]:
    tarea = _tarea(exp, tarea_id)
    faltan: list[str] = []
    for path in tarea.get("files_write") or []:
        cpath = clave(ctx.project, path)
        ok = False
        for lk in exp.get("locks") or []:
            if (
                lk.get("tarea") == tarea_id
                and lk.get("modo") == "write"
                and (clave(ctx.project, lk.get("path") or "") == cpath or cubre(ctx.project, lk.get("path") or "", path))
                and not vencido(lk)  # N9-54: el lock de la carpeta cubre sus archivos, como en los hooks
            ):
                ok = True
                break
        if not ok:
            faltan.append(normalizar(ctx.project, path))
    return faltan
