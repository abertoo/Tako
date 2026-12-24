"""Vista navegable del repo (ICM): un bloque delimitado en AGENTS.md que lleva a un índice y a vistas por tema.

Todo lo generado va entre marcas con su propio sha: si una persona edita adentro, el sha no cierra y Tako no lo pisa.
Lo que está afuera de las marcas es de la persona y no se toca nunca. Las vistas son proyecciones: la verdad está en
Jira, en state.db y en el código.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

from takolib.ctx import Ctx
from takolib.util import cargar_json, guardar_texto

_BLOQUE = re.compile(r"<!-- tako:inicio sha=([0-9a-f]{12}) -->\n(.*?)<!-- tako:fin -->\n?", re.DOTALL)
_MARCA = "<!-- tako:inicio"
VISTAS = ("sistema", "componentes", "procesos", "conocimiento", "decisiones", "capacidades", "agentes", "trabajo", "testing", "recuperacion")


def _sha(cuerpo: str) -> str:
    return hashlib.sha256(cuerpo.encode("utf-8")).hexdigest()[:12]


def _armar(cuerpo: str) -> str:
    cuerpo = cuerpo.strip("\n") + "\n"
    return f"<!-- tako:inicio sha={_sha(cuerpo)} -->\n{cuerpo}<!-- tako:fin -->\n"


def estado_bloque(path: Path) -> str:
    """'falta' | 'ok' | 'editado' (una persona cambió el bloque generado)."""
    try:
        texto = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError):
        return "falta" if not path.is_file() else "editado"
    m = _BLOQUE.search(texto)
    if not m:
        return "editado" if _MARCA in texto else "falta"
    return "ok" if _sha(m.group(2)) == m.group(1) else "editado"


def poner_bloque(path: Path, cuerpo: str) -> str:
    """Inserta o actualiza el bloque. Devuelve 'igual' | 'escrito' | 'conflicto'. Conserva los saltos de línea del archivo."""
    nuevo, est = _armar(cuerpo), estado_bloque(path)
    if est == "editado":
        return "conflicto"
    crudo = path.read_bytes().decode("utf-8") if path.is_file() else ""
    crlf = "\r\n" in crudo
    texto = crudo.replace("\r\n", "\n")
    if est == "ok":
        final = _BLOQUE.sub(lambda _: nuevo, texto, count=1)
    else:
        final = (texto.rstrip("\n") + "\n\n" if texto.strip() else "") + nuevo
    if final == texto:
        return "igual"
    if crlf:
        final = final.replace("\n", "\r\n")
        path.write_bytes(final.encode("utf-8"))
    else:
        guardar_texto(path, final)
    return "escrito"


def _json(path: Path) -> dict:
    try:
        d = cargar_json(path)
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _lista(filas: list[str], vacio: str) -> str:
    return "\n".join(f"- {f}" for f in filas) if filas else f"- [desconocido] {vacio}"


def _comandos(inv: dict, clase: str) -> list[str]:
    salida = []
    for c in (inv.get("comandos") or {}).get(clase) or []:
        nivel = "observado" if c.get("confianza") == "declarado" else "inferido"
        salida.append(f"[{nivel}] `{c.get('comando')}` ({c.get('fuente')})")
    return salida


def _vistas(ctx: Ctx) -> dict[str, str]:
    from takolib import capacidades, conocimiento, perfiles

    h = ctx.home.name
    inv, mapa = _json(ctx.home / "inventario.json"), _json(ctx.home / "mapa" / "mapa.json")
    archivos = mapa.get("archivos") if isinstance(mapa.get("archivos"), dict) else {}
    stack = [f"[observado] {s.get('nombre')}" + (f" {s['version']}" if s.get("version") else "") + f" ({s.get('fuente')})"
             for s in inv.get("stack") or []]
    interfaz = inv.get("interfaz") or {}
    caras = [n for n, k in (("interfaz web", "web"), ("API", "api")) if interfaz.get(k)]
    datos = inv.get("datos") or {}
    carpetas: dict[str, int] = {}
    for a in archivos:
        carpetas[a.split("/", 1)[0] if "/" in a else "(raíz)"] = carpetas.get(a.split("/", 1)[0] if "/" in a else "(raíz)", 0) + 1
    centrales = sorted(((len(e.get("importado_por") or []), a) for a, e in archivos.items() if isinstance(e, dict)), reverse=True)[:8]
    flujos = mapa.get("flujos") if isinstance(mapa.get("flujos"), list) else []
    adr = sorted({p.parent.relative_to(ctx.project).as_posix() for d in ("docs", "doc", "diseno", "architecture")
                  for p in (ctx.project / d).glob("**/ADR-*.md")} | {p.parent.relative_to(ctx.project).as_posix()
                  for d in ("docs", "doc") for p in (ctx.project / d).glob("**/adr/*.md")})
    desconocido = [str(x) for x in inv.get("desconocido") or []]
    return {
        "sistema": "# Sistema\n\n## Stack\n" + _lista(stack, "no se encontró un manifiesto de dependencias")
        + "\n\n## Se usa por\n" + _lista([f"[observado] {c}" for c in caras], "no hay evidencia de una interfaz web ni de una API")
        + "\n\n## Datos\n" + _lista([f"[observado] motor {m}" for m in datos.get("motores") or []]
                                    + [f"[observado] migraciones en `{m}`" for m in datos.get("migraciones") or []], "sin motor ni migraciones a la vista")
        + "\n\n## Integración continua\n" + _lista([f"[observado] {c.get('sistema')} (`{c.get('archivo')}`)" for c in inv.get("ci") or []], "sin CI a la vista")
        + ("\n\n## Sin determinar\n" + _lista(desconocido, "") if desconocido else ""),
        "componentes": "# Componentes\n\n## Paquetes\n" + _lista([f"[observado] `{p.get('ruta')}` {p.get('nombre') or ''} ({p.get('gestor')})" for p in inv.get("paquetes") or []], "un solo paquete o ninguno declarado")
        + "\n\n## Carpetas con código\n" + _lista([f"`{c}/` · {n} archivos" if c != "(raíz)" else f"raíz · {n} archivos" for c, n in sorted(carpetas.items(), key=lambda x: (-x[1], x[0]))[:15]], "el mapa está vacío")
        + "\n\n## Archivos de los que más dependen otros\n" + _lista([f"`{a}` · lo importan {n}" for n, a in centrales if n], "sin relaciones detectadas")
        + f"\n\nBuscar un símbolo: `tako mapa buscar TEXTO`. Impacto de un cambio: `tako mapa impacto RUTA`.",
        "procesos": "# Procesos\n\nFlujos que confirmó una persona. Agregar o corregir: `tako mapa flujos`.\n\n"
        + _lista([f"[confirmado] **{f.get('nombre')}** · {f.get('descripcion') or 'sin descripción'}" for f in flujos if isinstance(f, dict)], "nadie confirmó flujos todavía"),
        "conocimiento": conocimiento.vista(ctx),
        "decisiones": "# Decisiones\n\nLas decisiones de trabajo mandan desde Jira; acá está dónde mirar.\n\n"
        + _lista([f"[observado] registros de arquitectura en `{a}/`" for a in adr], "no hay registros de arquitectura en el repo")
        + f"\n- Del expediente activo: `tako get decisiones`.\n- Hechos durables del proyecto: [{h}/proyecto.md](../proyecto.md).",
        "capacidades": "# Capacidades\n\n" + "\n".join(f"- {l}" for l in capacidades.texto(ctx).splitlines())
        + "\n\nUna capacidad inhabilitada no se usa. Cambiar la selección: `tako init --capacidades …`.",
        "agentes": "# Agentes\n\nControl coordina y habla con la persona. Cada perfil nace con un paquete y muere al entregar.\n\n| Perfil | Rol | Versión | Estado |\n|---|---|---|---|\n"
        + "\n".join(f"| {n} | {p.get('rol')} | {p.get('version')} | {p.get('estado')} |" for n, p in sorted(perfiles.cargar(ctx)["perfiles"].items())),
        "trabajo": "# Trabajo activo\n\nEsta vista no copia el estado para no quedar vieja.\n\n- Abiertos, locks y cola: `tako tablero`.\n- Expediente activo: `tako get`.\n- Qué sigue: `tako siguiente`.\n- Requerimientos y defectos: Jira.",
        "testing": "# Testing\n\n## Probar\n" + _lista(_comandos(inv, "probar"), "no se encontró un comando de pruebas declarado")
        + "\n\n## Construir\n" + _lista(_comandos(inv, "construir"), "no se encontró")
        + "\n\n## Ejecutar\n" + _lista(_comandos(inv, "ejecutar"), "no se encontró")
        + "\n\n## Revisar estilo\n" + _lista(_comandos(inv, "lint"), "no se encontró")
        + "\n\nUn comando inferido sale de una convención: confirmalo antes de usarlo como evidencia. La evidencia se registra con `tako evidencia registrar --ac AC-01 -- COMANDO`.",
        "recuperacion": "# Recuperación\n\n- Estado del alta y reparación: `tako arranque`, después `tako init`.\n- Retomar un expediente: `tako restart`.\n- Integridad de la base: `tako doctor`.\n- Deshacer una migración: `tako migrar --rollback`.\n- Jira caído: el estado se conserva y el avance se bloquea hasta que responda.",
    }


def _indice(ctx: Ctx) -> str:
    titulos = {"sistema": "Qué es, con qué está hecho y qué no se sabe", "componentes": "Paquetes, carpetas y archivos centrales",
               "procesos": "Flujos confirmados", "conocimiento": "Qué se sabe del negocio y del sistema, con su fuente", "decisiones": "Dónde están las decisiones", "capacidades": "Especialistas elegidos y disponibles",
               "agentes": "Perfiles y versiones", "trabajo": "Qué está en curso", "testing": "Cómo se prueba, construye y ejecuta",
               "recuperacion": "Cómo retomar o reparar"}
    filas = "\n".join(f"| {titulos[v]} | [vistas/{v}.md](vistas/{v}.md) |" for v in VISTAS)
    return ("# Índice\n\nLeé solo la vista que necesitás. Cada dato dice de dónde sale: confirmado (una persona), observado (está en un "
            f"archivo), inferido (convención) o desconocido.\n\n| Para saber | Leé |\n|---|---|\n{filas}\n| Hechos durables del proyecto | [proyecto.md](proyecto.md) |")


def _agents(ctx: Ctx) -> str:
    h = ctx.home.name
    return (f"## Tako Delivery\n\nEl trabajo de este repo se lleva con Tako. Las reglas de arriba y de cada carpeta siguen valiendo.\n\n"
            f"- Conocer el repo: [{h}/INDICE.md]({h}/INDICE.md). Elegí una vista; no leas todo.\n"
            "- Estado del alta y próximo paso: `tako arranque`.\n- Trabajo en curso: `tako tablero`.\n"
            f"- `{h}/` la escribe solo el CLI `tako`, salvo `proyecto.md`.")


def generar(ctx: Ctx) -> dict[str, str]:
    """Escribe lo que falte o cambió. {ruta relativa: 'igual' | 'escrito' | 'conflicto'}."""
    res = {}
    carpeta = ctx.home / "vistas"
    for nombre, cuerpo in _vistas(ctx).items():
        res[f"{ctx.home.name}/vistas/{nombre}.md"] = poner_bloque(carpeta / f"{nombre}.md", cuerpo)
    res[f"{ctx.home.name}/INDICE.md"] = poner_bloque(ctx.home / "INDICE.md", _indice(ctx))
    res["AGENTS.md"] = poner_bloque(ctx.project / "AGENTS.md", _agents(ctx))
    # Claude Code lee CLAUDE.md: una importación alcanza y no duplica el texto. Si ya importa AGENTS.md no se agrega nada.
    claude = next((p for p in (ctx.project / "CLAUDE.md", ctx.project / ".claude" / "CLAUDE.md") if p.is_file()), ctx.project / "CLAUDE.md")
    if claude.is_symlink() or (claude.is_file() and re.search(r"(?m)^\s*@(\.\./|\./)?AGENTS\.md\s*$", claude.read_text(encoding="utf-8", errors="replace"))
                               and _MARCA not in claude.read_text(encoding="utf-8", errors="replace")):
        res[claude.relative_to(ctx.project).as_posix()] = "igual"
    else:
        res[claude.relative_to(ctx.project).as_posix()] = poner_bloque(claude, "@AGENTS.md" if claude.parent == ctx.project else "@../AGENTS.md")
    return res


def faltantes(ctx: Ctx) -> list[str]:
    """Piezas de navegación que no están. Barato: lo usa la compuerta."""
    pares = [(ctx.project / "AGENTS.md", "AGENTS.md"), (ctx.home / "INDICE.md", f"{ctx.home.name}/INDICE.md")]
    pares += [(ctx.home / "vistas" / f"{v}.md", f"{ctx.home.name}/vistas/{v}.md") for v in VISTAS]
    return [rel for p, rel in pares if estado_bloque(p) == "falta"]


def conflictos(ctx: Ctx) -> list[str]:
    pares = [(ctx.project / "AGENTS.md", "AGENTS.md"), (ctx.project / "CLAUDE.md", "CLAUDE.md"), (ctx.home / "INDICE.md", f"{ctx.home.name}/INDICE.md")]
    pares += [(ctx.home / "vistas" / f"{v}.md", f"{ctx.home.name}/vistas/{v}.md") for v in VISTAS]
    return [rel for p, rel in pares if p.is_file() and estado_bloque(p) == "editado"]


def revision(ctx: Ctx) -> str:
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ctx.project, capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""
