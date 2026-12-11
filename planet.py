"""Cuerpos celestes: geometría de superficie, gravedad, masa y rotación.

Coordenadas:
  * ángulo de mundo  = atan2(y - cy, x - cx)
  * ángulo local     = ángulo de mundo - spin_angle (gira con el cuerpo)
La superficie es un perfil polar h(ángulo_local).

Cada cuerpo tiene dos "gravedades":
  * gravity / influence: el campo de juego (plataformas) que siente el
    jugador, igual que en la versión original;
  * mass / soi: la gravitación newtoniana que mueve lunas y rocas
    (ver orbital.py).

Tipos (kind): "planet" (mundo grande explorable), "moon", "asteroid", "gas"
y "star" (estrella: emite luz y calor, sin superficie transitable).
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
    biome: str = ""                # bioma (cuerpos pequeños y gigante gaseoso)
    center: tuple = (0.0, 0.0)     # posición (cuerpos sin padre)
    radius: float = 50.0
    gravity: float = 700.0         # gravedad de juego en superficie (jugador)
    influence: float = 150.0       # alcance del campo de juego sobre la cima más alta
    spin: float = 0.0              # rad/s (rotación real: arrastra al jugador)
    seed: int = 1
    reserved_angles: list = field(default_factory=list)
    kind: str = "moon"             # planet | moon | asteroid | gas
    recipe: str | None = None      # receta de worldgen (planetas principales)
    mass: float | None = None      # masa gravitatoria; None -> orbital_g·R²/G
    orbital_g: float = 120.0       # gravedad newtoniana en superficie si mass es None
    parent: str | None = None      # cuerpo alrededor del que orbita
    orbit_radius: float = 0.0      # periapsis
    eccentricity: float = 0.0
    orbit_phase: float = 0.0       # ángulo inicial (rad) respecto al padre
    orbit_dir: int = 1             # 1 horario en pantalla, -1 antihorario
    fixed: bool | None = None      # None -> fijo si no tiene padre
    soi_inner: float | None = None
    soi_outer: float | None = None
    atm_height: float = 0.0        # grosor de la atmósfera con rozamiento
    atm_density: float = 0.0       # coeficiente de rozamiento en la superficie (1/s)
    # Estrellas
    temperature: float = 5800.0    # K: color del plasma y de la luz
    luminosity: float = 1.0        # relativa al Sol: alcance del calor y brillo
    heat_radius: float | None = None   # distancia al centro donde empieza el daño por calor


class Planet:
    def __init__(self, spec: PlanetSpec, index: int):
        self.index = index
        self.spec = spec
        self.name = spec.name
        self.kind = spec.kind
        self.radius = float(spec.radius)
        self.gravity = float(spec.gravity)
        self.spin_speed = float(spec.spin)
        self.spin_angle = 0.0
        self.seed = spec.seed
        self.center = Vector2(spec.center)
        self.velocity = Vector2()
        self.large = None

        rng = np.random.default_rng(spec.seed)
        if spec.recipe:
            from worldgen import generate_large_world
            self.large = generate_large_world(spec.recipe, self.radius, spec.seed)
            self.biome = self.large.biome
            self.heights = self.large.heights
            self.decorations = self.large.decorations
        elif spec.kind in ("gas", "star"):
            self.biome = BIOMES[spec.biome or spec.kind]
            self.heights = np.full(1024, self.radius)
            self.decorations = []
        else:
            self.biome = BIOMES[spec.biome]
            b = self.biome
            self.heights = procgen.generate_terrain(
                rng, self.radius, b.roughness, b.mountains, b.mountain_height,
                b.mountain_width, b.mesa)
            self.decorations = procgen.generate_decorations(
                rng, self.heights, procgen.terrain_slopes(self.heights), b.decor,
                spec.reserved_angles, self.radius)
            self.decorations.sort(key=lambda d: d.angle)
        self.decor_angles = [d.angle for d in self.decorations]

        self.slopes = procgen.terrain_slopes(self.heights)
        # Copias como listas de Python: el acceso escalar es mucho más rápido.
        self._h = self.heights.tolist()
        self._dh = self.slopes.tolist()
        self._n = len(self._h)
        if self.large is not None:
            self._sea = self.large.sea_level.tolist()
            self._fric = self.large.friction.tolist()
            self._region = self.large.region_id.tolist()
        self.max_radius = float(self.heights.max())
        self.min_radius = float(self.heights.min())
        self.mean_radius = float(self.heights.mean())
        self.collision_radius = self.mean_radius
        self.influence_radius = self.max_radius + spec.influence
        self.core_radius = self.max_radius + S.GRAVITY_CORE_BAND

        # --- Gravitación newtoniana -------------------------------------
        self.mass = float(spec.mass) if spec.mass is not None else spec.orbital_g * self.radius ** 2 / S.ORBITAL_G
        self.mu = S.ORBITAL_G * self.mass
        self.fixed = spec.fixed if spec.fixed is not None else spec.parent is None
        self.soi_inner = spec.soi_inner if spec.soi_inner is not None else self.radius * 3.0 + 60
        self.soi_outer = spec.soi_outer if spec.soi_outer is not None else self.soi_inner * 1.6
        self.atm_height = spec.atm_height
        self.atm_density = spec.atm_density
        self.temperature = spec.temperature
        self.luminosity = spec.luminosity
        if spec.heat_radius is not None:
            self.heat_radius = float(spec.heat_radius)
        else:
            self.heat_radius = self.radius * S.STAR_HEAT_FACTOR * math.sqrt(max(spec.luminosity, 0.0))

    @property
    def solid(self) -> bool:
        """¿Tiene una superficie sobre la que caminar?"""
        return self.kind not in ("gas", "star")

    # ------------------------------------------------------------------
    def update(self, dt: float) -> None:
        self.spin_angle = (self.spin_angle + self.spin_speed * dt) % TAU

    # ------------------------------------------------------------------
    # Geometría
    # ------------------------------------------------------------------
    def local_angle_of(self, pos: Vector2) -> float:
        return math.atan2(pos.y - self.center.y, pos.x - self.center.x) - self.spin_angle

    def _index(self, local_angle: float) -> int:
        return int((local_angle % TAU) / TAU * self._n) % self._n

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
        """Velocidad de rotación de un punto solidario al cuerpo (sin traslación)."""
        if self.spin_speed == 0.0:
            return Vector2()
        rel = pos - self.center
        return Vector2(-rel.y, rel.x) * self.spin_speed

    def surface_velocity(self, pos: Vector2) -> Vector2:
        """Velocidad total de un punto solidario al cuerpo (traslación + giro)."""
        return self.velocity + self.spin_velocity(pos)

    # ------------------------------------------------------------------
    # Superficie de los mundos grandes
    # ------------------------------------------------------------------
    def liquid_at(self, local_angle: float) -> tuple[float, int]:
        """(nivel del líquido, tipo) en ese ángulo; tipo 0 = sin líquido, 1 agua, 2 lava."""
        if self.large is None or not self.large.sea_kind:
            return 0.0, 0
        level = self._sea[self._index(local_angle)]
        if level <= 0.0:
            return 0.0, 0
        return level, self.large.sea_kind

    def friction_at(self, local_angle: float) -> float:
        if self.large is None:
            return 1.0
        return self._fric[self._index(local_angle)]

    def region_name_at(self, local_angle: float) -> str:
        if self.large is None:
            return self.biome.subtitle
        return self.large.region_names[self._region[self._index(local_angle)]]

    def surface_ramp_at(self, local_angle: float) -> list:
        if self.large is None:
            return self.biome.crust
        from worldgen import MATERIALS
        i = self._index(local_angle)
        return MATERIALS[self.large.materials[int(self.large.surface_mat[i])]]

    # ------------------------------------------------------------------
    # Gravedad de juego (jugador)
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
