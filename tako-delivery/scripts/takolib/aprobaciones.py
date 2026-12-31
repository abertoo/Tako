"""Aprobaciones con digest (GOV-02, GOV-03, ADV-06). Lote L3-a.

Una aprobación es un registro append-only en `exp["aprobaciones"]` que ata una decisión humana
al digest del objeto aprobado (g0, g1, g2 o DEC-NN). Si el objeto cambia después, el digest ya
no coincide y la aprobación deja de ser vigente: hay que pedirla de nuevo.

Registro: {id, objeto, digest, decision, fuente, nivel, sujeto, motivo, ts, solicitado_por}
  decision: solicitada | aprobado | rechazado | salteado | reabierta

`exp["gates"]` es un espejo derivado de `vigente` (lectura de 0.3.2, Jira, statusline): `espejo(exp)`
lo recalcula al guardar. Nada acá escribe disco ni valida quién es la persona: eso lo hace
`humano.exigir_humano`, cuyo resultado llega como `quien`.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from takolib.errores import TakoError
from takolib.modelo import GATES
from takolib.util import ahora, vigentes

DECISIONES = ("solicitada", "aprobado", "rechazado", "salteado", "reabierta")
_RESOLUCIONES = ("aprobado", "rechazado", "salteado", "reabierta")


def es_dec(objeto: str) -> bool:
    return objeto.startswith("DEC-")


def validar_objeto(exp: dict, objeto: str) -> str:
    objeto = str(objeto).strip()
    if objeto in GATES:
        return objeto
    if es_dec(objeto):
        if _dec(exp, objeto) is None:
            raise TakoError(f"no existe {objeto}: `tako add dec \"…\"` primero.")
        return objeto
    raise TakoError(f"objeto inválido ({objeto}): g0, g1, g2 o DEC-NN.")


def _dec(exp: dict, dec_id: str) -> dict | None:
    return next((d for d in exp.get("decisiones") or [] if d.get("id") == dec_id), None)


def _sha_archivo(project: Path, ruta: str) -> str | None:
    try:
        return hashlib.sha256((project / ruta).read_bytes()).hexdigest()
    except OSError:
        return None


def _canonico(datos: object) -> str:
    return hashlib.sha256(
        json.dumps(datos, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _por_id(items: list[dict]) -> list[dict]:
    return sorted(({"id": i.get("id"), "texto": i.get("texto")} for i in items or []), key=lambda x: str(x["id"]))


def contenido(exp: dict, objeto: str, project: Path | None = None) -> dict:
    """Lo que el digest cubre, en claro. Sirve para el resumen y para los tests."""
    if es_dec(objeto):
        dec = _dec(exp, objeto)
        return {"texto": (dec or {}).get("texto")}
    if objeto == "g0":
        return {
            "objetivo": exp.get("objetivo") or "",
            "objetivo_unico": exp.get("objetivo_unico") or "",
            "limites": list(exp.get("limites") or []),
            "aceptacion": _por_id(vigentes(exp.get("aceptacion"))),
        }
    if objeto == "g1":
        return {"tareas": sorted(
            ({
                "id": t.get("id"),
                "depende": sorted(t.get("depende") or []),
                "files_write": sorted(t.get("files_write") or []),
                "criterio": t.get("criterio"),
                "ola": t.get("ola"),
                **({"mide": sorted(t["mide"])} if t.get("mide") else {}),  # sin asignación, el digest de siempre
            } for t in exp.get("tareas") or []),
            key=lambda t: str(t["id"]),
        )}
    if objeto == "g2":
        base = Path(project) if project is not None else Path.cwd()
        artefactos = exp.get("artefactos") or {}
        return {
            "aceptacion": _por_id(vigentes(exp.get("aceptacion"))),
            "tareas": sorted(
                ({"id": t.get("id"), "estado": t.get("estado"), "veredicto": t.get("veredicto")}
                 for t in exp.get("tareas") or []),
                key=lambda t: str(t["id"]),
            ),
            "artefactos": {clave: _sha_archivo(base, str(ruta)) for clave, ruta in sorted(artefactos.items())},
        }
    raise TakoError(f"objeto inválido ({objeto}): g0, g1, g2 o DEC-NN.")


def digest(exp: dict, objeto: str, project: Path | None = None) -> str:
    return _canonico({"objeto": objeto, **contenido(exp, objeto, project)})


def resumen(exp: dict, objeto: str, project: Path | None = None) -> str:
    c = contenido(exp, objeto, project)
    if es_dec(objeto):
        return f"{objeto}: {c['texto']}"
    if objeto == "g0":
        return (
            f"G0 · objetivo: {c['objetivo_unico'] or c['objetivo'] or '-'} · {len(c['limites'])} límite(s) · "
            f"AC: " + ("; ".join(f"{a['id']} {a['texto']}" for a in c["aceptacion"]) or "-")
        )
    if objeto == "g1":
        return "G1 · plan: " + ("; ".join(
            f"{t['id']} (ola {t['ola']}) {t['criterio']}" + ("" if t["files_write"] else " [files_write se infiere en E4]")
            for t in c["tareas"]) or "-")
    return (
        f"G2 · {len(c['aceptacion'])} AC · T: "
        + (", ".join(f"{t['id']}={t['estado']}/{t['veredicto'] or '-'}" for t in c["tareas"]) or "-")
        + f" · artefactos: {', '.join(c['artefactos']) or '-'}"
    )


# ---------- registros ----------


def _registros(exp: dict, objeto: str) -> list[dict]:
    return [r for r in exp.get("aprobaciones") or [] if r.get("objeto") == objeto]


def _agregar(exp: dict, objeto: str, dig: str, decision: str, quien: dict | None, motivo: str, por: str) -> dict:
    lista = exp.setdefault("aprobaciones", [])
    quien = quien or {}
    reg = {
        "id": f"AP-{len(lista) + 1:02d}",
        "objeto": objeto,
        "digest": dig,
        "decision": decision,
        "fuente": quien.get("fuente"),
        "nivel": quien.get("nivel"),
        "sujeto": quien.get("sujeto"),
        "motivo": motivo or "",
        "ts": ahora(),
        "solicitado_por": por,
    }
    if objeto == "g1" and decision in ("solicitada", "aprobado", "salteado"):
        vacias = sorted(str(t.get("id")) for t in exp.get("tareas") or [] if not t.get("files_write"))
        if vacias:
            reg["files_write_en_e4"] = vacias
    if objeto == "g1" and decision in ("aprobado", "salteado"):  # N9-56: qué escribe cada T según lo aprobado
        reg["files_write_aprobados"] = {str(t.get("id")): sorted(t.get("files_write") or [])
                                        for t in exp.get("tareas") or [] if t.get("files_write")}
    lista.append(reg)
    return reg


def _coincide(reg: dict, exp: dict, objeto: str, project: Path | None) -> bool:
    """El digest del registro cubre el estado actual.

    T2 (rc.7): etapas.md permite aprobar G1 con `--write` vacío en una T e inferir sus archivos en E4
    (`tako lock --write`). Completar esos files_write no cambia el plan que la persona aprobó: se compara
    con esas T sin archivos. Una T nueva, otro criterio, otra ola, otra dependencia, o archivos que cambian
    en una T que ya los tenía, sí invalidan G1."""
    if reg.get("digest") == digest(exp, objeto, project):
        return True
    vacias = set(reg.get("files_write_en_e4") or [])
    if objeto != "g1" or not vacias:
        return False
    como_se_aprobo = {"tareas": [
        dict(t, files_write=[]) if str(t.get("id")) in vacias else t for t in exp.get("tareas") or []
    ]}
    return reg.get("digest") == digest(como_se_aprobo, "g1", project)


def solicitud_pendiente(exp: dict, objeto: str) -> dict | None:
    """La última solicitud sin resolución posterior."""
    for r in reversed(_registros(exp, objeto)):
        if r.get("decision") == "solicitada":
            return r
        if r.get("decision") in _RESOLUCIONES:
            return None
    return None


def solicitar(exp: dict, objeto: str, por: str = "control", project: Path | None = None, texto: str = "") -> dict:
    objeto = validar_objeto(exp, objeto)
    return _agregar(exp, objeto, digest(exp, objeto, project), "solicitada", None,
                    texto or resumen(exp, objeto, project), por)


def saltear_permitido(exp: dict, objeto: str) -> str | None:
    """None si se puede saltear; si no, el motivo."""
    if objeto == "g2":
        return "g2 nunca se saltea: `tako aprobar g2`."
    if objeto == "g0" and exp.get("tamano") in ("estandar", "grande"):
        return "g0 no se saltea en estándar ni grande: la persona aprueba la definición (`tako aprobar g0`)."
    if objeto not in ("g0", "g1"):
        return f"{objeto} no se saltea."
    return None


def registrar(
    exp: dict, objeto: str, decision: str, quien: dict | None, motivo: str = "",
    project: Path | None = None, por: str = "control",
) -> dict:
    """Agrega el registro (nunca edita uno viejo) y refresca el espejo `gates`."""
    if decision not in _RESOLUCIONES:
        raise TakoError(f"decisión inválida ({decision}): {' | '.join(_RESOLUCIONES)}.")
    objeto = validar_objeto(exp, objeto)
    if decision == "salteado":
        motivo_no = saltear_permitido(exp, objeto)
        if motivo_no:
            raise TakoError(motivo_no)
    if decision in ("aprobado", "salteado"):
        pend = solicitud_pendiente(exp, objeto)
        if pend is not None and not _coincide(pend, exp, objeto, project):
            raise TakoError(
                f"{objeto} cambió desde que se pidió la aprobación: Control corre `tako gate {objeto} solicitar` "
                "de nuevo y después aprobás lo que quedó."
                if objeto in GATES else
                f"{objeto} cambió desde que se pidió la aprobación: pedila de nuevo."
            )
    reg = _agregar(exp, objeto, digest(exp, objeto, project), decision, quien, motivo, por)
    espejo(exp, project)
    return reg


def vigente(exp: dict, objeto: str, project: Path | None = None) -> tuple[bool, str]:
    """(True, '') si hay una aprobación (o salteo permitido) cuyo digest coincide con el estado actual."""
    regs = [r for r in _registros(exp, objeto) if r.get("decision") in _RESOLUCIONES]
    if not regs:
        nombre = objeto.upper()
        heredada = any(h.get("gate") == objeto for h in exp.get("aprobaciones_heredadas") or [])
        if heredada:
            return False, f"{nombre} heredado de 0.3.2 sin verificar: pedí `tako aprobar {objeto}`"
        return False, f"{nombre} sin aprobación registrada: `tako gate {objeto} solicitar` y la persona corre `tako aprobar {objeto}`" if objeto in GATES else f"{nombre} sin aprobar: la persona corre `tako aprobar {objeto}`"
    ult = regs[-1]
    if ult["decision"] == "rechazado":
        return False, f"{objeto.upper()} fue rechazado: corregí y pedí de nuevo"
    if ult["decision"] == "reabierta":
        return False, f"{objeto.upper()} está reabierto (pendiente)"
    if ult["decision"] == "salteado" and saltear_permitido(exp, objeto):
        return False, f"{objeto.upper()} salteado ya no se admite: `tako aprobar {objeto}`"
    if not _coincide(ult, exp, objeto, project):
        return False, f"{objeto.upper()} cambió después de aprobarse (digest distinto): pedí `tako gate {objeto} solicitar` y aprobá de nuevo"
    return True, ""


def ampliados_sin_aprobar(exp: dict, tarea_id: str) -> list[str]:
    """N9-56 (corrida 27): archivos que la T escribe hoy y que la última aprobación de G1 no le daba. Una T que no estaba
    en esa aprobación (una correctiva, una T nueva) o que dejó sus archivos para E4 no entra acá."""
    regs = [r for r in _registros(exp, "g1") if r.get("decision") in ("aprobado", "salteado") and "files_write_aprobados" in r]
    if not regs or tarea_id not in regs[-1]["files_write_aprobados"]:
        return []
    aprobados = [str(p).rstrip("/") for p in regs[-1]["files_write_aprobados"][tarea_id]]
    actual = next((t.get("files_write") or [] for t in exp.get("tareas") or [] if t.get("id") == tarea_id), [])
    return [p for p in actual if not any(str(p) == a or str(p).startswith(a + "/") for a in aprobados)]


def decisiones_sin_aprobar(exp: dict, project: Path | None = None) -> list[tuple[str, str]]:
    out = []
    for d in exp.get("decisiones") or []:
        if d.get("requiere_aprobacion"):
            ok, motivo = vigente(exp, str(d.get("id")), project)
            if not ok:
                out.append((str(d.get("id")), motivo))
    return out


def motivos_para(exp: dict, destino: str, project: Path | None = None) -> list[str]:
    """Aprobaciones que faltan para entrar a `destino` (gates y decisiones que requieren aprobación)."""
    motivos: list[str] = []
    gate = {"planeada": "g0", "en_curso": "g1", "pendiente_despliegue": "g2"}.get(destino)
    if gate:
        ok, motivo = vigente(exp, gate, project)
        if not ok:
            motivos.append(motivo)
    if destino in ("planeada", "en_curso", "pendiente_despliegue"):
        motivos += [f"{i} requiere aprobación: {m}" for i, m in decisiones_sin_aprobar(exp, project)]
    return motivos


# Estados que ya cruzaron cada gate: ahí un digest viejo no reescribe el espejo (solo bloquea transiciones nuevas).
_CONSUMIDO = {
    "g0": ("planeada", "en_curso", "verificando", "pendiente_despliegue", "hecha"),
    "g1": ("en_curso", "verificando", "pendiente_despliegue", "hecha"),
    "g2": ("pendiente_despliegue", "hecha"),
}


def espejo(exp: dict, project: Path | None = None) -> None:
    """gates[gN] derivado de `vigente` para los gates que tienen registros. Sin registros no se toca (legacy).

    vigente -> aprobado|salteado; solicitud pendiente o reabierta -> pendiente (espera a la persona, no nace nadie);
    rechazado o digest viejo -> None (nada vigente, pero los roles pueden nacer a corregir)."""
    gates = exp.setdefault("gates", {})
    for g in GATES:
        regs = [r for r in _registros(exp, g) if r.get("decision") in _RESOLUCIONES]
        if not regs:
            if solicitud_pendiente(exp, g) is not None:
                gates[g] = "pendiente"
            continue
        ok, _ = vigente(exp, g, project)
        if ok:
            gates[g] = regs[-1]["decision"]
        elif solicitud_pendiente(exp, g) is not None or regs[-1]["decision"] == "reabierta":
            gates[g] = "pendiente"
        elif regs[-1]["decision"] in ("aprobado", "salteado") and exp.get("estado") in _CONSUMIDO[g]:
            pass  # cambió después de pasar esa etapa: el espejo conserva lo que se vio; las transiciones nuevas ya exigen `vigente`
        else:
            gates[g] = None
