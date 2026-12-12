"""Pruebas de las naves: despegue, crucero, aterrizaje, combustible, rutas y su integración en el juego."""
import dataclasses
import math

import pygame
import pytest

import settings as S
import system_config as C
from input_state import InputState
from player import Player
from ship_designs import SHIPS
from ships import Ship, plan_route
from world import World

DT = 1 / S.PHYSICS_HZ


@pytest.fixture(scope="module")
def world():
    return World()


def fly(world, ship, limit=120.0):
    """Simula hasta que la nave vuelva a estar posada; devuelve la secuencia de estados."""
    states = [ship.state]
    t = 0.0
    min_star = math.inf
    sun = world.by_name["SOL"]
    while t < limit:
        world.update(DT)
        ship.update(DT, world)
        t += DT
        min_star = min(min_star, (ship.pos - sun.center).length())
        if ship.state != states[-1]:
            states.append(ship.state)
        if ship.landed and len(states) > 1:
            break
    return states, t, min_star


def test_launchers_replaced_by_starting_ship(world):
    assert C.LAUNCHERS == [] and world.launchers == []
    ship = world.add_ship(SHIPS["GORRION"])
    terra = world.by_name["TERRA"]
    st = world.station_on(terra)
    assert ship.landed and ship.planet is terra and ship.angle == pytest.approx(st.pad_angle)
    # Posada sobre el terreno, con el tren desplegado.
    assert ship.gear == 1.0
    assert terra.surface_distance(ship.pos) == pytest.approx(ship.ride_height, abs=1.5)


def test_can_land_only_on_solid_bodies(world):
    assert not world.can_land(world.by_name["SOL"])
    for name in ("TERRA", "VERDANT", "TITAN", "CRYON", "IGNIS", "CENIZA"):
        assert world.can_land(world.by_name[name])


def test_trip_animates_takeoff_cruise_and_lands_on_station_pad(world):
    ship = Ship(SHIPS["GORRION"], world.by_name["TERRA"], world.station_on(world.by_name["TERRA"]).pad_angle, world)
    verdant = world.by_name["VERDANT"]
    st = world.station_on(verdant)
    fuel0 = ship.fuel
    cost = ship.trip_fuel(world, verdant)
    assert ship.start_trip(world, verdant, st) == "ok"
    assert ship.start_trip(world, verdant, st) == "busy"
    seen_gear = []
    events = []
    # Despegue: el tren se recoge y la nave sube.
    for _ in range(int(1.5 / DT)):
        world.update(DT)
        ship.update(DT, world)
        seen_gear.append(ship.gear)
    events += ship.pop_events()
    assert ship.state == "takeoff" and ship.gear == 0.0
    assert ship.planet.surface_distance(ship.pos) > ship.ride_height + 30
    states, t, _ = fly(world, ship)
    events += ship.pop_events()
    assert states == ["takeoff", "cruise", "landing", "landed"], states
    assert [e for e, _ in events] == ["takeoff", "cruise", "approach", "landed"]
    assert ship.planet is verdant and ship.angle == pytest.approx(st.pad_angle)
    assert ship.gear == 1.0 and ship.thrust == 0.0
    assert verdant.surface_distance(ship.pos) == pytest.approx(ship.ride_height, abs=1.5)
    used = fuel0 - ship.fuel
    # Repostar en plataforma ya ha empezado durante la última fracción de segundo: tolerancia amplia.
    assert used > 0 and used == pytest.approx(cost, rel=0.45), (used, cost)


def test_insufficient_fuel_is_refused(world):
    terra = world.by_name["TERRA"]
    ship = Ship(SHIPS["GORRION"], terra, 0.3, world)
    ship.fuel = 1.0
    assert ship.start_trip(world, world.by_name["CRYON"]) == "fuel"
    assert ship.landed and ship.planet is terra
    assert ship.start_trip(world, terra) == "same"
    # La llamada de emergencia (piloto automático gratuito) no depende del combustible.
    assert ship.start_trip(world, world.by_name["CRYON"], free=True) == "ok"


def test_refuel_at_station_pad_is_faster_than_solar(world):
    terra = world.by_name["TERRA"]
    st = world.station_on(terra)
    pad = Ship(SHIPS["MULA"], terra, st.pad_angle, world)
    field = Ship(SHIPS["MULA"], terra, st.pad_angle + math.pi, world)
    pad.fuel = field.fuel = 10.0
    for _ in range(int(2 / DT)):
        pad.update(DT, world)
        field.update(DT, world)
    assert pad.fuel == pytest.approx(10.0 + 2 * S.SHIP_PAD_REFUEL, rel=0.02)
    assert 10.0 < field.fuel < pad.fuel


def test_routes_avoid_star_heat(world):
    sun = world.by_name["SOL"]
    mains = [p for p in world.planets if p.kind == "planet"]
    crossings = 0
    for a in mains:
        for b in mains:
            if a is b:
                continue
            pts = [a.center] + [w for w in plan_route(world, a.center, b, a) if w is not None] + [b.center]
            straight = _seg_dist(a.center, b.center, sun.center)
            crossings += straight < sun.heat_radius
            for p, q in zip(pts, pts[1:]):
                assert _seg_dist(p, q, sun.center) >= sun.heat_radius, (a.name, b.name)
    assert crossings > 0          # la prueba cubre rutas que cruzarían el Sol en línea recta


def test_flight_past_the_sun_keeps_clear_of_heat(world):
    # Ignis y Cryon están casi a lados opuestos del Sol.
    ignis, cryon = world.by_name["IGNIS"], world.by_name["CRYON"]
    sun = world.by_name["SOL"]
    ship = Ship(SHIPS["ALCOTAN"], ignis, world.dry_angle_near(ignis, 0.0), world)
    assert ship.start_trip(world, cryon, free=True) == "ok"
    states, t, min_star = fly(world, ship, 150)
    assert ship.landed and ship.planet is cryon, states
    assert min_star > sun.heat_radius


def test_trip_to_moving_moon(world):
    terra = world.by_name["TERRA"]
    ship = Ship(SHIPS["GORRION"], terra, world.station_on(terra).pad_angle, world)
    moon = world.by_name["ÁMBAR"]
    assert ship.start_trip(world, moon) == "ok"
    states, t, _ = fly(world, ship)
    assert ship.landed and ship.planet is moon, states
    # Ya posada, sigue a la luna en su órbita.
    before = ship.pos - moon.center
    for _ in range(int(1 / DT)):
        world.update(DT)
        ship.update(DT, world)
    assert (ship.pos - moon.center - before).length() < 40


def test_legacy_launcher_mechanism_still_works():
    """La lanzadera (géiser dirigido) sigue funcionando aunque el sistema use naves."""
    specs = {s.name: s for s in C.BODIES}
    terra = dataclasses.replace(specs["TERRA"], center=(0.0, 0.0))
    verdant = dataclasses.replace(specs["VERDANT"], center=(3150.0, -650.0))
    w = World(specs=[terra, verdant], launchers=[("TERRA", "VERDANT", 900.0)], moon_geysers=[], shards={},
              chargers={}, stations=[])
    assert len(w.launchers) == 1
    lc = w.launchers[0]
    p = Player()
    p.spawn_on(lc.planet, lc.angle)
    for _ in range(60):
        w.update(DT)
        p.update(DT, InputState(), w)
    lc.cooldown = 0
    assert lc.try_trigger(p)
    for _ in range(int(25 / DT)):
        w.update(DT)
        p.update(DT, InputState(), w)
        if p.grounded:
            break
    assert p.grounded and p.planet is w.by_name["VERDANT"]


def _seg_dist(a, b, c):
    ab = b - a
    L2 = ab.length_squared()
    t = 0.0 if L2 < 1e-9 else max(0.0, min(1.0, (c - a).dot(ab) / L2))
    return (a + ab * t - c).length()


# ---------------------------------------------------------------------------
# Integración en el juego
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def game():
    from game import Game
    g = Game(scale=1)
    yield g
    pygame.quit()


def _walk_to_ship(g):
    sh = g.ship
    g.player.spawn_on(sh.planet, sh.angle - sh.facing * 18 / sh.planet.radius)
    for _ in range(30):
        g.step(DT, InputState())


def test_board_navigate_fly_and_disembark(game):
    g = game
    from ui import NavigationUI
    _walk_to_ship(g)
    assert g.near_ship() and "SUBIR" in g.interaction_prompt()
    assert g.interact() == "board"
    assert g.boarded and isinstance(g.ui, NavigationUI)
    names = [r[0].name for r in g.ui.rows()]
    assert "SOL" not in names and g.ship.planet.name not in names and "VERDANT" in names
    g.ui.sel = names.index("TITAN")
    g.ui.activate()
    assert g.ui.closed and g.ship.state == "takeoff"
    g.frame(1 / 60)
    assert g.ui is None
    t = 0.0
    hp = g.player.health.hp
    while g.boarded and t < 90:
        g.step(DT, InputState(right=True))      # sin control del robot mientras vuela
        t += DT
        if g.ship.state == "cruise":
            assert (g.player.pos - g.ship.pos).length() < 1e-6
            assert g.hud_info()["state"] == "space"
    titan = g.world.by_name["TITAN"]
    assert not g.boarded and g.ship.planet is titan
    assert g.player.grounded and g.player.planet is titan
    assert g.player.health.hp >= hp
    assert (g.player.body_center - g.ship.door_pos()).length() < 80
    # Subir de nuevo y bajar sin despegar.
    for _ in range(10):
        g.step(DT, InputState())
    _walk_to_ship(g)
    assert g.interact() == "board"
    g.close_ui()
    assert "BAJAR" in g.interaction_prompt()
    assert g.interact() == "disembark" and not g.boarded


def test_summon_ship_flies_to_player(game):
    g = game
    terra = g.world.by_name["TERRA"]
    g.boarded = False
    g.player.spawn_on(terra, g.world.dry_angle_near(terra, 1.0))
    for _ in range(30):
        g.step(DT, InputState())
    assert g.ship.planet is not terra
    assert g.summon_ship() == "ok"
    assert g.summon_ship() == "busy"
    t = 0.0
    while not g.ship.landed and t < 90:
        g.step(DT, InputState())
        t += DT
    assert g.ship.landed and g.ship.planet is terra
    assert not g.boarded
    gap = abs((g.ship.angle - g.player.local_angle + math.pi) % math.tau - math.pi) * terra.radius
    assert gap < 260, gap
    assert g.summon_ship() == "same"


def test_buying_a_ship_puts_it_on_the_station_pad(game):
    g = game
    from economy import buy_ship
    terra = g.world.by_name["TERRA"]
    st = g.world.station_on(terra)
    g.profile.credits = 5000
    assert buy_ship(g.profile, SHIPS["MULA"]) == "ok"
    from economy import set_active_ship
    assert set_active_ship(g.profile, "MULA")
    g.on_active_ship_changed(st)
    assert g.ship.design.key == "MULA" and g.ship.planet is terra
    assert g.ship.angle == pytest.approx(st.pad_angle)
    assert g.world.ships == [g.ship]
    assert g.profile.inventory.capacity == S.BACKPACK_CAPACITY + SHIPS["MULA"].cargo
    g.render(1.0)            # el dibujo de la nave y del HUD no falla
