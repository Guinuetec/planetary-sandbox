"""Fondo espacial: nebulosa con tramado Bayer, estrellas con paralaje y sol."""
from __future__ import annotations

import math

import numpy as np
import pygame

import settings as S
from procgen import fbm

BAYER4 = (np.array([[0, 8, 2, 10],
                    [12, 4, 14, 6],
                    [3, 11, 1, 9],
                    [15, 7, 13, 5]], dtype=np.float32) + 0.5) / 16.0

# Nebulosa: dos tonos (violeta y verde azulado) por niveles de densidad.
NEBULA_RAMPS = np.array([
    [S.SPACE_COLOR, (17, 13, 36), (30, 20, 58), (52, 30, 82), (84, 44, 104)],
    [S.SPACE_COLOR, (9, 20, 34), (14, 36, 54), (22, 60, 76), (40, 92, 100)],
], dtype=np.uint8)


class Starfield:
    LAYERS = ((0.04, 260, 1), (0.10, 200, 1), (0.22, 90, 2))   # (paralaje, número, tamaño máx)
    TILE = 1400.0

    def __init__(self, seed: int = 7):
        rng = np.random.default_rng(seed)
        self.layers = []
        tints = np.array([(255, 255, 255), (190, 210, 255), (255, 226, 190), (200, 255, 240)], dtype=np.float32)
        for factor, count, size in self.LAYERS:
            pos = rng.uniform(-self.TILE / 2, self.TILE / 2, (count, 2)).astype(np.float32)
            bright = rng.uniform(0.25, 1.0, count).astype(np.float32) * (0.55 + factor * 2)
            col = tints[rng.integers(0, len(tints), count)]
            phase = rng.uniform(0, math.tau, count).astype(np.float32)
            speed = rng.uniform(0.6, 2.5, count).astype(np.float32)
            big = rng.random(count) < (0.06 if size > 1 else 0.0)
            self.layers.append((factor, pos, np.clip(bright, 0, 1), col, phase, speed, big))

    def draw(self, canvas: pygame.Surface, cam, t: float) -> None:
        w, h = canvas.get_size()
        arr = pygame.surfarray.pixels3d(canvas)
        c, s = math.cos(cam.rotation), math.sin(cam.rotation)
        for factor, pos, bright, col, phase, speed, big in self.layers:
            zoom = 1.0 + (cam.zoom - 1.0) * factor
            rel = pos - np.array([cam.pos.x * factor, cam.pos.y * factor], dtype=np.float32)
            rel = (rel + self.TILE / 2) % self.TILE - self.TILE / 2
            x = (rel[:, 0] * c - rel[:, 1] * s) * zoom + w / 2 + cam.pan.x * factor
            y = (rel[:, 0] * s + rel[:, 1] * c) * zoom + h / 2 + cam.pan.y * factor
            tw = bright * (0.75 + 0.25 * np.sin(t * speed + phase))
            xi = x.astype(np.int32)
            yi = y.astype(np.int32)
            ok = (xi >= 1) & (xi < w - 1) & (yi >= 1) & (yi < h - 1)
            colors = (col * tw[:, None]).astype(np.int32)
            xi, yi, colors, bg = xi[ok], yi[ok], colors[ok], big[ok]
            cur = arr[xi, yi].astype(np.int32)
            arr[xi, yi] = np.maximum(cur, colors).astype(np.uint8)
            if bg.any():
                half = (colors[bg] * 0.45).astype(np.int32)
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    xx, yy = xi[bg] + dx, yi[bg] + dy
                    cur = arr[xx, yy].astype(np.int32)
                    arr[xx, yy] = np.maximum(cur, half).astype(np.uint8)
        del arr


class Nebula:
    """Densidad de nebulosa enlosable, muestreada a media resolución cada frame.

    El tramado se aplica en espacio de pantalla, por lo que el patrón no
    "baila" cuando la cámara gira.
    """
    TEX = 256
    PARALLAX = 0.03
    WORLD_SCALE = 3.2   # unidades de mundo por texel

    def __init__(self, w: int, h: int, seed: int = 3):
        n = self.TEX
        coords = np.arange(n, dtype=np.float32)
        X = coords[:, None]
        Y = coords[None, :]
        period = 8
        f = n / period
        d = fbm(X / f, Y / f, seed, 5, period)
        d2 = fbm(X / f + 3.7, Y / f + 1.3, seed + 31, 3, period)
        dens = np.clip((d - 0.42) * 2.4, 0, 1) ** 1.4
        self.flat_dens = (dens * 4.0).astype(np.float32).ravel()
        self.flat_hue = ((d2 > 0.52).astype(np.int32) * 5).ravel()
        self.flat_ramps = NEBULA_RAMPS.reshape(-1, 3)
        self.lw = w // 2
        self.lh = h // 2
        self.low = pygame.Surface((self.lw, self.lh))
        xs = np.arange(self.lw, dtype=np.float32)[:, None] - self.lw / 2 + 0.5
        ys = np.arange(self.lh, dtype=np.float32)[None, :] - self.lh / 2 + 0.5
        self.xs, self.ys = np.broadcast_arrays(xs * 2.0, ys * 2.0)
        bx = np.arange(self.lw)[:, None] % 4
        by = np.arange(self.lh)[None, :] % 4
        self.bayer = BAYER4[bx, by].astype(np.float32)

    def draw(self, canvas: pygame.Surface, cam) -> None:
        c, s = math.cos(-cam.rotation), math.sin(-cam.rotation)
        zoom = 1.0 + (cam.zoom - 1.0) * 0.08
        sx = (self.xs - cam.pan.x * 0.05) / zoom
        sy = (self.ys - cam.pan.y * 0.05) / zoom
        wx = (sx * c - sy * s) + cam.pos.x * self.PARALLAX
        wy = (sx * s + sy * c) + cam.pos.y * self.PARALLAX
        ix = (wx * (1.0 / self.WORLD_SCALE)).astype(np.int32) & (self.TEX - 1)
        iy = (wy * (1.0 / self.WORLD_SCALE)).astype(np.int32) & (self.TEX - 1)
        flat = ix * self.TEX + iy
        lvl = (np.take(self.flat_dens, flat) + self.bayer).astype(np.int32)
        np.minimum(lvl, 4, out=lvl)
        rgb = self.flat_ramps[lvl + np.take(self.flat_hue, flat)]
        pygame.surfarray.blit_array(self.low, rgb)
        pygame.transform.scale(self.low, canvas.get_size(), canvas)


class Sun:
    """Sol lejano en la dirección de la luz: gira con la cámara, igual que la iluminación."""

    def __init__(self):
        r = 46
        size = r * 2 + 1
        self.surf = pygame.Surface((size, size), pygame.SRCALPHA)
        arr = np.zeros((size, size, 4), dtype=np.uint8)
        yy, xx = np.mgrid[0:size, 0:size]
        d = np.sqrt((xx - r) ** 2 + (yy - r) ** 2) / r
        bay = BAYER4[xx % 4, yy % 4]
        core = d < 0.2
        glow = np.clip(1.0 - d, 0, 1) ** 2.2
        halo = (glow * 0.9 > bay) & ~core
        arr[..., :3] = (255, 214, 150)
        arr[..., 3] = np.where(halo, 70, 0)
        arr[d < 0.42, 3] = np.where(arr[d < 0.42, 3] > 0, 120, 0)
        arr[core] = (255, 246, 220, 255)
        ring = (d >= 0.2) & (d < 0.26)
        arr[ring] = (255, 220, 160, 255)
        pix = pygame.surfarray.pixels3d(self.surf)
        alp = pygame.surfarray.pixels_alpha(self.surf)
        pix[...] = arr[..., :3].transpose(1, 0, 2)
        alp[...] = arr[..., 3].T
        del pix, alp

    def draw(self, canvas: pygame.Surface, cam) -> None:
        lx, ly, _ = S.LIGHT_DIR
        d = cam.world_vec_to_screen(pygame.math.Vector2(lx, ly))
        if d.length_squared() < 1e-6:
            return
        d = d.normalize()
        w, h = canvas.get_size()
        pos = pygame.math.Vector2(w / 2, h / 2) + d * (min(w, h) * 0.4) + cam.pan * 0.05
        rect = self.surf.get_rect(center=(int(pos.x), int(pos.y)))
        canvas.blit(self.surf, rect)


class Background:
    def __init__(self, w: int, h: int):
        self.nebula = Nebula(w, h)
        self.stars = Starfield()
        self.sun = Sun()

    def draw(self, canvas: pygame.Surface, cam, t: float) -> None:
        self.nebula.draw(canvas, cam)
        self.stars.draw(canvas, cam, t)
        self.sun.draw(canvas, cam)
