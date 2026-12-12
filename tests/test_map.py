"""Etapa 13: la vista de mapa llega hasta el sistema completo."""
import math

import pygame
import pytest
from pygame.math import Vector2

import settings as S
import system_map
from system_map import MAP_ZOOM


@pytest.fixture(scope="module")
def game():
    from game import Game
    g = Game(scale=1)
    yield g
    pygame.quit()


def run(g, frames, dt=1 / 60):
    for _ in range(frames):
        for e in pygame.event.get():
            g.handle_event(e)
        g.frame(dt)


def key(k):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))


def wheel(y):
    pygame.event.post(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=y, flipped=False, precise_x=0.0,
                                         precise_y=float(y), touch=False))


def test_blend_goes_from_local_to_system():
    fit = 0.0076
    assert system_map.blend(MAP_ZOOM, fit) == 0.0
    assert system_map.blend(fit, fit) == 1.0
    vals = [system_map.blend(z, fit) for z in (0.06, 0.04, 0.02, 0.01, 0.008)]
    assert vals == sorted(vals) and 0 < vals[0] < vals[-1] < 1


def test_fit_zoom_contains_every_body(game):
    w = game.world
    z = system_map.fit_zoom(w, S.CANVAS_W, S.CANVAS_H)
    assert S.ZOOM_MIN <= z * 0.85 + 1e-9
    for p in w.planets:
        d = p.center - system_map.system_center(w)
        assert abs(d.x) * z + p.max_radius * z <= S.CANVAS_W / 2
        assert abs(d.y) * z + p.max_radius * z <= S.CANVAS_H / 2


def test_wheel_zooms_out_to_the_whole_system_and_back(game):
    g = game
    run(g, 20)
    player_zoom = g.camera.base_zoom
    key(pygame.K_m)
    run(g, 60)
    assert g.map_view and g.map_blend() == 0.0
    assert g.camera.zoom < 0.2
    # Mapa cercano: centrado en el jugador, con su nombre, la nave y el robot.
    assert (g.camera.pos - g.player.pos).length() < 300
    assert g.map_drawn["player"] and g.map_drawn["ship"]
    for _ in range(40):                       # rueda hacia atrás: alejar
        wheel(-1)
        run(g, 3)
    run(g, 240)
    fit = g.map_fit_zoom()
    assert g.camera.base_zoom == pytest.approx(fit * 0.85)       # no se aleja más de lo útil
    assert g.map_blend() == 1.0
    assert g.camera.pos.length() < 60                             # centrado en el Sol
    assert abs(math.remainder(g.camera.rotation, math.tau)) < 0.02  # norte arriba
    drawn = g.map_drawn
    main = {p.name for p in g.world.planets if not p.spec.parent}
    assert main <= set(drawn["labels"])
    assert drawn["orbits"] == len([p for p in g.world.planets if p.kind != "star" and not p.spec.parent])
    assert drawn["stations"] == len(g.world.stations) + len(g.world.sky_stations)
    assert drawn["ship"] and drawn["player"]
    # Todos los cuerpos dentro de la pantalla.
    for p in g.world.planets:
        s = g.camera.world_to_screen(p.center)
        assert 0 <= s.x < S.CANVAS_W and 0 <= s.y < S.CANVAS_H, p.name
    # Cerrar: vuelve el zoom anterior y la cámara al jugador.
    key(pygame.K_m)
    run(g, 240)
    assert not g.map_view and g.map_drawn is not None
    assert g.camera.base_zoom == pytest.approx(player_zoom)
    assert (g.camera.pos - g.player.pos).length() < 120


def test_route_is_drawn_while_cruising(game):
    g = game
    sh = g.ship
    g.player.spawn_on(sh.planet, sh.angle - sh.facing * 18 / sh.planet.radius)
    run(g, 30)
    assert g.interact() == "board"
    g.close_ui()
    assert g.launch_ship(g.world.by_name["SELENITA"]) == "ok"
    while sh.state != "cruise":
        run(g, 1)
    g.toggle_map()
    g.camera.zoom_by(-40)
    for _ in range(40):                       # la nave sigue marcada mientras la vista se aleja
        run(g, 3)
        assert g.map_drawn["ship"] or sh.design.length * g.camera.zoom >= 14
    assert g.map_drawn["route"] >= 1 and g.map_drawn["ship"]
    assert not g.map_drawn["player"]          # a bordo solo se marca la nave
    g.toggle_map()
