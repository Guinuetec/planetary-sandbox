"""Planetary Sandbox: punto de entrada.

    python main.py            # ventana 1280x720 (escala 2)
    python main.py --scale 3  # ventana 1920x1080
"""
from __future__ import annotations

import argparse
import os
import sys

# Permite ejecutar desde cualquier directorio.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import settings as S  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=S.TITLE)
    parser.add_argument("--scale", type=int, default=None,
                        help="factor de escalado entero de la ventana (por defecto, el de Ajustes)")
    args = parser.parse_args()

    from game import Game
    Game(scale=None if args.scale is None else max(1, args.scale)).run()


if __name__ == "__main__":
    main()
