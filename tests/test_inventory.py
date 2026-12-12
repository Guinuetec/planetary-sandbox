"""Etapa 16: barra rápida, inventario en rejilla, robot fijo, celdas de energía y árbol de mejoras."""
import json
import random

import pygame
import pytest

import items as IT
import storage
import upgrades as U
from economy import MINERALS, Profile
from input_state import InputState
from ship_designs import SHIPS

DT = 1 / 120


@pytest.fixture(scope="module")
def game():
    from game import Game
    g = Game(scale=1)
    yield g
    pygame.quit()


@pytest.fixture
def fresh(game):
    """El juego con un perfil nuevo y el robot en un sitio sin nada con lo que interactuar."""
    g = game
    if g.ui is not None:
        g.ui = None
    g.profile = Profile()
    g.apply_upgrades()
    g.player.spawn_on(g.world.by_name["IGNIS"], 1.0)
    g.step(DT, InputState())
    g.held.clear()
    return g


def press(g, key, mod=0):
    g.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod, unicode="", scancode=0))
    g.handle_event(pygame.event.Event(pygame.KEYUP, key=key, mod=mod, unicode="", scancode=0))


def mouse(g, kind, pos, button=1):
    pos = (pos[0] * g.scale, pos[1] * g.scale)
    if kind == pygame.MOUSEMOTION:
        g.handle_event(pygame.event.Event(kind, pos=pos, rel=(0, 0), buttons=(1, 0, 0)))
    else:
        g.handle_event(pygame.event.Event(kind, pos=pos, button=button))


# ---------------------------------------------------------------------------
# Modelo de huecos
# ---------------------------------------------------------------------------
def test_layout_and_sync():
    p = Profile()
    s = p.slots
    assert IT.HOTBAR == 5 and IT.GRID == 15 and len(s.slots) == 20
    assert s.slots[0] == IT.ROBOT and s.selected == 0
    p.inventory.add("COBRE", 4)
    p.inventory.add("JADE", 1)
    p.cells = 2
    s.sync(p)
    assert s.index_of(IT.CELL) == 1                       # lo que se usa va a la barra
    assert s.index_of("COBRE") >= IT.HOTBAR and s.index_of("JADE") >= IT.HOTBAR
    assert IT.quantity(p, "COBRE") == 4                   # un hueco por tipo con toda la pila
    p.inventory.remove("JADE", 1)
    p.cells = 0
    s.sync(p)
    assert s.index_of("JADE") is None and s.index_of(IT.CELL) is None
    assert s.slots.count(IT.ROBOT) == 1


def test_robot_can_never_be_lost():
    rng = random.Random(4)
    p = Profile()
    keys = list(MINERALS)
    for _ in range(3000):
        r = rng.random()
        if r < 0.5:
            p.slots.move(rng.randrange(20), rng.randrange(20))
        elif r < 0.7:
            p.inventory.add(rng.choice(keys), rng.randint(1, 5))
        elif r < 0.9:
            k = rng.choice(keys)
            p.inventory.remove(k, p.inventory.count(k))
        else:
            p.cells = rng.randint(0, IT.CELL_MAX)
        p.slots.sync(p)
        assert p.slots.slots.count(IT.ROBOT) == 1
        present = {k for k in p.slots.slots if k}
        assert present == {IT.ROBOT} | set(p.inventory.items) | ({IT.CELL} if p.cells else set())
    # Ni siquiera unos datos guardados sin robot lo pierden.
    q = Profile.from_dict({"slots": {"slots": ["COBRE"] * 20}, "inventory": {"COBRE": 3}}, SHIPS)
    assert q.slots.slots.count(IT.ROBOT) == 1 and q.slots.slots.count("COBRE") == 1


def test_slots_persist_and_survive_bad_data():
    p = Profile()
    p.inventory.add("HIERRO", 5)
    p.cells = 2
    p.slots.sync(p)
    p.slots.move(0, 13)
    p.slots.move(p.slots.index_of("HIERRO"), 3)
    p.slots.select(3)
    q = Profile.from_dict(json.loads(json.dumps(p.to_dict())), SHIPS)
    assert q.slots.slots == p.slots.slots and q.slots.selected == 3 and q.cells == 2
    for bad in ({"slots": "x"}, {"slots": {"slots": [1, None, {"a": 1}], "selected": "x"}, "cells": "mucho"},
                {"slots": {"slots": [], "selected": 99}, "cells": 999}):
        r = Profile.from_dict(bad, SHIPS)
        assert r.slots.slots.count(IT.ROBOT) == 1 and r.slots.selected == 0 and 0 <= r.cells <= IT.CELL_MAX


# ---------------------------------------------------------------------------
# Juego: barra rápida y uso
# ---------------------------------------------------------------------------
def test_hotbar_keys_select_and_draw(fresh):
    g = fresh
    g.profile.cells = 1
    g.profile.slots.sync(g.profile)
    for n in range(5):
        press(g, pygame.K_1 + n)
        assert g.profile.slots.selected == n
    press(g, pygame.K_2)
    assert g.profile.slots.selected_item == IT.CELL
    g.render(1.0)                                         # la barra se dibuja siempre, también sin ayuda
    g.hud.show_help = False
    g.render(1.0)
    g.hud.show_help = True


def test_use_energy_cell_from_hotbar(fresh):
    g = fresh
    g.profile.cells = 2
    g.profile.slots.sync(g.profile)
    press(g, pygame.K_1 + g.profile.slots.index_of(IT.CELL))
    g.player.battery.charge = 10
    press(g, pygame.K_z)
    assert g.player.battery.charge == pytest.approx(10 + IT.CELL_ENERGY) and g.profile.cells == 1
    g.player.battery.charge = g.player.battery.capacity
    press(g, pygame.K_z)
    assert g.profile.cells == 1                           # batería llena: no se gasta
    g.player.battery.charge = 0
    press(g, pygame.K_z)
    assert g.profile.cells == 0
    g.frame(1 / 60)
    assert g.profile.slots.index_of(IT.CELL) is None      # la celda gastada deja el hueco libre
    assert g.use_item(g.profile.slots.selected_item) == "none"
    press(g, pygame.K_1)                                  # robot: usar abre el árbol de mejoras
    press(g, pygame.K_z)
    assert type(g.ui).__name__ == "UpgradeTreeUI" and U.BRANCHES[g.ui.tab][0] == "robot"
    press(g, pygame.K_ESCAPE)
    assert g.ui is None


def test_e_opens_inventory_only_when_nothing_to_interact(fresh):
    g = fresh
    press(g, pygame.K_e)
    assert type(g.ui).__name__ == "InventoryUI"
    press(g, pygame.K_e)
    assert g.ui is None
    ch = g.world.chargers[0]
    g.player.spawn_on(ch.planet, ch.angle + 3 / ch.planet.radius)
    g.step(DT, InputState())
    press(g, pygame.K_e)
    assert g.ui is None and g.player.tether.connected     # junto a un poste, E sigue enchufando
    press(g, pygame.K_e)
    assert g.ui is None and not g.player.tether.connected
    press(g, pygame.K_TAB)
    assert type(g.ui).__name__ == "InventoryUI"
    press(g, pygame.K_ESCAPE)


# ---------------------------------------------------------------------------
# Panel de inventario
# ---------------------------------------------------------------------------
def test_drag_and_drop_with_mouse(fresh):
    g = fresh
    g.profile.inventory.add("COBRE", 7)
    g.profile.inventory.add("TITANIO", 2)
    press(g, pygame.K_i)
    ui = g.ui
    g.render(1.0)
    src = g.profile.slots.index_of("COBRE")
    a, b = ui.slot_rect(src).center, ui.slot_rect(2).center
    mouse(g, pygame.MOUSEBUTTONDOWN, a)
    mouse(g, pygame.MOUSEMOTION, (a[0] + 20, a[1] - 20))
    assert ui.drag == src
    g.render(1.0)                                         # dibuja el objeto en la mano
    mouse(g, pygame.MOUSEBUTTONUP, b)
    assert g.profile.slots.slots[2] == "COBRE" and g.profile.slots.slots[src] is None
    # Soltar sobre un hueco ocupado intercambia; el robot se mueve, pero no desaparece.
    mouse(g, pygame.MOUSEBUTTONDOWN, ui.slot_rect(0).center)
    mouse(g, pygame.MOUSEBUTTONUP, ui.slot_rect(2).center)
    assert g.profile.slots.slots[2] == IT.ROBOT and g.profile.slots.slots[0] == "COBRE"
    # Soltar fuera de la rejilla no cambia nada.
    before = list(g.profile.slots.slots)
    mouse(g, pygame.MOUSEBUTTONDOWN, ui.slot_rect(2).center)
    mouse(g, pygame.MOUSEBUTTONUP, (5, 5))
    assert g.profile.slots.slots == before
    press(g, pygame.K_ESCAPE)
    assert g.ui is None
    # El orden queda guardado en disco.
    g.save_profile()
    data = storage.load_json("profile.json")
    assert data["slots"]["slots"][2] == IT.ROBOT


def test_keyboard_pick_drop_and_send_to_hotbar(fresh):
    g = fresh
    g.profile.inventory.add("JADE", 3)
    press(g, pygame.K_i)
    ui = g.ui
    j = g.profile.slots.index_of("JADE")
    ui.cursor = 0
    for _ in range(j // 5):
        press(g, pygame.K_DOWN)
    for _ in range(j % 5):
        press(g, pygame.K_RIGHT)
    assert ui.cursor == j
    press(g, pygame.K_RETURN)
    assert ui.held == j
    g.render(1.0)
    press(g, pygame.K_UP)
    press(g, pygame.K_RETURN)
    assert g.profile.slots.slots[j - 5] == "JADE" and ui.held is None
    press(g, pygame.K_4)                                  # 1-5 manda el objeto a la barra
    assert g.profile.slots.slots[3] == "JADE"
    press(g, pygame.K_ESCAPE)


def test_upgrade_tree_buy_and_effects(fresh):
    g = fresh
    press(g, pygame.K_i)
    g.render(1.0)
    tree = next(r for r, a in g.ui.hits if a == ("tree",))
    mouse(g, pygame.MOUSEBUTTONDOWN, tree.center)
    ui = g.ui
    assert type(ui).__name__ == "UpgradeTreeUI"
    assert ui.tabs() == tuple(n for _, n in U.BRANCHES)
    g.render(1.0)
    # Sin recursos no compra.
    press(g, pygame.K_RETURN)
    assert g.profile.upgrades == {} and "INSUFICIENTES" in ui.msg
    # Con créditos y minerales, la batería sube y el robot lo nota al momento.
    g.profile.credits = 2000
    g.profile.inventory.add("COBRE", 10)
    cap0 = g.player.battery.capacity
    press(g, pygame.K_RETURN)
    assert g.profile.upgrades == {"battery": 1} and g.profile.credits == 2000 - 120
    assert g.player.battery.capacity > cap0
    # Bloqueada por requisitos: el cable de largo alcance pide resistencia 1.
    press(g, pygame.K_RIGHT)
    assert U.BRANCHES[ui.tab][0] == "cable"
    g.profile.inventory.add("HIERRO", 20)
    press(g, pygame.K_RETURN)                             # longitud 1 (extendido)
    assert g.profile.upgrades["cable_len"] == 1 and g.player.tether.max_length == U.CABLE_LENGTHS[1]
    press(g, pygame.K_RETURN)
    assert g.profile.upgrades["cable_len"] == 1 and "BLOQUEADA" in ui.msg
    g.render(1.0)
    # ESC vuelve al inventario y otra vez ESC cierra.
    press(g, pygame.K_ESCAPE)
    assert type(g.ui).__name__ == "InventoryUI"
    press(g, pygame.K_ESCAPE)
    assert g.ui is None
    assert storage.load_json("profile.json")["upgrades"]["battery"] == 1


def test_station_sells_energy_cells(fresh):
    g = fresh
    from ui import StationUI
    st = g.world.stations[0]
    g.player.spawn_on(st.planet, st.terminal_angle)
    g.step(DT, InputState())
    g.interact()
    assert isinstance(g.ui, StationUI)
    press(g, pygame.K_4)
    assert g.ui.tabs()[g.ui.tab] == "SUMINISTROS"
    g.render(1.0)
    press(g, pygame.K_RETURN)
    assert g.profile.cells == 0                           # sin créditos
    g.profile.credits = 1000
    press(g, pygame.K_RETURN)
    assert g.profile.cells == 1 and g.profile.credits == 1000 - IT.CELL_PRICE
    press(g, pygame.K_RETURN, pygame.KMOD_SHIFT)
    assert g.profile.cells == IT.CELL_MAX
    press(g, pygame.K_RETURN)
    assert g.profile.cells == IT.CELL_MAX
    press(g, pygame.K_ESCAPE)
    assert g.profile.slots.index_of(IT.CELL) is not None and IT.is_hotbar(g.profile.slots.index_of(IT.CELL))
