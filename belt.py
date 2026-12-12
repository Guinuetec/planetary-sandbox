"""Cinturón de asteroides: miles de rocas que orbitan el Sol entre el gigante
gaseoso y los mundos exteriores.

Cada roca gira alrededor del Sol con la velocidad angular de una órbita
circular (ω ∝ r^-1.5), así que las interiores adelantan a las exteriores. Los
asteroides en los que se puede aterrizar son cuerpos completos
(system_config.BELT_BODIES).

Hay dos clases de rocas:
- **peligrosas** (HAZARDS, tamaño 14–46): siempre las mismas para una semilla,
  sea cual sea el ajuste de densidad. Chocan con la nave, el robot y las rocas
  lanzadas, se rompen y vuelven a formarse al cabo de BROKEN_TIME segundos;
- **grava** decorativa (tamaño ≤ GRAVEL_MAX), sin colisión. Su número y el del
  polvo dependen del ajuste de densidad (settings.BELT_ROCKS, settings.BELT_DUST).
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
HAZARDS = 160               # rocas con colisión (independientes del ajuste de densidad)
GRAVEL_MAX = 12.0           # tamaño máximo de la grava decorativa
BROKEN_TIME = 90.0          # segundos hasta que una roca rota vuelve a estar
HIT_SCALE = 0.8             # radio de choque = tamaño · HIT_SCALE (el contorno va de 0,62 a 1)
CLEAR_MARGIN = 320.0        # zona despejada alrededor de los asteroides aterrizables
CLEAR_FADE = 140.0          # en este borde las rocas peligrosas se encogen hasta desaparecer


class Belt:
    def __init__(self, inner: float, outer: float, seed: int = 4242, rocks: int | None = None,
                 dust: int | None = None, clear=()):
        self.inner = float(inner)
        # Zonas despejadas (x, y, radio): alrededor de cada asteroide aterrizable no hay rocas
        # peligrosas, para que aterrizar y despegar sea seguro (convención de juego, como el anclaje).
        self.clear = [(float(x), float(y), float(r)) for x, y, r in clear]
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
        self.size = (rng.pareto(2.4, n) * 8 + 4).clip(4, GRAVEL_MAX).astype(np.float32)
        self.spin = rng.uniform(-0.6, 0.6, n).astype(np.float32)
        self.spin0 = rng.uniform(0, math.tau, n).astype(np.float32)
        # Contorno irregular de cada roca (radios relativos por vértice).
        self.shape = rng.uniform(0.62, 1.0, (n, VERTS)).astype(np.float32)
        # Rocas peligrosas: generador propio, así no cambian con la densidad.
        hr = np.random.default_rng(seed + 7)
        k = HAZARDS
        h_r = np.clip(mid + hr.normal(0, half * 0.45, k), self.inner + 40, self.outer - 40)
        h_phase = hr.uniform(0, math.tau, k)
        h_size = hr.uniform(14, 46, k) ** 1.0
        self.n_gravel = n
        self.r = np.concatenate([self.r, h_r.astype(np.float32)])
        self.phase = np.concatenate([self.phase, h_phase.astype(np.float32)])
        self.omega = (OMEGA_REF * (self.inner / self.r) ** 1.5).astype(np.float32)
        self.size = np.concatenate([self.size, h_size.astype(np.float32)])
        self.spin = np.concatenate([self.spin, hr.uniform(-0.4, 0.4, k).astype(np.float32)])
        self.spin0 = np.concatenate([self.spin0, hr.uniform(0, math.tau, k).astype(np.float32)])
        self.shape = np.concatenate([self.shape, hr.uniform(0.62, 1.0, (k, VERTS)).astype(np.float32)])
        self.broken = np.zeros(k, dtype=np.float32)       # >0: rota, segundos hasta volver
        self.hits = 0                                     # choques registrados (pruebas, rendimiento)
        self.dust_r = np.clip(mid + rng.normal(0, half * 0.6, m), self.inner, self.outer).astype(np.float32)
        self.dust_phase = rng.uniform(0, math.tau, m).astype(np.float32)
        self.dust_omega = (OMEGA_REF * (self.inner / self.dust_r) ** 1.5).astype(np.float32)
        self._ang = np.linspace(0, math.tau, VERTS, endpoint=False).astype(np.float32)

    @property
    def count(self) -> int:
        return len(self.r)

    @property
    def hazard_slice(self) -> slice:
        return slice(self.n_gravel, len(self.r))

    def update(self, dt: float) -> None:
        if self.broken.any():
            self.broken = np.maximum(0.0, self.broken - dt)

    def hazard_state(self, t: float):
        """(posiciones (K,2), radios de choque (K,), velocidades (K,2), activas (K,)) en el instante t."""
        hs = self.hazard_slice
        r, a = self.r[hs].astype(np.float64), (self.phase[hs] + self.omega[hs] * t).astype(np.float64)
        w = self.omega[hs].astype(np.float64)
        c, s = np.cos(a), np.sin(a)
        pos = np.stack([r * c, r * s], axis=1)
        vel = np.stack([-r * w * s, r * w * c], axis=1)
        k = self._clear_scale(pos)
        return pos, self.size[hs].astype(np.float64) * HIT_SCALE * k, vel, (self.broken <= 0.0) & (k > 0.05)

    def _clear_scale(self, pos: np.ndarray) -> np.ndarray:
        """1 lejos de las zonas despejadas, 0 dentro; las rocas se encogen en el borde."""
        k = np.ones(len(pos))
        for x, y, R in self.clear:
            d = np.hypot(pos[:, 0] - x, pos[:, 1] - y)
            k = np.minimum(k, np.clip((d - (R - CLEAR_FADE)) / CLEAR_FADE, 0.0, 1.0))
        return k

    def near_ring(self, x: float, y: float, margin: float) -> bool:
        d = math.hypot(x, y)
        return self.inner - margin <= d <= self.outer + margin

    def hit_test(self, x: float, y: float, radius: float, t: float) -> int:
        """Índice (entre las peligrosas) de la roca que toca un círculo, o -1."""
        if not self.near_ring(x, y, radius + 60):
            return -1
        pos, rad, _, ok = self.hazard_state(t)
        d = np.hypot(pos[:, 0] - x, pos[:, 1] - y) - rad - radius
        d[~ok] = np.inf
        i = int(np.argmin(d))
        return i if d[i] < 0.0 else -1

    def shatter(self, i: int) -> None:
        self.broken[i] = BROKEN_TIME
        self.hits += 1

    def avoidance(self, x: float, y: float, vx: float, vy: float, radius: float, t: float,
                  look: float) -> tuple[float, float]:
        """Desvío lateral (unitario · urgencia 0..1) para no chocar con la roca más amenazante.

        Mira 'look' unidades hacia delante en un pasillo del ancho de la nave más un margen.
        """
        speed = math.hypot(vx, vy)
        if speed < 1.0 or not self.near_ring(x, y, look + 60):
            return 0.0, 0.0
        fx, fy = vx / speed, vy / speed
        pos, rad, hv, ok = self.hazard_state(t)
        dx, dy = pos[:, 0] - x, pos[:, 1] - y
        ahead = dx * fx + dy * fy
        side = dx * -fy + dy * fx
        clear = rad + radius + 28.0
        m = ok & (ahead > -rad) & (ahead < look) & (np.abs(side) < clear)
        if not m.any():
            return 0.0, 0.0
        i = int(np.flatnonzero(m)[np.argmin(ahead[m])])
        urgency = float(min(1.0, (1.0 - max(0.0, ahead[i]) / look) * 1.6 + 0.25))
        sgn = -1.0 if side[i] > 0 else 1.0          # al lado contrario de la roca
        return -fy * sgn * urgency, fx * sgn * urgency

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
        size = self.size
        if self.clear:
            size = size.copy()
            size[self.n_gravel:] *= self._clear_scale(pos[self.n_gravel:]).astype(np.float32)
        rad = size * z
        ok = (sx > -rad) & (sx < W + rad) & (sy > -rad) & (sy < H + rad)
        ok[self.n_gravel:] &= (self.broken <= 0.0) & (size[self.n_gravel:] > 0.5)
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
