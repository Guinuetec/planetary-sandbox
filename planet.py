"""Planetas: geometría de superficie, gravedad propia y rotación.

Coordenadas:
  * ángulo de mundo  = atan2(y - cy, x - cx)
  * ángulo local     = ángulo de mundo - spin_angle (gira con el planeta)
La superficie es un perfil polar h(ángulo_local) con montañas suaves.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from pygame.math import Vector2

import settings as S
from biomes import BIOMES
from physics import TAU, smoothstep
import procgen


@dataclass
class PlanetSpec:
    name: str
    biome: str
    center: tuple
    radius: float
    gravity: float = 700.0
    influence: float = 150.0       # alcance del campo por encima de la cima más alta
    spin: float = 0.0              # rad/s (rotación real: el jugador es arrastrado)
    seed: int = 1
    reserved_angles: list = field(default_factory=list)  # zonas sin decoración (géiseres)


class Planet:
    def __init__(self, spec: PlanetSpec, index: int):
        self.index = index
        self.spec = spec
        self.name = spec.name
        self.biome = BIOMES[spec.biome]
        self.center = Vector2(spec.center)
        self.radius = float(spec.radius)
        self.gravity = float(spec.gravity)
        self.spin_speed = float(spec.spin)
        self.spin_angle = 0.0
        self.seed = spec.seed

        rng = np.random.default_rng(spec.seed)
        b = self.biome
        self.heights = procgen.generate_terrain(
            rng, self.radius, b.roughness, b.mountains, b.mountain_height,
            b.mountain_width, b.mesa)
        self.slopes = procgen.terrain_slopes(self.heights)
        # Copias como listas de Python: el acceso escalar es mucho más rápido.
        self._h = self.heights.tolist()
        self._dh = self.slopes.tolist()
        self._n = len(self._h)
        self.max_radius = float(self.heights.max())
        self.min_radius = float(self.heights.min())
        self.influence_radius = self.max_radius + spec.influence
        self.core_radius = self.max_radius + S.GRAVITY_CORE_BAND

        self.decorations = procgen.generate_decorations(
            rng, self.heights, self.slopes, b.decor, spec.reserved_angles, self.radius)

    # ------------------------------------------------------------------
    def update(self, dt: float) -> None:
        self.spin_angle = (self.spin_angle + self.spin_speed * dt) % TAU

    # ------------------------------------------------------------------
    # Geometría
    # ------------------------------------------------------------------
    def local_angle_of(self, pos: Vector2) -> float:
        return math.atan2(pos.y - self.center.y, pos.x - self.center.x) - self.spin_angle

    def _sample(self, arr: list, local_angle: float) -> float:
        f = (local_angle % TAU) / TAU * self._n
        i = int(f)
        t = f - i
        i %= self._n
        j = (i + 1) % self._n
        return arr[i] + (arr[j] - arr[i]) * t

    def height_at(self, local_angle: float) -> float:
        return self._sample(self._h, local_angle)

    def slope_at(self, local_angle: float) -> float:
        return self._sample(self._dh, local_angle)

    def surface_point(self, local_angle: float, lift: float = 0.0) -> Vector2:
        a = local_angle + self.spin_angle
        r = self.height_at(local_angle) + lift
        return Vector2(self.center.x + math.cos(a) * r, self.center.y + math.sin(a) * r)

    def surface_normal(self, local_angle: float) -> Vector2:
        """Normal exterior real del perfil polar (considera las pendientes)."""
        a = local_angle + self.spin_angle
        h = self.height_at(local_angle)
        dh = self.slope_at(local_angle)
        radial = Vector2(math.cos(a), math.sin(a))
        tangent_dir = Vector2(-radial.y, radial.x)
        n = radial * h - tangent_dir * dh
        return n.normalize()

    def radial(self, local_angle: float) -> Vector2:
        a = local_angle + self.spin_angle
        return Vector2(math.cos(a), math.sin(a))

    def arc_factor(self, local_angle: float) -> float:
        """Longitud de arco por radián en ese punto de la superficie."""
        h = self.height_at(local_angle)
        dh = self.slope_at(local_angle)
        return math.sqrt(h * h + dh * dh)

    def surface_distance(self, pos: Vector2) -> float:
        """Distancia (con signo) entre pos y la superficie, en la vertical local."""
        d = (pos - self.center).length()
        return d - self.height_at(self.local_angle_of(pos))

    def contains(self, pos: Vector2) -> bool:
        d2 = (pos - self.center).length_squared()
        if d2 > self.max_radius * self.max_radius:
            return False
        if d2 < self.min_radius * self.min_radius:
            return True
        return math.sqrt(d2) < self.height_at(self.local_angle_of(pos))

    def spin_velocity(self, pos: Vector2) -> Vector2:
        """Velocidad de un punto solidario a la rotación del planeta."""
        if self.spin_speed == 0.0:
            return Vector2()
        rel = pos - self.center
        return Vector2(-rel.y, rel.x) * self.spin_speed

    # ------------------------------------------------------------------
    # Gravedad
    # ------------------------------------------------------------------
    def gravity_weight(self, pos: Vector2) -> float:
        """Peso 0..1 de la atracción de este planeta en pos."""
        d2 = (pos - self.center).length_squared()
        if d2 >= self.influence_radius * self.influence_radius:
            return 0.0
        d = math.sqrt(d2)
        if d <= self.core_radius:
            return 1.0
        return 1.0 - smoothstep(self.core_radius, self.influence_radius, d)
