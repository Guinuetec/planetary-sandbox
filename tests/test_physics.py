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
    # Un planeta grande y su luna: el campo pasa de uno a otro sin saltos.
    a = world.by_name["VERDANT"]
    b = world.by_name["NIDO"]
    start = a.center + (b.center - a.center).normalize() * (a.max_radius + 2)
    end = b.center + (a.center - b.center).normalize() * (b.max_radius + 2)
    prev = None
    states = set()
    biggest, max_jump = 0.0, 0.0
    for i in range(201):
        p = start.lerp(end, i / 200)
        g = world.field.sample(p)
        states.add(g.state)
        biggest = max(biggest, g.magnitude)
        if prev is not None:
            # El vector cambia de forma continua (en el punto neutro su módulo pasa por ~0).
            max_jump = max(max_jump, (g.vector - prev).length())
        prev = g.vector
    assert max_jump < 0.08 * biggest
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


def test_jump_and_fall_back_by_radial_gravity():
    for name in ("NIDO", "CENIZA", "PERLA", "GLACIAR", "TERRA", "TITAN"):
        world = World()       # las lunas se mueven: cada caso parte de la configuración inicial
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


def test_hop_to_moon_passing_overhead():
    """Salto de Terra a Ceniza cuando la luna pasa por encima (mecánica de salto entre cuerpos)."""
    world = World()
    terra = world.by_name["TERRA"]
    ceniza = world.by_name["CENIZA"]
    hops = 0
    for trial in range(4):
        for _ in range(int(2.6 / DT)):
            world.update(DT)
        rel = ceniza.center - terra.center
        under = math.atan2(rel.y, rel.x) - terra.spin_angle + 0.05
        p = Player()
        p.spawn_on(terra, under)
        step(world, p, InputState(), 10)
        step(world, p, InputState(jump_pressed=True, jump_held=True))
        for _ in range(int(4 / DT)):
            step(world, p, InputState(jump_held=True))
            if p.grounded:
                break
        if p.grounded and p.planet is ceniza:
            hops += 1
            assert abs(ceniza.surface_distance(p.pos)) < 0.5
            step(world, p, InputState(), 60)
            assert p.up.dot(ceniza.surface_normal(p.local_angle)) > 0.95
    assert hops >= 2


def test_moon_geysers_still_launch(world):
    for gy in [g for g in world.geysers if not hasattr(g, "target") and g.planet.kind == "moon"]:
        p = Player()
        p.spawn_on(gy.planet, gy.angle)
        gy.cooldown = 0
        assert gy.try_trigger(p)
        peak = 0.0
        for _ in range(int(1.0 / DT)):
            step(world, p, InputState())
            peak = max(peak, gy.planet.surface_distance(p.pos))
        assert peak > 120, gy.planet.name


def test_spinning_planet_carries_player(world):
    ceniza = world.by_name["CENIZA"]
    p = Player()
    p.spawn_on(ceniza, 0.0)
    a0 = math.atan2(p.pos.y - ceniza.center.y, p.pos.x - ceniza.center.x)
    step(world, p, InputState(), int(2 / DT))
    a1 = math.atan2(p.pos.y - ceniza.center.y, p.pos.x - ceniza.center.x)
    assert wrap(a1 - a0) == pytest.approx(ceniza.spin_speed * 2, abs=0.02)
    assert p.local_angle == pytest.approx(0.0, abs=1e-6)
