"""Servidor MCP del Lab, por stdio. Es lo único que tiene en la mano quien ensaya: las herramientas dependen de su modo.

`TAKO_LAB=CP-001/usuario-principal/ensayo` dice quién es. Lo fija `lab_sesion` al abrir la sesión, no el agente.
"""

from __future__ import annotations

import json
import os
import re
import sys

from takolib import lab_evidencia as ev, lab_gateway as gw, lab_mundo as mundo
from takolib.ctx import Ctx
from takolib.errores import TakoError

ENV = "TAKO_LAB"
MODOS = ("ensayo", "critica", "oraculo", "compilar", "aceptar")
_TXT, _INT = {"type": "string"}, {"type": "integer"}
_COMP = {"type": "object", "description": "{\"tipo\":\"consulta\",\"consulta\":N,\"igual\"|\"contiene\"|\"no_contiene\":T} · {\"tipo\":\"texto\",\"contiene\"|\"no_contiene\":T} · "
                                          "{\"tipo\":\"consola\"} (sin errores) · {\"tipo\":\"axe\",\"regla\":R}"}


def _h(nombre: str, desc: str, req: tuple = (), **props) -> dict:
    return {"name": nombre, "description": desc, "inputSchema": {"type": "object", "properties": props, "required": list(req), "additionalProperties": False}}


_HALLAZGO = _h("anotar_hallazgo", "Anota algo que salió mal o costó. `desde` y `hasta` son los números [n] de la traza donde se ve.", ("tipo", "esperado", "observado"),
               tipo={"type": "string", "enum": list(ev.TIPOS)}, esperado=_TXT, observado=_TXT, desde=_INT, hasta=_INT)
HERRAMIENTAS = {
    "ensayo": [
        _h("observar", "Lo que se ve ahora en el sistema."),
        _h("actuar", "", ("accion",), accion=_TXT, objetivo=_TXT, valor=_TXT),
        _h("capturar", "Saca una captura de la pantalla, para adjuntar a un hallazgo."),
        _HALLAZGO,
        _h("terminar", "Cierra el ensayo. Es lo último que hacés.", ("resultado", "resumen"), resultado={"type": "string", "enum": list(ev.RESULTADOS)}, resumen=_TXT),
    ],
    "critica": [_h("ver_lente", "Recorrido completo de una lente: qué hizo y qué vio.", ("lente",), lente=_TXT), _HALLAZGO,
                _h("terminar", "Cierra la crítica.", ("resumen",), resumen=_TXT)],
    "oraculo": [
        _h("ver_campana", "Lentes, escenarios, resultado de cada una, estado real en que quedó el sistema y hallazgos."),
        _h("ver_lente", "Recorrido completo de una lente.", ("lente",), lente=_TXT),
        _h("dictaminar", "Di si el sistema quedó como corresponde después de una lente, por su estado real y no por lo que mostró.", ("lente", "sistema", "motivo"),
           lente=_TXT, sistema={"type": "string", "enum": ["correcto", "incorrecto", "no se puede saber"]}, motivo=_TXT),
        _h("anotar_hallazgo", "Suma un defecto que la lente no vio. `viola`: AC-NN, F1 a F3, INV-NN o WCAG-…; vacío si no contradice nada acordado.",
           ("lente", "tipo", "esperado", "observado", "desde", "hasta"), lente=_TXT, tipo={"type": "string", "enum": list(ev.TIPOS)}, esperado=_TXT, observado=_TXT,
           desde=_INT, hasta=_INT),
        _h("repetir", "Repite los pasos del hallazgo en tres mundos restaurados y mira si la comprobación falla. `comprobacion` describe lo que TIENE QUE cumplirse.",
           ("hallazgo",), hallazgo=_TXT, comprobacion=_COMP, viola=_TXT),
        _h("unir", "Dos hallazgos son el mismo.", ("queda", "duplicado"), queda=_TXT, duplicado=_TXT),
        _h("terminar", "Cierra la consolidación.", ("resumen",), resumen=_TXT),
    ],
    "compilar": [
        _h("ver_hallazgo", "El hallazgo y los pasos de su traza, con su número.", ("hallazgo",), hallazgo=_TXT),
        _h("proponer", "Propone la prueba permanente. Se corre sola contra el proyecto de hoy, donde tiene que pasar, y contra el build con el defecto, donde tiene que fallar.",
           ("hallazgo", "titulo", "comprobaciones"), hallazgo=_TXT, titulo=_TXT, pasos={"type": "array", "items": _INT}, comprobaciones={"type": "array", "items": _COMP}),
        _h("terminar", "Cierra.", ("resumen",), resumen=_TXT),
    ],
    "aceptar": [
        _h("ver_propuesta", "La prueba propuesta, el hallazgo del que sale y cómo se validó.", ("propuesta",), propuesta=_TXT),
        _h("aceptar", "La prueba detecta ese defecto y solo ese. Queda sellada.", ("propuesta", "motivo"), propuesta=_TXT, motivo=_TXT),
        _h("rechazar", "No sirve como regresión: decí por qué.", ("propuesta", "motivo"), propuesta=_TXT, motivo=_TXT),
        _h("terminar", "Cierra.", ("resumen",), resumen=_TXT),
    ],
}
_COMO_ACTUAR = {
    "web": "Hace una acción y devuelve lo que se ve. accion: ir (valor=/ruta), click, escribir (valor), elegir (valor), marcar, desmarcar, tecla (valor: Tab, Enter, Escape, "
           "ArrowDown…), volver, recargar, y `aceptar` o `cancelar` si se abre un diálogo. objetivo: la referencia del elemento, como e7.",
    "api": "Hace un pedido y devuelve la respuesta. accion: pedir. objetivo: «POST /ordenes». valor: el cuerpo JSON.",
    "cli": "Corre el programa y devuelve la salida. accion: ejecutar. objetivo: los argumentos. valor: lo que entra por stdin.",
    "batch": "Corre el proceso y devuelve la salida. accion: ejecutar. objetivo: los argumentos. valor: lo que entra por stdin.",
}


class Sesion:
    def __init__(self, ctx: Ctx, identidad: str) -> None:
        m = re.fullmatch(r"(CP-\d{3})/([a-z0-9-]+)/([a-z]+)", identidad or "")
        if not m or m.group(3) not in MODOS:
            raise TakoError("este servidor lo abre `tako lab`, no un agente.")
        self.ctx, (self.cp, self.lente, self.modo) = ctx, m.groups()
        self.corrida = self.gateway = None
        self.termino = False
        if self.modo == "ensayo":
            self.l = ev._lente(ev.cargar(ctx, self.cp), self.lente)
            self.m = mundo.cargar(ctx, self.l["mundo"])

    def herramientas(self) -> list[dict]:
        salida = json.loads(json.dumps(HERRAMIENTAS[self.modo]))
        for h in salida:
            if h["name"] == "actuar":
                h["description"] = _COMO_ACTUAR[self.m["adaptador"]]
        return salida

    def _puerta(self) -> gw.Gateway:
        if self.gateway is None:  # el mundo se levanta con la primera acción: el runtime no espera para conectarse
            c = mundo.abrir(self.ctx, self.m)
            c.__enter__()
            self.corrida = c
            self.gateway = gw.Gateway(self.ctx, c, ev.carpeta(self.ctx, self.cp) / self.lente,
                                      {"campana": self.cp, "lente": self.lente, "perfil": self.l["perfil"]}, self.l["pasos"])
            if self.m["adaptador"] == "web":
                self.gateway.actuar("ir", "", str(self.m.get("salud") or "/"))
                self.gateway.pasos = 0
        return self.gateway

    def llamar(self, nombre: str, a: dict) -> str:
        if self.termino:
            raise TakoError("ya terminaste: no queda nada por hacer.")
        if nombre not in {h["name"] for h in HERRAMIENTAS[self.modo]}:
            raise TakoError(f"no tenés la herramienta {nombre}.")
        r = getattr(self, f"_{self.modo}_{nombre}", None) or getattr(self, f"_{nombre}")
        salida = r(**a)
        return salida if isinstance(salida, str) else json.dumps(salida, ensure_ascii=False, indent=1)

    # --- ensayo ---

    def _observar(self) -> str:
        return self._puerta().observar()

    def _actuar(self, accion: str, objetivo: str = "", valor: str = "") -> str:
        return self._puerta().actuar(accion, objetivo, valor)

    def _capturar(self) -> str:
        return self._puerta().capturar()

    def _anotar_hallazgo(self, tipo: str, esperado: str, observado: str, desde: int | None = None, hasta: int | None = None) -> str:
        h = ev.anotar(self.ctx, self.cp, self.lente, tipo=tipo, esperado=esperado, observado=observado, desde=desde, hasta=hasta)
        return f"{h['id']} anotado" + ("" if h["traza"] or self.modo == "critica" else ". Sin un tramo `desde`/`hasta` de la traza queda como observación")

    def _ensayo_terminar(self, resultado: str, resumen: str) -> str:
        d = self._cerrar_lente(resultado, resumen)
        self.termino = True
        self._soltar()  # ya: al cerrar la sesión el runtime mata este proceso sin esperar
        return f"cerrado: {resultado}, {len([h for h in d['hallazgos'] if self.lente in h['lentes']])} hallazgo(s). Contestá con una línea y terminá."

    def _cerrar_lente(self, resultado: str, resumen: str) -> dict:
        final = self._puerta().cierre(self.l["escenario"].get("oraculo"))
        d = ev.cerrar_lente(self.ctx, self.cp, self.lente, resultado, final)
        ev.cambiar(self.ctx, self.cp, lambda d: ev._lente(d, self.lente).update(resumen=resumen.strip()[:1200]))
        return d

    # --- lectura común ---

    def _ver_lente(self, lente: str) -> dict:
        l = ev._lente(ev.cargar(self.ctx, self.cp), lente)
        traza = gw.leer_traza(ev.carpeta(self.ctx, self.cp) / lente / "traza.jsonl")
        return {"lente": lente, "persona": l.get("persona"), "objetivo": l["escenario"]["objetivo"], "resultado": l.get("resultado"), "resumen": l.get("resumen"),
                "pasos": [{"n": e["n"], "op": e["op"], "entrada": e["entrada"], "vio": e["observado"][:900], **{k: e[k] for k in ("error", "denegado") if e[k]}} for e in traza]}

    def _terminar(self, resumen: str) -> str:
        ev.cambiar(self.ctx, self.cp, lambda d: d.setdefault("cierres", {}).update({f"{self.modo}:{self.lente}": resumen.strip()[:1500]}))
        self.termino = True
        return "cerrado. Contestá con una línea y terminá."

    def _critica_terminar(self, resumen: str) -> str:
        ev.cambiar(self.ctx, self.cp, lambda d: ev._lente(d, self.lente).update(estado="terminada", resultado="completo", resumen=resumen.strip()[:1200], hasta=ev.ahora()))
        return self._terminar(resumen)

    # --- oráculo ---

    def _ver_campana(self) -> dict:
        d = ev.cargar(self.ctx, self.cp)
        salida = {"objetivo del expediente": d["expediente"], "criterios": d.get("criterios"), "lentes": [], "hallazgos": d["hallazgos"]}
        for l in d["lentes"]:
            if l["estado"] != "terminada":
                salida["lentes"].append({"lente": l["lente"], "estado": l["estado"]})
                continue
            try:
                final = json.loads((ev.carpeta(self.ctx, self.cp) / l["lente"] / "final.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                final = {}
            salida["lentes"].append({k: l.get(k) for k in ("lente", "resultado", "resumen", "cuadrante", "recorrido", "contaminada", "escenario")}
                                    | {"estado real al terminar": final.get("estado"), "oraculo del escenario": final.get("oraculo"), "errores de consola": final.get("consola")})
        salida["consultas declaradas"] = {i: list(mundo.cargar(self.ctx, i).get("consultas") or {}) for i in {l["mundo"] for l in d["lentes"]}}
        return salida

    def _dictaminar(self, lente: str, sistema: str, motivo: str) -> str:
        def cambio(d: dict) -> None:
            l = ev._lente(d, lente)
            l["dictamen"] = {"sistema": sistema, "motivo": motivo.strip()[:600]}
            if sistema != "no se puede saber":
                logro = str(l.get("resultado")).startswith("completo")
                l["cuadrante"] = {(True, True): "exito", (True, False): "defecto-silencioso", (False, True): "defecto-experiencia",
                                  (False, False): "defecto-funcional"}[(logro, sistema == "correcto")]

        ev.cambiar(self.ctx, self.cp, cambio)
        return f"anotado: {sistema}"

    def _oraculo_anotar_hallazgo(self, lente: str, tipo: str, esperado: str, observado: str, desde: int, hasta: int) -> dict:
        return ev.anotar(self.ctx, self.cp, lente, tipo=tipo, esperado=esperado, observado=observado, desde=desde, hasta=hasta, origen="oraculo")

    def _repetir(self, hallazgo: str, comprobacion: dict | None = None, viola: str = "") -> dict:
        h = ev.repetir(self.ctx, self.cp, hallazgo, comprobacion, viola or None)
        return {k: h.get(k) for k in ("id", "nivel", "estado", "nota", "viola", "repeticiones")}

    def _unir(self, queda: str, duplicado: str) -> str:
        h = ev.unir(self.ctx, self.cp, queda, duplicado)
        return f"{duplicado} es {queda}; lo vieron {', '.join(h['lentes'])}"

    # --- regresión ---

    def _ver_hallazgo(self, hallazgo: str) -> dict:
        h = ev.hallazgo(ev.cargar(self.ctx, self.cp), hallazgo)
        traza = gw.leer_traza(ev.carpeta(self.ctx, self.cp) / h["lentes"][0] / "traza.jsonl")
        return h | {"pasos": [{"n": e["n"], "codigo": e["codigo"]} for e in traza if e["codigo"] and h["traza"] and e["n"] <= h["traza"][1]]}

    def _proponer(self, hallazgo: str, titulo: str, comprobaciones: list[dict], pasos: list[int] | None = None) -> dict:
        p = ev.proponer_regresion(self.ctx, self.cp, hallazgo, pasos or None, comprobaciones, titulo, f"{self.cp}/{self.lente}/{self.modo}")
        return {"propuesta": p["id"], "validacion": p["validacion"]}

    def _ver_propuesta(self, propuesta: str) -> dict:
        path = mundo.raiz(self.ctx) / "regresion" / "propuestas" / f"{propuesta}.json"
        if not re.fullmatch(r"RG-\d{3}-\d{2}", propuesta) or not path.is_file():
            raise TakoError(f"no hay una propuesta {propuesta}.")
        p = json.loads(path.read_text(encoding="utf-8"))
        return p | {"hallazgo completo": ev.hallazgo(ev.cargar(self.ctx, p["hallazgo"].split("/")[0]), p["hallazgo"].split("/")[1])}

    def _aceptar(self, propuesta: str, motivo: str) -> str:
        ev.aceptar(self.ctx, propuesta, f"{self.cp}/{self.lente}/{self.modo}", motivo)
        return f"{propuesta} sellada"

    def _rechazar(self, propuesta: str, motivo: str) -> str:
        ev.rechazar(self.ctx, propuesta, f"{self.cp}/{self.lente}/{self.modo}", motivo)
        return f"{propuesta} rechazada"

    def cerrar(self) -> None:
        """Se cortó la sesión: si no terminó, se cierra igual con lo que haya, para no perder la traza."""
        try:
            if self.modo == "ensayo" and not self.termino and self.gateway is not None:
                self._cerrar_lente("bloqueado", "la sesión se cerró sin terminar")
        finally:
            self._soltar()

    def _soltar(self) -> None:
        g, c, self.gateway, self.corrida = self.gateway, self.corrida, None, None
        if g is not None:
            g.cerrar()
        if c is not None:
            c.__exit__()


def servir(ctx: Ctx, entrada=None, salida=None) -> int:
    entrada, salida = entrada or sys.stdin, salida or sys.stdout

    def manda(**d) -> None:
        salida.write(json.dumps({"jsonrpc": "2.0", **d}, ensure_ascii=False) + "\n")
        salida.flush()

    s = Sesion(ctx, os.environ.get(ENV) or "")
    try:
        for linea in entrada:
            try:
                p = json.loads(linea)
            except ValueError:
                continue
            if not isinstance(p, dict) or "id" not in p:
                continue  # notificación
            metodo, params = p.get("method"), p.get("params") or {}
            if metodo == "initialize":
                manda(id=p["id"], result={"protocolVersion": params.get("protocolVersion") or "2025-06-18", "capabilities": {"tools": {}},
                                          "serverInfo": {"name": "tako-lab", "version": "1"}})
            elif metodo == "ping":
                manda(id=p["id"], result={})
            elif metodo == "tools/list":
                manda(id=p["id"], result={"tools": s.herramientas()})
            elif metodo == "tools/call":
                try:
                    texto, error = s.llamar(str(params.get("name")), params.get("arguments") or {}), False
                except TakoError as e:
                    texto, error = e.message, True
                except TypeError as e:
                    texto, error = f"argumentos: {e}", True
                except Exception as e:  # noqa: BLE001 — un defecto del Lab no puede dejar colgada a la sesión
                    texto, error = f"el Lab falló: {type(e).__name__}: {str(e)[:300]}", True
                manda(id=p["id"], result={"content": [{"type": "text", "text": texto}], "isError": error})
            else:
                manda(id=p["id"], error={"code": -32601, "message": f"método desconocido: {metodo}"})
    finally:
        s.cerrar()
    return 0
