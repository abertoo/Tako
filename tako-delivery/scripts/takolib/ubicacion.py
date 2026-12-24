"""Dónde vive Tako en un proyecto: qué carpeta es una instalación suya y cuál es la raíz al instalar.

Una carpeta `delivery/` no alcanza para decir que el repo usa Tako (puede ser de logística): se reconoce por lo que
Tako deja adentro. Un repo git anidado es otro proyecto y no hereda la instalación de arriba (aislamiento por repo).
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from takolib.errores import TakoError

# La segunda se usa cuando el repo ya tiene un delivery/ que no es de Tako.
NOMBRES = ("delivery", "delivery-tako")
_CLAVES_CONFIG = ("autonomia", "jira", "guardian_triggers", "topes")


def hogar() -> Path:
    return Path.home().resolve()


def es_tako(home: Path) -> bool:
    """True si la carpeta la creó Tako (0.3.2, 0.4, o un alta cortada apenas empezó)."""
    if not home.is_dir():
        return False
    if (home / ".tako").is_dir():
        return True
    try:
        cfg = json.loads((home / "config.json").read_text(encoding="utf-8"))
        if isinstance(cfg, dict) and any(k in cfg for k in _CLAVES_CONFIG):
            return True
    except (OSError, ValueError):
        pass
    try:
        tab = json.loads((home / "tablero.json").read_text(encoding="utf-8"))
        if isinstance(tab, dict) and "abiertos" in tab:
            return True
    except (OSError, ValueError):
        pass
    exps = home / "expedientes"
    return exps.is_dir() and any(exps.glob("*-[0-9]*.json"))


def _en(carpeta: Path) -> Path | None:
    return next((carpeta / n for n in NOMBRES if es_tako(carpeta / n)), None)


def _subir(desde: Path, cruzar_git: bool = False) -> Path | None:
    """Primera instalación hacia arriba. Se detiene en la raíz del repo git y antes de llegar al HOME."""
    casa = hogar()
    actual = desde
    while True:
        if actual != casa or actual == desde:
            hallado = _en(actual)
            if hallado:
                return hallado
        if not cruzar_git and (actual / ".git").exists():
            return None
        if actual.parent in (actual, casa):
            return None
        actual = actual.parent


def buscar(desde: Path | str | None = None) -> Path | None:
    """Instalación que gobierna `desde`, o None. TAKO_HOME manda si está definida."""
    env = os.environ.get("TAKO_HOME")
    if env:
        home = Path(env).expanduser()
        return home if home.is_dir() else None
    return _subir(Path(desde or Path.cwd()).resolve())


def instalacion_superior(desde: Path) -> Path | None:
    """La instalación de un repo de más arriba, que `buscar` no usa. Sirve para avisarlo."""
    return None if buscar(desde) else _subir(Path(desde).resolve(), cruzar_git=True)


def _git(desde: Path, *args: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["git", "-C", str(desde), *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", stdin=subprocess.DEVNULL, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None


def raiz_git(desde: Path) -> Path | None:
    """Carpeta con .git (directorio, o archivo en worktrees y submódulos) más cercana hacia arriba."""
    actual = desde.resolve()
    while True:
        if (actual / ".git").exists():
            return actual
        if actual.parent == actual:
            return None
        actual = actual.parent


@dataclass
class Lugar:
    raiz: Path
    home: Path
    motivo: str
    avisos: list[str] = field(default_factory=list)


def para_instalar(desde: Path | str | None = None, explicita: str | None = None) -> Lugar:
    """Raíz y carpeta de Tako para este alta. No escribe nada."""
    aqui = Path(desde or Path.cwd()).resolve()
    env = os.environ.get("TAKO_HOME")
    if env and not explicita:
        home = Path(env).expanduser().resolve()
        return Lugar(home.parent, home, "TAKO_HOME")
    avisos: list[str] = []
    if explicita:
        raiz = (aqui / explicita).resolve()
        if not raiz.is_dir():
            raise TakoError(f"--raiz {explicita}: esa carpeta no existe.")
        motivo = "elegida con --raiz"
    else:
        existente = buscar(aqui)
        if existente:
            raiz, top = existente.parent, raiz_git(existente.parent)
            if top and top != raiz and top != hogar():
                avisos.append(f"la instalación está en una subcarpeta del repo ({raiz}); la raíz es {top}. Se retoma "
                              "donde está: para moverla hace falta tu decisión.")
            return Lugar(raiz, existente, "instalación existente", avisos)
        raiz, motivo = aqui, "carpeta actual (sin repo git)"
        top = raiz_git(aqui)
        if top:
            casa = hogar()
            ignorada = top != aqui and (r := _git(top, "check-ignore", "-q", str(aqui))) is not None and r.returncode == 0
            if top == casa or top in casa.parents:
                avisos.append(f"el repo git de {top} es el del hogar del usuario: no se toma como raíz del proyecto.")
            elif ignorada:
                avisos.append(f"{top} ignora esta carpeta: se trata como un proyecto aparte.")
            else:
                raiz, motivo = top, "raíz del repo git"
    if raiz == hogar() or raiz.parent == raiz:
        raise TakoError(f"{raiz} no es un proyecto (es el hogar o la raíz del disco): parate en la carpeta del repo "
                        "o pasá --raiz RUTA.")
    home = _en(raiz)
    if home is None:
        propia = raiz / NOMBRES[0]
        if not propia.exists() or (propia.is_dir() and not any(propia.iterdir())):
            home = propia
        else:
            home = raiz / NOMBRES[1]
            avisos.append(f"{propia.name}/ ya existe y no es de Tako: no se toca; Tako usa {home.name}/.")
    superior = instalacion_superior(raiz)
    if superior:
        avisos.append(f"hay otra instalación de Tako más arriba ({superior}): este repo es independiente y no hereda nada.")
    return Lugar(raiz, home, motivo, avisos)
