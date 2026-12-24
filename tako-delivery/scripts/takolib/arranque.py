"""Acompañamiento de `tako arranque`: última vez acá y limpieza de la configuración vieja."""

from __future__ import annotations

import re
import subprocess
from datetime import datetime
from pathlib import Path

from takolib.ctx import Ctx
from takolib.util import guardar_texto

# Lo que contradice al plugin: se descarta, no se migra.
_DESCARTA = re.compile(r"\bREST\b|JIRA_URL|JIRA_API_TOKEN|\bcurl\b|rama con la clave", re.IGNORECASE)
_HABLA_DE_JIRA = re.compile(r"\bjira\b|\bREST\b|\bramas?\b", re.IGNORECASE)
_SECCION = re.compile(r"^(#+)\s*Delivery Workflow\s*$", re.IGNORECASE | re.MULTILINE)


def _git(ctx: Ctx, *args: str) -> str:
    try:
        r = subprocess.run(["git", *args], cwd=ctx.project, capture_output=True, text=True, encoding="utf-8")
        return r.stdout.strip() if r.returncode == 0 else ""
    except OSError:
        return ""


def _sucios(ctx: Ctx) -> list[str]:
    """Archivos de delivery/ trackeados en git que la lista blanca excluye."""
    return [l for l in _git(ctx, "ls-files", "-ci", "--exclude-standard", "--", ctx.home.name).splitlines() if l]


def _claude_md(ctx: Ctx) -> list[Path]:
    return [p for p in (ctx.project / "CLAUDE.md", ctx.project / ".claude" / "CLAUDE.md") if p.is_file()]


def _memoria_dir(ctx: Ctx) -> Path:
    slug = re.sub(r"[^A-Za-z0-9]", "-", str(ctx.project.resolve()))
    return Path.home() / ".claude" / "projects" / slug / "memory"


def _memorias(ctx: Ctx) -> list[Path]:
    d = _memoria_dir(ctx)
    if not d.is_dir():
        return []
    return [p for p in sorted(d.glob("*.md"))
            if p.name != "MEMORY.md" and _HABLA_DE_JIRA.search(p.read_text(encoding="utf-8", errors="replace"))]


def _seccion(texto: str) -> tuple[int, int] | None:
    m = _SECCION.search(texto)
    if not m:
        return None
    nivel = len(m.group(1))
    fin = re.compile(rf"^#{{1,{nivel}}}\s", re.MULTILINE).search(texto, m.end())
    return m.start(), fin.start() if fin else len(texto)


def _reglas(texto: str) -> list[str]:
    """Líneas con contenido, sin frontmatter ni títulos."""
    texto = re.sub(r"\A---\n.*?\n---\n", "", texto, flags=re.DOTALL)
    salida = []
    for linea in texto.splitlines():
        linea = re.sub(r"^\s*([-*]|\d+\.)\s+", "", linea).strip()
        if linea and not linea.startswith("#") and not linea.startswith("**Why") and not linea.startswith("**How"):
            salida.append(linea)
    return salida


def _ultima_vez(ctx: Ctx) -> str:
    partes = []
    commit = _git(ctx, "log", "-1", "--format=%cd · %s", "--date=format:%d/%m %H:%M")
    if commit:
        partes.append(f"commit {commit}")
    md = ctx.home / "sesion.md"
    if md.is_file():
        partes.append("checkpoint " + datetime.fromtimestamp(md.stat().st_mtime).strftime("%d/%m %H:%M"))
    return "Última vez acá: " + (" · ".join(partes) or "sin rastro")


def notas(ctx: Ctx) -> list[str]:
    """Lo que acompaña al diagnóstico del alta: última vez acá y configuración vieja que contradice al plugin."""
    salida = [_ultima_vez(ctx)]
    if _sucios(ctx) or _memorias(ctx) or any(_seccion(p.read_text(encoding="utf-8")) for p in _claude_md(ctx)):
        salida.append("hay configuración vieja que contradice al plugin: `tako arranque --limpiar` muestra qué sacaría")
    return salida


def limpiar(ctx: Ctx, aplicar: bool) -> str:
    """Seco por default. Con aplicar: saca de git lo volátil, migra lo vigente y borra lo viejo."""
    lineas: list[str] = []
    reglas: list[str] = []
    descartadas: list[str] = []
    sucios = _sucios(ctx)
    if sucios:
        lineas.append(f"git rm --cached: {', '.join(sucios)}")
    secciones = []
    for path in _claude_md(ctx):
        texto = path.read_text(encoding="utf-8")
        rango = _seccion(texto)
        if rango:
            secciones.append((path, texto, rango))
            lineas.append(f"borro la sección Delivery Workflow de {path.relative_to(ctx.project).as_posix()}")
            for r in _reglas(texto[rango[0]:rango[1]]):
                (descartadas if _DESCARTA.search(r) else reglas).append(r)
    memorias = _memorias(ctx)
    for path in memorias:
        lineas.append(f"borro la memoria {path.name}")
        for r in _reglas(path.read_text(encoding="utf-8", errors="replace")):
            (descartadas if _DESCARTA.search(r) else reglas).append(r)
    lineas += [f"→ proyecto.md (Reglas migradas): {r}" for r in reglas]
    lineas += [f"✗ descarto (contradice al plugin): {r}" for r in descartadas]
    if not lineas:
        return "nada que limpiar"
    if not aplicar:
        return "SECO (nada cambió; `--aplicar` lo hace)\n" + "\n".join(lineas)
    if sucios:
        _git(ctx, "rm", "--cached", "-q", "--", *sucios)
    for path, texto, (ini, fin) in secciones:
        guardar_texto(path, (texto[:ini] + texto[fin:]).rstrip() + "\n")
    indice = _memoria_dir(ctx) / "MEMORY.md"
    for path in memorias:
        path.unlink()
        if indice.is_file():
            guardar_texto(indice, "".join(l for l in indice.read_text(encoding="utf-8").splitlines(keepends=True)
                                          if f"({path.name})" not in l))
    if reglas:  # config.jira.reglas son datos que `jira reglas` evalúa; el texto libre va a proyecto.md
        md = ctx.home / "proyecto.md"
        previo = md.read_text(encoding="utf-8") if md.is_file() else ""
        nuevas = [r for r in dict.fromkeys(reglas) if r not in previo]
        if nuevas:
            cabeza = "" if "## Reglas migradas" in previo else "\n## Reglas migradas\n\n"
            guardar_texto(md, previo.rstrip() + "\n" + cabeza + "".join(f"- {r}\n" for r in nuevas))
    return "HECHO\n" + "\n".join(lineas)
