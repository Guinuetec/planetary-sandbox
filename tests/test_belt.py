"""Etapa 12: el cinturón de asteroides tiene rocas con colisión."""
import math

import numpy as np
import pygame
import pytest
from pygame.math import Vector2

import belt as belt_mod
import settings as S
from belt import Belt
from input_state import InputState
from ship_designs import SHIPS
from world import World

DT = 1 / 120


@pytest.fixture(scope="module")
def world():
    return World()


def _fly(w, key, dest, start_time, avoid):
    w.time = start_time
    w.belt.broken[:] = 0
    sh = w.add_ship(SHIPS[key], w.by_name["TERRA"], 1.0)
    sh.fuel = 1e9
    sh.avoid_belt = avoid
    h0 = w.belt.hits
    assert sh.start_trip(w, w.by_name[dest]) == "ok"
    t = 0.0
    while t < 200 and not ((sh.landed or sh.diving) and t > 1):
        w.time += DT
        sh.update(DT, w)
        t += DT
    return sh, w.belt.hits - h0


def test_hazards_do_not_depend_on_density_setting():
    a = Belt(11000, 12800, rocks=800, dust=100)
    b = Belt(11000, 12800, rocks=3200, dust=7000)
    pa, ra, _, _ = a.hazard_state(123.0)
    pb, rb, _, _ = b.hazard_state(123.0)
    assert len(pa) == belt_mod.HAZARDS
    assert np.allclose(pa, pb) and np.allclose(ra, rb)
    # La grava decorativa es pequeña: todas las rocas grandes son peligrosas.
    assert a.size[:a.n_gravel].max() <= belt_mod.GRAVEL_MAX
    assert a.size[a.hazard_slice].min() >= 14


def test_clear_zone_around_landable_asteroids(world):
    b = world.belt
    asteroids = [p for p in world.planets if p.kind == "asteroid" and b.contains(p.center.x, p.center.y)]
    assert len(asteroids) == 3 and len(b.clear) == 3
    for t in np.linspace(0, 4000, 120):
        pos, rad, _, ok = b.hazard_state(float(t))
        for a in asteroids:
            d = np.hypot(pos[:, 0] - a.center.x, pos[:, 1] - a.center.y)
            inner = d < a.max_radius + belt_mod.CLEAR_MARGIN - belt_mod.CLEAR_FADE
            assert not ok[inner].any()


def test_ship_hits_rock_without_avoidance(world):
    w = world
    b = w.belt
    w.time = 50.0
    b.broken[:] = 0
    pos, rad, rv, ok = b.hazard_state(w.time)
    i = int(np.flatnonzero(ok)[0])
    rock = Vector2(*pos[i])
    sh = w.add_ship(SHIPS["GORRION"], w.by_name["TERRA"], 1.0)
    sh.fuel = 1e9
    sh.avoid_belt = False
    sh.start_trip(w, w.by_name["SELENITA"])
    # Ponerla en crucero justo delante de la roca, yendo hacia ella.
    while sh.state != "cruise":
        sh.update(DT, w)
    sh.waypoints = [rock + (rock - Vector2()).normalize() * 3000]
    sh.pos = rock - Vector2(1, 0) * (rad[i] + sh.hit_radius + 40)
    sh.vel = Vector2(400, 0)
    sh.events.clear()
    hits0 = b.hits
    for _ in range(60):
        sh.update(DT, w)
        if b.hits > hits0:
            break
    ev = [e for e in sh.events if e[0] == "belt_hit"]
    assert ev and b.hits == hits0 + 1
    assert b.broken[i] == belt_mod.BROKEN_TIME
    assert sh.vel.length() < 400
    assert (sh.pos - rock).length() >= rad[i] + sh.hit_radius        # fuera de la roca
    # La roca rota no choca, no se dibuja y vuelve con el tiempo.
    assert b.hit_test(rock.x, rock.y, 5.0, w.time) != i
    b.update(belt_mod.BROKEN_TIME + 1)
    assert b.broken[i] == 0


@pytest.mark.parametrize("key,dest,t0", [
    ("GORRION", "SELENITA", 0), ("ALCOTAN", "SELENITA", 0), ("NAUTILO", "FERRUM", 400),
    ("GORRION", "ROCALLA", 1100), ("ALCOTAN", "TÉMPANO", 1100), ("ALCOTAN", "UMBRA", 400),
])
def test_autopilot_avoids_rocks(world, key, dest, t0):
    """Rutas que chocan sin esquivar (medido) no chocan con el piloto automático, y aterrizan."""
    t0 = t0 + len(key) * 37
    _, raw = _fly(world, key, dest, t0, avoid=False)
    sh, hits = _fly(world, key, dest, t0, avoid=True)
    assert raw >= 1
    assert hits == 0
    assert sh.landed and sh.planet is world.by_name[dest]


def test_thrown_rock_shatters_on_belt_rock(world):
    w = world
    b = w.belt
    b.broken[:] = 0
    rk = w.rocks
    for fast, breaks in ((150.0, False), (900.0, True)):
        pos, rad, rv, ok = b.hazard_state(w.time)
        i = int(np.flatnonzero(ok)[3])
        rock = Vector2(*pos[i])
        start = rock - Vector2(0, 1) * (rad[i] + 12)
        k = rk.spawn(start, Vector2(*rv[i]) + Vector2(0, fast), w.orbits)
        h0 = b.hits
        rk.events.clear()
        for _ in range(40):
            w.update(DT)
            if rk.state[k] == 0:
                break
        assert rk.state[k] == 0
        assert any(e[0] == "shatter" for e in rk.events)
        assert (b.hits == h0 + 1) == breaks


def test_robot_bounces_off_belt_rock():
    from game import Game
    g = Game(scale=1)
    w = g.world
    b = w.belt
    pos, rad, rv, ok = b.hazard_state(w.time)
    i = int(np.flatnonzero(ok)[5])
    rock = Vector2(*pos[i])
    p = g.player
    p.spawn_on(w.by_name["TERRA"], 0.0)
    p.planet = None                                          # en el aire (grounded = False)
    off = Vector2(1, 0) * (rad[i] + 7 + 30)
    c_off = p.body_center - p.pos
    p.pos = rock + off - c_off
    p.prev_pos = Vector2(p.pos)
    p.vel = Vector2(*rv[i]) + Vector2(-300, 0)
    hp = p.health.hp
    for _ in range(40):
        g.step(DT, InputState())
    d = (p.body_center - Vector2(*b.hazard_state(w.time)[0][i])).length()
    assert d >= rad[i] + 6.5
    assert (p.vel - Vector2(*rv[i])).x > 0                   # rebotó hacia fuera
    assert p.health.hp < hp and p.health.last_cause == "belt"
    assert all(math.isfinite(v) for v in (p.pos.x, p.pos.y, p.vel.x, p.vel.y))
    # Ajustes: cambiar la densidad conserva las rocas peligrosas, las zonas y las roturas.
    b.broken[7] = 30.0
    g.options.belt_density = 0
    g.apply_options(window=False)
    nb = w.belt
    assert nb is not b and nb.broken[7] == 30.0 and nb.clear == b.clear
    assert np.allclose(nb.hazard_state(5.0)[0], b.hazard_state(5.0)[0])
    pygame.quit()
