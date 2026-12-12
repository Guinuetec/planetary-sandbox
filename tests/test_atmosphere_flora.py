"""Etapa 21: atmósferas según la composición, transición espacio↔atmósfera y árboles altos."""
import math
from collections import Counter

import numpy as np
import pygame
import pytest
from pygame.math import Vector2

import lighting
from atmosphere import NONE, PROFILES, camera_sky, profile_for, sky_color
from flora import REGION_TREES, SPECIES, make_tree
from world import World


@pytest.fixture(scope="module")
def world():
    pygame.display.init()
    pygame.display.set_mode((1, 1))
    return World()


def test_profiles_differ_by_body_type(world):
    by = world.by_name
    rocky = {n: profile_for(by[n]) for n in ("TERRA", "VERDANT", "IGNIS", "CRYON", "UMBRA")}
    assert all(p.visible for p in rocky.values())
    # Cada mundo con su color de horizonte y su composición.
    assert len({p.horizon for p in rocky.values()}) == 5
    assert len({p.composition for p in rocky.values()}) == 5
    gas = profile_for(by["NIMBUS"])
    assert gas is PROFILES["gas"] and gas.height > max(p.height for p in rocky.values())
    # Lunas sin aire (limbo recortado) y lunas con algo de aire.
    for n in ("CENIZA", "BRASA", "GLACIAR", "ÁMBAR", "PERLA"):
        assert profile_for(by[n]) is NONE
    assert profile_for(by["NIDO"]).visible
    assert profile_for(by["SOL"]) is NONE
    # Densidades coherentes: la volcánica y la selva más densas que el mundo de hielo.
    assert rocky["IGNIS"].density > rocky["CRYON"].density
    assert rocky["VERDANT"].density > rocky["CRYON"].density


def test_scattering_model():
    p = PROFILES["terra"]
    _, a_low = sky_color(p, 0.05, 1.0)
    _, a_high = sky_color(p, 0.9, 1.0)
    assert a_low > a_high                     # el aire se aclara con la altura
    _, a_night = sky_color(p, 0.1, -0.8)
    _, a_day = sky_color(p, 0.1, 0.9)
    assert a_day > a_night * 2                # de noche casi desaparece
    noon, _ = sky_color(p, 0.1, 0.9)
    dusk, _ = sky_color(p, 0.1, 0.05)
    assert dusk[0] / max(1, dusk[2]) > noon[0] / max(1, noon[2]) * 2   # puesta: más roja
    assert sky_color(NONE, 0.1, 1.0)[1] == 0


def test_space_to_atmosphere_transition(world):
    terra = world.by_name["TERRA"]
    ang = 0.7
    up = Vector2(math.cos(ang + terra.spin_angle), math.sin(ang + terra.spin_angle))
    sun = Vector2(-terra.center.x, -terra.center.y).normalize()
    # Lado de día: la dirección hacia el Sol.
    noon = math.atan2(sun.y, sun.x) - terra.spin_angle
    alphas = []
    for alt in (1, 20, 50, 90, 140, 400):
        pos = terra.surface_point(noon, alt)
        lx, ly, _ = lighting.light_dir(pos.x, pos.y)
        _, a, prof = camera_sky(world, pos, (lx, ly))
        alphas.append(a)
    assert alphas[0] > 0.3
    assert all(x >= y for x, y in zip(alphas, alphas[1:]))
    assert alphas[-1] == 0
    # De noche (cara opuesta) el cielo no tapa las estrellas.
    night = terra.surface_point(noon + math.pi, 2)
    lx, ly, _ = lighting.light_dir(night.x, night.y)
    assert camera_sky(world, night, (lx, ly))[1] < alphas[0] * 0.4
    # Junto a una luna sin aire no hay cielo.
    moon = world.by_name["CENIZA"]
    pos = moon.surface_point(0.3, 2)
    assert moon.center.distance_to(terra.center) < terra.max_radius + profile_for(terra).height * 4
    assert camera_sky(world, pos, (-terra.center.x, -terra.center.y))[1] == 0


class Cam:
    def __init__(self, center, zoom):
        self.zoom, self.rotation, self._c = zoom, 0.0, Vector2(center)

    def world_to_screen(self, q):
        return (Vector2(q) - self._c) * self.zoom + Vector2(160, 160)


def _ring_change(world, name, draw):
    """Fracción de píxeles alterados en un anillo justo por fuera del limbo del lado de día."""
    from planet_render import PlanetRenderer
    p = world.by_name[name]
    z = 120 / p.max_radius
    pr = PlanetRenderer()
    c = pygame.Surface((320, 320))
    c.fill((0, 0, 0))
    pr.draw_planet(c, p, Cam(p.center, z), 0.0)
    sun = Vector2(-p.center.x, -p.center.y).normalize()
    changed = 0
    for k in range(-10, 11):
        d = sun.rotate_rad(k * 0.05)
        surf = p.height_at(math.atan2(d.y, d.x) - p.spin_angle)
        top = max(surf, p.liquid_at(math.atan2(d.y, d.x) - p.spin_angle)[0])
        for extra in (2, 4, 6):
            q = Vector2(160, 160) + d * ((top + extra / z) * z)
            changed += c.get_at((int(q.x), int(q.y)))[:3] != (0, 0, 0)
    return changed / (21 * 3)


def test_rendered_halo_only_where_there_is_air(world):
    assert _ring_change(world, "TERRA", True) > 0.3
    assert _ring_change(world, "CENIZA", True) == 0
    assert _ring_change(world, "BRASA", True) == 0


def test_lut_matches_model_and_fog_fills_valleys(world):
    from large_render import ATM_H, ATM_SUN, LargeBodyVisual
    p = world.by_name["VERDANT"]
    v = LargeBodyVisual(p)
    i, j = ATM_SUN - 5, 3
    sun = -1.0 + 2.0 * i / (ATM_SUN - 1)
    col, a = sky_color(v.prof, (j + 0.5) / ATM_H, sun)
    assert np.allclose(v.atm_lut_c[i * ATM_H + j], col, atol=0.5)
    assert v.atm_lut_a[i * ATM_H + j] >= a
    # La niebla queda entre los valles y las cumbres.
    assert v.H.min() < v.fog_top < v.H.max()


def test_tree_species_build_with_variety():
    rng = np.random.default_rng(5)
    for key, sp in SPECIES.items():
        trees = [make_tree(key, 0.0, rng) for _ in range(12)]
        hs = [t.height for t in trees]
        assert min(hs) >= sp.height[0] and max(hs) > min(hs)        # alturas distintas
        assert all(t.lod and len(t.lod) < len(t.parts) for t in trees)
        assert len({len(t.parts) for t in trees}) >= 2 or sp.depth == 0
    assert max(SPECIES[k].height[1] for k in SPECIES) >= 90           # árboles muy altos (selva)


def test_trees_per_planet_follow_biomes(world):
    counts = {p.name: Counter(d.kind[5:] for d in p.decorations if d.kind.startswith("tree_"))
              for p in world.planets if p.large is not None}
    for name in ("TERRA", "VERDANT", "UMBRA", "CRYON", "IGNIS"):
        assert sum(counts[name].values()) > 0, name
    for name in ("TITAN", "FERRUM", "SELENITA"):
        assert sum(counts[name].values()) == 0, name
    assert set(counts["UMBRA"]) <= {"glowstalk", "willow"}
    assert set(counts["CRYON"]) == {"frost_pine"}
    assert set(counts["IGNIS"]) == {"ash_snag"}
    assert {"oak", "tall_conifer"} <= set(counts["TERRA"])
    assert "emergent" in counts["VERDANT"]
    # La selva es más densa que la pradera (densidad por bioma).
    w = dict(REGION_TREES)
    assert sum(x for _, x in w["jungle"]) > sum(x for _, x in w["grassland"])
    # Nunca en el agua ni encima de un poste de carga o del punto de aparición.
    for p in world.planets:
        if p.large is None:
            continue
        for d in p.decorations:
            if not d.kind.startswith("tree_"):
                continue
            level, kind = p.liquid_at(d.angle)
            assert not (kind and level > p.height_at(d.angle) + 0.5), (p.name, d.kind)
    for ch in world.chargers:
        for d in ch.planet.decorations:
            if d.kind.startswith("tree_"):
                assert abs((d.angle - ch.angle + math.pi) % math.tau - math.pi) * ch.planet.radius > 20


def test_tree_generation_is_deterministic():
    a, b = World(), World()
    ta = [(round(d.angle, 6), d.kind) for d in a.by_name["VERDANT"].decorations if d.kind.startswith("tree_")]
    tb = [(round(d.angle, 6), d.kind) for d in b.by_name["VERDANT"].decorations if d.kind.startswith("tree_")]
    assert ta == tb and len(ta) > 20
