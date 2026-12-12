"""Etapa 17: ranuras de partida, menú principal, pantalla completa y resolución."""
import json
import os
import shutil

import pygame
import pytest

import items as IT
import saveslots
import storage
from input_state import InputState

DT = 1 / 120


@pytest.fixture(autouse=True)
def clean_saves():
    shutil.rmtree(storage.path(saveslots.DIR), ignore_errors=True)
    for name in ("profile.json", "savegame.json"):
        try:
            os.remove(storage.path(name))
        except OSError:
            pass
    yield
    shutil.rmtree(storage.path(saveslots.DIR), ignore_errors=True)


def slot_data(name="X", credits=0, saved=1.0):
    meta = saveslots.new_meta(name)
    meta.update(saved=saved, credits=credits, planet="TERRA")
    return {"version": saveslots.VERSION, "meta": meta, "profile": {"credits": credits}, "game": {}}


def write_raw(i, text):
    os.makedirs(storage.path(saveslots.DIR), exist_ok=True)
    with open(storage.path(saveslots.file_name(i)), "w", encoding="utf-8") as fh:
        fh.write(text)


# ---------------------------------------------------------------------------
# Archivo de ranuras
# ---------------------------------------------------------------------------
def test_slot_files_list_latest_and_delete():
    assert [s.status for s in saveslots.list_slots()] == ["empty"] * saveslots.N_SLOTS
    assert saveslots.first_free() == 1 and saveslots.latest() is None
    assert saveslots.write(1, slot_data("A", 10, saved=100.0))
    assert saveslots.write(3, slot_data("B", 20, saved=200.0))
    assert saveslots.first_free() == 2
    assert saveslots.latest().index == 3 and saveslots.latest().name == "B"
    assert saveslots.read(1)["profile"]["credits"] == 10
    assert saveslots.delete(3) and saveslots.info(3).status == "empty"
    assert not saveslots.write(0, slot_data()) and not saveslots.write(saveslots.N_SLOTS + 1, slot_data())


def test_corrupt_newer_and_migrated_slots(monkeypatch):
    write_raw(1, "{esto no es json")
    write_raw(2, json.dumps({"version": saveslots.VERSION + 1, "meta": {}, "profile": {}, "game": {}}))
    write_raw(3, json.dumps({"version": saveslots.VERSION, "meta": "x", "profile": []}))
    write_raw(4, json.dumps({"version": saveslots.VERSION, "meta": {"name": 5, "playtime": -3, "saved": "ayer"},
                             "profile": {}, "game": {}}))
    st = {s.index: s.status for s in saveslots.list_slots()}
    assert st[1] == "corrupt" and st[2] == "newer" and st[3] == "corrupt" and st[4] == "ok"
    assert saveslots.read(1) is None and saveslots.read(2) is None
    m = saveslots.read(4)["meta"]
    assert m["playtime"] == 0.0 and m["saved"] == 0.0 and isinstance(m["name"], str)
    # Ni una ranura dañada se toma por libre: la partida nueva no la pisa.
    assert saveslots.first_free() == 5
    # Migraciones: una versión antigua pasa por MIGRATIONS hasta la actual.
    monkeypatch.setattr(saveslots, "VERSION", 2)
    monkeypatch.setitem(saveslots.MIGRATIONS, 1, lambda d: {**d, "profile": {**d["profile"], "credits": 77}})
    assert saveslots.read(4)["profile"]["credits"] == 77 and saveslots.read(4)["version"] == 2


def test_legacy_save_is_copied_once_and_kept():
    storage.save_json("profile.json", {"credits": 55})
    storage.save_json("savegame.json", {"version": 1, "ship": {"body": "TERRA", "angle": 1.0}})
    assert saveslots.import_legacy() == 1
    s = saveslots.info(1)
    assert s.loadable and s.meta["credits"] == 55 and s.name == "PARTIDA ANTERIOR"
    assert os.path.exists(storage.path("profile.json"))           # los archivos viejos no se borran
    saveslots.delete(1)
    assert saveslots.import_legacy() is None and saveslots.info(1).status == "empty"   # solo una vez


# ---------------------------------------------------------------------------
# Guardar y cargar una partida completa
# ---------------------------------------------------------------------------
def test_full_round_trip_through_a_slot():
    from game import Game
    g = Game(scale=1, slot=2, new_name="VIAJE LARGO")
    p = g.profile
    p.credits = 4321
    p.inventory.add("TITANIO", 6)
    p.cells = 3
    p.upgrades = {"battery": 2, "cable_len": 1, "cable_rel": 1}
    from ship_designs import SHIPS
    other = next(k for k in SHIPS if k != p.active_ship)
    p.owned_ships.append(other)
    g.apply_upgrades()
    p.slots.sync(p)
    p.slots.move(p.slots.index_of("TITANIO"), 4)
    p.slots.select(4)
    w = g.world
    terra = w.by_name["TERRA"]
    collected = [i for i, r in enumerate(terra.resources)][:3]
    for i in collected:
        terra.resources[i].collected, terra.resources[i].respawn = True, 200.0
    w.shards[0].collected = True
    w.discovered.add("X")
    w.visited.add("VERDANT")
    g.station_log = {w.stations[0].name: {"visits": 3, "sold": 450}}
    g.ship.fuel = g.ship.design.fuel * 0.4
    # Robot enchufado a un poste con cable tendido.
    ch = w.chargers[0]
    g.player.spawn_on(ch.planet, ch.angle + 3 / ch.planet.radius)
    g.step(DT, InputState())
    g.interact()
    for _ in range(int(0.5 / DT)):
        g.step(DT, InputState(right=True))
    g.player.battery.charge = 61.0
    g.player.health.hp = 47.0
    g.playtime = 1234.5
    w.time = 777.0
    pos_angle = g.player.local_angle
    deployed = g.player.tether.deployed
    assert g.player.tether.connected and deployed > 20
    assert g.save_profile()
    meta = saveslots.info(2).meta
    assert meta["name"] == "VIAJE LARGO" and meta["planet"] == ch.planet.name and meta["credits"] == 4321
    assert meta["playtime"] == pytest.approx(1234.5)

    h = Game(scale=1, slot=2)
    q = h.profile
    assert q.credits == 4321 and q.inventory.count("TITANIO") == 6 and q.cells == 3
    assert q.upgrades == {"battery": 2, "cable_len": 1, "cable_rel": 1}
    assert q.slots.slots[4] == "TITANIO" and q.slots.selected == 4
    assert q.owned_ships == p.owned_ships and q.active_ship == p.active_ship
    assert h.player.battery.capacity == g.player.battery.capacity and h.player.battery.charge == pytest.approx(61.0)
    assert h.player.health.hp == pytest.approx(47.0)
    assert h.player.planet.name == ch.planet.name and abs(h.player.local_angle - pos_angle) < 0.25
    assert h.player.tether.connected and h.player.tether.socket is h.world.chargers[0]
    assert h.player.tether.deployed == pytest.approx(deployed, abs=1.0)
    assert h.ship.fuel == pytest.approx(g.ship.fuel, abs=0.01) and h.ship.planet.name == g.ship.planet.name
    ht = h.world.by_name["TERRA"]
    assert all(ht.resources[i].collected and ht.resources[i].respawn == pytest.approx(200.0, abs=1.0) for i in collected)
    assert h.world.shards[0].collected and "VERDANT" in h.world.visited
    assert h.station_log == g.station_log and h.world.time == pytest.approx(777.0)
    assert h.playtime == pytest.approx(1234.5) and h.slot_meta["name"] == "VIAJE LARGO"
    # Seguir jugando suma tiempo; la pausa no.
    h.frame(0.05)
    h.paused = True
    h.frame(0.05)
    assert h.playtime == pytest.approx(1234.55, abs=1e-6)
    pygame.quit()


# ---------------------------------------------------------------------------
# Menú principal
# ---------------------------------------------------------------------------
@pytest.fixture
def menu():
    from menu import MainMenu
    m = MainMenu()
    m.update(1.0)
    yield m


def key(m, k, uni=""):
    m.handle_event(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode=uni, scancode=0))


def settle(m, n=40):
    for _ in range(n):
        m.update(1 / 60)
    m.draw()


def test_menu_new_game_never_overwrites(menu):
    m = menu
    saveslots.write(1, slot_data("PRIMERA"))
    m.refresh()
    m.draw()
    assert m.items_enabled() == [True, True, True, True, True]
    key(m, pygame.K_RETURN)                                  # NUEVA PARTIDA
    assert m.screen == "name" and m.name_slot == 2           # la primera ranura libre, no la 1
    for _ in range(12):
        key(m, pygame.K_BACKSPACE)
    for ch in "rumbo norte":
        key(m, 0, ch)
    settle(m, 2)
    key(m, pygame.K_RETURN)
    settle(m)
    assert m.result == ("new", 2, "RUMBO NORTE")


def test_menu_full_slots_require_confirmation(menu):
    m = menu
    for i in range(1, saveslots.N_SLOTS + 1):
        saveslots.write(i, slot_data(f"P{i}", saved=float(i)))
    m.refresh()
    key(m, pygame.K_RETURN)
    assert m.screen == "slots" and m.slot_mode == "new"
    key(m, pygame.K_RETURN)                                  # ranura 1 ocupada: pregunta
    assert m.screen == "confirm" and m.confirm[2] == 0       # NO por defecto
    m.draw()
    key(m, pygame.K_RETURN)                                  # NO
    assert m.screen == "slots" and m.result is None and saveslots.info(1).name == "P1"
    key(m, pygame.K_RETURN)
    key(m, pygame.K_RIGHT)
    key(m, pygame.K_RETURN)                                  # SÍ
    assert m.screen == "name" and m.name_slot == 1
    key(m, pygame.K_RETURN)
    settle(m)
    assert m.result == ("new", 1, "PARTIDA 1")
    assert saveslots.info(1).name == "P1"                    # el menú no borra: la partida nueva la escribe al empezar


def test_menu_continue_load_and_delete(menu):
    m = menu
    saveslots.write(2, slot_data("VIEJA", saved=10.0))
    saveslots.write(4, slot_data("NUEVA", saved=99.0))
    write_raw(5, "roto")
    m.refresh()
    key(m, pygame.K_DOWN)
    assert m.sel == 1
    key(m, pygame.K_RETURN)                                  # CONTINUAR = la más reciente
    settle(m)
    assert m.result == ("load", 4)
    m.result = m.leaving = None
    m.sel = 2
    key(m, pygame.K_RETURN)                                  # CARGAR
    assert m.screen == "slots" and m.slot_sel == 1           # empieza en la primera que se puede cargar
    m.draw()
    m.slot_sel = 4                                           # la dañada no se carga
    key(m, pygame.K_RETURN)
    assert m.leaving is None and "DAÑADA" in m.msg
    key(m, pygame.K_DELETE)                                  # pero se puede borrar, con confirmación
    key(m, pygame.K_s)
    assert saveslots.info(5).status == "empty"
    m.slot_sel = 1
    key(m, pygame.K_DELETE)
    key(m, pygame.K_ESCAPE)                                  # cancelar
    assert saveslots.info(2).loadable
    # Con el ratón (ventana a escala 2): clic para elegir, clic otra vez para cargar.
    m.options.scale = 2
    m.apply_options(True)
    assert m.window.get_size() == (1280, 720)
    m.draw()
    r = next(r for r, a in m.hits if a == ("slot", 3))
    for _ in range(2):
        m.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(r.centerx * 2, r.centery * 2)))
    settle(m)
    assert m.result == ("load", 4)


def test_menu_settings_and_fullscreen_persist(menu):
    import options as opt
    m = menu
    m.sel = 3
    key(m, pygame.K_RETURN)
    assert m.panel is not None
    m.draw()
    key(m, pygame.K_ESCAPE)
    assert m.panel is None
    before = m.options.fullscreen
    key(m, pygame.K_F11)
    assert m.window is not None
    if m.options.fullscreen == before:                      # el controlador puede no tener pantalla completa
        assert "NO DISPONIBLE" in m.msg
    assert opt.load()[0].fullscreen == m.options.fullscreen
    key(m, pygame.K_F11)
    m.options.fullscreen = False
    m.save_options()


def test_game_f11_and_resolution(tmp_path):
    from game import Game
    g = Game(scale=1)
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F11, mod=0, unicode="", scancode=0))
    import options as opt
    assert opt.load()[0].fullscreen == g.options.fullscreen
    g.options.fullscreen = False
    g.apply_options(window=True)
    for sc in (1, 2, 3):
        g.options.scale = sc
        g.apply_options(window=True)
        assert g.window.get_size() == (640 * sc, 360 * sc) and g.scale == sc
        g.render(1.0)
    # Pausa: M vuelve al menú solo si se lanzó desde él.
    g.paused = True
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_m, mod=0, unicode="", scancode=0))
    assert not g.exit_to_menu and g.running
    g.from_menu = True
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_m, mod=0, unicode="", scancode=0))
    assert g.exit_to_menu and not g.running
    g.options.scale = 1
    g.save_options()
    pygame.quit()


def test_robot_item_survives_slot_save(tmp_path):
    from economy import Profile
    from ship_designs import SHIPS
    p = Profile()
    p.slots.move(0, 17)
    data = slot_data()
    data["profile"] = p.to_dict()
    saveslots.write(1, data)
    q = Profile.from_dict(saveslots.read(1)["profile"], SHIPS)
    assert q.slots.slots[17] == IT.ROBOT and q.slots.slots.count(IT.ROBOT) == 1
