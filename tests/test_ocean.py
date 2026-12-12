"""Etapa 20: los océanos no se deslizan sobre el terreno con el tiempo.

Causa del fallo: el dibujo desplazaba el índice angular de un array que mezclaba el
nivel del mar de cada celda con el oleaje (`(ti + int(t*9)) % n`). El nivel de una
celda acababa leyéndose en otra; cuanto más tiempo pasaba, más agua aparecía sobre
tierra seca y más hondonadas se quedaban sin agua, mientras la física (liquid_at)
seguía usando el nivel correcto.
"""
import math

import numpy as np
import pygame
import pytest
from pygame.math import Vector2

from large_render import WAVE_AMP, LargeBodyVisual, wave_phases
from world import World

TIMES = (0.0, 0.7, 13.0, 61.0, 600.0, 3600.0, 86400.0 * 3, 1e7)


@pytest.fixture(scope="module")
def seas():
    pygame.display.init()
    pygame.display.set_mode((1, 1))
    w = World()
    out = [(p, LargeBodyVisual(p)) for p in w.planets
           if p.large is not None and p.large.sea_kind]
    assert len(out) >= 3          # TERRA, VERDANT, IGNIS, UMBRA tienen mar o lava
    return w, out


def test_sea_never_drawn_over_dry_land_at_any_time(seas):
    _, items = seas
    for p, v in items:
        ti = np.arange(v.n)
        dry = v.sea <= 0
        deep = (v.sea > 0) & (v.sea - v.H > WAVE_AMP + 0.05)
        for t in TIMES:
            surf, _ = v.sea_surface(ti, t)
            assert not np.any((surf > v.H) & dry), (p.name, t)
            # Donde hay agua de verdad, sigue habiendo agua dibujada.
            assert np.all(surf[deep] > v.H[deep]), (p.name, t)
            # La superficie se queda junto al nivel fijo de la física.
            assert np.max(np.abs(surf[~dry] - v.sea[~dry])) <= WAVE_AMP + 1e-3, (p.name, t)


def test_drawn_level_matches_physics_liquid_at(seas):
    _, items = seas
    for p, v in items:
        idx = np.linspace(0, v.n - 1, 400).astype(int)
        for t in (0.0, 5000.0):
            surf, _ = v.sea_surface(idx, t)
            for i, s in zip(idx, surf):
                level, kind = p.liquid_at((i + 0.5) * math.tau / v.n)
                if level > 0:
                    assert abs(s - level) <= WAVE_AMP + 1e-3
                else:
                    assert s == 0


def test_waves_have_no_seam_and_are_bounded_for_huge_times(seas):
    _, items = seas
    p, v = items[0]
    ti = np.arange(v.n)
    for t in (0.0, 1e5, 1e9):
        _, wave = v.sea_surface(ti, t)
        assert np.max(np.abs(wave)) <= WAVE_AMP + 1e-4
        # Salto entre la última celda y la primera, como entre dos celdas vecinas.
        steps = np.abs(np.diff(np.append(wave, wave[0])))
        assert steps[-1] <= steps[:-1].max() + 1e-4
    a, b = wave_phases(1e9)
    assert 0 <= a < math.tau and 0 <= b < math.tau


class Cam:
    def __init__(self, center, zoom):
        self.zoom, self.rotation, self._c = zoom, 0.0, Vector2(center)

    def world_to_screen(self, q):
        return (Vector2(q) - self._c) * self.zoom + Vector2(160, 90)


def _water_mask(canvas, v):
    arr = pygame.surfarray.pixels2d(canvas).copy()
    if v.pal32 is None:
        return np.zeros(arr.shape, bool)
    lo = v.m_water * 6
    water = v.pal32[lo:lo + 6]
    return np.isin(arr, water)


def test_rendered_ocean_stays_put_over_time(seas):
    """Dibuja la misma costa a t=0 y una hora después: el agua sigue en el mismo sitio."""
    w, items = seas
    p, v = next((p, v) for p, v in items if p.large.sea_kind == 1)
    # Una orilla: celda con agua junto a una seca.
    wet = v.sea > 0
    edge = np.flatnonzero(wet & ~np.roll(wet, 1))[0]
    ang = (edge + 0.5) * math.tau / v.n
    p.spin_angle = 0.0
    centre = p.surface_point(ang, 0)
    cam = Cam(centre, 3.0)
    masks = []
    for t in (0.0, 3600.0, 3600.0 * 24):
        c = pygame.Surface((320, 180))
        c.fill((0, 0, 0))
        v.draw(c, p, cam, t)
        masks.append(_water_mask(c, v))
    base = masks[0].sum()
    assert base > 200
    for m in masks[1:]:
        # Solo cambian los píxeles de la superficie (olas, espuma, reflejos), no la costa.
        assert (m ^ masks[0]).sum() < base * 0.25
