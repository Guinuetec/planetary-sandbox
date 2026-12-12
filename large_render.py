"""Render de cuerpos grandes (los cinco planetas principales y el gigante gaseoso).

Una textura cartesiana completa con un texel por unidad sería enorme (Titán
mide más de 1600 unidades de diámetro), así que el render se hace por píxel
en coordenadas polares:

  * Para cada píxel se calcula el radio r y el ángulo θ en el sistema local
    del planeta y se consulta el perfil de terreno H(θ), el nivel del mar,
    el material de superficie, el subsuelo y el grosor de la capa superior.
  * La banda exterior (lo que el jugador pisa) se dibuja con precisión de
    píxel: capa superior, subsuelo, agua o lava con oleaje y una franja de
    nubes en la atmósfera.
  * El interior del disco (la "cara" del planeta vista desde el espacio:
    continentes, océanos, glaciares, coladas de lava, cráteres...) sale de una
    textura gruesa de LARGE_TEXEL unidades por texel, que da su identidad
    al planeta cuando se ve de lejos.
  * La luz es una esfera iluminada desde la estrella del sistema (lighting.py),
    con un mínimo en el lado nocturno para que la superficie siga siendo jugable.

Todo se calcula sobre la caja de pantalla del planeta con operaciones
vectoriales (sin índices booleanos dispersos, que son lentos) y se cuantiza
en rampas de 6 tonos con el mismo tramado Bayer que el resto del juego.
"""
from __future__ import annotations

import math

import numpy as np
import pygame

import lighting
from atmosphere import profile_for, sky_color, smoothstep
import settings as S
from background import BAYER4
from procgen import fbm
from worldgen import EMISSIVE_MATERIALS, MATERIALS, build_face

TAU = math.tau
_L = np.array(S.LIGHT_DIR, dtype=np.float64)
_L /= np.linalg.norm(_L)
_LX, _LY, _LZ = (float(c) for c in _L)
NIGHT_FLOOR = 0.24          # luz mínima en el lado nocturno de los mundos grandes
SUBSOIL_DEPTH = 10.0        # unidades bajo la superficie antes de mostrar la "cara"


def _ramp6(color) -> list:
    r, g, b = color
    return [(int(r * k), int(g * k), int(b * k)) for k in (0.38, 0.52, 0.66, 0.8, 0.92, 1.0)]


ATM_SUN, ATM_H = 41, 24   # resolución de la tabla de la atmósfera
WAVE_AMP = 0.9        # unidades de mundo
WAVE_SPEED = (2.4, -3.7)  # rad/s de las dos componentes del oleaje


def wave_phases(t: float) -> tuple[float, float]:
    """Fases del oleaje reducidas a [0, 2π) en doble precisión: valen para cualquier t."""
    return tuple((float(t) * w) % TAU for w in WAVE_SPEED)


class LargeBodyVisual:
    def __init__(self, planet):
        self.texel = S.LARGE_TEXEL
        n = len(planet.heights)
        self.n = n
        self.H = planet.heights.astype(np.float32)
        self.rmax = float(planet.max_radius)
        lw = planet.large
        self.gas = lw is None
        if lw is not None:
            names = list(lw.materials)
            ramps = [MATERIALS[nm] for nm in names]
            self.sea = lw.sea_level.astype(np.float32)
            self.sea_kind = lw.sea_kind
            self.surf = lw.surface_mat.astype(np.int32)
            self.sub = lw.subsoil_mat.astype(np.int32)
            self.tops = lw.topsoil.astype(np.float32)
            rec = lw.recipe
            self.atm_w = float(rec.atmosphere_width)
            self.atm_col = np.array(rec.atmosphere, dtype=np.float32)
            self.m_water = names.index("water")
            self.m_lava = names.index("lava")
            self.m_cloud = names.index("cloud")
            if rec.clouds is not None:
                ramps[self.m_cloud] = _ramp6(rec.clouds)
            for nm, ramp in rec.ramp_overrides.items():
                if nm in names:
                    ramps[names.index(nm)] = ramp
            self.has_sea = bool(self.sea_kind) and bool((self.sea > 0).any())
            self.clouds = rec.clouds is not None
            fmat, foff, half = build_face(lw, planet.radius, self.rmax + 2, self.texel, planet.seed)
            self.emis_mat = np.array([nm in EMISSIVE_MATERIALS for nm in names])
        else:
            b = planet.biome
            names = ["core", "crust", "detail"]
            ramps = [b.core, b.crust, b.detail]
            self.sea = np.zeros(n, dtype=np.float32)
            self.sea_kind = 0
            self.has_sea = False
            self.surf = np.zeros(n, dtype=np.int32)
            self.sub = np.zeros(n, dtype=np.int32)
            self.tops = np.zeros(n, dtype=np.float32)
            self.atm_w = 34.0
            self.atm_col = np.array(b.atmosphere, dtype=np.float32)
            self.m_water = self.m_lava = self.m_cloud = 0
            self.clouds = False
            fmat, foff, half = self._gas_face(planet)
            self.emis_mat = np.zeros(3, dtype=bool)
        self.palette = np.array(ramps, dtype=np.uint8).reshape(-1, 3)
        self.pal32 = None
        self.pal_fmt = None
        self.face_mat = (fmat.astype(np.int32) * S.SHADE_LEVELS).ravel()
        self.face_off = foff.astype(np.float32).ravel()
        self.face_emis = self.emis_mat[fmat].astype(np.float32).ravel()
        self.half = half
        self.fsize = 2 * half + 1
        # Variación angular fina de la capa superficial (motas, vetas).
        rng = np.random.default_rng(planet.seed + 404)
        self.grain = rng.choice(np.array([-0.6, 0.0, 0.0, 0.0, 0.6], dtype=np.float32), n)
        # Nubes altas: ruido angular a lo largo de la atmósfera.
        th = np.linspace(0, 1, n, endpoint=False, dtype=np.float32)
        cn = fbm(np.cos(th * TAU) * planet.radius / 70 + 50, np.sin(th * TAU) * planet.radius / 70 + 50,
                 planet.seed + 99, 4)
        # Densidad continua de las nubes (bordes tramados en vez de bloques).
        self.cloud_den = np.clip((cn - 0.52) / 0.12, 0.0, 1.0).astype(np.float32)
        self.surf_emis = self.emis_mat[self.surf].astype(np.float32)
        self.surf6 = self.surf * S.SHADE_LEVELS
        self.sub6 = self.sub * S.SHADE_LEVELS
        # Líquido. El nivel de cada celda (self.sea) es FIJO y es el mismo que usa la
        # física (Planet.liquid_at); el oleaje es un término aparte que se suma encima
        # (ver sea_surface). Antes se desplazaba el índice de un array que mezclaba nivel
        # y ola, y con el tiempo los mares "resbalaban" sobre el terreno (etapa 20).
        self.theta = (np.arange(n, dtype=np.float64) * (TAU / n)).astype(np.float32)
        column = np.where(self.sea > 0, self.sea - self.H, np.float32(0)).astype(np.float32)
        self.sea_column = np.maximum(column, np.float32(0))
        # Las olas se calman en la orilla y en aguas someras (ríos, charcas).
        self.wave_amp = (np.float32(WAVE_AMP) * np.clip(self.sea_column / np.float32(6.0), 0.0, 1.0)
                         ).astype(np.float32)
        # Número entero de crestas por vuelta: el oleaje no tiene costura en el ángulo 0.
        self.wave_k = (max(1, round(n / 24.0)), max(1, round(n / 9.5)))
        self._cells = np.arange(n)
        self._surf_t = None
        # Atmósfera según la composición (atmosphere.py).
        prof = profile_for(planet)
        self.prof = prof
        if prof.visible:
            self.atm_w = max(self.atm_w, prof.height)
        # Tabla (Sol × altura) -> color y opacidad, con la misma fórmula que atmosphere.sky_color.
        lut_c = np.zeros((ATM_SUN, ATM_H, 3), dtype=np.float32)
        lut_a = np.zeros((ATM_SUN, ATM_H), dtype=np.float32)
        lut_f = np.zeros((ATM_SUN, 3), dtype=np.float32)
        lut_fd = np.zeros(ATM_SUN, dtype=np.float32)
        for i in range(ATM_SUN):
            sun = -1.0 + 2.0 * i / (ATM_SUN - 1)
            day = smoothstep(-0.25, 0.35, sun)
            for j in range(ATM_H):
                h = (j + 0.5) / ATM_H
                col, a = sky_color(prof, h, sun)
                # Brillo del limbo en la cara de día (camino óptico largo junto al suelo).
                a += 0.3 * prof.glow * day * math.exp(-h * 6.0) * prof.density
                lut_c[i, j] = col
                lut_a[i, j] = min(0.95, a)
            lut_f[i] = [c * (0.3 + 0.7 * day) for c in prof.fog]
            lut_fd[i] = prof.fog_density * (0.35 + 0.65 * day)
        self.atm_lut_c = lut_c.reshape(-1, 3)
        self.atm_lut_a = lut_a.ravel()
        self.atm_lut_f = lut_f
        self.atm_lut_fd = lut_fd
        # La niebla llena lo que queda por debajo de esta altitud absoluta (valles, cuencas).
        base = np.where(self.sea > 0, np.maximum(self.sea, self.H), self.H)
        self.fog_top = float(np.percentile(base, 40)) + prof.fog_height

    def _map_palette(self, canvas: pygame.Surface) -> None:
        self.pal32 = np.array([canvas.map_rgb(tuple(int(c) for c in col)) for col in self.palette],
                              dtype=np.uint32)
        self.pal_fmt = (canvas.get_shifts(), canvas.get_bitsize())
        rs, gs, bs, _ = canvas.get_shifts()

        def pack(c):
            c = np.clip(c, 0, 255).astype(np.uint32)
            return (c[..., 0] << np.uint32(rs)) | (c[..., 1] << np.uint32(gs)) | (c[..., 2] << np.uint32(bs))
        self.atm_pk = pack(self.atm_lut_c)
        self.fog_pk = pack(self.atm_lut_f)
        # Máscara para mezclar al 50 % con una sola operación: (a & m) >> 1 + (b & m) >> 1.
        self.half_mask = np.uint32(((0xFE << rs) | (0xFE << gs) | (0xFE << bs)) & 0xFFFFFFFF)

    def sea_surface(self, ti: np.ndarray, t: float) -> tuple[np.ndarray, np.ndarray]:
        """Altura dibujada del líquido en las celdas ti (0 = sin líquido) y la ola sola."""
        base = np.take(self.sea, ti)
        th = np.take(self.theta, ti)
        p1, p2 = wave_phases(t)
        k1, k2 = self.wave_k
        wave = (np.sin(th * np.float32(k1) - np.float32(p1)) * np.float32(0.65)
                + np.sin(th * np.float32(k2) - np.float32(p2)) * np.float32(0.35))
        wave *= np.take(self.wave_amp, ti)
        return np.where(base > 0, base + wave, np.float32(0)).astype(np.float32), wave

    # ------------------------------------------------------------------
    def _gas_face(self, planet):
        texel = self.texel
        R = planet.radius
        half = int(math.ceil((self.rmax + 2) / texel))
        c = np.arange(-half, half + 1, dtype=np.float32) * texel
        X = c[:, None]
        Y = c[None, :]
        X2, Y2 = np.broadcast_arrays(X, Y)
        warp = fbm(X2 / 160 + 3, Y2 / 90 + 7, planet.seed, 4) - 0.5
        swirl = fbm(X2 / 50 + 9, Y2 / 30 + 1, planet.seed + 3, 3) - 0.5
        v = Y2 / R + warp * 0.22 + swirl * 0.05
        band = np.sin(v * 9.5) + 0.6 * np.sin(v * 23.0 + 1.3)
        mat = np.full(X2.shape, 1, dtype=np.uint8)
        mat[band > 0.75] = 0
        mat[band < -0.9] = 2
        off = np.round(swirl * 4.0).astype(np.int8)
        # Gran tormenta ovalada.
        sx, sy = R * 0.32, R * 0.38
        d = ((X2 - sx) / (R * 0.16)) ** 2 + ((Y2 - sy) / (R * 0.09)) ** 2
        mat[d < 1.0] = 0
        off[d < 0.5] += 1
        off[(d >= 1.0) & (d < 1.35)] -= 1
        np.clip(off, -2, 2, out=off)
        return mat, off, half

    # ------------------------------------------------------------------
    def draw(self, canvas: pygame.Surface, planet, cam, t: float) -> bool:
        z = cam.zoom
        sc = cam.world_to_screen(planet.center)
        # De lejos la atmósfera se ensancha un poco para que la silueta se lea.
        atm_w = min(max(self.atm_w, 2.5 / z), self.atm_w * 3.0)
        reach = self.rmax + atm_w + 2
        ext = reach * z
        W, Hh = canvas.get_size()
        x0 = max(0, int(sc.x - ext))
        x1 = min(W, int(sc.x + ext) + 1)
        y0 = max(0, int(sc.y - ext))
        y1 = min(Hh, int(sc.y + ext) + 1)
        if x0 >= x1 or y0 >= y1:
            return False

        a = cam.rotation + planet.spin_angle
        ca, sa = math.cos(a) / z, math.sin(a) / z
        xs = (np.arange(x0, x1, dtype=np.float32) + np.float32(0.5 - sc.x))[:, None]
        ys = (np.arange(y0, y1, dtype=np.float32) + np.float32(0.5 - sc.y))[None, :]
        lx2 = xs * np.float32(ca) + ys * np.float32(sa)
        ly2 = ys * np.float32(ca) - xs * np.float32(sa)
        r2 = lx2 * lx2 + ly2 * ly2
        # Solo se procesan los píxeles dentro del disco + atmósfera (lista compacta).
        sel = np.flatnonzero(r2 < np.float32(reach * reach))
        if sel.size == 0:
            return False
        lx = lx2.ravel()[sel]
        ly = ly2.ravel()[sel]
        r = np.sqrt(r2.ravel()[sel])
        r += np.float32(1e-3)
        gx = (np.arange(x0, x1) & 3)[:, None]
        gy = (np.arange(y0, y1) & 3)[None, :]
        bay = BAYER4[gx, gy].ravel()[sel]

        n = self.n
        if self.pal32 is None or self.pal_fmt != (canvas.get_shifts(), canvas.get_bitsize()):
            self._map_palette(canvas)
        ti = (np.arctan2(ly, lx) * np.float32(n / TAU)).astype(np.int32)
        ti %= n
        Hs = np.take(self.H, ti)
        sd = r - Hs
        ground = sd <= 0
        # Cada capa se calcula solo sobre los píxeles que la necesitan (índices en la lista 'sel').
        gi = np.flatnonzero(ground)
        si = np.flatnonzero(~ground)

        # Luz: esfera iluminada, con un mínimo nocturno.
        spin = planet.spin_angle
        cs, ss = math.cos(spin), math.sin(spin)
        LX, LY, LZ = lighting.light_for(planet)
        llx = np.float32(LX * cs + LY * ss)
        lly = np.float32(-LX * ss + LY * cs)
        inv_rmax = np.float32(1.0 / self.rmax)
        lz = np.float32(LZ)
        k5 = np.float32((1.0 - NIGHT_FLOOR) * (S.SHADE_LEVELS - 1))
        f5 = np.float32(NIGHT_FLOOR * (S.SHADE_LEVELS - 1))

        def dir_light(idx):
            return (lx[idx] * llx + ly[idx] * lly) / r[idx]

        def light(idx):
            q = np.minimum(r[idx] * inv_rmax, np.float32(1.0))
            lam = q * dir_light(idx) + np.sqrt(np.float32(1.0) - q * q) * lz
            lam *= np.float32(0.85)
            lam += np.float32(0.15)
            np.clip(lam, 0.0, 1.0, out=lam)
            return lam * k5 + f5 + bay[idx]

        has_emis = bool(self.emis_mat.any())
        glow_e = np.float32(3.2 + 0.5 * math.sin(t * 2.4))
        parts_i, parts_l = [], []

        # --- Suelo: textura de la cara del planeta y franja superficial ----------
        if gi.size:
            tig = ti[gi]
            inv = np.float32(1.0 / self.texel)
            hf = np.float32(self.half + 0.5)
            fx = (lx[gi] * inv + hf).astype(np.int32)
            fy = (ly[gi] * inv + hf).astype(np.int32)
            np.clip(fx, 0, self.fsize - 1, out=fx)
            np.clip(fy, 0, self.fsize - 1, out=fy)
            fx *= self.fsize
            fx += fy
            mat_g = np.take(self.face_mat, fx)
            off_g = np.take(self.face_off, fx)
            emis_g = np.take(self.face_emis, fx) if has_emis else None
            if not self.gas:
                depth = -sd[gi]
                b = np.flatnonzero(depth < np.float32(SUBSOIL_DEPTH))
                if b.size:
                    tib, db = tig[b], depth[b]
                    top = db < np.take(self.tops, tib)
                    mat_g[b] = np.where(top, np.take(self.surf6, tib), np.take(self.sub6, tib))
                    off_g[b] = np.where(top, np.take(self.grain, tib) + (db < np.float32(1.2)) * np.float32(0.9),
                                        off_g[b] * np.float32(0.5) - np.float32(0.7))
                    if emis_g is not None:
                        emis_g[b] = np.where(top, np.take(self.surf_emis, tib), np.float32(0))
            val_g = light(gi) + off_g
            if emis_g is not None:
                val_g = np.where(emis_g > 0, np.maximum(val_g, glow_e), val_g)
            lvl_g = val_g.astype(np.int32)
            np.clip(lvl_g, 0, S.SHADE_LEVELS - 1, out=lvl_g)
            lvl_g += mat_g
            parts_i.append(gi)
            parts_l.append(lvl_g)

        # --- Cielo: líquido, nubes y atmósfera ----------------------------------
        ai = si[:0]
        ai_full = None
        if si.size:
            rs_, tis, Hss = r[si], ti[si], Hs[si]
            top_rs = Hss
            rest = np.ones(si.size, dtype=bool)
            if self.has_sea:
                # Superficie de todas las celdas (n ≈ 5–7 mil) y luego una consulta por píxel.
                if self._surf_t != t:
                    self._surf_t = t
                    self._surf_cells, self._wave_cells = self.sea_surface(self._cells, t)
                sea_w = np.take(self._surf_cells, tis)
                wave_all = np.take(self._wave_cells, tis)
                liq = rs_ < sea_w
                if liq.any():
                    li = si[liq]
                    til = tis[liq]
                    lava = self.sea_kind == 2
                    lm = (self.m_lava if lava else self.m_water) * S.SHADE_LEVELS
                    below = sea_w[liq] - rs_[liq]          # profundidad del píxel bajo la superficie
                    above_bed = rs_[liq] - Hss[liq]        # distancia al fondo
                    column = np.take(self.sea_column, til)
                    dl = dir_light(li)
                    # Más oscuro cuanto más hondo (gradual), línea clara en la superficie.
                    lval = light(li) - np.clip(below * np.float32(1.0 / 9.0), 0.0, 2.6) \
                        + (below < np.float32(1.2)) * np.float32(1.0)
                    if lava:
                        glow = np.float32(3.0 + 0.6 * math.sin(t * 2.4))
                        lval = np.maximum(lval, bay[li] * np.float32(0.5) + glow)
                    else:
                        wv = wave_all[liq]
                        surf = below < np.float32(1.6)
                        # Crestas y reflejo del Sol en la cara iluminada.
                        crest = surf & (wv > np.float32(0.55 * WAVE_AMP))
                        glint = surf & (dl > np.float32(0.55)) & (bay[li] > np.float32(0.55))
                        # Espuma en la orilla: poca columna de agua junto a la superficie.
                        foam = surf & (column < np.float32(2.2)) & \
                            (bay[li] > np.float32(0.35 + 0.25 * math.sin(t * 3.1)))
                        lval = lval + crest * np.float32(1.2) + glint * np.float32(1.5)
                        lval = np.where(foam, np.float32(S.SHADE_LEVELS - 1), lval)
                    if has_emis and not self.gas:
                        e = np.take(self.surf_emis, til)
                        lval = np.where(e > 0, np.maximum(lval, glow_e), lval)
                    lvl_l = lval.astype(np.int32)
                    np.clip(lvl_l, 0, S.SHADE_LEVELS - 1, out=lvl_l)
                    lvl_l += lm
                    if not lava:
                        # Transparencia: en aguas someras se ve el fondo (tramado con el material
                        # del suelo, algo más oscuro) cerca del lecho.
                        see = (column < np.float32(10)) & (above_bed < np.float32(2.5)) & \
                            (below > np.float32(1.2)) & (bay[li] < np.float32(0.6 - column * 0.05))
                        if see.any():
                            bed = (light(li[see]) - np.float32(1.4)).astype(np.int32)
                            np.clip(bed, 0, S.SHADE_LEVELS - 1, out=bed)
                            lvl_l[see] = bed + np.take(self.surf6, til[see])
                    parts_i.append(li)
                    parts_l.append(lvl_l)
                    top_rs = np.maximum(Hss, sea_w)
                    rest &= ~liq
            alt_s = rs_ - top_rs

            # Nubes: franja alta de la atmósfera.
            if self.clouds:
                c0, c1 = atm_w * 0.35, atm_w * 0.6
                cand = np.flatnonzero(rest & (alt_s > c0) & (alt_s < c1))
                if cand.size:
                    # Las nubes derivan despacio con el viento (solo el campo de nubes se desplaza).
                    den = np.take(self.cloud_den, (tis[cand] + int(t * 1.5)) % n)
                    mid = np.float32((c0 + c1) * 0.5)
                    half = np.float32((c1 - c0) * 0.5) * (np.float32(0.35) + np.float32(0.65) * den)
                    v = np.float32(1) - np.abs(alt_s[cand] - mid) / np.maximum(half, np.float32(1e-3))
                    keep = (v > 0) & (v * den * np.float32(2.2) > bay[si[cand]])
                    cand, top = cand[keep], ((alt_s[cand] - mid) / np.maximum(half, np.float32(1e-3)))[keep]
                    if cand.size:
                        cidx = si[cand]
                        lvl_c = (light(cidx) + np.float32(0.2) + top * np.float32(0.8)).astype(np.int32)
                        np.clip(lvl_c, 0, S.SHADE_LEVELS - 1, out=lvl_c)
                        lvl_c += self.m_cloud * S.SHADE_LEVELS
                        parts_i.append(cidx)
                        parts_l.append(lvl_c)
                        rest[cand] = False

            # Atmósfera: dispersión aproximada según la composición (ver atmosphere.py).
            prof = self.prof
            if prof.visible:
                band = rest & (alt_s > 0) & (alt_s < np.float32(atm_w))
                if prof.fog_density > 0:
                    band |= rest & (alt_s > 0) & (rs_ < np.float32(self.fog_top))
                cand = np.flatnonzero(band)
                if cand.size:
                    aidx = si[cand]
                    hq = (alt_s[cand] * np.float32(ATM_H / atm_w)).astype(np.int32)
                    np.clip(hq, 0, ATM_H - 1, out=hq)
                    sq = ((dir_light(aidx) + np.float32(1)) * np.float32((ATM_SUN - 1) * 0.5) + np.float32(0.5)).astype(np.int32)
                    np.clip(sq, 0, ATM_SUN - 1, out=sq)
                    k = sq * ATM_H + hq
                    pk = np.take(self.atm_pk, k)
                    alpha = np.take(self.atm_lut_a, k)
                    # Por encima del techo de la capa solo queda la niebla.
                    alpha[alt_s[cand] >= np.float32(atm_w)] = 0
                    if prof.fog_density > 0:
                        fsel = np.flatnonzero(rs_[cand] < np.float32(self.fog_top))
                        if fsel.size:
                            fz = (np.float32(self.fog_top) - rs_[cand][fsel]) * np.float32(1.0 / prof.fog_height)
                            np.minimum(fz, np.float32(1), out=fz)
                            af = np.take(self.atm_lut_fd, sq[fsel]) * fz
                            a0 = alpha[fsel]
                            # Domina el color de la niebla donde es más densa que el aire.
                            pk[fsel] = np.where(af > a0, np.take(self.fog_pk, sq[fsel]), pk[fsel])
                            alpha[fsel] = a0 + af * (np.float32(1) - a0)
                    # Cobertura tramada en dos niveles: mezcla al 50 % y color pleno.
                    t2 = alpha * np.float32(2.0)
                    b_ = bay[aidx]
                    full = t2 > np.float32(1.0) + b_
                    half = ~full & (t2 > b_)
                    ai = aidx[half]
                    a_pk = pk[half]
                    ai_full = aidx[full]
                    a_pk_full = pk[full]

        if self.pal32 is None or self.pal_fmt != (canvas.get_shifts(), canvas.get_bitsize()):
            self._map_palette(canvas)
        arr = pygame.surfarray.pixels2d(canvas)
        region = arr[x0:x1, y0:y1]
        nx, ny = x1 - x0, y1 - y0
        buf = region.reshape(nx * ny)
        for di, lv in zip(parts_i, parts_l):
            buf[sel[di]] = self.pal32[lv]
        if ai.size:
            idx = sel[ai]
            m = self.half_mask
            buf[idx] = ((buf[idx] & m) >> np.uint32(1)) + ((a_pk & m) >> np.uint32(1))
        if ai_full is not None and ai_full.size:
            buf[sel[ai_full]] = a_pk_full
        region[...] = buf.reshape(nx, ny)
        del region, arr
        return True
