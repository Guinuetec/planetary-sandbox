"""Pruebas del gigante gaseoso: capas, presión, tormentas, descenso en nave,
estación flotante, HELIO-3 y exploración a pie."""
import math

import pygame
import pytest

import settings as S
from economy import MINERALS
from gasgiant import LAYERS, GasInterior, damage_rate, layer_at, pressure_at, temperature_at
from input_state import InputState
from ship_designs import SHIPS
from ships import Ship
from world import World

DT = 1 / S.PHYSICS_HZ


@pytest.fixture(scope="module")
def world():
    return World()


def test_layers_pressure_and_temperature_grow_with_depth():
    names = [ly.name for ly in LAYERS]
    assert len(names) >= 5 and len(set(names)) == len(names)
    assert any(ly.storms for ly in LAYERS)
    depths = [-100, 0, 100, 200, 300, 450, 600]
    p = [pressure_at(d) for d in depths]
    t = [temperature_at(d) for d in depths]
    assert all(a < b for a, b in zip(p, p[1:]))
    assert all(a <= b for a, b in zip(t, t[1:])) and t[-1] > t[1] + 1000
    assert layer_at(-50).key == "upper" and layer_at(200).storms and layer_at(9999).key == "metallic"
    assert pressure_at(0.0) == pytest.approx(1.0)


def test_damage_is_zero_above_rating_and_grows_below():
    assert damage_rate(150, 200) == 0.0
    a, b, c = damage_rate(230, 200), damage_rate(300, 200), damage_rate(400, 200)
    assert 0 < a < b < c
    assert damage_rate(S.GAS_CRUSH_DEPTH + 1, 9999) > 1e5      # hidrógeno metálico: letal
    assert SHIPS["NAUTILO"].depth_rating > SHIPS["GORRION"].depth_rating


def test_storms_strike_and_drift(world):
    gi = GasInterior(world.by_name["NIMBUS"], 5, pockets=0, storms=3)
    a0 = [s.angle for s in gi.storms]
    strikes = 0
    for _ in range(int(12 / DT)):
        gi.update(DT)
        strikes += sum(1 for e in gi.events if e[0] == "strike")
    assert strikes >= 3
    assert any(abs(s.angle - a) > 1e-3 for s, a in zip(gi.storms, a0))
    storm_layer = next(ly for ly in LAYERS if ly.storms)
    assert all(storm_layer.top <= s.depth <= storm_layer.bottom for s in gi.storms)
    # Un rayo daña lo que está cerca y no lo que está lejos.
    gi.events = [("strike", gi.point(1.0, 200))]
    assert gi.strike_damage(gi.point(1.0, 200)) == S.LIGHTNING_DAMAGE
    assert gi.strike_damage(gi.point(2.5, 200)) == 0.0


def test_helium_pockets_collect_and_respawn(world):
    gi = GasInterior(world.by_name["NIMBUS"], 8, pockets=10, storms=0)
    assert "HELIO-3" in MINERALS
    deep = max(gi.pockets, key=lambda p: p.depth)
    shallow = min(gi.pockets, key=lambda p: p.depth)
    assert deep.amount >= shallow.amount                 # más rico cuanto más hondo
    got = gi.collect(gi.pocket_pos(deep), 5)
    assert got >= deep.amount and not deep.available
    assert gi.collect(gi.pocket_pos(deep), 5) == 0
    for _ in range(int((S.GAS_POCKET_RESPAWN + 1) / 0.5)):
        gi.update(0.5)
    assert deep.available


def _dive_ship(world, design="GORRION"):
    terra = world.by_name["TERRA"]
    ship = Ship(SHIPS[design], terra, world.station_on(terra).pad_angle, world)
    nimbus = world.by_name["NIMBUS"]
    assert world.can_land(nimbus)
    assert ship.start_trip(world, nimbus) == "ok"
    t = 0.0
    while not ship.diving and t < 60:
        world.update(DT)
        ship.update(DT, world)
        t += DT
    return ship, nimbus


def test_trip_to_gas_giant_ends_in_dive_and_descent_controls(world):
    ship, nimbus = _dive_ship(world)
    assert ship.diving and ship.planet is nimbus and ship.depth < 0
    sky = world.sky_stations[0]
    # Llega sobre la estación flotante.
    assert abs((ship.angle - sky.angle + math.pi) % math.tau - math.pi) < 0.05
    d0 = ship.depth
    ship.dive_input = (0.0, 1.0)
    for _ in range(int(2 / DT)):
        world.update(DT)
        ship.update(DT, world)
    assert ship.depth > d0 + 150
    assert (ship.pos - nimbus.center).length() == pytest.approx(nimbus.radius - ship.depth, abs=0.5)
    ship.dive_input = (0.0, -1.0)
    for _ in range(int(1 / DT)):
        world.update(DT)
        ship.update(DT, world)
    d1 = ship.depth
    assert d1 < d0 + 150
    a0 = ship.angle
    ship.dive_input = (1.0, 0.0)
    for _ in range(int(1 / DT)):
        world.update(DT)
        ship.update(DT, world)
    assert ship.angle != pytest.approx(a0, abs=0.05)
    # Salir del descenso hacia otro planeta.
    ship.dive_input = (0.0, 0.0)
    verdant = world.by_name["VERDANT"]
    assert ship.start_trip(world, verdant) == "ok"
    t = 0.0
    while not (ship.landed and t > 1) and t < 90:
        world.update(DT)
        ship.update(DT, world)
        t += DT
    assert ship.landed and ship.planet is verdant


# ---------------------------------------------------------------------------
# Integración en el juego
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def game():
    from game import Game
    g = Game(scale=1)
    yield g
    pygame.quit()


def _to_nimbus(g):
    g.rescue_ship() if g.ship.diving else None
    g.boarded = True
    g.ship.fuel = g.ship.design.fuel
    assert g.launch_ship(g.world.by_name["NIMBUS"]) == "ok"
    t = 0.0
    while not g.ship.diving and t < 60:
        g.step(DT, InputState())
        t += DT
    assert g.ship.diving


def test_dock_at_floating_station_trades_and_refuels(game):
    from ui import StationUI
    g = game
    _to_nimbus(g)
    assert g.dive_status()["layer"] == "ALTA ATMÓSFERA"
    g.held.add(pygame.K_s)
    t = 0.0
    while g.nearest_sky_station() is None and t < 10:
        g.step(DT, InputState())
        t += DT
    g.held.clear()
    assert g.nearest_sky_station() is not None and "ATRACAR" in g.interaction_prompt()
    g.ship.fuel = 5
    g.profile.inventory.add("HELIO-3", 4)
    credits = g.profile.credits
    assert g.interact() == "dock"
    assert isinstance(g.ui, StationUI) and g.ship.fuel == g.ship.design.fuel
    g.ui.tab = 0
    g.ui.activate(mod_all=True) if hasattr(g.ui, "activate") else None
    g.close_ui()
    assert g.ship.docked is None
    assert g.profile.credits >= credits
    g.render(1.0)


def test_pressure_kills_and_ship_is_towed_home(game):
    g = game
    if not g.ship.diving:
        _to_nimbus(g)
    home = g.ship.home
    g.player.health.revive()
    g.held.add(pygame.K_s)
    t, hp_seen = 0.0, []
    while g.death_timer <= 0.0 and t < 30:
        g.step(DT, InputState())
        t += DT
        hp_seen.append(g.player.health.hp)
    g.held.clear()
    assert g.death_timer > 0.0 and g.player.health.last_cause == "pressure"
    # El daño fue progresivo (no instantáneo al entrar).
    assert t > 3.0
    g.render(1.0)
    for _ in range(int((S.DEATH_DELAY + 0.5) / DT)):
        g.step(DT, InputState())
    assert not g.boarded and g.ship.landed and (g.ship.planet, g.ship.angle) == home
    assert g.player.grounded and g.player.health.hp > 0


def test_helium_collected_from_ship(game):
    g = game
    _to_nimbus(g)
    gi = g.world.interiors["NIMBUS"]
    pk = min((p for p in gi.pockets if p.available), key=lambda p: p.depth)
    g.ship.angle, g.ship.depth = pk.angle, pk.depth
    before = g.profile.inventory.count("HELIO-3")
    g.profile.inventory.capacity = 999
    g.step(DT, InputState())
    assert g.profile.inventory.count("HELIO-3") > before
    g.rescue_ship()
    g.boarded = False
    g.respawn()


def test_on_foot_sink_take_damage_and_escape_with_jets(game):
    g = game
    p = g.player
    nim = g.world.by_name["NIMBUS"]
    g.boarded = False
    p.health.revive()
    p.pos = nim.center + nim.radial(2.0) * (nim.radius - 20)
    p.vel = nim.surface_velocity(p.pos)
    p.planet = None
    p.battery.recharge(1000)
    for _ in range(int(0.5 / DT)):
        g.step(DT, InputState())
    assert p.in_gas is nim and not p.grounded
    depth0 = nim.radius - (p.pos - nim.center).length()
    for _ in range(int(3 / DT)):
        g.step(DT, InputState())
    depth1 = nim.radius - (p.pos - nim.center).length()
    assert depth1 > depth0 + 20                               # se hunde (sin suelo)
    hp_info = g.dive_status()
    assert hp_info is not None and hp_info["rating"] == S.SUIT_DEPTH_RATING
    # Con los propulsores se sale de la atmósfera.
    g.step(DT, InputState(jump_pressed=True, jump_held=True))
    for _ in range(int(4 / DT)):
        g.step(DT, InputState(jump_held=True))
        if p.in_gas is None:
            break
    assert p.in_gas is None and g.death_timer <= 0.0


def test_on_foot_deep_fall_is_lethal(game):
    g = game
    p = g.player
    nim = g.world.by_name["NIMBUS"]
    p.health.revive()
    g.death_timer = 0.0
    p.pos = nim.center + nim.radial(2.0) * (nim.radius - 300)
    p.vel = nim.surface_velocity(p.pos)
    p.planet = None
    t = 0.0
    while g.death_timer <= 0.0 and t < 20:
        g.step(DT, InputState())
        t += DT
    assert g.death_timer > 0.0 and p.health.last_cause == "pressure"
    for _ in range(int((S.DEATH_DELAY + 0.5) / DT)):
        g.step(DT, InputState())
    assert p.grounded and p.in_gas is None
