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
