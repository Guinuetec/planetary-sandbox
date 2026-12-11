"""Mundo: disposición del sistema planetario, objetos y efectos."""
from __future__ import annotations

import math
import random

from pygame.math import Vector2

from entities import Geyser, Shard
from particles import ParticleSystem
from physics import GravityField
from planet import Planet, PlanetSpec

# Sistema planetario. Las distancias están pensadas para que un salto normal
# alcance el campo del vecino y los géiseres lleguen a los planetas lejanos.
PLANET_SPECS = [
    PlanetSpec("NIDO", "garden", (0, 0), 90, gravity=700, influence=150, seed=11),
    PlanetSpec("ÁMBAR", "desert", (300, -112), 58, gravity=680, influence=150, seed=23),
    PlanetSpec("CENIZA", "moon", (345, -335), 36, gravity=720, influence=165, spin=0.22, seed=37),
    PlanetSpec("GLACIAR", "ice", (-322, -135), 72, gravity=690, influence=150, spin=0.05, seed=41),
    PlanetSpec("LUMEN", "fungal", (-172, -400), 54, gravity=700, influence=160, seed=53),
    PlanetSpec("BRASA", "volcanic", (-46, 392), 105, gravity=760, influence=165, seed=67),
    PlanetSpec("PERLA", "pearl", (300, 290), 26, gravity=700, influence=165, seed=79),
]

# (planeta origen, planeta destino al que apunta, potencia)
GEYSERS = [
    ("BRASA", "PERLA", 560.0),
    ("NIDO", "LUMEN", 470.0),
    ("ÁMBAR", "CENIZA", 400.0),
]

SHARDS_PER_PLANET = {
    "NIDO": 4, "ÁMBAR": 3, "CENIZA": 2, "GLACIAR": 3, "LUMEN": 3, "BRASA": 3, "PERLA": 2,
}


class World:
    def __init__(self, seed: int = 2024):
        random.seed(seed)
        specs = {s.name: s for s in PLANET_SPECS}
        geyser_angles = []
        for src, dst, power in GEYSERS:
            a = specs[src].center
            b = specs[dst].center
            ang = math.atan2(b[1] - a[1], b[0] - a[0])
            specs[src].reserved_angles.append(ang)
            geyser_angles.append((src, ang, power))

        self.planets = [Planet(s, i) for i, s in enumerate(PLANET_SPECS)]
        self.by_name = {p.name: p for p in self.planets}
        self.field = GravityField(self.planets)
        self.particles = ParticleSystem()
        self.geysers = [Geyser(self.by_name[n], ang, pw) for n, ang, pw in geyser_angles]

        self.shards: list[Shard] = []
        rng = random.Random(seed + 5)
        for p in self.planets:
            count = SHARDS_PER_PLANET.get(p.name, 2)
            base = rng.uniform(0, math.tau)
            for i in range(count):
                ang = base + math.tau * i / count + rng.uniform(-0.3, 0.3)
                alt = rng.uniform(16, 52)
                self.shards.append(Shard(p, ang, alt))

        self.spawn_planet = self.planets[0]
        self.spawn_angle = -math.pi / 2
        self.time = 0.0

    def update(self, dt: float) -> None:
        self.time += dt
        for p in self.planets:
            p.update(dt)
        for g in self.geysers:
            g.update(dt, self.particles, g.planet.biome.atmosphere)
        self.particles.update(dt)

    def nearest_planet(self, pos: Vector2):
        return min(self.planets, key=lambda p: p.surface_distance(pos))

    @property
    def shards_total(self) -> int:
        return len(self.shards)

    @property
    def shards_collected(self) -> int:
        return sum(1 for s in self.shards if s.collected)
