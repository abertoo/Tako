"""Constantes y expediente vacío. Identificadores sin tildes."""

from __future__ import annotations

ROLES = (
    "archivista",
    "definidor",
    "disenador",
    "planificador",
    "constructor",
    "verificador",
    "guardian",
    "liberador",
)

ESTADOS = (
    "nueva",
    "definiendo",
    "planeada",
    "en_curso",
    "verificando",
    "pendiente_despliegue",
    "hecha",
    "bloqueada",
    "abandonada",
)

OPERACIONES = (
    "add-feature",
    "change-feature",
    "fix-defect",
    "refine-code",
    "build-mvp",
    "definir-solo",
)

TAMANOS = ("trivial", "chica", "estandar", "grande")

CICLOS = (
    "discutir",
    "disenar",
    "planificar",
    "ejecutar",
    "verificar",
    "enviar",
)

GATES = ("g0", "g1", "g2")
GATE_VALORES = ("pendiente", "aprobado", "salteado")
MASCARA_VALORES = ("si", "no", "corto", "trigger")
ORIGENES = ("nueva", "continuacion", "retrabajo")
TAREA_ESTADOS = ("pendiente", "lista", "entra")
TERMINALES = ("hecha", "abandonada")
MOTIVOS = ("etapa", "tope_contexto", "apagado", "manual", "contexto")
EVENTOS_HOOK = (
    "session-start",
    "user-prompt",
    "pre-write",
    "pre-bash",
    "pre-agent",
    "pre-mensaje",
    "post-agent",
    "post-tool",
    "subagent-start",
    "pre-compact",
    "session-end",
    "stop",
)

AREAS = ROLES + ("control", "quorum", "herramienta")

MODELOS_DEFAULT = {
    "archivista": "sonnet",
    "definidor": "opus",
    "disenador": "opus",
    "planificador": "opus",
    "constructor": "sonnet",
    "verificador": "sonnet",
    "guardian": "opus",
    "liberador": "sonnet",
}

TRIGGERS_DEFAULT = ["auth", "pagos", "PII", "dinero", "secretos", "permisos"]

TOPES_DEFAULT = {
    "paquete": 80,
    "bitacora": 15,
    "ledger_caliente": 20,
    "vueltas": 3,
    "contexto": 0.85,
}

# slice de la tabla §6 no entra en el enum: el diseñador igual nace.
MASCARA_SLICE = "si"

# Se suma al DEVOLVE del archivista solo sin jira.feature. Con feature el contrato sigue en cinco secciones.
DEVOLVE_SIN_FEATURE = " / FEATURE PROPUESTO / REQUIREMENTS RELACIONADOS"

DEVOLVE = {
    "archivista": (
        "FEATURE / VIGENTE (Requirements, Decisions, Defects, Tests) / "
        "DECISIONES VIGENTES / MODIFICA U OBSOLETA / SIN ANTECEDENTES"
    ),
    "definidor": (
        "OBJETIVO / FUERA DE ALCANCE / REQUISITOS / CRITERIOS / "
        "SUPUESTOS / DECISIONES A LOCKEAR / HUECOS DEL USUARIO"
    ),
    "disenador": (
        "MODO / DECISIONES / CONTRATOS / NO SE TOCA / "
        "RIESGO SI SE CONSTRUYE SIN ESTO"
    ),
    "planificador": "OLAS / TAREAS / FUERA DEL PLAN / TEXTO GATE 1",
    "constructor": (
        "HECHO / PIEZAS / DESVIOS / COMO PROBAR / "
        "LISTO PARA VERIFICAR | BLOQUEO"
    ),
    "verificador": (
        "ENTRA | NO ENTRA / COBERTURA / FILOSOFIA F1 F2 F3 / "
        "CALIDAD / REPLANTEO MINIMO"
    ),
    "guardian": "RIESGOS / BLOQUEA CIERRE | NO BLOQUEA / MITIGACION MINIMA",
    "liberador": (
        "RESUMEN / QUE CAMBIO / COMO VERIFICAR / CHANGELOG / "
        "TOKENS / ESTADO SUGERIDO"
    ),
}

CLAVES_EXPEDIENTE = (
    "id",
    "proyecto",
    "titulo",
    "pedido_original",
    "estado",
    "operacion",
    "tamano",
    "ciclo",
    "mascara",
    "turno",
    "gates",
    "aprobaciones",
    "objetivo",
    "objetivo_unico",
    "limites",
    "requisitos",
    "aceptacion",
    "decisiones",
    "supuestos",
    "tareas",
    "bloqueo",
    "estado_previo",
    "artefactos",
    "bitacora",
    "origen",
    "padre",
    "hijos",
    "vueltas",
    "ciclos_salteados",
    "quorum",
    "quorum_por_etapa",
    "paso_actual",
    "nacimiento",
    "locks",
    "tokens",
    "guardian_trigger",
    "guardian_corrio",
    "creado",
    "actualizado",
)


def mascara_vacia() -> dict:
    return {rol: "no" for rol in ROLES}


def tokens_vacios() -> dict:
    return {
        "total": {"in": 0, "out": 0, "total": 0},
        "por_area": {},
        "ledger": [],
    }


def bitacora_vacia() -> dict:
    return {"paso": [], "quedo": [], "siguiente": ""}


def expediente_vacio(
    id_: str,
    proyecto: str,
    titulo: str,
    pedido: str,
    origen: str,
    padre: str | None,
    creado: str,
) -> dict:
    return {
        "id": id_,
        "proyecto": proyecto,
        "titulo": titulo,
        "pedido_original": pedido,
        "estado": "nueva",
        "operacion": None,
        "tamano": None,
        "ciclo": None,
        "mascara": mascara_vacia(),
        "turno": None,
        "gates": {"g0": None, "g1": None, "g2": None},
        "aprobaciones": [],
        "objetivo": "",
        "objetivo_unico": "",
        "limites": [],
        "requisitos": [],
        "aceptacion": [],
        "decisiones": [],
        "supuestos": [],
        "tareas": [],
        "bloqueo": None,
        "estado_previo": None,
        "artefactos": {},
        "bitacora": bitacora_vacia(),
        "origen": origen,
        "padre": padre,
        "hijos": [],
        "vueltas": 0,
        "ciclos_salteados": [],
        "quorum": None,
        "quorum_por_etapa": {},
        "paso_actual": None,
        "nacimiento": None,
        "locks": [],
        "tokens": tokens_vacios(),
        "guardian_trigger": False,
        "guardian_corrio": False,
        "creado": creado,
        "actualizado": creado,
    }


def tablero_vacio() -> dict:
    return {
        "abiertos": [],
        "cola": [],
        "locks_globales": [],
        "tokens_proyecto": {
            "total": {"in": 0, "out": 0, "total": 0},
            "por_area": {},
        },
    }


def sesion_vacia() -> dict:
    return {
        "expediente_activo": None,
        "tokens_pendientes": None,
        "heartbeat": None,
        "ultimo_checkpoint": None,
        "motivo": None,
        "ciclo": None,
        "turno": None,
        "paso_actual": None,
        "nacimiento": None,
        "bitacora": None,
        "locks": [],
        "proximo": None,
        "tokens_por_area": {},
    }


def bucket_tokens() -> dict:
    return {"in": 0, "out": 0, "total": 0, "desconocidos": 0}
