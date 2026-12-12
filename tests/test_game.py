"""Prueba de integración: la partida completa con eventos reales de pygame."""
import math

import pygame
import pytest

from game import Game


@pytest.fixture(scope="module")
def game():
    g = Game(scale=1)
    yield g
    pygame.quit()


def key(k, down=True):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN if down else pygame.KEYUP, key=k, mod=0,
                                         unicode="", scancode=0))


def run(g, frames, dt=1 / 60):
    for _ in range(frames):
        for e in pygame.event.get():
            g.handle_event(e)
        g.frame(dt)


def test_controls_through_events(game):
    g = game
    p = g.player
    run(g, 10)
    assert p.grounded and p.planet.name == "TERRA"
    a0 = p.local_angle
    key(pygame.K_d)
    run(g, 60)
    key(pygame.K_d, False)
    # Distancia recorrida sobre la superficie (radio de Terra ~380 u).
    assert ((p.local_angle - a0 + math.pi) % math.tau - math.pi) * p.planet.height_at(p.local_angle) > 80
    a1 = p.local_angle
    key(pygame.K_a)
    run(g, 60)
    key(pygame.K_a, False)
    assert ((p.local_angle - a1 + math.pi) % math.tau - math.pi) * p.planet.height_at(p.local_angle) < -80
    run(g, 30)
    key(pygame.K_SPACE)
    run(g, 6)
    assert not p.grounded
    key(pygame.K_SPACE, False)
    run(g, 120)
    assert p.grounded


def test_pause_freezes_simulation(game):
    g = game
    key(pygame.K_ESCAPE)
    key(pygame.K_d)
    run(g, 5)
    assert g.paused
    a = g.player.local_angle
    run(g, 30)
    assert g.player.local_angle == a
    key(pygame.K_ESCAPE)
    key(pygame.K_d, False)
    run(g, 2)
    assert not g.paused


def test_camera_zoom_and_modes(game):
    g = game
    z = g.camera.base_zoom
    pygame.event.post(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-2, flipped=False))
    run(g, 2)
    assert g.camera.base_zoom < z
    key(pygame.K_c)
    run(g, 120)
    assert abs(g.camera.rotation) < 1e-3
    key(pygame.K_c)
    run(g, 2)
    assert g.camera.rotate_with_player


def test_player_always_visible(game):
    g = game
    key(pygame.K_d)
    key(pygame.K_SPACE)
    for _ in range(240):
        run(g, 1)
        s = g.camera.world_to_screen(g.player.pos)
        assert -1 <= s.x <= g.canvas.get_width() + 1
        assert -1 <= s.y <= g.canvas.get_height() + 1
    key(pygame.K_d, False)
    key(pygame.K_SPACE, False)


def test_main_runs_a_fixed_number_of_frames_and_saves(tmp_path):
    """Etapa 14/17: `main.py --frames N` arranca sin menú, sale sola y guarda en una ranura (lo usa la CI)."""
    import os
    import subprocess
    import sys
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = dict(os.environ, PLANETARY_SANDBOX_HOME=str(tmp_path), SDL_VIDEODRIVER="dummy",
               SDL_AUDIODRIVER="dummy")
    res = subprocess.run([sys.executable, os.path.join(root, "main.py"), "--frames", "60", "--scale", "1"],
                         env=env, capture_output=True, timeout=300)
    assert res.returncode == 0, res.stderr.decode(errors="replace")[-2000:]
    for name in ("saves/slot_1.json", "settings.json"):
        assert (tmp_path / name).is_file()
    # Una segunda ejecución continúa la misma partida: no crea otra ranura.
    res = subprocess.run([sys.executable, os.path.join(root, "main.py"), "--frames", "30", "--scale", "1"],
                         env=env, capture_output=True, timeout=300)
    assert res.returncode == 0, res.stderr.decode(errors="replace")[-2000:]
    assert not (tmp_path / "saves" / "slot_2.json").exists()
