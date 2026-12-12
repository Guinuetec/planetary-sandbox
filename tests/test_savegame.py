"""Etapa 11: persistencia de la partida (nave, robot, descubrimientos)."""
import json
import math

import pygame
import pytest

import savegame
import storage
from input_state import InputState
from ship_designs import SHIPS

DT = 1 / 120


@pytest.fixture(scope="module")
def games():
    from game import Game
    from world import World
    made = []

    def make():
        g = Game(scale=1, world=World())
        made.append(g)
        return g
    yield make
    pygame.quit()


@pytest.fixture(scope="module")
def spare(games):
    """Una partida para probar restauraciones sin crear un mundo nuevo cada vez."""
    return games()


def _angle_gap(a, b):
    return abs((a - b + math.pi) % math.tau - math.pi)


def test_ship_player_and_discoveries_survive_restart(games):
    g = games()
    w = g.world
    titan, verdant = w.by_name["TITAN"], w.by_name["VERDANT"]
    # La nave posada en TITAN con medio depósito; el robot en VERDANT.
    ang = w.dry_angle_near(titan, 2.0)
    g.ship = w.add_ship(SHIPS[g.profile.active_ship], titan, ang)
    g.ship.fuel = g.ship.design.fuel * 0.4
    g.ship.facing = -1
    g.ship._place_landed()
    pa = w.dry_angle_near(verdant, 1.2)
    g.player.spawn_on(verdant, pa)
    for _ in range(40):
        g.step(DT, InputState())
    assert g.safe_spot is not None and g.safe_spot[0] is verdant
    planet, lm = next(iter(w.landmarks))
    lm.discovered = True
    w.discovered.add(lm.name)
    w.visited.update({"TITAN", "VERDANT"})
    assert g.save_profile()
    data = storage.load_json(savegame.FILE)
    assert data["ship"]["body"] == "TITAN" and data["player"]["body"] == "VERDANT"

    g2 = games()
    sh = g2.ship
    assert g2.restored["ship"] and g2.restored["player"]
    assert sh.landed and sh.planet is g2.world.by_name["TITAN"]
    assert _angle_gap(sh.angle, ang) < 0.06
    assert sh.fuel == pytest.approx(data["ship"]["fuel"], abs=0.01) and sh.fuel < sh.design.fuel
    assert sh.facing == -1
    assert g2.world.ships == [sh]
    assert g2.player.planet is g2.world.by_name["VERDANT"]
    assert _angle_gap(g2.player.local_angle, g.safe_spot[1]) < 0.25
    lm2 = next(l for _, l in g2.world.landmarks if l.name == lm.name)
    assert lm2.discovered and lm.name in g2.world.discovered
    assert {"TITAN", "VERDANT"} <= g2.world.visited
    info = g2.hud_info()
    assert info["discovered"] >= 1
    # La partida restaurada sigue funcionando: el robot camina y la nave despega.
    for _ in range(60):
        g2.step(DT, InputState(right=True))
    assert g2.player.planet is g2.world.by_name["VERDANT"]
    g2.frame(1 / 60)


def test_saving_in_flight_returns_ship_to_last_landing(spare):
    g = spare
    w = g.world
    sh = g.ship
    home_planet = sh.planet
    g.player.spawn_on(sh.planet, sh.angle - sh.facing * 18 / sh.planet.radius)
    for _ in range(30):
        g.step(DT, InputState())
    assert g.interact() == "board"
    g.close_ui()
    dest = w.by_name["TITAN"] if home_planet.name != "TITAN" else w.by_name["VERDANT"]
    sh.fuel = sh.design.fuel
    assert g.launch_ship(dest) == "ok"
    t = 0.0
    while g.ship.state != "cruise" and t < 30:
        g.step(DT, InputState())
        t += DT
    assert g.ship.state == "cruise" and g.boarded
    data = savegame.snapshot(g)
    assert data["boarded"] and data["ship"]["body"] == home_planet.name
    assert "player" not in data
    # Al cargar: la nave en su último aterrizaje y el robot fuera, a su lado.
    done = savegame.restore(g, json.loads(json.dumps(data)))
    assert done["ship"] and done["player"]
    assert g.ship.landed and g.ship.planet is home_planet and not g.boarded
    assert g.player.planet is home_planet
    assert (g.player.body_center - g.ship.door_pos()).length() < 80
    for _ in range(30):
        g.step(DT, InputState())
    assert g.near_ship()


@pytest.mark.parametrize("bad", [
    None, [], "x", {}, {"version": 99, "ship": {"body": "TITAN", "angle": 1.0}},
    {"version": 1, "ship": {"body": "NADA", "angle": 1.0}},
    {"version": 1, "ship": {"body": "SOL", "angle": 1.0, "design": "GORRION"}},
    {"version": 1, "ship": {"body": "NIMBUS", "angle": 1.0}},
    {"version": 1, "ship": {"body": "TITAN", "angle": "nan"}},
    {"version": 1, "ship": {"body": "TITAN", "angle": None}},
    {"version": 1, "ship": {"body": "TITAN", "angle": 1.0, "design": "OTRA"}},
    {"version": 1, "player": {"body": "TERRA", "angle": "inf"}, "discovered": "todo", "visited": 5},
    {"version": 1, "boarded": True, "ship": "roto"},
])
def test_damaged_save_is_ignored(spare, bad):
    ship, pos = spare.ship, spare.player.pos.copy()
    done = savegame.restore(spare, bad)
    assert not done["ship"] and not done["player"]
    assert spare.ship is ship and spare.player.pos == pos


def test_bad_fuel_and_facing_are_clamped(spare):
    g = spare
    key = g.profile.active_ship
    done = savegame.restore(g, {"version": 1, "ship": {"body": "TITAN", "angle": 1.0, "design": key,
                                                         "fuel": "lleno", "facing": 7}})
    assert done["ship"] and g.ship.fuel == g.ship.design.fuel and g.ship.facing == 1
    savegame.restore(g, {"version": 1, "ship": {"body": "TITAN", "angle": 1.0, "design": key, "fuel": -50}})
    assert g.ship.fuel == 0.0
    savegame.restore(g, {"version": 1, "ship": {"body": "TITAN", "angle": 1.0, "design": key, "fuel": 1e9}})
    assert g.ship.fuel == g.ship.design.fuel


def test_corrupt_file_starts_new_game(games):
    with open(storage.path(savegame.FILE), "w", encoding="utf-8") as fh:
        fh.write("{ esto no es json")
    g = games()
    assert not g.restored["ship"] and not g.restored["player"]
    assert g.player.planet is g.world.spawn_planet


def test_player_on_a_small_moon_is_saved(spare):
    g = spare
    w = g.world
    moon = next(b for b in w.planets if b.solid and b.large is None and b.kind != "star")
    g.boarded = False
    g.player.spawn_on(moon, 0.7)
    for _ in range(60):
        g.step(DT, InputState())
    assert g.player.grounded and g.player.planet is moon
    data = savegame.snapshot(g)
    assert data["player"]["body"] == moon.name
    g.player.spawn_on(w.spawn_planet, w.spawn_angle)
    assert savegame.restore(g, data)["player"]
    assert g.player.planet is moon
