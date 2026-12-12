"""Árboles altos procedurales por especie (etapa 21).

Cada especie es un conjunto de parámetros (altura, ramificación, forma de copa,
colores) y `make_tree` genera una `Decoration` con partes poly/circle/line en el
sistema local del suelo (x tangente, y hacia fuera), igual que el resto de la
decoración: así reutiliza el dibujo, las sombras y el balanceo con el viento.

Cada árbol lleva también una versión simplificada (`lod`: tronco y una o dos
masas de copa) que el dibujo usa al alejar la cámara.

La densidad depende de la región (`REGION_TREES`): no todos los planetas son la
Tierra. TERRA tiene robles, abedules y coníferas; VERDANT, gigantes emergentes
con copa en parasol y sauces de pantano; UMBRA, tallos luminosos en espiral;
IGNIS, troncos calcinados con brasas; CRYON, pinos escarchados. TITAN, FERRUM y
SELENITA no tienen árboles.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from procgen import Decoration

TAU = math.tau


@dataclass(frozen=True)
class Species:
    key: str
    height: tuple            # (mín, máx) del tronco hasta la copa
    canopy: str              # round | cone | umbrella | droop | bulb | bare | frost
    bark: str                # rol de color del tronco
    leaf: str = "leaf"
    width: float = 1.6       # medio ancho del tronco en la base
    depth: int = 2           # niveles de ramificación
    spread: float = 0.6      # apertura de las ramas (rad)
    branch_at: float = 0.55  # fracción del tronco donde empiezan las ramas
    lean: float = 0.08       # inclinación máxima del tronco (rad)
    crown: float = 0.22      # tamaño de las masas de copa relativo a la altura
    sway: float = 0.0


SPECIES = {
    "oak": Species("oak", (22, 36), "round", "trunk", "leaf", 2.0, 2, 0.75, 0.45, 0.08, 0.2),
    "birch": Species("birch", (28, 42), "round", "bark_pale", "leaf2", 1.1, 2, 0.4, 0.55, 0.05, 0.12),
    "tall_conifer": Species("tall_conifer", (40, 72), "cone", "trunk", "pine", 1.8, 0, 0.0, 0.18, 0.03, 0.3),
    "emergent": Species("emergent", (62, 96), "umbrella", "trunk", "jungle_leaf", 3.0, 2, 0.9, 0.78, 0.04, 0.2),
    "willow": Species("willow", (20, 30), "droop", "trunk", "willow", 1.8, 2, 0.95, 0.5, 0.12, 0.18, 0.2),
    "glowstalk": Species("glowstalk", (26, 48), "bulb", "stalk", "cap", 1.4, 2, 0.7, 0.6, 0.2, 0.08, 0.15),
    "ash_snag": Species("ash_snag", (14, 26), "bare", "ash_bark", "ember", 1.5, 2, 0.8, 0.4, 0.18, 0.0),
    "frost_pine": Species("frost_pine", (24, 44), "frost", "trunk", "pine", 1.5, 0, 0.0, 0.16, 0.03, 0.32),
}

# Árboles por región: [(especie, peso)]; × TREE_DENSITY = árboles por cada 100 u de arco.
TREE_DENSITY = 4.0
REGION_TREES = {
    # TERRA
    "grassland": [("oak", 0.35), ("birch", 0.15)],
    "forest": [("oak", 0.8), ("tall_conifer", 0.6), ("birch", 0.5)],
    "hills": [("oak", 0.35), ("birch", 0.3)],
    "mountains": [("tall_conifer", 0.35)],
    "tundra": [("tall_conifer", 0.45)],
    # VERDANT
    "jungle": [("emergent", 0.45), ("oak", 0.5)],
    "deep_forest": [("tall_conifer", 0.7), ("emergent", 0.3)],
    "swamp": [("willow", 0.6)],
    "verdant_hills": [("oak", 0.45), ("birch", 0.2)],
    "meadow": [("oak", 0.08)],
    # UMBRA
    "glow_forest": [("glowstalk", 0.9)],
    "umbral_marsh": [("glowstalk", 0.25), ("willow", 0.2)],
    # IGNIS
    "ash_desert": [("ash_snag", 0.4)],
    "basalt_plains": [("ash_snag", 0.08)],
    # CRYON
    "snow_tundra": [("frost_pine", 0.55)],
    "snow_hills": [("frost_pine", 0.75)],
}

# Colores extra de la vegetación (4 tonos, de sombra a luz).
def _hex(*cols):
    return [tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) for c in cols]


TREE_COLORS = {
    "bark_pale": _hex("4a4648", "8a8486", "c8c2c0", "eeeae4"),
    "leaf2": _hex("2a4a1e", "4e7a2a", "8aae3a", "d0e070"),
    "jungle_leaf": _hex("0a2e1e", "145236", "247a44", "56b05a"),
    "willow": _hex("1e3a2a", "3a6040", "6a8e54", "a8c47a"),
    "stalk": _hex("1a1430", "3a2e5e", "6a5a9a", "a898d8"),
    "ash_bark": _hex("0e0a0c", "221a1a", "3a2e2a", "5a4840"),
    "ember": _hex("8a1e0a", "d6400e", "ff8a2a", "ffd080"),
    "frost": _hex("8aa4c0", "c0d4e8", "e4eef8", "ffffff"),
}
TREE_EMISSIVE = ("ember",)


def _taper(x0, y0, x1, y1, w0, w1):
    """Cuadrilátero de un segmento de tronco que se estrecha."""
    dx, dy = x1 - x0, y1 - y0
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln, dx / ln
    return [(x0 + nx * w0, y0 + ny * w0), (x1 + nx * w1, y1 + ny * w1),
            (x1 - nx * w1, y1 - ny * w1), (x0 - nx * w0, y0 - ny * w0)]


def make_tree(species: str, angle: float, rng) -> Decoration:
    sp = SPECIES[species]
    d = Decoration("tree_" + species, angle, phase=float(rng.uniform(0, TAU)))
    H = float(rng.uniform(*sp.height))
    lean = float(rng.uniform(-sp.lean, sp.lean))
    w = sp.width * (0.8 + 0.4 * H / sp.height[1])
    parts: list = []
    tips: list = []

    # Tronco en 3 tramos con curvatura leve (en espiral para los tallos luminosos).
    pts = [(0.0, -1.5)]
    bend = float(rng.uniform(-1, 1)) * (0.35 if sp.canopy == "bulb" else 0.12)
    for k in range(1, 4):
        f = k / 3
        x = math.sin(lean) * H * f + math.sin(f * math.pi * (2 if sp.canopy == "bulb" else 1)) * bend * H * 0.15
        pts.append((x, H * f))
    for k in range(3):
        (x0, y0), (x1, y1) = pts[k], pts[k + 1]
        parts.append(("poly", sp.bark, _taper(x0, y0, x1, y1, w * (1 - 0.25 * k), w * (0.75 - 0.25 * k) + 0.3)))
    if sp.canopy == "umbrella":
        # Raíces tabulares de los gigantes de la selva.
        for s in (-1, 1):
            parts.append(("poly", sp.bark, [(s * w * 0.6, 6), (s * w * 2.6, -1.5), (s * w * 0.6, -1.5)]))
    top = pts[-1]

    # Ramas recursivas desde el tramo alto del tronco.
    def branch(x, y, ang, ln, wd, depth):
        x2, y2 = x + math.cos(ang) * ln, y + math.sin(ang) * ln
        parts.append(("line", sp.bark, (x, y), (x2, y2), max(1, int(round(wd)))))
        if depth <= 1:
            tips.append((x2, y2))
            return
        for s in (-1, 1):
            a = ang + s * sp.spread * float(rng.uniform(0.6, 1.1))
            branch(x2, y2, a, ln * float(rng.uniform(0.55, 0.75)), wd * 0.65, depth - 1)

    if sp.depth > 0:
        n_br = 2 + int(rng.integers(0, 2))
        for i in range(n_br):
            f = sp.branch_at + (1 - sp.branch_at) * (i / max(1, n_br - 1)) * 0.8
            bx = math.sin(lean) * H * f
            side = -1 if i % 2 == 0 else 1
            a = math.pi / 2 + side * sp.spread * float(rng.uniform(0.7, 1.2))
            branch(bx, H * f, a, H * float(rng.uniform(0.18, 0.28)), w * 0.7, sp.depth)
        tips.append(top)
    else:
        tips.append(top)

    leaf = sp.leaf
    crown = H * sp.crown
    lod_canopy = None
    if sp.canopy == "round":
        for (x, y) in tips:
            r = crown * float(rng.uniform(0.75, 1.15))
            parts.append(("circle", leaf, (x, y + r * 0.2), r))
        parts.append(("circle", leaf, (top[0], top[1] + crown * 0.5), crown * 1.1))
        lod_canopy = ("circle", leaf, (top[0], top[1]), crown * 1.6)
    elif sp.canopy in ("cone", "frost"):
        tiers = 4 + int(rng.integers(0, 3))
        base_y = H * 0.18
        span = H * 1.02 - base_y
        for i in range(tiers):
            f0 = i / tiers
            y0 = base_y + span * f0 * 0.82
            ww = H * 0.22 * (1.0 - f0 * 0.75) * float(rng.uniform(0.9, 1.1))
            cx = math.sin(lean) * y0
            tri = [(cx - ww, y0), (cx + ww, y0), (cx + ww * 0.1, y0 + span * 0.34)]
            parts.append(("poly", leaf, tri))
            if sp.canopy == "frost":
                parts.append(("poly", "frost", [(cx - ww * 0.55, y0 + span * 0.16), (cx + ww * 0.5, y0 + span * 0.15),
                                                 (cx + ww * 0.1, y0 + span * 0.34)]))
        lod_canopy = ("poly", leaf, [(-H * 0.22, base_y), (H * 0.22, base_y), (math.sin(lean) * H, H * 1.05)])
    elif sp.canopy == "umbrella":
        cx, cy = top
        span = H * 0.42
        pts_u = [(cx - span, cy + 1)]
        for i in range(9):
            a = math.pi * i / 8
            pts_u.append((cx - math.cos(a) * span, cy + 2 + math.sin(a) * crown * float(rng.uniform(0.7, 1.0))))
        pts_u.append((cx + span, cy + 1))
        parts.append(("poly", leaf, pts_u))
        for (x, y) in tips[:-1]:
            parts.append(("circle", leaf, (x, y + 1), crown * 0.55))
        # Lianas.
        for _ in range(3):
            vx = cx + float(rng.uniform(-span * 0.8, span * 0.8))
            parts.append(("line", "willow", (vx, cy + 1), (vx + float(rng.uniform(-1, 1)), cy - H * 0.25), 1))
        lod_canopy = ("poly", leaf, [(cx - span, cy), (cx + span, cy), (cx, cy + crown)])
    elif sp.canopy == "droop":
        for (x, y) in tips:
            parts.append(("circle", leaf, (x, y), crown * 0.7))
            for k in range(4):
                dx = (k - 1.5) * crown * 0.35
                ln = H * float(rng.uniform(0.3, 0.55))
                parts.append(("line", leaf, (x + dx, y), (x + dx * 1.3, y - ln), 1))
        lod_canopy = ("circle", leaf, (top[0], top[1] - crown * 0.3), crown * 1.6)
    elif sp.canopy == "bulb":
        for (x, y) in tips:
            r = max(1.6, crown * float(rng.uniform(0.6, 1.1)))
            parts.append(("circle", "stalk", (x, y - 0.4), r * 1.25))
            parts.append(("circle", leaf, (x, y), r))
        lod_canopy = ("circle", leaf, top, crown * 1.4)
    elif sp.canopy == "bare":
        for (x, y) in tips:
            if rng.random() < 0.45:
                parts.append(("circle", "ember", (x, y), 0.9))
        lod_canopy = None

    d.parts = parts
    trunk_lod = ("line", sp.bark, (0.0, -1.0), top, max(1, int(round(w))))
    d.lod = [trunk_lod] + ([lod_canopy] if lod_canopy else [])
    d.height = H + (crown if sp.canopy not in ("bare",) else 0.0)
    d.sway = sp.sway
    return d


def place_trees(arcs, h, sea_level, sea_kind, slopes, R, landmark_angles, seed: int) -> list:
    """Árboles de todas las regiones, con su propio generador (no altera el resto del mundo)."""
    import numpy as np

    rng = np.random.default_rng(seed + 2121)
    n = len(h)
    out = []
    for key, a0, a1 in arcs:
        spec = REGION_TREES.get(key)
        if not spec:
            continue
        arc_len = (a1 - a0) * R
        for species, density in spec:
            # Densidad con algo de variación por tramo (claros y bosquetes).
            count = int(round(density * TREE_DENSITY * arc_len / 100.0 * float(rng.uniform(0.7, 1.3))))
            tries = 0
            while count > 0 and tries < 200 + count * 6:
                tries += 1
                a = float(rng.uniform(a0, a1)) % TAU
                i = int(a / TAU * n) % n
                if abs(slopes[i]) / h[i] > 0.35:
                    continue
                if sea_kind and sea_level[i] > h[i] - 1.0:
                    continue
                if any(abs((a - b + math.pi) % TAU - math.pi) * R < 45 for b in landmark_angles):
                    continue
                out.append(make_tree(species, a, rng))
                count -= 1
    return out
