"""Render de planetas por píxel con NumPy.

Cada planeta tiene texturas precalculadas en su sistema local (distancia a
la superficie, material, tono iluminado como una esfera y atmósfera). Cada
frame, cada píxel de pantalla se transforma al sistema local (zoom, rotación
de cámara y giro del planeta), se consultan esas texturas y la luz se
cuantiza en una rampa de 6 tonos con tramado Bayer fijo en pantalla, de modo
que el patrón no "baila" al girar la cámara.
"""
from __future__ import annotations

import bisect
import math

import numpy as np
import pygame
from pygame.math import Vector2

import lighting
import settings as S
from background import BAYER4
from procgen import build_planet_texture

TAU = math.tau
_L = np.array(S.LIGHT_DIR, dtype=np.float64)
_L /= np.linalg.norm(_L)
_LX, _LY, _LZ = (float(c) for c in _L)


LOD_PX = 44   # por debajo de esta altura en pantalla los árboles altos se simplifican


class PlanetVisual:
    """Datos de render precalculados para un planeta, en su sistema local.

    Todo lo que no depende de la cámara se guarda en texturas: distancia con
    signo a la superficie, material, tono base iluminado y fuerza de la
    atmósfera. La luz viene de la estrella: solo hay que volver a iluminar
    cuando cambia el ángulo de la luz en el sistema local (giro del cuerpo
    o desplazamiento orbital).
    """

    def __init__(self, planet):
        b = planet.biome
        mat0, off0, ext0 = build_planet_texture(planet.heights, b, planet.seed)
        pad = int(math.ceil(S.ATMOSPHERE_WIDTH)) + 2
        self.ext = ext = ext0 + pad
        self.size = size = 2 * ext + 1
        mat = np.zeros((size, size), dtype=np.uint8)
        off = np.zeros((size, size), dtype=np.float32)
        mat[pad:pad + mat0.shape[0], pad:pad + mat0.shape[1]] = mat0
        off[pad:pad + off0.shape[0], pad:pad + off0.shape[1]] = off0

        coords = np.arange(-ext, ext + 1, dtype=np.float32)
        X = coords[:, None]
        Y = coords[None, :]
        r = np.sqrt(X * X + Y * Y) + 1e-4
        n = len(planet.heights)
        ti = ((np.arctan2(Y, X) % TAU) / TAU * n).astype(np.int64) % n
        sd = r - planet.heights.astype(np.float32)[ti]
        body = sd <= 0
        self.nx = (X / r).astype(np.float32)
        self.ny = (Y / r).astype(np.float32)
        q = np.minimum(r / float(planet.max_radius), 1.0)
        self.q = q.astype(np.float32)
        self.nz = np.sqrt(1.0 - q * q).astype(np.float32)
        self.off = off
        self.rim = ((sd > -1.3) & body).astype(np.float32)
        emissive = np.array([False, False, b.detail_emissive])
        self.emis = emissive[mat] & body
        self.has_emissive = bool(self.emis.any())
        self.sd = sd.astype(np.float32)
        self.flat_sd = self.sd.ravel()
        self.flat_matidx = (mat.astype(np.int32) * S.SHADE_LEVELS).ravel()
        self.flat_emis = self.emis.astype(np.float32).ravel()
        self.palette = np.array([b.core, b.crust, b.detail], dtype=np.uint8).reshape(-1, 3)
        from atmosphere import profile_for
        self.prof = profile_for(planet)
        # Lunas y asteroides sin aire: sin halo (limbo recortado contra el espacio).
        self.atm = np.array(self.prof.horizon if self.prof.visible else b.atmosphere, dtype=np.float32)
        self.lit_key = None
        self.flat_base = None
        self.flat_atm = None

    def relight(self, spin: float, light=None) -> None:
        LX, LY, LZ = light if light is not None else (_LX, _LY, _LZ)
        key = math.atan2(LY, LX) - spin            # ángulo de la luz en el sistema local
        if self.lit_key is not None and abs((key - self.lit_key[0] + math.pi) % TAU - math.pi) < 0.004 \
                and abs(LZ - self.lit_key[1]) < 0.01:
            return
        self.lit_key = (key, LZ)
        c, s = math.cos(spin), math.sin(spin)
        llx = LX * c + LY * s           # luz del mundo expresada en el sistema local
        lly = -LX * s + LY * c
        dirl = self.nx * llx + self.ny * lly
        lam = self.q * dirl + self.nz * LZ
        inten = S.AMBIENT_LIGHT + (1.0 - S.AMBIENT_LIGHT) * np.clip(lam, 0.0, 1.0)
        base = inten * (S.SHADE_LEVELS - 1) + self.off + self.rim * (lam > 0.2)
        if self.has_emissive:
            base = np.where(self.emis, np.maximum(base, 3.2 + np.minimum(self.off, 0)), base)
        self.flat_base = base.astype(np.float32).ravel()
        atm_w = S.ATMOSPHERE_WIDTH
        h = self.sd / atm_w
        strength = (1.0 - h) ** 2 * (0.3 + 0.55 * np.clip(dirl + 0.4, 0.0, 1.0)) * (0.4 + 0.8 * self.prof.density)
        has_air = self.prof.visible
        self.flat_atm = np.where(has_air & (self.sd > 0) & (self.sd < atm_w), strength, -1.0).astype(np.float32).ravel()


class PlanetRenderer:
    def __init__(self):
        self.visuals: dict[int, PlanetVisual] = {}
        self.wind = True                  # balanceo de la vegetación alta (Ajustes)

    @staticmethod
    def is_large(planet) -> bool:
        return (planet.large is not None or planet.kind == "gas"
                or planet.radius >= S.LARGE_BODY_RADIUS)

    def visual(self, planet):
        v = self.visuals.get(planet.index)
        if v is None:
            if planet.kind == "star":
                from star_render import StarVisual
                v = StarVisual(planet)
            elif self.is_large(planet):
                from large_render import LargeBodyVisual
                v = LargeBodyVisual(planet)
            else:
                v = PlanetVisual(planet)
            self.visuals[planet.index] = v
        return v

    # ------------------------------------------------------------------
    def draw_planet(self, canvas: pygame.Surface, planet, cam, t: float) -> bool:
        v = self.visual(planet)
        if not isinstance(v, PlanetVisual):
            return v.draw(canvas, planet, cam, t)
        z = cam.zoom
        sc = cam.world_to_screen(planet.center)
        ext = (planet.max_radius + S.ATMOSPHERE_WIDTH + 1) * z
        W, H = canvas.get_size()
        x0 = max(0, int(sc.x - ext))
        x1 = min(W, int(sc.x + ext) + 1)
        y0 = max(0, int(sc.y - ext))
        y1 = min(H, int(sc.y + ext) + 1)
        if x0 >= x1 or y0 >= y1:
            return False
        v.relight(planet.spin_angle, lighting.light_for(planet))

        # Píxel de pantalla -> texel local:  l = R(-(rotación + giro)) * (s - centro) / zoom
        a = cam.rotation + planet.spin_angle
        ca, sa = math.cos(a) / z, math.sin(a) / z
        xs = (np.arange(x0, x1, dtype=np.float32) + (0.5 - sc.x))[:, None]
        ys = (np.arange(y0, y1, dtype=np.float32) + (0.5 - sc.y))[None, :]
        e = v.ext + 0.5
        ix = (xs * ca + ys * sa + e).astype(np.int32)
        iy = (ys * ca - xs * sa + e).astype(np.int32)
        np.clip(ix, 0, v.size - 1, out=ix)
        np.clip(iy, 0, v.size - 1, out=iy)
        flat = ix * v.size + iy

        gx = (np.arange(x0, x1) & 3)[:, None]
        gy = (np.arange(y0, y1) & 3)[None, :]
        bay = np.broadcast_to(BAYER4[gx, gy], flat.shape)

        body = np.take(v.flat_sd, flat) <= 0.0
        atm_s = np.take(v.flat_atm, flat)
        atm = atm_s > bay
        any_body = body.any()
        if not any_body and not atm.any():
            return False

        arr = pygame.surfarray.pixels3d(canvas)
        region = arr[x0:x1, y0:y1]
        if any_body:
            fb = flat[body]
            val = np.take(v.flat_base, fb) + bay[body]
            if v.has_emissive:
                val += np.take(v.flat_emis, fb) * ((0.5 + 0.5 * math.sin(t * 2.4)) * 1.4)
            lvl = val.astype(np.int32)
            np.clip(lvl, 0, S.SHADE_LEVELS - 1, out=lvl)
            lvl += np.take(v.flat_matidx, fb)
            region[body] = v.palette[lvl]
        if atm.any():
            k = 0.42
            cur = region[atm].astype(np.float32)
            region[atm] = (cur * (1 - k) + v.atm * k).astype(np.uint8)
        del region, arr
        return True

    # ------------------------------------------------------------------
    def draw_gravity_ring(self, canvas: pygame.Surface, planet, cam, t: float, active: bool) -> None:
        sc = cam.world_to_screen(planet.center)
        W, H = canvas.get_size()
        col = planet.biome.atmosphere
        for radius, frac in ((planet.influence_radius, 0.5), (planet.core_radius, 0.28)):
            rr = radius * cam.zoom
            if sc.x + rr < 0 or sc.x - rr > W or sc.y + rr < 0 or sc.y - rr > H:
                continue
            n = max(24, int(TAU * rr / 7))
            k = frac * (1.4 if active else 1.0)
            c = (int(col[0] * k), int(col[1] * k), int(col[2] * k))
            off = t * 0.15 * (1 if frac > 0.4 else -1)
            for i in range(n):
                a = TAU * i / n + off
                x = int(sc.x + math.cos(a) * rr)
                y = int(sc.y + math.sin(a) * rr)
                if 0 <= x < W and 0 <= y < H:
                    canvas.set_at((x, y), c)

    # ------------------------------------------------------------------
    def visible_decorations(self, planet, cam, W: int, H: int) -> list:
        """Decoraciones del arco visible (lista vacía si el planeta está fuera de pantalla)."""
        z = cam.zoom
        sc_center = cam.world_to_screen(planet.center)
        reach = (planet.max_radius + 60) * z
        if (sc_center.x + reach < 0 or sc_center.x - reach > W or
                sc_center.y + reach < 0 or sc_center.y - reach > H):
            return []
        decos = planet.decorations
        angles = getattr(planet, "decor_angles", None)
        if angles and len(decos) > 24:
            # Solo el arco visible: ángulo local del centro de pantalla ± semiancho.
            if z < 0.22:
                return []       # vista lejana: los detalles serían sub-píxel
            view = cam.screen_to_world(Vector2(W / 2, H / 2)) if hasattr(cam, "screen_to_world") else cam.center
            rel = view - planet.center
            dist = max(rel.length(), planet.radius * 0.5)
            half_w = math.hypot(W, H) * 0.5 / z + 60
            if half_w < dist:
                span = math.asin(min(1.0, half_w / dist)) + 0.02
                mid = (math.atan2(rel.y, rel.x) - planet.spin_angle) % TAU
                lo, hi = mid - span, mid + span
                idx = []
                for a0, a1 in ((lo, hi), (lo + TAU, hi + TAU), (lo - TAU, hi - TAU)):
                    i0 = bisect.bisect_left(angles, max(0.0, a0))
                    i1 = bisect.bisect_right(angles, min(TAU, a1))
                    idx.extend(range(i0, i1))
                decos = [decos[i] for i in sorted(set(idx))]
        return decos

    def draw_decorations(self, canvas: pygame.Surface, planet, cam, t: float, decos=None) -> None:
        b = planet.biome
        z = cam.zoom
        W, H = canvas.get_size()
        lx, ly, lz = lighting.light_for(planet)
        ls = cam.world_vec_to_screen(Vector2(lx, ly))
        if decos is None:
            decos = self.visible_decorations(planet, cam, W, H)
        windy = planet.atm_density > 0
        for d in decos:
            if z < 0.5 and d.height < 10:
                continue
            base = cam.world_to_screen(planet.surface_point(d.angle))
            if base.x < -30 or base.x > W + 30 or base.y < -30 or base.y > H + 30:
                continue
            n = cam.world_vec_to_screen(planet.surface_normal(d.angle))
            up = n
            right = Vector2(-n.y, n.x)
            if d.sway:
                sw = math.sin(t * 1.7 + d.phase) * d.sway * 0.08
                up = (up + right * sw).normalize()
            elif windy and self.wind and d.height >= 12:
                # Vegetación alta: balanceo lento y leve con el viento (desfasado por posición).
                sw = (math.sin(t * 0.8 + d.angle * 53.0) + 0.4 * math.sin(t * 1.9 + d.angle * 17.0)) * 0.018
                up = (up + right * sw).normalize()
            lit = max(0.0, n.dot(ls)) * 0.85 + 0.25 * lz
            shade = 0 if lit < 0.15 else (1 if lit < 0.38 else (2 if lit < 0.62 else 3))

            def tx(px, py):
                return (base.x + (right.x * px + up.x * py) * z,
                        base.y + (right.y * px + up.y * py) * z)

            # Los árboles altos usan su versión simplificada (tronco y copa) cuando se ven
            # pequeños en pantalla; las piezas diminutas no llevan el relleno interior.
            px_h = d.height * z
            detailed = px_h >= 14 or not d.lod
            for part in (d.lod if (d.lod and px_h < LOD_PX) else d.parts):
                kind, role = part[0], part[1]
                ramp = b.decor_colors.get(role)
                if ramp is None:
                    continue
                emissive = role in b.emissive_roles or role == "glow"
                s = 3 if emissive else shade
                if emissive and role != "glow":
                    s = max(2, shade)
                col = ramp[s]
                if kind == "poly":
                    pts = [tx(px, py) for px, py in part[2]]
                    pygame.draw.polygon(canvas, ramp[max(0, s - 2)] if not emissive else ramp[s - 1], pts, 0)
                    inner = _shrink(pts, 0.7) if detailed else ()
                    if len(inner) >= 3:
                        pygame.draw.polygon(canvas, col, inner, 0)
                elif kind == "circle":
                    cx, cy = tx(*part[2])
                    rad = max(1, int(part[3] * z))
                    pygame.draw.circle(canvas, ramp[max(0, s - 2)], (int(cx), int(cy)), rad)
                    if rad > 1:
                        pygame.draw.circle(canvas, col, (int(cx + ls.x * 0.4 * rad), int(cy + ls.y * 0.4 * rad)),
                                           max(1, int(rad * 0.7)))
                elif kind == "line":
                    p1 = tx(*part[2])
                    p2 = tx(*part[3])
                    wdt = max(1, int(round(part[4] * z * 0.8)))
                    pygame.draw.line(canvas, col, p1, p2, wdt)


def _shrink(pts, px):
    """Contrae ligeramente un polígono hacia su centroide (relleno interior)."""
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    out = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        ln = math.hypot(dx, dy)
        if ln <= px:
            return []
        k = (ln - px) / ln
        out.append((cx + dx * k, cy + dy * k))
    return out
