"""Pruebas de minerales, inventario, economía, estaciones comerciales y su interfaz."""
import math

import pygame
import pytest

import settings as S
import storage
from economy import MINERALS, Inventory, Profile, buy_ship, sell, sell_all, sell_price, set_active_ship
from input_state import InputState
from ship_designs import SHIPS

DT = 1 / S.PHYSICS_HZ


def test_mineral_catalog_covers_required_kinds():
    keys = set(MINERALS)
    assert {"HIERRO", "COBRE", "TITANIO", "CUARZO", "XENOLITO", "OBSIDIANA", "HIELO AZUL"} <= keys
    for m in MINERALS.values():
        assert m.value > 0 and 0 <= m.rarity <= 3 and len(m.ramp) == 4
    # Lo raro vale más que lo común.
    assert MINERALS["XENOLITO"].value > MINERALS["TITANIO"].value > MINERALS["HIERRO"].value


def test_inventory_capacity_and_removal():
    inv = Inventory(capacity=10)
    assert inv.add("HIERRO", 4) == 4
    assert inv.add("COBRE", 10) == 6           # solo cabe hasta llenar
    assert inv.free == 0 and inv.add("HIERRO") == 0
    assert inv.remove("COBRE", 2) == 2 and inv.count("COBRE") == 4
    assert inv.remove("COBRE", 99) == 4 and "COBRE" not in inv.items
    assert inv.add("NO-EXISTE") == 0
    assert inv.value() == 4 * MINERALS["HIERRO"].value


class FakeStation:
    demand = {"HIERRO": 1.5, "COBRE": 0.5}


def test_selling_updates_credits_with_station_demand():
    p = Profile()
    p.inventory.add("HIERRO", 4)
    p.inventory.add("COBRE", 2)
    st = FakeStation()
    assert sell_price("HIERRO", st) == round(MINERALS["HIERRO"].value * 1.5)
    gain = sell(p, "HIERRO", 1, st)
    assert gain == sell_price("HIERRO", st) and p.credits == gain and p.inventory.count("HIERRO") == 3
    total = sell_all(p, st)
    assert p.inventory.count() == 0 and p.credits == gain + total and p.sold == 6
    assert sell(p, "HIERRO", 1, st) == 0


def test_buying_ships_requires_earned_credits():
    p = Profile()
    assert p.credits == S.START_CREDITS and p.owned_ships == [S.STARTER_SHIP]
    alc = SHIPS["ALCOTAN"]
    assert buy_ship(p, alc) == "funds" and "ALCOTAN" not in p.owned_ships
    p.credits = alc.price + 5
    assert buy_ship(p, alc) == "ok" and p.credits == 5 and "ALCOTAN" in p.owned_ships
    assert buy_ship(p, alc) == "owned"
    assert set_active_ship(p, "ALCOTAN") and p.active_ship == "ALCOTAN"
    assert not set_active_ship(p, "MULA")
    # Todos los diseños tienen estadísticas y las mejores naves cuestan créditos.
    for d in SHIPS.values():
        assert d.speed > 0 and d.fuel > 0 and d.cargo > 0
        assert d.price > 0 or d.key == S.STARTER_SHIP


def test_profile_roundtrip_and_persistence(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANETARY_SANDBOX_HOME", str(tmp_path))
    p = Profile(credits=321)
    p.inventory.add("JADE", 3)
    p.owned_ships.append("MULA")
    p.active_ship = "MULA"
    assert storage.save_json("profile.json", p.to_dict())
    q = Profile.from_dict(storage.load_json("profile.json"), SHIPS)
    assert q.credits == 321 and q.inventory.count("JADE") == 3 and q.active_ship == "MULA"
    # Datos corruptos o desconocidos se ignoran sin romper nada.
    r = Profile.from_dict({"credits": -5, "owned_ships": ["X"], "active_ship": "X", "inventory": {"Z": 3}}, SHIPS)
    assert r.credits == 0 and r.owned_ships == [S.STARTER_SHIP] and r.active_ship == S.STARTER_SHIP


# ---------------------------------------------------------------------------
# Integración con el mundo y el juego
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def game():
    from game import Game
    g = Game(scale=1)
    yield g
    pygame.quit()


def press(g, key, mod=0):
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod, unicode="", scancode=0))
    g.handle_event(pygame.event.Event(pygame.KEYUP, key=key, mod=mod, unicode="", scancode=0))


def test_every_solid_body_has_mineral_deposits(game):
    for p in game.world.planets:
        if p.solid:
            assert p.resources, p.name
            for r in p.resources:
                assert r.mineral in MINERALS and r.amount >= 1
        else:
            assert not p.resources


def test_stations_on_selected_planets_only(game):
    w = game.world
    names = {st.planet.name for st in w.stations}
    assert {"TERRA", "VERDANT", "TITAN"} <= names
    assert "IGNIS" not in names and "CRYON" not in names      # mundos remotos sin estación
    for st in w.stations:
        p = st.planet
        # Terreno allanado bajo la estación y la plataforma, en seco.
        hs = [p.height_at(st.angle + k / 20 * (st.HALF_WIDTH / p.radius)) for k in range(-20, 21)]
        assert max(hs) - min(hs) < 0.5, st.name
        assert not p.liquid_at(st.pad_angle)[1]
        assert st.charger in w.chargers


def test_collecting_deposits_fills_persistent_inventory(game):
    g = game
    terra = g.world.by_name["TERRA"]
    res = next(r for r in terra.resources if not r.collected)
    g.player.spawn_on(terra, res.angle)
    before = g.profile.inventory.count()
    g.step(DT, InputState())
    assert res.collected and g.profile.inventory.count() == before + res.amount
    assert res.respawn > 0
    # El inventario sobrevive a la muerte y a la reaparición.
    g.die("heat")
    for _ in range(int((S.DEATH_DELAY + 0.3) / DT)):
        g.step(DT, InputState())
    assert g.profile.inventory.count() == before + res.amount
    # El yacimiento vuelve a estar disponible con el tiempo.
    res.respawn = 0.01
    g.world.update(DT)
    g.world.update(DT)
    assert not res.collected


def test_full_inventory_refuses_deposits(game):
    g = game
    inv = g.profile.inventory
    saved = dict(inv.items)
    inv.items = {"HIERRO": inv.capacity}
    planet = g.world.by_name["VERDANT"]
    res = next(r for r in planet.resources if not r.collected)
    assert g.collect(planet, res) == 0 and not res.collected
    inv.items = saved


def test_station_terminal_ui_sell_and_buy_through_events(game):
    g = game
    st = g.world.stations[0]
    g.player.spawn_on(st.planet, st.terminal_angle)
    g.step(DT, InputState())
    assert "TERMINAL" in g.interaction_prompt()
    g.profile.inventory.items = {}
    g.profile.inventory.add("XENOLITO", 2)
    g.profile.inventory.add("HIERRO", 3)
    credits0 = g.profile.credits
    press(g, pygame.K_e)
    assert g.ui is not None and g.ui.station is st
    t0 = g.world.time
    g.frame(1 / 60)
    assert g.world.time == t0                           # la simulación se detiene con el panel
    press(g, pygame.K_RETURN)                           # vende 1 del mineral seleccionado (el más raro)
    assert g.profile.inventory.count("XENOLITO") == 1
    assert g.profile.credits == credits0 + sell_price("XENOLITO", st)
    press(g, pygame.K_v)                                # vende todo
    assert g.profile.inventory.count() == 0
    earned = g.profile.credits
    # Pestaña de naves: sin créditos suficientes no se compra.
    press(g, pygame.K_2)
    assert g.ui.tab == 1
    g.profile.credits = 10
    press(g, pygame.K_DOWN)                             # ALCOTÁN
    press(g, pygame.K_RETURN)
    assert "ALCOTAN" not in g.profile.owned_ships
    g.profile.credits = SHIPS["ALCOTAN"].price
    press(g, pygame.K_RETURN)
    assert "ALCOTAN" in g.profile.owned_ships and g.profile.active_ship == "ALCOTAN"
    assert g.profile.credits == 0
    assert g.profile.inventory.capacity == S.BACKPACK_CAPACITY + SHIPS["ALCOTAN"].cargo
    g.render(1.0)
    press(g, pygame.K_3)
    g.render(1.0)
    press(g, pygame.K_ESCAPE)
    assert g.ui is None
    assert earned > credits0
    # El perfil se guarda al cerrar el panel.
    data = storage.load_json("profile.json")
    assert data["active_ship"] == "ALCOTAN"
    set_active_ship(g.profile, S.STARTER_SHIP)
    g.on_active_ship_changed()


def test_mouse_clicks_work_in_ui(game):
    g = game
    st = g.world.stations[0]
    g.player.spawn_on(st.planet, st.terminal_angle)
    g.step(DT, InputState())
    g.interact()
    g.render(1.0)
    tab_rect = next(r for r, a in g.ui.hits if a == ("tab", 1))
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(tab_rect.centerx * g.scale,
                                                                            tab_rect.centery * g.scale)))
    assert g.ui.tab == 1
    g.render(1.0)
    close = next(r for r, a in g.ui.hits if a == ("close",))
    g.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(close.centerx * g.scale,
                                                                            close.centery * g.scale)))
    assert g.ui is None


def test_inventory_panel_opens_anywhere(game):
    g = game
    g.player.spawn_on(g.world.by_name["IGNIS"], 1.0)
    press(g, pygame.K_i)
    assert g.ui is not None and type(g.ui).__name__ == "InventoryUI"
    g.render(1.0)
    press(g, pygame.K_i)
    assert g.ui is None
    info = g.hud_info()
    assert "credits" in info and info["cargo_max"] == g.profile.inventory.capacity
