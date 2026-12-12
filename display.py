"""Ventana del juego: modo ventana o pantalla completa, y resolución (escala entera del lienzo).

El juego se dibuja siempre en un lienzo de S.CANVAS_W×S.CANVAS_H (640×360) y se amplía
a la ventana con un factor entero (1–4 → 640×360, 1280×720, 1920×1080, 2560×1440), así
los píxeles y la interfaz conservan sus proporciones. En pantalla completa se usa
``pygame.SCALED``: SDL ajusta ese tamaño lógico al monitor manteniendo la proporción
(con bandas si hace falta) y traduce las coordenadas del ratón al tamaño lógico, por
eso el resto del juego solo tiene que dividir por la escala.
"""
from __future__ import annotations

import pygame

import settings as S

RESOLUTIONS = {k: (S.CANVAS_W * k, S.CANVAS_H * k) for k in range(1, 5)}


def resolution_text(scale: int) -> str:
    w, h = RESOLUTIONS.get(scale, (S.CANVAS_W * scale, S.CANVAS_H * scale))
    return f"{w}X{h}"


def make_window(options) -> tuple[pygame.Surface, str]:
    """Crea (o recrea) la ventana según options.scale y options.fullscreen. Devuelve (ventana, aviso)."""
    size = (S.CANVAS_W * options.scale, S.CANVAS_H * options.scale)
    try:
        flags = (pygame.FULLSCREEN | pygame.SCALED) if options.fullscreen else 0
        return pygame.display.set_mode(size, flags), ""
    except pygame.error:
        options.fullscreen = False
        return pygame.display.set_mode(size), "PANTALLA COMPLETA NO DISPONIBLE"


def present(canvas: pygame.Surface, window: pygame.Surface) -> None:
    """Amplía el lienzo a la ventana y lo muestra."""
    if window.get_size() == canvas.get_size():
        window.blit(canvas, (0, 0))
    else:
        pygame.transform.scale(canvas, window.get_size(), window)
    pygame.display.flip()
