"""Pruebas de los ajustes (Etapa 8): valores, guardado, aplicación real y menú."""
import os

import pygame
import pytest

import options as opt
import settings as S
import storage
from controls import Bindings


@pytest.fixture(autouse=True)
def clean_settings_file():
    p = storage.path(opt.FILE)
    if os.path.exists(p):
        os.remove(p)
    yield
    if os.path.exists(p):
        os.remove(p)


def key(k, mod=0):
    return pygame.event.Event(pygame.KEYDOWN, key=k, mod=mod, unicode="")


def test_options_from_bad_data_are_clamped_or_ignored():
    o = opt.Options.from_dict({"scale": 99, "master": 3.5, "music": "x", "gas_fx": -4, "fps_cap": 77,
                               "show_fps": 0, "belt_density": 9, "unknown": 1})
    assert o.scale == 4 and o.master == 1.0 and o.music == opt.Options().music
    assert o.gas_fx == 0 and o.fps_cap == S.FPS_CAP and o.show_fps is False and o.belt_density == 2
    assert opt.Options.from_dict(None) == opt.Options()
    assert opt.Options.from_dict("basura") == opt.Options()


def test_save_and_load_roundtrip_with_bindings():
    pygame.init()
    o = opt.Options(scale=3, music=0.2, mute=True, gas_fx=1)
    b = Bindings()
    b.rebind("jump", pygame.K_k)
    assert opt.save(o, b)
    o2, keys = opt.load()
    assert o2 == o
    b2 = Bindings(keys)
    assert b2.keys["jump"][0] == pygame.K_k        # la tecla nueva es la principal


@pytest.fixture(scope="module")
def game():
    from game import Game
    g = Game(scale=1)
    yield g
    pygame.quit()


def test_options_are_really_applied(game):
    g = game
    o = g.options
    o.gas_fx, o.belt_density, o.mute, o.music = 0, 0, True, 0.3
    o.camera_rotate, o.show_help, o.show_fps = False, False, False
    assert g.apply_options() == ""
    assert g.renderer.gas.quality == 0
    rocks, dust = opt.BELT_LEVELS[0]
    assert g.world.belt.n_gravel == rocks and len(g.world.belt.dust_r) == dust
    assert g.audio.master == 0.0 and g.audio.music_volume == 0.3
    assert not g.camera.rotate_with_player and not g.hud.show_help and not g.hud.show_fps
    g.frame(1 / 60)                    # se dibuja sin errores con los ajustes bajos
    o.mute, o.belt_density, o.gas_fx = False, 2, 2
    g.apply_options()
    assert g.audio.master == o.master and g.world.belt.n_gravel == S.BELT_ROCKS and g.renderer.gas.quality == 2


def test_window_scale_changes_window_size(game):
    g = game
    g.options.scale = 2
    g.apply_options()
    assert g.window.get_size() == (S.CANVAS_W * 2, S.CANVAS_H * 2) and g.scale == 2
    g.frame(1 / 60)
    g.options.scale = 1
    g.apply_options()
    assert g.window.get_size() == (S.CANVAS_W, S.CANVAS_H)


def test_fullscreen_request_never_crashes(game):
    g = game
    g.options.fullscreen = True
    warn = g.apply_options()
    assert g.options.fullscreen or warn          # o se activa o avisa y vuelve a ventana
    g.frame(1 / 60)
    g.options.fullscreen = False
    g.apply_options()
    assert g.window.get_size() == (S.CANVAS_W, S.CANVAS_H)


def test_settings_menu_from_pause_changes_volume_and_rebinds(game):
    from ui import SettingsUI
    g = game
    g.handle_event(key(pygame.K_ESCAPE))
    assert g.paused
    g.handle_event(key(pygame.K_s))
    assert isinstance(g.ui, SettingsUI)
    ui = g.ui
    # Pestaña AUDIO: subir y bajar el volumen general.
    g.handle_event(key(pygame.K_2))
    assert ui.tab == 1 and ui.rows()[0] == ("option", "master")
    before = g.options.master
    g.handle_event(key(pygame.K_LEFT))
    assert g.options.master == pytest.approx(before - 0.1) and g.audio.master == pytest.approx(before - 0.1)
    # Pestaña CONTROLES: reasignar SALTAR a K; ESC durante la captura solo cancela.
    g.handle_event(key(pygame.K_4))
    rows = ui.rows()
    ui.sel = rows.index(("action", "jump"))
    g.handle_event(key(pygame.K_RETURN))
    assert ui.capture == "jump"
    g.handle_event(key(pygame.K_ESCAPE))
    assert ui.capture is None and g.ui is ui
    g.handle_event(key(pygame.K_RETURN))
    g.handle_event(key(pygame.K_k))
    assert g.bindings.matches("jump", pygame.K_k)
    g.frame(1 / 60)                              # el menú se dibuja
    g.handle_event(key(pygame.K_ESCAPE))
    assert g.ui is None and g.paused             # vuelve al menú de pausa
    # Guardado en disco y recuperado por un juego nuevo.
    o2, keys = opt.load()
    assert o2.master == pytest.approx(before - 0.1)
    assert Bindings(keys).matches("jump", pygame.K_k)
    g.handle_event(key(pygame.K_ESCAPE))
    assert not g.paused
    # La nueva tecla funciona en el juego.
    g.handle_event(key(pygame.K_k))
    assert g.jump_pressed
    g.bindings.reset()
    g.handle_event(pygame.event.Event(pygame.KEYUP, key=pygame.K_k, mod=0))


def test_reset_bindings_row(game):
    from ui import SettingsUI
    g = game
    g.bindings.rebind("map", pygame.K_j)
    g.open_ui(SettingsUI(g))
    ui = g.ui
    ui.set_tab(3)
    ui.sel = len(ui.rows()) - 1
    ui.activate()
    assert g.bindings.matches("map", pygame.K_m)
    ui.close()
    g.close_ui()


def test_fps_cap_is_used_by_the_main_loop():
    from game import Game
    g = Game(scale=1)
    g.options.fps_cap = 30
    ticks = []

    class Clock:
        def tick(self, cap=0):
            ticks.append(cap)
            if len(ticks) > 2:
                g.running = False
            return 16

        def get_fps(self):
            return 60.0

    g.clock = Clock()
    g.run()
    assert ticks[1:] == [30, 30]


def test_help_texts_follow_rebinding():
    from hud import CONTROLS, controls_lines
    pygame.init()
    b = Bindings()
    assert controls_lines(b) == CONTROLS
    b.rebind("interact", pygame.K_f)
    lines = controls_lines(b)
    assert "F INTERACTUAR" in lines[0] and "E INTERACTUAR" not in lines[0]
