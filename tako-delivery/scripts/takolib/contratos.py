"""Contratos de output §5. El veredicto va en una línea propia."""

from __future__ import annotations

import re
from pathlib import Path

from takolib.util import vigentes
from takolib.errores import TakoError
from takolib.modelo import ROLES

SECCIONES = {
    "archivista": [
        "FEATURE",
        "VIGENTE",
        "DECISIONES VIGENTES",
        "MODIFICA U OBSOLETA",
        "SIN ANTECEDENTES",
    ],
    "definidor": [
        "OBJETIVO",
        "FUERA DE ALCANCE",
        "REQUISITOS",
        "CRITERIOS",
        "SUPUESTOS",
        "DECISIONES A LOCKEAR",
        "HUECOS DEL USUARIO",
    ],
    "disenador": [
        "MODO",
        "DECISIONES",
        "CONTRATOS",
        "NO SE TOCA",
        "RIESGO SI SE CONSTRUYE SIN ESTO",
    ],
    "planificador": [
        "OLAS",
        "TAREAS",
        "FUERA DEL PLAN",
        "TEXTO GATE 1",
    ],
    "constructor": [
        "HECHO",
        "PIEZAS",
        "DESVIOS",
        "COMO PROBAR",
    ],
    "verificador": [
        "COBERTURA",
        "FILOSOFIA",
        "CALIDAD",
        "REPLANTEO MINIMO",
    ],
    "guardian": [
        "RIESGOS",
        "MITIGACION MINIMA",
    ],
    "liberador": [
        "RESUMEN",
        "QUE CAMBIO",
        "COMO VERIFICAR",
        "CHANGELOG",
        "TOKENS",
        "ESTADO SUGERIDO",
    ],
}

VEREDICTOS = {
    "constructor": ["LISTO PARA VERIFICAR", "BLOQUEO"],
    "verificador": ["NO ENTRA", "ENTRA", "BLOQUEO"],
    "guardian": ["BLOQUEA CIERRE", "NO BLOQUEA"],
}

# Solo cuando no hay jira.feature. Con feature asignado el contrato sigue siendo el de SECCIONES.
PROPUESTA = ["FEATURE PROPUESTO", "REQUIREMENTS RELACIONADOS"]
_KEY = re.compile(r"^[A-Z][A-Z0-9]+-\d+$")
_KEY_EN = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")


def _limpia(linea: str) -> str:
    """Saca decoración de markdown: `## OBJETIVO`, `**OBJETIVO**`, `- ENTRA`."""
    return re.sub(r"[*`]", "", linea).strip().lstrip("#>- 	").strip()


def _es_header(linea: str, header: str) -> bool:
    s = _limpia(linea)
    return s == header or s.startswith(header + " ") or s.startswith(header + ":")


def _cuerpo(lineas: list[str], headers: list[str], header: str) -> str:
    inicio = None
    for i, linea in enumerate(lineas):
        if _es_header(linea, header):
            inicio = i
            break
    if inicio is None:
        return ""
    resto_header = _limpia(lineas[inicio])[len(header) :].strip(" :*")
    cuerpo = [resto_header] if resto_header else []
    for linea in lineas[inicio + 1 :]:
        if any(_es_header(linea, h) for h in headers):
            break
        if linea.strip():
            cuerpo.append(linea.strip())
    return "\n".join(cuerpo).strip()


def _veredictos(texto: str, opciones: list[str]) -> list[str]:
    """Veredicto = línea que empieza con la opción (sola o seguida de `:`/`—`/espacio). La más larga gana."""
    hits: list[str] = []
    ordenadas = sorted(opciones, key=len, reverse=True)
    for linea in texto.splitlines():
        s = _limpia(linea)
        for op in ordenadas:
            if s == op or s.startswith(op + ":") or s.startswith(op + " ") or s.startswith(op + ".") or s.startswith(op + ","):
                if op not in hits:
                    hits.append(op)
                break
    return hits


def leer_archivo(path_str: str, project: Path) -> str:
    if path_str == "-":
        import sys

        return sys.stdin.read()
    candidato = Path(path_str)
    if not candidato.is_absolute():
        desde_cwd = Path.cwd() / candidato
        desde_proyecto = project / candidato
        if desde_cwd.is_file():
            candidato = desde_cwd
        elif desde_proyecto.is_file():
            candidato = desde_proyecto
    if not candidato.is_file():
        raise TakoError(
            f"no existe {path_str}: pasá el path del artefacto o `-` para stdin."
        )
    return candidato.read_text(encoding="utf-8")


def pide_propuesta(exp: dict | None) -> bool:
    """Sin feature, en add-feature o change-feature, con la máscara del archivista en si."""
    if not exp:
        return False
    if (exp.get("jira") or {}).get("feature"):
        return False
    if (exp.get("mascara") or {}).get("archivista") != "si":
        return False
    return exp.get("operacion") in ("add-feature", "change-feature")


def leer_propuesto(texto: str) -> str:
    """'nuevo' o una sola key. TakoError si nombra más de una o mezcla nuevo con una key."""
    cuerpo = _bloque(texto, "FEATURE PROPUESTO")
    if not cuerpo:
        raise TakoError("FEATURE PROPUESTO es una sola key o nuevo.")
    plano = " ".join(cuerpo.split())
    if plano.casefold() == "nuevo":
        return "nuevo"
    keys = _KEY_EN.findall(cuerpo)
    if "nuevo" in plano.casefold().split():
        raise TakoError("FEATURE PROPUESTO dice nuevo y nombra una key.")
    if len(keys) != 1 or not _KEY.fullmatch(plano):
        raise TakoError("FEATURE PROPUESTO es una sola key o nuevo.")
    return keys[0]


_PARECE_RUTA = re.compile(r"(?:[\w.@+~-]+|\([\w-]+\))(?:/(?:[\w.@+~-]+|\([\w-]+\))?)*")  # `(tabs)`: grupo de rutas de Expo


def leer_piezas(texto: str) -> list[str]:
    """Paths de PIEZAS. Acepta `- a/b.js`, `` `a/b.js` — qué hace``, `a.js, b.js` y `server/ (app.js, rutas.js)`."""
    cuerpo = _bloque(texto, "PIEZAS") or ""
    salida: list[str] = []
    for linea in cuerpo.splitlines():
        l = linea.strip().lstrip("-*•· ").replace("`", "").strip()
        if not l or l.casefold().rstrip(".") in ("ninguna", "ninguno", "-"):
            continue
        m = re.match(r"^(\S+/)\s*\(([^()]*)\)(?!/)", l)
        if m:
            salida += [m.group(1) + x.strip() for x in m.group(2).split(",") if _PARECE_RUTA.fullmatch(x.strip())]
            continue
        for tok in re.split(r"[\s,;]+", l):
            tok = tok.rstrip(":")
            if not tok or not _PARECE_RUTA.fullmatch(tok) or not ("/" in tok or "." in tok):
                break
            salida.append(tok)
    return salida


def _tarea_del_constructor(exp: dict, texto: str, tarea: str | None) -> dict | None:
    tareas = {str(t.get("id")): t for t in exp.get("tareas") or [] if isinstance(t, dict)}
    if tarea in tareas:
        return tareas[tarea]
    nac = exp.get("nacimiento") if isinstance(exp.get("nacimiento"), dict) else {}
    if nac.get("rol") == "constructor" and nac.get("estado") != "cerrado" and nac.get("tarea") in tareas:
        return tareas[nac["tarea"]]
    nombradas = {t for t in re.findall(r"\bT-\d+\b", texto) if t in tareas}
    return tareas[nombradas.pop()] if len(nombradas) == 1 else None


def huecos_piezas(texto: str, exp: dict | None, tarea: str | None, project: Path | None) -> list[str]:
    """T8 (rc.12): cada path de PIEZAS está en files_write de la T (o es el lock de un manifiesto que está).
    Antes el contrato pasaba con `package-lock.json` en PIEZAS fuera de files_write y DESVIOS ninguno."""
    from takolib.util import DIRS_DEPENDENCIAS, normalizar, permitido_por

    if exp is None:
        return []
    t = _tarea_del_constructor(exp, texto, tarea)
    if t is None:
        return []
    raiz = project or Path.cwd()
    fw = [str(x) for x in t.get("files_write") or []]
    fuera = []
    for pieza in leer_piezas(texto):
        normal = normalizar(raiz, pieza)
        if any(normal == d or normal.startswith(d + "/") for d in DIRS_DEPENDENCIAS):
            continue
        if not permitido_por(raiz, fw, pieza):
            fuera.append(normal)
    if not fuera:
        return []
    return [
        f"PIEZAS fuera de files_write de {t.get('id')}: {', '.join(fuera)}. Si había que tocarlo, es BLOQUEO "
        "nombrando el archivo (Control lo suma con `tako lock`), no una pieza más"
    ]


def validar(rol: str, texto: str, exp: dict | None, project: Path | None = None, tarea: str | None = None) -> list[str]:
    if rol not in ROLES:
        raise TakoError(
            "rol inválido: archivista, definidor, disenador, planificador, constructor, "
            "verificador, guardian o liberador."
        )
    huecos: list[str] = []
    if rol == "archivista" and len(texto.splitlines()) > 80:
        huecos.append("el contrato del archivista tiene más de 80 líneas")
    headers = list(SECCIONES[rol])
    if rol == "archivista" and pide_propuesta(exp):
        headers.extend(PROPUESTA)
    # PANTALLAS y EJECUCION son opcionales: cortan el cuerpo de la sección anterior y no se exigen.
    cortes = headers + {"disenador": ["PANTALLAS"], "verificador": ["EJECUCION"]}.get(rol, [])
    if rol == "archivista":
        cortes = headers + [h for h in PROPUESTA if h not in headers]
    lineas = texto.splitlines()
    for header in headers:
        if not any(_es_header(linea, header) for linea in lineas):
            huecos.append(f"falta la sección {header}")
            continue
        if not _cuerpo(lineas, cortes, header):
            huecos.append(f"sección {header} vacía")
    if rol in VEREDICTOS:
        encontrados = _veredictos(texto, VEREDICTOS[rol])
        if len(encontrados) == 0:
            opciones = " o ".join(VEREDICTOS[rol])
            huecos.append(f"falta el veredicto en una línea sola: {opciones}")
        elif len(encontrados) > 1:
            huecos.append(
                "un solo veredicto: " + " o ".join(VEREDICTOS[rol])
            )
    if rol == "constructor":
        huecos.extend(huecos_piezas(texto, exp, tarea, project))
    if rol == "verificador":
        for marca in ("F1", "F2", "F3"):
            if not re.search(rf"(?m)^[\s\-*•#>`]*{marca}\b", texto):  # N9-21: «- F1 sí» también vale
                huecos.append(f"falta {marca} en FILOSOFIA")
        if exp is None:
            huecos.append(
                "no hay expediente activo para contrastar AC: `tako activo ID`"
            )
        elif __import__("takolib.evidencia", fromlist=["ultima_ola"]).ultima_ola(exp):
            # L10: todos los AC solo en la última ola; antes, la ola mide lo suyo (N9-74: misma regla que evidencia).
            for ac in vigentes(exp.get("aceptacion")):
                id_ = str(ac.get("id") or "")
                if not id_:
                    continue
                if not re.search(rf"{re.escape(id_)}(?!\d)", texto):
                    huecos.append(f"falta {id_} en COBERTURA: nombrá cada AC del L0")
        else:
            from takolib import evidencia

            huecos.extend(f"falta {id_} en COBERTURA: el plan lo mide en esta ola" for id_ in evidencia.asignados(exp, tarea) or []
                          if not re.search(rf"{re.escape(id_)}(?!\d)", texto))
    if rol == "planificador" and exp is not None:
        mide = " ".join(re.findall(r"(?mi)^\W*mide:(.*)$", texto))
        if mide:  # un plan sin la línea es de antes: el Verificador sigue con la regla de siempre
            huecos.extend(f"{a.get('id')} sin ola que lo mida: sumalo al `mide:` de una T" for a in vigentes(exp.get("aceptacion"))
                          if not re.search(rf"{re.escape(str(a.get('id')))}(?!\d)", mide))
    if rol == "verificador" and project is not None and exp is not None and "ENTRA" in _veredictos(texto, ["NO ENTRA", "ENTRA"]):
        # L4/QA-05: cada AC dado por cumplido cita una E-nnnn vigente con exit 0 (solo `tako cerrar` pasa `project`).
        from takolib import evidencia

        huecos.extend(evidencia.huecos_entra(project, exp, texto, tarea=tarea))
    if rol == "archivista" and pide_propuesta(exp) and not any(
        h.startswith("FEATURE PROPUESTO") or "FEATURE PROPUESTO" in h for h in huecos
    ):
        try:
            leer_propuesto(texto)
        except TakoError as error:
            huecos.append(error.message)
    return huecos


_CORTES = (
    [h for hs in SECCIONES.values() for h in hs]
    + ["PANTALLAS", "EJECUCION", "CIERRE", "HUECOS"]
    + PROPUESTA
)
_PANTALLA = re.compile(
    r"nombre:\s*(?P<nombre>.+?)\s*\|\s*pasos:\s*(?P<pasos>.*?)\s*\|\s*datos:\s*(?P<datos>.*?)\s*\|\s*esperado:\s*(?P<esperado>.*)$"
)


def _bloque(texto: str, header: str) -> str | None:
    """None si la sección no está. El cuerpo puede ser vacío."""
    lineas = texto.splitlines()
    if not any(_es_header(linea, header) for linea in lineas):
        return None
    return _cuerpo(lineas, _CORTES, header)


def leer_pantallas(texto: str) -> list[dict] | None:
    """None si no hay PANTALLAS. Si está: una ficha por línea con nombre, pasos, datos y esperado."""
    bloque = _bloque(texto, "PANTALLAS")
    if bloque is None:
        return None
    salida = []
    for linea in bloque.splitlines():
        m = _PANTALLA.match(_limpia(linea))
        if not m or not m.group("nombre").strip():
            continue
        salida.append({k: m.group(k).strip() for k in ("nombre", "pasos", "datos", "esperado")})
    return salida


def _trozos(texto: str) -> list[str]:
    return [t.strip() for t in texto.split("|") if t.strip()]


def _casos_linea(texto: str) -> list[dict]:
    casos = []
    for trozo in _trozos(texto):
        if ":" not in trozo:
            continue
        nombre, resultado = trozo.rsplit(":", 1)
        nombre, resultado = nombre.strip(), resultado.strip()
        if nombre and resultado in ("Pass", "Fail"):
            casos.append({"nombre": nombre, "resultado": resultado})
    return casos


def leer_corridas(texto: str) -> list[dict] | None:
    """None si no hay EJECUCION. Cada bloque con pantalla es una corrida terminada."""
    bloque = _bloque(texto, "EJECUCION")
    if bloque is None:
        return None
    corridas: list[dict] = []
    actual: dict | None = None

    def cerrar() -> None:
        nonlocal actual
        if actual and actual.get("pantalla"):
            corridas.append(actual)
        actual = None

    for linea in bloque.splitlines():
        s = _limpia(linea)
        bajo = s.lower()
        if bajo.startswith("pantalla:"):
            cerrar()
            actual = {"pantalla": s.split(":", 1)[1].strip(), "fecha": "", "casos": [], "capturas": [], "terminada": True}
        elif actual is None:
            continue
        elif bajo.startswith("fecha:"):
            actual["fecha"] = s.split(":", 1)[1].strip()
        elif bajo.startswith("casos:") or bajo.startswith("caso:"):
            actual["casos"] += _casos_linea(s.split(":", 1)[1])
        elif bajo.startswith("capturas:") or bajo.startswith("captura:"):
            actual["capturas"] += _trozos(s.split(":", 1)[1])
    cerrar()
    return corridas
