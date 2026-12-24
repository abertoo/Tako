"""Interaction Gateway: la única puerta por la que un ensayo toca el sistema, sea una web, una API, un CLI o un proceso por lotes.

Cada operación pasa por acá, se autoriza, se ejecuta en un mundo y se anota en la traza con el código exacto para repetirla. El agente no
escribe la traza. `repetir` vuelve a correr esos códigos en un mundo restaurado, sin ningún modelo en el medio.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from takolib.ctx import Ctx
from takolib.errores import TakoError
from takolib.lab_mundo import Corrida, _correr
from takolib.redaccion import redactar
from takolib.util import ahora

TOPE = 6000  # caracteres de lo observado que ve el agente; la traza guarda 2000
ACCIONES = {
    "web": ("ir", "click", "escribir", "elegir", "marcar", "desmarcar", "tecla", "volver", "recargar", "aceptar", "cancelar"),
    "api": ("pedir",),
    "cli": ("ejecutar",),
    "batch": ("ejecutar",),
}
_DIALOGO = {"aceptar": "dialog-accept", "cancelar": "dialog-dismiss"}
_JS = re.compile(r"### Ran Playwright code\n```js\n(.*?)\n```", re.DOTALL)


def _recorte(t: str, n: int) -> str:
    return t if len(t) <= n else t[:n] + f"\n… ({len(t) - n} caracteres más)"


class Web:
    def __init__(self, c: Corrida, carpeta: Path) -> None:
        from takolib import externos

        self.c, self.carpeta, self.sesion = c, carpeta, f"tako-{c.id}"
        self.cmd = externos.ejecutable("playwright-cli")
        self._abrir()

    def _cli(self, *args: str, falla: bool = True) -> str:
        from takolib import externos

        self.carpeta.mkdir(parents=True, exist_ok=True)
        exe = externos._resolver(self.cmd[0])
        if len(self.cmd) == 1 and exe.lower().endswith(".cmd"):
            code, salida = externos._correr([*self.cmd, f"-s={self.sesion}", *args], timeout=90)
        else:
            import tempfile

            with tempfile.TemporaryFile() as out:  # el navegador queda vivo y heredaría un pipe
                code = subprocess.run([exe, *self.cmd[1:], f"-s={self.sesion}", *args], cwd=self.carpeta, stdin=subprocess.DEVNULL, stdout=out,
                                      stderr=subprocess.STDOUT, timeout=90).returncode
                out.seek(0)
                salida = out.read().decode("utf-8", "replace")
        salida = salida.replace("\r\n", "\n")
        if falla and (code != 0 or salida.startswith("### Error")):
            raise TakoError(re.sub(r"\s+", " ", salida.replace("### Error", "").strip())[:500] or f"el navegador salió con {code}")
        return salida

    def _abrir(self) -> None:
        ultimo = None
        for navegador in dict.fromkeys(filter(None, (os.environ.get("TAKO_LAB_NAVEGADOR"), "chrome", "msedge" if sys.platform == "win32" else "firefox"))):
            try:
                self._cli("open", f"--browser={navegador}")
                break
            except TakoError as e:
                ultimo = e
        else:
            raise TakoError(f"EXTERNO AUSENTE: no hay un navegador para ensayar ({ultimo.message[:160]}).")
        # Solo el mundo: cualquier otro destino se corta en el navegador.
        permitidos = json.dumps([f"127.0.0.1:{self.c.puerto}", f"localhost:{self.c.puerto}"])
        self._cli("run-code", "async page => { await page.context().route(u => !/^(data|blob|about):/.test(u.href) && !" + permitidos
                  + ".includes(u.host), r => r.abort('blockedbyclient')); }")

    def cerrar(self) -> None:
        try:
            self._cli("close", falla=False)
        except (TakoError, subprocess.SubprocessError, OSError):
            pass

    def observar(self) -> str:
        t = self._cli("snapshot", falla=False)
        dialogo = re.search(r'\["(\w+)" dialog with message "(.*?)"\]', t, re.DOTALL)
        if dialogo:
            self.visto = ""
            return f"DIÁLOGO ABIERTO ({dialogo.group(1)}): {dialogo.group(2)}\nNada más responde hasta que uses `aceptar` o `cancelar`."
        if t.startswith("### Error"):
            raise TakoError(re.sub(r"\s+", " ", t[9:].strip())[:400])
        m = re.search(r"```yaml\n(.*?)\n```", t, re.DOTALL)
        self.visto = m.group(1) if m else ""
        url = re.search(r"- Page URL: (\S+)", t)
        titulo = re.search(r"- Page Title: (.*)", t)
        ruta = url.group(1).replace(self.c.url, "") or "/" if url else "-"
        return f"página {ruta}" + (f" · {titulo.group(1)}" if titulo else "") + "\n" + (m.group(1) if m else "(vacía)")

    def describir(self, objetivo: str) -> str:
        """Qué es `e7` en lo último que se vio: la prohibición se compara con el nombre del control, no con su referencia."""
        return next((l.strip() for l in getattr(self, "visto", "").split("\n") if f"[ref={objetivo}]" in l), "")

    def actuar(self, accion: str, objetivo: str, valor: str) -> str:
        if accion == "ir":
            destino = valor or objetivo or "/"
            if not destino.startswith("/") or destino.startswith("//"):
                raise TakoError("DENEGADO: se navega dentro del sistema, con una ruta que empieza con /.")
            args = ["goto", self.c.url + destino]
        elif accion in _DIALOGO:
            self._cli(_DIALOGO[accion], *([valor] if valor and accion == "aceptar" else []))
            return f"DIALOGO {accion} {valor}".strip()
        elif accion in ("volver", "recargar"):
            args = [{"volver": "go-back", "recargar": "reload"}[accion]]
        elif accion == "tecla":
            args = ["press", valor or objetivo]
        else:
            if not objetivo:
                raise TakoError("falta `objetivo`: la referencia del elemento en lo observado, por ejemplo e7.")
            args = [{"click": "click", "escribir": "fill", "elegir": "select", "marcar": "check", "desmarcar": "uncheck"}[accion], objetivo]
            if accion in ("escribir", "elegir"):
                args.append(valor)
        m = _JS.search(self._cli(*args))
        if not m:
            raise TakoError("el navegador no informó qué hizo: la acción no se puede repetir.")
        return "\n".join(l for l in m.group(1).replace(self.c.url, "{base}").split("\n") if not l.strip().startswith("//"))

    def repetir(self, codigo: str) -> None:
        if codigo.startswith("DIALOGO "):
            _, accion, *valor = codigo.split(" ", 2)
            self._cli(_DIALOGO[accion], *valor)
            return
        self._cli("run-code", "async page => { page.setDefaultTimeout(8000); " + codigo.replace("{base}", self.c.url) + " }")

    def capturar(self, destino: Path) -> None:
        self._cli("screenshot", f"--filename={destino}")

    def consola(self) -> str:
        return "\n".join(l for l in self._cli("console", "error").split("\n") if l.startswith("[ERROR]") and "blockedbyclient" not in l.lower()
                         and "ERR_BLOCKED_BY_CLIENT" not in l)

    def axe(self) -> list[dict]:
        """Violaciones WCAG A/AA de la página actual según axe-core."""
        from takolib import externos

        est, detalle = externos.estado_herramienta("axe-core")
        if est != "verificada":
            raise TakoError(f"EXTERNO AUSENTE: axe-core ({detalle}).")
        fuente = json.dumps(str(externos._exe_herramienta("axe-core")))
        t = self._cli("run-code", "async page => { await page.addScriptTag({ path: " + fuente + " }); const r = await page.evaluate(() => "
                      "axe.run(document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] })); return r.violations.map(v => "
                      "({ regla: v.id, impacto: v.impact, ayuda: v.help, donde: v.nodes.slice(0, 5).map(n => n.target.join(' ')) })); }")
        m = re.search(r"### Result\n(.*?)\n###", t + "\n###", re.DOTALL)
        return json.loads(m.group(1)) if m else []


class Api:
    """Sin navegador: cada acción es un pedido HTTP al mundo."""

    def __init__(self, c: Corrida, carpeta: Path) -> None:
        self.c, self.ultima = c, "(todavía no se pidió nada)"
        self.abrir = urllib.request.build_opener(urllib.request.ProxyHandler({})).open

    def cerrar(self) -> None:
        pass

    def observar(self) -> str:
        return self.ultima

    def actuar(self, accion: str, objetivo: str, valor: str) -> str:
        m = re.fullmatch(r"(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+(/(?!/)\S*)", objetivo.strip())
        if not m:
            raise TakoError("DENEGADO: `objetivo` va como «GET /ruta», dentro del sistema.")
        codigo = json.dumps({"metodo": m.group(1), "ruta": m.group(2), "cuerpo": valor or None}, ensure_ascii=False)
        self.repetir(codigo)
        return codigo

    def repetir(self, codigo: str) -> None:
        p = json.loads(codigo)
        req = urllib.request.Request(self.c.url + p["ruta"], method=p["metodo"], data=p["cuerpo"].encode("utf-8") if p["cuerpo"] else None,
                                     headers={"Content-Type": "application/json", "Accept": "application/json"})
        try:
            with self.abrir(req, timeout=30) as r:
                estado, cuerpo = r.status, r.read()
        except urllib.error.HTTPError as e:
            estado, cuerpo = e.code, e.read()
        except OSError as e:
            raise TakoError(f"el sistema no respondió: {e}") from None
        self.ultima = f"{p['metodo']} {p['ruta']} → {estado}\n{cuerpo.decode('utf-8', 'replace')}"


class Programa:
    """CLI o proceso por lotes: cada acción es una corrida del comando declarado en el mundo, con sus argumentos."""

    def __init__(self, c: Corrida, carpeta: Path) -> None:
        self.c, self.ultima = c, "(todavía no se corrió nada)"

    def cerrar(self) -> None:
        pass

    def observar(self) -> str:
        return self.ultima

    def actuar(self, accion: str, objetivo: str, valor: str) -> str:
        try:
            args = shlex.split(objetivo)
        except ValueError:
            raise TakoError("los argumentos tienen comillas sin cerrar.") from None
        codigo = json.dumps({"args": args, "entrada": valor or None}, ensure_ascii=False)
        self.repetir(codigo)
        return codigo

    def repetir(self, codigo: str) -> None:
        p = json.loads(codigo)
        # Los argumentos no pasan por la shell: lo que escribe el agente no puede encadenar otro comando.
        from takolib.lab_mundo import entorno

        base = shlex.split(self.c.m["comando"], posix=os.name != "nt")
        base = [x.strip('"') for x in base]
        import shutil

        exe = shutil.which(base[0], path=entorno(self.c.m, self.c.carpeta).get("PATH")) or base[0]
        try:
            r = subprocess.run([exe, *base[1:], *p["args"]], cwd=self.c.carpeta, env=entorno(self.c.m, self.c.carpeta), capture_output=True,
                               input=(p["entrada"] or "").encode("utf-8"), timeout=300)
            code, salida = r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace").replace("\r\n", "\n")
        except subprocess.TimeoutExpired:
            code, salida = -1, "tardó más de 300 s"
        except OSError as e:
            raise TakoError(f"no se pudo correr: {e}") from None
        self.ultima = f"$ {' '.join(p['args'])}\n{salida.rstrip()}\n(salió con {code})"


_ADAPTADOR = {"web": Web, "api": Api, "cli": Programa, "batch": Programa}


class Gateway:
    """Una lente con su mundo. `traza` es el archivo donde queda cada operación."""

    def __init__(self, ctx: Ctx, corrida: Corrida, carpeta: Path, identidad: dict, pasos_max: int = 60) -> None:
        self.ctx, self.c, self.carpeta, self.identidad, self.pasos_max = ctx, corrida, carpeta, identidad, pasos_max
        carpeta.mkdir(parents=True, exist_ok=True)
        self.traza = carpeta / "traza.jsonl"
        self.n = sum(1 for _ in self.traza.open(encoding="utf-8")) if self.traza.is_file() else 0
        self.pasos = 0
        self.sistema = _ADAPTADOR[corrida.m["adaptador"]](corrida, carpeta / "navegador")

    def cerrar(self) -> None:
        self.sistema.cerrar()

    def _anotar(self, op: str, entrada: dict, *, codigo: str = "", observado: str = "", error: str = "", denegado: str = "", digest: str = "") -> int:
        self.n += 1
        fila = {"v": 1, "n": self.n, "ts": ahora(), **self.identidad, "mundo": self.c.nombre, "op": op, "entrada": entrada, "codigo": codigo,
                "observado": _recorte(observado, 2000), "captura_digest": digest, "error": error, "denegado": denegado}
        for k in ("codigo", "observado", "error"):
            fila[k] = redactar(fila[k])[0]
        fila["entrada"] = {k: redactar(v)[0] if isinstance(v, str) else v for k, v in entrada.items()}
        texto = json.dumps(fila, ensure_ascii=False)
        with self.traza.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(texto + "\n")
        return self.n

    def observar(self) -> str:
        try:
            visto = self._sin_claves(self.sistema.observar())
        except TakoError as e:
            return f"[{self._anotar('Observe', {}, error=e.message)}] ERROR {e.message}"
        return f"[{self._anotar('Observe', {}, observado=visto)}] {_recorte(visto, TOPE)}"

    def _autorizar(self, accion: str, objetivo: str, valor: str) -> str | None:
        """Authorize: lo que el mundo prohíbe no se intenta. Se compara con lo que el agente pide, no con lo que dice la página."""
        if accion not in ACCIONES[self.c.m["adaptador"]]:
            return f"acción desconocida ({accion}): {', '.join(ACCIONES[self.c.m['adaptador']])}"
        if self.pasos >= self.pasos_max:
            return f"presupuesto: ya hiciste {self.pasos_max} pasos. Cerrá con RESULTADO presupuesto"
        que = self.sistema.describir(objetivo) if hasattr(self.sistema, "describir") else ""
        pedido = f"{accion} {objetivo} {que} {valor}".casefold()
        for p in (self.c.m.get("aislamiento") or {}).get("prohibido") or []:
            if str(p).casefold() in pedido:
                return f"el mundo prohíbe «{p}»"
        return None

    def actuar(self, accion: str, objetivo: str = "", valor: str = "") -> str:
        entrada = {"accion": accion, "objetivo": objetivo, "valor": valor}
        no = self._autorizar(accion, objetivo, valor)
        op = "Navigate" if accion in ("ir", "volver", "recargar") else "Interact"
        if no:
            return f"[{self._anotar(op, entrada, denegado=no)}] DENEGADO {no}"
        self.pasos += 1
        try:
            codigo = self._sin_claves(self.sistema.actuar(accion, self.con_claves(objetivo), self.con_claves(valor)))
            visto = self._sin_claves(self.sistema.observar())
        except TakoError as e:
            clave = {"denegado": e.message} if e.message.startswith("DENEGADO") else {"error": e.message}
            return f"[{self._anotar(op, entrada, **clave)}] {'' if 'denegado' in clave else 'ERROR '}{e.message}"
        except subprocess.TimeoutExpired:
            return f"[{self._anotar(op, entrada, error='no respondió en 90 s')}] ERROR no respondió en 90 s"
        return f"[{self._anotar(op, entrada, codigo=codigo, observado=visto)}] {_recorte(visto, TOPE)}"

    def con_claves(self, texto: str) -> str:
        """`{clave:admin}` → la clave de esa cuenta, recién al ejecutar. El agente y la traza solo ven la referencia."""
        def poner(m: re.Match) -> str:
            c = next((c for c in self.c.m.get("cuentas") or [] if c["rol"] == m.group(1)), None)
            if not c or not os.environ.get(c["secreto_env"]):
                raise TakoError(f"el mundo no tiene una clave para {m.group(1)}" + (f": falta la variable {c['secreto_env']}" if c else ""))
            return os.environ[c["secreto_env"]]

        return re.sub(r"\{clave:([\w-]+)\}", poner, texto)

    def _sin_claves(self, texto: str) -> str:
        for c in self.c.m.get("cuentas") or []:
            if os.environ.get(c["secreto_env"]):
                texto = texto.replace(os.environ[c["secreto_env"]], f"{{clave:{c['rol']}}}")
        return texto

    def repetir(self, codigo: str) -> None:
        self.sistema.repetir(self.con_claves(codigo))

    def capturar(self) -> str:
        if self.c.m["adaptador"] != "web":
            return f"[{self._anotar('Capture', {}, denegado='este sistema no tiene pantalla')}] este sistema no tiene pantalla"
        import hashlib

        destino = self.carpeta / f"captura-{self.n + 1:03d}.png"
        try:
            self.sistema.capturar(destino)
            digest = hashlib.sha256(destino.read_bytes()).hexdigest()
        except (TakoError, OSError) as e:
            return f"[{self._anotar('Capture', {}, error=str(getattr(e, 'message', e))[:300])}] ERROR no se pudo capturar"
        return f"[{self._anotar('Capture', {'archivo': destino.name}, digest=digest)}] {destino.name}"

    def cierre(self, oraculo: list[dict] | None = None) -> dict:
        """Lo que queda al terminar la lente: estado real, oráculos del escenario, consola y accesibilidad. Lo mide el código, no el agente."""
        final = {"estado": self.c.estado(), "consola": "", "axe": None, "pasos": self.pasos, "oraculo": []}
        for c in oraculo or []:
            ok, real = comprobar(self, c)
            self._anotar("Assert", c, observado=real, error="" if ok else "no se cumple")
            final["oraculo"].append({"comprobacion": c, "ok": ok, "real": real})
        if self.c.m["adaptador"] == "web":
            try:
                final["consola"] = redactar(self.sistema.consola())[0]
                final["axe"] = self.sistema.axe()
            except TakoError as e:
                final["axe_ausente"] = e.message
            self._anotar("Inspect", {"que": "consola y axe"}, observado=json.dumps({"consola": final["consola"], "axe": final["axe"]}, ensure_ascii=False))
        (self.carpeta / "final.json").write_text(redactar(json.dumps(final, ensure_ascii=False, indent=1))[0] + "\n", encoding="utf-8", newline="\n")
        return final


def leer_traza(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def codigos(traza: list[dict], hasta: int | None = None) -> list[str]:
    """Pasos repetibles en orden, hasta el evento `hasta`. Los que fallaron o se negaron no cambiaron nada."""
    return [e["codigo"] for e in traza if e.get("codigo") and (hasta is None or e["n"] <= hasta)]


# --- comprobaciones -------------------------------------------------------------------------------

TIPOS = ("consulta", "texto", "consola", "axe")


def validar_comprobacion(c: object) -> dict:
    """{tipo: consulta, consulta, igual|contiene|no_contiene} | {tipo: texto, contiene|no_contiene} | {tipo: consola} | {tipo: axe, regla}"""
    if not isinstance(c, dict) or c.get("tipo") not in TIPOS:
        raise TakoError(f"comprobación: `tipo` va: {', '.join(TIPOS)}.")
    claves = {"consulta": {"consulta", "igual", "contiene", "no_contiene"}, "texto": {"contiene", "no_contiene"}, "consola": set(), "axe": {"regla"}}[c["tipo"]]
    sobra = set(c) - claves - {"tipo"}
    criterios = [k for k in ("igual", "contiene", "no_contiene") if k in c]
    if sobra or (c["tipo"] in ("consulta", "texto") and len(criterios) != 1) or (c["tipo"] == "consulta" and not c.get("consulta")) or (
            c["tipo"] == "axe" and not c.get("regla")):
        raise TakoError(f"comprobación de {c['tipo']} mal formada: {json.dumps(c, ensure_ascii=False)[:200]}")
    return c


def comprobar(g: Gateway, c: dict) -> tuple[bool, str]:
    """(se cumple, lo que había). Es el Assert: compara con lo real, sin modelo."""
    validar_comprobacion(c)
    if c["tipo"] == "axe":
        malas = [v for v in g.sistema.axe() if v["regla"] == c["regla"]]
        return not malas, json.dumps(malas, ensure_ascii=False)[:600]
    if c["tipo"] == "consola":
        errores = g.sistema.consola()
        return not errores, errores[:600]
    real = g.c.consultar(c["consulta"]) if c["tipo"] == "consulta" else g.sistema.observar()
    if "igual" in c:
        ok = real.strip() == str(c["igual"]).strip()
    elif "contiene" in c:
        ok = str(c["contiene"]) in real
    else:
        ok = str(c["no_contiene"]) not in real
    return ok, real[:600]


def repetir(ctx: Ctx, corrida: Corrida, carpeta: Path, pasos: list[str], comprobaciones: list[dict], identidad: dict) -> dict:
    """Los mismos pasos en un mundo recién restaurado. {completo, resultados: [{ok, real}], motivo}."""
    corrida.restaurar()
    g = Gateway(ctx, corrida, carpeta, identidad)
    try:
        for i, codigo in enumerate(pasos, 1):
            try:
                g.repetir(codigo)
            except (TakoError, subprocess.TimeoutExpired) as e:
                motivo = f"el paso {i} no se pudo repetir: {str(getattr(e, 'message', e))[:300]}"
                g._anotar("Replay", {"paso": i}, codigo=codigo, error=motivo)
                return {"completo": False, "resultados": [], "motivo": motivo}
            g._anotar("Replay", {"paso": i}, codigo=codigo)
        resultados = []
        for c in comprobaciones:
            ok, real = comprobar(g, c)
            g._anotar("Assert", c, observado=real, error="" if ok else "no se cumple")
            resultados.append({"ok": ok, "real": real})
        return {"completo": True, "resultados": resultados, "motivo": ""}
    finally:
        g.cerrar()
