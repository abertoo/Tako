"""Routing de modelos (0.4, IMR-01..05). Política en templates/routing.json.

El modelo de cada oficio sale de `defaults_por_oficio`, pisado por `config.json` "modelos". En `manual` y en `advisory`
eso es lo que se usa: `advisory` puede además recomendar otro modelo, pero una recomendación nunca cambia la política.
Un repo nuevo empieza en `advisory`; uno que ya existía conserva el suyo o queda en `manual`. `delegated` y `adaptive`
los habilita una delegación de la persona y solo tocan al Constructor, en tareas sin riesgo (ver `seleccion.py`).
`delegated` cambia una vez y deja de probar; `adaptive` sigue comparando y puede volver atrás.

Modelos del proyecto (A4/C2 del Director, 14/12): la persona prueba cada modelo con `tako modelos probar` y
solo entonces queda habilitado (`modelos_habilitados` en config.json). Con ese registro, un oficio no nace con
un modelo sin prueba. Sin registro (proyectos de antes) rige la lista fija de `permitidos`, como en 0.3.2.

`lock_para_nacimiento` fija el modelo al nacer (`modelo_lock` en el nacimiento). El hook pre_agent compara el
`model` que Control pasa al Agent con ese lock; el hook post_agent compara el modelo resuelto que informa el runtime.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import tempfile

from takolib import runtimes
from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.modelo import MODELOS_DEFAULT, ROLES
from takolib.util import cargar_json

MODOS = ("manual", "advisory", "delegated", "adaptive")
MODOS_ACTIVOS = ("manual", "advisory")
MOTIVO_MODO = "necesita una delegación explícita, que este repo no tiene"


def _leer(path) -> dict:
    try:
        dato = cargar_json(path) if path.is_file() else {}
    except (OSError, ValueError):
        return {}
    return dato if isinstance(dato, dict) else {}


def politica(ctx: Ctx) -> dict:
    """{generacion, modo, defaults_por_oficio, permitidos, origen_por_oficio}. Rechaza los modos no activos."""
    base = _leer(ctx.plugin / "templates" / "routing.json")
    cfg = _leer(ctx.home / "config.json")
    defaults = dict(MODELOS_DEFAULT)
    if isinstance(base.get("defaults_por_oficio"), dict):
        defaults.update({k: v for k, v in base["defaults_por_oficio"].items() if isinstance(v, str)})
    origen = {rol: "routing.json" for rol in defaults}
    if isinstance(cfg.get("modelos"), dict):
        for rol, modelo in cfg["modelos"].items():
            if isinstance(modelo, str) and modelo.strip():
                defaults[rol] = modelo.strip()
                origen[rol] = "config.json"
    permitidos = base.get("permitidos") if isinstance(base.get("permitidos"), dict) else {}
    permitidos = {str(k): str(v) for k, v in permitidos.items()} or {
        "opus": "claude-opus-", "sonnet": "claude-sonnet-", "haiku": "claude-haiku-",
    }
    registro = cfg.get("modelos_habilitados") if isinstance(cfg.get("modelos_habilitados"), dict) else None
    if registro:  # probar un modelo de Codex no restringe los de Claude Code
        registro = {k: v for k, v in registro.items() if not isinstance(v, dict) or v.get("runtime") != runtimes.CODEX} or None
    if registro is not None:
        permitidos = {alias: _prefijo_base(permitidos, alias) for alias in registro}
    modo = base.get("modo") or "manual"
    if isinstance(cfg.get("routing"), dict) and cfg["routing"].get("modo"):
        modo = cfg["routing"]["modo"]
    if modo not in MODOS:
        raise TakoError(f"routing: modo inválido ({modo}): {' | '.join(MODOS)}.")
    if modo not in MODOS_ACTIVOS:
        from takolib import seleccion

        if not seleccion.delegacion(ctx):
            raise TakoError(f"routing: el modo {modo} {MOTIVO_MODO}: `tako modelos delegar MODELO --modo {modo}`, la corre la persona.")
    return {
        "generacion": int(base.get("generacion") or 1),
        "modo": modo,
        "defaults_por_oficio": defaults,
        "permitidos": permitidos,
        "origen_por_oficio": origen,
        "registro": registro,
    }


def _prefijo_base(permitidos: dict, alias: str) -> str:
    """Prefijo de id para un alias del registro: el de la lista fija si lo tiene; si no, el alias (un id completo)."""
    return {k.casefold(): v for k, v in permitidos.items()}.get(alias.casefold(), alias)


def _prefijo(pol: dict, modelo: str) -> str | None:
    """Prefijo de id para un alias permitido; para un id completo, él mismo; None si no está permitido."""
    m = modelo.strip().casefold()
    permitidos = {k.casefold(): v.casefold() for k, v in pol["permitidos"].items()}
    if m in permitidos:
        return permitidos[m]
    for pref in permitidos.values():
        if m.startswith(pref):
            return m
    return None


def runtime_para(ctx: Ctx, pedido: str | None = None) -> str:
    """Dónde corre un oficio: lo pedido, lo que fija el repo (`runtimes.oficios`) o el runtime de Control."""
    cfg = _leer(ctx.home / "config.json").get("runtimes")
    elegido = pedido or (cfg.get("oficios") if isinstance(cfg, dict) else None) or runtimes.actual()
    if elegido not in runtimes.NOMBRES:
        raise TakoError(f"runtime desconocido ({elegido}): {' | '.join(runtimes.NOMBRES)}.")
    return str(elegido)


def _modelo_codex(ctx: Ctx, rol: str) -> str:
    """En Codex no hay una lista de fábrica: los nombres de modelo son de cada cuenta. Solo corre uno asignado y probado."""
    cfg = _leer(ctx.home / "config.json")
    asignados = ((cfg.get("runtimes") or {}).get(runtimes.CODEX) or {}).get("modelos") or {}
    modelo = str(asignados.get(rol) or "")
    if not modelo:
        raise TakoError(f"{rol} no tiene modelo en Codex: la persona corre `tako modelos probar MODELO --runtime codex` y "
                        f"`tako modelos asignar {rol} MODELO --runtime codex` (o `todos`).")
    if (cfg.get("modelos_habilitados") or {}).get(modelo, {}).get("runtime") != runtimes.CODEX:
        raise TakoError(f"{modelo} no pasó la prueba en Codex: `tako modelos probar {modelo} --runtime codex`.")
    return modelo


def modelo_para(ctx: Ctx, rol: str, runtime: str = runtimes.CLAUDE) -> str:
    if rol not in ROLES:
        raise TakoError(f"rol inválido ({rol}): {' | '.join(ROLES)}.")
    if runtime == runtimes.CODEX:
        return _modelo_codex(ctx, rol)
    pol = politica(ctx)
    modelo = str(pol["defaults_por_oficio"].get(rol) or "sonnet")
    if pol["registro"] is not None and modelo.casefold() not in {k.casefold() for k in pol["registro"]}:
        raise TakoError(
            f"routing: {rol} usa {modelo}, que no está habilitado en este proyecto. La persona lo prueba con "
            f"`tako modelos probar {modelo}` o le asigna otro con `tako modelos asignar {rol} <modelo>`."
        )
    if _prefijo(pol, modelo) is None:
        raise TakoError(
            f"routing: el modelo {modelo} de {rol} no está permitido ({', '.join(pol['permitidos'])} o un id con ese prefijo)."
        )
    return modelo


def lock_para_nacimiento(ctx: Ctx, rol: str, runtime: str | None = None, exp: dict | None = None, tarea: dict | None = None) -> dict:
    pol, donde = politica(ctx), runtime_para(ctx, runtime)
    lock = {
        "modelo": modelo_para(ctx, rol, donde),
        "politica_generacion": pol["generacion"],
        "fuente": "config.json" if donde == runtimes.CODEX else pol["origen_por_oficio"].get(rol, "routing.json"),
    }
    if pol["modo"] in ("delegated", "adaptive") and rol == "constructor" and exp and tarea and donde == runtimes.CLAUDE:
        from takolib import seleccion

        elegido = seleccion.elegir(ctx, pol["modo"], exp, tarea, lock["modelo"])
        if elegido and _utilizable(pol, elegido["modelo"]):
            return {**lock, **elegido, "fuente": pol["modo"]}
    return lock | ({"runtime": donde} if donde != runtimes.CLAUDE else {})


def _utilizable(pol: dict, modelo: str) -> bool:
    """Si la persona quitó el modelo del registro después de delegar, no se usa: sigue la política vigente."""
    probado = pol["registro"] is not None and modelo.casefold() in {k.casefold() for k in pol["registro"]}
    return probado and _prefijo(pol, modelo) is not None


def _coincide(modelo_lock: str, otro: str, permitidos: dict | None = None) -> bool:
    permitidos = permitidos or {"opus": "claude-opus-", "sonnet": "claude-sonnet-", "haiku": "claude-haiku-"}
    mapa = {k.casefold(): v.casefold() for k, v in permitidos.items()}
    a, b = modelo_lock.strip().casefold(), otro.strip().casefold()
    if a == b:
        return True
    pref = mapa.get(a)
    if pref and b.startswith(pref):
        return True
    pref_b = mapa.get(b)
    if pref_b and a.startswith(pref_b):
        return True
    return False


def verificar_solicitado(lock: dict, tool_input_model: object, permitidos: dict | None = None) -> str | None:
    """Motivo de bloqueo si el `model` del Agent no es el del lock. None si coincide."""
    modelo = str((lock or {}).get("modelo") or "")
    pedido = tool_input_model.strip() if isinstance(tool_input_model, str) else ""
    if not pedido:
        return f"falta model en el Agent: despachá con model={modelo} (política del repo)."
    if not _coincide(modelo, pedido, permitidos):
        return f"el oficio nace con {modelo} (política del repo); despachá con model={modelo}, no {pedido}."
    return None


def verificar_resuelto(lock: dict, resolved_model: object, permitidos: dict | None = None) -> str | None:
    """Motivo de discrepancia si el modelo resuelto por el runtime difiere del lock. None si coincide o no se informó."""
    modelo = str((lock or {}).get("modelo") or "")
    if not isinstance(resolved_model, str) or not resolved_model.strip() or resolved_model.strip() == "desconocido":
        return None
    if not _coincide(modelo, resolved_model, permitidos):
        return f"modelo resuelto {resolved_model.strip()} difiere del lock {modelo}."
    return None


# ---------- modelos del proyecto (A4/C2) ----------

PRUEBA_TIMEOUT_S = 180


def correr_prueba(modelo: str, runtime: str = runtimes.CLAUDE) -> dict:
    """Una consulta mínima al modelo por su runtime. Pasa si devuelve la marca pedida y el runtime informa que respondió
    ese modelo: haberlo pedido no prueba que sea el que contestó. Devuelve {ok, motivo, resuelto, version_runtime, tokens}."""
    if runtime not in runtimes.NOMBRES:
        return {"ok": False, "motivo": f"runtime desconocido ({runtime}): {' | '.join(runtimes.NOMBRES)}."}
    exe = runtimes.ejecutable(runtime)
    if not exe:
        return {"ok": False, "motivo": f"no encuentro el ejecutable de {runtime} en el PATH."}
    marca = f"TAKO-OK-{secrets.token_hex(4)}"
    pedido = f"Respondé solo con este texto, sin nada más y sin usar herramientas: {marca}"
    carpeta = tempfile.mkdtemp(prefix="tako-prueba-")
    cmd = ([exe, "-p", "--model", modelo, "--output-format", "stream-json", "--verbose", "--tools", ""] if runtime == runtimes.CLAUDE
           else [exe, "exec", "--json", "--skip-git-repo-check", "--sandbox", "read-only", "-c", 'approval_policy="never"', "-m", modelo, "-"])
    env = despacho_env()
    try:
        r = subprocess.run(cmd, input=pedido, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=PRUEBA_TIMEOUT_S, env=env, cwd=carpeta)
        v = subprocess.run([exe, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=30, env=env)
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"ok": False, "motivo": f"la prueba no terminó: {error}"}
    finally:
        shutil.rmtree(carpeta, ignore_errors=True)
    s = runtimes.leer_salida(runtime, r.stdout)
    usados = s["modelos"] or runtimes.modelos_del_rollout(runtimes.transcript(runtime, s["sesion"]) if runtime == runtimes.CODEX else None)
    resuelto = next((u for u in usados if _coincide(modelo, u)), "")
    base = {"resuelto": resuelto or ", ".join(usados), "version_runtime": (v.stdout.strip().splitlines() or [""])[0]}
    if s["error"]:
        return {**base, "ok": False, "motivo": f"el runtime respondió con error: {s['error'][:200]}"}
    if marca not in s["final"]:
        detalle = (r.stderr or r.stdout or "").strip().splitlines()
        return {**base, "ok": False, "motivo": "la respuesta no trae la marca pedida" + (f" (exit {r.returncode}: {detalle[-1][:160]})" if r.returncode and detalle else "") + "."}
    if not resuelto:
        return {**base, "ok": False, "motivo": f"respondió otro modelo ({', '.join(usados) or 'sin dato'}), no {modelo}."}
    return {**base, "ok": True, "motivo": ""}


def despacho_env() -> dict:
    """Entorno de una sesión nueva: sin las señales de la sesión actual, para que no se crea su continuación, y sin las
    credenciales de Jira, que un oficio no necesita."""
    fuera = ("CLAUDECODE", "CLAUDE_CODE_", "CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_", "CODEX_THREAD_ID", "CODEX_SESSION_ID", "CODEX_TOOL_CALL_ID", "TAKO_HUMANO")
    return {k: v for k, v in os.environ.items() if not k.startswith(fuera) and k != "JIRA_API_TOKEN"}
