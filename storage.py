"""Archivos del usuario: ajustes y perfil (créditos, minerales, naves).

Se guardan en JSON en la carpeta de configuración del sistema:
  * Windows: %APPDATA%\\PlanetarySandbox
  * macOS:   ~/Library/Application Support/PlanetarySandbox
  * Linux:   $XDG_CONFIG_HOME/planetary-sandbox (o ~/.config/planetary-sandbox)
La variable de entorno PLANETARY_SANDBOX_HOME tiene prioridad (pruebas,
instalaciones portátiles). La escritura es atómica (archivo temporal +
renombrado) para no corromper nada si el juego se cierra a mitad.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile


def config_dir() -> str:
    env = os.environ.get("PLANETARY_SANDBOX_HOME")
    if env:
        return env
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "PlanetarySandbox")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support", "PlanetarySandbox")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "planetary-sandbox")


def path(name: str) -> str:
    return os.path.join(config_dir(), name)


def load_json(name: str) -> dict:
    try:
        with open(path(name), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_json(name: str, data: dict) -> bool:
    try:
        d = os.path.dirname(path(name))
        os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=os.path.basename(name), suffix=".tmp", dir=d)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path(name))
        return True
    except OSError:
        return False
