"""Rama, commit y push con la clave Jira (o el id del expediente si no hay Jira). Guarda el rastro en L0.git."""

from __future__ import annotations

import re

import shutil
import subprocess

from takolib import aprobaciones
from takolib.ctx import Args, Ctx
from takolib.errores import TakoError
from takolib.util import cargar_json, guardar_json, objetivo_de, slug

USO = """uso: tako git <acción>
  rama                              crea {clave}-{slug} desde git.base (o vuelve a ella)
  commit --tarea T-01 -m "texto"     agrega y commitea solo los files_write de la T: "{clave} T-01: texto"
  commit -m "texto"                  commitea lo que esté en stage
  config [--base main] [--push pr|directo]   lee o fija config.git (sin expediente)
  push                              tras G2: push de la rama y PR (git.push "pr") o merge a base ("directo")"""


def _correr(ctx: Ctx, *args: str) -> str:
    r = subprocess.run(["git", *args], cwd=ctx.project, capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        lineas = (r.stderr or r.stdout).strip().splitlines()
        raise TakoError(f"git {args[0]} falló: {lineas[-1] if lineas else 'sin salida'}")
    return r.stdout.strip()


def _config(ctx: Ctx) -> dict:
    try:
        g = cargar_json(ctx.home / "config.json").get("git")
    except Exception:
        g = None
    g = g if isinstance(g, dict) else {}
    return {"base": g.get("base") or "", "push": g.get("push") or "pr"}


def _valor_config(ctx: Ctx, clave_git: str) -> str:
    r = subprocess.run(["git", "config", "--get", clave_git], cwd=ctx.project, capture_output=True, text=True, encoding="utf-8")
    return r.stdout.strip() if r.returncode == 0 else ""


def _existe(ctx: Ctx, ref: str) -> bool:
    r = subprocess.run(["git", "rev-parse", "--verify", "-q", f"refs/heads/{ref}"], cwd=ctx.project,
                       capture_output=True, text=True, encoding="utf-8")
    return r.returncode == 0


def _sin_commits(ctx: Ctx) -> bool:
    r = subprocess.run(["git", "rev-parse", "--verify", "-q", "HEAD"], cwd=ctx.project,
                       capture_output=True, text=True, encoding="utf-8")
    return r.returncode != 0


def base(ctx: Ctx) -> str:
    """T7 (rc.12): git.base si está fijada; si no, la rama principal que existe (main, master, la de origin) o,
    en un repo sin commits, la rama sin nacer. Ya no se supone `main`."""
    fijada = _config(ctx)["base"]
    if fijada and (fijada != "main" or _existe(ctx, "main")):
        return fijada  # `main` era el valor de la plantilla hasta la rc.11: si no existe, se detecta
    for cand in ("main", "master"):
        if _existe(ctx, cand):
            return cand
    r = subprocess.run(["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"], cwd=ctx.project,
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode == 0 and r.stdout.strip():
        return r.stdout.strip().split("/", 1)[-1]
    r = subprocess.run(["git", "symbolic-ref", "--short", "HEAD"], cwd=ctx.project,
                       capture_output=True, text=True, encoding="utf-8")
    return r.stdout.strip() or "main"


def clave(exp: dict) -> str:
    """La clave Jira del Expediente; sin Jira, el id del L0."""
    return (exp.get("jira") or {}).get("key") or exp["id"]


def _git(exp: dict) -> dict:
    g = exp.get("git") if isinstance(exp.get("git"), dict) else {}
    exp["git"] = g
    g.setdefault("commits", [])
    return g


def rama(ctx: Ctx, exp: dict) -> str:
    g = _git(exp)
    nombre = g.get("rama") or f"{clave(exp)}-{slug(exp.get('titulo') or exp['id'], 40)}"
    existentes = _correr(ctx, "branch", "--list", nombre)
    if existentes:
        _correr(ctx, "switch", nombre)
    elif _sin_commits(ctx):
        # T7 (rc.12): sin commits no hay desde dónde partir; la rama nace vacía y el primer commit va en ella.
        # La base es la rama sin nacer en la que estaba el repo (main, master…).
        g.setdefault("base", base(ctx))
        _correr(ctx, "switch", "-c", nombre)
    else:
        b = base(ctx)
        if not _existe(ctx, b):
            raise TakoError(f"la rama base `{b}` no existe: fijala con `tako git config --base <rama>`.")
        _correr(ctx, "switch", "-c", nombre, b)
        g.setdefault("base", b)
    g["rama"] = nombre
    return nombre


def commit(ctx: Ctx, exp: dict, mensaje: str, tarea: str | None) -> str:
    g = _git(exp)
    if not g.get("rama"):
        raise TakoError("sin rama: `tako git rama` antes del primer commit.")
    actual = _correr(ctx, "symbolic-ref", "--short", "HEAD")  # T13: también en un repo sin commits
    if actual != g["rama"]:
        raise TakoError(f"estás en {actual}, el expediente trabaja en {g['rama']}: `tako git rama`.")
    archivos: list[str] = []
    if tarea:
        t = next((t for t in exp.get("tareas") or [] if t.get("id") == tarea), None)
        if t is None:
            raise TakoError(f"no existe {tarea} en el L0.")
        writes = list(t.get("files_write") or [])
        trackeados = set(_correr(ctx, "ls-files", "--", *writes).splitlines()) if writes else set()
        # L10: un write borrado también se stagea (si estaba trackeado).
        archivos = [f for f in writes if (ctx.project / f).exists() or f in trackeados]
        if not archivos:
            raise TakoError(f"{tarea} no tiene files_write con cambios para commitear: no se agrega nada ajeno.")
        _correr(ctx, "add", "-A", "--", *archivos)
    faltan = [k for k in ("user.name", "user.email") if not _valor_config(ctx, k)]
    if faltan:
        raise TakoError(
            f"git no tiene {' ni '.join(faltan)}: el commit necesita una identidad. La fija la persona con "
            "`git config user.name \"…\"` y `git config user.email \"…\"`; Control no la inventa."
        )
    # J7: si Control ya escribió el prefijo en -m, no se duplica.
    # N9-09 (corrida 7): también «PM-1 Pantalla…» (la clave sin la T ni los dos puntos) y «T-02: …».
    k, tt = re.escape(clave(exp)), re.escape(tarea) if tarea else None
    previo = rf"(?:{k}(?:\s+{tt})?|{tt})" if tt else k
    mensaje = re.sub(rf"^\s*\[?{previo}\]?(?![\w-])\s*[:\-–—]?\s*", "", mensaje) or mensaje
    titulo = f"{clave(exp)} {tarea}: {mensaje}" if tarea else f"{clave(exp)}: {mensaje}"
    # DEL-01: con --tarea el commit lleva solo los files_write de la T, aunque haya otros archivos ya en el índice.
    _correr(ctx, "commit", "-m", titulo, *(["--", *archivos] if tarea else []))
    sha = _correr(ctx, "rev-parse", "--short", "HEAD")
    g["commits"].append(sha)
    return f"{sha} {titulo}"


def push(ctx: Ctx, exp: dict) -> str:
    g = _git(exp)
    ok, motivo = aprobaciones.vigente(exp, "g2", ctx.project)
    if not ok:
        raise TakoError(f"push solo con G2 aprobado y vigente: {motivo}.")
    if not g.get("rama"):
        raise TakoError("sin rama: no hay nada que subir.")
    cfg = _config(ctx)
    b = g.get("base") or base(ctx)
    if not _existe(ctx, g["rama"]):  # T13: la rama no nació (ningún commit)
        raise TakoError(f"{g['rama']} no tiene commits: nada que subir. Primero `tako git commit --tarea T-NN -m \"…\"`.")
    if not _valor_config(ctx, "remote.origin.url"):
        raise TakoError(
            f"no hay remoto `origin`: el trabajo queda en la rama local {g['rama']} ({len(g.get('commits') or [])} commits). "
            "Para subirlo, la persona agrega el remoto (`git remote add origin <url>`) y se repite `tako git push`."
        )
    if cfg["push"] == "directo":
        if _existe(ctx, b):
            _correr(ctx, "switch", b)
            _correr(ctx, "merge", "--ff-only", g["rama"])
        else:  # la base no había nacido (repo sin commits al crear la rama)
            _correr(ctx, "switch", "-c", b, g["rama"])
        _correr(ctx, "push", "origin", b)
        return f"{g['rama']} → {b} (ff) y push"
    _correr(ctx, "push", "-u", "origin", g["rama"])
    if g.get("pr"):
        return f"push de {g['rama']}; PR ya abierto: {g['pr']}"
    if not shutil.which("gh"):
        return f"push de {g['rama']}; sin `gh`: abrí el PR a mano con título \"{clave(exp)} {exp.get('titulo') or ''}\""
    r = subprocess.run(
        ["gh", "pr", "create", "--base", b, "--head", g["rama"],
         "--title", f"{clave(exp)} {exp.get('titulo') or ''}".strip(),
         "--body", f"Expediente {exp['id']} ({clave(exp)}). Objetivo: {objetivo_de(exp) or '-'}"],
        cwd=ctx.project, capture_output=True, text=True, encoding="utf-8",
    )
    if r.returncode:
        raise TakoError(f"gh pr create falló: {(r.stderr or r.stdout).strip()}")
    g["pr"] = r.stdout.strip().splitlines()[-1]
    return f"push de {g['rama']}; PR {g['pr']}"


def configurar(ctx: Ctx, args: Args) -> str:
    fijar = args.pop_val("--base")
    modo = args.pop_val("--push")
    args.finish()
    if modo and modo not in ("pr", "directo"):
        raise TakoError(f"--push inválido ({modo}): pr | directo.")
    path = ctx.home / "config.json"
    cfg = cargar_json(path) if path.is_file() else {}
    g = dict(cfg.get("git") or {})
    g.update({k: v for k, v in (("base", fijar), ("push", modo)) if v})
    if g != (cfg.get("git") or {}):
        guardar_json(path, cfg | {"git": g})
    actual = _config(ctx)
    detectada = "" if actual["base"] else f"{base(ctx)} (detectada)"
    return f"git.base = {actual['base'] or detectada} · git.push = {actual['push']}"


def despachar(ctx: Ctx, accion: str, args: Args, exp: dict) -> str:
    if accion == "rama":
        args.finish()
        return f"rama {rama(ctx, exp)}"
    if accion == "commit":
        mensaje = args.pop_val("-m", required=True)
        tarea = args.pop_val("--tarea")
        args.finish()
        return commit(ctx, exp, str(mensaje), tarea)
    if accion == "push":
        args.finish()
        return push(ctx, exp)
    raise TakoError(USO)
