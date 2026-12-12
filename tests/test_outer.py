"""Pruebas del cinturón de asteroides, los tres mundos exteriores y la hidrología."""
import math

import numpy as np
import pygame
import pytest
from pygame.math import Vector2

import settings as S
import system_config as C
import belt as belt_mod
from belt import Belt
from economy import RECIPE_MINERALS, SMALL_BODY_MINERALS
from input_state import InputState
from player import Player
from ship_designs import SHIPS
from ships import Ship
from worldgen import RECIPES, generate_large_world
from world import World

DT = 1 / S.PHYSICS_HZ
OUTER = ("SELENITA", "FERRUM", "UMBRA")


@pytest.fixture(scope="module")
def world():
    return World()


def test_exactly_three_new_outer_planets_beyond_the_belt(world):
    outer = [p for p in world.planets if p.kind == "planet" and p.center.length() > C.BELT["outer"]]
    assert sorted(p.name for p in outer) == sorted(OUTER)
    radii = {p.name: p.radius for p in outer}
    gravs = {p.name: p.spec.gravity for p in outer}
    masses = {p.name: p.mass for p in outer}
    # Cada uno con su tamaño, gravedad y masa propios.
    assert len(set(radii.values())) == 3 and len(set(gravs.values())) == 3 and len(set(masses.values())) == 3
    assert radii["FERRUM"] > max(p.radius for p in world.planets if p.name not in OUTER and p.kind != "star")
    for name in OUTER:
        p = world.by_name[name]
        assert p.large is not None and p.large.recipe.key == name.lower()
        assert len(set(p.large.region_names)) >= 5                  # biomas variados
        assert p.resources and {r.mineral for r in p.resources} <= {k for k, _ in RECIPE_MINERALS[name.lower()]}
        moons = [m for m in world.planets if m.spec.parent == name]
        assert moons, name
        assert len(p.large.landmarks) == 2


def test_outer_planets_have_distinct_terrain(world):
    profiles = {}
    for name in OUTER:
        p = world.by_name[name]
        h = np.asarray(p.heights) - p.radius
        profiles[name] = (float(h.std()), float(h.max()), set(p.large.materials))
    assert len({round(v[0]) for v in profiles.values()}) == 3
    # Materiales exclusivos de cada mundo.
    assert "sel_crystal" in profiles["SELENITA"][2] and "fe_plate" in profiles["FERRUM"][2]
    assert "um_moss" in profiles["UMBRA"][2]
    # Umbra tiene lagos de metano (líquido que se pinta con su propia rampa).
    umbra = world.by_name["UMBRA"]
    assert (umbra.large.sea_level > umbra.large.heights).any()
    assert "water" in RECIPES["umbra"].ramp_overrides


def test_belt_rocks_orbit_and_are_configurable():
    b = Belt(11000, 12800, rocks=500, dust=300)
    assert b.n_gravel == 500 and b.count == 500 + belt_mod.HAZARDS
    p0 = b.positions(0.0)
    p1 = b.positions(100.0)
    r0 = np.hypot(p0[:, 0], p0[:, 1])
    assert ((r0 >= 11000) & (r0 <= 12800)).all()
    assert np.allclose(r0, np.hypot(p1[:, 0], p1[:, 1]), rtol=1e-4)     # órbitas circulares
    # Las rocas interiores giran más rápido (Kepler).
    inner, outer = np.argmin(b.r), np.argmax(b.r)
    assert b.omega[inner] > b.omega[outer]
    assert b.contains(11900, 0) and not b.contains(5000, 0)


def test_belt_is_drawn_only_when_visible(world):
    from camera import Camera
    c = pygame.Surface((S.CANVAS_W, S.CANVAS_H))
    cam = Camera(S.CANVAS_W, S.CANVAS_H)
    cam.pos = Vector2(0, 0)
    cam.zoom = cam.base_zoom = 0.0135
    cam._update_trig()
    assert world.belt.draw(c, cam, 0.0) == world.belt.count       # vista del sistema: todo el anillo
    cam.pos = Vector2(world.by_name["TERRA"].center)
    cam.zoom = 1.0
    cam._update_trig()
    assert world.belt.draw(c, cam, 0.0) == 0                      # lejos del cinturón: nada


def test_belt_asteroids_are_landable_and_have_belt_minerals(world):
    names = list(C.BELT_BODIES)
    assert len(names) == 3
    for n in names:
        a = world.by_name[n]
        assert world.belt.contains(a.center.x, a.center.y)
        assert world.can_land(a) and a.fixed and a.resources
    rocalla = world.by_name["ROCALLA"]
    assert {r.mineral for r in rocalla.resources} <= {k for k, _ in SMALL_BODY_MINERALS["belt"]}


@pytest.mark.parametrize("dest", ["SELENITA", "FERRUM", "UMBRA", "ROCALLA", "VELO"])
def test_ship_reaches_outer_bodies(world, dest):
    """Las naves llegan a los mundos exteriores, a sus lunas y al cinturón (sin repostar en ruta)."""
    terra = world.by_name["TERRA"]
    start = terra if dest != "VELO" else world.by_name["UMBRA"]
    ship = Ship(SHIPS["NAUTILO"], start, world.dry_angle_near(start, 0.5), world)
    body = world.by_name[dest]
    assert ship.start_trip(world, body) == "ok", (dest, ship.trip_fuel(world, body), ship.fuel)
    t = 0.0
    while not (ship.landed and t > 1) and t < 120:
        world.update(DT)
        ship.update(DT, world)
        t += DT
    assert ship.landed and ship.planet is body, (dest, ship.state, t)


def test_starter_ship_can_reach_the_outer_outpost(world):
    terra = world.by_name["TERRA"]
    ship = Ship(SHIPS["GORRION"], terra, world.station_on(terra).pad_angle, world)
    selenita = world.by_name["SELENITA"]
    assert ship.trip_fuel(world, selenita) < ship.fuel
    st = world.station_on(selenita)
    assert st is not None and st.name == "PUESTO SELENE"
    # Desde el puesto avanzado se alcanzan los otros dos mundos exteriores con la nave inicial.
    ship2 = Ship(SHIPS["GORRION"], selenita, st.pad_angle, world)
    for name in ("FERRUM", "UMBRA"):
        assert ship2.trip_fuel(world, world.by_name[name]) < ship2.fuel, name
    # Mundos remotos sin estación.
    assert world.station_on(world.by_name["FERRUM"]) is None
    assert world.station_on(world.by_name["UMBRA"]) is None


@pytest.mark.parametrize("name", OUTER)
def test_walk_and_jump_on_outer_planets(world, name):
    p = world.by_name[name]
    pl = Player()
    ang = world.dry_angle_near(p, 2.0)
    pl.spawn_on(p, ang)
    for _ in range(30):
        world.update(DT)
        pl.update(DT, InputState(), world)
    assert pl.grounded and pl.planet is p
    a0 = pl.local_angle
    for _ in range(int(1.5 / DT)):
        world.update(DT)
        pl.update(DT, InputState(right=True), world)
    moved = abs((pl.local_angle - a0 + math.pi) % math.tau - math.pi) * p.radius
    assert moved > 60 or pl.in_water, (name, moved)
    world.update(DT)
    pl.update(DT, InputState(jump_pressed=True, jump_held=True), world)
    peak, t = 0.0, 0.0
    for _ in range(int(4 / DT)):
        world.update(DT)
        pl.update(DT, InputState(jump_held=True), world)
        t += DT
        peak = max(peak, p.surface_distance(pl.pos))
        if pl.grounded and t > 0.1:
            break
    assert pl.grounded and pl.planet is p, name
    assert peak > 8, (name, peak)


def test_lower_gravity_means_longer_jumps(world):
    def airtime(name):
        p = world.by_name[name]
        pl = Player()
        pl.spawn_on(p, world.dry_angle_near(p, 2.0))
        for _ in range(30):
            world.update(DT)
            pl.update(DT, InputState(), world)
        world.update(DT)
        pl.update(DT, InputState(jump_pressed=True, jump_held=True), world)
        t = 0.0
        while t < 5:
            world.update(DT)
            pl.update(DT, InputState(jump_held=True), world)
            t += DT
            if pl.grounded and t > 0.1:
                break
        return t
    assert airtime("SELENITA") > airtime("FERRUM")


@pytest.mark.parametrize("key,R,seed", [("terra", 380, 101), ("verdant", 520, 202), ("umbra", 560, 909)])
def test_rivers_and_lakes_sit_in_their_beds(key, R, seed):
    lw = generate_large_world(key, R, seed)
    sea = R + lw.recipe.sea_offset
    inland = (lw.sea_level > sea + 0.5) & (lw.sea_level > lw.heights)
    assert inland.any(), key
    # Cuerpos de agua separados (ríos y lagos) por encima del mar.
    edges = np.flatnonzero(np.diff(inland.astype(np.int8)) == 1)
    assert len(edges) >= 2, key
    # El agua nunca queda por encima de las orillas: cada tramo está rodeado de tierra más alta.
    n = len(lw.heights)
    for e in edges:
        j = e
        while inland[(j + 1) % n]:
            j += 1
        lvl = lw.sea_level[(e + 1) % n]
        assert lw.heights[e % n] >= lvl - 1.0 and lw.heights[(j + 1) % n] >= lvl - 1.0


def test_large_worlds_are_not_repeated():
    keys = ["terra", "ignis", "cryon", "verdant", "titan", "selenita", "ferrum", "umbra"]
    spans = set()
    for k in keys:
        rec = RECIPES[k]
        spans.add(tuple(sorted({r for r, _ in rec.regions})))
    assert len(spans) == len(keys)
    radii = [s.radius for s in C.BODIES if s.kind == "planet"]
    assert len(set(radii)) == len(radii)


def test_water_never_stands_above_dry_ground(world):
    """Ningún líquido queda por encima de la orilla seca contigua (sin "muros" de agua),
    ni siquiera junto a las plataformas allanadas de las estaciones."""
    import numpy as np
    for p in world.planets:
        if p.large is None:
            continue
        h, s = p.large.heights, p.large.sea_level
        wet = s > 0
        for d in (1, -1):
            nb = np.roll(np.arange(len(h)), -d)
            edge = wet & ~wet[nb]
            excess = (s - h[nb])[edge]
            assert excess.size == 0 or excess.max() < 0.5, (p.name, float(excess.max()))
        # Y nada seco por debajo del nivel del mar.
        if p.large.sea_kind:
            sea = float(s[wet].min()) if wet.any() else None
            if sea is not None:
                assert not ((~wet) & (h < sea - 0.5)).any(), p.name


def test_stations_and_spawn_are_on_dry_land(world):
    for st in world.stations:
        pl = st.planet
        for a in (st.angle, st.pad_angle):
            assert pl.liquid_at(a)[1] == 0, st.name
    assert world.spawn_planet.liquid_at(world.spawn_angle)[1] == 0


def test_every_surface_is_walkable(world):
    """Etapa 14: ningún tramo supera la pendiente caminable (antes TITAN llegaba a 1,37)."""
    for p in world.planets:
        if not p.solid or p.kind == "star":
            continue
        h = np.asarray(p._h, dtype=float)
        dth = math.tau / len(h)
        s = np.abs(np.roll(h, -1) - np.roll(h, 1)) / (2 * dth) / h
        assert s.max() <= 0.951, (p.name, float(s.max()))


def test_slope_clamp_only_raises_and_is_exact():
    from worldgen import _clamp_slope, _slope_max
    th = np.linspace(0, math.tau, 2000, endpoint=False)
    h = 1000 + np.where((th > 2.0) & (th < 2.3), 300.0, 0.0)          # meseta con acantilados verticales
    assert _slope_max(h) > 10
    c = _clamp_slope(h)
    assert _slope_max(c) <= 0.951
    assert (c >= h - 1e-9).all()                                       # solo sube (talud), nunca excava
    assert np.array_equal(_clamp_slope(c), c)                          # sin efecto si ya cumple
