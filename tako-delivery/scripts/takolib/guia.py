"""`tako guia`: una sección de las guías de Control. Leer `etapas.md` y `rutinas.md` enteros para usar un paso costaba unos 25 mil
tokens, que después viajan en cada mensaje de la sesión."""

from __future__ import annotations

import re

from takolib.ctx import Args, Ctx
from takolib.errores import TakoError

_TITULO = re.compile(r"^(#{2,3}) (E\d(?:\.\d+[a-z]?)?|R-[A-Z-]+)\b")


def _secciones(texto: str) -> dict[str, str]:
    """{clave: sección completa}. Una etapa (##) incluye sus pasos (###)."""
    lineas = texto.splitlines()
    marcas = [(i, m.group(1), m.group(2).rstrip("-")) for i, l in enumerate(lineas) if (m := _TITULO.match(l))]
    cortes = [i for i, l in enumerate(lineas) if l.startswith("## ")]
    salida = {}
    for i, nivel, clave in marcas:
        fin = [c for c in cortes if c > i]
        if nivel == "###":
            fin += [j for j, l in enumerate(lineas) if j > i and l.startswith("### ")]
        salida[clave.upper()] = "\n".join(lineas[i:min(fin, default=len(lineas))]).strip().removesuffix("---").strip()
    return salida


def cmd_guia(ctx: Ctx, args: Args):
    pedidas = []
    while args.items and not args.items[0].startswith("-"):
        pedidas.append(args.items.pop(0))
    args.finish()
    base = ctx.plugin / "skills" / "control" / "references"
    todas: dict[str, str] = {}
    for archivo in ("etapas.md", "rutinas.md"):
        todas.update(_secciones((base / archivo).read_text(encoding="utf-8")))
    if not pedidas:
        return "corto · " + " · ".join(k for k in todas if re.fullmatch(r"E\d|R-.*", k)) + "\nUn paso: `tako guia E4.4`. Varias: `tako guia E6.4 R-GATE`."
    partes = []
    for p in pedidas:
        if p.casefold() == "corto":
            partes.append((base / "corto.md").read_text(encoding="utf-8").strip())
        elif p.upper() in todas:
            partes.append(todas[p.upper()])
        else:
            raise TakoError(f"no hay una sección {p}: `tako guia` las lista.")
    return "\n\n".join(partes)
