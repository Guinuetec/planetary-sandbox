"""Etapa 19: aspecto y animación del robot (giro, reposo, carga, pies, carrete, dibujo por niveles)."""
import math

import pygame
import pytest
from pygame.math import Vector2

from input_state import InputState
from player import Player
from robot import FIDGETS, POSE_KEYS
from world import World

DT = 1 / 120


@pytest.fixture(scope="module")
def world():
    return World()


def step(world, p, inp=InputState(), n=1):
    for _ in range(n):
        world.update(DT)
        p.update(DT, inp, world)


def spawn(world, name="TERRA"):
    p = Player()
    p.spawn_on(world.by_name[name], world.spawn_angle if name == "TERRA" else 1.0)
    return p


def test_turning_is_smooth_and_keeps_the_cable_anchor_continuous(world):
    p = spawn(world)
    step(world, p, InputState(right=True), 60)
    assert p.rig.turn == pytest.approx(1.0)
    turns, ports = [], []
    for _ in range(60):
        step(world, p, InputState(left=True))
        turns.append(p.rig.turn)
        port = p.rig.skeleton().port
        ports.append(p.world_point(port.x, port.y) - p.pos)
    # Pasa de +1 a −1 sin saltos, en unas décimas de segundo.
    assert turns[0] > 0.3 and turns[-1] == pytest.approx(-1.0, abs=0.01)
    assert all(b <= a + 1e-9 for a, b in zip(turns, turns[1:]))
    assert max(abs(b - a) for a, b in zip(turns, turns[1:])) < 0.3
    n_mid = sum(1 for t in turns if -0.9 < t < 0.9)
    assert 3 <= n_mid <= 40
    # El escalado nunca llega a 0 y el conector del cable no da saltos.
    assert abs(p.rig.turn_scale) >= 0.18
    assert max((b - a).length() for a, b in zip(ports, ports[1:])) < 1.5
    assert p.rig.turning == 0.0 or turns[-1] == -1.0


def test_idle_fidgets_happen_and_stop_when_moving(world):
    p = spawn(world)
    seen = set()
    heads = []
    for _ in range(int(20 / DT)):
        step(world, p)
        if p.rig.fidget is not None:
            seen.add(p.rig.fidget[0])
        heads.append(p.rig.pose["head"])
        for k in POSE_KEYS:
            assert math.isfinite(p.rig.pose[k])
    assert p.rig.state == "idle"
    assert len(seen) >= 3 and seen <= {name for name, _ in FIDGETS}
    assert max(heads) - min(heads) > 0.2                     # la cabeza se mueve en reposo
    step(world, p, InputState(right=True), 10)
    assert p.rig.fidget is None and p.rig.idle_time == 0.0


def test_charging_pose_and_glow(world):
    p = spawn(world)
    ch = next(c for c in world.chargers if c.planet is world.by_name["TERRA"])
    p.spawn_on(ch.planet, ch.angle + 3 / ch.planet.radius)
    p.tether.connect(ch, p)
    step(world, p, InputState(), 120)
    assert p.battery.charging and p.rig.state == "charge"
    assert p.rig.charge_glow > 0.9
    step(world, p, InputState(right=True), 30)
    assert p.rig.state in ("walk", "run")
    p.tether.disconnect()
    p.tether.pop_events()
    step(world, p, InputState(), 240)
    assert p.rig.state == "idle" and p.rig.charge_glow < 0.1


def test_feet_roll_heel_to_toe_while_walking(world):
    p = spawn(world)
    rolls = []
    for _ in range(160):
        step(world, p, InputState(right=True))
        rolls.append(p.rig.pose["f0r"])
    assert max(rolls) > 0.15 and min(rolls) < -0.1
    step(world, p, InputState(), 240)
    assert abs(p.rig.pose["f0r"]) < 0.05                     # en reposo, el pie plano


def test_reel_spins_with_the_cable(world):
    p = spawn(world)
    ch = next(c for c in world.chargers if c.planet is world.by_name["TERRA"])
    p.spawn_on(ch.planet, ch.angle + 3 / ch.planet.radius)
    p.tether.connect(ch, p)
    a0 = p.rig.reel_angle
    step(world, p, InputState(right=True), 30)
    assert p.tether.deployed > 10 and p.rig.reel_angle != pytest.approx(a0)


def test_step_dust_and_drawing_at_every_zoom():
    from game import Game
    g = Game(scale=1)
    p = g.player
    before = len(g.world.particles.items)
    g.held = {pygame.K_d, pygame.K_LSHIFT}
    for _ in range(90):
        g.frame(1 / 60)
    g.held = set()
    assert len(g.world.particles.items) > before            # polvo al pisar corriendo
    from robot_render import draw_robot

    class Cam:
        def __init__(self, z):
            self.zoom = z

        def world_to_screen(self, q):
            return Vector2(80 + q.x * self.zoom, 120 + q.y * self.zoom)

        def world_vec_to_screen(self, v):
            return Vector2(v)

    for z in (0.5, 1.4, 2.6, 6.0):
        s = pygame.Surface((160, 160))
        s.fill((0, 0, 0))
        draw_robot(s, p, Vector2(0, 0), -math.pi / 2, Cam(z), 1.0)
        drawn = sum(1 for x in range(160) for y in range(160) if s.get_at((x, y))[:3] != (0, 0, 0))
        assert drawn > (6 if z < 1 else 60 * z)
    pygame.quit()
