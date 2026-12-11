"""Núcleo físico: utilidades vectoriales y campo de gravedad radial combinado.

Este módulo no sabe nada de dibujo ni de entrada: solo matemáticas.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from pygame.math import Vector2

import settings as S

if TYPE_CHECKING:
    from planet import Planet

TAU = math.tau


# --------------------------------------------------------------------------
# Utilidades escalares / angulares
# --------------------------------------------------------------------------
def wrap_angle(a: float) -> float:
    """Normaliza un ángulo a [-pi, pi)."""
    return (a + math.pi) % TAU - math.pi


def smooth_factor(rate: float, dt: float) -> float:
    """Factor de suavizado exponencial independiente del framerate."""
    return 1.0 - math.exp(-rate * dt)


def approach_angle(current: float, target: float, rate: float, dt: float) -> float:
    return current + wrap_angle(target - current) * smooth_factor(rate, dt)


def approach(value: float, target: float, step: float) -> float:
    """Mueve value hacia target como mucho 'step'."""
    if value < target:
        return min(value + step, target)
    return max(value - step, target)


def smoothstep(e0: float, e1: float, x: float) -> float:
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def unit(angle: float) -> Vector2:
    return Vector2(math.cos(angle), math.sin(angle))


def perp(v: Vector2) -> Vector2:
    """Perpendicular "a la derecha" de v en coordenadas Y-abajo.

    Para la normal exterior de un círculo en el ángulo a, perp(normal)
    apunta en el sentido de a creciente (horario en pantalla).
    """
    return Vector2(-v.y, v.x)


def vec_angle(v: Vector2) -> float:
    return math.atan2(v.y, v.x)


# --------------------------------------------------------------------------
# Campo gravitatorio
# --------------------------------------------------------------------------
@dataclass
class GravitySample:
    vector: Vector2
    dominant: "Planet | None"
    contributors: list = field(default_factory=list)   # [(planet, peso)]
    state: str = "drift"          # "stable" | "transition" | "drift"

    @property
    def magnitude(self) -> float:
        return self.vector.length()


class GravityField:
    """Suma vectorial de la atracción radial de todos los planetas.

    Cada planeta atrae hacia su centro con intensidad completa cerca de su
    superficie y decae suavemente (smoothstep) hasta su radio de influencia.
    Al solaparse dos campos el vector resultante gira de forma continua, lo
    que produce transiciones de gravedad suaves entre planetas.
    """

    def __init__(self, planets: list["Planet"]):
        self.planets = planets

    def sample(self, pos: Vector2) -> GravitySample:
        total = Vector2()
        contributors = []
        best = None
        best_w = 0.0
        for p in self.planets:
            w = p.gravity_weight(pos)
            if w <= 0.0:
                continue
            delta = p.center - pos
            dist = delta.length()
            if dist < 1e-6:
                continue
            total += delta * (p.gravity * w / dist)
            contributors.append((p, w))
            if w * p.gravity > best_w:
                best_w = w * p.gravity
                best = p

        if not contributors:
            # Fuera de toda influencia: atracción tenue hacia la superficie más cercana.
            nearest = min(self.planets, key=lambda p: p.surface_distance(pos))
            delta = nearest.center - pos
            if delta.length_squared() > 1e-6:
                total = delta.normalize() * S.AMBIENT_PULL
            return GravitySample(total, nearest, [], "drift")

        pulls = sorted((w * p.gravity for p, w in contributors), reverse=True)
        state = "transition" if len(pulls) >= 2 and pulls[1] > pulls[0] * S.GRAVITY_TRANSITION else "stable"
        return GravitySample(total, best, contributors, state)
