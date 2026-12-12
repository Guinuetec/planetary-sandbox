"""Mundo: sistema planetario, física orbital, rocas, objetos y efectos."""
from __future__ import annotations

import copy
import math
import random

import numpy as np
from pygame.math import Vector2

import lighting
import settings as S
import system_config as C
from belt import Belt
from gasgiant import GasInterior, SkyStation
from entities import ChargingPost, Geyser, Launcher, Shard
from orbital import OrbitalSystem
from particles import ParticleSystem
from physics import GravityField
from planet import Planet
from rocks import RockSystem
from stations import build_stations


class World:
    def __init__(self, seed: int = 2024, specs=None, progress=None, launchers=None,
                 moon_geysers=None, shards=None, max_rocks: int = S.MAX_ROCKS, chargers=None, stations=None,
                 belt=None, sky_stations=None):
        random.seed(seed)
        full_system = specs is None
        specs = copy.deepcopy(C.BODIES if specs is None else specs)
        launchers = C.LAUNCHERS if launchers is None else launchers
        moon_geysers = C.MOON_GEYSERS if moon_geysers is None else moon_geysers
        shards = C.SHARDS_PER_BODY if shards is None else shards

        # Reservar los ángulos de géiseres y lanzaderas antes de decorar.
        by_spec = {s.name: s for s in specs}
        for name, ang, _ in moon_geysers:
            if name in by_spec:
                by_spec[name].reserved_angles.append(ang)

        # Crear los cuerpos (padres antes que hijos) y colocar las órbitas iniciales.
        self.planets: list[Planet] = []
        self.by_name: dict[str, Planet] = {}
        ordered = [s for s in specs if s.parent is None] + [s for s in specs if s.parent is not None]
        for i, spec in enumerate(ordered):
            if progress:
                progress(spec.name, i, len(ordered))
            p = Planet(spec, i)
            if spec.parent:
                parent = self.by_name[spec.parent]
                rp = spec.orbit_radius
                ang = spec.orbit_phase
                p.center = parent.center + Vector2(math.cos(ang), math.sin(ang)) * rp
                speed = math.sqrt(parent.mu * (1.0 + spec.eccentricity) / rp)
                tangent = Vector2(-math.sin(ang), math.cos(ang)) * spec.orbit_dir
                p.velocity = parent.velocity + tangent * speed
            self.planets.append(p)
            self.by_name[p.name] = p

        self.stars = [p for p in self.planets if p.kind == "star"]
        lighting.set_stars(self.stars)
        self.field = GravityField(self.planets)
        self.orbits = OrbitalSystem(self.planets)
        self.rocks = RockSystem(max_rocks)
        self.particles = ParticleSystem()

        self.geysers: list[Geyser] = []
        for name, ang, power in moon_geysers:
            if name in self.by_name:
                self.geysers.append(Geyser(self.by_name[name], ang, power))
        for p in self.planets:
            if p.large is not None:
                for ang in p.large.geyser_angles:
                    self.geysers.append(Geyser(p, ang, 420.0))
        self.launchers: list[Launcher] = []
        for src, dst, power in launchers:
            if src in self.by_name and dst in self.by_name:
                lc = Launcher(self.by_name[src], self.by_name[dst], power or self.launch_power(src, dst))
                # Desplazada del punto de llegada de los vuelos entrantes (frente al destino).
                lc.angle = self.dry_angle_near(lc.planet, lc.angle + 70.0 / lc.planet.radius)
                self.launchers.append(lc)
                self.geysers.append(lc)

        self.shards: list[Shard] = []
        rng = random.Random(seed + 5)
        for p in self.planets:
            if not p.solid:
                continue
            count = shards.get(p.name, 1)
            base = rng.uniform(0, math.tau)
            for i in range(count):
                ang = base + math.tau * i / count + rng.uniform(-0.3, 0.3)
                alt = rng.uniform(16, 52)
                self.shards.append(Shard(p, ang, alt))

        # Postes de carga: uno junto a la aparición y otros repartidos (config).
        self.chargers: list = []
        chargers = C.CHARGING_POSTS if chargers is None else chargers
        start = self.by_name.get("TERRA") or next((p for p in self.planets if p.solid), self.planets[0])
        self.spawn_planet = start
        self.spawn_angle = self._dry_spawn_angle(start)
        # Estaciones comerciales (allanan su terreno) con su enchufe.
        self.stations = build_stations(self, C.STATIONS if stations is None else stations)
        for st in self.stations:
            self.chargers.append(st.charger)
        # Se aparece junto a la estación de inicio (donde espera la nave), en terreno seco.
        home = next((st for st in self.stations if st.planet is start), None)
        if home is not None:
            from stations import Station
            self.spawn_angle = self.dry_angle_near(start, home.angle - (Station.HALF_WIDTH + 36.0) / start.radius, 0.3)
        for i, p in enumerate(self.planets):
            self.orbits.rmax[i] = p.max_radius
            self.orbits.radius[i] = p.collision_radius
        for name, count in chargers.items():
            if name not in self.by_name:
                continue
            p = self.by_name[name]
            first = self.spawn_angle + 45.0 / p.radius if p is start else 0.4
            for i in range(count):
                ang = self.dry_angle_near(p, first + math.tau * i / count)
                if any(st.planet is p and abs((st.angle - ang + math.pi) % math.tau - math.pi) * p.radius < 160
                       for st in self.stations):
                    continue
                self.chargers.append(ChargingPost(p, ang))
        self._clear_tall_trees(start)
        self.ships: list = []
        # Interior de los gigantes gaseosos y sus estaciones flotantes.
        self.interiors = {p.name: GasInterior(p, p.seed + 31) for p in self.planets if p.kind == "gas"}
        sky_cfg = (C.SKY_STATIONS if full_system else []) if sky_stations is None else sky_stations
        self.sky_stations = [SkyStation(self.by_name[e["body"]], e["angle"], e["depth"], e["name"], e.get("demand"))
                             for e in sky_cfg if e["body"] in self.by_name and self.by_name[e["body"]].kind == "gas"]
        # Cinturón de asteroides (solo en el sistema completo, o si se pide).
        belt_cfg = (C.BELT if full_system else None) if belt is None else belt
        self.belt = None
        if belt_cfg:
            from belt import CLEAR_MARGIN
            rin, rout = belt_cfg["inner"], belt_cfg["outer"]
            clear = [(p.center.x, p.center.y, p.max_radius + CLEAR_MARGIN) for p in self.planets
                     if p.kind == "asteroid" and rin - 400 <= p.center.length() <= rout + 400]
            self.belt = Belt(rin, rout, belt_cfg.get("seed", 4242), clear=clear)
        self.time = 0.0
        self.inventory: dict[str, int] = {}     # (compatibilidad) el inventario real está en Profile
        self.discovered: set[str] = set()
        self.visited: set[str] = set()

    # ------------------------------------------------------------------
    def _dry_spawn_angle(self, planet) -> float:
        """Ángulo de aparición: tierra firme, sin líquido y lo más plana posible."""
        if planet.large is None:
            return -math.pi / 2
        best, best_score = -math.pi / 2, -1e9
        for k in range(720):
            a = k / 720 * math.tau
            level, kind = planet.liquid_at(a)
            if kind:
                continue
            # Lejos de géiseres y lanzaderas: caminar al empezar no debe lanzar al jugador.
            if any(g.planet is planet and abs((g.angle - a + math.pi) % math.tau - math.pi) * planet.radius < 180
                   for g in self.geysers):
                continue
            score = -abs(planet.slope_at(a)) - abs(planet.height_at(a) - planet.radius - 8) * 0.2
            # Preferir el lado diurno (de cara a la estrella).
            lx, ly, _ = lighting.light_for(planet)
            r = planet.radial(a)
            score += 3.0 * (r.x * lx + r.y * ly)
            if score > best_score:
                best, best_score = a, score
        return best

    def _clear_tall_trees(self, start) -> None:
        """Quita los árboles altos encima de los postes de carga y del punto de aparición."""
        spots = {}
        for ch in self.chargers:
            spots.setdefault(ch.planet, []).append(ch.angle)
        spots.setdefault(start, []).append(self.spawn_angle)
        for p, angs in spots.items():
            before = len(p.decorations)
            keep = [d for d in p.decorations if not d.kind.startswith("tree_") or
                    all(abs((d.angle - a + math.pi) % math.tau - math.pi) * p.radius > 24 for a in angs)]
            if len(keep) != before:
                p.decorations[:] = keep
                if p.large is not None and p.large.decorations is not p.decorations:
                    p.large.decorations[:] = keep
                p.decor_angles = [d.angle for d in p.decorations]

    @staticmethod
    def dry_angle_near(planet, angle: float, max_shift: float = 0.6) -> float:
        """Ángulo más cercano sin líquido y con poca pendiente (lanzaderas, reapariciones)."""
        if planet.large is None:
            return angle
        steps = 240
        for k in range(steps + 1):
            for sgn in (1, -1):
                a = angle + sgn * max_shift * k / steps
                if planet.liquid_at(a)[1]:
                    continue
                if abs(planet.slope_at(a)) / planet.height_at(a) < 0.12:
                    return a % math.tau
        return angle

    def launch_power(self, src: str, dst: str) -> float:
        """Potencia de lanzadera calibrada para cruzar la distancia entre planetas."""
        a, b = self.by_name[src], self.by_name[dst]
        gap = (b.center - a.center).length() - a.max_radius - b.max_radius
        return 470.0 + gap * 0.085

    # ------------------------------------------------------------------
    def update(self, dt: float) -> None:
        self.time += dt
        for p in self.planets:
            p.update(dt)
            for res in p.resources:
                if res.collected and res.respawn > 0.0:
                    res.respawn -= dt
                    if res.respawn <= 0.0:
                        res.collected = False
        self.orbits.step(dt, self.rocks)
        self.rocks.post_step(dt, self.planets, self.orbits)
        if self.belt is not None:
            self.belt.update(dt)
            self._belt_rocks()
        for g in self.geysers:
            g.update(dt, self.particles, g.planet.biome.atmosphere)
        self.particles.update(dt)
        for gi in self.interiors.values():
            gi.update(dt)

    def throw_rock(self, origin: Vector2, velocity: Vector2) -> int:
        return self.rocks.spawn((origin.x, origin.y), (velocity.x, velocity.y), self.orbits)

    def activate_lighting(self) -> None:
        """Vuelve a registrar las estrellas de este mundo (si se alternan varios mundos)."""
        lighting.set_stars(self.stars)

    def nearest_planet(self, pos: Vector2):
        return min(self.planets, key=lambda p: p.surface_distance(pos))

    # ------------------------------------------------------------------
    @property
    def shards_total(self) -> int:
        return len(self.shards)

    @property
    def shards_collected(self) -> int:
        return sum(1 for s in self.shards if s.collected)

    @property
    def landmarks(self):
        for p in self.planets:
            if p.large is not None:
                for lm in p.large.landmarks:
                    yield p, lm

    @property
    def landmarks_total(self) -> int:
        return sum(1 for _ in self.landmarks)

    def can_land(self, planet) -> bool:
        """¿Puede una nave ir a este cuerpo? Superficie sólida, estación, o descenso en un gigante gaseoso."""
        return planet.solid or planet.kind == "gas" or self.station_on(planet) is not None

    def add_ship(self, design, planet=None, angle=None):
        """Coloca la nave del jugador (por defecto en la plataforma de la estación de inicio)."""
        from ships import Ship
        if planet is None:
            st = self.station_on(self.spawn_planet) or (self.stations[0] if self.stations else None)
            if st is not None:
                planet, angle = st.planet, st.pad_angle
            else:
                planet = self.spawn_planet
                angle = self.dry_angle_near(planet, self.spawn_angle + 60.0 / planet.radius)
        ship = Ship(design, planet, angle, self)
        self.ships[:] = [ship]
        return ship

    def _belt_rocks(self) -> None:
        """Las rocas lanzadas se rompen contra las rocas del cinturón (las muy rápidas también las rompen)."""
        rk, belt = self.rocks, self.belt
        idx = rk.flying_indices()
        if idx.size == 0:
            return
        P = rk.pos[idx]
        d = np.hypot(P[:, 0], P[:, 1])
        near = idx[(d > belt.inner - 80) & (d < belt.outer + 80)]
        if near.size == 0:
            return
        pos, rad, rv, ok = belt.hazard_state(self.time)
        for k in near.tolist():
            dx = pos[:, 0] - rk.pos[k, 0]
            dy = pos[:, 1] - rk.pos[k, 1]
            gap = np.hypot(dx, dy) - rad - rk.size[k] * 0.5
            gap[~ok] = np.inf
            i = int(np.argmin(gap))
            if gap[i] >= 0.0:
                continue
            speed = float(np.hypot(*(rk.vel[k] - rv[i])))
            rk.stats["shattered"] += 1
            rk.events.append(("shatter", rk.pos[k].copy(), None, speed))
            rk.remove(k)
            if speed > S.BELT_BREAK_SPEED:
                belt.shatter(i)

    def station_on(self, planet):
        return next((st for st in self.stations if st.planet is planet), None)

    def body_positions(self) -> np.ndarray:
        return self.orbits.pos
