"""Comandos del alta: init, arranque, capacidades y dashboard."""

from __future__ import annotations

import sys

from takolib import alta, capacidades, ubicacion
from takolib.ctx import Args, Ctx
from takolib.errores import TakoError
from takolib.util import partir_comas


def _lista(valor: str | None) -> object:
    if valor is None:
        return None
    v = valor.strip().casefold()
    return v if v in ("recomendadas", "ninguna") else partir_comas(valor)


def _asistente(r: dict, op: dict) -> bool:
    """En una terminal, pregunta lo que falta de a una cosa. Enter saltea. True si hubo alguna respuesta nueva."""
    cambio = False
    for pregunta in r.get("preguntas") or []:
        clave = "jira" if "--jira" in pregunta else "capacidades" if "--capacidades" in pregunta else "migrar" if "--migrar" in pregunta else None
        if clave is None or op.get(clave):
            continue
        sys.stdout.write(pregunta.split(" → ")[0] + "\n> ")
        sys.stdout.flush()
        try:
            dicho = input().strip()
        except EOFError:
            return cambio
        if not dicho:
            continue
        op[clave] = dicho.casefold() in ("s", "si", "sí") if clave == "migrar" else _lista(dicho) if clave == "capacidades" else dicho
        cambio = cambio or bool(op[clave]) or op[clave] == []
    return cambio


def cmd_init(ctx: Ctx, args: Args):
    op = {k: args.pop_val(f"--{k}") for k in ("raiz", "proyecto", "jira", "prefijo")}
    op["capacidades"] = _lista(args.pop_val("--capacidades"))
    etiquetas = args.pop_val("--etiquetas")
    op["etiquetas"] = None if etiquetas is None else partir_comas(etiquetas)
    op["obligatorias"] = partir_comas(args.pop_val("--obligatorias"))
    op["agregar"] = args.pop_all("--agregar")
    op["migrar"] = args.pop_flag("--migrar")
    declinar, callado = args.pop_flag("--declinar"), args.pop_flag("--sin-preguntar")
    args.finish()
    lugar = ubicacion.para_instalar(explicita=op.pop("raiz"))
    ctx.home, ctx.project = lugar.home, lugar.raiz
    if declinar:
        if ubicacion.es_tako(ctx.home):
            raise TakoError("este repo ya tiene el alta de Tako: para dejar de usarla borrá su carpeta, con los expedientes cerrados.")
        alta._marcar_declinado(ctx.project, True)
        return "anotado: Tako no insiste en este repo y no lo toca. Sus operaciones siguen bloqueadas hasta `tako init`."
    r = alta.iniciar(ctx, op)
    while not callado and not ctx.as_json and _interactivo() and r.get("preguntas") and _asistente(r, op):
        r = alta.iniciar(ctx, op)
    r["notas"] = [f"raíz: {ctx.project} ({lugar.motivo}); estado en {ctx.home.name}/", *lugar.avisos, *(r.get("notas") or [])]
    return alta.texto(r), r


def _interactivo() -> bool:
    from takolib.humano import _tty

    return _tty()


def cmd_arranque(ctx: Ctx, args: Args):
    from takolib import arranque

    limpiar, aplicar = args.pop_flag("--limpiar"), args.pop_flag("--aplicar")
    args.finish()
    if aplicar and not limpiar:
        raise TakoError("--aplicar va con --limpiar.")
    if limpiar:
        if not ubicacion.es_tako(ctx.home):
            raise TakoError("no hay nada que limpiar: este repo no tiene el alta de Tako (`tako init`).")
        return arranque.limpiar(ctx, aplicar)
    r = alta.evaluar(ctx)
    if r["estado"] not in ("descubrimiento", "migracion"):
        alta._anotar(ctx, r)
        r["preguntas"] = alta.preguntas(ctx)
        r["notas"] = arranque.notas(ctx)
    else:
        superior = ubicacion.instalacion_superior(ctx.project)
        r["notas"] = [f"hay otra instalación más arriba ({superior}), que no gobierna este repo"] if superior else []
    return alta.texto(r), r


def cmd_capacidades(ctx: Ctx, args: Args):
    args.finish()
    return capacidades.texto(ctx), capacidades.evaluar(ctx)


def cmd_dashboard(ctx: Ctx, args: Args):
    """Regenera el HTML con el programa que quedó copiado en el repo. No usa modelos ni red."""
    import subprocess

    programa = ctx.home / "dashboard" / "tako_dashboard.py"
    if not programa.is_file():
        raise TakoError("falta el programa del dashboard en este repo: `tako init` lo repara.")
    from takolib import medicion

    medicion.ponerse_al_dia(ctx)
    extra, args.items = args.items, []
    r = subprocess.run([sys.executable, str(programa), *extra], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", stdin=subprocess.DEVNULL, timeout=600)
    if r.returncode != 0:
        raise TakoError("el dashboard no se generó: " + ((r.stderr or r.stdout).strip().splitlines() or ["sin salida"])[-1])
    return r.stdout.strip()
