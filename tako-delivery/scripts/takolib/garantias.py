"""Garantías 0.4 (L1-a): precondiciones puras por destino, dependencias, ciclos y autonomía.

Nada acá escribe disco. `estados.transicionar` llama a `precondiciones` antes de cada
cambio de estado; `siguiente` puede mostrar los mismos motivos. `ctx_info` es opcional:
`{"project": Path}` deja leer el empaque para buscar NO ENTRA / BLOQUEO.

Reglas (destino <- origen):
- pendiente_despliegue: toda T no abandonada en `entra` con veredicto ENTRA registrado;
  al menos un artefacto `verificacion*`; Guardián cerrado con NO BLOQUEA si la máscara lo
  pone en `si`, o en `trigger` con guardian_trigger activo; empaque del Liberador sin
  NO ENTRA/BLOQUEO si la máscara lo pone en `si`; cada AC con una evidencia (E-nnnn) vigente, exit 0,
  citada por un ENTRA (L4).
- verificando: al menos una T; ninguna T `pendiente` en una ola ya iniciada (con alguna T
  `lista` o `entra`) que nunca haya nacido (`nacio` lo marca `nacimiento.nacer`).
- en_curso desde planeada: con Planificador en `si`, hay T y todas con criterio; la T
  `pendiente` de la ola ejecutable (la menor ola con pendientes) declara files_write.
"""

from __future__ import annotations

import re
from pathlib import Path

from takolib import evidencia

def _tareas(exp: dict) -> list[dict]:
    return [t for t in exp.get("tareas") or [] if t.get("estado") != "abandonada"]


def _ids(ts: list[dict], tope: int = 4) -> str:
    ids = [str(t.get("id")) for t in ts]
    return ", ".join(ids[:tope]) + (f" y {len(ids) - tope} más" if len(ids) > tope else "")


def _ids_txt(ids: list[str], tope: int = 4) -> str:
    return ", ".join(ids[:tope]) + (f" y {len(ids) - tope} más" if len(ids) > tope else "")


def _mascara(exp: dict, rol: str) -> str:
    return (exp.get("mascara") or {}).get(rol, "no")


def _rol_exigido(exp: dict, rol: str) -> bool:
    valor = _mascara(exp, rol)
    return valor == "si" or (valor == "trigger" and bool(exp.get("guardian_trigger")))


def _empaque_malo(exp: dict, ctx_info: dict | None) -> bool:
    ruta = (exp.get("artefactos") or {}).get("empaque")
    project = (ctx_info or {}).get("project")
    if not ruta or project is None:
        return False
    try:
        texto = (Path(project) / ruta).read_text(encoding="utf-8")
    except OSError:
        return False
    if re.search(r"(?m)^\W*(NO ENTRA|BLOQUEO)\W*$", texto):
        return True
    # N9-44 (corrida 21): el Liberador sugirió «bloqueada» y G2 se pidió y se aprobó igual.
    m = re.search(r"(?im)^\W*ESTADO SUGERIDO\W*[:\-]?\s*(\S[^\n]*)?$\n?\s*([^\n]*)", texto)
    if m:
        valor = (m.group(1) or m.group(2) or "").strip().strip("*`").casefold()
        if valor.startswith(("bloquead", "abandonad")):
            return True
    return False


def _a_pendiente_despliegue(exp: dict, ctx_info: dict | None) -> list[str]:
    motivos: list[str] = []
    tareas = _tareas(exp)
    if not tareas:
        motivos.append("no hay T: `tako add tarea …`, construí y medí antes del cierre")
    fuera = [t for t in tareas if t.get("estado") != "entra"]
    if fuera:
        motivos.append(
            f"{_ids(fuera)} no está en `entra`: nacé al Verificador con `tako nacer --rol verificador --tarea {fuera[0].get('id')}`"
        )
    sin_veredicto = [t for t in tareas if t.get("estado") == "entra" and t.get("veredicto") != "ENTRA"]
    if sin_veredicto:
        motivos.append(
            f"{_ids(sin_veredicto)} está en `entra` sin veredicto ENTRA de un Verificador: "
            f"`tako nacer --rol verificador --tarea {sin_veredicto[0].get('id')}` y `tako cerrar --artefacto verificacion-… --archivo …`"
        )
    artefactos = exp.get("artefactos") or {}
    if not any(str(k).startswith("verificacion") for k in artefactos):
        motivos.append("falta el informe del Verificador: `tako cerrar --artefacto verificacion-olaN --archivo PATH`")
    sin_evidencia = evidencia.faltantes_para_despliegue(exp, (ctx_info or {}).get("project"))
    if sin_evidencia:
        motivos.append(
            f"{_ids_txt(sin_evidencia)} sin evidencia vigente con exit 0 citada por un ENTRA: "
            f"`tako evidencia registrar --ac {sin_evidencia[0]} -- <comando>` y volvé a cerrar el Verificador citando la E-nnnn"
        )
    if _rol_exigido(exp, "guardian"):
        if not exp.get("guardian_corrio"):
            motivos.append("el Guardián no corrió y la máscara lo exige: `tako nacer --rol guardian`")
        elif exp.get("guardian_veredicto") != "NO BLOQUEA":
            motivos.append(
                f"el Guardián dijo {exp.get('guardian_veredicto') or 'sin veredicto'}: hace falta NO BLOQUEA "
                "(mitigá con `tako add tarea …` y volvé a nacerlo)"
            )
    bloqueantes = (exp.get("lab") or {}).get("bloqueantes") or []
    if bloqueantes:
        motivos.append(f"el ensayo encontró defectos que se repiten ({_ids_txt(bloqueantes)}): `tako correctiva --hallazgo {bloqueantes[0]} --files …`")
    if _mascara(exp, "liberador") == "si":
        if "empaque" not in artefactos:
            motivos.append("falta el empaque del Liberador: `tako nacer --rol liberador` y `tako cerrar --artefacto empaque --archivo PATH`")
        elif _empaque_malo(exp, ctx_info):
            motivos.append("el empaque dice NO ENTRA o BLOQUEO, o sugiere bloqueada: resolvé lo que dice y volvé a cerrar el Liberador")
    return motivos


def olas_iniciadas(exp: dict) -> set[int]:
    return {int(t.get("ola") or 1) for t in _tareas(exp) if t.get("estado") in ("lista", "entra")}


def _a_verificando(exp: dict) -> list[str]:
    tareas = _tareas(exp)
    if not tareas:
        return ["no hay T para verificar: `tako add tarea …` y construí antes de `estado=verificando`"]
    iniciadas = olas_iniciadas(exp)
    sin_nacer = [
        t for t in tareas
        if t.get("estado") == "pendiente" and int(t.get("ola") or 1) in iniciadas and not t.get("nacio")
    ]
    if sin_nacer:
        return [
            f"{_ids(sin_nacer)} sigue `pendiente` en una ola ya iniciada y nunca nació: "
            f"`tako nacer --rol constructor --tarea {sin_nacer[0].get('id')}` o `tako add tarea` en otra ola"
        ]
    return []


def _a_en_curso_desde_planeada(exp: dict) -> list[str]:
    motivos: list[str] = []
    tareas = _tareas(exp)
    if _mascara(exp, "planificador") == "si":
        if not tareas:
            motivos.append("el Planificador corre y no hay T con plan: `tako add tarea --ola 1 --pieza … --criterio … --write …`")
        sin_criterio = [t for t in tareas if not str(t.get("criterio") or "").strip()]
        if sin_criterio:
            motivos.append(f"{_ids(sin_criterio)} sin criterio de hecho: corregí el plan antes de ejecutar")
    pend = [t for t in tareas if t.get("estado") == "pendiente"]
    if pend:
        ola = min(int(t.get("ola") or 1) for t in pend)
        sin_write = [t for t in pend if int(t.get("ola") or 1) == ola and not t.get("files_write")]
        if sin_write:
            motivos.append(
                f"{_ids(sin_write)} está en la ola ejecutable {ola} sin files_write: `tako lock {sin_write[0].get('id')} --write a,b`"
            )
    return motivos


def precondiciones(exp: dict, destino: str, ctx_info: dict | None = None) -> list[str]:
    """Motivos por los que el destino no se permite. Vacía = permitido."""
    origen = exp.get("estado")
    if destino == "pendiente_despliegue":
        return _a_pendiente_despliegue(exp, ctx_info)
    if destino == "verificando":
        return _a_verificando(exp)
    if destino == "en_curso" and origen == "planeada":
        return _a_en_curso_desde_planeada(exp)
    return []


def exigir(exp: dict, destino: str, ctx_info: dict | None = None) -> None:
    from takolib.errores import TakoError

    motivos = precondiciones(exp, destino, ctx_info)
    if motivos:
        raise TakoError(f"{destino} no se permite: " + "; ".join(motivos) + ".")


# ---------- dependencias ----------


def dependencias_pendientes(exp: dict, tarea_id: str) -> list[str]:
    """Ids de `depende` de la T que no están en `entra`."""
    por_id = {t.get("id"): t for t in exp.get("tareas") or []}
    t = por_id.get(tarea_id) or {}
    return [d for d in t.get("depende") or [] if (por_id.get(d) or {}).get("estado") != "entra"]


def exigir_dependencias(exp: dict, tarea_id: str) -> None:
    from takolib.errores import TakoError

    falta = dependencias_pendientes(exp, tarea_id)
    if falta:
        raise TakoError(
            f"{tarea_id} depende de {', '.join(falta)} que no está en `entra`: "
            "medí y cerrá esas T (Verificador → `tako tarea … entra`) antes de construir esta."
        )


def ciclo_dependencias(tareas: list[dict]) -> list[str] | None:
    """El ciclo como lista de ids (cerrada: primero == último), o None."""
    grafo = {t.get("id"): list(t.get("depende") or []) for t in tareas}
    estado: dict[str, int] = {}
    pila: list[str] = []

    def visitar(n: str) -> list[str] | None:
        estado[n] = 1
        pila.append(n)
        for d in grafo.get(n, []):
            if d not in grafo:
                continue
            if estado.get(d) == 1:
                return pila[pila.index(d):] + [d]
            if d not in estado:
                hallado = visitar(d)
                if hallado:
                    return hallado
        pila.pop()
        estado[n] = 2
        return None

    for n in list(grafo):
        if n not in estado:
            hallado = visitar(n)
            if hallado:
                return hallado
    return None


def exigir_sin_ciclos(tareas: list[dict]) -> None:
    from takolib.errores import TakoError

    ciclo = ciclo_dependencias(tareas)
    if ciclo:
        raise TakoError("dependencias en ciclo: " + " → ".join(ciclo) + ". Rompé el ciclo con `--depende`.")
