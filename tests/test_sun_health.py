"""Pruebas del Sol físico, la iluminación desde la estrella y el sistema de salud."""
import math

import numpy as np
import pygame
import pytest
from pygame.math import Vector2

import lighting
import settings as S
from camera import Camera
from health import Health, environment_damage, star_heat
from input_state import InputState
from planet_render import PlanetRenderer
from player import Player
from world import World

DT = 1 / S.PHYSICS_HZ


@pytest.fixture(scope="module")
def world():
    return World()


def cam_at(pos, zoom):
    cam = Camera(S.CANVAS_W, S.CANVAS_H)
    cam.rotate_with_player = False
    cam.pos = Vector2(pos)
    cam.zoom = zoom
    cam.rotation = 0.0
    cam._update_trig()
    return cam


# ---------------------------------------------------------------------------
# El Sol
# ---------------------------------------------------------------------------
def test_sun_is_a_physical_body(world):
    sun = world.by_name["SOL"]
    assert sun.kind == "star" and not sun.solid
    assert world.stars == [sun]
    assert sun.radius > 0 and sun.temperature > 0 and sun.luminosity > 0
    assert sun.heat_radius > sun.radius
    # Tiene masa: atrae rocas (gravitación newtoniana) y al jugador (campo de juego).
    j = sun.index
    near = np.array([[sun.center.x + sun.radius + 200, sun.center.y]])
    acc = world.orbits.field(near, world.orbits.pos)[0]
    assert acc[0] < 0, acc     # hacia el Sol
    g = world.field.sample(Vector2(sun.center.x + sun.radius + 100, sun.center.y))
    assert g.dominant is sun
    assert sun.mass > 0 and world.orbits.mass[j] == sun.mass


def test_sun_rendering_is_procedural_and_animated(world):
    sun = world.by_name["SOL"]
    pr = PlanetRenderer()
    canvas = pygame.Surface((S.CANVAS_W, S.CANVAS_H))
    cam = cam_at(sun.center, 0.3)
    frames = []
    for t in (0.0, 2.0):
        canvas.fill((0, 0, 0))
        assert pr.draw_planet(canvas, sun, cam, t)
        frames.append(pygame.surfarray.array3d(canvas).astype(int))
    a, b = frames
    cx, cy = S.CANVAS_W // 2, S.CANVAS_H // 2
    # Disco esférico brillante y cálido, más oscuro en el limbo que en el centro.
    center = a[cx - 8:cx + 8, cy - 8:cy + 8].reshape(-1, 3).mean(axis=0)
    assert center[0] > 200 and center[0] >= center[2]
    rpx = int(sun.radius * 0.3)
    limb = a[cx + rpx - 6:cx + rpx - 2, cy - 2:cy + 2].reshape(-1, 3).mean(axis=0)
    assert limb.sum() < center.sum()
    # Corona: hay luz fuera del disco.
    out = a[cx + rpx + 4:cx + rpx + 20, cy - 10:cy + 10]
    assert (out.sum(axis=2) > 0).mean() > 0.2
    # Animación: la superficie cambia con el tiempo.
    disc = (slice(cx - rpx // 2, cx + rpx // 2), slice(cy - rpx // 2, cy + rpx // 2))
    assert np.abs(a[disc] - b[disc]).sum(axis=2).astype(bool).mean() > 0.2


def test_background_has_no_decorative_sun():
    from background import Background
    assert not hasattr(Background(64, 36), "sun")


def test_light_comes_from_the_sun(world):
    sun = world.by_name["SOL"]
    for p in world.planets:
        if p is sun:
            continue
        lx, ly, lz = lighting.light_for(p)
        to_sun = (sun.center - p.center).normalize()
        assert Vector2(lx, ly).normalize().dot(to_sun) > 0.999, p.name
        assert 0 < lz < 1


def test_day_side_faces_the_sun(world):
    """En el render, el hemisferio orientado al Sol es más brillante que el nocturno."""
    sun = world.by_name["SOL"]
    pr = PlanetRenderer()
    canvas = pygame.Surface((S.CANVAS_W, S.CANVAS_H))
    for name in ("TERRA", "CRYON", "NIDO"):
        p = world.by_name[name]
        zoom = 120 / p.max_radius
        canvas.fill((0, 0, 0))
        assert pr.draw_planet(canvas, p, cam_at(p.center, zoom), 0.0)
        arr = pygame.surfarray.array3d(canvas).astype(float).sum(axis=2)
        d = (sun.center - p.center).normalize()
        off = d * (p.radius * zoom * 0.55)
        cx, cy = S.CANVAS_W / 2, S.CANVAS_H / 2
        day = arr[int(cx + off.x) - 4:int(cx + off.x) + 4, int(cy + off.y) - 4:int(cy + off.y) + 4].mean()
        night = arr[int(cx - off.x) - 4:int(cx - off.x) + 4, int(cy - off.y) - 4:int(cy - off.y) + 4].mean()
        assert day > night * 1.25, (name, day, night)


def test_spawn_is_on_the_day_side(world):
    planet = world.spawn_planet
    r = planet.radial(world.spawn_angle)
    lx, ly, _ = lighting.light_for(planet)
    assert r.x * lx + r.y * ly > 0


def test_inner_planets_are_spread_around_the_sun(world):
    sun = world.by_name["SOL"]
    dists = {p.name: (p.center - sun.center).length() for p in world.planets if p.kind in ("planet", "gas")}
    assert min(dists, key=dists.get) == "IGNIS"           # el mundo volcánico es el más cercano
    assert dists["CRYON"] > dists["TERRA"]                 # el helado, más lejos
    for p in world.planets:
        if p is sun:
            continue
        # Ningún cuerpo nace dentro de la zona de calor de la estrella.
        assert (p.center - sun.center).length() - p.max_radius > sun.heat_radius, p.name


# ---------------------------------------------------------------------------
# Calor y salud
# ---------------------------------------------------------------------------
def test_heat_grows_when_approaching_the_sun(world):
    sun = world.by_name["SOL"]
    p = Player()
    last = -1.0
    for d in (sun.heat_radius + 50, sun.heat_radius - 100, sun.radius + 400, sun.radius + 150, sun.radius + 20):
        p.pos = Vector2(sun.center.x + d, sun.center.y)
        dps, cause = environment_damage(world, p)
        assert dps >= last
        last = dps
        if d > sun.heat_radius:
            assert dps == 0 and star_heat(world, p.pos) == 0
        else:
            assert cause == "heat"
    assert last > S.PLAYER_MAX_HEALTH * 0.5      # cerca de la fotosfera se muere en un par de segundos
    # En la superficie de los planetas no hay daño por calor.
    for name in ("IGNIS", "TERRA", "BRASA"):
        pl = world.by_name[name]
        p.pos = pl.surface_point(0.0)
        assert environment_damage(world, p)[0] == 0, name


def test_health_component():
    h = Health(100)
    assert h.damage(30, "lava") == 30 and h.hp == 70 and h.flash > 0
    h.update(1.0)
    assert h.hp == 70                       # sin regenerar justo después del daño
    for _ in range(int(S.HEALTH_REGEN_DELAY / 0.1) + 30):
        h.update(0.1)
    assert h.hp > 70
    h.resistances["heat"] = 0.5
    before = h.hp
    h.damage(20, "heat")
    assert abs(before - h.hp - 10) < 1e-6
    h.damage(500, "lava")
    assert h.dead and h.hp == 0
    h.revive()
    assert not h.dead and h.hp == h.max_hp and h.invulnerable > 0
    assert h.damage(50) == 0                # invulnerable tras reaparecer


@pytest.fixture(scope="module")
def game():
    from game import Game
    g = Game(scale=1)
    yield g
    pygame.quit()


def test_flying_into_the_sun_kills_and_respawns(game):
    g = game
    g.player.health.revive()
    g.player.health.invulnerable = 0
    home = g.player.last_planet
    sun = g.world.by_name["SOL"]
    p = g.player
    p.planet = None
    p.pos = Vector2(sun.center.x + sun.heat_radius - 20, sun.center.y)
    p.vel = Vector2(-300, 0)
    hp_seen, died = [], False
    for _ in range(int(8 / DT)):
        g.step(DT, InputState())
        hp_seen.append(p.health.hp)
        if g.death_timer > 0:
            died = True
            break
    assert died and p.health.last_cause in ("heat", "star")
    assert any(h < S.PLAYER_MAX_HEALTH for h in hp_seen)
    for _ in range(int((S.DEATH_DELAY + 0.2) / DT)):
        g.step(DT, InputState())
    assert g.death_timer == 0 and not p.health.dead and p.health.hp == p.health.max_hp
    assert p.grounded and p.planet is not sun and p.planet.solid
    assert g.deaths >= 1
    assert home is not None


def test_touching_the_photosphere_is_lethal(game):
    g = game
    p = g.player
    p.health.revive()
    p.health.invulnerable = 0
    sun = g.world.by_name["SOL"]
    p.planet = None
    p.pos = Vector2(sun.center.x, sun.center.y - sun.radius - 3)
    p.vel = Vector2(0, 400)
    for _ in range(30):
        g.step(DT, InputState())
        if g.death_timer > 0:
            break
    assert g.death_timer > 0
    for _ in range(int((S.DEATH_DELAY + 0.2) / DT)):
        g.step(DT, InputState())
    assert p.grounded and p.planet.solid


def test_lava_damages_but_is_not_lethal_at_once(game):
    g = game
    ignis = g.world.by_name["IGNIS"]
    a = next(i / 1440 * math.tau for i in range(1440) if ignis.liquid_at(i / 1440 * math.tau)[1] == 2)
    p = g.player
    p.health.revive()
    p.health.invulnerable = 0
    p.spawn_on(ignis, a)
    g.step(DT, InputState())
    assert p.health.hp <= S.PLAYER_MAX_HEALTH - S.LAVA_DAMAGE + 0.5
    assert not p.health.dead
    p.health.revive()


def test_hud_shows_health_and_heat(game):
    info = game.hud_info()
    assert info["health"] == game.player.health.hp and info["health_max"] == S.PLAYER_MAX_HEALTH
    game.render(1.0)


def test_rock_thrown_into_the_sun_vaporizes(world):
    sun = world.by_name["SOL"]
    k = world.throw_rock(Vector2(sun.center.x + sun.radius + 150, sun.center.y), Vector2(-400, 0))
    assert k >= 0
    world.rocks.events.clear()
    for _ in range(int(3 / DT)):
        world.update(DT)
        if any(e[0] == "vapor" for e in world.rocks.events):
            break
    assert any(e[0] == "vapor" for e in world.rocks.events)
