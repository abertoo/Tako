"""Evidencia ejecutada (QA-02, QA-05 parcial). Lote L4.

`tako evidencia registrar` corre el comando de prueba, captura la salida y la guarda en
`delivery/evidencia/<ID>/E-nnnn.json` (+ `E-nnnn.out`). El L0 solo guarda referencias en `evidencias[]`.

Una E-nnnn es **vigente** si no se invalidó y los `files_write` de su T (o el árbol trackeado, sin T) siguen
con el mismo `files_digest` que cuando se corrió. Si el digest cambia, la evidencia pasa a **stale** al leerla:
no se reescribe nada, se recalcula. Un ENTRA del Verificador solo vale si cita una E-nnnn vigente con exit 0
por cada AC que da por cumplido (`huecos_entra`), y `pendiente_despliegue` lo vuelve a exigir (`garantias`).
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

from takolib import redaccion
from takolib.ctx import Args, Ctx
from takolib.errores import TakoError
from takolib.util import ahora, cargar_json, guardar_json, normalizar, rel_desde, vigentes

TOPE_SALIDA = 1024 * 1024  # bytes de salida que se guardan
TIMEOUT_DEFECTO = 300
_ID = re.compile(r"E-\d{4}")
_IGNORAR_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".mypy_cache", ".pytest_cache"}

USO = """uso: tako evidencia <acción>
  registrar --ac AC-01 [--tarea T-01] [--timeout 300] -- <comando…>   corre el comando y guarda E-nnnn
  repetir [--ac AC-01,AC-02]                                         corre otra vez el comando de las que vencieron
  lista [--ac AC-01]                                                 evidencias del expediente y su estado
  invalidar E-nnnn --motivo "…"                                      la saca de juego (queda el registro)"""


# ---------- rutas y digests ----------


def carpeta(ctx: Ctx, exp_id: str) -> Path:
    return ctx.home / "evidencia" / exp_id


def _git(project: Path, *args: str) -> str | None:
    try:
        r = subprocess.run(["git", *args], cwd=project, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", stdin=subprocess.DEVNULL, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _excluido(rel: str, excl: str | None) -> bool:
    return bool(excl) and (rel == excl or rel.startswith(excl + "/"))


def _home_rel(project: Path, home: Path | None) -> str | None:
    if home is None:
        return None
    try:
        return home.resolve().relative_to(project.resolve()).as_posix()
    except ValueError:
        return None


def _sha_archivo(path: Path) -> str:
    h = hashlib.sha256()
    try:
        with path.open("rb") as f:
            for bloque in iter(lambda: f.read(1 << 20), b""):
                h.update(bloque)
    except OSError:
        return "ilegible"
    return h.hexdigest()


def _caminar(project: Path, rel: str, excl: str | None) -> list[str]:
    base = project / rel
    if base.is_file():
        return [rel]
    salida: list[str] = []
    if base.is_dir():
        for raiz, dirs, archivos in os.walk(base):
            dirs[:] = sorted(d for d in dirs if d not in _IGNORAR_DIRS)
            for nombre in sorted(archivos):
                r = (Path(raiz) / nombre).relative_to(project).as_posix()
                if not _excluido(r, excl):
                    salida.append(r)
    return salida


def _archivos_del_arbol(project: Path, excl: str | None) -> list[str]:
    # N9-16 (corrida 6): con solo los trackeados, commitear un archivo nuevo vencía la evidencia sin que cambiara nada,
    # y la persona aprobó G2 dos veces. Los no ignorados cuentan igual estén o no commiteados.
    listado = _git(project, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if listado is not None and listado.strip("\0"):
        return sorted(r for r in listado.split("\0") if r and not _excluido(r, excl))
    return sorted(r for r in _caminar(project, ".", excl))


def files_digest(project: Path, home: Path | None, exp: dict, tarea: str | None) -> str:
    """sha256 de los files_write de la T (ausentes cuentan como tales), o del árbol trackeado sin T."""
    excl = _home_rel(project, home)
    t = next((t for t in exp.get("tareas") or [] if t.get("id") == tarea), None) if tarea else None
    writes = list((t or {}).get("files_write") or [])
    if writes:
        rels: list[str] = []
        faltan: list[str] = []
        for w in sorted(set(writes)):
            r = normalizar(project, w)
            hallados = _caminar(project, r, excl)
            if hallados:
                rels += hallados
            else:
                faltan.append(r)
        lineas = [f"{r}\0{_sha_archivo(project / r)}" for r in sorted(set(rels))]
        lineas += [f"{r}\0ausente" for r in faltan]
    else:
        lineas = [f"{r}\0{_sha_archivo(project / r)}" for r in _archivos_del_arbol(project, excl)]
    return hashlib.sha256("\n".join(sorted(lineas)).encode("utf-8")).hexdigest()


# ---------- lectura y estado ----------


def _referencias(exp: dict) -> list[dict]:
    refs = exp.get("evidencias")
    return refs if isinstance(refs, list) else []


def referencia(exp: dict, id_: str) -> dict | None:
    return next((r for r in _referencias(exp) if r.get("id") == id_), None)


def leer(project: Path, ref: dict) -> dict | None:
    ruta = ref.get("ruta")
    if not ruta:
        return None
    try:
        data = cargar_json(project / str(ruta))
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def estado_de(project: Path, exp: dict, ref: dict, home: Path | None = None, digests: dict | None = None) -> str:
    """vigente | stale | invalidada | ausente. `stale` se calcula al leer, comparando el files_digest actual."""
    if ref.get("estado") == "invalidada":
        return "invalidada"
    reg = leer(project, ref)
    if reg is None:
        return "ausente"
    if reg.get("estado") == "invalidada":
        return "invalidada"
    home = home if home is not None else _home_de(project, ref)
    digests = {} if digests is None else digests  # el que consulta muchas pasa uno: el del árbol entero es caro
    tarea = reg.get("tarea")
    if tarea not in digests:
        digests[tarea] = files_digest(project, home, exp, tarea)
    return "vigente" if digests[tarea] == reg.get("files_digest") else "stale"


def balance(project: Path, exp: dict, home: Path | None = None) -> tuple[dict[str, str], list[dict]]:
    """(AC → E-nnnn vigente con exit 0, referencias vencidas que hay que repetir). Por cada AC sin ninguna vigente, las
    vencidas son las que citó su último ENTRA o, si nadie las citó, la última que salió con exit 0."""
    digests: dict = {}
    vale: dict[str, str] = {}
    vencidas: list[dict] = []
    for a in vigentes(exp.get("aceptacion")):
        ac = str(a.get("id") or "")
        # La que corrió un Constructor o Control no cuenta como medida: solo la de un Verificador, o la que un ENTRA citó.
        refs = [r for r in _referencias(exp) if r.get("ac") == ac and r.get("exit") == 0 and (r.get("citada") or r.get("medida"))]
        estados = [(r, estado_de(project, exp, r, home, digests)) for r in refs]
        buena = next((r for r, e in reversed(estados) if e == "vigente"), None)
        if buena:
            vale[ac] = str(buena["id"])
            continue
        viejas = [r for r, e in estados if e == "stale"]
        ultima = next((r["citada"] for r in reversed(viejas) if r.get("citada")), None)
        vencidas += [r for r in viejas if r.get("citada") == ultima] if ultima else viejas[-1:]
    return vale, vencidas


def _home_de(project: Path, ref: dict) -> Path | None:
    """La carpeta delivery/ sale de la ruta de la referencia: <home>/evidencia/<ID>/E-nnnn.json."""
    partes = Path(str(ref.get("ruta") or "")).parts
    return project.joinpath(*partes[:-3]) if len(partes) >= 4 else None


# ---------- ejecución ----------


def _matar(proc: subprocess.Popen) -> None:
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=30)
        else:
            import signal

            os.killpg(proc.pid, signal.SIGKILL)
    except Exception:
        pass
    try:
        proc.kill()
    except Exception:
        pass


def _ejecutar(comando: list[str], cwd: Path, timeout: int) -> tuple[int, bytes, bool]:
    """(exit, salida stdout+stderr, venció). Sin stdin. Si vence, mata el árbol de procesos."""
    entorno = dict(os.environ)
    entorno.setdefault("PYTHONIOENCODING", "utf-8")
    kw: dict = {}
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    if len(comando) == 1:
        arranque: object = comando[0]
        shell = True
    else:
        exe = shutil.which(comando[0])
        arranque = [exe or comando[0], *comando[1:]]
        shell = False
    try:
        proc = subprocess.Popen(arranque, cwd=cwd, shell=shell, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, env=entorno, **kw)
    except OSError as e:
        return 127, f"no se pudo ejecutar: {e}".encode("utf-8"), False
    try:
        salida, _ = proc.communicate(timeout=timeout)
        return int(proc.returncode), salida or b"", False
    except subprocess.TimeoutExpired:
        _matar(proc)
        try:
            salida, _ = proc.communicate(timeout=10)
        except Exception:
            salida = b""
        return 124, salida or b"", True


_LARGA = re.compile(r"(\S{4096})")


def _redactar(texto: str) -> str:
    """`redaccion.redactar` es cuadrático con una corrida larga de caracteres de palabra: en bloques de 64 KB cortados
    en un salto de línea, y con las corridas de 4096+ sin espacios salteadas, el costo queda acotado."""
    salida: list[str] = []
    i = 0
    while i < len(texto):
        fin = min(len(texto), i + 65536)
        if fin < len(texto):
            corte = texto.rfind("\n", i, fin)
            fin = corte + 1 if corte > i else fin
        for n, parte in enumerate(_LARGA.split(texto[i:fin])):
            # Las corridas de 4096+ sin espacios (índices impares) no son ningún secreto conocido: pasan sin escanear.
            salida.append(parte if n % 2 else redaccion.redactar(parte)[0])
        i = fin
    return "".join(salida)


def _siguiente_id(ctx: Ctx, exp: dict) -> str:
    mayor = 0
    for r in _referencias(exp):
        m = re.fullmatch(r"E-(\d{4})", str(r.get("id") or ""))
        if m:
            mayor = max(mayor, int(m.group(1)))
    carp = carpeta(ctx, exp["id"])
    if carp.is_dir():
        for p in carp.glob("E-*.json"):
            m = re.fullmatch(r"E-(\d{4})", p.stem)
            if m:
                mayor = max(mayor, int(m.group(1)))
    return f"E-{mayor + 1:04d}"


def _git_estado(project: Path, home: Path) -> tuple[str | None, bool | None]:
    commit = _git(project, "rev-parse", "HEAD")
    if commit is None:
        return None, None
    excl = _home_rel(project, home)
    args = ["status", "--porcelain", "--", "."]
    if excl:
        args.append(f":(exclude){excl}")
    sucio = _git(project, *args)
    return commit.strip() or None, bool((sucio or "").strip())


_SCRIPT = re.compile(r"\.(m?js|cjs|ts|mts|py|sh|bash|ps1|rb|pl|php|bat|cmd)$", re.IGNORECASE)


def script_fuera_del_repo(project: Path, comando: list[str]) -> str | None:
    """N9-08 (corrida 7): E-0010 a E-0021 corrían `…/AppData/Local/Temp/verif-n6/e2e.js`, que no quedó en ningún
    lado. Un script que existe fuera del repo vuelve irrepetible la evidencia. Los ejecutables (node, python, msedge)
    no cuentan: son el entorno, no la prueba."""
    import shlex

    raiz = project.resolve()
    for parte in comando:
        try:
            piezas = shlex.split(parte, posix=os.name != "nt") if " " in parte.strip() else [parte]
        except ValueError:
            piezas = parte.split()
        for p in piezas:
            p = p.strip("'\"")
            if not _SCRIPT.search(p):
                continue
            ruta = Path(p) if Path(p).is_absolute() else raiz / p
            try:
                ruta = ruta.resolve()
                if not ruta.is_file():
                    continue
                ruta.relative_to(raiz)
            except ValueError:
                return p
            except OSError:
                continue
    return None


def registrar(ctx: Ctx, exp: dict, ac: str, tarea: str | None, comando: list[str], timeout: int) -> dict:
    """Corre el comando y guarda la evidencia. Devuelve la referencia que va al L0 (el caller guarda el L0)."""
    if not [c for c in comando if c.strip()]:
        raise TakoError("falta el comando: `tako evidencia registrar --ac AC-01 -- <comando…>`.")
    if ac not in [str(a.get("id")) for a in vigentes(exp.get("aceptacion"))]:
        raise TakoError(f"no existe {ac} en el L0: `tako get aceptacion`.")
    if tarea and tarea not in [t.get("id") for t in exp.get("tareas") or []]:
        raise TakoError(f"no existe {tarea}: `tako add tarea …` o revisá el id.")
    ajeno = script_fuera_del_repo(ctx.project, comando)
    if ajeno:
        raise TakoError(
            f"el comando corre {ajeno}, que está fuera del repo: nadie más puede repetir esa evidencia. "
            "Poné el script en el repo (que el Constructor lo sume a sus files_write) y registrá con esa ruta."
        )
    commit, sucio = _git_estado(ctx.project, ctx.home)
    digest = files_digest(ctx.project, ctx.home, exp, tarea)
    inicio = ahora()
    codigo, crudo, vencio = _ejecutar(comando, ctx.project, timeout)
    fin = ahora()
    truncada = len(crudo) > TOPE_SALIDA
    texto = crudo[:TOPE_SALIDA].decode("utf-8", errors="replace")
    texto = _redactar(texto)
    if truncada:
        texto += "\n[salida truncada a 1 MB]\n"
    if vencio:
        texto += f"\n[TIMEOUT: el comando superó {timeout} s y se mató]\n"
    salida = texto.encode("utf-8")

    # El comando ya corrió fuera del lock de estado: el guardado va en una transacción corta, sobre el
    # expediente releído (otro proceso pudo escribir mientras la prueba corría).
    from takolib import estado, store

    with estado.transaccion(ctx, "evidencia"):
        fresco = store.cargar_expediente(ctx, exp["id"])
        ref = _guardar(ctx, fresco, ac, tarea, comando, codigo, inicio, fin, commit, sucio, digest,
                       salida, vencio, truncada, timeout)
        store.guardar_expediente(ctx, fresco)
    exp.clear()
    exp.update(fresco)
    return ref


def _guardar(ctx: Ctx, exp: dict, ac, tarea, comando, codigo, inicio, fin, commit, sucio, digest,
             salida: bytes, vencio: bool, truncada: bool, limite: int = TIMEOUT_DEFECTO) -> dict:
    id_ = _siguiente_id(ctx, exp)
    carp = carpeta(ctx, exp["id"])
    carp.mkdir(parents=True, exist_ok=True)
    out_path, json_path = carp / f"{id_}.out", carp / f"{id_}.json"
    out_path.write_bytes(salida)
    registro = {
        "id": id_, "ac": ac, "tarea": tarea, "comando": subprocess.list2cmdline(comando),
        "argv": list(comando), "limite": limite,  # para `repetir`
        "exit": codigo, "inicio": inicio, "fin": fin, "commit": commit, "dirty": sucio,
        "files_digest": digest, "salida_sha256": hashlib.sha256(salida).hexdigest(),
        "timeout": vencio, "truncada": truncada, "estado": "vigente",
    }
    guardar_json(json_path, registro)
    ref = {"id": id_, "ac": ac, "tarea": tarea, "exit": codigo, "estado": "vigente",
           "ruta": rel_desde(ctx.project, json_path)}
    from takolib.checkpoint import vivos

    if {n.get("rol") for n in vivos(exp)} == {"verificador"}:
        ref["medida"] = True
    # ACE-13: repetir la misma prueba reemplaza el intento que había fallado. La historia queda; lo vigente es lo último.
    for vieja in _referencias(exp):
        if (vieja.get("ac"), vieja.get("tarea")) == (ac, tarea) and vieja.get("exit") != 0 and vieja.get("estado") != "invalidada":
            if (leer(ctx.project, vieja) or {}).get("comando") == registro["comando"]:
                invalidar(ctx.project, exp, str(vieja["id"]), f"la misma prueba se repitió: {id_}")
    exp.setdefault("evidencias", []).append(ref)
    return ref


def invalidar(project: Path, exp: dict, id_: str, motivo: str) -> None:
    ref = referencia(exp, id_)
    if ref is None:
        raise TakoError(f"no existe {id_}: `tako evidencia lista`.")
    if ref.get("estado") == "invalidada":
        raise TakoError(f"{id_} ya está invalidada.")
    ref["estado"] = "invalidada"
    reg = leer(project, ref)
    if reg is not None:
        reg.update(estado="invalidada", motivo_invalidacion=motivo, invalidada_en=ahora())
        guardar_json(project / str(ref["ruta"]), reg)


def invalidar_de_ac(project: Path, exp: dict, ac: str, motivo: str) -> list[str]:
    ids = []
    for ref in _referencias(exp):
        if ref.get("ac") == ac and ref.get("estado") != "invalidada":
            invalidar(project, exp, str(ref["id"]), motivo)
            ids.append(str(ref["id"]))
    return ids


# ---------- reglas del contrato del Verificador y de pendiente_despliegue ----------


def citadas(texto: str) -> list[str]:
    vistos: list[str] = []
    for m in _ID.finditer(texto):
        if m.group(0) not in vistos:
            vistos.append(m.group(0))
    return vistos


def _ac_nombrados(exp: dict, texto: str) -> list[str]:
    ids = [str(a.get("id") or "") for a in vigentes(exp.get("aceptacion"))]
    return [i for i in ids if i and re.search(rf"{re.escape(i)}(?!\d)", texto)]


def _como_registrar(ac: str) -> str:
    return f"`tako evidencia registrar --ac {ac} -- <comando>` y citá la E-nnnn en COBERTURA"


_FUERA_DE_OLA = re.compile(r"fuera\s+de\s+(?:la\s+|esta\s+)?ola", re.IGNORECASE)


def _mide(t: dict) -> list[str]:
    return t.get("mide") or ([t["ac"]] if t.get("origen") == "correctiva" and t.get("ac") else [])


def asignados(exp: dict, tarea: str | None = None) -> list[str] | None:
    """Los AC que el plan mide en esta medición: los de la T, o los de las T que esperan medición. None si el plan no
    asigna ninguno (planes anteriores): rige la regla de siempre."""
    ts = [t for t in exp.get("tareas") or [] if t.get("estado") != "abandonada"]
    if not any(t.get("mide") for t in ts):
        return None
    medidas = [t for t in ts if (t.get("id") == tarea if tarea else t.get("estado") == "lista")]
    return [i for a in vigentes(exp.get("aceptacion")) if (i := str(a.get("id") or "")) and any(i in _mide(t) for t in medidas)]


def sin_asignar(exp: dict) -> list[str]:
    """Con un plan que asigna AC, los que quedaron sin ola."""
    ts = [t for t in exp.get("tareas") or [] if t.get("estado") != "abandonada"]
    if not any(t.get("mide") for t in ts):
        return []
    return [i for a in vigentes(exp.get("aceptacion")) if (i := str(a.get("id") or "")) and not any(i in _mide(t) for t in ts)]


def ultima_ola(exp: dict) -> bool:
    """L10: en la última ola (o sin olas) se miden todos los AC; antes, cada ola mide lo suyo.

    N9-74 (corrida 33): una ola puede tener T en serie (`--depende` dentro de la ola). Con T-03 `lista` y T-04
    `pendiente` en la misma ola, medir T-03 exigía los AC que solo construye T-04 y el expediente quedó trabado.
    Mientras quede una T sin construir junto a otra que espera medición, esta medición no es la última."""
    abiertas = [t for t in exp.get("tareas") or [] if t.get("estado") != "entra"]
    if len({t.get("ola") for t in abiertas}) > 1:
        return False
    estados = {t.get("estado") for t in abiertas}
    return not ("pendiente" in estados and "lista" in estados)


def fuera_de_ola(texto: str, ac: str) -> bool:
    """N9-07: el AC solo aparece en líneas que lo declaran de otra ola («AC-09 → fuera de ola»)."""
    lineas = [l for l in texto.splitlines() if re.search(rf"{re.escape(ac)}(?!\d)", l)]
    return bool(lineas) and all(_FUERA_DE_OLA.search(l) for l in lineas)


def huecos_entra(project: Path, exp: dict, texto: str, home: Path | None = None, tarea: str | None = None) -> list[str]:
    """Huecos de un ENTRA: cada AC dado por cumplido cita al menos una E-nnnn vigente de ese AC con exit 0.

    N9-07: antes de la última ola, un AC declarado «fuera de ola» no se da por cumplido y no pide evidencia. En la
    última ola esa marca no vale: ahí se miden todos (L10)."""
    if exp.get("operacion") == "definir-solo" or not vigentes(exp.get("aceptacion")):
        return []
    huecos: list[str] = []
    citas = citadas(texto)
    for c in citas:
        if referencia(exp, c) is None:
            huecos.append(f"{c} no existe: `tako evidencia lista`")
    ultima = ultima_ola(exp)
    nombrados = _ac_nombrados(exp, texto)
    propios = asignados(exp, tarea) or []
    if not ultima:
        nombrados = [ac for ac in nombrados if ac in propios or not fuera_de_ola(texto, ac)]
    if not nombrados:
        return huecos + ["ENTRA sin ningún AC con evidencia: nombrá cada AC en COBERTURA con su E-nnnn"]
    for ac in nombrados:
        propias = [r for c in citas if (r := referencia(exp, c)) and r.get("ac") == ac]
        if not propias:
            if ultima and fuera_de_ola(texto, ac):
                huecos.append(f"{ac} marcado fuera de ola en la última ola: acá se miden todos los AC ({_como_registrar(ac)})")
                continue
            if ac in propios and fuera_de_ola(texto, ac):
                huecos.append(f"{ac} marcado fuera de ola, y el plan lo mide en esta ({_como_registrar(ac)})")
                continue
            otra = "" if ultima else f"; si se mide en otra ola, escribí «{ac} → fuera de ola» y no lo cites"
            huecos.append(f"{ac} sin evidencia: un ENTRA exige una E-nnnn registrada ({_como_registrar(ac)}){otra}")
            continue
        malas: list[str] = []
        ok = False
        for r in propias:
            est = estado_de(project, exp, r, home)
            if est != "vigente":
                malas.append(f"{r['id']} está {est}" + (" (cambiaron los files_write: registrá de nuevo)" if est == "stale" else ""))
            elif r.get("exit") != 0:
                malas.append(f"{r['id']} salió con exit {r.get('exit')}")
            else:
                ok = True
        if not ok:
            huecos.append(f"{ac}: " + "; ".join(malas) + " — no sostiene un ENTRA; arreglá y " + _como_registrar(ac))
    return huecos


def marcar_citadas(exp: dict, texto: str, nacimiento: str) -> None:
    """Un ENTRA cerrado deja constancia en cada referencia que citó."""
    for c in citadas(texto):
        ref = referencia(exp, c)
        if ref is not None:
            ref["citada"] = nacimiento


def faltantes_para_despliegue(exp: dict, project: Path | None = None, home: Path | None = None) -> list[str]:
    """AC sin una evidencia vigente, con exit 0, citada por un ENTRA."""
    if exp.get("operacion") == "definir-solo":
        return []
    sin: list[str] = []
    for a in vigentes(exp.get("aceptacion")):
        ac = str(a.get("id") or "")
        if not ac:
            continue
        for r in _referencias(exp):
            if r.get("ac") != ac or not r.get("citada") or r.get("exit") != 0:
                continue
            est = estado_de(project, exp, r, home) if project is not None else r.get("estado")
            if est == "vigente":
                break
        else:
            sin.append(ac)
    return sin


# ---------- comando ----------


def _tabla(project: Path, exp: dict, refs: list[dict]) -> tuple[str, list[dict]]:
    filas = []
    for r in refs:
        reg = leer(project, r) or {}
        filas.append({**r, "estado": estado_de(project, exp, r), "comando": reg.get("comando"), "fin": reg.get("fin")})
    texto = "\n".join(
        f"{f['id']} {f['ac']} {f.get('tarea') or '-'} exit={f.get('exit')} {f['estado']}"
        + (" citada" if f.get("citada") else "") + f" · {f.get('comando') or '-'}"
        for f in filas
    ) or "sin evidencias"
    return texto, filas


def separar_comando(items: list[str]) -> tuple[list[str], list[str]]:
    """(flags, comando): lo que va antes y después del primer `--`."""
    if "--" not in items:
        return items, []
    i = items.index("--")
    return items[:i], items[i + 1:]


def correr_registrar(ctx: Ctx, exp: dict, args: Args, comando: list[str]) -> str:
    ac = args.pop_val("--ac", required=True)
    tarea = args.pop_val("--tarea")
    t_txt = args.pop_val("--timeout")
    args.finish()
    if t_txt is not None and (not t_txt.isdigit() or int(t_txt) < 1):
        raise TakoError("--timeout es un entero de segundos ≥ 1.")
    ref = registrar(ctx, exp, str(ac), tarea, comando, int(t_txt) if t_txt else TIMEOUT_DEFECTO)
    return f"{ref['id']} {ref['ac']} exit={ref['exit']} {ref['ruta']}"


def correr_repetir(ctx: Ctx, exp: dict, args: Args):
    """Vuelve a correr el comando guardado de la evidencia vencida: así un cambio que la venció no obliga a armar la prueba
    otra vez, y lo que se cita sigue siendo una corrida sobre los archivos de ahora."""
    from takolib.util import partir_comas

    pedidos = partir_comas(args.pop_val("--ac"))
    args.finish()
    vencidas = [r for r in balance(ctx.project, exp, ctx.home)[1] if not pedidos or r.get("ac") in pedidos]
    lineas = []
    for vieja in vencidas:
        reg = leer(ctx.project, vieja) or {}
        if not reg.get("argv"):
            lineas.append(f"{vieja['id']} {vieja['ac']}: es de una versión anterior, registrala a mano · {reg.get('comando') or '-'}")
            continue
        ref = registrar(ctx, exp, str(vieja["ac"]), reg.get("tarea"), [str(x) for x in reg["argv"]], int(reg.get("limite") or TIMEOUT_DEFECTO))
        lineas.append(f"{ref['id']} {ref['ac']} exit={ref['exit']} (repite {vieja['id']})")
    return "\n".join(lineas) or "nada vencido para repetir", {"lineas": lineas}


def correr_lista(ctx: Ctx, exp: dict, args: Args):
    ac = args.pop_val("--ac")
    args.finish()
    refs = [r for r in _referencias(exp) if ac is None or r.get("ac") == ac]
    return _tabla(ctx.project, exp, refs)


def correr_invalidar(ctx: Ctx, exp: dict, args: Args) -> str:
    motivo = " ".join(str(args.pop_val("--motivo", required=True)).split())
    if not args.items:
        raise TakoError('uso: `tako evidencia invalidar E-0001 --motivo "…"`.')
    id_ = args.items.pop(0)
    args.finish()
    if not motivo:
        raise TakoError("--motivo no puede ser vacío.")
    invalidar(ctx.project, exp, id_, motivo)
    return f"{id_} invalidada"
