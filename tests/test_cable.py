"""Etapa 15: cable de carga avanzado (tendido, carrete, tensión, carga según la longitud)."""
import math

import pygame
import pytest
from pygame.math import Vector2

import settings as S
import upgrades as U
from entities import ChargingPost
from input_state import InputState
from player import Player
from tether import angle_at, arc_at, circumference
from world import World

DT = 1 / 120


@pytest.fixture(scope="module")
def world():
    return World()


def step(world, p, inp=InputState(), n=1):
    for _ in range(n):
        world.update(DT)
        p.update(DT, inp, world)


def lv(**kw):
    return U.cable_stats(kw)


def flat_post(world, name="TERRA", near=1.0):
    """Un poste de carga en tierra seca (lejos de estaciones) para las pruebas."""
    planet = world.by_name[name]
    ang = world.dry_angle_near(planet, near)
    ch = ChargingPost(planet, ang)
    return ch


def test_arc_table_is_consistent(world):
    for name in ("TERRA", "FERRUM", "CANTO"):
        p = world.by_name[name]
        C = circumference(p)
        assert C >= math.tau * min(p._h) * 0.999
        for a in (0.1, 1.7, 3.9, -2.0, 7.5, 13.0):
            assert angle_at(p, arc_at(p, a)) == pytest.approx(a, abs=1e-6)
        assert arc_at(p, 1.0 + math.tau) - arc_at(p, 1.0) == pytest.approx(C)


def test_basic_charge_takes_about_ten_seconds(world):
    ch = flat_post(world)
    p = Player()
    p.spawn_on(ch.planet, ch.angle + 3 / ch.planet.radius)
    p.tether.connect(ch, p)
    p.battery.charge = 0.0
    t = 0.0
    while p.battery.fraction < 0.999 and t < 30:
        step(world, p)
        t += DT
    assert 8.5 <= t <= 12.0, t


def test_longer_cable_charges_slower_and_upgrades_help():
    base = lv()
    assert base.charge_rate(5) > base.charge_rate(40) > base.charge_rate(200)
    # Mejor conductor y mejor regulador: más energía con la misma longitud.
    assert lv(cable_eff=2).charge_rate(200) > base.charge_rate(200)
    assert lv(charge_eff=2).charge_rate(200) > base.charge_rate(200)
    # Cada cable mejor tiene un conductor mejor.
    rates = [lv(cable_len=k).charge_rate(400) for k in range(5)]
    assert rates == sorted(rates)
    # Con el cable extremo, al otro lado de un planeta sigue cargando más que el sol.
    best = lv(cable_len=4, cable_eff=3, charge_eff=3)
    assert best.charge_rate(3000) > S.SOLAR_RECHARGE * 3


@pytest.mark.parametrize("tier", range(5))
def test_each_cable_tier_reaches_its_length(world, tier):
    """Caminando sin parar, el robot queda retenido a la longitud del cable de ese nivel."""
    ch = flat_post(world, "TERRA", 2.0)
    p = Player()
    p.tether.set_stats(lv(cable_len=tier, cable_rel=3))
    p.spawn_on(ch.planet, ch.angle + 3 / ch.planet.radius)
    p.tether.connect(ch, p)
    L = U.CABLE_LENGTHS[tier]
    t, limit = 0.0, L / S.WALK_SPEED_SPRINT * 2.5 + 3
    while t < limit and not p.tether.at_limit:
        step(world, p, InputState(right=True, sprint=True))
        t += DT
    assert p.tether.connected and p.tether.at_limit
    step(world, p, InputState(right=True, sprint=True), 30)
    if p.tether.connected:
        assert p.tether.ground_length <= L + 0.5
        assert p.tether.deployed == pytest.approx(L)
        assert p.tether.stored == pytest.approx(0.0)


def test_extreme_cable_reaches_the_far_side_of_the_largest_planet(world):
    ferrum = world.by_name["FERRUM"]
    assert max(p.radius for p in world.planets if p.solid) == ferrum.radius
    ch = ChargingPost(ferrum, 0.5)
    p = Player()
    p.tether.set_stats(lv(cable_len=4, cable_rel=3, cable_eff=3, charge_eff=3))
    p.spawn_on(ferrum, 0.5)
    p.tether.connect(ch, p)
    # Se recorre la superficie en pasos cortos (como al caminar) hasta la cara opuesta.
    n = 3000
    for i in range(1, n + 1):
        a = 0.5 + math.pi * i / n
        p.local_angle = a % math.tau
        p.pos = ferrum.surface_point(p.local_angle)
        p.tether.update(DT, p, 0)
    assert p.tether.connected
    assert abs(p.tether.u - p.tether.u0) == pytest.approx(math.pi, abs=1e-3)
    assert p.tether.ground_length < U.CABLE_LENGTHS[4]
    for _ in range(int(1.2 / DT)):
        p.tether.update(DT, p, 0)
    assert p.tether.rate > S.SOLAR_RECHARGE * 3


def test_slack_reel_in_and_out(world):
    ch = flat_post(world, "TERRA", 2.6)
    p = Player()
    p.tether.set_stats(lv(cable_len=1))           # 140 u
    p.spawn_on(ch.planet, ch.angle + 3 / ch.planet.radius)
    p.tether.connect(ch, p)
    step(world, p, InputState(right=True), int(0.6 / DT))
    out = p.tether.deployed
    assert out > 40 and out == pytest.approx(p.tether.path_length, abs=1.0)     # el carrete suelta solo
    step(world, p, InputState(left=True), int(0.2 / DT))
    peak = p.tether.deployed            # la inercia aún suelta unos metros al frenar
    assert peak < out + 10
    step(world, p, InputState(left=True), int(0.2 / DT))
    assert p.tether.slack > 15 and p.tether.deployed == pytest.approx(peak, abs=0.5)  # volver deja holgura
    p.reel = -1                        # Game.step copia aquí la entrada Q/X
    step(world, p, InputState(), int(3.0 / DT))
    assert p.tether.slack < 0.5                                                  # recogida
    assert p.tether.stored == pytest.approx(140 - p.tether.deployed)
    d0 = p.tether.deployed
    p.reel = 1
    step(world, p, InputState(), int(0.5 / DT))
    assert p.tether.deployed == pytest.approx(min(140, d0 + 0.5 * p.tether.stats.reel_speed), abs=1.0)
    step(world, p, InputState(), int(10 / DT))
    assert p.tether.deployed == pytest.approx(140)                               # nunca más que el máximo


def test_unplugged_cable_retracts_and_boarding_stows(world):
    ch = flat_post(world, "TERRA", 3.2)
    p = Player()
    p.tether.set_stats(lv(cable_len=2, reel=1))   # 450 u, 80 u/s
    p.spawn_on(ch.planet, ch.angle + 3 / ch.planet.radius)
    p.tether.connect(ch, p)
    step(world, p, InputState(right=True, sprint=True), int(1.0 / DT))
    out = p.tether.deployed
    assert out > 100
    p.tether.disconnect()
    assert p.tether.phase == "retracting"
    step(world, p, InputState(), int(0.5 / DT))
    assert p.tether.deployed < out - 50
    assert p.cable.socket is p.tether.pin and not p.cable.show_plug      # el cable sigue por el suelo
    step(world, p, InputState(), int(5 / DT))
    assert p.tether.deployed == 0 and p.tether.phase == "idle"
    assert p.cable.socket is None                                         # cuelga libre otra vez
    p.tether.connect(ch, p)
    p.tether.stow()
    assert not p.tether.connected and p.tether.deployed == 0


def test_reliability_upgrade_holds_longer(world):
    def pop_time(rel):
        ch = flat_post(world, "TERRA", 4.0)
        p = Player()
        p.tether.set_stats(lv(cable_rel=rel))
        p.spawn_on(ch.planet, ch.angle + 3 / ch.planet.radius)
        p.tether.connect(ch, p)
        t = 0.0
        while t < 30:
            step(world, p, InputState(right=True, sprint=True))
            t += DT
            if not p.tether.connected:
                return t
        return t
    times = [pop_time(r) for r in range(4)]
    assert times == sorted(times) and times[3] > times[0] + 10


def test_leaving_the_planet_tears_the_cable(world):
    ch = flat_post(world, "TERRA", 4.6)
    p = Player()
    p.spawn_on(ch.planet, ch.angle + 3 / ch.planet.radius)
    p.tether.connect(ch, p)
    step(world, p, InputState(), 10)
    p.planet = None
    p.pos = ch.planet.center + (p.pos - ch.planet.center) * 3
    step(world, p, InputState(), 2)
    ev = [e for e in p.pop_events() if e[0] == "unplug"]
    assert ev and ev[0][1] == "away" and p.tether.deployed == 0


# ---------------------------------------------------------------------------
# Integración en el juego
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def game():
    from game import Game
    g = Game(scale=1)
    yield g
    pygame.quit()


def key(g, k, down=True):
    g.handle_event(pygame.event.Event(pygame.KEYDOWN if down else pygame.KEYUP, key=k, mod=0, unicode="",
                                      scancode=0))


def test_keyboard_hud_and_drawing(game):
    g = game
    g.profile.upgrades = {"cable_len": 2, "reel": 1}
    g.apply_upgrades()
    assert g.player.tether.max_length == U.CABLE_LENGTHS[2]
    ch = g.world.chargers[0]
    g.player.spawn_on(ch.planet, ch.angle + 3 / ch.planet.radius)
    g.step(DT, InputState())
    key(g, pygame.K_e)
    key(g, pygame.K_e, False)
    assert g.player.tether.connected
    info = g.hud_info()["cable"]
    assert info["phase"] == "connecting" and info["name"] == "CABLE DE LARGO ALCANCE"
    for _ in range(90):
        g.frame(1 / 60)
    assert g.hud_info()["cable"]["phase"] == "charging"
    # Caminar con D y luego volver deja holgura; Q (mantener) la recoge.
    key(g, pygame.K_d)
    for _ in range(60):
        g.frame(1 / 60)
    key(g, pygame.K_d, False)
    out = g.player.tether.deployed
    assert out > 60
    assert g.renderer.tether_drawn > 5
    key(g, pygame.K_a)
    for _ in range(30):
        g.frame(1 / 60)
    key(g, pygame.K_a, False)
    assert g.player.tether.slack > 10
    key(g, pygame.K_q)
    for _ in range(120):
        g.frame(1 / 60)
    key(g, pygame.K_q, False)
    assert g.player.tether.slack < 1.0
    # X suelta cable de más.
    d0 = g.player.tether.deployed
    key(g, pygame.K_x)
    for _ in range(30):
        g.frame(1 / 60)
    key(g, pygame.K_x, False)
    assert g.player.tether.deployed > d0 + 20
    # Desconectar con E: el HUD pasa a "recogiendo" hasta guardarlo todo.
    key(g, pygame.K_e)
    key(g, pygame.K_e, False)
    assert g.hud_info()["cable"]["phase"] == "retracting"
    for _ in range(600):
        g.frame(1 / 60)
    assert g.hud_info()["cable"] is None
    # Lejos (zoom pequeño) también se dibuja.
    g.player.spawn_on(ch.planet, ch.angle + 3 / ch.planet.radius)
    g.player.tether.connect(ch, g.player)
    g.camera.base_zoom = 0.1
    for _ in range(30):
        g.frame(1 / 60)
    g.camera.base_zoom = S.ZOOM_DEFAULT


def test_upgrades_persist_in_profile_and_cost_resources():
    from economy import Profile
    from ship_designs import SHIPS
    p = Profile()
    p.credits = 1000
    p.inventory.add("COBRE", 20)
    assert U.can_buy(p, "cable_len") == (True, "ok")
    assert U.buy(p, "cable_len") == "ok"
    assert p.upgrades["cable_len"] == 1 and p.credits == 1000 - 120 and p.inventory.count("COBRE") == 14
    assert U.buy(p, "cable_len") == "locked"                   # pide resistencia 1
    q = Profile.from_dict(p.to_dict(), SHIPS)
    assert q.upgrades == {"cable_len": 1}
    bad = Profile.from_dict({"upgrades": {"cable_len": 99, "nada": 3, "reel": "x"}}, SHIPS)
    assert bad.upgrades == {"cable_len": 4}
