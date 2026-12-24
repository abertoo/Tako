"""Jira Cloud por REST v2 (texto plano, sin ADF). Solo librería estándar.

Credenciales: JIRA_URL, JIRA_EMAIL, JIRA_API_TOKEN. Proyecto: --proyecto o delivery/config.json → jira.proyecto.
Campos por nombre visible ("Categoría=Refactor") o por id ("customfield_10050=Refactor").
"""

from __future__ import annotations

import base64
import hashlib
import http.client
import json
import mimetypes
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

from takolib import causa, discrepancias, turno
from takolib.ctx import Args, Ctx
from takolib.errores import TakoError
from takolib.redaccion import redactar
from takolib.util import ahora, cargar_json, guardar_json, guardar_texto, objetivo_de, parse_iso, vigentes

USO = """uso: tako jira <acción>
  proyecto [CLAVE]                        fija jira.proyecto (obligatorio: sin Jira no hay entrega)
  setup [CLAVE] [--prefijo P]             solo lectura: tipos, estados, links, campos, Epics y nomenclatura → config.jira
  mapear [--aplicar]                      tipos que faltan → etiqueta sobre un tipo existente; --aplicar lo guarda
  probar                                  GET /myself: confirma las credenciales
  reglas [--verificar]                    config.jira.reglas; --verificar lista violaciones sin corregir
  lote ARCHIVO.jsonl                      un issue por línea; re-correrlo no duplica (avance en .local/)
  ver KEY                                 resumen compacto: campos, vínculos, hijos, comentarios
  buscar ["JQL"|texto] [--padre KEY] [--abiertos] [--max N]   una línea por issue; texto libre = text ~
  crear TIPO "resumen" [--padre KEY] [--desc T] [--campo "Nombre=valor"]... [--proyecto P]
  editar KEY [--resumen T] [--desc T] [--campo "Nombre=valor"]...
  estado KEY "Estado destino" [--comentario T]   comenta solo si la transición se aplicó
  vincular KEY_ORIGEN KEY_DESTINO [--tipo Relates|Blocks|"QAlity Test"]
  desvincular KEY KEY                     borra los vínculos entre los dos
  asignar KEY yo|email|accountId
  mover KEY --padre KEY_PADRE
  tipo KEY "Tipo"
  borrar KEY                              sin permiso → Useless + label
  cola [--reintentar]                     cambios sin enviar y sus errores
  comentar KEY "texto"                     (texto "-" = leer de stdin)
  comentarios KEY [--ultimos N]
  adjuntar KEY ARCHIVO...
  campos TIPO [--proyecto P]               campos que acepta ese tipo"""

TIMEOUT = 20
COMO_CARGAR = ('Windows: `setx NOMBRE "valor"`; Linux/macOS: `export NOMBRE="valor"` en el perfil del shell '
               "(~/.profile, ~/.zshrc)")


class JiraError(TakoError):
    """Error de Jira con el código HTTP (0 = no respondió)."""

    def __init__(self, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.status = status


# ---------- transporte ----------

def _cred() -> tuple[str, str]:
    url = os.environ.get("JIRA_URL", "").rstrip("/")
    email = os.environ.get("JIRA_EMAIL", "")
    token = os.environ.get("JIRA_API_TOKEN", "")
    faltan = [n for n, v in (("JIRA_URL", url), ("JIRA_EMAIL", email), ("JIRA_API_TOKEN", token)) if not v]
    if faltan:
        raise TakoError(f"faltan variables de entorno: {', '.join(faltan)}. Cargalas en tu usuario ({COMO_CARGAR}) y abrí una sesión nueva.")
    if not url.lower().startswith("https://"):  # DEC-10: el token no viaja en texto plano
        raise TakoError("JIRA_URL debe empezar con https://.")
    auth = base64.b64encode(f"{email}:{token}".encode()).decode()
    return url, auth


def _redactar_valores(v: object) -> object:
    """SEC-03: todo string de un cuerpo JSON (descripciones, comentarios, resúmenes, campos) pasa por redactar."""
    if isinstance(v, str):
        return redactar(v)[0]
    if isinstance(v, dict):
        return {k: _redactar_valores(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_redactar_valores(x) for x in v]
    return v


def _sin_secretos(datos: bytes) -> bytes:
    """SEC-03: un adjunto de texto (UTF-8, sin NUL) sale con los secretos redactados. Los binarios (capturas) pasan tal cual."""
    if b"\x00" in datos:
        return datos
    try:
        texto = datos.decode("utf-8")
    except UnicodeDecodeError:
        return datos
    nuevo = redactar(texto)[0]
    return nuevo.encode("utf-8") if nuevo != texto else datos


def pedir(metodo: str, ruta: str, cuerpo: object | None = None, datos: bytes | None = None,
          headers: dict | None = None) -> object:
    """Un request a Jira. Devuelve el JSON (o None si viene vacío). Error HTTP → TakoError de una línea."""
    base, auth = _cred()
    h = {"Authorization": f"Basic {auth}", "Accept": "application/json"}
    if cuerpo is not None:
        datos = json.dumps(_redactar_valores(cuerpo)).encode("utf-8")
        h["Content-Type"] = "application/json"
    h.update(headers or {})
    req = urllib.request.Request(base + ruta, data=datos, headers=h, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            texto = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        pista = " `tako jira campos TIPO` lista campos, tipos y valores válidos." if e.code == 400 else ""
        raise JiraError(f"jira {metodo} {ruta.split('?')[0]} → {e.code}: {_motivo(e).rstrip('.')}.{pista}", e.code) from None
    except urllib.error.URLError as e:
        raise JiraError(f"jira no responde ({e.reason}): revisá JIRA_URL y la red.") from None
    except (OSError, http.client.HTTPException, ValueError) as e:  # corte a mitad de la lectura, timeout, URL rota
        raise JiraError(f"jira no responde ({type(e).__name__}): revisá JIRA_URL y la red.") from None
    try:
        return json.loads(texto) if texto.strip() else None
    except ValueError:  # un proxy o un portal de login contesta 200 con HTML
        raise JiraError(f"jira {metodo} {ruta.split('?')[0]} no devolvió JSON: revisá JIRA_URL y la red.") from None


def _es_transitorio(e: JiraError) -> bool:
    """Jira no está (red, 5xx) o no deja entrar ahora (credenciales, límite): no es culpa del dato."""
    return e.status == 0 or e.status >= 500 or e.status in REINTENTABLES


def _motivo(e: urllib.error.HTTPError) -> str:
    try:
        d = json.loads(e.read().decode("utf-8"))
        partes = list(d.get("errorMessages") or []) + [f"{k}: {v}" for k, v in (d.get("errors") or {}).items()]
        return "; ".join(partes) or e.reason
    except Exception:
        return str(e.reason)


# ---------- campos ----------

_CAMPOS: dict[str, dict] = {}


def _catalogo() -> dict[str, dict]:
    """nombre en minúscula e id → definición del campo. Una llamada por proceso."""
    if not _CAMPOS:
        for f in pedir("GET", "/rest/api/2/field") or []:
            _CAMPOS[f["id"].lower()] = f
            _CAMPOS.setdefault(f["name"].lower(), f)
    return _CAMPOS


def _campo(nombre: str) -> dict:
    f = _catalogo().get(nombre.strip().lower())
    if not f:
        raise TakoError(f"campo desconocido ({nombre}): `tako jira campos TIPO` lista los válidos.")
    return f


def valor_api(f: dict, valor: str) -> object:
    """Texto del usuario → forma que espera Jira según el schema del campo."""
    schema = f.get("schema") or {}
    tipo, items = schema.get("type"), schema.get("items")
    if valor == "":
        return None
    if tipo == "issuelink" or schema.get("system") == "parent" or f.get("key") == "parent":
        return {"key": valor}  # J1: parent como string da 400
    if tipo == "number":
        return float(valor)
    if tipo == "option-with-child":
        padre, _, hijo = (p.strip() for p in valor.partition(">"))
        return {"value": padre} | ({"child": {"value": hijo}} if hijo else {})
    if tipo == "option":
        return {"value": valor}
    if tipo in ("priority", "status", "resolution"):
        return {"name": valor}
    if tipo == "user":
        return {"accountId": valor}
    if tipo == "array":
        partes = [p.strip() for p in valor.split(",") if p.strip()]
        if items == "option":
            return [{"value": p} for p in partes]
        if items in ("version", "component"):
            return [{"name": p} for p in partes]
        return partes
    return valor


def armar_campos(pares: list[str]) -> dict:
    salida: dict = {}
    for par in pares:
        if "=" not in par:
            raise TakoError(f'campo mal escrito ({par}): usá --campo "Nombre=valor".')
        nombre, valor = par.split("=", 1)
        f = _campo(nombre)
        salida[f["id"]] = valor_api(f, valor.strip())
    return salida


def _texto_valor(v: object) -> str:
    if v is None:
        return ""
    if isinstance(v, dict):
        return str(v.get("value") or v.get("name") or v.get("displayName") or v.get("key") or "")
    if isinstance(v, list):
        return ", ".join(t for t in (_texto_valor(x) for x in v) if t)
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


# ---------- acciones (las usa el CLI y cualquier módulo de takolib) ----------

def crear(proyecto: str, tipo: str, resumen: str, padre: str | None = None,
          desc: str | None = None, campos: dict | None = None, op: str | None = None) -> str:
    fields = {"project": {"key": proyecto}, "issuetype": {"name": tipo}, "summary": resumen}
    if padre:
        fields["parent"] = {"key": padre}
    if desc:
        fields["description"] = desc
    fields.update(campos or {})
    cuerpo: dict = {"fields": fields}
    if op:  # propiedad invisible en la pantalla: reconoce el issue si se pierde la respuesta de esta llamada
        cuerpo["properties"] = [{"key": PROPIEDAD_OP, "value": {"id": op}}]
    return str(pedir("POST", "/rest/api/2/issue", cuerpo)["key"])


def editar(key: str, campos: dict) -> None:
    pedir("PUT", f"/rest/api/2/issue/{key}", {"fields": campos})


CADENA = ["sin planificar", "planificado", "en curso", "completado"]  # workflow lineal de PM


def transicionar(key: str, destino: str, cadena: list[str] = CADENA) -> str:
    """Pasa al estado `destino` (nombre del estado, sin importar mayúsculas). Ya está ahí → no hace nada.
    Sin transición directa avanza por la cadena Sin Planificar → Planificado → En curso → Completado, un paso por vez.
    cadena: la misma, con los nombres (en minúscula) de un proyecto que no tiene esos estados."""
    d = destino.lower()
    for _ in range(8):  # tope: no ciclar
        actual = pedir("GET", f"/rest/api/2/issue/{key}?fields=status")["fields"]["status"]["name"]
        if actual.lower() == d:
            return actual
        trans = pedir("GET", f"/rest/api/2/issue/{key}/transitions")["transitions"]
        por_nombre = {t["to"]["name"].lower(): t for t in trans}
        paso = por_nombre.get(d)
        if not paso and d in cadena:
            i, ia = cadena.index(d), (cadena.index(actual.lower()) if actual.lower() in cadena else None)
            if ia is not None and ia < i:
                paso = por_nombre.get(cadena[ia + 1])
            elif ia is None:  # Bloqueado / Re-Open: volver a la cadena y seguir
                paso = next((por_nombre[c] for c in cadena[:i + 1] if c in por_nombre), None)
        if not paso:
            break
        pedir("POST", f"/rest/api/2/issue/{key}/transitions", {"transition": {"id": paso["id"]}})
    posibles = ", ".join(t["to"]["name"] for t in trans) or "ninguno"
    raise TakoError(f"{key} no puede pasar de {actual} a {destino}. Desde ahí: {posibles}. {_causa(key)}")


def _causa(key: str) -> str:
    """J2: la causa que se puede probar (subtareas abiertas); si no, "no sé". Nunca manda a tocar el workflow."""
    try:
        subs = (pedir("GET", f"/rest/api/2/issue/{key}?fields=subtasks") or {})["fields"].get("subtasks") or []
    except Exception:
        subs = []
    abiertas = [f"{s['key']} ({s['fields']['status']['name']})" for s in subs
                if (s["fields"]["status"].get("statusCategory") or {}).get("key") != "done"]
    if abiertas:
        return f"Causa probable: subtareas abiertas {', '.join(abiertas)}; cerralas primero."
    return "No sé por qué: no hay subtareas abiertas. Mirá las condiciones de la transición en Jira."


def desvincular(a: str, b: str) -> int:
    links = (pedir("GET", f"/rest/api/2/issue/{a}?fields=issuelinks") or {})["fields"].get("issuelinks") or []
    ids = [l["id"] for l in links if b in ((l.get("inwardIssue") or {}).get("key"), (l.get("outwardIssue") or {}).get("key"))]
    if not ids:
        raise TakoError(f"{a} y {b} no están vinculados.")
    for id_ in ids:
        pedir("DELETE", f"/rest/api/2/issueLink/{id_}")
    return len(ids)


def cuenta(quien: str) -> str:
    """yo | email | accountId → accountId."""
    if quien == "yo":
        return pedir("GET", "/rest/api/2/myself")["accountId"]
    if "@" in quien:
        q = urllib.parse.urlencode({"query": quien})
        res = pedir("GET", f"/rest/api/2/user/search?{q}") or []
        if not res:
            raise TakoError(f"no hay usuario de Jira con {quien}.")
        return res[0]["accountId"]
    return quien


def asignar(key: str, quien: str) -> None:
    pedir("PUT", f"/rest/api/2/issue/{key}/assignee", {"accountId": cuenta(quien)})


def borrar(key: str) -> None:
    try:
        pedir("DELETE", f"/rest/api/2/issue/{key}?deleteSubtasks=false")
    except JiraError as e:
        if e.status in (401, 403):
            raise TakoError(f"sin permiso para borrar {key}: pasalo a Useless con un label (`tako jira estado {key} Useless`).") from None
        raise


def cambiar_tipo(key: str, tipo: str) -> None:
    try:
        editar(key, {"issuetype": {"name": tipo}})
    except JiraError as e:
        raise TakoError(f"Jira no deja cambiar el tipo de {key} por API ({e.status}): en la UI, ··· → Mover.") from None


def jql_de(texto: str, padre: str | None = None, abiertos: bool = False) -> str:
    """J10: texto libre → text ~ "…"; --padre y --abiertos se suman con AND."""
    partes = []
    if texto:
        es_jql = re.search(r"\s(=|!=|~|in|not in|is|>|<)\s|\border by\b", texto, re.IGNORECASE)
        partes.append(texto if es_jql else 'text ~ "{}"'.format(texto.replace('"', '\\"')))
    if padre:
        partes.append(f"parent = {padre}")
    if abiertos:
        partes.append("statusCategory != Done")
    if not partes:
        raise TakoError('falta "JQL" o texto, --padre o --abiertos.')
    return " AND ".join(f"({p})" if " order by " not in p.lower() else p for p in partes)


def vincular(origen: str, destino: str, tipo: str = "Relates") -> None:
    """origen → destino con la frase outward del tipo (Blocks: origen blocks destino).
    Jira los nombra al revés: el inwardIssue es el que lleva la frase outward."""
    pedir("POST", "/rest/api/2/issueLink",
          {"type": {"name": tipo}, "inwardIssue": {"key": origen}, "outwardIssue": {"key": destino}})


def etiquetar(key: str, agregar: list[str], quitar: list[str]) -> None:
    """Suma y saca labels sin tocar las que puso una persona."""
    ops = [{"add": x} for x in agregar] + [{"remove": x} for x in quitar]
    if ops:
        pedir("PUT", f"/rest/api/2/issue/{key}", {"update": {"labels": ops}})


def borrar_adjunto(id_: str) -> None:
    pedir("DELETE", f"/rest/api/2/attachment/{id_}")


def comentar(key: str, texto: str) -> str:
    return str(pedir("POST", f"/rest/api/2/issue/{key}/comment", {"body": texto})["id"])


def comentarios(key: str, ultimos: int = 10) -> list[dict]:
    d = pedir("GET", f"/rest/api/2/issue/{key}/comment?orderBy=-created&maxResults={ultimos}")
    return [{"autor": c["author"]["displayName"], "fecha": c["created"][:16], "texto": c["body"]}
            for c in reversed(d.get("comments", []))]


def adjuntar(key: str, archivos: list[str]) -> list[str]:
    limite = "tako" + uuid.uuid4().hex
    cuerpo = b""
    for ruta in archivos:
        p = Path(ruta)
        if not p.is_file():
            raise TakoError(f"no existe el archivo {ruta}.")
        tipo = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        cuerpo += (f"--{limite}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{p.name}\"\r\n"
                   f"Content-Type: {tipo}\r\n\r\n").encode() + _sin_secretos(p.read_bytes()) + b"\r\n"
    cuerpo += f"--{limite}--\r\n".encode()
    d = pedir("POST", f"/rest/api/2/issue/{key}/attachments", datos=cuerpo,
              headers={"Content-Type": f"multipart/form-data; boundary={limite}", "X-Atlassian-Token": "no-check"})
    return [a["filename"] for a in d or []]


class Pagina(list):
    """Issues de una búsqueda. Es una lista para quien ya usa buscar(); además sabe si quedó algo sin leer."""

    def __init__(self, issues=(), siguiente: str | None = None, completa: bool = True) -> None:
        super().__init__(issues)
        self.siguiente, self.completa, self.paginas = siguiente, completa, 1


def _pagina(jql: str, maximo: int, campos: str, token: str | None = None) -> Pagina:
    q = urllib.parse.urlencode({"jql": jql, "maxResults": maximo, "fields": campos} | ({"nextPageToken": token} if token else {}))
    d = pedir("GET", f"/rest/api/2/search/jql?{q}")
    siguiente = None if d.get("isLast") else d.get("nextPageToken")
    return Pagina(d.get("issues", []), siguiente, completa=bool(siguiente) or d.get("isLast") is not False)


def buscar(jql: str, maximo: int = 50, campos: str = "summary,issuetype,status,parent") -> list[dict]:
    """Una sola página: los primeros `maximo`. Si un resultado cortado cambia una decisión, va buscar_todo()."""
    return _pagina(jql, maximo, campos)


def buscar_todo(jql: str, campos: str = "summary,issuetype,status,parent", tope: int = 5000) -> Pagina:
    """Todas las páginas. Si una falla levanta: un resultado a medias no puede pasar por completo.
    `.completa` es False si cortó por el tope o porque Jira repitió el token (seguir sería un ciclo)."""
    todo, vistos, tokens = Pagina(), set(), set()
    todo.paginas = 0
    pag = buscar(jql, 100, campos)
    while True:
        todo.paginas += 1
        for i in pag or []:  # una edición durante la lectura puede correr un issue a la página siguiente
            if i.get("key") not in vistos:
                vistos.add(i.get("key"))
                todo.append(i)
        token = getattr(pag, "siguiente", None)
        if len(todo) >= tope or not token or token in tokens:
            todo.completa = not token and getattr(pag, "completa", True) and len(todo) <= tope
            del todo[tope:]
            return todo
        tokens.add(token)
        pag = _pagina(jql, 100, campos, token)


def ver(key: str) -> dict:
    """Issue resumido: solo campos con valor, con su nombre visible. Pensado para contexto de un oficio."""
    d = pedir("GET", f"/rest/api/2/issue/{key}?fields=*all")
    f = d["fields"]
    nombres = {c["id"]: c["name"] for c in _catalogo().values()}
    ignorar = {"summary", "issuetype", "status", "parent", "issuelinks", "comment", "attachment", "subtasks",
               "project", "watches", "votes", "worklog", "timetracking", "aggregateprogress", "progress",
               "lastViewed", "statuscategorychangedate", "statusCategory", "customfield_10000", "customfield_10019", "creator",
               "reporter", "updated", "workratio", "issuerestriction", "thumbnail"}
    campos = {nombres.get(k, k): _texto_valor(v) for k, v in f.items()
              if k not in ignorar and _texto_valor(v) not in ("", "0", "0.0")}
    vinculos = []
    for l in f.get("issuelinks", []):
        otro, frase = (l["outwardIssue"], l["type"]["outward"]) if "outwardIssue" in l else (l["inwardIssue"], l["type"]["inward"])
        vinculos.append(f"{frase} {otro['key']} [{otro['fields']['issuetype']['name']}] {otro['fields']['summary']}")
    hijos = [f"{h['key']} [{h['fields']['issuetype']['name']}] {h['fields']['status']['name']} · {h['fields']['summary']}"
             for h in buscar(f"parent = {key}", 100)]
    return {
        "key": d["key"], "tipo": f["issuetype"]["name"], "estado": f["status"]["name"], "resumen": f["summary"],
        "padre": (f.get("parent") or {}).get("key"), "campos": campos, "vinculos": vinculos, "hijos": hijos,
        "adjuntos": [a["filename"] for a in f.get("attachment", [])],
        "comentarios": [f"{c['author']['displayName']} {c['created'][:16]}: {c['body']}"
                        for c in (f.get("comment") or {}).get("comments", [])[-5:]],
    }


def campos_de(proyecto: str, tipo: str) -> list[dict]:
    tipos = pedir("GET", f"/rest/api/2/issue/createmeta/{proyecto}/issuetypes")
    lista = tipos.get("issueTypes") or tipos.get("values") or []
    match = [t for t in lista if t["name"].lower() == tipo.lower()]
    if not match:
        raise TakoError(f"tipo {tipo} no existe en {proyecto}: {', '.join(t['name'] for t in lista)}.")
    return _campos_por_id(proyecto, match[0]["id"])


def _campos_por_id(proyecto: str, id_: str) -> list[dict]:
    """Campos de la pantalla de alta de un tipo. `defecto`: Jira lo completa solo si no se manda."""
    crudos: list[dict] = []
    while True:
        desde = f"&startAt={len(crudos)}" if crudos else ""
        d = pedir("GET", f"/rest/api/2/issue/createmeta/{proyecto}/issuetypes/{id_}?maxResults=100{desde}")
        tanda = d.get("fields") or d.get("values") or []
        crudos += tanda
        if not tanda or len(crudos) >= int(d.get("total") or 0):
            break
    return [{"nombre": c["name"], "id": c["fieldId"], "obligatorio": c.get("required", False),
             "valores": [v.get("value") or v.get("name") for v in c.get("allowedValues") or []
                         if c["fieldId"] not in ("project", "issuetype")],
             "defecto": bool(c.get("hasDefaultValue"))}
            for c in crudos]


# ---------- cola y envío (Tako → Jira) ----------
# L0.jira = {"key": "PM-n" del Expediente, "feature": "PM-n" del Feature padre}. TK-DEL-0002 los lee.
# delivery/jira-cola.json = {"TK-DEL-0001": {"cambios": n, "error": "motivo" (solo si Jira rechazó los datos)},
#   "feature:Gasto": {"feature": "Gasto", "error": "motivo" (solo si Jira rechazó el alta)}}.
# La alta de un flujo no es un expediente: el loop de enviar la salta.
# L0.jira.foto = {campo: texto} lo último que se mandó a Jira; el envío solo manda lo que difiere (DEC-02).
# La foto vive en el L0 y no en la cola porque la entrada se borra al enviar. TK-DEL-0002 la usa al bajar.

ESTADO_JIRA = {"nueva": "Sin planificar", "definiendo": "Planificado", "planeada": "Planificado",
               "en_curso": "En curso", "verificando": "En curso", "bloqueada": "Bloqueado",
               "pendiente_despliegue": "En curso",  # L8: + asignado al usuario y label pendiente-despliegue
               "hecha": "Completado", "abandonada": "Useless"}
ESFUERZO = {"trivial": 1, "chica": 2, "estandar": 3, "grande": 5}
CATEGORIA = {"add-feature": "Funcionalidad", "build-mvp": "Funcionalidad", "definir-solo": "Funcionalidad",
             "change-feature": "Change Order", "refine-code": "Refactor", "fix-defect": "Fix"}
REINTENTABLES = (401, 403, 408, 429)  # credenciales o límite: no es culpa del dato


def proyecto_jira(ctx: Ctx) -> str | None:
    """Proyecto si hay las tres variables JIRA_* y jira.proyecto; si no, None (Tako igual que hoy)."""
    if not all(os.environ.get(v) for v in ("JIRA_URL", "JIRA_EMAIL", "JIRA_API_TOKEN")):
        return None
    try:
        cfg = cargar_json(ctx.home / "config.json")
        p = str(cfg["jira"]["proyecto"] or "").strip()
        return None if p in ("", SIN_JIRA) else p
    except Exception:
        return None


SIN_JIRA = "-"  # hasta 0.3.2 significaba "este repo no usa Jira". Ya no se acepta; se reconoce en configuraciones viejas
VARIABLES = ("JIRA_URL", "JIRA_EMAIL", "JIRA_API_TOKEN")


def falta_config(ctx: Ctx) -> str | None:
    """Qué le tiene que preguntar Control al usuario para que Jira funcione. None = nada. Un "-" heredado es sin proyecto."""
    try:
        p = str(((cargar_json(ctx.home / "config.json") or {}).get("jira") or {}).get("proyecto") or "").strip()
    except Exception:
        p = ""
    faltan = [v for v in VARIABLES if not os.environ.get(v)]
    partes = []
    if p in ("", SIN_JIRA):
        partes.append("falta el proyecto Jira de este repo: preguntale al usuario la clave (ej. PM) y corré "
                      "`tako jira proyecto CLAVE` (Jira es obligatorio)")
    if faltan:
        partes.append(f"faltan credenciales de Jira ({', '.join(faltan)}): pedile al usuario que las cargue él "
                      f"en su usuario ({COMO_CARGAR}; el token nunca se pega en el chat ni va a delivery/) y abra una sesión nueva")
    return ("Jira sin configurar: " + "; ".join(partes) + ".") if partes else None


def fijar_proyecto(ctx: Ctx, clave: str | None) -> str:
    cfg_path = ctx.home / "config.json"
    cfg = cargar_json(cfg_path) if cfg_path.is_file() else {}
    jcfg = dict(cfg.get("jira") or {})
    if clave is None:
        actual = str(jcfg.get("proyecto") or "").strip()
        return f"jira.proyecto = {'(sin definir)' if actual in ('', SIN_JIRA) else actual}"
    clave = clave.strip().upper()
    if clave == SIN_JIRA:
        raise TakoError('en 0.4 Jira es obligatorio y "-" ya no vale: corré `tako jira proyecto CLAVE` con la clave del proyecto '
                        "(ej. PM) y cargá JIRA_URL, JIRA_EMAIL y JIRA_API_TOKEN en tu usuario.")
    if not re.fullmatch(r"[A-Z][A-Z0-9_]+", clave):
        raise TakoError(f"clave de proyecto inválida ({clave}): letras mayúsculas y números, ej. PM.")
    if all(os.environ.get(v) for v in VARIABLES):
        pedir("GET", f"/rest/api/2/project/{clave}")  # 404 → error de una línea: la clave no existe
    if jcfg.get("proyecto") != clave:
        jcfg.pop("mapeo", None)  # los tipos eran de otro proyecto
    jcfg["proyecto"] = clave
    guardar_json(cfg_path, cfg | {"jira": jcfg})
    from takolib import store
    store.escribir_gitignore(ctx)  # un "-" heredado versionaba los expedientes; con Jira, no
    falta = falta_config(ctx)
    return f"jira.proyecto = {clave}" + (f". {falta}" if falta else "")


# ---------- proyecto que no tiene los tipos o estados de Tako ----------
# DP-11: no se crean tipos en Jira. config.jira.mapeo = {tipo de Tako: {"tipo": el que existe, "label": etiqueta}}.
# config.jira.etiquetas = [...]: van en todo issue que crea Tako (así se borran en bloque los datos de prueba).
# config.jira.esquema = {"proyecto", "respaldos": {tipo: {estado de Tako en minúscula: estado real}},
#   "omitidos": {tipo: [campo que la pantalla no tiene | "Campo=opción"]}}. Solo lo que falta: con todo presente queda
#   vacío y nada cambia. Lleva el proyecto adentro para que no valga al cambiar de proyecto.

NECESARIOS = ("Epic", "Expediente", "Subtask", "Requirement", "Decision", "Test")  # los que crea el sync
TIPOS_TAKO = NECESARIOS + ("Defect",)  # Defect lo crea una persona; Tako lo cierra y lo mira en las reglas
NOMBRES_EPIC = ("epic", "épica", "epica", "flujo de trabajo")
_SIMPLES = ("tarea", "task", "historia", "story")
_DE_ERROR = ("error", "bug", "defecto")
_QUE_NIVEL = {1: "los Epics", 0: "un tipo estándar (Tarea)", -1: "las subtareas"}

_CURSO = ("en curso", "in progress", "en progreso")
_INICIO = ("por hacer", "tareas por hacer", "to do", "backlog")
_FIN = ("listo", "finalizado", "finalizada", "hecho", "done", "cerrado", "closed")
RESPALDO = {  # estado de Tako → (categorías de Jira, nombres preferidos). Primero el nombre, después la categoría.
    "sin planificar": (("new", "indeterminate"), _INICIO), "planificado": (("new", "indeterminate"), _INICIO),
    "en curso": (("indeterminate",), _CURSO), "bloqueado": (("indeterminate",), _CURSO),
    "re-open": (("indeterminate", "new"), _CURSO), "fail": (("indeterminate",), _CURSO),  # un Test que falla no queda cerrado
    "completado": (("done",), _FIN), "useless": (("done",), ("cancelado", "cancelada", "descartado") + _FIN)}
OPCIONALES = ("bloqueado", "useless", "re-open", "fail")  # fuera del camino normal: sin ellos se trabaja igual
USA_ESTADOS = {"Epic": (), "Expediente": tuple(dict.fromkeys(ESTADO_JIRA.values())), "Subtask": ("Planificado", "En curso", "Completado"),
               "Requirement": ("Sin planificar", "Planificado", "En curso", "Bloqueado", "Completado"),
               "Decision": ("Completado",), "Test": ("En curso", "Completado", "Re-Open", "Fail"), "Defect": ("Completado",)}
AC = "Criterios de aceptación"
MANDA = {"Epic": (), "Expediente": ("description", "labels", "Tokens Invertidos", "Esfuerzo", "Categoría"),
         "Subtask": ("description",), "Requirement": ("description", AC), "Decision": ("description",), "Test": ("description",)}
# Los que van siempre en el alta. Esfuerzo y Categoría no: un expediente nuevo todavía no los tiene.
LLENA = {"Epic": (), "Expediente": ("description", "tokens invertidos"), "Subtask": ("description", "parent"),
         "Requirement": ("description", AC.lower()), "Decision": ("description",), "Test": ("description",)}


def _jira_cfg(ctx: Ctx | None) -> dict:
    j = _config(ctx).get("jira") if ctx else None
    return j if isinstance(j, dict) else {}


def _guardar_jira(ctx: Ctx, **claves) -> None:
    guardar_json(ctx.home / "config.json", _config(ctx) | {"jira": _jira_cfg(ctx) | claves})


def _etiqueta_ok(x: object) -> bool:
    return isinstance(x, str) and bool(re.fullmatch(r"[^\s\",]+", x))  # Jira rechaza espacios; la coma separa en --campo


def _mapeo(ctx: Ctx | None) -> dict[str, dict]:
    """Solo las entradas bien formadas. Las otras las informa verificar()."""
    crudo = _jira_cfg(ctx).get("mapeo")
    return {t: {"tipo": m["tipo"], "label": m["label"]} for t, m in (crudo.items() if isinstance(crudo, dict) else ())
            if t in TIPOS_TAKO and isinstance(m, dict) and isinstance(m.get("tipo"), str) and _etiqueta_ok(m.get("label"))}


def _real(ctx: Ctx | None, tipo: str) -> tuple[str, list[str]]:
    """Tipo de Tako → (tipo que existe en el proyecto, etiqueta que lo distingue). Sin mapeo, el mismo y ninguna."""
    m = _mapeo(ctx).get(tipo)
    return (m["tipo"], [m["label"]]) if m else (tipo, [])


def _fijas(ctx: Ctx | None) -> list[str]:
    crudo = _jira_cfg(ctx).get("etiquetas")
    return [x for x in crudo if _etiqueta_ok(x)] if isinstance(crudo, list) else []


def _protegidas(ctx: Ctx | None) -> set[str]:
    """Etiquetas que identifican a un issue como de Tako: sin ellas las búsquedas dejan de encontrarlo."""
    return set(_fijas(ctx)) | {m["label"] for m in _mapeo(ctx).values()}


def jql_tipo(ctx: Ctx, tipo: str, comillas: bool = False) -> str:
    """Condición JQL de un tipo de Tako en este proyecto."""
    real, labels = _real(ctx, tipo)
    if labels:
        return f'issuetype = "{real}" AND labels = "{labels[0]}"'
    return f'issuetype = "{tipo}"' if comillas else f"issuetype = {tipo}"


def es_tipo(ctx: Ctx, key: str, visto: str | None, tipo: str) -> bool:
    """¿El issue `key`, que en Jira se ve como `visto`, es de este tipo de Tako? Con mapeo mira sus etiquetas (un GET)."""
    real, labels = _real(ctx, tipo)
    if visto != real or not labels:
        return visto == real
    return labels[0] in _labels_de(key)


def _labels_de(key: str) -> list[str]:
    return (pedir("GET", f"/rest/api/2/issue/{key}?fields=labels") or {})["fields"].get("labels") or []


PROPIEDAD_OP = "tako.op"
ESPERA_INDICE_S = 20  # la búsqueda de Jira ve un issue nuevo con demora: antes de eso, «no está» no prueba nada


def _op(ctx: Ctx, proyecto: str, clave: str) -> str:
    return hashlib.sha256(f"{_config(ctx).get('id') or ctx.project}|{proyecto}|{clave}".encode("utf-8")).hexdigest()[:20]


def _exigir_propio(ctx: Ctx, proyecto: str, key: str, clave: str) -> None:
    """Un Expediente con nuestro ID puede ser de otro repo que comparte proyecto y prefijo: adoptarlo pisaría su trabajo.
    El mismo repo clonado en otra máquina tiene la misma identidad y sí lo adopta; uno sin marca es anterior a 0.4."""
    try:
        valor = (pedir("GET", f"/rest/api/2/issue/{key}/properties/{PROPIEDAD_OP}") or {}).get("value") or {}
    except JiraError as e:
        if e.status == 404:
            return
        raise
    if valor.get("id") not in (None, _op(ctx, proyecto, clave)):
        raise TakoError(f"{clave} ya existe en Jira ({key}) y es de otro repo que usa el mismo prefijo. Elegí otro para este: "
                        "`tako init --jira CLAVE --prefijo P`.")


def _crear_una_vez(ctx: Ctx, proyecto: str, reg: dict, guardar, clave: str, tipo: str, resumen: str, padre: str | None = None,
                   desc: str | None = None, campos: dict | None = None) -> str:
    """Crear sin duplicar aunque se pierda la respuesta o se corte el proceso.

    `reg` es el registro durable de este issue. Antes del POST se guarda ahí la intención; si en el próximo envío sigue,
    no se sabe si Jira lo creó: se busca por la propiedad de la operación, dándole tiempo al índice, y recién entonces se
    crea de nuevo. La operación sale de la identidad del repo y del lugar del issue, no del momento."""
    op = _op(ctx, proyecto, clave)
    if reg.get("intento"):
        hallado = _reencontrar(ctx, proyecto, tipo, op, str(reg["intento"]))
        if hallado:
            reg.pop("intento")
            return hallado
    reg["intento"] = ahora()
    guardar()
    try:
        key = _alta(ctx, proyecto, tipo, resumen, padre, desc, campos, op)
    except JiraError as e:
        if 0 < e.status < 500 and e.status != 408:  # Jira contestó que no: con certeza no lo creó
            reg.pop("intento", None)
            guardar()
        raise
    reg.pop("intento", None)
    return key


def _reencontrar(ctx: Ctx, proyecto: str, tipo: str, op: str, intento: str) -> str | None:
    desde = parse_iso(intento)
    while True:
        edad = (datetime.now(timezone.utc) - desde).total_seconds()
        q = urllib.parse.urlencode({
            "jql": f'project = {proyecto} AND {jql_tipo(ctx, tipo)} AND creator = currentUser() AND created >= "-{int(edad // 60) + 3}m" ORDER BY created DESC',
            "maxResults": 100, "fields": "summary", "properties": PROPIEDAD_OP})
        for i in (pedir("GET", f"/rest/api/2/search/jql?{q}") or {}).get("issues") or []:
            if (((i.get("properties") or {}).get(PROPIEDAD_OP)) or {}).get("id") == op:
                return str(i["key"])
        if edad >= ESPERA_INDICE_S:
            return None
        time.sleep(2)


def _comentar_una_vez(key: str, texto: str, reg: dict, guardar, marca: str) -> None:
    """Igual que crear: con una intención pendiente, primero mira si el comentario ya está."""
    if reg.get(marca) and any(c.get("texto", "").strip() == redactar(texto)[0].strip() for c in comentarios(key, 10)):
        reg.pop(marca)
        return
    reg[marca] = ahora()
    guardar()
    comentar(key, texto)
    reg.pop(marca, None)


def _alta(ctx: Ctx, proyecto: str, tipo: str, resumen: str, padre: str | None = None,
          desc: str | None = None, campos: dict | None = None, op: str | None = None) -> str:
    """crear() con el tipo real del proyecto, su etiqueta y las fijas. Todo issue que crea Tako pasa por acá."""
    real, labels = _real(ctx, tipo)
    labels = labels + _fijas(ctx)
    if labels:
        campos = dict(campos or {})
        campos["labels"] = list(dict.fromkeys((campos.get("labels") or []) + labels))
    return crear(proyecto, real, resumen, padre, desc, campos, op) if op else crear(proyecto, real, resumen, padre, desc, campos)


def _conservar(ctx: Ctx | None, key: str, payload: dict) -> dict:
    """Un PUT de labels reemplaza la lista entera: vuelve a sumar las de Tako que el issue ya tenía."""
    if "labels" in payload and (protegidas := _protegidas(ctx)):
        payload["labels"] = list(dict.fromkeys((payload["labels"] or []) + [x for x in _labels_de(key) if x in protegidas]))
    return payload


def _esquema_cfg(ctx: Ctx | None, que: str) -> dict:
    j = _jira_cfg(ctx)
    e = j.get("esquema")
    if not isinstance(e, dict) or e.get("proyecto") != j.get("proyecto") or not isinstance(e.get(que), dict):
        return {}
    return e[que]


def _estado_real(ctx: Ctx | None, tipo: str, estado: str) -> str:
    return (_esquema_cfg(ctx, "respaldos").get(tipo) or {}).get(estado.lower(), estado)


def _mover(ctx: Ctx, tipo: str, key: str, estado: str) -> str:
    """transicionar() con los estados que tiene el proyecto. Devuelve el nombre de Tako, que es el que guarda L0."""
    real, cadena = _estado_real(ctx, tipo, estado), list(dict.fromkeys(_estado_real(ctx, tipo, c).lower() for c in CADENA))
    final = transicionar(key, real) if cadena == CADENA else transicionar(key, real, cadena)
    return final if real == estado else estado


def _recortar(ctx: Ctx, tipo: str, campos: dict) -> dict:
    """Saca lo que la pantalla del proyecto no acepta (Jira rechazaría el issue entero). Nada se pierde: todo viaja en
    tako-l0.json y los criterios de aceptación pasan a la descripción."""
    fuera = _esquema_cfg(ctx, "omitidos").get(tipo) or []
    salida = {k: v for k, v in campos.items() if k not in fuera and f"{k}={v}" not in fuera}
    if AC in campos and AC not in salida and "description" in salida:
        salida["description"] += f"\n\n{AC}:\n{campos[AC]}"
    return salida


def _nivel(t: dict) -> int:
    """-1 subtarea, 0 estándar, 1 Epic. El nombre solo decide si Jira no informa el nivel."""
    if t.get("subtask") or t.get("hierarchyLevel") == -1:
        return -1
    if isinstance(t.get("hierarchyLevel"), int):
        return t["hierarchyLevel"]
    return 1 if str(t.get("name")).lower() in NOMBRES_EPIC else 0


def _nivel_de(tipo: str) -> int:
    return {"Epic": 1, "Subtask": -1}.get(tipo, 0)


def proponer_mapeo(tipos_del_proyecto: list[dict]) -> dict:
    """Tipos de Tako que faltan → {"tipo", "label"} sobre uno existente del mismo nivel. Si no hay, queda afuera.
    Nunca usa otro tipo de Tako: sus búsquedas, que van sin etiqueta, mezclarían los dos."""
    nombres = {t["name"] for t in tipos_del_proyecto}
    salida = {}
    for tipo in TIPOS_TAKO:
        if tipo in nombres:
            continue
        gusto = NOMBRES_EPIC if tipo == "Epic" else (_DE_ERROR + _SIMPLES if tipo == "Defect" else _SIMPLES)

        def orden(n: str) -> tuple:
            return (gusto.index(n.lower()) if n.lower() in gusto else 90 + (n.lower() in _DE_ERROR), n.lower(), n)

        candidatos = [t["name"] for t in tipos_del_proyecto if _nivel(t) == _nivel_de(tipo) and t["name"] not in TIPOS_TAKO]
        if candidatos:
            salida[tipo] = {"tipo": min(candidatos, key=orden), "label": f"tako-{tipo.lower()}"}
    return salida


def _tipos_de(proyecto: str) -> list[dict]:
    return (pedir("GET", f"/rest/api/2/project/{proyecto}") or {}).get("issueTypes") or []


def aplicar_mapeo(ctx: Ctx, mapeo: dict) -> dict:
    """Valida contra los tipos del proyecto y reemplaza config.jira.mapeo. Guarda también el esquema, porque el tipo real
    suele tener otros estados y otros campos. Solo lectura en Jira."""
    proyecto = _proyecto_cfg(ctx)
    if not isinstance(mapeo, dict):
        raise TakoError("el mapeo de Jira tiene que ser un objeto {tipo de Tako: {tipo, label}}.")
    tipos = _tipos_de(proyecto)
    reales = {t["name"].lower(): t for t in tipos}
    limpio: dict[str, dict] = {}
    for t, m in mapeo.items():
        if t not in TIPOS_TAKO:
            raise TakoError(f"mapeo de Jira: {t} no es un tipo de Tako ({', '.join(TIPOS_TAKO)}).")
        if not isinstance(m, dict) or not isinstance(m.get("tipo"), str) or not _etiqueta_ok(m.get("label")):
            raise TakoError(f'mapeo de Jira: {t} pide {{"tipo": "…", "label": "…"}}, con una etiqueta sin espacios ni comas.')
        real = reales.get(m["tipo"].lower())
        if not real:
            raise TakoError(f"mapeo de Jira: {t} → {m['tipo']}, que no existe en {proyecto}: {', '.join(x['name'] for x in tipos)}.")
        if _nivel(real) != _nivel_de(t):
            raise TakoError(f"mapeo de Jira: {t} → {real['name']} no respeta la jerarquía (subtarea, tarea o Epic).")
        if real["name"] in TIPOS_TAKO and real["name"] != t:
            raise TakoError(f"mapeo de Jira: {t} → {real['name']}, que ya es otro tipo de Tako: se mezclarían.")
        if m["label"].lower() in {x["label"].lower() for x in limpio.values()}:
            raise TakoError(f"mapeo de Jira: la etiqueta {m['label']} está repetida; cada tipo necesita la suya.")
        limpio[t] = {"tipo": real["name"], "label": m["label"]}
    e = _leer_esquema(proyecto, tipos, limpio, _fijas(ctx))
    _guardar_jira(ctx, mapeo=limpio, esquema=_esquema_guardable(proyecto, e))
    return limpio


def _leer_esquema(proyecto: str, tipos: list[dict], mapeo: dict, fijas: list[str]) -> dict:
    """Qué tiene el proyecto de lo que Tako usa, por tipo de Tako. Dos tipos de Tako pueden compartir el tipo real."""
    ids = {t["name"]: str(t["id"]) for t in tipos}
    estados = {s["name"]: s.get("statuses") or [] for s in pedir("GET", f"/rest/api/2/project/{proyecto}/statuses") or []}
    e: dict = {"estados": {}, "respaldos": {}, "sin_respaldo": {}, "campos": {}, "omitidos": {}, "obligatorios": {}, "sin_labels": []}
    pantallas: dict[str, list[dict]] = {}
    for t in TIPOS_TAKO:
        real = mapeo[t]["tipo"] if t in mapeo else t
        if real not in ids:
            continue
        e["estados"][t] = [s["name"] for s in estados.get(real, [])]
        e["respaldos"][t] = _respaldos(estados.get(real, []))
        cubiertos = {n.lower() for n in e["estados"][t]} | set(e["respaldos"][t])
        e["sin_respaldo"][t] = [c for c in USA_ESTADOS[t] if c.lower() not in cubiertos]
        if t not in NECESARIOS:
            continue
        if real not in pantallas:
            pantallas[real] = _campos_por_id(proyecto, ids[real])
        por_nombre = {k.lower(): c for c in pantallas[real] for k in (c["nombre"], c["id"])}
        e["omitidos"][t] = [n for n in MANDA[t] if n.lower() not in por_nombre]
        opciones = (por_nombre.get("categoría") or {}).get("valores") if t == "Expediente" else None
        if opciones:
            e["omitidos"][t] += [f"Categoría={v}" for v in dict.fromkeys(CATEGORIA.values()) if v not in opciones]
        pide = [c for c in pantallas[real] if c["obligatorio"] and c["id"] not in ("project", "issuetype", "summary", "reporter")]
        if pide:
            e["campos"][t] = [c["nombre"] for c in pide]
        lleva_labels = t in mapeo or bool(fijas)
        e["obligatorios"][t] = [c["nombre"] for c in pide if not c["defecto"] and not {c["id"].lower(), c["nombre"].lower()} & set(LLENA[t])
                                and not (c["id"] == "labels" and lleva_labels)]
        if lleva_labels and "labels" not in por_nombre:
            e["sin_labels"].append(t)
    return e


def _respaldos(estados: list[dict]) -> dict[str, str]:
    """Estado de Tako (en minúscula) que el tipo no tiene → el más parecido que sí tiene."""
    por_min, salida = {s["name"].lower(): s["name"] for s in estados}, {}
    for canon, (categorias, nombres) in RESPALDO.items():
        if canon in por_min:
            continue
        hallado = next((por_min[n] for n in nombres if n in por_min), None) or next(
            (s["name"] for c in categorias for s in estados if (s.get("statusCategory") or {}).get("key") == c), None)
        if hallado:
            salida[canon] = hallado
    return salida


def _esquema_guardable(proyecto: str, e: dict) -> dict:
    return {"proyecto": proyecto} | {k: {t: v for t, v in e[k].items() if v} for k in ("respaldos", "omitidos")}


def _propuesta(ctx: Ctx, tipos: list[dict]) -> tuple[dict, list[str], list[str]]:
    """(mapeo completo a aplicar, tipos que agrega, necesarios sin salida). Lo ya mapeado a un tipo que existe se respeta."""
    nombres = {t["name"] for t in tipos}
    actual = {t: m for t, m in _mapeo(ctx).items() if m["tipo"] in nombres}
    propuesta = proponer_mapeo(tipos) | actual
    return (propuesta, [t for t in propuesta if t not in actual],
            [t for t in NECESARIOS if t not in nombres and t not in propuesta])


def mapear(ctx: Ctx, aplicar: bool) -> str:
    proyecto = _proyecto_cfg(ctx)
    propuesta, nuevos, sin = _propuesta(ctx, _tipos_de(proyecto))
    lineas = [f"{t} → {propuesta[t]['tipo']} + etiqueta {propuesta[t]['label']}" for t in nuevos]
    lineas += [f"✗ {t}: {proyecto} no tiene un tipo de ese nivel; habilitá {_QUE_NIVEL[_nivel_de(t)]} en el proyecto" for t in sin]
    crudo = _jira_cfg(ctx).get("mapeo") or {}
    sobran = [t for t in crudo if t not in propuesta] if isinstance(crudo, dict) else ["(entero)"]
    lineas += [f"· se quita el mapeo de {t}: está mal escrito o su tipo ya no existe" for t in sobran]
    if not lineas:
        return f"{proyecto} ya tiene todos los tipos de Tako, propios o mapeados: no hace falta mapear."
    if not nuevos and not sobran:
        return "\n".join(lineas)
    if not aplicar:
        return "\n".join([f"propuesta para {proyecto} (no crea tipos ni cambia nada en Jira):"] + lineas
                         + ["Guardala con `tako jira mapear --aplicar`."])
    aplicar_mapeo(ctx, propuesta)
    return "\n".join(["mapeo guardado en config.jira.mapeo:"] + lineas)


def _cola_path(ctx: Ctx) -> Path:
    return ctx.home / "jira-cola.json"


def _cola(ctx: Ctx) -> dict:
    try:
        d = cargar_json(_cola_path(ctx))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _en_cola(ctx: Ctx, cambio) -> None:
    """Lee, cambia y escribe la cola en una transacción: el envío corre fuera del lock y otro proceso puede estar encolando."""
    from takolib import estado

    with estado.transaccion(ctx, "jira-cola"):
        cola = _cola(ctx)
        antes = json.dumps(cola, sort_keys=True)
        cambio(cola)
        if json.dumps(cola, sort_keys=True) != antes:
            guardar_json(_cola_path(ctx), cola)


def encolar(ctx: Ctx, id_: str) -> None:
    """Sin red. No hace nada si falta alguna credencial o jira.proyecto."""
    if not proyecto_jira(ctx):
        return
    # guardar de nuevo limpia el error
    _en_cola(ctx, lambda cola: cola.update({id_: {"cambios": int((cola.get(id_) or {}).get("cambios", 0)) + 1}}))


def campos_expediente(exp: dict) -> dict:
    """Lo que Tako dice del Expediente, por nombre de campo y en texto. Un valor "" vacía el campo en Jira."""
    etiquetas = ([f"etapa-{exp['ciclo']}"] if exp.get("ciclo") else [])
    etiquetas += [f"{g}-aprobado" for g, v in sorted((exp.get("gates") or {}).items()) if v == "aprobado"]
    if exp.get("estado") == "pendiente_despliegue":  # sale sola por delta de foto al pasar a hecha
        etiquetas.append("pendiente-despliegue")
    desc = [f"Objetivo: {objetivo_de(exp)}".rstrip(), "Límites:"]
    desc += [f"- {x}" for x in exp.get("limites") or []]
    desc += ["Supuestos:"] + [f"- {x.get('id')} {x.get('texto')}" for x in vigentes(exp.get("supuestos"))]
    campos = {"description": "\n".join(desc), "labels": ",".join(etiquetas),
              "Tokens Invertidos": str(((exp.get("tokens") or {}).get("total") or {}).get("total", 0))}
    if exp.get("tamano") in ESFUERZO:
        campos["Esfuerzo"] = str(ESFUERZO[exp["tamano"]])
    if exp.get("operacion") in CATEGORIA:
        campos["Categoría"] = CATEGORIA[exp["operacion"]]
    return campos


def _armar(campos: dict) -> dict:
    """campos_expediente → payload de Jira. En un alta labels va entero; en una edición _enviar_uno lo saca y usa etiquetar()."""
    salida = armar_campos([f"{k}={v}" for k, v in campos.items() if k not in ("description", "summary")])
    for k in ("description", "summary"):
        if k in campos:
            salida[k] = campos[k]
    return salida


TAREA_JIRA = {"pendiente": "Planificado", "lista": "En curso", "entra": "Completado"}
# L0.jira.items = {"T-01" | "DEC-01" | "REQ" | nombre de pantalla: {"key": "PM-n", "foto": {campo: texto}, "estado": último mandado, "vinculado": bool}}
# Subtasks, Requirement, Decisions y Tests viven acá (no en jira.key); el envío solo manda lo que difiere de la foto (DEC-02).
# L0.pantallas = [{nombre, pasos, datos, esperado}].
# L0.corridas = [{pantalla, terminada, casos: [{nombre, resultado Pass|Fail}], fecha, capturas: [path]}].
# terminada false = corrida empezada y sin terminar: ese Test pasa a En curso y no se comenta.
# terminada true: un comentario Ejecución N por corrida, capturas por sha1 en jira.hashes, Completado o Fail.


def _sync(ctx: Ctx, proyecto: str, j: dict, guardar, clave: str, tipo: str, campos: dict, estado: str | None = None,
          padre: str | None = None, vincula: bool = False, hacia: str | None = None) -> None:
    """Un issue hijo/vecino del Expediente: lo crea una vez, manda solo el delta, transiciona y lo vincula Relates.
    Cada paso guarda su key/foto antes del siguiente: un corte retoma sin duplicar (`_crear_una_vez`).
    hacia: el Relates sale de este issue hacia esa clave; si no, el Expediente apunta a este issue."""
    it = j.setdefault("items", {}).setdefault(clave, {})
    if not it.get("key"):
        nuevos = {k: v for k, v in campos.items() if v != ""}
        resumen, desc = nuevos.pop("summary"), nuevos.pop("description", None)
        it["key"] = _crear_una_vez(ctx, proyecto, it, guardar, f"{j.get('key') or 'lote'}/{clave}", tipo, resumen, padre, desc, _armar(nuevos))
        it["foto"] = dict(campos)
        guardar()
    if vincula and not it.get("vinculado"):
        if hacia:
            vincular(it["key"], hacia)
        else:
            vincular(j["key"], it["key"])
        it["vinculado"] = True
        guardar()
    ajenos = discrepancias.campos(j, clave)
    delta = {k: v for k, v in campos.items() if (it.get("foto") or {}).get(k) != v and k not in ajenos}
    if delta:
        editar(it["key"], _conservar(ctx, it["key"], _armar(delta)))
        it["foto"] = {**campos, **{k: v for k, v in (it.get("foto") or {}).items() if k in ajenos}}
        for k in delta:
            ((j.get("contraste") or {}).get("ajeno") or {}).pop(k, None)
        guardar()
    if estado and it.get("estado") != estado:
        _mover(ctx, tipo, it["key"], estado)
        it["estado"] = estado
        guardar()


def _corridas_abiertas(exp: dict) -> set[str]:
    return {c["pantalla"] for c in exp.get("corridas") or []
            if isinstance(c, dict) and c.get("terminada") is False and isinstance(c.get("pantalla"), str)}


def _casos(corrida: dict) -> list[dict]:
    return [c for c in corrida.get("casos") or [] if isinstance(c, dict)]


def _texto_ejecucion(n: int, clave: str, fecha: object, casos: list[dict], previa: list[dict] | None = None) -> str:
    trozos = [f"Ejecución {n}", clave, str(fecha or "")]
    trozos += [f"{c.get('nombre')}: {c.get('resultado')}" for c in casos]
    linea = " · ".join(trozos)
    if n >= 2 and previa is not None:
        linea += " · " + _que_cambio(n - 1, previa, casos)
    return linea


def _que_cambio(n_prev: int, previa: list[dict], casos: list[dict]) -> str:
    antes = {str(c.get("nombre")): c.get("resultado") for c in previa}
    cambios, vistos = [], set()
    for c in casos:
        nombre = str(c.get("nombre"))
        vistos.add(nombre)
        ahora, previo = c.get("resultado"), antes.get(nombre)
        if nombre not in antes:
            cambios.append(f"{nombre} es {ahora}")
        elif previo != ahora:
            cambios.append(f"{nombre} pasó de {previo} a {ahora}")
    for nombre, previo in antes.items():
        if nombre not in vistos:
            cambios.append(f"{nombre} ya no está ({previo})")
    detalle = "; ".join(cambios) if cambios else "nada"
    return f"qué cambió respecto de la ejecución {n_prev}: {detalle}"


def _adjuntar_capturas(j: dict, key: str, rutas, guardar) -> None:
    h = j.setdefault("hashes", {})
    for ruta in rutas or []:
        if not isinstance(ruta, str) or not ruta:
            continue
        p = Path(ruta)
        if not p.is_file():
            continue
        digest = _sha1(p.read_bytes())
        marca = f"{key}:{digest}"
        if h.get(marca) == digest:
            continue
        adjuntar(key, [str(p)])
        h[marca] = digest
        guardar()


def _estado_corrida(casos: list[dict]) -> str | None:
    resultados = [c.get("resultado") for c in casos]
    if not resultados:
        return None
    if any(r == "Fail" for r in resultados):
        return "Fail"
    if all(r == "Pass" for r in resultados):
        return "Completado"
    return None


def _publicar_corridas(ctx: Ctx, exp: dict, j: dict, nombre: str, guardar) -> None:
    it = (j.get("items") or {}).get(nombre) or {}
    key = it.get("key")
    if not key:
        return
    hechas = [c for c in exp.get("corridas") or []
              if isinstance(c, dict) and c.get("pantalla") == nombre and c.get("terminada") is True]
    ya = int(it.get("ejecuciones") or 0)
    for n, c in enumerate(hechas, start=1):
        if n > ya:
            previa = _casos(hechas[n - 2]) if n >= 2 else None
            comentar(key, _texto_ejecucion(n, key, c.get("fecha") or "", _casos(c), previa))
            it["ejecuciones"] = n
            guardar()
        _adjuntar_capturas(j, key, c.get("capturas") or [], guardar)
    if not hechas:
        return
    destino = _estado_corrida(_casos(hechas[-1]))
    if not destino or it.get("estado") == destino:
        return
    actual = it.get("estado")
    if actual in ("Completado", "Fail"):  # el otro final no es vecino: Re-Open vuelve a Sin Planificar
        _mover(ctx, "Test", key, "Re-Open")
    if destino == "Fail" and actual != "En curso":
        _mover(ctx, "Test", key, "En curso")
    it["estado"] = _mover(ctx, "Test", key, destino)
    guardar()


def _tests_de_pantalla(ctx: Ctx, proyecto: str, exp: dict, j: dict, guardar) -> None:
    """Un Test nativo por nombre de pantalla. La clave queda en jira.items bajo ese nombre.
    Sin feature no tiene padre. Relates al Requirement, o al Expediente si no hay (SUP-02)."""
    destino = ((j.get("items") or {}).get("REQ") or {}).get("key") or j.get("key")
    padre = j.get("feature") or None
    abiertas = _corridas_abiertas(exp)
    for p in exp.get("pantallas") or []:
        if not isinstance(p, dict):
            continue
        nombre = p.get("nombre")
        if not isinstance(nombre, str) or not nombre:
            continue
        desc = f"Pasos: {p.get('pasos') or ''}\nDatos: {p.get('datos') or ''}\nResultado esperado: {p.get('esperado') or ''}"
        _sync(ctx, proyecto, j, guardar, nombre, "Test",
              _recortar(ctx, "Test", {"summary": nombre[:200], "description": desc}),
              "En curso" if nombre in abiertas else None,
              padre=padre, vincula=True, hacia=destino)
        _publicar_corridas(ctx, exp, j, nombre, guardar)


def mapas_estado(ctx: Ctx) -> tuple[dict, dict]:
    """config.jira.estados y .tareas (los escribe setup con el nombre exacto de Jira); lo que falte, el default."""
    j = _config(ctx).get("jira")
    j = j if isinstance(j, dict) else {}
    return ESTADO_JIRA | (j.get("estados") or {}), TAREA_JIRA | (j.get("tareas") or {})


def estado_requirement(exp: dict, estados: dict = ESTADO_JIRA) -> str | None:
    """Regla 4.3.1: el Requirement se cierra solo con G2 del usuario (no --auto). Abandonar no lo vuelve Useless."""
    if exp.get("estado") == "abandonada":
        return None
    if exp.get("estado") == "hecha" and "g2" in (exp.get("gates_auto") or []):
        return estados["en_curso"]  # el cierre del Requirement lo confirma el usuario
    return estados.get(exp.get("estado"), estados["nueva"])


def _satelites(ctx: Ctx, proyecto: str, exp: dict, j: dict, guardar) -> None:
    from takolib.store import cargar_expediente

    id_ = exp["id"]
    estados, tareas = mapas_estado(ctx)
    for t in exp.get("tareas") or []:
        desc = f"Criterio: {t.get('criterio') or ''}\nArchivos: {', '.join(t.get('files_write') or [])}"
        _sync(ctx, proyecto, j, guardar, t["id"], "Subtask",
              _recortar(ctx, "Subtask", {"summary": f"{t['id']} {t.get('pieza') or ''}".strip()[:200], "description": desc}),
              tareas.get(t.get("estado"), tareas["pendiente"]), padre=j["key"])
    for key in [*causa.keys(exp), *(exp.get("defectos") or [])]:  # el issue que le dio origen: se vincula, no se toca su texto
        if key not in j.setdefault("causas", []):
            vincular(j["key"], key)
            j["causas"].append(key)
            guardar()
    propio = (j.get("items") or {}).get("REQ") or (exp.get("causa") or {}).get("tipo") != "requisito"
    if propio and vigentes(exp.get("requisitos")) and vigentes(exp.get("aceptacion")):  # SUP-04: un solo Requirement por expediente
        # config.jira.estados son del tipo de Expediente: si ese tipo tiene otros nombres, acá no sirven
        propios = ESTADO_JIRA if _esquema_cfg(ctx, "respaldos").get("Expediente") else estados
        _sync(ctx, proyecto, j, guardar, "REQ", "Requirement",
              _recortar(ctx, "Requirement", {
                  "summary": f"REQ {id_} {exp.get('titulo') or ''}".strip()[:200],
                  "description": "\n".join(f"- {r.get('id')} {r.get('texto')}" for r in vigentes(exp["requisitos"])),
                  AC: "\n".join(f"- {a.get('id')} {a.get('texto')}" for a in vigentes(exp["aceptacion"]))}),
              estado_requirement(exp, propios), padre=j.get("feature"), vincula=True)
    for d in vigentes(exp.get("decisiones")):
        _sync(ctx, proyecto, j, guardar, d["id"], "Decision",
              _recortar(ctx, "Decision", {"summary": f"{d['id']} {d.get('texto') or ''}"[:200], "description": str(d.get("texto") or "")}),
              "Completado" if d.get("lockeada") else None, padre=j.get("feature"), vincula=True)
    if exp.get("origen") == "retrabajo" and exp.get("padre") and not j.get("vinculo_padre"):
        try:
            clave = (cargar_expediente(ctx, exp["padre"]).get("jira") or {}).get("key")
        except TakoError:
            clave = None  # padre sin expediente local: no hay a quién vincular
        if clave:  # solo se vincula: el padre no se toca ni se reabre
            vincular(j["key"], clave)
            j["vinculo_padre"] = True
            guardar()
    _tests_de_pantalla(ctx, proyecto, exp, j, guardar)


NO_VIAJA = ("locks", "nacimiento", "paquetes", "mapa")  # claves del L0 que no suben (TK-DEL-0002)
# L0.jira.hashes = {"tako-l0.json" | nombre de artefacto | "checkpoint": sha1 de lo último subido}. Delta de adjuntos y comentario.
CHECKPOINT = "TAKO-CHECKPOINT"  # primera línea del comentario; la bajada lo busca por ahí


def l0_serializado(exp: dict) -> str:
    """El L0 que viaja: sin locks, nacimiento, paquetes, mapa ni ledger detallado; sin jira.hashes."""
    d = {k: v for k, v in exp.items() if k not in NO_VIAJA}
    if isinstance(d.get("tokens"), dict):
        d["tokens"] = {k: v for k, v in d["tokens"].items() if k != "ledger"}
    d["jira"] = {k: v for k, v in (exp.get("jira") or {}).items() if k not in ("hashes", "contraste")}
    return json.dumps(d, ensure_ascii=False, sort_keys=True, indent=1)


def _huella_l0(exp: dict) -> str:
    """Sin la fecha: abrir o volver a guardar sin cambios no es una versión nueva, y subirla haría chocar a otra copia del repo."""
    return _sha1(_sin_secretos(l0_serializado({k: v for k, v in exp.items() if k != "actualizado"}).encode("utf-8")))


def _texto_checkpoint(id_: str, sesion: str, bit: dict) -> str:
    partes = [f"{CHECKPOINT} {id_}", "--- SESION", sesion.rstrip()]
    for titulo, clave in (("PASO", "paso"), ("QUEDO", "quedo")):
        partes += [f"--- {titulo}"] + [f"- {x}" for x in bit.get(clave) or []]
    return "\n".join(partes + ["--- SIGUIENTE", str(bit.get("siguiente") or "")])


def texto_checkpoint(ctx: Ctx, exp: dict) -> str:
    try:
        sesion = (ctx.home / "sesion.md").read_text(encoding="utf-8")
    except OSError:
        sesion = ""
    return _texto_checkpoint(exp["id"], sesion, exp.get("bitacora") or {})


def _subir(ctx: Ctx, exp: dict, j: dict, guardar) -> None:
    """Adjuntos (tako-l0.json y artefactos) y comentario de checkpoint, cada uno solo si su hash cambió.
    Guarda el hash tras cada subida: un corte retoma sin repetir. ponytail: artefactos planos por nombre de archivo."""
    h = j.setdefault("hashes", {})

    def hash_(b: bytes) -> str:
        return hashlib.sha1(b).hexdigest()

    with tempfile.TemporaryDirectory() as tmp:
        l0 = Path(tmp) / "tako-l0.json"
        l0.write_bytes(_sin_secretos(l0_serializado(exp).encode("utf-8")))  # bytes: sin CRLF de Windows, el hash de la bajada coincide
        carpeta = ctx.home / "artefactos" / exp["id"]
        arts = sorted(p for p in carpeta.rglob("*") if p.is_file() and p.relative_to(carpeta).parts[0] != "paquetes") \
            if carpeta.is_dir() else []
        for p in arts + [l0]:
            nuevo = _huella_l0(exp) if p == l0 else hash_(_sin_secretos(p.read_bytes()))
            if h.get(p.name) != nuevo:
                adjuntar(j["key"], [str(p)])
                h[p.name] = nuevo
                guardar()
                if p.name == discrepancias.L0:
                    _version_propia(j)
                    guardar()
                else:
                    _podar(j["key"], p.name)
    texto = texto_checkpoint(ctx, exp)
    if h.get("checkpoint") != hash_(redactar(texto)[0].encode("utf-8")):
        _comentar_una_vez(j["key"], texto, j, guardar, "intento_checkpoint")
        h["checkpoint"] = hash_(redactar(texto)[0].encode("utf-8"))
        guardar()


def _version_propia(j: dict) -> None:
    """Anota cuál es la versión que dejó esta copia y saca las anteriores. Si entre medio subió otra copia, quedan las dos y se avisa."""
    c = j.setdefault("contraste", {})
    try:
        subidas = discrepancias.versiones((pedir("GET", f"/rest/api/2/issue/{j['key']}?fields=attachment") or {}).get("fields", {}).get("attachment"))
        nuevas = [a for a in subidas if int(a["id"]) > int(c.get("l0") or 0)]
        if c.get("l0") and len(nuevas) > 1:
            c["discrepancias"] = (c.get("discrepancias") or []) + [
                {"campo": "l0", "item": None, "key": j["key"], "jira": str(subidas[-1]["id"]), "tako": str(c["l0"])}]
            return
        c["l0"] = str(subidas[-1]["id"]) if subidas else None
        for a in subidas[:-1]:
            borrar_adjunto(a["id"])
    except JiraError:
        c["l0"] = None  # no se sabe cuál es la propia: el próximo contraste toma la que haya


def _podar(key: str, nombre: str) -> None:
    """Deja solo el adjunto más nuevo con ese nombre. Si falla, quedan versiones viejas y el próximo cambio poda."""
    try:
        adj = (pedir("GET", f"/rest/api/2/issue/{key}?fields=attachment") or {}).get("fields", {}).get("attachment") or []
        mismos = sorted((a for a in adj if a.get("filename") == nombre),
                        key=lambda a: (a.get("created", ""), int(a.get("id") or 0)))
        for a in mismos[:-1]:
            borrar_adjunto(a["id"])
    except JiraError:
        pass


def _config(ctx: Ctx) -> dict:
    path = ctx.home / "config.json"
    if not path.is_file():
        return {}
    try:
        data = cargar_json(path)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def features_de(ctx: Ctx) -> dict:
    """jira.features: nombre confirmado → clave del Epic, o None si todavía no se envió."""
    jira_cfg = _config(ctx).get("jira")
    if not isinstance(jira_cfg, dict):
        return {}
    feats = jira_cfg.get("features")
    if not isinstance(feats, dict):
        return {}
    salida: dict = {}
    for nombre, clave in feats.items():
        if not isinstance(nombre, str) or not nombre:
            continue
        salida[nombre] = str(clave) if clave else None
    return salida


def _guardar_features(ctx: Ctx, features: dict) -> None:
    path = ctx.home / "config.json"
    data = _config(ctx)
    actual = data.get("jira")
    jira_cfg = dict(actual) if isinstance(actual, dict) else {}
    jira_cfg["features"] = features
    data["jira"] = jira_cfg
    guardar_json(path, data)


def _encolar_feature(ctx: Ctx, nombre: str) -> None:
    """Sin red. No hace nada si falta una credencial o jira.proyecto."""
    if not proyecto_jira(ctx):
        return
    _en_cola(ctx, lambda cola: cola.setdefault(f"feature:{nombre}", {"feature": nombre}))


def confirmar_features(ctx: Ctx, nombres: list[str]) -> tuple[str, dict]:
    """Deja cada nombre en jira.features con clave null. Con credenciales y proyecto, encola el alta. No llama a Jira."""
    vistos: list[str] = []
    for nombre in nombres:
        if nombre and nombre not in vistos:
            vistos.append(nombre)
    if not vistos:
        return "nada", {}
    feats = features_de(ctx)
    for nombre in vistos:
        if nombre not in feats:
            feats[nombre] = None
    _guardar_features(ctx, feats)
    if proyecto_jira(ctx):
        for nombre in vistos:
            if not feats[nombre]:
                _encolar_feature(ctx, nombre)
    return "\n".join(vistos), feats


def _epics_exactos(ctx: Ctx, proyecto: str, resumen: str) -> list[dict]:
    """summary ~ es laxo y no distingue mayúsculas: la coincidencia exacta se filtra acá."""
    frase = resumen.replace("\\", "\\\\").replace('"', '\\"')
    hallados = buscar_todo(f'project = {proyecto} AND {jql_tipo(ctx, "Epic")} AND summary ~ "\\"{frase}\\""', "summary")
    return [i for i in hallados if (i.get("fields") or {}).get("summary") == resumen]


def _materializar_features(ctx: Ctx, proyecto: str) -> None:
    """Un Epic por feature en null. Si ya hay uno o más con ese resumen, reusa el primero y no borra."""
    feats = features_de(ctx)
    if not feats:
        return
    from takolib import estado

    for nombre, clave in list(feats.items()):
        entrada = f"feature:{nombre}"
        if clave:
            if entrada in _cola(ctx):
                _en_cola(ctx, lambda cola: cola.pop(entrada, None))
            continue
        actual = _cola(ctx).get(entrada)

        def anotar() -> None:
            _en_cola(ctx, lambda cola: cola.update({entrada: dict(actual)}))

        if isinstance(actual, dict) and actual.get("error"):
            continue
        try:
            previos = _epics_exactos(ctx, proyecto, nombre)
            if not isinstance(actual, dict):
                actual = {"feature": nombre}
            nueva = previos[0]["key"] if previos else _crear_una_vez(ctx, proyecto, actual, anotar, entrada, "Epic", nombre)
        except JiraError as e:
            if _es_transitorio(e):
                continue
            if not isinstance(actual, dict):
                actual = {"feature": nombre}
            actual["error"] = e.message
            anotar()
            continue
        except TakoError:
            continue
        with estado.transaccion(ctx, "jira-features"):
            _guardar_features(ctx, features_de(ctx) | {nombre: nueva})
            _en_cola(ctx, lambda cola: cola.pop(entrada, None))


def _enviar_uno(ctx: Ctx, proyecto: str, id_: str) -> None:
    from takolib.store import cargar_expediente, guardar_jira_expediente

    exp = cargar_expediente(ctx, id_)
    j = exp.get("jira") if isinstance(exp.get("jira"), dict) else {}
    exp["jira"] = j

    visto = j.get("feature")

    def guardar_keys() -> None:
        guardar_jira_expediente(ctx, id_, j, visto)  # transacción corta: la red va fuera del lock; no se reencola

    if j.get("key") and j.get("foto"):
        antes = json.dumps(j.get("contraste"), sort_keys=True)
        discrepancias.contrastar(ctx, exp, j)
        if json.dumps(j["contraste"], sort_keys=True) != antes:
            guardar_keys()
        if "l0" in discrepancias.campos(j):
            raise TakoError(f"otra copia del repo subió una versión más nueva de {id_}: `tako jira reconciliar {id_}`")
    ajenos = discrepancias.campos(j)

    # AC-10 abre el Epic del título solo sin claves de flujo. Con claves, jira.feature sigue vacío (AC-11).
    if (
        not j.get("feature")
        and exp.get("operacion") in ("add-feature", "build-mvp")
        and not any(features_de(ctx).values())
    ):
        j["feature"] = _crear_una_vez(ctx, proyecto, j.setdefault("alta_feature", {}), guardar_keys, f"{id_}/feature", "Epic", exp.get("titulo") or id_)
        j.pop("alta_feature")
        guardar_keys()
    campos_exp = _recortar(ctx, "Expediente", campos_expediente(exp))
    if not j.get("key"):
        # Si un envío anterior se cortó tras crear, el Expediente ya está en Jira: buscarlo antes de crear.
        previos = buscar(f'project = {proyecto} AND {jql_tipo(ctx, "Expediente")} AND summary ~ "\\"{id_}\\""')
        previos = [i for i in previos if id_ in i["fields"]["summary"]]
        if previos:
            _exigir_propio(ctx, proyecto, previos[0]["key"], id_)
            j["key"] = previos[0]["key"]
            j.pop("intento", None)
        else:
            nuevos = {k: v for k, v in campos_exp.items() if v != ""}
            desc = nuevos.pop("description", None)
            j["key"] = _crear_una_vez(ctx, proyecto, j, guardar_keys, id_, "Expediente", f"{id_} {exp.get('titulo') or ''}".strip(),
                                      j.get("feature"), desc, _armar(nuevos))
            j["foto"] = campos_exp | ({"parent": j["feature"]} if j.get("feature") else {})
        guardar_keys()
    campos = dict(campos_exp)
    if j.get("feature"):  # el padre viaja por delta de foto: un padre cambiado a mano en Jira no se pisa
        campos["parent"] = j["feature"]
    for k in ajenos & set(campos):  # lo cambió otra mano: se conserva hasta reconciliar
        campos[k] = j["foto"].get(k)
    delta = {k: v for k, v in campos.items() if (j.get("foto") or {}).get(k) != v}
    if "Categoría" in delta:  # Tako no pisa una Categoría que ya tiene valor en Jira
        fid = _campo("Categoría")["id"]
        if pedir("GET", f"/rest/api/2/issue/{j['key']}?fields={fid}")["fields"].get(fid):
            del delta["Categoría"]
    if "labels" in delta:  # solo las de Tako: una label puesta a mano en Jira queda
        antes = {x for x in ((j.get("foto") or {}).get("labels") or "").split(",") if x}
        ahora = {x for x in delta.pop("labels").split(",") if x}
        etiquetar(j["key"], sorted(ahora - antes), sorted(antes - ahora - _protegidas(ctx)))
    if delta:
        padre = delta.pop("parent", None)
        payload = _armar(delta) | ({"parent": {"key": padre}} if padre else {})
        if payload:
            editar(j["key"], payload)
    if delta or j.get("foto") != campos:
        j["foto"] = campos
        guardar_keys()
    # Satélites primero: el Expediente no pasa a Completado con Subtasks abiertas.
    _satelites(ctx, proyecto, exp, j, guardar_keys)
    estados, c = mapas_estado(ctx)[0], j.setdefault("contraste", {})
    if "estado" not in ajenos and not discrepancias.aceptado(exp):
        destino = estados.get(exp.get("estado"), estados["nueva"])
        _mover(ctx, "Expediente", j["key"], destino)
        if j.pop("estado_aceptado", None):
            guardar_keys()
        if c.get("estado") != (real := _estado_real(ctx, "Expediente", destino)):
            c["estado"] = real
            guardar_keys()
    if exp.get("estado") == "pendiente_despliegue" and not j.get("runbook_comentado"):
        asignar(j["key"], "yo")  # L8: te toca
        _comentar_una_vez(j["key"], exp.get("runbook") or "TE TOCA: `tako runbook`", j, guardar_keys, "intento_runbook")
        j["runbook_comentado"] = True
        guardar_keys()
    if exp.get("estado") == "hecha" and exp.get("operacion") != "definir-solo":
        _cerrar_defects(ctx, exp, j, guardar_keys)
    _subir(ctx, exp, j, guardar_keys)


def _cerrar_defects(ctx: Ctx, exp: dict, j: dict, guardar) -> None:
    """L8b: los Defects vinculados al Expediente pasan a Completado con el link al PR, una vez cada uno.
    Los Requirements no: siguen estado_requirement (aprobación del usuario)."""
    links = (pedir("GET", f"/rest/api/2/issue/{j['key']}?fields=issuelinks") or {})["fields"].get("issuelinks") or []
    cerrados = j.setdefault("defects_cerrados", [])
    pr = (exp.get("git") or {}).get("pr") or "sin PR (git.push directo o sin push)"
    for l in links:
        otro = l.get("outwardIssue") or l.get("inwardIssue") or {}
        visto = ((otro.get("fields") or {}).get("issuetype") or {}).get("name")
        if otro.get("key") in cerrados or not es_tipo(ctx, otro.get("key"), visto, "Defect"):
            continue
        _mover(ctx, "Defect", otro["key"], "Completado")
        comentar(otro["key"], f"Resuelto en {j['key']} ({exp['id']}), probado por el usuario. PR: {pr}")
        cerrados.append(otro["key"])
        guardar()


def enviar(ctx: Ctx) -> None:
    """Vacía la cola. Nunca levanta: Jira caído deja todo en la cola. No llamar desde hooks.

    Envía un proceso a la vez (N7-04): dos juntos no ven el issue que el otro está creando y lo crean dos veces. El que no consigue
    el turno se va: lo suyo ya está en la cola, y quien lo tiene vuelve a mirarla antes de terminar."""
    try:
        proyecto = proyecto_jira(ctx)
        for _ in range(50):
            if not proyecto or not (_pendientes(ctx) or any(not k for k in features_de(ctx).values())):
                return
            with turno.exclusivo(ctx, "jira-envio", 1.5) as mio:
                if not mio or not _vaciar(ctx, proyecto):
                    return
    except Exception:
        pass


def _pendientes(ctx: Ctx) -> dict:
    return {i: e for i, e in _cola(ctx).items() if isinstance(e, dict) and not e.get("error") and not str(i).startswith("feature:")}


def _vaciar(ctx: Ctx, proyecto: str) -> bool:
    """Una pasada por la cola. True si salió algo y entre medio se encoló más."""
    try:
        _materializar_features(ctx, proyecto)
    except Exception:
        pass  # un alta de flujo no frena el envío de los expedientes
    avanzo = False
    for id_, entrada in _pendientes(ctx).items():
        def resolver(cola: dict) -> None:
            if cola.get(id_) == entrada:  # si cambió, hubo otro guardado durante el envío: queda para la próxima pasada
                cola.pop(id_)

        try:
            _enviar_uno(ctx, proyecto, id_)
            _en_cola(ctx, resolver)
            avanzo = True
        except JiraError as e:
            if _es_transitorio(e):
                from takolib import alta

                alta.jira_caido(ctx, e.message)  # bloquea el avance hasta revalidar; la cola queda intacta
                return False  # Jira no está: el resto espera
            _error_en_cola(ctx, id_, entrada, e.message)
        except TakoError as e:  # el workflow no deja pasar a ese estado, el expediente no existe…
            _error_en_cola(ctx, id_, entrada, e.message)
    return avanzo and bool(_pendientes(ctx))


def _error_en_cola(ctx: Ctx, id_: str, entrada: dict, motivo: str) -> None:
    _en_cola(ctx, lambda cola: cola[id_].update(error=motivo) if cola.get(id_) == entrada else None)


# ---------- bajada (Jira → Tako) ----------
# `tako restart` con credenciales reconstruye delivery/ desde Jira. DEC-01: Jira gana. Nunca desde un hook (DEC-02).

CERRADOS = ("completado", "useless")
SECCIONES = ("SESION", "PASO", "QUEDO", "SIGUIENTE")
_DESC = re.compile(r"Objetivo:[ ]?(.*?)\nLímites:\n(.*?)Supuestos:\n?(.*)", re.S)


class _SinAuthAjena(urllib.request.HTTPRedirectHandler):
    """DEC-06: un redirect a otro host no lleva Authorization; a http no se sigue."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        nuevo = urllib.parse.urlsplit(newurl)
        if nuevo.scheme.lower() != "https":
            return None  # el default lanza HTTPError y descargar() lo reporta
        r = super().redirect_request(req, fp, code, msg, headers, newurl)
        if r is not None and nuevo.netloc.lower() != urllib.parse.urlsplit(req.full_url).netloc.lower():
            r.remove_header("Authorization")
        return r


def descargar(url: str) -> bytes:
    """Contenido de un adjunto con la misma auth que pedir(). Solo https y solo al host de JIRA_URL."""
    base, auth = _cred()
    u, b = urllib.parse.urlsplit(url), urllib.parse.urlsplit(base)
    if u.scheme.lower() != "https" or u.netloc.lower() != b.netloc.lower():
        raise JiraError("jira devolvió un adjunto fuera de JIRA_URL.")
    req = urllib.request.Request(url, headers={"Authorization": f"Basic {auth}"})
    try:
        with urllib.request.build_opener(_SinAuthAjena).open(req, timeout=TIMEOUT) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        raise JiraError(f"jira GET adjunto → {e.code}.", e.code) from None
    except urllib.error.URLError as e:
        raise JiraError(f"jira no responde ({e.reason}): revisá JIRA_URL y la red.") from None


def _sha1(b: bytes) -> str:
    return hashlib.sha1(b).hexdigest()


def _ultimos(adjuntos: list | None) -> dict[str, dict]:
    """nombre → el adjunto más nuevo con ese nombre (si una poda falló, puede haber versiones viejas)."""
    ult: dict[str, dict] = {}
    for a in adjuntos or []:
        n = Path(a.get("filename") or "").name
        if n not in ("", ".", "..") and (n not in ult or a.get("created", "") >= ult[n].get("created", "")):
            ult[n] = a
    return ult


def _aplicar_descripcion(exp: dict, desc: str | None) -> None:
    """Objetivo y supuestos editados a mano en la descripción pisan al L0 (DEC-01). Si la descripción es la que Tako
    escribiría, no se toca nada. Un supuesto sin id recibe el primer SUP-nn libre."""
    desc = (desc or "").replace("\r\n", "\n").strip()
    local = campos_expediente(exp)["description"].strip()
    if desc in (local, redactar(local)[0].strip()):  # lo que Jira tiene es lo que Tako escribió (redactado)
        return
    desc = desc.split(f"\n\n{AC}:\n")[0]  # los criterios que van acá cuando el proyecto no tiene ese campo (`_recortar`)
    m = _DESC.match(desc if "Supuestos:" in desc else desc + "\nSupuestos:")
    if not m:
        return
    exp["objetivo"] = m.group(1).strip()
    exp["limites"] = [" ".join(x.split()) for x in re.split(r"(?m)^- ", m.group(2)) if x.strip()]
    previos = {s.get("id"): s for s in exp.get("supuestos") or []}
    bloques: list[list[str]] = []
    for linea in m.group(3).splitlines():
        if linea.startswith("- "):
            bloques.append([linea[2:]])
        elif bloques:  # continuación de un supuesto multilínea
            bloques[-1].append(linea)
    parsed = []
    for b in bloques:
        mm = re.match(r"([A-Z]+-\d+) (.*)", b[0])
        parsed.append((mm.group(1), "\n".join([mm.group(2)] + b[1:]).strip()) if mm else (None, "\n".join(b).strip()))
    usados = {i for i, _ in parsed if i} | set(previos)
    n, nuevos = 0, []
    for id_, texto in parsed:
        if not id_:  # sin id: el primer SUP-nn libre
            n += 1
            while f"SUP-{n:02d}" in usados:
                n += 1
            id_ = f"SUP-{n:02d}"
            usados.add(id_)
        nuevos.append(dict(previos.get(id_) or {"id": id_}, texto=texto))
    exp["supuestos"] = nuevos


def _parse_checkpoint(body: str) -> dict[str, list[str]]:
    sec: dict[str, list[str]] = {}
    cur = None
    for linea in body.replace("\r\n", "\n").split("\n")[1:]:
        if linea.startswith("--- ") and linea[4:] in SECCIONES:
            cur = linea[4:]
            sec[cur] = []
        elif cur:
            sec[cur].append(linea)
    return sec


def _bajar_uno(ctx: Ctx, key: str, id_: str) -> tuple[dict, str | None]:
    """Reconstruye un expediente desde su Expediente de Jira. Escribe sus artefactos; devuelve (L0, sesion.md | None)."""
    from takolib.modelo import expediente_vacio
    from takolib.store import cargar_expediente, existe_expediente

    d = pedir("GET", f"/rest/api/2/issue/{key}?fields=attachment,description,status")["fields"]
    ult = _ultimos(d.get("attachment"))
    if "tako-l0.json" not in ult:
        raise TakoError(f"{key} no tiene tako-l0.json.")
    l0 = json.loads(descargar(ult["tako-l0.json"]["content"]).decode("utf-8"))
    if not isinstance(l0, dict):
        raise TakoError(f"el tako-l0.json de {key} no es un objeto.")
    exp = expediente_vacio(id_, "", "", "", "nueva", None, "")
    if existe_expediente(ctx, id_):  # lo que no viaja (locks, nacimiento, ledger…) se conserva
        try:
            exp = cargar_expediente(ctx, id_)
        except Exception:
            pass
    tokens = dict(exp.get("tokens") or {}) | (l0.get("tokens") or {})
    exp.update(l0)
    exp["tokens"] = tokens
    exp["id"] = id_
    j = exp["jira"] = dict(l0.get("jira") or {}) | {"key": key}
    h = j["hashes"] = {}
    j["contraste"] = {"l0": str(ult["tako-l0.json"]["id"]), "discrepancias": []}
    remoto, propio = (d.get("status") or {}).get("name"), discrepancias.aceptado(exp) or discrepancias._destino(ctx, exp)
    if remoto:  # si no es donde lo dejó Tako, lo movió una persona
        j["contraste"]["estado"] = propio
        if remoto.casefold() != propio.casefold():
            j["contraste"]["discrepancias"] = [{"campo": "estado", "item": None, "key": key, "jira": remoto, "tako": propio}]
    carpeta = ctx.home / "artefactos" / id_
    for nombre, a in ult.items():
        if nombre != "tako-l0.json":
            b = descargar(a["content"])
            carpeta.mkdir(parents=True, exist_ok=True)
            (carpeta / nombre).write_bytes(b)
            h[nombre] = _sha1(b)
    _aplicar_descripcion(exp, d.get("description"))
    for dec in exp.get("decisiones") or []:
        it = (j.get("items") or {}).get(dec.get("id")) or {}
        if it.get("key") and not dec.get("lockeada"):
            estado = pedir("GET", f"/rest/api/2/issue/{it['key']}?fields=status")["fields"]["status"]["name"]
            if estado.lower() == _estado_real(ctx, "Decision", "Completado").lower():
                dec["lockeada"] = True
                it["estado"] = "Completado"
    sesion = None
    cs = (pedir("GET", f"/rest/api/2/issue/{key}/comment?orderBy=-created&maxResults=100") or {}).get("comments", [])
    cs = [c for c in cs if str(c.get("body", "")).startswith(f"{CHECKPOINT} {id_}")]
    if cs:
        sec = _parse_checkpoint(max(cs, key=lambda c: c.get("created", ""))["body"])
        bit = dict(exp.get("bitacora") or {})
        for clave, titulo in (("paso", "PASO"), ("quedo", "QUEDO")):
            bit[clave] = [x[2:] for x in sec.get(titulo, []) if x.startswith("- ")]
        bit["siguiente"] = "\n".join(sec.get("SIGUIENTE", []))
        exp["bitacora"] = bit
        sesion = "\n".join(sec.get("SESION", []))
        h["checkpoint"] = _sha1(redactar(_texto_checkpoint(id_, sesion, bit))[0].encode("utf-8"))
    h["tako-l0.json"] = _huella_l0(exp)
    return exp, sesion


def bajar(ctx: Ctx, proyecto_arg: str | None = None) -> tuple[str, str | None]:
    if not all(os.environ.get(v) for v in VARIABLES) or not (proyecto_arg or proyecto_jira(ctx)):
        return "", None
    with turno.exclusivo(ctx, "jira-envio", 120) as mio:
        if not mio:
            return "otro proceso de Tako está enviando a Jira: repetí en un momento.", None
        return _bajar(ctx, proyecto_arg)


def _bajar(ctx: Ctx, proyecto_arg: str | None = None) -> tuple[str, str | None]:
    """Jira → delivery/. Devuelve (líneas para la salida, último id bajado | None); no toca el activo. Sin credenciales o sin proyecto: ("", None).
    Jira caído: no toca nada y lo dice. No llamar desde hooks."""
    from takolib import store

    if not all(os.environ.get(v) for v in ("JIRA_URL", "JIRA_EMAIL", "JIRA_API_TOKEN")):
        return "", None
    proyecto = proyecto_arg or proyecto_jira(ctx)
    if not proyecto:
        return "", None
    enviar(ctx)  # DEC-05: primero la cola (solo delta); lo que no salga no se baja
    respaldos = _esquema_cfg(ctx, "respaldos").get("Expediente") or {}
    # Sin esos dos estados, nombrarlos en el JQL da 400 (o no filtra nada): se usa la categoría.
    abiertos_jql = "statusCategory != Done" if {"completado", "useless"} & set(respaldos) else "status NOT IN (Completado, Useless)"
    cerrados = set(CERRADOS) | {respaldos[c].lower() for c in CERRADOS if c in respaldos}
    try:
        res = buscar_todo(f'project = {proyecto} AND {jql_tipo(ctx, "Expediente")} '  # el filtro TK-DEL-NNNN es local: summary ~ "TK-DEL" no matchea 'TK-DEL-0002 …' en Jira real
                          f"AND {abiertos_jql} ORDER BY updated DESC", "summary,status,updated")
    except Exception as e:  # Jira caído, 4xx, respuesta rota: no se toca nada
        return f"Jira no respondió: {getattr(e, 'message', e)}", None
    pref = re.escape(store.nomenclatura(ctx)[0])
    try:  # AC-11: el mayor id visto en Jira, también cerrados, para que siguiente_id no lo repita
        vistos = buscar_todo(f'project = {proyecto} AND {jql_tipo(ctx, "Expediente")} ORDER BY created DESC', "summary")
        mayor = max((int(m.group(1)) for i in vistos
                     if (m := re.match(rf"{pref}-(\d+)", i["fields"].get("summary") or ""))), default=0)
    except Exception:
        mayor = 0
    if not ctx.home.is_dir():
        store.init_delivery(ctx, None)
    cfg_path = ctx.home / "config.json"
    cfg = cargar_json(cfg_path) if cfg_path.is_file() else {}
    jcfg = dict(cfg.get("jira") or {})
    if proyecto_arg:
        jcfg["proyecto"] = proyecto
    if mayor > int(jcfg.get("max_id") or 0):
        jcfg["max_id"] = mayor
    if jcfg != (cfg.get("jira") or {}):
        guardar_json(cfg_path, cfg | {"jira": jcfg})
    abiertos = []
    for i in res:
        f = i["fields"]
        m = re.match(rf"{pref}-\d+", f.get("summary") or "")
        if m and (f.get("status") or {}).get("name", "").lower() not in cerrados:
            abiertos.append((f.get("updated") or "", m.group(), i["key"]))
    bajados, avisos, sesion, cola = [], [], None, _cola(ctx)
    for _, id_, key in sorted(abiertos):  # el último modificado queda al final
        if id_ in cola:  # DEC-05: no se pudo enviar, lo local no se pisa
            err = (cola.get(id_) or {}).get("error") if isinstance(cola.get(id_), dict) else None
            avisos.append(f"{id_} no se bajó: tiene cambios sin enviar"
                          + (f" y la cola dio error ({err}): `tako jira cola --reintentar`." if err else "."))
            continue
        try:
            exp, ses = _bajar_uno(ctx, key, id_)
        except (TakoError, ValueError, KeyError) as e:
            avisos.append(f"{id_} no se bajó: {getattr(e, 'message', e)}")
            continue
        store.guardar_documento_expediente(ctx, exp)
        tab = store.cargar_tablero(ctx)
        store._sync(tab, exp, None)
        store.guardar_tablero(ctx, tab)
        bajados.append(id_)
        sesion = ses
    if sesion is not None:
        guardar_texto(ctx.home / "sesion.md", sesion + "\n")
    # L6: bajar no fija el activo; el último modificado no es el que se estaba trabajando.
    cabeza = f"JIRA bajó {len(bajados)} expediente(s): {', '.join(bajados)}." if bajados \
        else f"JIRA: sin expedientes abiertos que bajar en {proyecto}."
    return "\n".join([cabeza] + avisos), (bajados[-1] if bajados else None)


# ---------- setup, probar, reglas y lote (S3) ----------

_ID = re.compile(r"([A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)*)-(\d+)\b")


def _proyecto_cfg(ctx: Ctx) -> str:
    p = str((_config(ctx).get("jira") or {}).get("proyecto") or "")
    if p in ("", SIN_JIRA):
        raise TakoError("falta el proyecto Jira: `tako jira setup PM` o `tako jira proyecto PM`.")
    return p


def nomenclatura_de(resumenes: list[str]) -> dict[str, dict]:
    """prefijo → {"n": issues, "max": mayor número, "digitos": ancho}. Cuenta los cerrados también."""
    pats: dict[str, dict] = {}
    for r in resumenes:
        if m := _ID.match(r or ""):
            p = pats.setdefault(m.group(1), {"n": 0, "max": 0, "digitos": len(m.group(2))})
            p["n"] += 1
            p["max"] = max(p["max"], int(m.group(2)))
    return pats


def _mapear(reales: list[str], defaults: dict) -> dict:
    """estado tako → nombre exacto en Jira, solo los que existen (no inventa)."""
    por_min = {n.lower(): n for n in reales}
    return {k: por_min[v.lower()] for k, v in defaults.items() if v.lower() in por_min}


def setup(ctx: Ctx, clave: str | None, prefijo: str | None = None) -> str:
    """Solo lectura en Jira: lee el esquema y la nomenclatura del proyecto y los escribe en config.jira."""
    if clave:
        fijar_proyecto(ctx, clave)
    proyecto = _proyecto_cfg(ctx)
    cfg = _config(ctx)
    jcfg = dict(cfg.get("jira") or {})
    lineas = [f"jira setup {proyecto} (solo lectura en Jira; escribí config.jira)"]
    crudos = _tipos_de(proyecto)
    tipos = {t["name"]: t["id"] for t in crudos}
    mapeo = {t: m for t, m in _mapeo(ctx).items() if m["tipo"] in tipos}
    for t in NECESARIOS:
        lineas.append(f"✓ tipo {t} → {mapeo[t]['tipo']} + etiqueta {mapeo[t]['label']}" if t in mapeo else
                      f"✓ tipo {t}" if t in tipos else
                      f"✗ tipo {t}: no existe en {proyecto}; `tako jira mapear` propone una etiqueta sobre un tipo que ya existe")
    e = _leer_esquema(proyecto, crudos, mapeo, _fijas(ctx))
    estados = _mapear(e["estados"].get("Expediente", []), ESTADO_JIRA)
    tareas = _mapear(e["estados"].get("Subtask", []), TAREA_JIRA)
    for tipo, defaults, hallados in (("Expediente", ESTADO_JIRA, estados), ("Subtask", TAREA_JIRA, tareas)):
        faltan = sorted({v for k, v in defaults.items() if k not in hallados})
        usa = [f"{v} → {e['respaldos'][tipo][v.lower()]}" for v in faltan if v.lower() in (e["respaldos"].get(tipo) or {})]
        lineas.append(f"✓ estados de {tipo}" if not faltan else
                      f"✗ estados de {tipo}: faltan {', '.join(faltan)} "
                      + (f"(se usa {', '.join(usa)})" if usa else "(queda el nombre de Tako hasta que existan)"))
    links = [l["name"] for l in (pedir("GET", "/rest/api/2/issueLinkType") or {}).get("issueLinkTypes") or []]
    lineas.append("✓ link Relates" if "Relates" in links else "✗ link Relates: no existe; Tako vincula con ese tipo")
    campos = e["campos"]
    for t in NECESARIOS:
        if campos.get(t):
            lineas.append(f"· {t} pide: {', '.join(campos[t])}")
        if e["omitidos"].get(t):
            lineas.append(f"· {t} no acepta: {', '.join(e['omitidos'][t])} (Tako no lo manda)")
    epics = buscar_todo(f"project = {proyecto} AND {jql_tipo(ctx, 'Epic')} AND statusCategory != Done", "summary") \
        if "Epic" in e["estados"] else []
    lineas.append(f"· Epics abiertos: {len(epics)}" + (f" ({', '.join(e['key'] for e in epics[:10])})" if epics else ""))
    resumenes = [i["fields"].get("summary") or "" for i in buscar_todo(
        f"project = {proyecto} AND {jql_tipo(ctx, 'Expediente')} ORDER BY created DESC", "summary")] if "Expediente" in e["estados"] else []
    pats = nomenclatura_de(resumenes)
    elegido = prefijo.upper() if prefijo else next(iter(pats)) if len(pats) == 1 else "TK-DEL" if not pats else None
    if elegido is None:
        lineas.append("✗ nomenclatura: el proyecto mezcla patrones: "
                      + ", ".join(f"{p}-{'N' * d['digitos']} ({d['n']})" for p, d in sorted(pats.items(), key=lambda x: -x[1]["n"]))
                      + f". ¿Cuál sigue? `tako jira setup {proyecto} --prefijo P`")
    else:
        d = pats.get(elegido) or {"n": 0, "max": 0, "digitos": 4}
        jcfg["nomenclatura"] = {"prefijo": elegido, "digitos": d["digitos"]}
        jcfg["max_id"] = d["max"]
        origen = f"{d['n']} issue(s) en {proyecto}" if d["n"] else "sugerencia de Tako: el proyecto no tiene una"
        lineas.append(f"✓ nomenclatura {elegido}-{'N' * d['digitos']} ({origen}) · próxima clave "
                      f"{elegido}-{d['max'] + 1:0{d['digitos']}d}. Confirmá con el usuario; otra: --prefijo P")
    jcfg.update(tipos=tipos, estados=estados, tareas=tareas, links=links, campos=campos, esquema=_esquema_guardable(proyecto, e))
    guardar_json(ctx.home / "config.json", cfg | {"jira": jcfg})
    return "\n".join(lineas)


def probar() -> str:
    yo = pedir("GET", "/rest/api/2/myself") or {}
    return f"✓ credenciales de Jira: {yo.get('displayName') or yo.get('accountId') or '?'}"


# ---------- verificar (solo lectura) ----------

PERMISOS = ("BROWSE_PROJECTS", "CREATE_ISSUES", "EDIT_ISSUES", "TRANSITION_ISSUES", "LINK_ISSUES", "CREATE_ATTACHMENTS", "ADD_COMMENTS")
PERMISOS_OPCIONALES = ("DELETE_ISSUES", "ADMINISTER_PROJECTS")


def _host() -> str:
    try:
        u = urllib.parse.urlsplit(os.environ.get("JIRA_URL", "").strip())
        return (u.hostname or "").lower() + (f":{u.port}" if u.port not in (None, 443) else "")
    except ValueError:
        return ""


def _huella(ctx: Ctx, prefijo: str) -> str:
    proyecto, host = proyecto_jira(ctx), _host()
    if not proyecto or not host:
        return ""
    email = hashlib.sha256(os.environ["JIRA_EMAIL"].strip().lower().encode("utf-8")).hexdigest()
    datos = json.dumps([host, email, proyecto, _mapeo(ctx), prefijo], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(datos.encode("utf-8")).hexdigest()


def huella(ctx: Ctx) -> str:
    """A qué sitio, cuenta, proyecto y mapeo corresponde una verificación. Sin red y sin el token (rotarlo no la invalida).
    "" si falta una credencial o el proyecto."""
    from takolib.store import nomenclatura

    return _huella(ctx, nomenclatura(ctx)[0])


def _anotar(lista: list[dict], codigo: str, detalle: str, reparar: str) -> None:
    lista.append({"codigo": codigo, "detalle": " ".join(redactar(detalle)[0].split())[:400], "reparar": reparar})


def verificar(ctx: Ctx) -> dict:
    """Comprueba contra Jira todo lo que Tako necesita de este proyecto. Solo lee, y nunca levanta: lo que encuentra va en
    `problemas` (no se puede trabajar) y `avisos`, los dos como {codigo, detalle, reparar}. `transitorio` dice que Jira no
    contestó o no dejó entrar: no invalida una verificación anterior."""
    r: dict = {"ok": False, "verificado_en": ahora(), "huella": huella(ctx), "endpoint": _host(), "cuenta": "",
               "proyecto": {"id": "", "key": "", "nombre": "", "estilo": ""}, "permisos": {}, "tipos": {}, "mapeo": _mapeo(ctx),
               "mapeo_propuesto": {}, "estados": {}, "tareas": {}, "links": [], "campos": {},
               "esquema": {}, "paginacion": {"paginas": 0, "issues": 0, "ok": False},
               "nomenclatura": {"prefijo": "", "digitos": 4, "max": 0}, "problemas": [], "avisos": [], "transitorio": False}
    try:
        _verificar(ctx, r)
    except JiraError as e:
        r["transitorio"] = _es_transitorio(e)
        if r["transitorio"]:
            _anotar(r["problemas"], "jira_inaccesible", e.message, {
                401: "revisá JIRA_EMAIL y JIRA_API_TOKEN (¿el token venció?) y abrí una sesión nueva",
                403: "revisá en Jira que la cuenta tenga acceso al sitio y al proyecto",
                429: "Jira limitó los pedidos: esperá unos minutos y volvé a verificar",
            }.get(e.status, "revisá la red y JIRA_URL, y volvé a verificar"))
        else:
            _anotar(r["problemas"], "lectura_fallida", e.message, "revisá que JIRA_URL sea la raíz del sitio (https://EMPRESA.atlassian.net)")
    except Exception as e:  # una respuesta con otra forma no puede tirar el alta
        _anotar(r["problemas"], "respuesta_inesperada", f"Jira contestó algo que Tako no entiende ({type(e).__name__}).",
                "revisá que JIRA_URL apunte a Jira Cloud")
    r["ok"] = not r["problemas"]
    return r


def _verificar(ctx: Ctx, r: dict) -> None:
    problemas, avisos = r["problemas"], r["avisos"]
    clave = str(_jira_cfg(ctx).get("proyecto") or "").strip()
    if clave in ("", SIN_JIRA):
        return _anotar(problemas, "sin_proyecto", "falta el proyecto Jira de este repo.", "`tako jira proyecto CLAVE`")
    faltan = [v for v in VARIABLES if not os.environ.get(v)]
    if faltan:
        return _anotar(problemas, "faltan_credenciales", f"faltan credenciales de Jira: {', '.join(faltan)}.",
                       f"cargalas en tu usuario ({COMO_CARGAR}) y abrí una sesión nueva")
    try:
        _cred()
    except TakoError as e:
        return _anotar(problemas, "credenciales_invalidas", e.message, "corregí JIRA_URL (https://EMPRESA.atlassian.net)")
    # Primero la identidad: con credenciales malas Jira contesta 404 en el proyecto, como si no existiera.
    r["cuenta"] = hashlib.sha256(str(pedir("GET", "/rest/api/3/myself")["accountId"]).encode("utf-8")).hexdigest()[:12]
    try:
        p = pedir("GET", f"/rest/api/3/project/{clave}")
    except JiraError as e:
        if e.status != 404:
            raise
        return _anotar(problemas, "proyecto_inexistente", f"el proyecto {clave} no existe o la cuenta no lo ve.",
                       "`tako jira proyecto CLAVE` con la clave correcta, o pedí acceso al proyecto")
    r["proyecto"] = {"id": str(p.get("id") or ""), "key": p["key"], "nombre": p.get("name") or "", "estilo": p.get("style") or ""}
    if p["key"] != clave:  # Jira redirige la clave vieja, pero los issues nuevos salen con la otra
        _anotar(problemas, "proyecto_renombrado", f"{clave} ahora se llama {p['key']}.", f"`tako jira proyecto {p['key']}`")
    if p.get("archived"):
        _anotar(problemas, "proyecto_archivado", f"{clave} está archivado: es de solo lectura.", "restauralo en Jira o elegí otro proyecto")

    pide = ",".join(PERMISOS + PERMISOS_OPCIONALES)
    dados = pedir("GET", f"/rest/api/3/mypermissions?projectKey={clave}&permissions={pide}")["permissions"]
    r["permisos"] = {x: bool((dados.get(x) or {}).get("havePermission")) for x in PERMISOS + PERMISOS_OPCIONALES}
    for x in PERMISOS:
        if not r["permisos"][x]:
            _anotar(problemas, "permiso_faltante", f"la cuenta no tiene {x} en {clave}.", f"pedile ese permiso a quien administra {clave}")
    for x in PERMISOS_OPCIONALES:
        if not r["permisos"][x]:
            _anotar(avisos, "permiso_opcional", f"la cuenta no tiene {x} en {clave}: Tako trabaja igual.",
                    "solo hace falta para borrar issues o administrar el proyecto")

    e = _verificar_esquema(ctx, r, clave, p["issueTypes"])
    r["links"] = [l["name"] for l in pedir("GET", "/rest/api/3/issueLinkType")["issueLinkTypes"]]
    if "Relates" not in r["links"]:
        _anotar(problemas, "link_faltante", "no existe el tipo de vínculo Relates, que Tako usa para relacionar issues.",
                "quien administra Jira lo crea en Ajustes → Incidencias → Vinculación de incidencias")
    _verificar_paginas(ctx, r, clave, "Expediente" in e["estados"])


def _verificar_esquema(ctx: Ctx, r: dict, clave: str, tipos: list[dict]) -> dict:
    """Tipos, estados y campos."""
    problemas, avisos, jcfg = r["problemas"], r["avisos"], _jira_cfg(ctx)
    r["tipos"] = ids = {t["name"]: str(t["id"]) for t in tipos}
    crudo, mapeo = jcfg.get("mapeo") or {}, {t: m for t, m in _mapeo(ctx).items() if m["tipo"] in ids}
    for t in (crudo if isinstance(crudo, dict) else ()):
        if t not in mapeo:
            _anotar(problemas, "tipo_mapeo_invalido", f"el mapeo de {t} está mal escrito o apunta a un tipo que {clave} no tiene.",
                    "`tako jira mapear --aplicar`")
    propuesta, nuevos, _ = _propuesta(ctx, tipos)
    faltan = [t for t in NECESARIOS if t not in ids and t not in mapeo]
    if faltan:
        r["mapeo_propuesto"] = propuesta if nuevos else {}
    for t in faltan:
        _anotar(problemas, "tipo_faltante", f"{clave} no tiene el tipo {t}.",
                f"`tako jira mapear --aplicar` lo guarda como {propuesta[t]['tipo']} con la etiqueta {propuesta[t]['label']}" if t in propuesta
                else f"habilitá {_QUE_NIVEL[_nivel_de(t)]} en el proyecto: no hay un tipo de ese nivel sobre el que etiquetar")
    if "Defect" not in ids and "Defect" not in mapeo:
        _anotar(avisos, "tipo_opcional", f"{clave} no tiene el tipo Defect: Tako no va a cerrar los defectos vinculados.", "`tako jira mapear`")

    fijas = jcfg.get("etiquetas") or []
    if not isinstance(fijas, list) or not all(_etiqueta_ok(x) for x in fijas):
        _anotar(problemas, "etiqueta_invalida", "config.jira.etiquetas tiene que ser una lista de etiquetas sin espacios ni comas.",
                "corregila en delivery/config.json")
    e = _leer_esquema(clave, tipos, mapeo, _fijas(ctx))
    r["campos"], r["esquema"] = e["campos"], _esquema_guardable(clave, e)
    for nombre, tipo, defaults in (("estados", "Expediente", ESTADO_JIRA), ("tareas", "Subtask", TAREA_JIRA)):
        reales = {n.lower(): n for n in e["estados"].get(tipo, [])} | (e["respaldos"].get(tipo) or {})
        r[nombre] = {k: reales.get(v.lower(), v) for k, v in defaults.items()}

    for t in e["estados"]:
        if e["sin_respaldo"][t]:
            _anotar(problemas, "estado_faltante", f"el workflow de {t} no tiene {', '.join(e['sin_respaldo'][t])} ni un estado equivalente.",
                    "agregá al workflow un estado en curso y uno finalizado")
        usa = [f"{c} → {e['respaldos'][t][c.lower()]}" for c in USA_ESTADOS[t] if c.lower() in e["respaldos"][t]]
        if usa:
            _anotar(avisos, "estado_con_respaldo", f"{t} no tiene todos los estados de Tako; se usa {', '.join(usa)}.",
                    "agregá los estados al workflow si los querés distinguir")
        if e["omitidos"].get(t):
            _anotar(avisos, "campo_omitido", f"{t} no acepta {', '.join(e['omitidos'][t])}: Tako no lo manda (queda en tako-l0.json).",
                    "agregá los campos a la pantalla de alta si los querés ver en Jira")
        if e["obligatorios"].get(t):
            _anotar(problemas, "campo_obligatorio", f"{t} exige {', '.join(e['obligatorios'][t])}, que Tako no sabe completar.",
                    "quitale la obligación o ponele un valor por defecto en Jira")
        if t in e["sin_labels"]:
            _anotar(problemas, "campo_etiquetas", f"{t} no acepta etiquetas y el mapeo o config.jira.etiquetas las necesita.",
                    "agregá el campo Etiquetas a la pantalla de alta")
        # El envío usa lo guardado, no lo recién leído: si difieren en algo del camino normal, fallaría.
        antes, nuevo = _esquema_cfg(ctx, "respaldos").get(t) or {}, e["respaldos"][t]
        cambio = [c for c in USA_ESTADOS[t] if antes.get(c.lower()) != nuevo.get(c.lower()) and c.lower() not in OPCIONALES]
        if cambio or set(_esquema_cfg(ctx, "omitidos").get(t) or []) != set(e["omitidos"].get(t) or []):
            _anotar(problemas, "esquema_desactualizado", f"los estados o campos de {t} en {clave} no son los que Tako tiene guardados.",
                    "`tako jira setup`")
    return e


def _verificar_paginas(ctx: Ctx, r: dict, clave: str, hay_tipo: bool) -> None:
    """Nomenclatura sobre todos los Expedientes, y de paso la paginación real."""
    from takolib import store

    vistos = buscar_todo(f"project = {clave} AND {jql_tipo(ctx, 'Expediente')} ORDER BY created DESC", "summary") if hay_tipo else Pagina()
    ok = vistos.completa
    if vistos.paginas == 1:  # con pocos issues no se llegó a pedir una segunda página: se prueba de a uno
        jql = f"project = {clave} ORDER BY created DESC"
        uno = _pagina(jql, 1, "summary")
        dos = _pagina(jql, 1, "summary", uno.siguiente) if uno.siguiente else Pagina()
        ok = ok and uno.completa and not (dos and dos[0]["key"] == uno[0]["key"])
    r["paginacion"] = {"paginas": vistos.paginas, "issues": len(vistos), "ok": ok}
    if not ok:
        _anotar(r["problemas"], "paginacion_incompleta", f"Jira no entregó todas las páginas de {clave}: se leyeron {len(vistos)} issues.",
                "volvé a verificar; si se repite, revisá si un proxy altera las respuestas")

    por_id: dict[str, list[tuple[str, str]]] = {}
    for i in vistos:
        resumen = i["fields"].get("summary") or ""
        if m := _ID.match(resumen):
            por_id.setdefault(m.group(0), []).append((i["key"], resumen))
    pats = nomenclatura_de([i["fields"].get("summary") or "" for i in vistos])
    guardada = (_jira_cfg(ctx).get("nomenclatura") or {}).get("prefijo")
    if not guardada and len(pats) > 1:
        return _anotar(r["problemas"], "nomenclatura_ambigua", f"{clave} mezcla nomenclaturas: {', '.join(sorted(pats))}.",
                       f"elegí una: `tako jira setup {clave} --prefijo P`")
    prefijo, digitos = store.nomenclatura(ctx) if guardada or not pats else (next(iter(pats)), next(iter(pats.values()))["digitos"])
    r["nomenclatura"] = {"prefijo": prefijo, "digitos": digitos, "max": (pats.get(prefijo) or {"max": 0})["max"]}
    r["huella"] = _huella(ctx, prefijo)  # quien guarde la nomenclatura detectada no invalida esta verificación
    if prefijo == clave:
        _anotar(r["problemas"], "nomenclatura_colision", f"el prefijo {prefijo} es la clave del proyecto: {prefijo}-1234 sería a la vez un expediente y un issue.",
                f"elegí otro: `tako jira setup {clave} --prefijo P`")
    locales = {x["id"]: x for x in store.listar_expedientes(ctx) if not x.get("_roto") and x.get("estado") not in ("hecha", "abandonada")}
    for id_, hits in por_id.items():
        if id_ in locales:
            propia = (locales[id_].get("jira") or {}).get("key")
            resumen = redactar(f"{id_} {locales[id_].get('titulo') or ''}".strip())[0]  # sin key: un alta cortada tras crear
            ajenos = [k for k, s in hits if (k != propia if propia else s != resumen)]
            if ajenos:
                _anotar(r["problemas"], "nomenclatura_colision", f"{id_} ya existe en {clave} como {', '.join(ajenos[:5])} y no es el de este repo.",
                        f"usá otro prefijo para los expedientes de este repo: `tako jira setup {clave} --prefijo P`")
    repetidos = [x for x, hits in por_id.items() if len(hits) > 1 and x not in locales and x.startswith(f"{prefijo}-")]
    if repetidos:
        _anotar(r["avisos"], "nomenclatura_duplicada", f"{clave} tiene más de un issue con el mismo id: {', '.join(sorted(repetidos)[:5])}.",
                "renombrá el que sobra en Jira")


# ---------- reglas y lote ----------

def _violaciones(ctx: Ctx, proyecto: str, r: dict) -> list[str]:
    """Regla como dato: jql (todo resultado viola), hijos (padre en estado ⇔ hijos en la lista), vinculo
    (issuetype con un vinculado abierto debe estar en estado). Los tipos y estados de Tako van traducidos al proyecto."""
    est = lambda i: ((i["fields"].get("status") or {}).get("name") or "")
    t = r.get("tipo")
    if t == "jql":
        return [f"{i['key']} {i['fields'].get('summary') or ''}".strip()
                for i in buscar_todo(r["jql"].replace("{proyecto}", proyecto), "summary")]
    if t == "hijos":
        padres = buscar_todo(f'project = {proyecto} AND {jql_tipo(ctx, r["padre"], comillas=True)}', "summary,status")
        hijos: list[dict] = []
        for n in range(0, len(padres), 50):  # de a 50: la lista va en la URL
            hijos += buscar_todo(f"parent in ({', '.join(p['key'] for p in padres[n:n + 50])})", "status,parent")
        estado, malos = _estado_real(ctx, r["padre"], r["estado"]), []
        ok = {h.lower() for h in r["hijos"]} | {_estado_real(ctx, t_, h).lower() for t_ in TIPOS_TAKO for h in r["hijos"]}
        for p in padres:
            abiertos = [f"{h['key']} ({est(h)})" for h in hijos
                        if (h["fields"].get("parent") or {}).get("key") == p["key"] and est(h).lower() not in ok]
            tiene = any((h["fields"].get("parent") or {}).get("key") == p["key"] for h in hijos)
            if est(p).lower() == estado.lower() and abiertos:
                malos.append(f"{p['key']} está en {est(p)} con hijos abiertos: {', '.join(abiertos)}")
            elif est(p).lower() != estado.lower() and tiene and not abiertos:
                malos.append(f"{p['key']} tiene todos los hijos cerrados y está en {est(p)}: va a {estado}")
        return malos
    if t == "vinculo":
        estado, malos = _estado_real(ctx, r["issuetype"], r["estado"]), []
        for i in buscar_todo(f'project = {proyecto} AND {jql_tipo(ctx, r["issuetype"], comillas=True)}', "summary,status,issuelinks"):
            if est(i).lower() == estado.lower():
                continue
            otros = [l.get("outwardIssue") or l.get("inwardIssue") or {} for l in i["fields"].get("issuelinks") or []]
            abiertos = [o["key"] for o in otros
                        if (((o.get("fields") or {}).get("status") or {}).get("statusCategory") or {}).get("key") != "done"
                        and es_tipo(ctx, o.get("key"), ((o.get("fields") or {}).get("issuetype") or {}).get("name"), r["vinculado"])]
            if abiertos:
                malos.append(f"{i['key']} está en {est(i)} con {r['vinculado']} abierto {', '.join(abiertos)}: va a {estado}")
        return malos
    raise TakoError(f"regla {r.get('nombre')}: tipo desconocido ({t}); usá jql, hijos o vinculo.")


def reglas(ctx: Ctx, verificar: bool) -> str:
    rs = (_config(ctx).get("jira") or {}).get("reglas") or []
    if not rs:
        return "sin reglas: config.jira.reglas está vacío."
    if not verificar:
        return "\n".join(f"- {r.get('nombre')}" for r in rs)
    proyecto, salida = _proyecto_cfg(ctx), []
    for r in rs:
        v = _violaciones(ctx, proyecto, r)
        salida.append(f"{'✗' if v else '✓'} {r.get('nombre')}" + "".join(f"\n  {x}" for x in v))
    return "\n".join(salida + ["(solo lectura: no se corrigió nada)"])


def lote(ctx: Ctx, archivo: str) -> str:
    """Un issue por línea JSON {id?, tipo, resumen, desc?, padre?, campos?: {Nombre: valor}, estado?}.
    El avance va a .local/lote-<archivo>.json después de cada paso (vía _sync): re-correrlo sigue sin duplicar."""
    proyecto, path = _proyecto_cfg(ctx), Path(archivo)
    if not path.is_file():
        raise TakoError(f"no existe {archivo}.")
    avance_path = ctx.home / ".local" / f"lote-{path.stem}.json"
    avance = cargar_json(avance_path) if avance_path.is_file() else {}
    items = avance.setdefault("items", {})
    antes = {k for k, v in items.items() if v.get("key")}
    vistos = []
    for n, texto in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not texto.strip():
            continue
        try:
            d = json.loads(texto)
            clave = str(d.get("id") or n)
            vistos.append(clave)
            campos = {"summary": d["resumen"]} | ({"description": d["desc"]} if d.get("desc") else {}) | (d.get("campos") or {})
            _sync(ctx, proyecto, avance, lambda: guardar_json(avance_path, avance), clave, d["tipo"], campos,
                  d.get("estado"), padre=d.get("padre"))
        except (TakoError, ValueError, KeyError) as e:
            raise TakoError(f"lote cortado en la línea {n}: {getattr(e, 'message', e)}. El avance quedó en "
                            f"{avance_path}; re-corré `tako jira lote {archivo}` y sigue desde ahí.") from None
    nuevos = [k for k in vistos if k not in antes]
    return f"lote {path.name}: {len(nuevos)} creado(s), {len(vistos) - len(nuevos)} ya estaban. Avance: {avance_path}"


# ---------- CLI ----------

def _proyecto(ctx: Ctx, args: Args) -> str:
    p = args.pop_val("--proyecto")
    if not p and (ctx.home / "config.json").is_file():
        p = ((cargar_json(ctx.home / "config.json") or {}).get("jira") or {}).get("proyecto")
    if not p or p == SIN_JIRA:
        raise TakoError("falta el proyecto Jira: --proyecto PM o `tako jira proyecto PM`.")
    return str(p)


def _pos(args: Args, que: str) -> str:
    if not args.items or args.items[0].startswith("--"):
        raise TakoError(f"falta {que}.")
    return args.items.pop(0)


def _uso_de(sub: str) -> str:
    return next((l.strip() for l in USO.splitlines()[1:] if l.split() and l.split()[0] == sub), "")


def limpiar_cola(ctx: Ctx, id_: str, sacar: bool = False) -> None:
    def cambio(cola: dict) -> None:
        if id_ in cola:
            cola.pop(id_) if sacar else cola[id_].pop("error", None)

    _en_cola(ctx, cambio)


def ver_cola(ctx: Ctx, reintentar: bool) -> tuple[str, dict]:
    cola = _cola(ctx)
    if reintentar and cola:
        _en_cola(ctx, lambda vigente: [e.pop("error", None) for e in vigente.values() if isinstance(e, dict)])
        enviar(ctx)
        cola = _cola(ctx)
    filas = [f"{i}: " + (f"error: {e['error']}" if isinstance(e, dict) and e.get("error") else "pendiente")
             for i, e in cola.items()]
    return "\n".join(filas) or "cola vacía", cola


def _texto_ver(i: dict) -> str:
    lineas = [f"{i['key']} [{i['tipo']}] {i['estado']} · {i['resumen']}"]
    if i["padre"]:
        lineas.append(f"padre: {i['padre']}")
    lineas += [f"{k}: {v}" for k, v in i["campos"].items()]
    for titulo in ("vinculos", "hijos", "adjuntos", "comentarios"):
        if i[titulo]:
            lineas.append(f"{titulo}:")
            lineas += [f"  {x}" for x in i[titulo]]
    # Texto multilínea (descripción, comentarios) indentado para que no se mezcle con los campos.
    return "\n".join(l.replace("\n", "\n    ") for l in lineas)


def despachar(ctx: Ctx, args: Args):
    sub = args.items.pop(0) if args.items else ""
    try:
        return _despachar(ctx, args, sub)
    except TakoError as e:
        linea = _uso_de(sub)
        if linea and e.message.startswith(("falta ", "sobra")):
            raise TakoError(f"{e.message} uso: tako jira {linea}") from None
        raise


def _despachar(ctx: Ctx, args: Args, sub: str):
    if sub == "reconciliar":
        return discrepancias.reconciliar(ctx, args, ["jira", "reconciliar", *args.items])
    if sub == "cola":
        reintentar = args.pop_flag("--reintentar")
        args.finish()
        return ver_cola(ctx, reintentar)
    if sub == "desvincular":
        a, b = _pos(args, "KEY"), _pos(args, "KEY")
        args.finish()
        return f"{a} ↮ {b}: {desvincular(a, b)} vínculo(s) borrado(s)"
    if sub == "asignar":
        key, quien = _pos(args, "KEY"), _pos(args, "yo|email|accountId")
        args.finish()
        asignar(key, quien)
        return f"{key} asignado a {quien}"
    if sub == "mover":
        key = _pos(args, "KEY")
        padre = args.pop_val("--padre")
        args.finish()
        if not padre:
            raise TakoError("falta --padre KEY_PADRE.")
        editar(key, {"parent": {"key": padre}})
        return f"{key} ahora cuelga de {padre}"
    if sub == "tipo":
        key, tipo = _pos(args, "KEY"), _pos(args, '"Tipo"')
        args.finish()
        real, labels = _real(ctx, tipo)
        cambiar_tipo(key, real)
        etiquetar(key, labels, sorted({m["label"] for m in _mapeo(ctx).values()} - set(labels)))
        return f"{key} ahora es {tipo}"
    if sub == "borrar":
        key = _pos(args, "KEY")
        args.finish()
        borrar(key)
        return f"{key} borrado"
    if sub == "proyecto":
        clave = args.items.pop(0) if args.items else None
        args.finish()
        return fijar_proyecto(ctx, clave)
    if sub == "setup":
        prefijo = args.pop_val("--prefijo")
        clave = args.items.pop(0) if args.items else None
        args.finish()
        return setup(ctx, clave, prefijo)
    if sub == "mapear":
        aplicar = args.pop_flag("--aplicar")
        args.finish()
        return mapear(ctx, aplicar)
    if sub == "probar":
        args.finish()
        return probar()
    if sub == "reglas":
        verificar = args.pop_flag("--verificar")
        args.finish()
        return reglas(ctx, verificar)
    if sub == "lote":
        archivo = _pos(args, "ARCHIVO.jsonl")
        args.finish()
        return lote(ctx, archivo)
    if sub == "ver":
        key = _pos(args, "KEY")
        args.finish()
        i = ver(key)
        return _texto_ver(i), i
    if sub == "buscar":
        texto = args.items.pop(0) if args.items and not args.items[0].startswith("--") else ""
        padre, abiertos = args.pop_val("--padre"), args.pop_flag("--abiertos")
        maximo = int(args.pop_val("--max") or 50)
        args.finish()
        jql = jql_de(texto, padre, abiertos)
        res = buscar(jql, maximo)
        filas = [{"key": x["key"], "tipo": x["fields"]["issuetype"]["name"], "estado": x["fields"]["status"]["name"],
                  "resumen": x["fields"]["summary"], "padre": (x["fields"].get("parent") or {}).get("key")} for x in res]
        texto = "\n".join(f"{r['key']} [{r['tipo']}] {r['estado']} · {r['resumen']}" + (f" (padre {r['padre']})" if r["padre"] else "")
                          for r in filas) or "sin resultados"
        return texto, filas
    if sub == "crear":
        tipo, resumen = _pos(args, "TIPO"), _pos(args, '"resumen"')
        proyecto = _proyecto(ctx, args)
        padre, desc = args.pop_val("--padre"), args.pop_val("--desc")
        campos = armar_campos(args.pop_all("--campo"))
        args.finish()
        key = _alta(ctx, proyecto, tipo, resumen, padre, desc, campos)
        return key, {"key": key}
    if sub == "editar":
        key = _pos(args, "KEY")
        campos = armar_campos(args.pop_all("--campo"))
        resumen, desc = args.pop_val("--resumen"), args.pop_val("--desc")
        if resumen:
            campos["summary"] = resumen
        if desc is not None:
            campos["description"] = desc
        args.finish()
        if not campos:
            raise TakoError('nada para editar: --campo "Nombre=valor", --resumen o --desc.')
        editar(key, _conservar(ctx, key, campos))
        return f"{key} editado ({len(campos)} campos)"
    if sub == "estado":
        key, destino = _pos(args, "KEY"), _pos(args, '"Estado destino"')
        texto = args.pop_val("--comentario")
        args.finish()
        final = transicionar(key, destino)  # si falla, levanta y no se comenta (J2)
        if texto:
            comentar(key, texto)
        return f"{key} → {final}" + (" (comentado)" if texto else "")
    if sub == "vincular":
        origen, destino = _pos(args, "KEY_ORIGEN"), _pos(args, "KEY_DESTINO")
        tipo = args.pop_val("--tipo") or "Relates"
        args.finish()
        vincular(origen, destino, tipo)
        return f"{origen} —{tipo}→ {destino}"
    if sub == "comentar":
        key, texto = _pos(args, "KEY"), _pos(args, '"texto"')
        args.finish()
        if texto == "-":
            import sys
            texto = sys.stdin.read()
        if not texto.strip():
            raise TakoError("comentario vacío.")
        return f"{key} comentario {comentar(key, texto)}"
    if sub == "comentarios":
        key = _pos(args, "KEY")
        ultimos = int(args.pop_val("--ultimos") or 10)
        args.finish()
        cs = comentarios(key, ultimos)
        return "\n".join(f"{c['autor']} {c['fecha']}: {c['texto']}" for c in cs) or "sin comentarios", cs
    if sub == "adjuntar":
        key = _pos(args, "KEY")
        archivos, args.items = args.items, []
        if not archivos:
            raise TakoError("falta ARCHIVO.")
        nombres = adjuntar(key, archivos)
        return f"{key} adjuntos: {', '.join(nombres)}"
    if sub == "campos":
        tipo = _pos(args, "TIPO")
        proyecto = _proyecto(ctx, args)
        args.finish()
        cs = campos_de(proyecto, _real(ctx, tipo)[0])
        return "\n".join(f"{c['nombre']}{'*' if c['obligatorio'] else ''} [{c['id']}]"
                         + (f" = {' / '.join(map(str, c['valores']))}" if c["valores"] else "") for c in cs), cs
    raise TakoError(USO)
