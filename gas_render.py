"""Dibujo del interior de los gigantes gaseosos.

* Velo atmosférico: cuando la cámara está dentro (o justo encima) de las
  nubes, la pantalla se tiñe con el color de la capa, con una opacidad que
  crece con la profundidad, y se superponen bandas de nubes que se desplazan
  con el viento. Se aplica con tramado ordenado (Bayer) para mantener el
  estilo pixelado sin ensuciar la imagen: los objetos importantes (nave,
  robot, estación) se dibujan encima.
* Tormentas (nubes oscuras), rayos, bolsas de HELIO-3 y la estación flotante.

La calidad es configurable (GasRenderer.quality, desde Ajustes): 0 desactiva el velo,
1 solo tinte, 2 tinte + bandas de nubes.
"""
from __future__ import annotations

import math

import numpy as np
import pygame
from pygame.math import Vector2

import settings as S
from gasgiant import layer_at

BAYER4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], dtype=np.float32) / 16.0
OUTLINE = (12, 10, 18)
HELIUM = ((120, 80, 20), (220, 160, 50), (255, 214, 110), (255, 246, 216))


class GasRenderer:
    def __init__(self):
        self.size = None
        self.quality = S.GAS_FX_QUALITY   # 0 sin velo · 1 velo · 2 velo + bandas (Ajustes)
        self._masks = {}
        self._bands = None

    # ------------------------------------------------------------------
    def _mask(self, level: int, color: tuple, size) -> pygame.Surface:
        """Superficie con un patrón Bayer de densidad level/16 del color dado."""
        key = (level, color, size)
        m = self._masks.get(key)
        if m is None:
            w, h = size
            tile = (BAYER4 < level / 16.0)
            full = np.tile(tile, (w // 4 + 1, h // 4 + 1))[:w, :h]
            m = pygame.Surface(size, pygame.SRCALPHA)
            arr = np.zeros((w, h, 4), dtype=np.uint8)
            arr[full] = (*color, 215)
            pygame.surfarray.blit_array(m, arr[:, :, :3])
            alpha = pygame.surfarray.pixels_alpha(m)
            alpha[:] = arr[:, :, 3]
            del alpha
            if len(self._masks) > 64:
                self._masks.clear()
            self._masks[key] = m
        return m

    def _band_strip(self, size) -> pygame.Surface:
        """Franja de nubes enlosable horizontalmente (alfa tramado)."""
        if self._bands is None or self._bands.get_width() != size[0] * 2:
            w, h = size[0] * 2, size[1]
            rng = np.random.default_rng(9)
            x = np.arange(w, dtype=np.float32)[:, None]
            y = np.arange(h, dtype=np.float32)[None, :]
            n = np.zeros((w, h), dtype=np.float32)
            for k in range(1, 5):
                ph = rng.uniform(0, math.tau, 3)
                fx = k * math.tau / w * 2
                n += (np.sin(x * fx + ph[0] + np.sin(y * 0.05 * k + ph[1]) * 1.5) *
                      np.sin(y * (0.018 * k) + ph[2])) / k
            n = (n - n.min()) / (n.max() - n.min())
            thr = np.tile(BAYER4, (w // 4 + 1, h // 4 + 1))[:w, :h]
            on = n * 0.9 > 0.42 + thr * 0.35
            surf = pygame.Surface((w, h), pygame.SRCALPHA)
            arr = np.zeros((w, h, 3), dtype=np.uint8)
            arr[on] = (255, 255, 255)
            pygame.surfarray.blit_array(surf, arr)
            a = pygame.surfarray.pixels_alpha(surf)
            a[:] = np.where(on, 70, 0).astype(np.uint8)
            del a
            self._bands = surf
        return self._bands

    # ------------------------------------------------------------------
    def draw_objects(self, c: pygame.Surface, world, cam, t: float, layer: str = "all") -> None:
        """Tormentas (layer "under": bajo el velo) y rayos, bolsas de HELIO-3 y
        estaciones flotantes (layer "over": sobre el velo, siempre legibles)."""
        under = layer in ("all", "under")
        over = layer in ("all", "over")
        z = cam.zoom
        W, H = c.get_size()
        for name, gi in world.interiors.items():
            planet = gi.planet
            sc = cam.world_to_screen(planet.center)
            reach = (planet.radius + 300) * z
            if not (-reach < sc.x < W + reach and -reach < sc.y < H + reach):
                continue
            if z > 0.08 and under:
                for s in gi.storms:
                    p = gi.point(s.angle, s.depth)
                    q = cam.world_to_screen(p)
                    r = s.half_arc * z
                    if -r < q.x < W + r and -r < q.y < H + r:
                        rng = np.random.default_rng(s.seed)
                        tang = cam.world_vec_to_screen(planet.radial(s.angle).rotate(90))
                        for i in range(9):
                            off = (rng.uniform(-1, 1) * s.half_arc * 0.8) * z
                            lift = rng.uniform(-30, 30) * z
                            nrm = Vector2(-tang.y, tang.x)
                            cc = q + tang * off + nrm * lift
                            rad = max(2, int(rng.uniform(16, 34) * z))
                            pygame.draw.circle(c, (52, 40, 48), (int(cc.x), int(cc.y)), rad)
                            pygame.draw.circle(c, (70, 56, 62), (int(cc.x - rad * 0.2), int(cc.y - rad * 0.2)),
                                               max(1, int(rad * 0.7)))
            if z > 0.08 and over:
                for a, b, life in gi.strikes:
                    pa, pb = cam.world_to_screen(a), cam.world_to_screen(b)
                    pts = [pa]
                    rng = np.random.default_rng(int((a.x + b.y) * 10) & 0xFFFF)
                    for k in range(1, 6):
                        q = pa.lerp(pb, k / 6)
                        q += Vector2(rng.uniform(-6, 6), rng.uniform(-6, 6)) * max(z, 0.3)
                        pts.append(q)
                    pts.append(pb)
                    w = 2 if life > 0.12 else 1
                    pygame.draw.lines(c, (255, 250, 210), False, pts, w + 1)
                    pygame.draw.lines(c, (190, 200, 255), False, pts, 1)
                for pk in gi.pockets:
                    if not pk.available:
                        continue
                    q = cam.world_to_screen(gi.pocket_pos(pk))
                    if not (-20 < q.x < W + 20 and -20 < q.y < H + 20):
                        continue
                    r = max(1.5, (5 + pk.amount * 1.5) * z)
                    pulse = 0.5 + 0.5 * math.sin(t * 3 + pk.phase)
                    pygame.draw.circle(c, HELIUM[0], (int(q.x), int(q.y)), int(r * (1.6 + 0.3 * pulse)), 1)
                    pygame.draw.circle(c, HELIUM[1], (int(q.x), int(q.y)), int(r))
                    pygame.draw.circle(c, HELIUM[2], (int(q.x), int(q.y)), max(1, int(r * 0.6)))
                    c.set_at((int(q.x - r * 0.3), int(q.y - r * 0.3)), HELIUM[3])
        if over:
            for sky in world.sky_stations:
                self._draw_sky_station(c, sky, cam, t)

    def _draw_sky_station(self, c, sky, cam, t: float) -> None:
        z = cam.zoom
        W, H = c.get_size()
        pos = sky.pos(t)
        sc = cam.world_to_screen(pos)
        if not (-150 * z < sc.x < W + 150 * z and -150 * z < sc.y < H + 150 * z):
            return
        if z < 0.12:
            pygame.draw.circle(c, (140, 220, 255), (int(sc.x), int(sc.y)), 2)
            return
        up = cam.world_vec_to_screen(sky.planet.radial(sky.angle))
        rt = Vector2(-up.y, up.x)

        def P(x, y):
            q = sc + (rt * x + up * y) * z
            return (q.x, q.y)

        # Globos de flotación.
        for bx, r in ((-30, 16), (0, 21), (30, 16)):
            cx, cy = P(bx, 34 + r * 0.6)
            pygame.draw.circle(c, OUTLINE, (int(cx), int(cy)), int(r * z) + 1)
            pygame.draw.circle(c, (190, 120, 90), (int(cx), int(cy)), int(r * z))
            hx, hy = P(bx - r * 0.3, 34 + r * 0.9)
            pygame.draw.circle(c, (236, 176, 136), (int(hx), int(hy)), max(1, int(r * 0.45 * z)))
            pygame.draw.line(c, (90, 90, 110), P(bx, 34 - r * 0.3), P(bx * 0.8, 10), 1)
        # Casco, cabina y plataforma de atraque.
        hull = [P(-46, 10), P(46, 10), P(38, -4), P(-38, -4)]
        pygame.draw.polygon(c, OUTLINE, [(x + (x - sc.x) * 0.05, y + (y - sc.y) * 0.05) for x, y in hull])
        pygame.draw.polygon(c, (84, 92, 114), hull)
        pygame.draw.polygon(c, (126, 136, 158), [P(-44, 10), P(44, 10), P(40, 5), P(-40, 5)])
        pygame.draw.polygon(c, (54, 58, 76), [P(-18, 10), P(18, 10), P(14, 22), P(-14, 22)])
        for i in range(-1, 2):
            x, y = P(i * 8, 15)
            pygame.draw.rect(c, (120, 220, 255) if (int(t * 2) + i) % 3 else (60, 120, 160),
                             (int(x) - 1, int(y) - 1, max(2, int(3 * z)), max(2, int(2 * z))))
        pygame.draw.line(c, (70, 76, 94), P(-30, -4), P(-30, -24), max(1, int(2 * z)))
        pygame.draw.line(c, (70, 76, 94), P(30, -4), P(30, -24), max(1, int(2 * z)))
        pygame.draw.polygon(c, (60, 66, 84), [P(-36, -24), P(36, -24), P(32, -28), P(-32, -28)])
        for i in range(-3, 4):
            on = (int(t * 3) + i) % 7 == 0
            x, y = P(i * 9, -26)
            c.set_at((int(x), int(y)), (255, 200, 90) if on else (110, 90, 60))
        # Hélices estabilizadoras.
        for sx in (-50, 50):
            x, y = P(sx, 4)
            k = math.sin(t * 30 + sx)
            pygame.draw.line(c, (180, 186, 200), (x - 7 * z * k, y), (x + 7 * z * k, y), 1)

    # ------------------------------------------------------------------
    def draw_veil(self, c: pygame.Surface, world, cam, t: float) -> float:
        """Velo atmosférico según la capa en la que está la cámara. Devuelve la opacidad (0..1)."""
        if self.quality <= 0:
            return 0.0
        best = None
        for gi in world.interiors.values():
            d = gi.depth_of(cam.pos)
            if d > -80 and (best is None or d > best[1]):
                best = (gi, d)
        if best is None:
            return 0.0
        gi, depth = best
        ly = layer_at(depth)
        fog = max(0.0, min(0.94, (depth + 80.0) / 480.0))
        if fog <= 0.01:
            return 0.0
        size = c.get_size()
        level = max(1, min(15, int(round(fog * 16))))
        c.blit(self._mask(level, ly.color, size), (0, 0))
        if self.quality >= 2 and depth > -40:
            strip = self._band_strip(size)
            angle = gi.angle_of(cam.pos)
            wind = gi.wind_at(angle, depth)
            off = int((t * wind * 0.6 * cam.zoom + angle * 900) % size[0])
            vy = int((depth * 1.7 * cam.zoom) % size[1])
            for dy in (-size[1], 0):
                c.blit(strip, (-off, vy + dy))
        # Destello de un rayo cercano.
        for a, b, life in gi.strikes:
            if (b - cam.pos).length() < 500 and life > 0.15:
                c.blit(self._mask(4, (255, 250, 230), size), (0, 0))
                break
        return fog
