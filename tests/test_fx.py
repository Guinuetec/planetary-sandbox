"""Pruebas del pulido visual (Etapa 10): sombras, partículas ambientales, temblor de cámara,
cámara del descenso, transición de menús, información de rendimiento y ajustes."""
import math
import os

import pygame
import pytest
from pygame.math import Vector2

import options as opt
import settings as S
import storage
from fx import Ambient, ShadowCaster, Shake, ambient_style
from input_state import InputState

DT = 1 / S.PHYSICS_HZ


@pytest.fixture(scope="module")
def game():
    from game import Game
    g = Game(scale=1)
    yield g
    p = storage.path(opt.FILE)
    if os.path.exists(p):
        os.remove(p)
    pygame.quit()


def _angle_with_style(planet, style):
    for k in range(360):
        a = k / 360 * math.tau
        if not planet.liquid_at(a)[1] and ambient_style(planet, a) == style:
            return a
    return None


def test_ambient_styles_follow_biomes(game):
    w = game.world
    assert _angle_with_style(w.by_name["CRYON"], "snow") is not None
    assert _angle_with_style(w.by_name["IGNIS"], "ember") is not None
    assert _angle_with_style(w.by_name["SELENITA"], "glint") is not None
    assert _angle_with_style(w.by_name["UMBRA"], "glow") is not None
    assert ambient_style(w.by_name["NIMBUS"], 0.0) is None and ambient_style(w.by_name["SOL"], 0.0) is None


def test_ambient_motes_live_in_the_air_and_respect_level(game):
    from camera import Camera
    cryon = game.world.by_name["CRYON"]
    a = _angle_with_style(cryon, "snow")
    cam = Camera(S.CANVAS_W, S.CANVAS_H)
    cam.snap(cryon.surface_point(a, 20), 0.0)
    cam.zoom = 1.4
    amb = Ambient()
    for i in range(120):
        amb.update(1 / 60, cryon, a, cam, (S.CANVAS_W, S.CANVAS_H), i / 60)
    assert amb.style == "snow" and len(amb.motes) == Ambient.COUNTS[2]
    for m in amb.motes:
        la = cryon.local_angle_of(m.pos)
        alt = (m.pos - cryon.center).length() - cryon.height_at(la)
        assert 0.0 < alt < 175.0
    c = pygame.Surface((S.CANVAS_W, S.CANVAS_H))
    assert amb.draw(c, cam, 1.0) > 20
    amb.level = 1
    amb.update(1 / 60, cryon, a, cam, (S.CANVAS_W, S.CANVAS_H), 2.0)
    assert len(amb.motes) <= Ambient.COUNTS[1] + 5
    amb.level = 0
    amb.update(1 / 60, cryon, a, cam, (S.CANVAS_W, S.CANVAS_H), 2.1)
    assert not amb.motes and amb.draw(c, cam, 2.1) == 0
    # Vista lejana: sin motas (serían ruido sub-píxel).
    amb.level = 2
    cam.zoom = 0.2
    amb.update(1 / 60, cryon, a, cam, (S.CANVAS_W, S.CANVAS_H), 2.2)
    assert not amb.motes


def test_shadows_point_away_from_the_sun_and_vanish_at_night(game):
    import lighting
    from camera import Camera
    terra = game.world.by_name["TERRA"]
    lx, ly, _ = lighting.light_for(terra)
    day = night = None
    for k in range(360):
        a = k / 360 * math.tau
        n = terra.surface_normal(a)
        e = n.x * lx + n.y * ly
        if day is None and 0.5 < e < 0.8:
            day = a
        if night is None and e < -0.3:
            night = a
    cam = Camera(S.CANVAS_W, S.CANVAS_H)
    sc = ShadowCaster()
    c = pygame.Surface((S.CANVAS_W, S.CANVAS_H))
    for a, expect in ((day, True), (night, False)):
        cam.snap(terra.surface_point(a, 10), -(a + terra.spin_angle) - math.pi / 2)
        cam.zoom = 1.4
        c.fill((200, 200, 200))
        assert sc.cast(c, terra, a, 6.0, 20.0, cam) is expect
        dark = sum(1 for x in range(0, S.CANVAS_W, 2) for y in range(0, S.CANVAS_H, 2)
                   if c.get_at((x, y))[0] < 50)
        assert (dark > 5) is expect
    # La sombra se alarga hacia el lado contrario a la luz.
    n = terra.surface_normal(day)
    t = Vector2(-n.y, n.x)
    along = t.x * lx + t.y * ly
    cam.snap(terra.surface_point(day, 10), 0.0)
    cam.zoom = 1.4
    c.fill((200, 200, 200))
    sc.cast(c, terra, day, 2.0, 40.0, cam)
    pts = [(x, y) for x in range(S.CANVAS_W) for y in range(0, S.CANVAS_H, 1) if c.get_at((x, y))[0] < 50]
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    base = cam.world_to_screen(terra.surface_point(day))
    away = cam.world_vec_to_screen(-t if along > 0 else t)
    assert (Vector2(cx, cy) - base).dot(away) > 0


def test_shake_decays_and_can_be_disabled():
    s = Shake()
    assert s.offset().length() == 0
    s.add(0.8)
    s.update(0.01)
    assert s.offset().length() > 0.5
    for _ in range(100):
        s.update(0.02)
    assert s.trauma == 0 and s.offset().length() == 0
    s.enabled = False
    s.add(1.0)
    assert s.trauma == 0 and s.offset().length() == 0


def test_game_effects_follow_settings(game):
    g = game
    for _ in range(120):
        g.frame(1 / 60)
    assert g.renderer.ambient.motes and g.renderer.shadow.drawn > 0
    g.options.shadows, g.options.ambient, g.options.screen_shake = False, 0, False
    g.apply_options(window=False)
    for _ in range(5):
        g.frame(1 / 60)
    assert g.renderer.shadow.drawn == 0 and not g.renderer.ambient.motes
    assert not g.renderer.planets.wind and g.shake.trauma == 0
    g.die("lava")
    assert g.shake.trauma == 0                 # temblor desactivado
    for _ in range(int(S.DEATH_DELAY * 60) + 30):
        g.frame(1 / 60)
    g.options.shadows, g.options.ambient, g.options.screen_shake = True, 2, True
    g.apply_options(window=False)
    g.shake.add(0.5)
    pan = Vector2(g.camera.pan)
    g.frame(1 / 60)
    assert g.camera.pan == pan                 # el temblor no se acumula en la cámara


def test_hard_landing_and_lightning_shake_the_camera(game):
    g = game
    g.shake.trauma = 0.0
    p = g.player
    p.events.append(("land", p.planet or g.world.spawn_planet, 400.0, False))
    g._handle_player_events()
    assert g.shake.trauma > 0.2
    g.shake.trauma = 0.0
    p.events.append(("land", p.planet or g.world.spawn_planet, 80.0, False))
    g._handle_player_events()
    assert g.shake.trauma == 0.0               # un aterrizaje suave no tiembla


def test_dive_camera_zooms_out_above_the_clouds(game):
    g = game
    nim = g.world.by_name["NIMBUS"]
    sh = g.ship
    g.boarded = True
    sh.state, sh.planet, sh.angle, sh.docked = "dive", nim, 0.6, None
    for _ in range(150):
        sh.depth = -170.0
        g.frame(1 / 60)
    assert g.camera.zoom < 0.8
    # La cima de las nubes queda dentro de la pantalla.
    top = nim.center + (sh.pos - nim.center).normalize() * nim.radius
    s = g.camera.world_to_screen(top)
    assert 0 <= s.y <= S.CANVAS_H and 0 <= s.x <= S.CANVAS_W
    for _ in range(150):
        sh.depth = 100.0
        g.frame(1 / 60)
    assert g.camera.zoom > 1.2
    g.boarded = False
    g.rescue_ship()
    g.player.spawn_on(g.world.spawn_planet, g.world.spawn_angle)


def test_menu_transition_and_perf_overlay(game):
    from ui import SettingsUI
    g = game
    g.open_ui(SettingsUI(g))
    assert g.ui_age == 0.0
    g.frame(1 / 60)
    assert 0 < g.ui_age < 0.2
    for _ in range(20):
        g.frame(1 / 60)
    assert g.ui_age >= 0.2
    g.ui.close()
    g.close_ui()
    ev = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_F3, mod=0, unicode="")
    g.handle_event(ev)
    g.handle_event(pygame.event.Event(pygame.KEYUP, key=pygame.K_F3, mod=0))
    assert g.hud.show_perf and g.options.perf_overlay
    for _ in range(10):
        g.frame(1 / 60)
    pf = g.perf_info()
    assert pf["frame"] > 0 and pf["render"] > 0 and pf["frame"] >= pf["render"]
    g.handle_event(ev)
    assert not g.hud.show_perf


def test_ambient_wind_sound_on_windy_worlds(game):
    g = game
    cryon = g.world.by_name["CRYON"]
    a = _angle_with_style(cryon, "snow")
    g.player.spawn_on(cryon, a)
    for _ in range(30):
        g.frame(1 / 60)
    assert g.renderer.ambient.style == "snow"
    assert g.audio.loops.get("loop_wind", 0) >= 0.3
    g.player.spawn_on(g.world.spawn_planet, g.world.spawn_angle)
    for _ in range(10):
        g.step(DT, InputState())
