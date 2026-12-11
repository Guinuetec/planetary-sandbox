"""Orquestador del render del mundo (no contiene lógica de juego)."""
from __future__ import annotations

import math

import pygame
from pygame.math import Vector2

from background import Background
from planet_render import PlanetRenderer, _L

OUTLINE = (18, 14, 28)
SUIT = [(92, 88, 112), (160, 156, 178), (222, 218, 226), (250, 248, 240)]
VISOR = [(16, 26, 58), (34, 64, 120), (120, 200, 255)]
PACK = [(40, 60, 72), (70, 104, 112), (110, 150, 150)]
SCARF = [(150, 40, 60), (238, 92, 84), (255, 160, 120)]
SHARD = [(150, 96, 30), (255, 196, 80), (255, 240, 190)]


def _lerp_col(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


class Renderer:
    def __init__(self, canvas: pygame.Surface):
        self.canvas = canvas
        w, h = canvas.get_size()
        self.background = Background(w, h)
        self.planets = PlanetRenderer()
        self.show_fields = False

    def prepare(self, world) -> None:
        """Precalcula las texturas de todos los planetas (evita tirones al explorar)."""
        for p in world.planets:
            self.planets.visual(p)

    # ------------------------------------------------------------------
    def draw(self, world, player, cam, alpha: float) -> None:
        c = self.canvas
        t = world.time
        self.background.draw(c, cam, t)

        if self.show_fields:
            dom = player.gravity.dominant
            for p in world.planets:
                self.planets.draw_gravity_ring(c, p, cam, t, p is dom)

        for p in world.planets:
            if self.planets.draw_planet(c, p, cam, t):
                self.planets.draw_decorations(c, p, cam, t)

        for g in world.geysers:
            self._draw_geyser(g, cam, t)
        for s in world.shards:
            if not s.collected:
                self._draw_shard(s, cam, t)

        self._draw_particles(world.particles, cam)
        pos, up_angle = player.render_state(alpha)
        self._draw_shadow(player, pos, world, cam)
        self._draw_player(player, pos, up_angle, cam)

    # ------------------------------------------------------------------
    def _draw_particles(self, ps, cam) -> None:
        c = self.canvas
        W, H = c.get_size()
        z = cam.zoom
        for p in ps.items:
            s = cam.world_to_screen(p.pos)
            if not (0 <= s.x < W and 0 <= s.y < H):
                continue
            k = 1.0 - p.life / p.max_life
            col = _lerp_col(p.color, p.fade_color, k) if p.fade_color else p.color
            size = max(1, int(p.size * z * (1.0 - 0.5 * k)))
            if size == 1:
                c.set_at((int(s.x), int(s.y)), col)
            else:
                c.fill(col, (int(s.x - size / 2), int(s.y - size / 2), size, size))

    def _draw_geyser(self, g, cam, t: float) -> None:
        c = self.canvas
        base = cam.world_to_screen(g.base())
        W, H = c.get_size()
        if not (-20 < base.x < W + 20 and -20 < base.y < H + 20):
            return
        z = cam.zoom
        n = cam.world_vec_to_screen(g.normal())
        r = Vector2(-n.y, n.x)
        col = g.planet.biome.atmosphere
        dark = g.planet.biome.core[0]

        def tx(x, y):
            return (base.x + (r.x * x + n.x * y) * z, base.y + (r.y * x + n.y * y) * z)

        rim = [tx(-7, -1), tx(-5, 2), tx(-2.5, 2.6), tx(2.5, 2.6), tx(5, 2), tx(7, -1)]
        pygame.draw.polygon(c, OUTLINE, rim)
        pygame.draw.polygon(c, g.planet.biome.crust[2], [tx(-5.5, 0), tx(-4, 1.8), tx(4, 1.8), tx(5.5, 0)])
        pulse = 0.5 + 0.5 * math.sin(t * 5.0)
        glow = _lerp_col(dark, col, 0.55 + 0.45 * max(pulse, g.flash))
        pygame.draw.polygon(c, glow, [tx(-2.8, 1.0), tx(-1.8, 2.2), tx(1.8, 2.2), tx(2.8, 1.0)])
        if g.flash > 0:
            rad = int((6 + 14 * (1 - g.flash)) * z)
            ctr = tx(0, 2)
            pygame.draw.circle(c, col, (int(ctr[0]), int(ctr[1])), rad, 1)

    def _draw_shard(self, s, cam, t: float) -> None:
        c = self.canvas
        W, H = c.get_size()
        wp = s.position(t)
        p = cam.world_to_screen(wp)
        if not (-10 < p.x < W + 10 and -10 < p.y < H + 10):
            return
        z = cam.zoom
        up = cam.world_vec_to_screen(s.planet.radial(s.angle))
        rt = Vector2(-up.y, up.x)
        spin = math.cos(t * 3.0 + s.phase)
        h = 5.0 * z
        w = max(0.8, 3.2 * abs(spin)) * z
        pts = [p + up * h, p + rt * w, p - up * h, p - rt * w]
        # Halo tramado.
        rad = 8 * z
        for i in range(10):
            a = t * 0.8 + i * math.tau / 10 + s.phase
            q = p + Vector2(math.cos(a), math.sin(a)) * rad
            if 0 <= q.x < W and 0 <= q.y < H and (i + int(t * 6)) % 2 == 0:
                c.set_at((int(q.x), int(q.y)), SHARD[1])
        pygame.draw.polygon(c, OUTLINE, [p + up * (h + 1.5), p + rt * (w + 1.5), p - up * (h + 1.5), p - rt * (w + 1.5)])
        pygame.draw.polygon(c, SHARD[1], pts)
        lit_side = 1 if spin > 0 else -1
        pygame.draw.polygon(c, SHARD[2], [p + up * h, p + rt * (w * lit_side), p])
        pygame.draw.polygon(c, SHARD[0], [p - up * h, p - rt * (w * lit_side), p])

    def _draw_shadow(self, player, pos: Vector2, world, cam) -> None:
        planet = player.planet or player.gravity.dominant
        if planet is None:
            return
        la = planet.local_angle_of(pos)
        height = (pos - planet.center).length() - planet.height_at(la)
        if height > 90:
            return
        k = 1.0 - max(0.0, height) / 90.0
        ground = cam.world_to_screen(planet.surface_point(la, 0.3))
        n = cam.world_vec_to_screen(planet.surface_normal(la))
        t = Vector2(-n.y, n.x)
        half = (2.0 + 3.5 * k) * cam.zoom
        col = planet.biome.core[0]
        pygame.draw.line(self.canvas, col, ground - t * half, ground + t * half, max(1, int(1.6 * cam.zoom)))

    # ------------------------------------------------------------------
    def _draw_player(self, player, pos: Vector2, up_angle: float, cam) -> None:
        c = self.canvas
        z = cam.zoom
        base = cam.world_to_screen(pos)
        up = cam.world_vec_to_screen(Vector2(math.cos(up_angle), math.sin(up_angle)))
        right = Vector2(-up.y, up.x)
        f = player.facing
        sq = player.squash
        sx = z / math.sqrt(sq)
        sy = z * sq

        def tx(x, y):
            x *= f
            return (base.x + right.x * x * sx + up.x * y * sy, base.y + right.y * x * sx + up.y * y * sy)

        ls = cam.world_vec_to_screen(Vector2(_L[0], _L[1]))
        light = up.dot(ls) * 0.5 + right.dot(ls) * f * 0.3 + 0.55
        shade = 3 if light > 0.85 else (2 if light > 0.45 else 1)
        suit = SUIT[shade]
        suit_dark = SUIT[shade - 1]

        # Bufanda (detrás del cuerpo).
        pts = [cam.world_to_screen(p) for p in player.scarf.points]
        if len(pts) >= 2:
            wdt = max(1, int(1.8 * z))
            pygame.draw.lines(c, OUTLINE, False, pts, wdt + 2)
            pygame.draw.lines(c, SCARF[1], False, pts, wdt)
            pygame.draw.line(c, SCARF[2], pts[0], pts[1], max(1, wdt - 1))

        # Piernas animadas.
        if player.grounded:
            ph = player.walk_phase * math.tau
            s1 = math.sin(ph)
            legs = [((-1.4, 4.2), (-1.4 + s1 * 2.4, max(0.0, -math.cos(ph)) * 1.4)),
                    ((1.4, 4.2), (1.4 - s1 * 2.4, max(0.0, math.cos(ph)) * 1.4))]
        else:
            tuck = 1.6 if player.vel.dot(cam.screen_vec_to_world(up)) > 0 else 0.6
            legs = [((-1.4, 4.2), (-2.4, tuck)), ((1.4, 4.2), (1.8, tuck + 0.8))]
        lw = max(1, int(1.7 * z))
        for a, b in legs:
            pygame.draw.line(c, OUTLINE, tx(*a), tx(*b), lw + 2)
        for i, (a, b) in enumerate(legs):
            pygame.draw.line(c, suit_dark if i == 0 else suit, tx(*a), tx(*b), lw)

        # Mochila.
        pack = [tx(-3.0, 4.6), tx(-5.0, 5.0), tx(-5.0, 9.0), tx(-3.0, 9.4)]
        pygame.draw.polygon(c, OUTLINE, _grow(pack, 1.0))
        pygame.draw.polygon(c, PACK[1 if shade < 3 else 2], pack)

        # Cuerpo.
        body = [tx(-3.0, 3.4), tx(3.0, 3.4), tx(3.3, 7.6), tx(2.4, 9.4), tx(-2.4, 9.4), tx(-3.3, 7.6)]
        pygame.draw.polygon(c, OUTLINE, _grow(body, 1.0))
        pygame.draw.polygon(c, suit, body)
        pygame.draw.polygon(c, suit_dark, [tx(-3.0, 3.4), tx(3.0, 3.4), tx(3.1, 4.6), tx(-3.1, 4.6)])
        pygame.draw.line(c, SCARF[0], tx(-2.4, 9.2), tx(2.4, 9.2), max(1, int(1.2 * z)))

        # Casco y visor.
        hc = tx(0.2, 11.6)
        hr = max(2, int(3.9 * z))
        pygame.draw.circle(c, OUTLINE, (int(hc[0]), int(hc[1])), hr + 1)
        pygame.draw.circle(c, suit, (int(hc[0]), int(hc[1])), hr)
        vc = tx(1.4, 11.8)
        vr = max(1, int(2.5 * z))
        pygame.draw.circle(c, VISOR[0], (int(vc[0]), int(vc[1])), vr)
        if vr >= 2:
            pygame.draw.circle(c, VISOR[1], (int(vc[0]), int(vc[1])), max(1, vr - 1))
            hl = tx(2.2, 12.8)
            c.set_at((int(hl[0]), int(hl[1])), VISOR[2])

        # Antena con luz.
        a0 = tx(-1.2, 15.0)
        a1 = tx(-2.2, 17.8)
        pygame.draw.line(c, OUTLINE, a0, a1, max(1, int(z)))
        blink = 0.5 + 0.5 * math.sin(player.time * 4.0)
        tip = _lerp_col(SCARF[0], SCARF[2], blink)
        pygame.draw.circle(c, tip, (int(a1[0]), int(a1[1])), max(1, int(1.1 * z)))


def _grow(pts, px):
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    out = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        ln = math.hypot(dx, dy) or 1.0
        out.append((x + dx / ln * px, y + dy / ln * px))
    return out
