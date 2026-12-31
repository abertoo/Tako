"""Cada ejecución nace con un objetivo verificable: qué lograr, en qué alcance y cómo se demuestra.

Jerarquía: misión (el proyecto) → expediente → tarea → ejecución. La tarea conserva su identidad si se reabre; cada intento
es una ejecución nueva. `revision` sale del contenido: si cambian el criterio o el alcance, cambia, y un oficio que
renace no sigue con el objetivo viejo.
"""

from __future__ import annotations

import hashlib

from takolib.util import vigentes

VERBO = {
    "archivista": "reunir los antecedentes vigentes de", "definidor": "cerrar el qué de", "disenador": "fijar los contratos de",
    "planificador": "partir en tareas ejecutables", "guardian": "decidir si una amenaza real impide cerrar",
    "liberador": "empaquetar para el cierre",
}


def _linea(texto: object) -> str:
    return " ".join(str(texto or "").split())


def de_ejecucion(exp: dict, rol: str, tarea_id: str | None, nac_id: str | None = None) -> dict:
    tarea = next((t for t in exp.get("tareas") or [] if t.get("id") == tarea_id), None) if tarea_id else None
    meta = _linea(exp.get("objetivo_unico") or exp.get("objetivo") or exp.get("titulo"))
    acs = [f"{a.get('id')} {_linea(a.get('texto'))}" for a in vigentes(exp.get("aceptacion"))]
    if rol == "constructor" and tarea:
        logro = f"construir «{_linea(tarea.get('pieza'))}»"
        alcance = ", ".join(tarea.get("files_write") or []) or "los archivos de la tarea"
        criterios = [_linea(tarea.get("criterio"))]
        prueba = ("corriste una prueba que muestra el criterio y tu contrato cierra en LISTO PARA VERIFICAR, o cierra en BLOQUEO "
                  "porque falta un archivo fuera de tu alcance o un dato que no podés obtener, y nombra cuál")
    elif rol == "verificador":
        logro, alcance = f"medir si la pieza cumple: {meta}", f"la tarea {tarea_id}" if tarea_id else "la ola en curso"
        criterios = acs or [_linea((tarea or {}).get("criterio"))]
        prueba = "cada criterio tiene un sí o un no con evidencia ejecutada, y el veredicto sale de ahí"
    else:
        logro = f"{VERBO.get(rol, 'resolver')} «{meta}»"
        alcance, criterios = "este expediente", acs
        prueba = "entregaste el contrato de tu oficio completo, sin inventar un dato que falta"
    texto = f"Lograr {logro} en {alcance} y demostrar que {prueba}."
    revision = hashlib.sha256("\n".join([rol, texto, *criterios]).encode("utf-8")).hexdigest()[:12]
    padre = f"{exp['id']}/{tarea_id}" if tarea_id else exp["id"]
    return {"id": f"{exp['id']}/{nac_id}" if nac_id else None, "padre": padre, "texto": texto, "criterios": criterios, "revision": revision}


def jerarquia(exp: dict, obj: dict) -> str:
    return " → ".join(x for x in (f"misión {exp.get('proyecto') or '-'}", exp["id"], obj["padre"].split("/", 1)[1] if "/" in obj["padre"] else "", (obj.get("id") or "").split("/")[-1]) if x)


def anotar_intento(exp: dict, nac: dict) -> None:
    """La tarea guarda sus ejecuciones: reabrirla suma una, no borra las anteriores."""
    for t in exp.get("tareas") or []:
        if t.get("id") == nac.get("tarea"):
            lock = nac.get("modelo_lock") or {}  # acá queda: el nacimiento se pisa con el siguiente
            t.setdefault("ejecuciones", []).append({"id": nac["id"], "rol": nac["rol"], "objetivo": nac["objetivo"]["revision"],
                                                    "desde": nac["T"], "estado": "abierta", "modelo": lock.get("modelo"),
                                                    **({"sorteo": True} if lock.get("sorteo") else {})})


def cerrar_intento(exp: dict, nac: dict, estado: str, cuando: str) -> None:
    for t in exp.get("tareas") or []:
        for e in t.get("ejecuciones") or []:
            if e.get("id") == nac.get("id") and e.get("estado") == "abierta":
                e.update(estado=estado, hasta=cuando)


def condicion_nativa(obj: dict, instrucciones: str) -> str:
    """Texto para `/goal`: 4.000 caracteres como máximo. Los criterios no se cortan: si no entran, se usa el paquete."""
    crit = "; ".join(obj["criterios"])
    texto = " ".join(f"{obj['texto']} Criterios: {crit or 'los del paquete'}. {instrucciones}".split())
    return f"/goal {texto}" if len(texto) <= 4000 else ""
