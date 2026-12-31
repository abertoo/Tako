#!/usr/bin/env python3
"""CLI `tako`: el único que escribe L0, tablero, sesión y ledger."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from takolib import estado  # noqa: E402
from takolib.ctx import Args, armar, emitir  # noqa: E402
from takolib.errores import TakoError  # noqa: E402
from takolib.util import forzar_utf8  # noqa: E402

USO = """tako — delivery de Tako (L0, tablero, checkpoint, locks, tokens)

  init new activo get set add dec-lock tarea mascara gate bitacora artefacto siguiente
  paquete nacer validar cerrar lock unlock vuelta bloquear desbloquear partir quorum
  pause abandonar tokens tablero checkpoint restart context heartbeat memoria mapa
  aprender herramienta autonomia hooks doctor migrar auditoria aprobar rechazar evidencia correctiva handshake statusline externos features runbook hecha arranque modelos
  capacidades dashboard despachar conocer reorganizar economia causa lab

Empezar o reparar el alta de un repo: `tako init`. Diagnóstico sin tocar nada: `tako arranque`.

Flag global: --json. Si falta el ID se usa el expediente activo.
Referencia completa: skills/control/references/rutinas.md"""

# T6b (rc.12): `tako <comando> --help` responde sin tocar nada (en la corrida ciega 3 Control tuvo que leer el
# código para saber la forma de `aprobar`). Sin id se usa el expediente activo.
AYUDA = {
    "init": "tako init [--jira CLAVE] [--prefijo P] [--etiquetas a,b] [--capacidades a,b|recomendadas|ninguna] [--obligatorias a,b]\n"
            "          [--agregar nombre=RUTA]... [--raiz RUTA] [--proyecto NOMBRE] [--migrar] [--declinar] [--sin-preguntar]\n"
            "  Crea, retoma o repara el alta del repo. Repetirlo no duplica nada ni vuelve a preguntar lo contestado.\n"
            "  --migrar aplica la migración de 0.3.2 (antes guarda un backup). --declinar deja el repo como está.\n"
            "  --etiquetas las lleva todo issue que cree Tako: sirve para separar pruebas en un proyecto compartido.",
    "arranque": "tako arranque                    estado del alta, requisito por requisito, y cómo reparar cada uno\n"
                "tako arranque --limpiar [--aplicar]  saca configuración vieja que contradice al plugin (seco por defecto)",
    "capacidades": "tako capacidades                 especialistas elegidos en este repo y cuáles están disponibles",
    "context": "tako context                      consumo en vivo de cada agente de la sesión: tokens, ventana, corte y nivel\n"
               "tako context --used N --limit N   checkpoint si el uso pasa el tope",
    "handshake": "tako handshake guardar --rol R [--tarea T-01] [--del-oficio | --archivo PATH]\n"
                 "  Guarda el resumen (HECHO, PENDIENTE, HALLAZGOS), lo suma al paquete y deja nacido el reemplazo. Con --rol control, solo lo guarda.\n"
                 "tako handshake listar",
    "despachar": "tako despachar [N-NNNN] [--sin-objetivo-nativo]\n"
                 "  Abre una sesión propia del runtime para un oficio ya nacido: contexto limpio, modelo fijo y objetivo. Tarda.\n"
                 "  Si llega al corte de contexto, guarda su resumen y sigue solo con el reemplazo.",
    "conocer": 'tako conocer ver [TEXTO] [--tema T]\n'
               'tako conocer agregar --tema T --texto "…" [--fuente archivo:RUTA | jira:CLAVE | comando:"…" | persona] [--estado E]\n'
               'tako conocer contradecir C-NNNN --texto "…" --fuente F      marca los dos hasta que la persona decida\n'
               'tako conocer confirmar C-NNNN                              la corre la persona\n'
               'tako conocer retirar C-NNNN --motivo "…"  ·  tako conocer revisar\n'
               "  Temas: negocio, proceso, datos, contrato, componente, operacion, riesgo.",
    "reorganizar": 'tako reorganizar plan --mover origen=destino [--mover …] --motivo "…" [--prueba "…"] | --archivo mapa.json\n'
                   "tako reorganizar ver [R-NNNN]\n"
                   "tako reorganizar aplicar|deshacer R-NNNN                   las corre la persona\n"
                   "  Corre las pruebas antes y después. Si algo no da igual, restaura solo lo que movió.",
    "dashboard": "tako dashboard [--salida X] [--abrir] [--json] [--csv]   regenera el HTML de consumo de tokens",
    "guia": "tako guia [corto | E4 | E4.4 | R-GATE]...   una sección de las guías de Control, sin cargar el archivo entero",
    "aprobar": 'tako aprobar [TK-DEL-NNNN] g0|g1|g2|DEC-NN [--saltear] [--motivo "…"]\n'
               "tako aprobar [TK-DEL-NNNN] g0 g1           los dos con una sola confirmación; g2 va siempre solo\n"
               "  La corre la persona en su terminal, no Control. --saltear solo vale para g0.",
    "rechazar": 'tako rechazar [TK-DEL-NNNN] g0|g1|g2|DEC-NN --motivo "…"\n  La corre la persona en su terminal.',
    "hecha": "tako hecha [TK-DEL-NNNN] --probado\n"
             "  La corre la persona después de probar el runbook (pendiente_despliegue → hecha).",
    "gate": 'tako gate [TK-DEL-NNNN] g0|g1|g2                      consulta el gate\n'
            'tako gate [TK-DEL-NNNN] g0|g1|g2 solicitar --resumen "…"  Control pide la aprobación\n'
            "  Aprobar o rechazar lo hace la persona: `tako aprobar gN` / `tako rechazar gN`.",
    "unlock": 'tako unlock [TK-DEL-NNNN] [T-NN] [--forzar --motivo "…"]\n  --forzar lo decide la persona.',
    "autonomia": "tako autonomia                         quién aprueba los gates y qué hay delegado\n"
                 "tako autonomia delegar [--gates g0,g1] [--tamanos trivial,chica] [--dias 30] [--max 20]\n"
                 "tako autonomia usuario                 retira la delegación\n"
                 "  Delegar y retirar los corre la persona. Solo tareas sin riesgo; G2 nunca se delega.",
    "causa": "tako causa [ID] --requisito CLAVE | --defecto CLAVE [--compartida \"qué parte hace cada uno\"]\n"
             "  Vincula el expediente a lo que ya está en Jira. Sin argumentos, muestra de dónde nace.",
    "modelos": "tako modelos                          consulta: habilitados y modelo por oficio\n"
               "tako modelos probar <modelo> [--runtime claude-code]\n"
               "tako modelos asignar <rol> <modelo>\n"
               "tako modelos quitar <modelo>\n"
               "tako modelos recomendar                compara los modelos usados en este repo, o dice que no alcanza\n"
               "tako modelos delegar <modelo> [--modo delegated|adaptive] [--explorar 0.2] [--margen 0.05|0.1] [--mejora 0.2]\n"
               "tako modelos modo manual|advisory      termina la delegación\n"
               "  Todo menos consultar y recomendar lo corre la persona. Un modelo queda habilitado solo si pasa la prueba.",
    "lab": 'tako lab init · mundo [ID] · plan [--completa] · ensayar [CP-NNN] [lente…] · consolidar [CP-NNN] · estado [CP-NNN]\n'
           'tako lab repetir CP-NNN/H-NN [--comprobacion JSON] [--viola AC-NN]   tres veces en un mundo restaurado\n'
           'tako lab fijar CP-NNN/H-NN    una sesión escribe la prueba permanente y otra la acepta\n'
           'tako lab regresion · recorridos CP-A CP-B · pasaporte · escape --desc "…" [--anticipado CP-NNN/H-NN] · metricas · limpiar\n'
           "  Ensaya el sistema en una copia, con agentes que no ven el código. Solo lo que se repite y viola algo acordado bloquea.",
    "validar": "tako validar --rol <rol> ARCHIVO      revisa el formato del contrato (`-` lee stdin). No cierra ni escribe.",
    "economia": "tako economia [ver|observar|apagar]   piloto: cuenta lecturas repetidas y ciclos. No cambia nada; apagado por defecto",
}


def _ayuda(nombre: str) -> str:
    if nombre == "evidencia":
        from takolib.evidencia import USO as texto

        return texto
    return AYUDA.get(nombre, f"tako {nombre}: referencia en skills/control/references/rutinas.md")


def main(argv: list[str] | None = None) -> int:
    forzar_utf8()
    items = list(sys.argv[1:] if argv is None else argv)
    as_json = False
    if "--json" in items:
        items.remove("--json")
        as_json = True
    if not items or items[0] in ("-h", "--help", "help"):
        sys.stdout.write(USO + "\n")
        return 0
    nombre = items.pop(0)
    propios = items[: items.index("--")] if "--" in items else items  # N9-57: lo que va después de `--` es de la herramienta
    if nombre not in ("hook", "statusline") and ("-h" in propios or "--help" in propios):
        sys.stdout.write(_ayuda(nombre) + "\n")
        return 0

    if nombre == "hook":
        from takolib.hooks import correr

        return correr(items[0] if items else "")

    if nombre == "statusline":
        from takolib.statusline import correr

        return correr()

    from takolib import alta
    from takolib.comandos import COMANDOS, SIN_DELIVERY
    from takolib.store import nomenclatura

    try:
        if nombre not in COMANDOS:
            raise TakoError(f"comando desconocido ({nombre}): `tako --help` lista los comandos.")
        ctx = armar(as_json, debe_existir=nombre not in SIN_DELIVERY)
        lee = alta.solo_lee(nombre, items)
        if alta.requiere_ready(nombre, items) and not lee:
            alta.exigir(ctx)
        if nombre in estado.COMANDOS_LECTURA:
            salida = COMANDOS[nombre](ctx, Args(items, nomenclatura(ctx)[0]))
        else:  # todo lo demás muta: un lock de escritura cubre el leer-modificar-escribir completo
            with estado.transaccion(ctx, nombre):
                salida = COMANDOS[nombre](ctx, Args(items, nomenclatura(ctx)[0]))
        if isinstance(salida, tuple):
            emitir(ctx, salida[0], salida[1])
        else:
            emitir(ctx, salida)
        from takolib.jira import enviar

        if not lee and alta.puede_enviar(ctx):  # con el alta rota, la cola espera; leer no envía (N9-53)
            enviar(ctx)  # nunca desde hook ni statusline: esos retornan antes
        return 0
    except TakoError as error:
        sys.stderr.write(f"tako: {error.message}\n")
        return error.code
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main())
