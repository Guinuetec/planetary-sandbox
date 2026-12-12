"""Generación procedural: ruido, terreno, texturas y decoración.

Todo se genera con NumPy a partir de una semilla, de modo que cada planeta
es reproducible y no se usa ninguna imagen externa.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

TAU = math.tau
TERRAIN_SAMPLES = 1024
_MASK32 = np.int64(0xFFFFFFFF)


# --------------------------------------------------------------------------
# Ruido de valor (value noise) vectorizado
# --------------------------------------------------------------------------
def _hash2(ix: np.ndarray, iy: np.ndarray, seed: int) -> np.ndarray:
    h = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & _MASK32
    h = ((h ^ (h >> 13)) * 1274126177) & _MASK32
    h = h ^ (h >> 16)
    return (h & 0xFFFF).astype(np.float32) / 65535.0


def value_noise(x: np.ndarray, y: np.ndarray, seed: int, period: int | None = None) -> np.ndarray:
    """Ruido de valor 2D en [0, 1]. Con 'period' es periódico (enlosable)."""
    x0 = np.floor(x)
    y0 = np.floor(y)
    fx = x - x0
    fy = y - y0
    fx = fx * fx * (3.0 - 2.0 * fx)
    fy = fy * fy * (3.0 - 2.0 * fy)
    ix0 = x0.astype(np.int64)
    iy0 = y0.astype(np.int64)
    ix1 = ix0 + 1
    iy1 = iy0 + 1
    if period:
        ix0 %= period
        iy0 %= period
        ix1 %= period
        iy1 %= period
    a = _hash2(ix0, iy0, seed)
    b = _hash2(ix1, iy0, seed)
    c = _hash2(ix0, iy1, seed)
    d = _hash2(ix1, iy1, seed)
    top = a + (b - a) * fx
    bot = c + (d - c) * fx
    return top + (bot - top) * fy


def fbm(x, y, seed: int, octaves: int = 4, period: int | None = None) -> np.ndarray:
    """Ruido fractal (suma de octavas) normalizado aproximadamente a [0, 1]."""
    total = np.zeros(np.broadcast(x, y).shape, dtype=np.float32)
    amp = 0.5
    norm = 0.0
    freq = 1.0
    for o in range(octaves):
        p = int(period * freq) if period else None
        total += amp * value_noise(x * freq, y * freq, seed + o * 101, p)
        norm += amp
        amp *= 0.5
        freq *= 2.0
    return total / norm


# --------------------------------------------------------------------------
# Terreno (perfil de altura polar)
# --------------------------------------------------------------------------
def generate_terrain(rng: np.random.Generator, radius: float, roughness: float,
                     mountains: int, mountain_height: float, mountain_width: float,
                     mesa: bool = False, max_slope: float = 0.8) -> np.ndarray:
    """Devuelve h(theta) muestreado en TERRAIN_SAMPLES ángulos.

    Combina armónicos suaves (ondulación general) con montañas localizadas
    y limita la pendiente para que siempre se pueda caminar por encima.
    """
    n = TERRAIN_SAMPLES
    th = np.linspace(0.0, TAU, n, endpoint=False)
    h = np.full(n, float(radius))
    for k in range(2, 13):
        amp = roughness * radius * 0.03 / (k ** 0.85) * rng.uniform(0.35, 1.0)
        h += amp * np.cos(k * th + rng.uniform(0, TAU))
    centers = []
    for _ in range(mountains):
        for _try in range(20):
            c = rng.uniform(0, TAU)
            if all(abs((c - o + math.pi) % TAU - math.pi) > mountain_width * 1.6 for o in centers):
                break
        centers.append(c)
        w = mountain_width * rng.uniform(0.75, 1.25)
        a = mountain_height * radius * rng.uniform(0.65, 1.0)
        d = ((th - c + math.pi) % TAU - math.pi) / w
        prof = np.where(np.abs(d) < 1.0, np.cos(d * math.pi / 2) ** 2, 0.0)
        if mesa:
            t = np.clip((prof - 0.2) / 0.45, 0.0, 1.0)
            prof = t * t * (3 - 2 * t)
        h += a * prof

    dth = TAU / n
    for _ in range(600):
        dh = (np.roll(h, -1) - np.roll(h, 1)) / (2 * dth)
        steep = np.abs(dh) / h > max_slope
        if not steep.any():
            break
        m = steep | np.roll(steep, 1) | np.roll(steep, -1)
        sm = 0.25 * np.roll(h, 1) + 0.5 * h + 0.25 * np.roll(h, -1)
        h = np.where(m, sm, h)
    return h


def terrain_slopes(h: np.ndarray) -> np.ndarray:
    dth = TAU / len(h)
    return (np.roll(h, -1) - np.roll(h, 1)) / (2 * dth)


# --------------------------------------------------------------------------
# Texturas planetarias (material + variación de tono)
# --------------------------------------------------------------------------
def build_planet_texture(heights: np.ndarray, biome, seed: int):
    """Genera la textura local (cartesiana) de un planeta.

    Devuelve (mat, off, ext):
      mat[ix, iy]  material 0=núcleo, 1=corteza, 2=detalle
      off[ix, iy]  desplazamiento de tono (-2..+2) para cráteres, bordes...
      ext          semitamaño: la coordenada local x corresponde a ix - ext
    """
    rng = np.random.default_rng(seed + 991)
    n = len(heights)
    ext = int(math.ceil(heights.max())) + 2
    coords = np.arange(-ext, ext + 1, dtype=np.float32)
    X = coords[:, None]
    Y = coords[None, :]
    r = np.sqrt(X * X + Y * Y)
    th = np.arctan2(Y, X) % TAU
    ti = (th / TAU * n).astype(np.int64) % n
    H = heights[ti]
    depth = H - r

    n1 = fbm(X / 15.0 + 50, Y / 15.0 + 50, seed, 4)
    n2 = fbm(X / 5.5 + 10, Y / 5.5 + 10, seed + 7, 3)
    # Coordenadas deformadas por ruido: rompen cualquier simetría radial.
    wx = X + (fbm(X / 22.0, Y / 22.0, seed + 3, 3) - 0.5) * 26.0
    wy = Y + (fbm(X / 22.0 + 9, Y / 22.0 + 4, seed + 5, 3) - 0.5) * 26.0

    shape = r.shape
    mat = np.zeros(shape, dtype=np.uint8)
    off = np.zeros(shape, dtype=np.int8)

    ct = biome.crust_thickness
    crust = depth < ct + (n1 - 0.5) * ct * 0.9
    mat[crust] = 1
    edge = depth < 1.6
    inner = ~crust

    style = biome.style
    if style == "garden":
        blot = fbm(wx / 9.0, wy / 9.0, seed + 11, 3)
        off[(blot < 0.4) & inner] -= 1
        off[(blot > 0.63) & inner] += 1
        f1, f2 = _worley(wx, wy, rng, max(12, ext // 3), ext)
        mat[(f1 < 2.2 + n2 * 1.5) & inner & (depth > ct + 2)] = 2
        off[crust & (n2 > 0.62)] += 1
        off[edge] += 1
    elif style == "desert":
        band = np.sin(wx * 0.32 + wy * 0.12 + n1 * 3.0)
        strata = (band > 0.25) & inner
        mat[strata] = 2
        off[(band > 0.8) & inner] += 1
        off[(band < -0.7) & inner] -= 1
        off[crust & (np.sin(X * 0.4 + n2 * 3.0) > 0.85)] += 1
        off[edge] += 1
    elif style == "ice":
        f1, f2 = _worley(wx, wy, rng, max(14, ext // 2), ext)
        cracks = ((f2 - f1) < 1.3) & (depth > 2)
        mat[cracks] = 2
        off[(f1 < 4.0) & inner] += 1
        off[(n1 < 0.38) & inner] -= 1
        off[edge] += 1
    elif style == "moon":
        maria = (n1 > 0.6) & (depth > 1.5)
        mat[maria] = 2
        _craters(rng, heights, X, Y, off, count=int(ext * 0.35), rmin=2.5, rmax=max(4.0, ext * 0.16))
        off[edge] += 1
    elif style == "volcanic":
        f1, f2 = _worley(wx, wy, rng, max(18, ext // 2), ext)
        cracks = ((f2 - f1) < 1.0) & (depth > 2.5)
        mat[cracks] = 2
        off[(f1 < 3.0) & inner] += 1
        off[(f2 - f1 < 3.0) & inner] -= 1
        off[crust & (n2 < 0.35)] -= 1
        _craters(rng, heights, X, Y, off, count=int(ext * 0.08), rmin=3, rmax=7)
    elif style == "fungal":
        f1, f2 = _worley(wx, wy, rng, max(16, ext // 2), ext)
        off[((f2 - f1) < 1.6) & inner] -= 1
        spots = (f1 < 1.6 + n2 * 1.2) & (depth > 2.5)
        mat[spots] = 2
        off[edge] += 1
    elif style == "pearl":
        f1, f2 = _worley(wx, wy, rng, max(10, ext // 2), ext)
        off[((f2 - f1) < 1.2)] += 1
        off[(f1 > 5.0) & (n1 < 0.45)] -= 1
        mat[(f1 < 1.8) & (depth > 2)] = 2
        off[edge] += 1

    np.clip(off, -2, 2, out=off)
    return mat, off, ext


def _worley(X, Y, rng, count, ext):
    """Distancias a los dos puntos característicos más cercanos (ruido celular)."""
    pts = rng.uniform(-ext, ext, (int(count), 2)).astype(np.float32)
    dx = X[..., None] - pts[:, 0]
    dy = Y[..., None] - pts[:, 1]
    d = np.sqrt(dx * dx + dy * dy)
    part = np.partition(d, 1, axis=-1)
    return part[..., 0], part[..., 1]


def _craters(rng, heights, X, Y, off, count, rmin, rmax):
    n = len(heights)
    for _ in range(max(1, count)):
        a = rng.uniform(0, TAU)
        h = heights[int(a / TAU * n) % n]
        cr = rng.uniform(rmin, rmax)
        dist_in = rng.uniform(-cr * 0.3, h * 0.75)
        cx = math.cos(a) * (h - dist_in)
        cy = math.sin(a) * (h - dist_in)
        d = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2)
        off[d < cr * 0.7] -= 1
        off[d < cr * 0.35] -= 1
        off[(d >= cr) & (d < cr + 1.4)] += 1


# --------------------------------------------------------------------------
# Decoración superficial
# --------------------------------------------------------------------------
@dataclass
class Decoration:
    """Objeto decorativo anclado a un ángulo local del planeta.

    'parts' usa coordenadas locales: x a lo largo de la tangente y
    y hacia fuera de la superficie. Tipos de parte:
      ("poly", rol, [(x, y), ...])
      ("circle", rol, (x, y), radio)
      ("line", rol, (x1, y1), (x2, y2), grosor)
    """
    kind: str
    angle: float
    parts: list = field(default_factory=list)
    height: float = 0.0
    sway: float = 0.0            # amplitud de balanceo (hierba, hongos)
    phase: float = 0.0
    lod: list | None = None      # partes simplificadas para la cámara lejana (árboles altos)


def _blob(rng, w, h, n=8, base=-1.5):
    pts = [(-w, base)]
    for i in range(n + 1):
        a = math.pi * i / n
        j = rng.uniform(0.75, 1.15)
        pts.append((-math.cos(a) * w * j, math.sin(a) * h * j))
    pts.append((w, base))
    return pts


def make_decoration(kind: str, angle: float, rng: np.random.Generator) -> Decoration:
    d = Decoration(kind, angle, phase=float(rng.uniform(0, TAU)))
    if kind == "rock":
        w = rng.uniform(2.0, 4.5)
        h = rng.uniform(1.5, 3.5)
        d.parts.append(("poly", "rock", _blob(rng, w, h)))
        if rng.random() < 0.4:
            d.parts.append(("poly", "rock", [(x + w * 1.1, y * 0.5) for x, y in _blob(rng, w * 0.5, h * 0.6)]))
        d.height = h
    elif kind == "tree":
        th = rng.uniform(7, 12)
        lean = rng.uniform(-1.2, 1.2)
        d.parts.append(("poly", "trunk", [(-1.0, -1), (1.0, -1), (0.6 + lean, th), (-0.6 + lean, th)]))
        cr = rng.uniform(3.5, 5.5)
        d.parts.append(("circle", "leaf", (lean, th + cr * 0.4), cr))
        d.parts.append(("circle", "leaf", (lean - cr * 0.7, th - cr * 0.1), cr * 0.75))
        d.parts.append(("circle", "leaf", (lean + cr * 0.75, th), cr * 0.7))
        d.height = th + cr * 1.4
        d.sway = 0.4
    elif kind == "grass":
        for _ in range(int(rng.integers(3, 6))):
            x = rng.uniform(-3, 3)
            ln = rng.uniform(2.0, 4.5)
            d.parts.append(("line", "grass", (x, -0.5), (x + rng.uniform(-1.4, 1.4), ln), 1))
        d.height = 4
        d.sway = 1.0
    elif kind == "crystal":
        for _ in range(int(rng.integers(2, 5))):
            x0 = rng.uniform(-3, 3)
            tilt = rng.uniform(-0.5, 0.5)
            ln = rng.uniform(5, 13)
            w = rng.uniform(1.2, 2.2)
            ct, st = math.cos(tilt), math.sin(tilt)
            local = [(-w, 0), (0, -1.5), (w, 0), (w * 0.4, ln * 0.85), (0, ln)]
            pts = [(x0 + px * ct + py * st, -px * st + py * ct) for px, py in local]
            d.parts.append(("poly", "crystal", pts))
        d.parts.append(("poly", "rock", _blob(rng, 4, 1.5)))
        d.height = 12
    elif kind == "spire":
        y = -1.0
        w = rng.uniform(4, 6)
        for _ in range(int(rng.integers(3, 5))):
            h = rng.uniform(3, 5)
            x = rng.uniform(-0.8, 0.8)
            d.parts.append(("poly", "rock", [(x - w, y), (x + w, y), (x + w * 0.8, y + h), (x - w * 0.8, y + h)]))
            y += h - 0.4
            w *= rng.uniform(0.6, 0.85)
        d.height = y
    elif kind == "cactus":
        h = rng.uniform(6, 10)
        d.parts.append(("line", "cactus", (0, -1), (0, h), 3))
        arm_y = h * rng.uniform(0.4, 0.6)
        side = 1 if rng.random() < 0.5 else -1
        d.parts.append(("line", "cactus", (0, arm_y), (3 * side, arm_y), 2))
        d.parts.append(("line", "cactus", (3 * side, arm_y), (3 * side, arm_y + 3.5), 2))
        d.parts.append(("circle", "glow", (0, h + 0.8), 0.9))
        d.height = h
    elif kind == "vent":
        w = rng.uniform(5, 8)
        h = rng.uniform(4, 7)
        d.parts.append(("poly", "rock", [(-w, -1), (w, -1), (w * 0.35, h), (-w * 0.35, h)]))
        d.parts.append(("poly", "glow", [(-w * 0.3, h - 1.2), (w * 0.3, h - 1.2), (w * 0.2, h + 0.4), (-w * 0.2, h + 0.4)]))
        d.height = h
    elif kind == "mushroom":
        h = rng.uniform(4, 10)
        cap = rng.uniform(3, 6)
        bend = rng.uniform(-1.5, 1.5)
        d.parts.append(("line", "stem", (0, -1), (bend, h), 2))
        pts = [(bend - cap, h - 0.8)]
        for i in range(7):
            a = math.pi * i / 6
            pts.append((bend - math.cos(a) * cap, h + math.sin(a) * cap * 0.65))
        pts.append((bend + cap, h - 0.8))
        d.parts.append(("poly", "cap", pts))
        d.height = h + cap * 0.65
        d.sway = 0.25
    elif kind == "coral":
        def branch(x, y, ang, ln, depth):
            x2 = x + math.cos(ang) * ln
            y2 = y + math.sin(ang) * ln
            d.parts.append(("line", "coral", (x, y), (x2, y2), 2 if depth == 0 else 1))
            if depth < 2:
                for s in (-1, 1):
                    branch(x2, y2, ang + s * rng.uniform(0.3, 0.7), ln * 0.7, depth + 1)
        branch(0, -1, math.pi / 2 + rng.uniform(-0.3, 0.3), rng.uniform(3, 5), 0)
        d.height = 9
        d.sway = 0.3
    return d


def generate_decorations(rng: np.random.Generator, heights: np.ndarray, slopes: np.ndarray,
                         decor_spec: list, avoid_angles: list[float], radius: float) -> list[Decoration]:
    n = len(heights)
    circumference = TAU * radius
    out = []
    for kind, density in decor_spec:
        count = int(round(density * circumference / 100.0))
        placed = 0
        tries = 0
        while placed < count and tries < count * 20:
            tries += 1
            a = float(rng.uniform(0, TAU))
            i = int(a / TAU * n) % n
            if abs(slopes[i]) / heights[i] > 0.45:
                continue
            if any(abs((a - b + math.pi) % TAU - math.pi) * radius < 14 for b in avoid_angles):
                continue
            out.append(make_decoration(kind, a, rng))
            placed += 1
    # Los objetos pequeños se dibujan delante: ordenar por altura descendente.
    out.sort(key=lambda d: -d.height)
    return out
