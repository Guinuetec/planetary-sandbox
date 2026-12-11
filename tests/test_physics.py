"""Pruebas de la simulación (sin ventana)."""
import math

import pytest
from pygame.math import Vector2

from input_state import InputState
from player import Player
from world import World

DT = 1 / 120


@pytest.fixture(scope="module")
def world():
    return World()


def wrap(a):
    return (a + math.pi) % math.tau - math.pi


def step(world, player, inp, n=1):
    for _ in range(n):
        world.update(DT)
        player.update(DT, inp, world)


def test_gravity_points_to_center_everywhere(world):
    nido = world.by_name["NIDO"]
    for k in range(36):
        a = k / 36 * math.tau
        pos = nido.center + Vector2(math.cos(a), math.sin(a)) * (nido.max_radius + 10)
        g = world.field.sample(pos)
        to_center = (nido.center - pos).normalize()
        assert g.vector.normalize().dot(to_center) > 0.99
        assert g.state == "stable"


def test_gravity_direction_changes_smoothly_between_planets(world):
    a = world.by_name["NIDO"]
    b = world.by_name["ÁMBAR"]
    start = a.center + (b.center - a.center).normalize() * (a.max_radius + 2)
    end = b.center + (a.center - b.center).normalize() * (b.max_radius + 2)
    prev = None
    states = set()
    for i in range(201):
        p = start.lerp(end, i / 200)
        g = world.field.sample(p)
        states.add(g.state)
        if prev is not None and g.magnitude > 1 and prev.length() > 1:
            assert abs(math.degrees(wrap(math.atan2(g.vector.y, g.vector.x) -
                                         math.atan2(prev.y, prev.x)))) < 20
        prev = g.vector
    assert "transition" in states


def test_walk_full_loop_both_directions(world):
    nido = world.by_name["NIDO"]
    p = Player()
    p.spawn_on(nido, -math.pi / 2)
    for move, sign in ((InputState(right=True), 1), (InputState(left=True), -1)):
        travelled, prev = 0.0, p.local_angle
        for _ in range(int(7 / DT)):
            step(world, p, move)
            assert p.grounded and p.planet is nido
            travelled += wrap(p.local_angle - prev)
            prev = p.local_angle
            # Siempre sobre la superficie, sin hundirse ni flotar.
            assert abs(nido.surface_distance(p.pos)) < 0.5
        assert travelled * sign > math.tau      # vuelta completa


def test_up_vector_follows_surface_normal(world):
    nido = world.by_name["NIDO"]
    p = Player()
    p.spawn_on(nido, 0.3)
    step(world, p, InputState(right=True), int(3 / DT))
    n = nido.surface_normal(p.local_angle)
    assert p.up.dot(n) > 0.97


def test_jump_and_fall_back_by_radial_gravity(world):
    for name in ("NIDO", "CENIZA", "PERLA", "GLACIAR"):
        planet = world.by_name[name]
        # Saltar en vertical desde el punto más alejado de los vecinos.
        others = [q for q in world.planets if q is not planet]
        far = min(others, key=lambda q: (q.center - planet.center).length())
        away = math.atan2(planet.center.y - far.center.y, planet.center.x - far.center.x)
        p = Player()
        p.spawn_on(planet, away - planet.spin_angle)
        step(world, p, InputState(jump_pressed=True, jump_held=True))
        assert not p.grounded
        peak = 0.0
        for _ in range(int(5 / DT)):
            step(world, p, InputState(jump_held=True))
            peak = max(peak, planet.surface_distance(p.pos))
            if p.grounded:
                break
        assert p.grounded and p.planet is planet, name
        assert 25 < peak < 120, (name, peak)


def test_jump_keeps_inertia(world):
    nido = world.by_name["NIDO"]
    p = Player()
    p.spawn_on(nido, -math.pi / 2)
    step(world, p, InputState(right=True), int(1.5 / DT))
    step(world, p, InputState(right=False, jump_pressed=True, jump_held=True))
    before = p.local_angle
    step(world, p, InputState(jump_held=True), int(0.3 / DT))
    # Sin pulsar dirección, sigue avanzando en el aire gracias a la inercia.
    assert wrap(nido.local_angle_of(p.pos) - before) > 0.15


def test_hop_to_neighbour_planet(world):
    nido = world.by_name["NIDO"]
    target = world.by_name["ÁMBAR"]
    towards = math.atan2(target.center.y - nido.center.y, target.center.x - nido.center.x)
    landed = None
    for offset in [x * 0.05 for x in range(-12, 3)]:
        p = Player()
        p.spawn_on(nido, towards + offset - 0.25)
        step(world, p, InputState(right=True), 30)
        step(world, p, InputState(right=True, jump_pressed=True, jump_held=True))
        for _ in range(int(6 / DT)):
            step(world, p, InputState(right=True, jump_held=True))
            if p.grounded:
                break
        if p.grounded and p.planet is target:
            landed = p
            break
    assert landed is not None
    assert abs(target.surface_distance(landed.pos)) < 0.5
    # Orientación alineada con el nuevo planeta tras unos instantes.
    step(world, landed, InputState(), 60)
    assert landed.up.dot(target.surface_normal(landed.local_angle)) > 0.95


@pytest.mark.parametrize("src,dst", [("BRASA", "PERLA"), ("NIDO", "LUMEN"), ("ÁMBAR", "CENIZA")])
def test_geysers_reach_their_target(world, src, dst):
    gy = next(g for g in world.geysers if g.planet.name == src)
    p = Player()
    p.spawn_on(gy.planet, gy.angle)
    gy.cooldown = 0
    assert gy.try_trigger(p)
    for _ in range(int(6 / DT)):
        step(world, p, InputState())
        if p.grounded:
            break
    assert p.grounded and p.planet.name == dst


def test_spinning_planet_carries_player(world):
    ceniza = world.by_name["CENIZA"]
    p = Player()
    p.spawn_on(ceniza, 0.0)
    a0 = math.atan2(p.pos.y - ceniza.center.y, p.pos.x - ceniza.center.x)
    step(world, p, InputState(), int(2 / DT))
    a1 = math.atan2(p.pos.y - ceniza.center.y, p.pos.x - ceniza.center.x)
    assert wrap(a1 - a0) == pytest.approx(ceniza.spin_speed * 2, abs=0.02)
    assert p.local_angle == pytest.approx(0.0, abs=1e-6)
