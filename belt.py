"""Cinturón de asteroides: miles de rocas que orbitan el Sol entre el gigante
gaseoso y los mundos exteriores.

Las rocas del cinturón son decorativas (no tienen colisión: atravesarlo es
seguro), pero se mueven de verdad: cada una gira alrededor del Sol con la
velocidad angular de una órbita circular (ω ∝ r^-1.5), así que las interiores
adelantan a las exteriores. Los asteroides en los que se puede aterrizar son
cuerpos completos (system_config.BELT_BODIES).

El número de rocas y de motas de polvo es configurable (settings.BELT_ROCKS,
settings.BELT_DUST) para equipos lentos.
"""
from __future__ import annotations

import math

import numpy as np
import pygame

import settings as S

# Rampa de la roca (sombra -> luz) y del polvo.
ROCK_RAMP = np.array([(28, 22, 22), (52, 42, 38), (84, 70, 60), (120, 102, 86), (164, 142, 118)], dtype=np.int32)
DUST = np.array((150, 130, 112), dtype=np.int32)
OUTLINE = (10, 8, 14)
OMEGA_REF = 0.004           # rad/s en el radio interior
VERTS = 7


class Belt:
    def __init__(self, inner: float, outer: float, seed: int = 4242, rocks: int | None = None,
                 dust: int | None = None):
        self.inner = float(inner)
        self.outer = float(outer)
        self.seed = seed
        rng = np.random.default_rng(seed)
        n = S.BELT_ROCKS if rocks is None else rocks
        m = S.BELT_DUST if dust is None else dust
        mid, half = (self.inner + self.outer) / 2, (self.outer - self.inner) / 2
        # Más denso en el centro del anillo.
        self.r = np.clip(mid + rng.normal(0, half * 0.45, n), self.inner, self.outer).astype(np.float32)
        self.phase = rng.uniform(0, math.tau, n).astype(np.float32)
        self.omega = (OMEGA_REF * (self.inner / self.r) ** 1.5).astype(np.float32)
        self.size = (rng.pareto(2.4, n) * 8 + 4).clip(4, 60).astype(np.float32)
        self.spin = rng.uniform(-0.6, 0.6, n).astype(np.float32)
        self.spin0 = rng.uniform(0, math.tau, n).astype(np.float32)
        # Contorno irregular de cada roca (radios relativos por vértice).
        self.shape = rng.uniform(0.62, 1.0, (n, VERTS)).astype(np.float32)
        self.dust_r = np.clip(mid + rng.normal(0, half * 0.6, m), self.inner, self.outer).astype(np.float32)
        self.dust_phase = rng.uniform(0, math.tau, m).astype(np.float32)
        self.dust_omega = (OMEGA_REF * (self.inner / self.dust_r) ** 1.5).astype(np.float32)
        self._ang = np.linspace(0, math.tau, VERTS, endpoint=False).astype(np.float32)

    @property
    def count(self) -> int:
        return len(self.r)

    def contains(self, x: float, y: float) -> bool:
        d = math.hypot(x, y)
        return self.inner <= d <= self.outer

    def positions(self, t: float) -> np.ndarray:
        a = self.phase + self.omega * t
        return np.stack([self.r * np.cos(a), self.r * np.sin(a)], axis=1)

    # ------------------------------------------------------------------
    def draw(self, c: pygame.Surface, cam, t: float) -> int:
        """Dibuja las rocas visibles. Devuelve cuántas se han dibujado."""
        W, H = c.get_size()
        z = cam.zoom
        cx, cy = cam.pos.x, cam.pos.y
        # Descarte rápido: el anillo entero queda fuera de la vista.
        view = math.hypot(W, H) / z * 0.6
        d = math.hypot(cx, cy)
        if d + view < self.inner or d - view > self.outer:
            return 0
        cs, sn = cam._cos, cam._sin
        ox, oy = cam.center.x + cam.pan.x, cam.center.y + cam.pan.y

        def to_screen(x, y):
            rx, ry = (x - cx) * z, (y - cy) * z
            return rx * cs - ry * sn + ox, rx * sn + ry * cs + oy

        # Polvo: un píxel por mota.
        a = self.dust_phase + self.dust_omega * t
        sx, sy = to_screen(self.dust_r * np.cos(a), self.dust_r * np.sin(a))
        ok = (sx >= 0) & (sx < W) & (sy >= 0) & (sy < H)
        if ok.any():
            arr = pygame.surfarray.pixels3d(c)
            xi, yi = sx[ok].astype(np.int32), sy[ok].astype(np.int32)
            k = 0.55 if z > 0.05 else 0.8
            arr[xi, yi] = np.maximum(arr[xi, yi], (DUST * k).astype(np.uint8))
            del arr
        pos = self.positions(t)
        sx, sy = to_screen(pos[:, 0], pos[:, 1])
        rad = self.size * z
        ok = (sx > -rad) & (sx < W + rad) & (sy > -rad) & (sy < H + rad)
        idx = np.flatnonzero(ok)
        if len(idx) == 0:
            return 0
        # Iluminación: cara hacia el Sol (en el origen).
        drawn = 0
        small = idx[rad[idx] < 1.6]
        if len(small):
            arr = pygame.surfarray.pixels3d(c)
            xi = sx[small].astype(np.int32).clip(0, W - 1)
            yi = sy[small].astype(np.int32).clip(0, H - 1)
            arr[xi, yi] = ROCK_RAMP[3].astype(np.uint8)
            del arr
            drawn += len(small)
        big = idx[rad[idx] >= 1.6]
        if len(big) > 900:
            big = big[np.argsort(-rad[big])[:900]]
        for i in big:
            x, y, r = float(sx[i]), float(sy[i]), float(rad[i])
            px, py = float(pos[i, 0]), float(pos[i, 1])
            # Dirección al Sol en pantalla.
            ln = math.hypot(px, py) or 1.0
            lx, ly = -px / ln, -py / ln
            slx, sly = lx * cs - ly * sn, lx * sn + ly * cs
            if r < 3.0:
                pygame.draw.circle(c, tuple(ROCK_RAMP[2]), (int(x), int(y)), max(1, int(r)))
                c.set_at((int(x + slx * r * 0.5), int(y + sly * r * 0.5)), tuple(ROCK_RAMP[4]))
                drawn += 1
                continue
            rot = self.spin0[i] + self.spin[i] * t
            ang = self._ang + rot
            rr = self.shape[i] * r
            pts = [(x + math.cos(a_) * q, y + math.sin(a_) * q) for a_, q in zip(ang.tolist(), rr.tolist())]
            pygame.draw.polygon(c, OUTLINE, [(px_ + (px_ - x) * 0.12, py_ + (py_ - y) * 0.12) for px_, py_ in pts])
            pygame.draw.polygon(c, tuple(ROCK_RAMP[1]), pts)
            # Media cara iluminada y un brillo en el borde hacia el Sol.
            lit = [(x + slx * r * 0.18 + (px_ - x) * 0.78, y + sly * r * 0.18 + (py_ - y) * 0.78) for px_, py_ in pts]
            pygame.draw.polygon(c, tuple(ROCK_RAMP[2]), lit)
            hi = [(x + slx * r * 0.42 + (px_ - x) * 0.42, y + sly * r * 0.42 + (py_ - y) * 0.42) for px_, py_ in pts]
            pygame.draw.polygon(c, tuple(ROCK_RAMP[3]), hi)
            if r > 8:
                for j in range(2):
                    q = (self.shape[i, j] - 0.6) * 2.4
                    cxr = x + math.cos(rot + j * 2.4) * r * 0.35 * q
                    cyr = y + math.sin(rot + j * 2.4) * r * 0.35 * q
                    pygame.draw.circle(c, tuple(ROCK_RAMP[1]), (int(cxr), int(cyr)), max(1, int(r * 0.14)))
            drawn += 1
        return drawn
