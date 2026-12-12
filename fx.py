"""Efectos visuales de ambiente (Etapa 10): sombras proyectadas, partículas
ambientales por bioma y temblor de cámara.

Todo respeta el estilo del juego: pixel art con tramado ordenado (Bayer),
sin desenfoques ni posprocesado de pantalla completa. Cada efecto se puede
apagar o reducir desde Ajustes.
"""
from __future__ import annotations

import math
import random

import pygame
from pygame.math import Vector2

import lighting

SHADOW_COL = (8, 6, 18)

# ---------------------------------------------------------------------------
# Sombras proyectadas sobre el terreno
# ---------------------------------------------------------------------------
class ShadowCaster:
    """Proyecta sombras tramadas sobre la franja superficial del terreno.

    La sombra se alarga hacia el lado contrario al Sol según la altura del
    objeto y la elevación del Sol en ese punto; en el lado nocturno no hay.
    """

    def __init__(self):
        self._patterns: dict = {}
        self.drawn = 0

    def _pattern(self, size, density: int) -> pygame.Surface:
        """Patrón alfa alineado con la pantalla: density/4 de los píxeles opacos (Bayer 2×2)."""
        key = (size, density)
        pat = self._patterns.get(key)
        if pat is None:
            pat = pygame.Surface(size, pygame.SRCALPHA)
            pat.fill((255, 255, 255, 0))
            order = ((0, 0), (1, 1), (1, 0), (0, 1))
            W, H = size
            for ox, oy in order[:density]:
                for y in range(oy, H, 2):
                    for x in range(ox, W, 2):
                        pat.set_at((x, y), (255, 255, 255, 255))
            self._patterns[key] = pat
        return pat

    def cast(self, c: pygame.Surface, planet, angle: float, half_w: float, height: float, cam,
             strength: float = 1.0) -> bool:
        lx, ly, _ = lighting.light_for(planet)
        n = planet.surface_normal(angle)
        t = Vector2(-n.y, n.x)
        elev = n.x * lx + n.y * ly
        if elev <= 0.05 or strength <= 0.05:
            return False
        along = t.x * lx + t.y * ly
        off = max(-3.0 * height, min(3.0 * height, -along / max(elev, 0.3) * height))
        a0, a1 = min(-half_w, -half_w + off), max(half_w, half_w + off)
        R = max(planet.height_at(angle), 1.0)
        steps = 7
        top, bot = [], []
        for i in range(steps + 1):
            s = a0 + (a1 - a0) * i / steps
            a = angle + s / R
            top.append(cam.world_to_screen(planet.surface_point(a, 0.7)))
            bot.append(cam.world_to_screen(planet.surface_point(a, -2.6)))
        pts = top + bot[::-1]
        xs = [p.x for p in pts]
        ys = [p.y for p in pts]
        W, H = c.get_size()
        rx0, ry0 = max(0, int(min(xs)) - 1), max(0, int(min(ys)) - 1)
        rx1, ry1 = min(W, int(max(xs)) + 2), min(H, int(max(ys)) + 2)
        if rx1 <= rx0 or ry1 <= ry0:
            return False
        tmp = pygame.Surface((rx1 - rx0, ry1 - ry0), pygame.SRCALPHA)
        tmp.fill((0, 0, 0, 0))
        pygame.draw.polygon(tmp, SHADOW_COL + (255,), [(p.x - rx0, p.y - ry0) for p in pts])
        density = 2 if (elev > 0.35 and strength > 0.6) else 1
        tmp.blit(self._pattern((W, H), density), (0, 0), pygame.Rect(rx0, ry0, rx1 - rx0, ry1 - ry0),
                 special_flags=pygame.BLEND_RGBA_MULT)
        c.blit(tmp, (rx0, ry0))
        self.drawn += 1
        return True


# ---------------------------------------------------------------------------
# Partículas ambientales por bioma
# ---------------------------------------------------------------------------
STYLE_BY_REGION = {
    "snow": ("snow_hills", "snow_tundra", "tundra", "glacier", "ice_spires", "frozen_sea", "crevasse_field"),
    "ember": ("lava_fields", "volcanic_peaks", "caldera_land", "ash_desert", "basalt_plains", "obsidian_ridges",
              "black_dunes"),
    "dust": ("desert", "badlands", "canyon", "plate_mesas", "rust_canyons", "slag_flats", "crater_field",
             "titan_plains", "iron_plains", "giant_mountains", "iron_mountains", "magnetic_spires", "highlands",
             "mountains"),
    "spore": ("jungle", "deep_forest", "swamp", "forest", "flower_fields", "meadow", "grassland", "verdant_hills",
              "hills"),
    "glow": ("glow_forest", "umbral_marsh", "methane_shore", "methane_sea", "shadow_highlands"),
    "glint": ("crystal_plains", "glass_dunes", "prism_spires", "shard_ridges", "geode_basins"),
}
STYLE_BY_BIOME = {"ice": "snow", "frost": "snow", "volcanic": "ember", "desert": "dust", "moon": "dust",
                  "asteroid": "dust", "belt": "dust", "garden": "spore", "fungal": "glow", "pearl": "glint"}
REGION_STYLE = {r: s for s, regions in STYLE_BY_REGION.items() for r in regions}

STYLE_COLORS = {
    "snow": ((236, 244, 255), (190, 214, 240)),
    "ember": ((255, 170, 70), (150, 140, 140)),
    "dust": ((214, 190, 150), (170, 150, 120)),
    "spore": ((220, 240, 140), (170, 220, 120)),
    "glow": ((120, 255, 230), (200, 140, 255)),
    "glint": ((255, 255, 255), (255, 190, 240)),
}


def ambient_style(planet, angle: float) -> str | None:
    if planet is None or planet.kind in ("star", "gas"):
        return None
    key = planet.region_key_at(angle)
    return REGION_STYLE.get(key) or STYLE_BY_BIOME.get(planet.biome.key)


class Mote:
    __slots__ = ("pos", "vel", "life", "phase", "kind")

    def __init__(self, pos, vel, life, phase, kind):
        self.pos, self.vel, self.life, self.phase, self.kind = pos, vel, life, phase, kind


class Ambient:
    """Motas que flotan cerca de la cámara según el bioma (nieve, ceniza, polvo, esporas...)."""

    COUNTS = (0, 55, 130)

    def __init__(self, seed: int = 7):
        self.level = 2
        self.motes: list[Mote] = []
        self.style = None
        self.rng = random.Random(seed)

    def _spawn(self, planet, cam, W, H, style, anywhere: bool) -> Mote | None:
        rng = self.rng
        for _ in range(6):
            sx = rng.uniform(-20, W + 20)
            sy = rng.uniform(-20, H + 20) if anywhere else rng.choice((rng.uniform(-20, 0), rng.uniform(H, H + 20),
                                                                       rng.uniform(-20, H + 20)))
            p = cam.screen_to_world(Vector2(sx, sy))
            la = planet.local_angle_of(p)
            alt = (p - planet.center).length() - planet.height_at(la)
            if 2.0 < alt < 150.0:
                kind = 1 if (style == "ember" and rng.random() < 0.45) else 0
                return Mote(p, Vector2(), rng.uniform(4.0, 9.0), rng.uniform(0, math.tau), kind)
        return None

    def update(self, dt: float, planet, angle: float, cam, size, t: float) -> None:
        W, H = size
        want = self.COUNTS[max(0, min(2, self.level))]
        style = ambient_style(planet, angle) if (want and cam.zoom >= 0.45) else None
        if style is None:
            self.motes.clear()
            self.style = None
            return
        if style != self.style:
            self.motes.clear()
            self.style = style
        keep = []
        for m in self.motes:
            m.life -= dt
            up = m.pos - planet.center
            r = up.length()
            if r < 1e-6 or m.life <= 0:
                continue
            up /= r
            tan = Vector2(-up.y, up.x)
            wob = math.sin(t * 1.3 + m.phase)
            if style == "snow":
                v = -up * 11.0 + tan * (6.0 + 6.0 * wob)
            elif style == "ember":
                v = up * 14.0 + tan * 5.0 * wob if m.kind == 0 else -up * 6.0 + tan * (4.0 + 3.0 * wob)
            elif style == "dust":
                v = tan * (22.0 + 6.0 * wob) + up * 2.0 * math.sin(t * 0.7 + m.phase * 2)
            elif style == "glint":
                v = tan * 2.0 * wob
            else:            # spore / glow
                v = tan * 5.0 * wob + up * 4.0 * math.sin(t * 0.9 + m.phase)
            m.pos += v * dt
            la = planet.local_angle_of(m.pos)
            alt = r - planet.height_at(la)
            s = cam.world_to_screen(m.pos)
            if alt < 0.5 or alt > 170 or not (-30 < s.x < W + 30 and -30 < s.y < H + 30):
                continue
            keep.append(m)
        self.motes = keep[:want]          # al bajar el nivel en Ajustes se recortan al momento
        tries = 0
        first = not self.motes
        while len(self.motes) < want and tries < want:
            tries += 1
            m = self._spawn(planet, cam, W, H, style, anywhere=first or tries % 3 == 0)
            if m is not None:
                self.motes.append(m)

    def draw(self, c: pygame.Surface, cam, t: float) -> int:
        if not self.motes:
            return 0
        W, H = c.get_size()
        a, b = STYLE_COLORS[self.style]
        n = 0
        big = cam.zoom >= 1.0
        for m in self.motes:
            s = cam.world_to_screen(m.pos)
            x, y = int(s.x), int(s.y)
            if not (0 <= x < W and 0 <= y < H):
                continue
            col = a if m.kind == 0 else b
            fade = min(1.0, m.life / 1.5)
            if self.style in ("glow", "glint", "spore"):
                tw = 0.5 + 0.5 * math.sin(t * (4.0 if self.style == "glint" else 2.0) + m.phase * 3)
                if self.style == "glint" and tw < 0.6:
                    continue
                fade *= 0.4 + 0.6 * tw
            if fade < 0.35 and (x + y) & 1:
                continue            # aparición y desaparición tramadas
            c.set_at((x, y), col)
            if big and self.style in ("snow", "glow") and fade > 0.7:
                if self.style == "glow" and int(t * 6 + m.phase) % 2 == 0:
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        if 0 <= x + dx < W and 0 <= y + dy < H and (x + dx + y + dy) & 1:
                            c.set_at((x + dx, y + dy), b)
                elif self.style == "snow" and x + 1 < W:
                    c.set_at((x + 1, y), b)
            n += 1
        return n


# ---------------------------------------------------------------------------
# Temblor de cámara
# ---------------------------------------------------------------------------
class Shake:
    """Trauma que decae: el desplazamiento crece con su cuadrado (golpes suaves apenas se notan)."""

    def __init__(self, seed: int = 11):
        self.trauma = 0.0
        self.enabled = True
        self.t = 0.0
        self.rng = random.Random(seed)

    def add(self, amount: float) -> None:
        if self.enabled:
            self.trauma = min(1.0, self.trauma + amount)

    def update(self, dt: float) -> None:
        self.t += dt
        self.trauma = max(0.0, self.trauma - dt * 1.6)

    def offset(self) -> Vector2:
        """Desplazamiento en píxeles de pantalla."""
        if not self.enabled or self.trauma <= 0.0:
            return Vector2()
        k = self.trauma * self.trauma * 5.0
        return Vector2(math.sin(self.t * 47.0) + self.rng.uniform(-0.4, 0.4),
                       math.cos(self.t * 53.0) + self.rng.uniform(-0.4, 0.4)) * k
