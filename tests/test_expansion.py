"""Pruebas de la ampliación espacial: órbitas, rocas, planetas grandes y exploración."""
import math
import time

import numpy as np
import pygame
import pytest
from pygame.math import Vector2

import settings as S
import system_config as C
from input_state import InputState
from orbital import orbital_elements
from planet import PlanetSpec
from player import Player
from rocks import FLYING, RESTING
from world import World

DT = 1 / S.PHYSICS_HZ
MAIN = ("TERRA", "IGNIS", "CRYON", "VERDANT", "TITAN")
OLD_MOONS = ("CENIZA", "ÁMBAR", "NIDO", "LUMEN", "GLACIAR", "BRASA", "PERLA")


def wrap(a):
    return (a + math.pi) % math.tau - math.pi


def mini(specs):
    """Sistema de prueba sin lanzaderas, géiseres ni fragmentos."""
    return World(specs=specs, launchers=[], moon_geysers=[], shards={})


def sol(**kw):
    base = dict(name="SOL", biome="moon", radius=60, orbital_g=200.0, soi_inner=3000, soi_outer=3500, seed=3)
    base.update(kw)
    return PlanetSpec(**base)


def liquid_middle(planet, kind):
    """Ángulo en el centro del tramo más largo de un líquido (1 agua, 2 lava)."""
    n = 1440
    flags = [planet.liquid_at(i / n * math.tau)[1] == kind for i in range(n)]
    best, best_len, start = None, 0, None
    for i in range(2 * n):
        if flags[i % n]:
            if start is None:
                start = i
            if i - start + 1 > best_len and i - start < n:
                best_len, best = i - start + 1, (start + i) / 2
        else:
            start = None
    return best / n * math.tau


def step(world, player, inp, n=1):
    for _ in range(n):
        world.update(DT)
        player.update(DT, inp, world)


@pytest.fixture(scope="module")
def world():
    return World()


# ---------------------------------------------------------------------------
# Física orbital
# ---------------------------------------------------------------------------
def rel_state(w, j, k):
    o = w.orbits
    return o.pos[j] - o.pos[k], o.vel[j] - o.vel[k]


def test_circular_orbit_is_stable():
    w = mini([sol(), PlanetSpec("LUNA", biome="moon", radius=10, orbital_g=10, parent="SOL",
                                orbit_radius=300, seed=4)])
    mu = w.by_name["SOL"].mu
    period = math.tau * math.sqrt(300 ** 3 / mu)
    radii, energies = [], []
    for _ in range(int(2 * period / DT)):
        w.update(DT)
        rp, rv = rel_state(w, 1, 0)
        r = float(np.hypot(*rp))
        radii.append(r)
        energies.append(0.5 * float(rv @ rv) - mu / r)
    assert max(radii) - min(radii) < 0.01 * 300          # radio constante (<1 %)
    assert abs(energies[-1] - energies[0]) < 1e-3 * abs(energies[0])
    assert not w.orbits.collision_events


def test_elliptical_orbit_matches_kepler():
    e, rp = 0.3, 250.0
    w = mini([sol(), PlanetSpec("LUNA", biome="moon", radius=10, orbital_g=10, parent="SOL",
                                orbit_radius=rp, eccentricity=e, seed=4)])
    mu = w.by_name["SOL"].mu
    a = rp / (1 - e)
    period = math.tau * math.sqrt(a ** 3 / mu)
    radii, energies = [], []
    for i in range(int(2.05 * period / DT)):
        w.update(DT)
        p, v = rel_state(w, 1, 0)
        r = float(np.hypot(*p))
        radii.append(r)
        energies.append(0.5 * float(v @ v) - mu / r)
    ra = rp * (1 + e) / (1 - e)
    assert min(radii) == pytest.approx(rp, rel=0.01)
    assert max(radii) == pytest.approx(ra, rel=0.01)
    assert abs(energies[-1] - energies[0]) < 2e-3 * abs(energies[0])
    # Tiempo entre dos apoastros consecutivos = periodo de Kepler (la órbita se cierra).
    rr = np.array(radii)
    peaks = [i for i in range(1, len(rr) - 1) if rr[i] >= rr[i - 1] and rr[i] > rr[i + 1]]
    assert len(peaks) == 2
    assert (peaks[1] - peaks[0]) * DT == pytest.approx(period, rel=0.01)


def test_moon_orbits_emerge_from_simulation(world):
    """Las lunas no están animadas: su posición sale de integrar la gravedad."""
    w = World()
    terra, ceniza = w.by_name["TERRA"], w.by_name["CENIZA"]
    start = Vector2(ceniza.center)
    w.update(DT)
    # El desplazamiento es velocidad*dt (+ aceleración), como en una integración.
    assert (ceniza.center - start).length() == pytest.approx(ceniza.velocity.length() * DT, rel=0.01)
    a = w.orbits.body_acc(w.orbits.pos)[ceniza.index]
    to_terra = (terra.center - ceniza.center).normalize()
    assert Vector2(float(a[0]), float(a[1])).normalize().dot(to_terra) > 0.99
    for _ in range(int(120 / DT)):
        w.update(DT)
    # Todas las lunas siguen ligadas a su planeta tras 2 minutos.
    for p in w.planets:
        if p.spec.parent:
            par = w.by_name[p.spec.parent]
            el = orbital_elements(*rel_state(w, p.index, par.index), par.mu)
            assert el["energy"] < 0 and el["apoapsis"] < par.soi_outer, p.name
    assert not w.orbits.collision_events


def test_gravitational_capture_by_atmosphere():
    w = mini([sol(atm_height=60, atm_density=1.2)])
    b = w.by_name["SOL"]
    mu = b.mu
    r0, rpe, vinf = 900.0, b.max_radius + 18.0, 12.0
    v0 = math.sqrt(2 * mu / r0 + vinf ** 2)
    vp = math.sqrt(2 * mu / rpe + vinf ** 2)
    vt = rpe * vp / r0
    vr = -math.sqrt(v0 ** 2 - vt ** 2)
    k = w.rocks.spawn((r0, 0.0), (vr, vt), w.orbits)
    el0 = orbital_elements(w.rocks.pos[k], w.rocks.vel[k], mu)
    assert el0["energy"] > 0                          # llega en trayectoria abierta
    events = []
    for _ in range(int(30 / DT)):
        w.update(DT)
        events += [e[0] for e in w.rocks.events]
        w.rocks.events.clear()
        if "capture" in events:
            break
    assert "capture" in events
    el = orbital_elements(w.rocks.pos[k], w.rocks.vel[k], mu)
    assert el["energy"] < 0 and w.rocks.status[k] == "EN ÓRBITA DE SOL"


def test_escape_trajectory():
    w = mini([sol()])
    b = w.by_name["SOL"]
    top = b.surface_point(-math.pi / 2, 3.0)
    vesc = math.sqrt(2 * b.mu / (top - b.center).length())
    k = w.rocks.spawn((top.x, top.y), (0.0, -1.3 * vesc), w.orbits)
    for _ in range(int(25 / DT)):
        w.update(DT)
    assert w.rocks.state[k] == FLYING
    el = orbital_elements(w.rocks.pos[k], w.rocks.vel[k], b.mu)
    assert el["energy"] > 0 and el["r"] > 1500
    assert w.rocks.status[k].startswith("ESCAPANDO")


def test_moon_planet_collision_conserves_momentum():
    # Mismo radio de influencia en ambos cuerpos: la gravedad mutua es simétrica.
    w = mini([sol(fixed=False), PlanetSpec("LUNA", biome="moon", radius=20, orbital_g=60, seed=9,
                                           center=(400.0, 0.0), fixed=False, soi_inner=3000, soi_outer=3500)])
    o = w.orbits
    o.vel[0] = (20.0, 0.0)
    o.vel[1] = (-120.0, 15.0)
    m0 = o.momentum().copy()
    hit = False
    for _ in range(int(8 / DT)):
        w.update(DT)
        if o.collision_events:
            hit = True
        d = float(np.hypot(*(o.pos[1] - o.pos[0])))
        assert d > o.radius[0] + o.radius[1] - 1.5        # no se interpenetran
    assert hit
    assert np.allclose(o.momentum(), m0, rtol=1e-6, atol=1e-3)


def test_moon_cannot_sink_into_fixed_planet():
    w = mini([sol(), PlanetSpec("LUNA", biome="moon", radius=15, orbital_g=40, seed=9, center=(0.0, -260.0),
                                fixed=False)])
    w.orbits.vel[1] = (0.0, 60.0)
    for _ in range(int(10 / DT)):
        w.update(DT)
        d = float(np.hypot(*w.orbits.pos[1]))
        assert d > w.orbits.radius[0] + w.orbits.radius[1] - 1.5
    assert w.orbits.collision_events


def test_moon_moon_interaction_changes_orbit():
    """Dos lunas pesadas cercanas se perturban mutuamente (gravedad entre cuerpos)."""
    specs = [sol(radius=80, orbital_g=300),
             PlanetSpec("A", biome="moon", radius=20, mass=4e5, parent="SOL", orbit_radius=400, seed=5),
             PlanetSpec("B", biome="moon", radius=20, mass=4e5, parent="SOL", orbit_radius=470, orbit_phase=0.3,
                        seed=6)]
    alone = [specs[0], PlanetSpec("A", biome="moon", radius=20, mass=4e5, parent="SOL", orbit_radius=400, seed=5)]
    w2, w1 = mini(specs), mini(alone)
    for _ in range(int(10 / DT)):
        w2.update(DT)
        w1.update(DT)
    assert np.hypot(*(w2.orbits.pos[1] - w1.orbits.pos[1])) > 5.0


# ---------------------------------------------------------------------------
# Rocas
# ---------------------------------------------------------------------------
def test_rock_orbits_planet(world):
    w = World()
    terra = w.by_name["TERRA"]
    r = 760.0
    ang = math.atan2(-(w.by_name["ÁMBAR"].center - terra.center).y, -(w.by_name["ÁMBAR"].center - terra.center).x)
    pos = terra.center + Vector2(math.cos(ang), math.sin(ang)) * r
    v = math.sqrt(terra.mu / r)
    vel = Vector2(-math.sin(ang), math.cos(ang)) * v
    k = w.rocks.spawn((pos.x, pos.y), (vel.x, vel.y), w.orbits)
    period = math.tau * r / v
    for _ in range(int(1.1 * period / DT)):
        w.update(DT)
    assert w.rocks.state[k] == FLYING
    assert w.rocks.status[k] == "EN ÓRBITA DE TERRA"


def test_rock_orbits_moon():
    w = World()
    amb = w.by_name["ÁMBAR"]
    r = 105.0
    pos = amb.center + Vector2(r, 0)
    vel = amb.velocity + Vector2(0, math.sqrt(amb.mu / r))
    k = w.rocks.spawn((pos.x, pos.y), (vel.x, vel.y), w.orbits)
    period = math.tau * r / math.sqrt(amb.mu / r)
    for _ in range(int(1.2 * period / DT)):
        w.update(DT)
    assert w.rocks.state[k] == FLYING
    assert w.rocks.status[k] == "EN ÓRBITA DE ÁMBAR"


def jump_to_apex(w, p, planet):
    step(w, p, InputState(jump_pressed=True, jump_held=True))
    for _ in range(int(1.5 / DT)):
        step(w, p, InputState(jump_held=True))
        if (p.vel - planet.surface_velocity(p.pos)).dot(p.up) <= 0:
            break


def test_rock_thrown_from_mountain_jump_orbits_terra():
    """Mecánica de juego: desde lo alto de un salto en Pico Alba, lanzamiento horizontal."""
    w = World()
    terra = w.by_name["TERRA"]
    peak = int(np.argmax(terra.heights)) / len(terra.heights) * math.tau
    p = Player()
    p.spawn_on(terra, peak)
    jump_to_apex(w, p, terra)
    assert (p.pos - terra.center).length() > terra.max_radius + 30
    k = w.throw_rock(p.pos + p.up * 8, p.vel + p.right * 245)
    for _ in range(int(20 / DT)):
        w.update(DT)
    assert w.rocks.state[k] == FLYING and w.rocks.status[k] == "EN ÓRBITA DE TERRA"


def test_rock_thrown_from_moon_jump_orbits_moon():
    w = World()
    nido = w.by_name["NIDO"]
    p = Player()
    p.spawn_on(nido, 0.5)
    jump_to_apex(w, p, nido)
    k = w.throw_rock(p.pos, p.vel + p.right * 150)
    for _ in range(int(15 / DT)):
        w.update(DT)
    assert w.rocks.state[k] == FLYING and w.rocks.status[k] == "EN ÓRBITA DE NIDO"


def test_rock_crashes_and_rests_or_shatters(world):
    w = World()
    terra = w.by_name["TERRA"]
    ang = w.spawn_angle
    slow = terra.surface_point(ang, 30)
    fast = terra.surface_point(ang + 0.2, 30)
    k1 = w.rocks.spawn((slow.x, slow.y), (0.0, 0.0), w.orbits)
    n = terra.surface_normal(ang + 0.2)
    k2 = w.rocks.spawn((fast.x, fast.y), (-n.x * 400, -n.y * 400), w.orbits)
    kinds = []
    for _ in range(int(2 / DT)):
        w.update(DT)
        kinds += [e[0] for e in w.rocks.events]
        w.rocks.events.clear()
    assert w.rocks.state[k1] == RESTING
    assert "shatter" in kinds and w.rocks.state[k2] != FLYING
    # La roca posada se queda sobre la superficie.
    assert abs(terra.surface_distance(Vector2(*w.rocks.pos[k1])) - w.rocks.size[k1] * 0.6) < 1.0


def test_rock_deflected_by_moon_gravity():
    """Una roca que pasa cerca de una luna se desvía respecto a la misma roca sin la luna."""
    s = sol(radius=40, orbital_g=10, soi_inner=200, soi_outer=260)
    moon = PlanetSpec("LUNA", biome="moon", radius=30, mass=3e5, seed=7, center=(0.0, -900.0), fixed=True,
                      soi_inner=600, soi_outer=700)
    with_moon, without = mini([s, moon]), mini([s])
    for w in (with_moon, without):
        w.rocks.spawn((-500.0, -800.0), (150.0, 0.0), w.orbits)
        for _ in range(int(4 / DT)):
            w.update(DT)
    d = np.hypot(*(with_moon.rocks.pos[0] - without.rocks.pos[0]))
    assert d > 20


def test_multiple_rocks_and_capacity():
    w = World(max_rocks=12)
    terra = w.by_name["TERRA"]
    for i in range(12):
        p = terra.surface_point(i * 0.3, 200)
        w.rocks.spawn((p.x, p.y), (10.0 * i, 0.0), w.orbits)
    assert w.rocks.count() == 12
    for _ in range(30):
        w.update(DT)
    assert w.rocks.count(FLYING) == 12            # todas existen y se simulan a la vez
    # Superar la capacidad recicla la roca más antigua sin crear objetos nuevos.
    for i in range(5):
        p = terra.surface_point(i * 0.3, 260)
        w.rocks.spawn((p.x, p.y), (0.0, 0.0), w.orbits)
    assert w.rocks.count() == 12 and w.rocks.stats["thrown"] == 17


def test_rocks_in_lava_water_and_gas():
    w = World()
    ignis, terra, nimbus = w.by_name["IGNIS"], w.by_name["TERRA"], w.by_name["NIMBUS"]
    lava_a = liquid_middle(ignis, 2)
    sea_a = liquid_middle(terra, 1)
    for planet, ang in ((ignis, lava_a), (terra, sea_a), (nimbus, 0.0)):
        p = planet.surface_point(ang, 40)
        w.rocks.spawn((p.x, p.y), (0.0, 0.0), w.orbits)
    kinds = []
    for _ in range(int(4 / DT)):
        w.update(DT)
        kinds += [e[0] for e in w.rocks.events]
        w.rocks.events.clear()
    assert "melt" in kinds and "splash" in kinds and "sink" in kinds


def test_performance_many_rocks_and_bodies():
    w = World()
    terra = w.by_name["TERRA"]
    for i in range(S.MAX_ROCKS):
        r = 700 + 4 * i
        a = i * 0.37
        pos = terra.center + Vector2(math.cos(a), math.sin(a)) * r
        vel = Vector2(-math.sin(a), math.cos(a)) * math.sqrt(terra.mu / r)
        w.rocks.spawn((pos.x, pos.y), (vel.x, vel.y), w.orbits)
    t0 = time.perf_counter()
    n = 240
    for _ in range(n):
        w.update(DT)
    per_step = (time.perf_counter() - t0) / n
    assert per_step < 0.004, per_step          # 2 s de juego con 48 rocas y 16 cuerpos

    specs = [sol(radius=120, orbital_g=300)]
    for i in range(40):
        specs.append(PlanetSpec(f"AST{i}", kind="asteroid", biome="asteroid", radius=6 + i % 4, orbital_g=5,
                                parent="SOL", orbit_radius=300 + 22 * i, orbit_phase=i * 0.8, seed=100 + i))
    big = mini(specs)
    t0 = time.perf_counter()
    for _ in range(n):
        big.update(DT)
    per_step = (time.perf_counter() - t0) / n
    assert per_step < 0.006, per_step          # 41 cuerpos con gravedad mutua


# ---------------------------------------------------------------------------
# Los cinco planetas principales
# ---------------------------------------------------------------------------
def test_five_main_planets_much_larger_than_moons(world):
    # Los cinco originales siguen ahí; los tres mundos exteriores se prueban en test_outer.py.
    mains = [p for p in world.planets if p.kind == "planet"]
    assert sorted(p.name for p in mains) == sorted(MAIN + ("SELENITA", "FERRUM", "UMBRA"))
    biggest_moon = max(world.by_name[m].radius for m in OLD_MOONS)
    for p in mains:
        assert p.radius >= 3 * biggest_moon, p.name
        assert p.large is not None
    rocky = {p.name: p.radius for p in mains if p.name in MAIN}
    assert max(rocky, key=rocky.get) == "TITAN"


def test_main_planets_have_distinct_identities(world):
    lw = {n: world.by_name[n].large for n in MAIN}
    assert lw["TERRA"].sea_kind == 1 and lw["VERDANT"].sea_kind == 1
    assert lw["IGNIS"].sea_kind == 2
    assert "ice" in lw["CRYON"].materials and (world.by_name["CRYON"].large.friction == 0).any()
    assert lw["TITAN"].sea_kind == 0
    # Titán: las montañas más altas y el cráter más profundo respecto a su radio nominal.
    relief = {n: (float(l.heights.max()) - world.by_name[n].radius, world.by_name[n].radius - float(l.heights.min()))
              for n, l in lw.items()}
    assert max(relief, key=lambda n: relief[n][0]) == "TITAN"
    assert max(relief, key=lambda n: relief[n][1]) == "TITAN"
    # Varias regiones/biomas por planeta, sin repetirse entre planetas.
    names = {n: set(l.region_names) for n, l in lw.items()}
    for n, s in names.items():
        assert len(s) >= 5, n
    for a in MAIN:
        for b in MAIN:
            if a < b:
                assert names[a] != names[b]
    for n, l in lw.items():
        assert len(l.landmarks) >= 2 and len(l.resources) >= 10 and len(l.decorations) > 80, n


def test_main_planets_look_different_from_afar(world):
    from camera import Camera
    from planet_render import PlanetRenderer
    pr = PlanetRenderer()
    canvas = pygame.Surface((S.CANVAS_W, S.CANVAS_H))
    means = {}
    for n in MAIN:
        p = world.by_name[n]
        cam = Camera(S.CANVAS_W, S.CANVAS_H)
        cam.rotate_with_player = False
        cam.pos = Vector2(p.center)
        cam.zoom = 150 / p.max_radius
        cam.rotation = 0.0
        cam._update_trig()
        canvas.fill((0, 0, 0))
        assert pr.draw_planet(canvas, p, cam, 0.0)
        arr = pygame.surfarray.array3d(canvas).astype(float)
        mask = arr.sum(axis=2) > 0
        means[n] = arr[mask].mean(axis=0)
    for a in MAIN:
        for b in MAIN:
            if a < b:
                assert np.linalg.norm(means[a] - means[b]) > 18, (a, b, means[a], means[b])


@pytest.mark.parametrize("name", MAIN)
def test_walk_full_circumference(world, name):
    planet = world.by_name[name]
    p = Player()
    p.spawn_on(planet, world.dry_angle_near(planet, 1.0))
    inp = InputState(right=True, sprint=True)
    total, last, t = 0.0, planet.local_angle_of(p.pos), 0.0
    while total < math.tau and t < 120:
        step(world, p, inp)
        if p.planet is not None:
            assert p.planet is planet
        a = planet.local_angle_of(p.pos)
        total += wrap(a - last)
        last = a
        t += DT
    assert total >= math.tau, (name, total)


@pytest.mark.parametrize("name", MAIN)
def test_radial_gravity_everywhere(world, name):
    planet = world.by_name[name]
    for k in range(72):
        a = k / 72 * math.tau
        pos = planet.surface_point(a, 12.0)
        g = world.field.sample(pos)
        assert g.dominant is planet
        assert g.vector.normalize().dot((planet.center - pos).normalize()) > 0.98, (name, k)


@pytest.mark.parametrize("name", MAIN)
def test_jump_lands_back_on_main_planet(name):
    w = World()
    planet = w.by_name[name]
    p = Player()
    p.spawn_on(planet, w.dry_angle_near(planet, 2.0))
    step(w, p, InputState(right=True), 20)
    step(w, p, InputState(right=True, jump_pressed=True, jump_held=True))
    assert not p.grounded
    for _ in range(int(3 / DT)):
        step(w, p, InputState(right=True, jump_held=True))
        if p.grounded:
            break
    assert p.grounded and p.planet is planet


def test_launchers_replaced_by_ships_but_geysers_remain():
    """Las naves sustituyen a las lanzaderas (el mecanismo se prueba en test_ships.py);
    los géiseres de las lunas siguen en su sitio."""
    w = World()
    assert w.launchers == []
    assert w.geysers and all(not hasattr(g, "target") for g in w.geysers)
    assert len(w.geysers) >= len(C.MOON_GEYSERS)


def test_water_lava_and_ice(world):
    terra, ignis, cryon = world.by_name["TERRA"], world.by_name["IGNIS"], world.by_name["CRYON"]
    # Agua: andar por el fondo es más lento y SALTAR da brazadas.
    sea = next(a / 1440 * math.tau for a in range(1440)
               if terra.liquid_at(a / 1440 * math.tau)[1] == 1
               and terra.liquid_at(a / 1440 * math.tau)[0] - terra.height_at(a / 1440 * math.tau) > 30)
    p = Player()
    p.spawn_on(terra, sea)
    step(world, p, InputState(right=True), 60)
    assert p.in_water and abs(p.ground_speed) <= S.WALK_SPEED * S.WATER_WALK_FACTOR + 1
    step(world, p, InputState(jump_pressed=True, jump_held=True))
    swims = 0
    for i in range(int(2 / DT)):
        step(world, p, InputState(jump_pressed=(i % 30 == 0), jump_held=True))
        swims += sum(1 for e in p.pop_events() if e[0] == "swim")
    assert swims >= 2
    # Lava: el jugador rebota y se emite el evento.
    lava = next(a / 720 * math.tau for a in range(720) if ignis.liquid_at(a / 720 * math.tau)[1] == 2)
    p = Player()
    p.spawn_on(ignis, lava)
    step(world, p, InputState(), 2)
    assert any(e[0] == "lava" for e in p.pop_events()) and not p.grounded
    # Hielo: al soltar la dirección se desliza mucho más que sobre nieve.
    ice = [a / 720 * math.tau for a in range(720) if cryon.friction_at(a / 720 * math.tau) == 0.0]
    snow = [a / 720 * math.tau for a in range(720) if cryon.friction_at(a / 720 * math.tau) == 1.0]
    slides = []
    for ang in (ice[len(ice) // 2], snow[len(snow) // 2]):
        p = Player()
        p.spawn_on(cryon, ang)
        p.ground_speed = S.WALK_SPEED
        a0 = p.local_angle
        step(world, p, InputState(), 60)
        slides.append(abs(wrap(p.local_angle - a0)) * cryon.radius)
    assert slides[0] > 3 * slides[1]


def test_gas_giant_has_no_surface():
    w = World()
    nimbus = w.by_name["NIMBUS"]
    p = Player()
    p.spawn_on(w.by_name["TERRA"], 0.0)
    p.launch(Vector2())
    p.pos = nimbus.surface_point(0.0, 20.0)
    kinds = []
    for _ in range(int(2 / DT)):
        step(w, p, InputState())
        kinds += [e[0] for e in p.pop_events()]
        if "gas_enter" in kinds:
            break
    # Sin superficie: se entra en la atmósfera (Etapa 6) y nunca se aterriza en ella.
    assert "gas_enter" in kinds and p.planet is not nimbus and p.in_gas is nimbus
    for _ in range(int(1 / DT)):
        step(w, p, InputState())
    assert not p.grounded and p.planet is not nimbus


def test_large_planet_geysers_launch(world):
    gys = [g for g in world.geysers if g.planet.kind == "planet" and not hasattr(g, "target")]
    assert gys
    g = gys[0]
    p = Player()
    p.spawn_on(g.planet, g.angle)
    g.cooldown = 0
    assert g.try_trigger(p)
    peak = 0.0
    for _ in range(int(0.8 / DT)):
        step(world, p, InputState())
        peak = max(peak, g.planet.surface_distance(p.pos))
    assert peak > 80


# ---------------------------------------------------------------------------
# Integración con la partida (eventos reales de pygame)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def game():
    from game import Game
    g = Game(scale=1)
    yield g
    pygame.quit()


def run(g, frames, dt=1 / 60):
    for _ in range(frames):
        for e in pygame.event.get():
            g.handle_event(e)
        g.frame(dt)


def post(kind, **kw):
    pygame.event.post(pygame.event.Event(kind, **kw))


def key(k, down=True):
    post(pygame.KEYDOWN if down else pygame.KEYUP, key=k, mod=0, unicode="", scancode=0)


def test_throw_rock_with_mouse(game):
    g = game
    run(g, 30)
    p = g.player
    assert p.grounded
    before = g.world.rocks.stats["thrown"]
    aim = g.camera.world_to_screen(p.pos + p.up * 60 + p.right * 60)
    post(pygame.MOUSEMOTION, pos=(int(aim.x), int(aim.y)), rel=(0, 0), buttons=(0, 0, 0))
    post(pygame.MOUSEBUTTONDOWN, pos=(int(aim.x), int(aim.y)), button=1)
    run(g, 40)
    assert g.charging and g.prediction is not None and len(g.prediction["points"]) > 10
    origin, vel = g.throw_state()
    pred = g.predictor.predict((origin.x, origin.y), (vel.x, vel.y), g.world.orbits, g.world.planets)
    post(pygame.MOUSEBUTTONUP, pos=(int(aim.x), int(aim.y)), button=1)
    run(g, 1)
    rocks = g.world.rocks
    assert rocks.stats["thrown"] == before + 1
    k = rocks.last
    # Velocidad del jugador + dirección·fuerza (menos lo que la gravedad cambió en el primer frame).
    assert (Vector2(*rocks.vel[k]) - vel).length() < 15
    rel = Vector2(*rocks.vel[k]) - p.vel
    assert rel.length() > S.THROW_MIN_SPEED          # fuerza de lanzamiento + velocidad del jugador
    assert rel.normalize().dot(p.up) > 0.3
    # La trayectoria real sigue la predicha.
    pts = pred["points"]
    n = min(len(pts) - 1, 30)
    for _ in range(n * 2 - 1):
        run(g, 1)
    if rocks.state[k] == FLYING:
        err = np.hypot(*(rocks.pos[k] - pts[n]))
        assert err < 25, err


def test_throw_rock_with_keyboard_and_orbit_view(game):
    g = game
    rocks = g.world.rocks
    before = rocks.stats["thrown"]
    key(pygame.K_o)
    key(pygame.K_f)
    key(pygame.K_w)
    run(g, 30)
    key(pygame.K_w, False)
    assert g.renderer.show_orbits and g.charging
    key(pygame.K_f, False)
    run(g, 30)
    assert rocks.stats["thrown"] == before + 1
    assert rocks.count() >= 2                        # varias rocas a la vez
    assert g.hud_info()["rocks"] == rocks.count()
    key(pygame.K_o)
    run(g, 2)
    assert not g.renderer.show_orbits


def test_camera_follows_curvature(game):
    g = game
    p = g.player
    p.spawn_on(g.world.spawn_planet, g.world.spawn_angle)
    a0 = p.local_angle
    key(pygame.K_d)
    run(g, 75)
    key(pygame.K_d, False)
    run(g, 90)
    assert abs(wrap(p.local_angle - a0)) > 0.2         # ha recorrido parte de la curvatura
    assert p.grounded
    target = g.camera._target_rotation(p.up_angle)
    assert abs(wrap(g.camera.rotation - target)) < 0.05
    # En pantalla, el "arriba" del jugador apunta hacia arriba.
    up = g.camera.world_vec_to_screen(p.up)
    assert up.normalize().y < -0.95


def test_resources_and_landmarks(game):
    g = game
    p = g.player
    p.spawn_on(g.world.spawn_planet, g.world.spawn_angle)
    planet = p.planet
    res = next(r for r in planet.large.resources if not r.collected)
    p.spawn_on(planet, res.angle)
    run(g, 2)
    name = planet.large.recipe.resource[0]
    assert res.collected and g.world.inventory.get(name, 0) >= 1
    lm = next(l for l in planet.large.landmarks if not l.discovered)
    p.spawn_on(planet, lm.angle + 30 / planet.radius)
    run(g, 2)
    assert lm.discovered and lm.name in g.world.discovered


def test_map_view_and_shards(game):
    g = game
    key(pygame.K_m)
    run(g, 120)
    assert g.camera.zoom < 0.2
    key(pygame.K_m)
    run(g, 2)
    assert not g.map_view
    s = next(s for s in g.world.shards if not s.collected and s.planet.kind == "planet")
    got = g.world.shards_collected
    g.player.spawn_on(s.planet, s.angle)
    g.player.launch(Vector2())
    g.player.pos = s.position(g.world.time) - g.player.up * (S.PLAYER_HEIGHT * 0.5)
    run(g, 1)
    assert g.world.shards_collected == got + 1
