"""`tako despachar`: le abre a un oficio ya nacido una sesión propia en su runtime.

Para Codex es la única vía (sus subagentes heredan la conversación de Control). En Claude Code es una alternativa al
subagente que además puede fijar un objetivo nativo y comprobarlo. El proceso corre fuera de la transacción de estado.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from takolib import auditoria, checkpoint as cp, estado, handshake, medicion, objetivos, routing, runtimes, turno
from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.store import cargar_expediente, guardar_expediente
from takolib.util import ahora, cargar_json, guardar_texto, rel_desde

TIMEOUT_MIN = 60


def _config(ctx: Ctx, runtime: str) -> dict:
    try:
        d = (cargar_json(ctx.home / "config.json").get("runtimes") or {}).get(runtime)
    except (OSError, ValueError, AttributeError):
        d = None
    return d if isinstance(d, dict) else {}


def _instrucciones(ctx: Ctx, exp: dict, nac: dict) -> str:
    """Lo que el runtime no pone solo: quién es el oficio, su skill y su paquete. Una línea, para que entre en `/goal`."""
    from takolib import humano

    plugin = humano.lanzador().parents[1]  # una carpeta que exista durante toda la sesión
    propio = ""
    if nac.get("runtime") == runtimes.CODEX:  # no pone `tako` en el PATH y lee con la shell
        propio = f"Donde dice `tako …` corré `python \"{(plugin / 'scripts' / 'tako.py').as_posix()}\" …`. "
        if sys.platform == "win32":
            propio += "Leé los archivos como UTF-8: `Get-Content -Encoding utf8 RUTA`. "
    return (f"Sos {nac['rol']} de Tako. Leé {(plugin / 'agents' / (nac['rol'] + '.md')).as_posix()} y seguilo; donde dice "
            f"${{CLAUDE_PLUGIN_ROOT}} es {plugin.as_posix()}. Tu paquete es {nac['paquete']}: leelo entero antes de empezar. {propio}"
            "No hables con el usuario ni lances agentes. Tu mensaje final es tu contrato, exacto, y nada más; si el hook avisa el corte "
            "de contexto, es HANDSHAKE y con eso cumpliste.")


def armar_prompt(ctx: Ctx, exp: dict, nac: dict, nativo: bool) -> str:
    """Siempre empieza por el objetivo. Con `nativo`, como condición de `/goal`; si no entra en su límite, va en el texto."""
    obj = nac.get("objetivo") or objetivos.de_ejecucion(exp, nac["rol"], nac.get("tarea"), nac["id"])
    instrucciones = _instrucciones(ctx, exp, nac)
    if nativo:
        condicion = objetivos.condicion_nativa(obj, instrucciones)
        if condicion:
            return condicion
    criterios = "\n".join(f"- {c}" for c in obj["criterios"]) or "- los del paquete"
    return f"OBJETIVO PRINCIPAL\n{obj['texto']}\n{criterios}\n\nIDENTIDAD\n{objetivos.jerarquia(exp, obj)} · objetivo {obj['revision']}\n\n{instrucciones}\n"


def _matar(proc: subprocess.Popen) -> None:
    """Solo el proceso que abrimos y sus hijos."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=30)
    else:
        import signal

        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except OSError:
            pass
    proc.kill()


def _correr(orden: list[str], prompt: str, env: dict, cwd: Path, salida: Path, segundos: int, al_abrir=lambda pid: None) -> tuple[int, bool]:
    with salida.open("w", encoding="utf-8") as out, salida.with_suffix(".err").open("w", encoding="utf-8") as err:
        try:
            proc = subprocess.Popen(orden, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=out, stderr=err, text=True,
                                    encoding="utf-8", start_new_session=sys.platform != "win32")
        except OSError as error:
            raise TakoError(f"no pude abrir la sesión ({orden[0]}): {error}") from None
        al_abrir(proc.pid)
        try:
            proc.communicate(prompt, timeout=segundos)
            return proc.returncode, False
        except subprocess.TimeoutExpired:
            _matar(proc)
            proc.wait(timeout=30)
            return -1, True


def _proceso_vivo(pid: object) -> bool:
    """Si el proceso de esa sesión sigue. En Windows no se usa os.kill: ahí cualquier señal lo termina."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if sys.platform == "win32":
        r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace", timeout=30)
        return f'"{pid}"' in r.stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:  # un zombi ya terminó
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return True


def _turno(ctx: Ctx, exp_id: str, nac_id: str):
    return turno.exclusivo(ctx, f"despacho-{exp_id}-{nac_id}")


def recuperar(ctx: Ctx, exp: dict, nac: dict) -> str | None:
    """Un despacho que figura corriendo pero cuyo proceso murió: mide lo que alcanzó a gastar y lo deja cortado (N7-10).
    Devuelve el motivo si de verdad sigue corriendo. Cambia `nac`; el caller guarda."""
    d = nac.get("despacho") or {}
    if d.get("estado") != "corriendo":
        return None
    with _turno(ctx, exp["id"], str(nac["id"])) as libre:
        if not libre:
            return f"{nac['id']} ya está corriendo desde {d.get('desde')}."
        if _proceso_vivo(d.get("pid")):
            return f"el agente de {nac['id']} sigue vivo aunque se cerró quien lo abrió (proceso {d['pid']}): esperá a que termine o cerralo."
        runtime = str(nac.get("runtime") or runtimes.CLAUDE)
        salida = ctx.home / ".tako" / "despachos" / f"{exp['id']}-{nac['id']}-{d.get('intento')}.jsonl"
        try:
            r = runtimes.leer_salida(runtime, salida.read_text(encoding="utf-8", errors="replace"))
            ruta = runtimes.transcript(runtime, r["sesion"])
            if ruta:
                medicion.medir(ctx, ruta, runtime=runtime, contexto=medicion.contexto_nacimiento(exp, nac), busy_ms=30000)
                d["sesion"] = r["sesion"]
        except (OSError, TakoError):
            pass
        nac["despacho"] = {**d, "estado": "cortado", "motivo": "se cerró el proceso que lo corría", "hasta": ahora(), "pid": None}
    return None


def recuperar_todo(ctx: Ctx) -> None:
    """Al retomar: ningún despacho muerto queda como si corriera, y su consumo entra al ledger."""
    from takolib.store import listar_expedientes

    for e in listar_expedientes(ctx):
        if any((n.get("despacho") or {}).get("estado") == "corriendo" for n in cp.nacimientos(e)):
            with estado.transaccion(ctx, "restart"):
                fresco = cargar_expediente(ctx, e["id"])
                for n in cp.nacimientos(fresco):
                    recuperar(ctx, fresco, n)
                guardar_expediente(ctx, fresco)


def despachar(ctx: Ctx, exp_id: str, nac_id: str | None, nativo: bool = True) -> tuple[str, dict]:
    """Si el oficio llega al corte de contexto, sigue solo con su reemplazo. `handshake.guardar` corta en su tope."""
    while True:
        salida = _una_sesion(ctx, exp_id, nac_id, nativo)
        if not isinstance(salida, str):
            return salida
        nac_id = salida


def _una_sesion(ctx: Ctx, exp_id: str, nac_id: str | None, nativo: bool) -> tuple[str, dict] | str:
    exp = cargar_expediente(ctx, exp_id)
    abiertos = [n for n in cp.vivos(exp) if nac_id in (None, n.get("id"))]
    if len(abiertos) != 1:
        raise TakoError("no hay un nacimiento vivo para despachar: `tako nacer …` primero." if not abiertos
                        else f"hay varios nacimientos vivos: pasá uno ({', '.join(str(n['id']) for n in abiertos)}).")
    nac = abiertos[0]
    sigue = recuperar(ctx, exp, nac)
    if sigue:
        raise TakoError(sigue)
    with _turno(ctx, exp_id, str(nac["id"])) as mio:
        if not mio:
            raise TakoError(f"{nac['id']} ya está corriendo en otra terminal.")
        return _despachar(ctx, exp_id, exp, nac, nativo)


def _continuar(ctx: Ctx, exp_id: str, nac: dict, texto: str) -> str:
    """Guarda el resumen y deja nacido el reemplazo, en la misma transacción. Devuelve su id."""
    with estado.transaccion(ctx, "handshake"):
        exp = cargar_expediente(ctx, exp_id)
        propio = next((n for n in cp.pendientes(exp) if n.get("id") == nac["id"]), None)
        if propio is None:
            raise TakoError(f"{nac['id']} llegó al corte de contexto y ya no está abierto: mirá `tako restart`.")
        guardado = handshake.guardar(ctx, exp, str(nac["rol"]), nac.get("tarea"), texto, propio)
        try:
            return str(handshake.renacer(ctx, exp, propio)["nacimiento"])
        except TakoError as error:
            t = f" --tarea {nac['tarea']}" if nac.get("tarea") else ""
            raise TakoError(f"{guardado}. El reemplazo no nació: {error.message} Cuando se resuelva: `tako nacer --rol {nac['rol']} --paso "
                            f"{nac.get('paso') or '-'}{t} --hacer \"seguir\"` y `tako despachar {nac['id']}`.") from None


def _despachar(ctx: Ctx, exp_id: str, exp: dict, nac: dict, nativo: bool) -> tuple[str, dict] | str:
    runtime, rol = str(nac.get("runtime") or runtimes.CLAUDE), str(nac["rol"])
    if not runtimes.ejecutable(runtime):
        raise TakoError(f"no encuentro el ejecutable de {runtime} en el PATH.")
    cfg, modelo = _config(ctx, runtime), str((nac.get("modelo_lock") or {}).get("modelo") or "")
    nativo = nativo and runtime == runtimes.CLAUDE
    carpeta = ctx.home / ".tako" / "despachos"
    carpeta.mkdir(parents=True, exist_ok=True)
    n = 1 + sum(1 for _ in carpeta.glob(f"{exp_id}-{nac['id']}-*.jsonl"))
    salida = carpeta / f"{exp_id}-{nac['id']}-{n}.jsonl"
    ultima = salida.with_suffix(".final.txt")
    extra = [str(x) for x in cfg.get("argumentos") or []]
    # El plugin de esta sesión solo se pasa si no está instalado: cargarlo dos veces correría los hooks dos veces.
    plugin = None if _instalado(ctx) else ctx.plugin
    orden = runtimes.orden(runtime, rol, modelo, ctx.project, plugin, ultima, extra)
    env = routing.despacho_env() | {runtimes.ENV_NACIMIENTO: f"{exp_id}/{nac['id']}/{rol}", "PYTHONIOENCODING": "utf-8"}
    if rol == "archivista" and os.environ.get("JIRA_API_TOKEN"):
        env["JIRA_API_TOKEN"] = os.environ["JIRA_API_TOKEN"]  # el único oficio que lee Jira

    def anotar(**campos) -> None:
        with estado.transaccion(ctx, "despachar"):
            e = cargar_expediente(ctx, exp_id)
            for x in cp.nacimientos(e):
                if x.get("id") == nac["id"]:
                    x["despacho"] = {**(x.get("despacho") or {}), **campos}
                    if campos.get("mecanismo") and isinstance(x.get("objetivo"), dict):
                        x["objetivo"]["mecanismo"] = campos["mecanismo"]
                    if campos.get("estado") == "cortado":
                        x["estado"] = "interrumpido"
            guardar_expediente(ctx, e)

    anotar(estado="corriendo", desde=ahora(), intento=n, mecanismo="nativo" if nativo else "prompt", sesion=None, hasta=None, motivo=None)
    prompt = armar_prompt(ctx, exp, nac, nativo)
    empezo = time.time()
    codigo, vencio = _correr(orden, prompt, env, ctx.project, salida, int(float(cfg.get("minutos") or TIMEOUT_MIN) * 60),
                             lambda pid: anotar(pid=pid))
    r = runtimes.leer_salida(runtime, salida.read_text(encoding="utf-8", errors="replace"))
    ruta = runtimes.transcript(runtime, r["sesion"])
    if ruta:
        medicion.medir(ctx, ruta, runtime=runtime, contexto=medicion.contexto_nacimiento(exp, nac), busy_ms=30000)
    usados = [m for m in (r["modelos"] or runtimes.modelos_del_rollout(ruta)) if m]
    efectivo = next((m for m in usados if routing._coincide(modelo, m)), usados[0] if usados else "")
    goal = runtimes.objetivo_nativo(runtime, ruta)
    mecanismo = "nativo" if nativo and goal["activo"] and prompt.startswith("/goal ") else "prompt"
    if efectivo and not routing._coincide(modelo, efectivo):
        auditoria.registrar(ctx.home, tipo="discrepancia_modelo", comando="despachar", actor=rol,
                            motivo=f"{exp_id}/{nac['id']}: se pidió {modelo} y respondió {efectivo}")
    base = {"hasta": ahora(), "pid": None, "sesion": r["sesion"], "modelo_efectivo": efectivo or "desconocido", "mecanismo": mecanismo,
            "objetivo_cumplido": goal["cumplido"], "salida": rel_desde(ctx.project, salida)}
    if vencio or r["limite"] or r["error"] or codigo != 0 or not (r["final"].strip() or _escrito(ctx, exp_id, nac, empezo)):
        motivo = _motivo(vencio, r, codigo, salida)
        anotar(estado="cortado", motivo=motivo, **base)
        raise TakoError(f"{nac['id']} {rol} se cortó: {motivo}. Nada se perdió: `tako nacer` con el mismo rol y tarea lo renace y `tako despachar` sigue.")
    if handshake.es_traspaso(r["final"]):
        anotar(estado="traspaso", motivo="corte de contexto", **base)
        return _continuar(ctx, exp_id, nac, r["final"])
    anotar(estado="terminado", motivo=None, **base)
    archivo = _guardar_contrato(ctx, exp_id, nac, r["final"], empezo)
    from takolib import procedencia

    anotar(contrato_sha=procedencia.sha((ctx.project / archivo).read_text(encoding="utf-8")))  # N9-06
    detalle = f"{runtime} · {efectivo or 'modelo no informado'} · objetivo {mecanismo}" + (
        "" if goal["cumplido"] is None else " cumplido" if goal["cumplido"] else " NO cumplido")
    from takolib.nacimiento import clave_canonica

    clave = clave_canonica(nac)
    return (f"{nac['id']} {rol} terminó ({detalle})\nCONTRATO {archivo}\nSIGUE `tako validar --rol {rol} {archivo}` y "
            f"`tako cerrar --artefacto {clave} --archivo {archivo} --nacimiento {nac['id']}`"), {**base, "contrato": archivo}


def _motivo(vencio: bool, r: dict, codigo: int, salida: Path) -> str:
    if vencio:
        return "pasó el tiempo máximo de la sesión"
    if r["limite"]:
        cuando = datetime.fromtimestamp(r["limite"]).strftime("%d/%m %H:%M") if isinstance(r["limite"], (int, float)) and r["limite"] is not True else ""
        return "límite de uso de la cuenta" + (f", se reinicia el {cuando}" if cuando else "")
    if r["error"]:
        return str(r["error"])[:200]
    err = salida.with_suffix(".err").read_text(encoding="utf-8", errors="replace").strip().splitlines()
    return f"la sesión salió con {codigo} y sin contrato" + (f" ({err[-1][:160]})" if err else "")


def _instalado(ctx: Ctx) -> bool:
    """El plugin instalado es exactamente este. Con otra versión instalada, el oficio correría con otras reglas."""
    from takolib.alta import version_plugin
    from takolib.externos import home_claude

    try:
        d = cargar_json(home_claude() / "plugins" / "installed_plugins.json").get("plugins") or {}
    except (OSError, ValueError, AttributeError):
        return False
    return any(str(k).startswith("tako-delivery@") and any(isinstance(x, dict) and x.get("version") == version_plugin(ctx) for x in (v if isinstance(v, list) else []))
               for k, v in d.items())


def _escrito(ctx: Ctx, exp_id: str, nac: dict, empezo: float) -> Path | None:
    """El contrato que el oficio dejó en el path ESCRIBI en esta corrida. Uno de un intento anterior no vale."""
    propio = ctx.home / "artefactos" / exp_id / f"{nac['id']}-{nac['rol']}.md"
    try:
        return propio if propio.stat().st_mtime >= empezo - 2 and propio.read_text(encoding="utf-8").strip() else None
    except (OSError, UnicodeDecodeError):
        return None


def _guardar_contrato(ctx: Ctx, exp_id: str, nac: dict, final: str, empezo: float) -> str:
    """El oficio pudo haber escrito su contrato en el path ESCRIBI. Si no, se guarda su mensaje final: en un sandbox de
    solo lectura es la única forma de que llegue."""
    propio = ctx.home / "artefactos" / exp_id / f"{nac['id']}-{nac['rol']}.md"
    if not _escrito(ctx, exp_id, nac, empezo):
        limpio = re.sub(r"\A```[a-z]*\n(.*)\n```\s*\Z", r"\1", final.strip(), flags=re.DOTALL)
        guardar_texto(propio, limpio + "\n")
    return rel_desde(ctx.project, propio)


def limpiar(ctx: Ctx) -> None:
    """Borra las salidas crudas de los despachos. El consumo ya está en el ledger."""
    shutil.rmtree(ctx.home / ".tako" / "despachos", ignore_errors=True)
