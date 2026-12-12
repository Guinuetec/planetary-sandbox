"""Estaciones comerciales: edificios en la superficie de algunos planetas.

Cada estación ocupa un tramo de terreno allanado y tiene:
  * una plataforma de aterrizaje para naves (pad_angle),
  * un edificio principal y una torre de comunicaciones (decorado físico),
  * un terminal de comercio (punto de interacción: vender minerales,
    comprar naves, ver el inventario),
  * un enchufe para el cable de carga del robot,
  * su propia demanda: multiplicadores de precio por mineral.

Las estaciones se declaran en system_config.STATIONS; los planetas remotos
simplemente no tienen ninguna.
"""
from __future__ import annotations

import math

from pygame.math import Vector2

from entities import ChargingPost


class Station:
    HALF_WIDTH = 78.0         # semiancho (u) del terreno allanado
    PAD_OFFSET = 30.0         # la plataforma queda a este lado del terminal (u de arco)
    TERMINAL_OFFSET = -18.0
    HALL_OFFSET = -46.0

    def __init__(self, planet, angle: float, name: str, demand: dict | None = None, floating: bool = False):
        self.planet = planet
        self.angle = angle
        self.name = name
        self.demand = dict(demand or {})
        self.floating = floating            # estación flotante (gigante gaseoso)
        self.altitude = 0.0
        self.ground = planet.height_at(angle)
        R = max(self.ground, 1.0)
        self.pad_angle = angle + self.PAD_OFFSET / R
        self.terminal_angle = angle + self.TERMINAL_OFFSET / R
        self.hall_angle = angle + self.HALL_OFFSET / R
        self.charger = ChargingPost(planet, angle + 64.0 / R, name="ENCHUFE " + name)
        self.lights_phase = (angle * 13.7) % math.tau

    # Geometría ------------------------------------------------------------
    def point(self, local_angle: float, lift: float = 0.0) -> Vector2:
        return self.planet.surface_point(local_angle, lift + self.altitude)

    def normal(self, local_angle: float | None = None) -> Vector2:
        return self.planet.radial(self.angle if local_angle is None else local_angle)

    def terminal_pos(self) -> Vector2:
        return self.point(self.terminal_angle, 6.0)

    def pad_pos(self) -> Vector2:
        return self.point(self.pad_angle)

    def near_terminal(self, pos: Vector2, reach: float) -> bool:
        return (pos - self.terminal_pos()).length() < reach


def build_stations(world, config) -> list[Station]:
    """Crea las estaciones de la configuración y allana el terreno donde se asientan."""
    out = []
    for entry in config:
        body, name = entry["body"], entry["name"]
        if body not in world.by_name:
            continue
        p = world.by_name[body]
        if p.kind == "gas":
            continue            # las estaciones flotantes se crean aparte (gigante gaseoso)
        want = entry.get("angle")
        search = 1.2
        if want is None:
            if p is world.spawn_planet:
                # Junto a la aparición (lado diurno): se busca sitio solo en las cercanías.
                want = world.spawn_angle + (Station.HALF_WIDTH + 60.0) / p.radius
                search = 0.45
            else:
                want = 0.9
        ang = best_site(p, want, search)
        p.flatten(ang, Station.HALF_WIDTH)
        out.append(Station(p, ang, name, entry.get("demand")))
    return out


def best_site(planet, near: float, search: float = 1.2) -> float:
    """Ángulo seco y poco inclinado cerca de 'near' donde cabe una estación."""
    if planet.large is None:
        return near
    # Si no hay sitio seco en la zona pedida, se amplía la búsqueda (nunca bajo el agua).
    while True:
        best, ok = _best_site_in(planet, near, search)
        if ok or search >= math.pi:
            return best
        search = min(math.pi, search * 2)


def _best_site_in(planet, near: float, search: float) -> tuple[float, bool]:
    best, best_score = near, -1e9
    R = planet.radius
    half = Station.HALF_WIDTH / R
    for k in range(-120, 121):
        a = near + search * k / 120
        ok = True
        hs = []
        for j in range(-6, 7):
            aa = a + half * j / 6
            if planet.liquid_at(aa)[1]:
                ok = False
                break
            hs.append(planet.height_at(aa))
        if not ok:
            continue
        score = -(max(hs) - min(hs)) - abs(k) * 0.05
        if score > best_score:
            best, best_score = a % math.tau, score
    return best, best_score > -1e9
