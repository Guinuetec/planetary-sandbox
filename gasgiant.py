"""Interior de los gigantes gaseosos: capas, presión, temperatura, viento,
tormentas con rayos, bolsas de HELIO-3 y la estación flotante.

Un gigante gaseoso no tiene superficie. Su "cima de nubes" es el radio
nominal R; la profundidad se mide hacia dentro (depth = R - distancia al
centro, negativa por encima de las nubes). Al descender:

  * la presión crece de forma exponencial y la temperatura de forma lineal
    (pressure_at, temperature_at): son lo que daña a la nave por debajo de su
    profundidad nominal (ShipDesign.depth_rating) y al robot a pie por debajo
    de la de su traje (settings.SUIT_DEPTH_RATING);
  * cada capa tiene su color, su viento lateral (bandas que alternan de
    sentido, como en los gigantes reales) y su turbulencia;
  * en la capa de tormentas hay células que derivan con el viento y lanzan
    rayos; un rayo cercano daña y sacude;
  * en las capas profundas flotan bolsas de HELIO-3 (más ricas cuanto más
    hondas) que se recogen atravesándolas y se regeneran;
  * por debajo de GAS_CRUSH_DEPTH (hidrógeno metálico) nada sobrevive.

Todo se expresa en coordenadas del planeta (ángulo local, profundidad), así
que el interior gira con el planeta si este rota.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from pygame.math import Vector2

import settings as S


@dataclass(frozen=True)
class Layer:
    key: str
    name: str
    top: float               # profundidad superior (u)
    bottom: float            # profundidad inferior (u)
    color: tuple             # tinte de la niebla
    wind: float              # viento lateral (u/s, el signo alterna por capa)
    turbulence: float        # 0..1: sacudidas aleatorias
    storms: bool = False


LAYERS = (
    Layer("upper", "ALTA ATMÓSFERA", -260.0, 0.0, (200, 176, 150), 18.0, 0.05),
    Layer("ammonia", "NUBES DE AMONÍACO", 0.0, 120.0, (226, 196, 156), -42.0, 0.2),
    Layer("storm", "CINTURÓN DE TORMENTAS", 120.0, 260.0, (128, 96, 92), 86.0, 0.65, storms=True),
    Layer("water", "NIEBLA DE AGUA", 260.0, 420.0, (84, 82, 120), -34.0, 0.3),
    Layer("hydrogen", "ABISMO DE HIDRÓGENO", 420.0, 560.0, (52, 40, 78), 20.0, 0.18),
    Layer("metallic", "HIDRÓGENO METÁLICO", 560.0, 1e9, (34, 22, 46), 0.0, 0.0),
)


def layer_at(depth: float) -> Layer:
    for ly in LAYERS:
        if depth < ly.bottom:
            return ly
    return LAYERS[-1]


def layer_index(depth: float) -> int:
    return LAYERS.index(layer_at(depth))


def pressure_at(depth: float) -> float:
    """Presión en bar: 1 bar en la cima de nubes, ×e cada GAS_PRESSURE_SCALE unidades."""
    return math.exp(depth / S.GAS_PRESSURE_SCALE) if depth > -400 else 0.0


def temperature_at(depth: float) -> float:
    """Temperatura en kelvin: fría en la cima, abrasadora en las profundidades."""
    return S.GAS_TOP_TEMPERATURE + max(0.0, depth) * S.GAS_TEMPERATURE_GRADIENT


def damage_rate(depth: float, rating: float) -> float:
    """Daño por segundo a un casco/traje con profundidad nominal 'rating'.

    Cero hasta la profundidad nominal; crece con el exceso (presión y calor)
    y es letal en el hidrógeno metálico."""
    if depth >= S.GAS_CRUSH_DEPTH:
        return 1e6
    excess = depth - rating
    if excess <= 0.0:
        return 0.0
    return S.GAS_PRESSURE_DPS * ((excess / 60.0) ** 1.5 + excess / 120.0)


@dataclass
class Storm:
    angle: float
    depth: float
    half_arc: float          # semiancho en unidades de arco
    life: float
    strike_timer: float
    seed: int


@dataclass
class Pocket:
    angle: float
    depth: float
    amount: int
    phase: float
    respawn: float = 0.0     # >0: agotada, se regenera al llegar a 0

    @property
    def available(self) -> bool:
        return self.respawn <= 0.0


class SkyStation:
    """Estación flotante suspendida en las nubes (se atraca con la nave)."""
    floating = True

    def __init__(self, planet, angle: float, depth: float, name: str, demand: dict | None = None):
        self.planet = planet
        self.angle = angle
        self.depth = depth
        self.name = name
        self.demand = dict(demand or {})
        self.bob_phase = (angle * 7.3) % math.tau

    def pos(self, t: float = 0.0) -> Vector2:
        bob = math.sin(t * 0.7 + self.bob_phase) * 3.0
        return self.planet.center + self.planet.radial(self.angle) * (self.planet.radius - self.depth + bob)

    def dock_pos(self, t: float = 0.0) -> Vector2:
        """Punto de atraque: bajo la plataforma."""
        return self.pos(t) - self.planet.radial(self.angle) * 26.0

    def near(self, pos: Vector2, reach: float, t: float = 0.0) -> bool:
        return (pos - self.dock_pos(t)).length() < reach


class GasInterior:
    def __init__(self, planet, seed: int, pockets: int | None = None, storms: int | None = None):
        self.planet = planet
        self.rng = random.Random(seed)
        self.time = 0.0
        self.storms: list[Storm] = []
        self.pockets: list[Pocket] = []
        self.strikes: list = []          # rayos visibles: [pos_ini, pos_fin, vida]
        self.events: list = []           # ("strike", Vector2)
        n_storm = S.GAS_STORMS if storms is None else storms
        n_pocket = S.GAS_POCKETS if pockets is None else pockets
        for _ in range(n_storm):
            self.storms.append(self._new_storm())
        for i in range(n_pocket):
            # Más bolsas cuanto más hondo (pero ninguna en el hidrógeno metálico).
            depth = 60.0 + (S.GAS_CRUSH_DEPTH - 90.0) * math.sqrt(self.rng.random())
            amount = 1 + int(depth // 150)
            self.pockets.append(Pocket(self.rng.uniform(0, math.tau), depth, amount, self.rng.uniform(0, math.tau)))

    # ------------------------------------------------------------------
    @property
    def radius(self) -> float:
        return self.planet.radius

    def depth_of(self, pos: Vector2) -> float:
        return self.radius - (pos - self.planet.center).length()

    def angle_of(self, pos: Vector2) -> float:
        return self.planet.local_angle_of(pos)

    def point(self, angle: float, depth: float) -> Vector2:
        return self.planet.center + self.planet.radial(angle) * (self.radius - depth)

    def contains(self, pos: Vector2, margin: float = 0.0) -> bool:
        return self.depth_of(pos) > -margin

    def wind_at(self, angle: float, depth: float) -> float:
        """Viento lateral (u/s a lo largo de la tangente local)."""
        ly = layer_at(depth)
        gust = math.sin(self.time * 0.31 + angle * 5.0 + depth * 0.02) * 0.35
        return ly.wind * (1.0 + gust)

    def turbulence_at(self, angle: float, depth: float) -> float:
        k = layer_at(depth).turbulence
        st = self.storm_at(angle, depth)
        return min(1.0, k + (0.5 if st is not None else 0.0))

    def storm_at(self, angle: float, depth: float):
        R = self.radius
        for s in self.storms:
            arc = abs((angle - s.angle + math.pi) % math.tau - math.pi) * max(R - depth, 1.0)
            if arc < s.half_arc and abs(depth - s.depth) < 70.0:
                return s
        return None

    # ------------------------------------------------------------------
    def _new_storm(self) -> Storm:
        ly = next(l for l in LAYERS if l.storms)
        return Storm(self.rng.uniform(0, math.tau), self.rng.uniform(ly.top + 30, ly.bottom - 30),
                     self.rng.uniform(70, 150), self.rng.uniform(40, 90), self.rng.uniform(0.5, 3.0),
                     self.rng.randrange(1 << 30))

    def update(self, dt: float) -> None:
        # Los eventos de un paso solo valen para ese paso (el juego los lee justo después).
        self.events = []
        self.time += dt
        R = self.radius
        for i, s in enumerate(self.storms):
            s.life -= dt
            s.angle = (s.angle + self.wind_at(s.angle, s.depth) * 0.6 / max(R - s.depth, 1.0) * dt) % math.tau
            if s.life <= 0.0:
                self.storms[i] = self._new_storm()
                continue
            s.strike_timer -= dt
            if s.strike_timer <= 0.0:
                s.strike_timer = self.rng.uniform(1.2, 3.6)
                off = self.rng.uniform(-s.half_arc, s.half_arc) / max(R - s.depth, 1.0)
                a = s.angle + off
                top = self.point(a, s.depth - 60.0)
                bot = self.point(a + self.rng.uniform(-0.02, 0.02), s.depth + self.rng.uniform(10.0, 60.0))
                self.strikes.append([top, bot, 0.22])
                self.events.append(("strike", bot))
        for st in self.strikes:
            st[2] -= dt
        self.strikes = [st for st in self.strikes if st[2] > 0.0]
        for p in self.pockets:
            if p.respawn > 0.0:
                p.respawn -= dt

    def pop_events(self) -> list:
        ev, self.events = self.events, []
        return ev

    def pocket_pos(self, p: Pocket) -> Vector2:
        bob = math.sin(self.time * 0.9 + p.phase) * 4.0
        return self.point(p.angle, p.depth + bob)

    def collect(self, pos: Vector2, reach: float) -> int:
        """Recoge las bolsas disponibles a menos de 'reach'. Devuelve las unidades de HELIO-3."""
        got = 0
        for p in self.pockets:
            if p.available and (self.pocket_pos(p) - pos).length() < reach:
                got += p.amount
                p.respawn = S.GAS_POCKET_RESPAWN
        return got

    def strike_damage(self, pos: Vector2) -> float:
        """Daño de los rayos recién caídos cerca de 'pos' (consume los eventos)."""
        dmg = 0.0
        for kind, where in self.events:
            if kind == "strike" and (where - pos).length() < S.LIGHTNING_REACH:
                dmg += S.LIGHTNING_DAMAGE
        return dmg
