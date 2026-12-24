"""Genera hooks/codex.json desde hooks/hooks.json: la lista de hooks vive en un solo lugar. `python scripts/generar_codex.py`"""

import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def generar() -> dict:
    base = json.loads((RAIZ / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    salida: dict = {"description": base["description"], "hooks": {}}
    for evento, grupos in base["hooks"].items():
        for grupo in grupos:
            handlers = []
            for h in grupo["hooks"]:
                nombre = re.search(r"hook ([a-z-]+)$", h["command"]).group(1)
                handlers.append({
                    "type": "command", "command": f'bash "${{PLUGIN_ROOT}}/bin/tako" hook {nombre}',
                    # En Windows Codex no usa Git Bash: el lanzador de bash no corre ahí.
                    "commandWindows": f'python "${{PLUGIN_ROOT}}/scripts/tako.py" hook {nombre}',
                    "timeout": min(h["timeout"], 3) if evento == "SessionEnd" else max(h["timeout"], 10),
                })
            salida["hooks"].setdefault(evento, []).append(({"matcher": grupo["matcher"]} if "matcher" in grupo else {}) | {"hooks": handlers})
    return salida


if __name__ == "__main__":
    (RAIZ / "hooks" / "codex.json").write_text(json.dumps(generar(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
