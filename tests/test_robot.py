"""Pruebas del explorador robótico: animación procedural, cable de carga y batería."""
import math

import pygame
import pytest
from pygame.math import Vector2

import settings as S
from input_state import InputState
from player import Player
from robot import FOREARM, SHIN, THIGH, UPPER_ARM, ChargeCable, RobotRig
from world import World

DT = 1 / S.PHYSICS_HZ


@pytest.fixture(scope="module")
def world():
    return World()


def step(world, player, inp, n=1):
    for _ in range(n):
        world.update(DT)
        player.update(DT, inp, world)


def ice_angle(planet):
    n = 1440
    for i in range(n):
        a = i / n * math.tau
        if planet.friction_at(a) == 0 and not planet.liquid_at(a)[1] and abs(planet.slope_at(a)) < 8:
            # centro de un tramo de hielo
            j = i
            while planet.friction_at((j + 1) / n * math.tau) == 0:
                j += 1
            return (i + j) / 2 / n * math.tau
    raise AssertionError("sin hielo")


def test_rig_states_cover_all_animations(world):
    terra = world.by_name["TERRA"]
    p = Player()
    p.spawn_on(terra, world.spawn_angle)
    seen = set()
    step(world, p, InputState(), 40)
    seen.add(p.rig.state)
    step(world, p, InputState(right=True), 40)
    seen.add(p.rig.state)
    step(world, p, InputState(right=True, sprint=True), 80)
    seen.add(p.rig.state)
    step(world, p, InputState(right=True, jump_pressed=True, jump_held=True))
    step(world, p, InputState(right=True, jump_held=True), 10)
    seen.add(p.rig.state)
    step(world, p, InputState(jump_held=False))
    step(world, p, InputState(jump_pressed=True, jump_held=True))
    step(world, p, InputState(jump_held=True), 10)
    seen.add(p.rig.state)                     # propulsores
    for _ in range(int(4 / DT)):
        step(world, p, InputState())
        seen.add(p.rig.state)
        if p.grounded and p.rig.state == "idle":
            break
    assert {"idle", "walk", "run", "jump", "jet", "fall", "land"} <= seen, seen
    # Nadar (Terra tiene océanos) y deslizar sobre hielo (Cryon).
    sea = next(i / 1440 * math.tau for i in range(1440) if terra.liquid_at(i / 1440 * math.tau)[1] == 1
               and terra.liquid_at(i / 1440 * math.tau)[0] - terra.height_at(i / 1440 * math.tau) > 30)
    q = Player()
    q.spawn_on(terra, sea)
    step(world, q, InputState(jump_pressed=True, jump_held=True))
    step(world, q, InputState(jump_held=True), 12)
    assert q.in_water and q.rig.state == "swim"
    cryon = world.by_name["CRYON"]
    r = Player()
    r.spawn_on(cryon, ice_angle(cryon))
    step(world, r, InputState(right=True, sprint=True), 60)
    states = set()
    for _ in range(40):
        step(world, r, InputState())
        states.add(r.rig.state)
    assert "slide" in states, states


def test_skeleton_bones_keep_their_length(world):
    p = Player()
    p.spawn_on(world.by_name["TERRA"], world.spawn_angle)
    for inp in (InputState(), InputState(right=True), InputState(right=True, sprint=True)):
        for _ in range(30):
            step(world, p, inp)
            sk = p.rig.skeleton()
            for i in (0, 1):
                assert abs((sk.knees[i] - sk.hips[i]).length() - THIGH) < 0.05
                # La pierna nunca se estira más que la suma de los huesos.
                assert (sk.feet[i] - sk.hips[i]).length() <= THIGH + SHIN + 0.6
                assert abs((sk.elbows[i] - sk.shoulders[i]).length() - UPPER_ARM) < 1e-3
                assert abs((sk.hands[i] - sk.elbows[i]).length() - FOREARM) < 1e-3
            # La cabeza está encima del torso y el torso encima de la pelvis.
            assert sk.head.y > sk.neck.y > sk.pelvis.y > 0


def test_walk_cycle_alternates_feet_and_touches_ground(world):
    p = Player()
    p.spawn_on(world.by_name["TERRA"], world.spawn_angle)
    step(world, p, InputState(right=True), 60)
    xs, grounded_feet = [], 0
    for _ in range(80):
        step(world, p, InputState(right=True))
        sk = p.rig.skeleton()
        xs.append(sk.feet[0].x - sk.feet[1].x)
        grounded_feet += min(sk.feet[0].y, sk.feet[1].y) < 0.25
    assert max(xs) > 1.5 and min(xs) < -1.5          # los pies se cruzan
    assert grounded_feet > 60                         # casi siempre hay un pie en el suelo


def test_gravity_changes_the_gait():
    rig = RobotRig()
    light = rig._target_walk(0.25, 0.6, False, 0.3)
    heavy = rig._target_walk(0.25, 0.6, False, 1.5)
    assert abs(light["f0x"]) > abs(heavy["f0x"])     # zancadas más largas con poca gravedad


def test_animation_transitions_are_smooth(world):
    p = Player()
    p.spawn_on(world.by_name["TERRA"], world.spawn_angle)
    step(world, p, InputState(), 30)
    prev = dict(p.rig.pose)
    for inp in [InputState(right=True, sprint=True)] * 20 + [InputState(jump_pressed=True, jump_held=True)] + \
               [InputState(jump_held=True)] * 20:
        step(world, p, inp)
        cur = p.rig.pose
        for k in ("pelvis", "f0x", "f1x", "a0s", "a1s"):
            assert abs(cur[k] - prev[k]) < 1.3, k
        prev = dict(cur)


# ---------------------------------------------------------------------------
# Cable
# ---------------------------------------------------------------------------
def test_cable_hangs_along_gravity_and_keeps_length():
    c = ChargeCable(Vector2())
    c.reset(Vector2(), Vector2(1, 0))
    for _ in range(600):
        c.update(DT, Vector2(), Vector2(), Vector2(0, 300), None)
    for a, b in zip(c.points, c.points[1:]):
        assert abs((b - a).length() - c.SEG_LEN) < 0.05
    end = c.points[-1]
    assert end.y > c.length * 0.95 and abs(end.x) < 1.0     # cuelga recto hacia abajo


def test_cable_trails_behind_motion_and_rests_on_ground(world):
    p = Player()
    terra = world.by_name["TERRA"]
    p.spawn_on(terra, world.spawn_angle)
    step(world, p, InputState(), 120)
    for q in p.cable.points[1:]:
        assert terra.surface_distance(q) > -0.05          # nunca atraviesa el terreno
    # Con el robot quieto, el cable descansa en el suelo (cuelga, no flota).
    assert terra.surface_distance(p.cable.points[-1]) < 1.0
    step(world, p, InputState(right=True, sprint=True), 90)
    d = p.cable.points[-1] - p.pos
    assert d.dot(p.right) < 0                               # se arrastra por detrás
    assert not p.cable.connected


def test_cable_connects_to_charger_and_unplugs_when_stretched(world):
    """Etapa 15: conexión de 1 s, carga después; al llegar al máximo retiene y luego se suelta."""
    ch = world.chargers[0]
    p = Player()
    p.spawn_on(ch.planet, ch.angle + 4 / ch.planet.radius)
    p.tether.connect(ch, p)
    p.battery.charge = 10
    p.health.hp = 50
    step(world, p, InputState(), int(S.CABLE_CONNECT_TIME / DT) - 6)
    assert p.tether.phase == "connecting" and p.battery.charge < 10 + S.SOLAR_RECHARGE * 2.5   # solo solar
    step(world, p, InputState(), int(2.0 / DT))
    assert p.tether.phase == "charging"
    assert (p.cable.points[-1] - ch.socket_pos()).length() < 1e-6          # junto al poste: enchufado
    assert p.battery.charge > 10 + S.CABLE_CHARGE_BASE * 1.5 and p.health.hp > 50
    assert p.battery.charging
    unplug = None
    worst = 0.0
    for _ in range(int(3 / DT)):
        step(world, p, InputState(right=True, sprint=True))
        worst = max(worst, p.tether.ground_length)
        ev = [e for e in p.pop_events() if e[0] == "unplug"]
        if ev:
            unplug = ev[0]
            break
    assert unplug == ("unplug", "tension") and not p.tether.connected
    assert worst <= p.tether.max_length + 0.5                              # el cable no da más de sí

# ---------------------------------------------------------------------------
# Batería y propulsores
# ---------------------------------------------------------------------------
def test_jets_use_battery_and_gain_altitude(world):
    terra = world.by_name["TERRA"]

    def hop(use_jets):
        p = Player()
        p.spawn_on(terra, world.spawn_angle)
        step(world, p, InputState(), 10)
        step(world, p, InputState(jump_pressed=True, jump_held=True))
        step(world, p, InputState(jump_held=True), 15)
        step(world, p, InputState())
        best = 0.0
        if use_jets:
            step(world, p, InputState(jump_pressed=True, jump_held=True))
        for _ in range(int(1.0 / DT)):
            step(world, p, InputState(jump_held=use_jets))
            best = max(best, terra.surface_distance(p.pos))
        return best, p.battery.charge

    h0, b0 = hop(False)
    h1, b1 = hop(True)
    assert h1 > h0 + 20, (h0, h1)
    assert b1 < b0 - S.JET_DRAIN * 0.5


def test_empty_battery_disables_jets_and_sprint(world):
    terra = world.by_name["TERRA"]
    p = Player()
    p.spawn_on(terra, world.spawn_angle)
    p.battery.charge = 0
    step(world, p, InputState(right=True, sprint=True), 120)
    assert abs(p.ground_speed) <= S.WALK_SPEED + 1
    p.battery.charge = 0
    step(world, p, InputState(jump_pressed=True, jump_held=True))
    step(world, p, InputState(), 5)
    p.battery.charge = 0
    step(world, p, InputState(jump_pressed=True, jump_held=True))
    step(world, p, InputState(jump_held=True), 10)
    assert not p.jetting


def test_solar_recharge_never_strands_you(world):
    p = Player()
    p.spawn_on(world.by_name["TERRA"], world.spawn_angle)
    p.battery.charge = 0
    step(world, p, InputState(), 240)
    assert p.battery.charge > 0


# ---------------------------------------------------------------------------
# Integración con el juego (eventos reales)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def game():
    from game import Game
    g = Game(scale=1)
    yield g
    pygame.quit()


def press(g, key):
    for t in (pygame.KEYDOWN, pygame.KEYUP):
        g.handle_event(pygame.event.Event(t, key=key, mod=0, unicode="", scancode=0))


def test_interact_key_plugs_and_unplugs(game):
    g = game
    ch = g.world.chargers[0]
    g.player.spawn_on(ch.planet, ch.angle + 3 / ch.planet.radius)
    g.step(DT, InputState())
    assert "CONECTAR" in g.interaction_prompt()
    press(g, pygame.K_e)
    assert g.player.tether.connected and ch.in_use
    assert "DESCONECTAR" in g.interaction_prompt()
    for _ in range(30):
        g.frame(1 / 60)
    assert g.hud_info()["battery_charging"]
    press(g, pygame.K_e)
    assert not g.player.tether.connected and not ch.in_use
    # Lejos de cualquier poste no pasa nada.
    g.player.spawn_on(ch.planet, ch.angle + math.pi)
    g.step(DT, InputState())
    assert g.interact() is None or g.nearest_charger() is not None


def test_robot_renders_in_every_state(game):
    g = game
    for state_inp in (InputState(), InputState(right=True, sprint=True)):
        for _ in range(20):
            g.step(DT, state_inp)
        g.render(1.0)
    g.player.jetting = True
    g.render(1.0)
    g.player.jetting = False
