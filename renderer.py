"""Orquestador del render del mundo (no contiene lógica de juego)."""
from __future__ import annotations

import math

import numpy as np
import pygame
from pygame.math import Vector2

from background import Background
from orbital import conic_points, orbital_elements
from pixelfont import PixelFont
import lighting
from atmosphere import camera_sky
from economy import MINERALS
from planet_render import PlanetRenderer
from robot_render import draw_robot
from ship_render import draw_ship
from gas_render import GasRenderer
from fx import Ambient, ShadowCaster
import settings as _S
from rocks import FLYING

OUTLINE = (18, 14, 28)
SHARD = [(150, 96, 30), (255, 196, 80), (255, 240, 190)]
ROCK = [(46, 40, 44), (98, 88, 86), (150, 138, 128), (200, 190, 176)]
ORBIT_MOON = (120, 170, 255)
ORBIT_ROCK = (140, 230, 200)
PREDICT = [(255, 214, 110), (255, 150, 80)]
LAUNCH = [(60, 40, 20), (255, 196, 80), (255, 240, 190)]


def _lerp_col(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


class Renderer:
    def __init__(self, canvas: pygame.Surface):
        self.canvas = canvas
        w, h = canvas.get_size()
        self.background = Background(w, h)
        self.planets = PlanetRenderer()
        self.gas = GasRenderer()
        self.shadow = ShadowCaster()
        self.shadows_on = True            # sombras proyectadas (Ajustes)
        self.ambient = Ambient()          # partículas ambientales (Ajustes)
        self.ambient_drawn = 0
        self.veil = 0.0
        self._sky = None
        self.sky_alpha = 0.0
        self.sky_profile = None
        self.show_fields = False
        self.show_orbits = False
        self.font = PixelFont()

    def prepare(self, world, progress=None) -> None:
        """Precalcula las texturas de todos los planetas (evita tirones al explorar)."""
        n = len(world.planets)
        for i, p in enumerate(world.planets):
            if progress:
                progress(p.name, i, n)
            self.planets.visual(p)

    # ------------------------------------------------------------------
    def draw(self, world, player, cam, alpha: float, aim=None, player_path=None, ships=(),
             hide_player: bool = False) -> None:
        c = self.canvas
        t = world.time
        self.background.draw(c, cam, t)
        self._draw_sky(world, cam)

        if self.show_fields:
            dom = player.gravity.dominant
            for p in world.planets:
                self.planets.draw_gravity_ring(c, p, cam, t, p is dom)

        if world.belt is not None:
            self.belt_drawn = world.belt.draw(c, cam, t)
        W, H = c.get_size()
        self.shadow.drawn = 0
        for p in world.planets:
            if self.planets.draw_planet(c, p, cam, t):
                decos = self.planets.visible_decorations(p, cam, W, H)
                if self.shadows_on and cam.zoom >= 0.5 and p.solid:
                    self._cast_shadows(p, decos, world, player, ships, cam, hide_player)
                self.planets.draw_decorations(c, p, cam, t, decos)

        if self.show_orbits:
            self._draw_orbits(world, player, cam, t, player_path)

        for g in world.geysers:
            if hasattr(g, "target"):
                self._draw_launcher(g, cam, t)
            else:
                self._draw_geyser(g, cam, t)
        for st in world.stations:
            self._draw_station(st, cam, t)
        for ch in world.chargers:
            self._draw_charger(ch, cam, t)
        for s in world.shards:
            if not s.collected:
                self._draw_shard(s, cam, t)
        for p in world.planets:
            if p.resources:
                self._draw_resources(p, cam, t)

        self._draw_rocks(world.rocks, cam)
        if world.interiors:
            self.gas.draw_objects(c, world, cam, t, "under")
            self.veil = self.gas.draw_veil(c, world, cam, t)
            self.gas.draw_objects(c, world, cam, t, "over")
        self._draw_particles(world.particles, cam)
        self.ambient_drawn = self.ambient.draw(c, cam, t)
        for ship in ships:
            self._draw_ship(ship, cam, t)
        if not hide_player and getattr(player, "tether", None) is not None and player.tether.planet is not None:
            self._draw_tether(player.tether, cam, t)
        if not hide_player:
            pos, up_angle = player.render_state(alpha)
            self._draw_shadow(player, pos, world, cam)
            draw_robot(c, player, pos, up_angle, cam, player.time)
        if aim is not None:
            self._draw_aim(aim, world, cam, t)

    def _draw_sky(self, world, cam) -> None:
        """Tiñe el fondo con el color del cielo al estar dentro de una atmósfera (etapa 21).

        La opacidad crece al bajar hacia la superficie y desaparece de noche, así que
        al despegar el cielo se funde poco a poco con el negro del espacio.
        """
        lx, ly, _ = lighting.light_dir(cam.pos.x, cam.pos.y)
        col, a, prof = camera_sky(world, cam.pos, (lx, ly))
        self.sky_alpha = a
        self.sky_profile = prof
        if a < 0.02:
            return
        if self._sky is None or self._sky.get_size() != self.canvas.get_size():
            self._sky = pygame.Surface(self.canvas.get_size())
        self._sky.fill(tuple(int(min(255, max(0, v))) for v in col))
        self._sky.set_alpha(int(a * 255))
        self.canvas.blit(self._sky, (0, 0))

    def _draw_ship(self, ship, cam, t: float) -> None:
        c = self.canvas
        z = cam.zoom
        W, H = c.get_size()
        sc = cam.world_to_screen(ship.pos)
        reach = ship.design.length * z + 20
        if not (-reach < sc.x < W + reach and -reach < sc.y < H + reach):
            return
        # En vuelo la nave se dibuja con un tamaño mínimo legible (también con zoom de crucero).
        scale = max(z, 14.0 / ship.design.length) if ship.flying else z
        if ship.design.length * scale < 3:
            pygame.draw.circle(c, (140, 220, 255), (int(sc.x), int(sc.y)), 1)
            if ship.flying:
                c.set_at((int(sc.x), int(sc.y)), (255, 230, 160))
            return
        fwd = cam.world_vec_to_screen(ship.forward)
        up = cam.world_vec_to_screen(ship.up)
        flip = Vector2(fwd.y, -fwd.x).dot(up) < 0
        lx, ly, lz = lighting.light_dir(ship.pos.x, ship.pos.y)
        light = max(0.0, min(1.0, 0.35 + 0.65 * (ship.up.dot(Vector2(lx, ly)) * 0.5 + 0.5)))
        draw_ship(c, ship.design, sc, fwd, scale, t, gear=ship.gear, thrust=ship.thrust, light=light, flip=flip)

    # ------------------------------------------------------------------
    # Rocas, puntería y órbitas
    # ------------------------------------------------------------------
    def _draw_rocks(self, rocks, cam) -> None:
        c = self.canvas
        W, H = c.get_size()
        z = cam.zoom
        idx = np.flatnonzero(rocks.state != 0)
        if idx.size == 0:
            return
        for k in idx.tolist():
            s = cam.world_to_screen(Vector2(float(rocks.pos[k, 0]), float(rocks.pos[k, 1])))
            if not (-6 < s.x < W + 6 and -6 < s.y < H + 6):
                continue
            rad = rocks.size[k] * z
            if rad < 1.2:
                c.set_at((int(s.x), int(s.y)), ROCK[3])
                continue
            lx, ly, _ = lighting.light_dir(float(rocks.pos[k, 0]), float(rocks.pos[k, 1]))
            ls = cam.world_vec_to_screen(Vector2(lx, ly))
            rot = float(rocks.rot[k]) + cam.rotation
            pts = []
            for i in range(6):
                a = rot + i * math.tau / 6
                rr = rad * (1.0 if i % 2 == 0 else 0.78)
                pts.append((s.x + math.cos(a) * rr, s.y + math.sin(a) * rr))
            pygame.draw.polygon(c, OUTLINE, _grow(pts, 1.0))
            pygame.draw.polygon(c, ROCK[1], pts)
            hl = (s.x + ls.x * rad * 0.35, s.y + ls.y * rad * 0.35)
            pygame.draw.circle(c, ROCK[3] if rocks.state[k] == FLYING else ROCK[2],
                               (int(hl[0]), int(hl[1])), max(1, int(rad * 0.4)))

    def _dotted(self, pts, cam, color, step: int = 1, phase: int = 0) -> None:
        """Dibuja una polilínea del mundo como puntos (None separa segmentos)."""
        c = self.canvas
        W, H = c.get_size()
        prev = None
        i = 0
        for q in pts:
            if q is None:
                prev = None
                continue
            s = cam.world_to_screen(Vector2(q[0], q[1]))
            if prev is not None and (step == 1 or (i + phase) % step == 0):
                if (0 <= s.x < W and 0 <= s.y < H) or (0 <= prev.x < W and 0 <= prev.y < H):
                    if (s - prev).length_squared() < 4e4:
                        pygame.draw.line(c, color, prev, s, 1)
            prev = s
            i += 1

    def _arrow(self, start: Vector2, vec: Vector2, color) -> None:
        if vec.length_squared() < 1:
            return
        end = start + vec
        pygame.draw.line(self.canvas, color, start, end, 1)
        d = vec.normalize()
        side = Vector2(-d.y, d.x)
        pygame.draw.polygon(self.canvas, color, [end + d * 3, end + side * 2.5, end - side * 2.5])

    def _draw_orbits(self, world, player, cam, t: float, player_path) -> None:
        c = self.canvas
        W, H = c.get_size()
        orb = world.orbits
        by_name = world.by_name
        # Esferas de influencia de los cuerpos (dónde domina su gravedad).
        for j, b in enumerate(world.planets):
            sc = cam.world_to_screen(b.center)
            rr = b.soi_inner * cam.zoom
            if sc.x + rr < 0 or sc.x - rr > W or sc.y + rr < 0 or sc.y - rr > H or rr < 6:
                continue
            col = tuple(int(v * 0.35) for v in b.biome.atmosphere)
            n = max(24, int(math.tau * rr / 9))
            for i in range(n):
                a = math.tau * i / n + t * 0.05
                x, y = sc.x + math.cos(a) * rr, sc.y + math.sin(a) * rr
                if 0 <= x < W and 0 <= y < H:
                    c.set_at((int(x), int(y)), col)
        # Órbitas osculadoras de las lunas respecto a su planeta + vector velocidad.
        for j, b in enumerate(world.planets):
            parent = b.spec.parent
            if not parent or parent not in by_name:
                continue
            pj = by_name[parent].index
            rel_p = orb.pos[j] - orb.pos[pj]
            rel_v = orb.vel[j] - orb.vel[pj]
            el = orbital_elements(rel_p, rel_v, by_name[parent].mu)
            pts = conic_points(el, orb.pos[pj], by_name[parent].soi_outer, 128)
            self._dotted(pts, cam, ORBIT_MOON, 2, int(t * 6))
            sc = cam.world_to_screen(b.center)
            if 0 <= sc.x < W and 0 <= sc.y < H:
                v = cam.world_vec_to_screen(Vector2(float(rel_v[0]), float(rel_v[1]))) * 0.25
                self._arrow(sc, v, ORBIT_MOON)
        # Rocas en vuelo: cónica respecto al cuerpo dominante.
        rocks = world.rocks
        for k in rocks.flying_indices().tolist():
            j = orb.dominant_body(rocks.pos[k])
            b = world.planets[j]
            el = orbital_elements(rocks.pos[k] - orb.pos[j], rocks.vel[k] - orb.vel[j], b.mu)
            pts = conic_points(el, orb.pos[j], b.soi_outer, 96)
            self._dotted(pts, cam, ORBIT_ROCK, 2, int(t * 6))
            s = cam.world_to_screen(Vector2(float(rocks.pos[k, 0]), float(rocks.pos[k, 1])))
            if 0 <= s.x < W and 0 <= s.y < H:
                rv = rocks.vel[k] - orb.vel[j]
                self._arrow(s, cam.world_vec_to_screen(Vector2(float(rv[0]), float(rv[1]))) * 0.12, ORBIT_ROCK)
        # Trayectoria prevista del jugador (gravedad de juego) y su velocidad.
        if player_path:
            self._dotted([(q.x, q.y) for q in player_path], cam, (255, 140, 160), 2, int(t * 8))
        ps = cam.world_to_screen(player.pos + player.up * 6)
        self._arrow(ps, cam.world_vec_to_screen(player.vel) * 0.1, (255, 140, 160))

    def _draw_aim(self, aim, world, cam, t: float) -> None:
        c = self.canvas
        W, H = c.get_size()
        o = cam.world_to_screen(aim["origin"])
        d = cam.world_vec_to_screen(aim["dir"])
        k = aim["charge"]
        if d.length_squared() > 1e-6:
            d = d.normalize()
            ln = 10 + 26 * k
            col = _lerp_col(PREDICT[0], PREDICT[1], k)
            for i in range(int(ln) // 3):
                q = o + d * (4 + i * 3)
                c.set_at((int(q.x), int(q.y)), col)
            self._arrow(o + d * (4 + ln), d * 3, col)
        pred = aim["prediction"]
        if not pred:
            return
        pts = pred["points"]
        prev = None
        n = len(pts)
        for i in range(0, n, 1):
            s = cam.world_to_screen(Vector2(float(pts[i, 0]), float(pts[i, 1])))
            if prev is not None and (i + int(t * 10)) % 3 != 0:
                fade = 1.0 - 0.6 * i / n
                col = tuple(int(v * fade) for v in PREDICT[0])
                if (0 <= s.x < W and 0 <= s.y < H) or (0 <= prev.x < W and 0 <= prev.y < H):
                    pygame.draw.line(c, col, prev, s, 1)
            prev = s
        if pred["impact"] is not None:
            j, pt = pred["impact"]
            s = cam.world_to_screen(Vector2(float(pt[0]), float(pt[1])))
            r = 4 + int(2 * math.sin(t * 8))
            pygame.draw.line(c, PREDICT[1], (s.x - r, s.y - r), (s.x + r, s.y + r), 1)
            pygame.draw.line(c, PREDICT[1], (s.x - r, s.y + r), (s.x + r, s.y - r), 1)
        # Máxima aproximación a cada cuerpo cercano que no se golpea.
        imp = pred["impact"][0] if pred["impact"] is not None else -1
        for j, dist in enumerate(pred["closest"].tolist()):
            if j == imp or not (0 < dist < 260):
                continue
            pt = pred["closest_pt"][j]
            if (pt[0] - pts[0, 0]) ** 2 + (pt[1] - pts[0, 1]) ** 2 < 60 * 60:
                continue        # el cuerpo desde el que se lanza no cuenta
            s = cam.world_to_screen(Vector2(float(pt[0]), float(pt[1])))
            if not (0 <= s.x < W and 0 <= s.y < H):
                continue
            pygame.draw.circle(c, ORBIT_ROCK, (int(s.x), int(s.y)), 3, 1)
            self.font.draw(c, f"{world.planets[j].name} {dist:.0f}", (int(s.x) + 5, int(s.y) - 3), ORBIT_ROCK, 1, OUTLINE)

    # ------------------------------------------------------------------
    def _draw_launcher(self, g, cam, t: float) -> None:
        c = self.canvas
        base = cam.world_to_screen(g.base())
        W, H = c.get_size()
        if not (-30 < base.x < W + 30 and -30 < base.y < H + 30):
            return
        z = cam.zoom
        n = cam.world_vec_to_screen(g.normal())
        r = Vector2(-n.y, n.x)

        def tx(x, y):
            return (base.x + (r.x * x + n.x * y) * z, base.y + (r.y * x + n.y * y) * z)

        pygame.draw.polygon(c, OUTLINE, [tx(-10, -1), tx(-8, 3.5), tx(8, 3.5), tx(10, -1)])
        pygame.draw.polygon(c, LAUNCH[0], [tx(-8.5, 0), tx(-7, 2.6), tx(7, 2.6), tx(8.5, 0)])
        pulse = 0.5 + 0.5 * math.sin(t * 4.0)
        glow = _lerp_col(LAUNCH[0], LAUNCH[1], 0.4 + 0.6 * max(pulse, g.flash))
        pygame.draw.polygon(c, glow, [tx(-4, 1.2), tx(-3, 2.4), tx(3, 2.4), tx(4, 1.2)])
        # Flecha hacia el destino.
        d = cam.world_vec_to_screen(g.launch_direction(g.normal()))
        if d.length_squared() > 1e-6:
            d = d.normalize()
            tip = Vector2(tx(0, 6)) + d * (10 + 3 * pulse) * z
            self._arrow(Vector2(tx(0, 6)), tip - Vector2(tx(0, 6)), LAUNCH[1])
        if z > 0.6:
            s = cam.world_to_screen(g.planet.surface_point(g.angle, 22))
            self.font.draw(c, "> " + g.target.name, (int(s.x), int(s.y)), LAUNCH[1], 1, OUTLINE, "center")

    def _draw_charger(self, ch, cam, t: float) -> None:
        """Poste de carga: mástil con enchufe y baliza (sin conectar parpadea en cian)."""
        c = self.canvas
        base = cam.world_to_screen(ch.base())
        W, H = c.get_size()
        if not (-30 < base.x < W + 30 and -30 < base.y < H + 30) or cam.zoom < 0.3:
            return
        z = cam.zoom
        n = cam.world_vec_to_screen(ch.normal())
        r = Vector2(-n.y, n.x)

        def tx(x, y):
            return (base.x + (r.x * x + n.x * y) * z, base.y + (r.y * x + n.y * y) * z)

        foot = [tx(-3.5, -1), tx(3.5, -1), tx(2.5, 1.5), tx(-2.5, 1.5)]
        pygame.draw.polygon(c, OUTLINE, _grow(foot, 1.0))
        pygame.draw.polygon(c, (70, 76, 92), foot)
        mast = [tx(-1.1, 1.0), tx(1.1, 1.0), tx(0.9, ch.HEIGHT), tx(-0.9, ch.HEIGHT)]
        pygame.draw.polygon(c, OUTLINE, _grow(mast, 1.0))
        pygame.draw.polygon(c, (130, 140, 158), mast)
        box = [tx(-1.8, ch.HEIGHT - 3.4), tx(1.8, ch.HEIGHT - 3.4), tx(1.8, ch.HEIGHT - 1.0), tx(-1.8, ch.HEIGHT - 1.0)]
        pygame.draw.polygon(c, OUTLINE, _grow(box, 1.0))
        pygame.draw.polygon(c, (232, 132, 38), box)
        sp = cam.world_to_screen(ch.socket_pos())
        pygame.draw.circle(c, OUTLINE, (int(sp.x), int(sp.y)), max(1, int(0.9 * z)))
        on = ch.in_use or (int(t * 2.5 + ch.angle * 7) % 2 == 0)
        col = (120, 255, 180) if ch.in_use else ((110, 220, 255) if on else (40, 80, 100))
        tip = tx(0, ch.HEIGHT + 1.2)
        pygame.draw.circle(c, col, (int(tip[0]), int(tip[1])), max(1, int(1.0 * z)))

    def _draw_resources(self, planet, cam, t: float) -> None:
        """Yacimientos: cristal/pepita brillante con el color de su mineral."""
        c = self.canvas
        W, H = c.get_size()
        z = cam.zoom
        if z < 0.35:
            return
        sc = cam.world_to_screen(planet.center)
        reach = (planet.max_radius + 20) * z
        if sc.x + reach < 0 or sc.x - reach > W or sc.y + reach < 0 or sc.y - reach > H:
            return
        for res in planet.resources:
            if res.collected:
                continue
            m = MINERALS.get(res.mineral)
            ramp = m.ramp if m else ((60, 60, 60), (120, 120, 120), (180, 180, 180), (240, 240, 240))
            bob = math.sin(t * 2.0 + res.phase) * 1.2
            s = cam.world_to_screen(planet.surface_point(res.angle, 4.0 + bob))
            if not (-8 < s.x < W + 8 and -8 < s.y < H + 8):
                continue
            up = cam.world_vec_to_screen(planet.radial(res.angle))
            rt = Vector2(-up.y, up.x)
            big = 1.0 + 0.25 * (m.rarity if m else 0)
            h = 3.4 * z * big
            w = 2.4 * z * big
            pts = [s + up * h, s + rt * w, s - up * h * 0.6, s - rt * w]
            pygame.draw.polygon(c, OUTLINE, _grow(pts, 1.0))
            pygame.draw.polygon(c, ramp[2], pts)
            pygame.draw.polygon(c, ramp[3], [s + up * h, s + rt * w, s])
            if (int(t * 3 + res.phase) % 3) == 0 or (m and m.rarity >= 2):
                q = s + up * (h + 2 + z)
                if 0 <= q.x < W and 0 <= q.y < H:
                    c.set_at((int(q.x), int(q.y)), ramp[3])

    def _draw_station(self, st, cam, t: float) -> None:
        """Estación comercial: plataforma, edificio, torre de comunicaciones y terminal."""
        c = self.canvas
        z = cam.zoom
        W, H = c.get_size()
        sc = cam.world_to_screen(st.point(st.angle))
        reach = 140 * z
        if not (-reach < sc.x < W + reach and -reach < sc.y < H + reach):
            return
        planet = st.planet
        R = max(st.ground, 1.0)

        def frame(local_angle):
            base = cam.world_to_screen(st.point(local_angle))
            n = cam.world_vec_to_screen(planet.radial(local_angle))
            r = Vector2(-n.y, n.x)
            return base, n, r

        def poly(local_angle, pts, col, outline=True):
            base, n, r = frame(local_angle)
            sp = [(base.x + (r.x * x + n.x * y) * z, base.y + (r.y * x + n.y * y) * z) for x, y in pts]
            if outline:
                pygame.draw.polygon(c, OUTLINE, _grow(sp, 1.0))
            pygame.draw.polygon(c, col, sp)
            return base, n, r

        if z < 0.12:
            pygame.draw.circle(c, (110, 220, 255), (int(sc.x), int(sc.y)), 2)
            return
        lx, ly, _ = lighting.light_dir(st.point(st.angle).x, st.point(st.angle).y)
        lit = 0.5 + 0.5 * planet.radial(st.angle).dot(Vector2(lx, ly))
        wall = [(54, 58, 76), (84, 92, 114), (126, 136, 158)][2 if lit > 0.6 else (1 if lit > 0.3 else 0)]
        # Plataforma de aterrizaje (sobre pilares).
        pad = [(-26, 0), (26, 0), (24, 3.2), (-24, 3.2)]
        poly(st.pad_angle, [(-20, -1), (20, -1), (18, 1), (-18, 1)], (40, 42, 56))
        poly(st.pad_angle, pad, (70, 76, 94))
        base, n, r = frame(st.pad_angle)
        for i in range(-3, 4):
            on = (int(t * 3) + i) % 7 == 0
            q = base + (r * (i * 7.0) + n * 3.4) * z
            c.set_at((int(q.x), int(q.y)), (255, 200, 90) if on else (110, 90, 60))
        if z > 0.5:
            self.font.draw(c, "H", (int(base.x + n.x * 1.6 * z), int(base.y + n.y * 1.6 * z) - 3), (230, 200, 120), 1,
                           None, "center")
        # Edificio principal (cúpula + cuerpo).
        hall = [(-22, 0), (22, 0), (22, 16), (16, 22), (-16, 22), (-22, 16)]
        poly(st.hall_angle, hall, wall)
        poly(st.hall_angle, [(-22, 0), (22, 0), (22, 4), (-22, 4)], (40, 44, 60), False)
        base, n, r = frame(st.hall_angle)
        for i in range(-2, 3):
            win = [(i * 7 - 2, 9), (i * 7 + 2, 9), (i * 7 + 2, 13), (i * 7 - 2, 13)]
            glow = (255, 214, 140) if (i + int(t * 0.5 + st.lights_phase)) % 4 else (180, 140, 90)
            poly(st.hall_angle, win, glow, False)
        dome_c = base + n * 22 * z
        pygame.draw.circle(c, OUTLINE, (int(dome_c.x), int(dome_c.y)), max(2, int(9 * z)) + 1)
        pygame.draw.circle(c, (90, 160, 200), (int(dome_c.x), int(dome_c.y)), max(2, int(9 * z)))
        hl = dome_c + (n * 3 - r * 3) * z
        pygame.draw.circle(c, (170, 230, 255), (int(hl.x), int(hl.y)), max(1, int(2.5 * z)))
        # Torre de comunicaciones con baliza.
        ta = st.hall_angle - 30 / R
        poly(ta, [(-2, 0), (2, 0), (1, 40), (-1, 40)], (120, 128, 146))
        poly(ta, [(-6, 26), (6, 26), (5, 29), (-5, 29)], (232, 132, 38))
        base, n, r = frame(ta)
        tip = base + n * 42 * z
        blink = int(t * 1.5) % 2 == 0
        pygame.draw.circle(c, (255, 90, 90) if blink else (110, 30, 30), (int(tip.x), int(tip.y)), max(1, int(1.6 * z)))
        # Terminal (punto de interacción).
        poly(st.terminal_angle, [(-4, 0), (4, 0), (4, 11), (-4, 11)], (60, 66, 84))
        poly(st.terminal_angle, [(-3, 6), (3, 6), (3, 10), (-3, 10)], (40, 120, 150), False)
        base, n, r = frame(st.terminal_angle)
        scan = (t * 0.8) % 1.0
        a = base + (n * (6 + 4 * scan) - r * 3) * z
        b = base + (n * (6 + 4 * scan) + r * 3) * z
        pygame.draw.line(c, (140, 240, 255), a, b, 1)
        if z > 0.45:
            lab = base + n * 26 * z
            self.font.draw(c, st.name, (int(lab.x), int(lab.y)), (140, 230, 255), 1, OUTLINE, "center")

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

    def _cast_shadows(self, p, decos, world, player, ships, cam, hide_player: bool) -> None:
        """Sombras hacia el lado contrario al Sol: vegetación alta, estaciones, naves posadas y robot."""
        c = self.canvas
        cast = self.shadow.cast
        n = 0
        for d in decos:
            if d.height >= 8:
                cast(c, p, d.angle, max(2.0, d.height * 0.22), d.height * 0.8, cam, 0.8)
                n += 1
                if n >= 48:
                    break
        for st in world.stations:
            if st.planet is p:
                cast(c, p, st.angle, st.HALF_WIDTH * 0.45, 30.0, cam)
        for sh in ships:
            if sh.landed and sh.planet is p:
                cast(c, p, sh.angle, sh.design.length * 0.4, 7.0, cam)
        if not hide_player and player.planet is p:
            la = player.local_angle
            h = (player.pos - p.center).length() - p.height_at(la)
            if h < 40:
                cast(c, p, la, 3.0, _S.PLAYER_HEIGHT * 0.9, cam, 1.0 - max(0.0, h) / 40.0)

    def _draw_tether(self, tether, cam, t: float) -> None:
        """Cable largo apoyado en el terreno, con pulsos de energía mientras carga."""
        from robot_render import CABLE, CABLE_STRIPE, OUTLINE
        c = self.canvas
        W, H = c.get_size()
        z = cam.zoom
        pts_w = tether.ground_points(step=max(1.0, 3.0 / max(z, 1e-3)))
        if len(pts_w) < 2:
            return
        pts = [cam.world_to_screen(p) for p in pts_w]
        # Descarta lo que está fuera de la pantalla (los tramos largos dan la vuelta al planeta).
        runs, cur = [], []
        for s in pts:
            if -20 <= s.x <= W + 20 and -20 <= s.y <= H + 20:
                cur.append(s)
            elif cur:
                runs.append(cur)
                cur = []
        if cur:
            runs.append(cur)
        w = max(1, int(round(0.9 * z)))
        self.tether_drawn = 0
        for run in runs:
            if len(run) < 2:
                continue
            pygame.draw.lines(c, OUTLINE, False, run, w + 2)
            pygame.draw.lines(c, CABLE[1], False, run, w)
            self.tether_drawn += len(run)
        if z >= 0.6:
            for i in range(3, len(pts) - 1, 6):
                a, b = pts[i], pts[i + 1]
                if 0 <= a.x < W and 0 <= a.y < H:
                    pygame.draw.line(c, CABLE_STRIPE, a, b, max(1, w - 1))
        if tether.phase == "charging":
            # Pulsos que viajan del poste al robot; más lentos y espaciados si la carga es lenta.
            k = tether.rate / max(1e-6, 11.0)
            n = len(pts)
            spacing = max(6, int(14 / max(0.2, k)))
            off = int(t * 30 * max(0.2, k)) % spacing
            for i in range(off, n, spacing):
                s = pts[i]
                if 0 <= s.x < W and 0 <= s.y < H:
                    pygame.draw.circle(c, (150, 255, 200), (int(s.x), int(s.y)), max(1, w))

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
        col = OUTLINE
        pygame.draw.line(self.canvas, col, ground - t * half, ground + t * half, max(1, int(1.6 * cam.zoom)))

    # ------------------------------------------------------------------


def _grow(pts, px):
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    out = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        ln = math.hypot(dx, dy) or 1.0
        out.append((x + dx / ln * px, y + dy / ln * px))
    return out
