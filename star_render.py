"""Render procedural de estrellas (sin imágenes).

La estrella es un cuerpo esférico del mundo: su disco se dibuja por píxel
con NumPy a partir de texturas polares de ruido precalculadas:

  * Plasma: dos capas de ruido fBm que giran en sentidos opuestos sobre el
    disco (con escorzo esférico hacia el limbo), más un "hervor" de celdas
    que cambian de fase con el tiempo (granulación).
  * Oscurecimiento del limbo: I = a + b·cos(θ) como en una fotosfera real.
  * Manchas solares lentas en una tercera capa de baja frecuencia.
  * Corona: halo exponencial con rayos angulares animados, protuberancias
    en el limbo y tramado Bayer en pantalla, mezclado de forma aditiva.

El color sale de la temperatura (aproximación de cuerpo negro), así que una
estrella más fría es anaranjada y una más caliente, azulada. Con el disco
muy grande en pantalla el cálculo se hace a media resolución.
"""
from __future__ import annotations

import math

import numpy as np
import pygame

import settings as S
from background import BAYER4
from procgen import fbm

TAU = math.tau
NT = 512        # resolución angular de las texturas polares
TEXN = 320      # resolución de las texturas cartesianas del disco
TEXR = 1.25     # semiancho (en radios) cubierto por esas texturas


def blackbody(temp: float) -> tuple[int, int, int]:
    """Color aproximado de un cuerpo negro a temp kelvin (algoritmo de T. Helland)."""
    t = max(1000.0, min(40000.0, temp)) / 100.0
    if t <= 66:
        r = 255.0
        g = 99.4708025861 * math.log(t) - 161.1195681661
        b = 0.0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307
    else:
        r = 329.698727446 * (t - 60) ** -0.1332047592
        g = 288.1221695283 * (t - 60) ** -0.0755148492
        b = 255.0
    return tuple(int(max(0, min(255, v))) for v in (r, g, b))


# Rampa base de una estrella tipo Sol (5800 K): rojo profundo -> naranja -> amarillo -> blanco.
_BASE_RAMP = np.array([(96, 14, 4), (168, 40, 8), (222, 82, 14), (250, 132, 26), (255, 178, 52),
                       (255, 214, 98), (255, 238, 164), (255, 252, 228)], dtype=np.float32)


def star_ramp(temp: float, levels: int = 8) -> np.ndarray:
    """Rampa de sombra -> luz para el plasma, teñida por el color de cuerpo negro."""
    tint = np.array(blackbody(temp), dtype=np.float32) / np.array(blackbody(5800), dtype=np.float32)
    tint /= max(1.0, float(tint.max()))
    ramp = _BASE_RAMP * tint[None, :]
    # Las estrellas calientes tienden al blanco azulado, las frías al rojo.
    if temp > 5800:
        ramp = ramp + (255 - ramp) * min(0.6, (temp - 5800) / 15000)
    idx = np.linspace(0, len(_BASE_RAMP) - 1, levels)
    out = np.array([ramp[int(round(i))] for i in idx])
    return np.clip(out, 0, 255).astype(np.uint8)


class StarVisual:
    LEVELS = 8

    def __init__(self, planet):
        self.R = float(planet.radius)
        self.seed = planet.seed
        self.corona = S.STAR_CORONA
        self.ramp = star_ramp(planet.temperature, self.LEVELS)
        self.glow = np.array(blackbody(planet.temperature), dtype=np.float32)
        self.corona_col = self.ramp[4].astype(np.float32)
        self.inner_col = self.ramp[6].astype(np.float32)
        sd = planet.seed
        # Texturas cartesianas del disco (sin singularidad en el centro).
        c = np.linspace(-TEXR, TEXR, TEXN, dtype=np.float32)
        X, Y = np.meshgrid(c, c, indexing="ij")
        self.p1 = fbm(X * 4 + 11, Y * 4 + 7, sd, 5).astype(np.float32)
        self.p2 = fbm(X * 9 + 31, Y * 9 + 3, sd + 7, 4).astype(np.float32)
        self.spots = fbm(X * 1.6 + 51, Y * 1.6 + 19, sd + 13, 3).astype(np.float32)
        rng = np.random.default_rng(sd)
        self.boil = rng.uniform(0, TAU, (TEXN, TEXN)).astype(np.float32)
        # Rayos de la corona (solo dependen del ángulo).
        a = np.linspace(0, TAU, NT, endpoint=False)
        self.rays = (fbm(np.cos(a) * 6 + 3, np.sin(a) * 6 + 5, sd + 21, 4) - 0.35).clip(0, 1).astype(np.float32) * 1.7
        # Altura de las protuberancias en el limbo (fracción del radio).
        self.prom = (np.clip(fbm(np.cos(a) * 10 + 9, np.sin(a) * 10 + 1, sd + 33, 3) - 0.52, 0, 1) * 0.5).astype(np.float32)

    # ------------------------------------------------------------------
    def draw(self, canvas: pygame.Surface, planet, cam, t: float) -> bool:
        z = cam.zoom
        sc = cam.world_to_screen(planet.center)
        R = self.R
        reach = R * (1.0 + self.corona)
        ext = reach * z
        W, H = canvas.get_size()
        x0 = max(0, int(sc.x - ext))
        x1 = min(W, int(sc.x + ext) + 1)
        y0 = max(0, int(sc.y - ext))
        y1 = min(H, int(sc.y + ext) + 1)
        if x0 >= x1 or y0 >= y1:
            return False
        if R * z < 2.5:
            self._draw_tiny(canvas, sc, R * z, t)
            return True
        nx, ny = x1 - x0, y1 - y0
        step = 2 if nx * ny > 50000 else 1
        gx = np.arange(x0, x1, step, dtype=np.float32) + np.float32(0.5 * step - sc.x)
        gy = np.arange(y0, y1, step, dtype=np.float32) + np.float32(0.5 * step - sc.y)
        X = gx[:, None] / np.float32(z * R)
        Y = gy[None, :] / np.float32(z * R)
        q = np.sqrt(X * X + Y * Y)
        ang = np.arctan2(Y, X) - np.float32(cam.rotation + planet.spin_angle)
        X = X + np.zeros_like(Y)
        Y = Y + np.zeros_like(X)
        ti = ((ang * np.float32(NT / TAU)).astype(np.int32)) % NT
        bx = (np.arange(x0, x1, step) // step & 3)[:, None]
        by = (np.arange(y0, y1, step) // step & 3)[None, :]
        bay = BAYER4[bx, by]

        disc = q < 1.0
        # --- Fotosfera -----------------------------------------------------
        qc = np.minimum(q, np.float32(0.999))
        mu = np.sqrt(1.0 - qc * qc)
        # Escorzo: cerca del limbo el detalle se comprime, como en una esfera.
        k = np.float32(1.0) / (np.float32(0.55) + np.float32(0.45) * mu)
        u, v = X * k, Y * k
        rot = cam.rotation + planet.spin_angle
        tex = np.float32((TEXN - 1) / (2 * TEXR))

        def look(arr, ang):
            ca, sa = np.float32(math.cos(ang)), np.float32(math.sin(ang))
            iu = ((u * ca + v * sa + np.float32(TEXR)) * tex).astype(np.int32)
            iv = ((v * ca - u * sa + np.float32(TEXR)) * tex).astype(np.int32)
            np.clip(iu, 0, TEXN - 1, out=iu)
            np.clip(iv, 0, TEXN - 1, out=iv)
            return arr[iu, iv], iu, iv

        v1, iu, iv = look(self.p1, rot + t * 0.05)
        v2, _, _ = look(self.p2, rot - t * 0.08)
        sp, _, _ = look(self.spots, rot + t * 0.02)
        boil = np.sin(np.float32(t * 2.3) + self.boil[iu, iv]) * np.float32(0.06)
        plasma = v1 * np.float32(0.6) + v2 * np.float32(0.4) + boil
        limb = np.float32(0.38) + np.float32(0.62) * mu
        val = limb * (np.float32(0.62) + (plasma - np.float32(0.5)) * np.float32(1.25))
        val = np.where(sp > 0.74, val * np.float32(0.45), val)
        lvl = (val * np.float32(self.LEVELS - 1) + bay - np.float32(0.25)).astype(np.int32)
        np.clip(lvl, 0, self.LEVELS - 1, out=lvl)
        col = self.ramp[lvl].astype(np.float32)

        # --- Corona ---------------------------------------------------------
        out = np.maximum(q - np.float32(1.0), np.float32(0.0))
        rot = int(t * 2.0) % NT
        rays = self.rays[(ti + rot) % NT]
        flick = np.float32(0.9 + 0.1 * math.sin(t * 1.7))
        halo = np.exp(-out * np.float32(4.0)) * (np.float32(0.7) + rays * np.exp(-out * np.float32(1.6)))
        ph = self.prom[(ti + rot // 2) % NT] * np.float32(1.0 + 0.15 * math.sin(t * 0.9))
        prom = np.where(out < ph, np.float32(1.4) * (np.float32(1.0) - out / np.maximum(ph, np.float32(1e-3))),
                        np.float32(0.0))
        ring = (q >= 1.0) & (q < np.float32(1.0 + self.corona))
        strength = (halo * flick + prom) * ring
        dither = strength > bay * np.float32(0.8)
        amt = (np.clip(strength, 0, 1.4) * dither)[..., None]
        # Resplandor continuo pegado al limbo (sin tramado).
        glow = (np.exp(-out * np.float32(14.0)) * np.float32(0.8) * ring)[..., None]

        if step > 1:
            col = np.repeat(np.repeat(col, step, 0), step, 1)[:nx, :ny]
            amt = np.repeat(np.repeat(amt, step, 0), step, 1)[:nx, :ny]
            glow = np.repeat(np.repeat(glow, step, 0), step, 1)[:nx, :ny]
            disc = np.repeat(np.repeat(disc, step, 0), step, 1)[:nx, :ny]
        arr = pygame.surfarray.pixels3d(canvas)
        region = arr[x0:x1, y0:y1]
        base = region.astype(np.float32)
        add = base + amt * self.corona_col + glow * self.inner_col
        res = np.where(disc[..., None], col, add)
        np.clip(res, 0, 255, out=res)
        region[...] = res.astype(np.uint8)
        del region, arr
        return True

    def _draw_tiny(self, canvas, sc, rpx: float, t: float) -> None:
        """Vista de sistema: un punto brillante con destello en cruz."""
        x, y = int(sc.x), int(sc.y)
        c = tuple(int(v) for v in self.ramp[-2])
        glow = tuple(int(v) for v in self.corona_col)
        r = max(1, int(rpx))
        arm = r + 3 + int(1.5 * math.sin(t * 2.0))
        pygame.draw.line(canvas, glow, (x - arm, y), (x + arm, y))
        pygame.draw.line(canvas, glow, (x, y - arm), (x, y + arm))
        pygame.draw.circle(canvas, c, (x, y), r)
