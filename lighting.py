"""Iluminación física: la luz sale de las estrellas del sistema.

Antes la luz era una dirección fija (settings.LIGHT_DIR). Ahora cada punto
del mundo recibe la luz de la estrella más brillante (luminosidad / d²):
los planetas tienen día y noche según su posición respecto al Sol y las
lunas cambian de fase al orbitar.

La dirección es 3D: (x, y) apunta hacia la estrella en el plano del mundo y
z es una componente fija hacia el espectador (LIGHT_ELEVATION), que evita
que los planetas queden "de canto" y mantiene la lectura del relieve.
Si no hay estrellas se usa settings.LIGHT_DIR (pruebas y sistemas mínimos).
"""
from __future__ import annotations

import math

import settings as S

_stars: list = []


def _norm3(v):
    n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / n, v[1] / n, v[2] / n)


DEFAULT = _norm3(S.LIGHT_DIR)


def set_stars(stars) -> None:
    """Registra las estrellas del mundo activo (World lo llama al crearse)."""
    _stars[:] = list(stars)


def stars() -> list:
    return _stars


def brightest_star(x: float, y: float):
    best, best_f = None, 0.0
    for s in _stars:
        dx, dy = s.center.x - x, s.center.y - y
        f = s.luminosity / max(dx * dx + dy * dy, 1.0)
        if f > best_f:
            best, best_f = s, f
    return best


def light_dir(x: float, y: float) -> tuple[float, float, float]:
    """Dirección unitaria (x, y, z) desde (x, y) hacia la luz."""
    s = brightest_star(x, y)
    if s is None:
        return DEFAULT
    dx, dy = s.center.x - x, s.center.y - y
    d = math.hypot(dx, dy)
    if d < 1e-6:
        return (0.0, 0.0, 1.0)
    h = math.sqrt(1.0 - S.LIGHT_ELEVATION * S.LIGHT_ELEVATION)
    return (dx / d * h, dy / d * h, S.LIGHT_ELEVATION)


def light_for(body) -> tuple[float, float, float]:
    """Luz que recibe un cuerpo (las estrellas se iluminan a sí mismas: luz frontal)."""
    if getattr(body, "kind", "") == "star":
        return (0.0, 0.0, 1.0)
    return light_dir(body.center.x, body.center.y)


def irradiance(x: float, y: float) -> float:
    """Flujo relativo (1 = a la distancia de referencia de cada estrella)."""
    total = 0.0
    for s in _stars:
        d2 = max((s.center.x - x) ** 2 + (s.center.y - y) ** 2, 1.0)
        total += s.luminosity * (S.STAR_REFERENCE_DISTANCE ** 2) / d2
    return total
