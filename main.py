"""Planetary Sandbox: punto de entrada.

    python main.py                 # menú principal (ventana 1280x720 con la escala por defecto)
    python main.py --scale 3       # ventana 1920x1080
    python main.py --slot 2        # sin menú: carga la ranura 2 (o empieza ahí una partida si está vacía)
    python main.py --frames 300    # sin menú: juega 300 frames en la última partida (o en una nueva) y sale
"""
from __future__ import annotations

import argparse
import os
import sys

# Permite ejecutar desde cualquier directorio.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import settings as S  # noqa: E402


def direct_slot(slot: int | None) -> tuple[int, str | None]:
    """Ranura para jugar sin menú: la pedida, la más reciente o la primera libre (nunca pisa otra)."""
    import saveslots
    saveslots.import_legacy()
    if slot is not None:
        info = saveslots.info(slot)
        if info.loadable:
            return slot, None
        if info.status == "empty":
            return slot, f"PARTIDA {slot}"
        raise SystemExit(f"La ranura {slot} no se puede cargar ({info.status}).")
    last = saveslots.latest()
    if last is not None:
        return last.index, None
    free = saveslots.first_free()
    if free is None:
        raise SystemExit("No hay ranuras libres ni partidas que se puedan cargar.")
    return free, f"PARTIDA {free}"


def main() -> None:
    parser = argparse.ArgumentParser(description=S.TITLE)
    parser.add_argument("--scale", type=int, default=None,
                        help="factor de escalado entero de la ventana (por defecto, el de Ajustes)")
    parser.add_argument("--frames", type=int, default=None,
                        help="sin menú: sale tras N frames por el camino normal (guarda); comprobación de arranque")
    parser.add_argument("--slot", type=int, default=None, help="sin menú: juega en esa ranura de partida")
    args = parser.parse_args()
    scale = None if args.scale is None else max(1, args.scale)

    from game import Game
    if args.frames is not None or args.slot is not None:
        slot, new_name = direct_slot(args.slot)
        Game(scale=scale, slot=slot, new_name=new_name).run(max_frames=args.frames)
        return

    import pygame
    from audio import AudioManager
    from menu import MainMenu
    audio = None
    while True:
        menu = MainMenu(audio=audio)
        if scale is not None and menu.options.scale != scale:
            menu.options.scale = scale
            menu.apply_options(True)
        audio = menu.audio
        choice = menu.run()
        if choice[0] == "quit":
            break
        if choice[0] == "new":
            game = Game(scale=scale, slot=choice[1], new_name=choice[2], audio=audio, menu=True)
        else:
            game = Game(scale=scale, slot=choice[1], audio=audio, menu=True)
        game.save_profile()                  # una partida nueva ocupa su ranura desde el principio
        game.run()
        if not game.exit_to_menu:
            return                           # Game.run ya ha cerrado pygame
        scale = None                         # a partir de aquí manda lo elegido en Ajustes
    if isinstance(audio, AudioManager):
        audio.stop_all()
    pygame.quit()


if __name__ == "__main__":
    main()
