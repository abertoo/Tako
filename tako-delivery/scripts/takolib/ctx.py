"""Contexto explícito de una corrida. Nada queda en variables de módulo mutables."""

from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from takolib.errores import TakoError


@dataclass
class Ctx:
    home: Path
    project: Path
    plugin: Path
    as_json: bool
    busy_ms: int = 30000  # espera máxima por el lock de estado: 30 s el CLI, 2 s los hooks
    tx: object | None = field(default=None, repr=False, compare=False)  # estado.Tx abierta, si hay

    @property
    def prefijo(self) -> str:
        return self.home.name


def plugin_root() -> Path:
    # takolib/ctx.py → scripts → raíz del plugin
    return Path(__file__).resolve().parents[2]


def buscar_home() -> Path:
    """TAKO_HOME, si no la instalación que gobierna el cwd, si no donde la pondría `tako init`."""
    from takolib import ubicacion

    env = os.environ.get("TAKO_HOME")
    if env:
        return Path(env).expanduser()
    home = ubicacion.buscar()
    if home:
        return home
    try:
        return ubicacion.para_instalar().home
    except TakoError:
        return Path.cwd() / "delivery"


def armar(as_json: bool, debe_existir: bool) -> Ctx:
    home = buscar_home()
    ctx = Ctx(
        home=home,
        project=home.parent,
        plugin=plugin_root(),
        as_json=as_json,
    )
    if debe_existir and not home.is_dir():
        raise TakoError("este repo no tiene el alta de Tako: corré `tako init`.")
    return ctx


def emitir(ctx: Ctx, texto: str, obj: object | None = None) -> None:
    if ctx.as_json:
        payload = obj if obj is not None else {"texto": texto}
        sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
        return
    if not texto.endswith("\n"):
        texto += "\n"
    sys.stdout.write(texto)


# Flags que no llevan valor (`pop_flag`). Un ID suelto después de uno de estos es el expediente; después de cualquier
# otro flag es su valor (N9-61). test_corrida29_rc27 exige que la lista siga a los `pop_flag` del código.
FLAGS_SIN_VALOR = frozenset({
    "--abiertos", "--acepto-riesgo", "--aplicar", "--auto", "--cambia-ac", "--cambiar-modelo", "--cola", "--completa",
    "--de-nuevo", "--declinar", "--del-oficio", "--dependencias", "--dry-run", "--exportar-delta", "--forzar", "--limpiar",
    "--lock", "--migrar", "--nuevo", "--paralelo", "--probado", "--proyecto", "--quorum", "--reabrir", "--reintentar",
    "--requiere-aprobacion", "--revertir", "--revocar", "--rollback", "--saltear", "--seco", "--sin-objetivo-nativo",
    "--sin-preguntar", "--techo", "--trigger", "--ui-datos", "--upstream", "--verificar",
})


class Args:
    """Resto del argv después del subcomando. Falla si sobra algo."""

    def __init__(self, items: list[str], prefijo: str = "TK-DEL") -> None:
        self.items = list(items)
        # N1-05: el prefijo de los expedientes lo fija la nomenclatura del proyecto de Jira. TK-DEL sigue valiendo para
        # los que nacieron antes de configurarla.
        self._id = re.compile(rf"(?:{re.escape(prefijo)}|TK-DEL)-\d+")

    def pop_flag(self, name: str) -> bool:
        if name in self.items:
            self.items.remove(name)
            return True
        return False

    def pop_val(self, name: str, required: bool = False) -> str | None:
        if name not in self.items:
            if required:
                raise TakoError(f"falta {name}.")
            return None
        indice = self.items.index(name)
        if indice + 1 >= len(self.items) or self.items[indice + 1].startswith("--"):
            raise TakoError(f"falta el valor de {name}.")
        valor = self.items[indice + 1]
        del self.items[indice : indice + 2]
        return valor

    def pop_all(self, name: str) -> list[str]:
        valores: list[str] = []
        while name in self.items:
            valor = self.pop_val(name, required=True)
            if valor is not None:
                valores.append(valor)
        return valores

    def pop_id(self) -> str | None:
        if self.items and self._id.fullmatch(self.items[0]):
            return self.items.pop(0)
        if "--id" in self.items:  # L11: `--id TK-DEL-0001` como alias
            i = self.items.index("--id")
            if i + 1 < len(self.items) and self._id.fullmatch(self.items[i + 1]):
                valor = self.items[i + 1]
                del self.items[i : i + 2]
                return valor
        # T11 (corrida 4): `tako hecha --probado TK-DEL-0001` (el ID después de un flag) también vale. Solo si
        # aparece una vez y el texto entero es un ID: nunca se adivina entre dos.
        hallados = [i for i, x in enumerate(self.items) if self._id.fullmatch(x)]
        if len(hallados) == 1:
            i = hallados[0]
            # N9-61 (corrida 29): en `tako bitacora --siguiente "CAO-0002"` el ID es el valor del flag, no el expediente.
            if i and self.items[i - 1].startswith("--") and self.items[i - 1] not in FLAGS_SIN_VALOR:
                return None
            return self.items.pop(i)
        return None

    def finish(self) -> None:
        if self.items:
            raise TakoError(
                "sobra en el comando: "
                + " ".join(self.items)
                + ". Revisá flags y el orden."
            )
