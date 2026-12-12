"""Dibujo procedural de naves a partir de su diseño (ship_designs.py).

La nave se describe en su propio sistema: x hacia la proa y y hacia el
"dorso", en fracciones de su longitud. Cada forma (dart, needle, hauler,
delta, saucer) es una lista de polígonos y detalles; el color sale de la
rampa del casco y la luz de la estrella. El tren de aterrizaje se despliega
de forma continua (0 recogido .. 1 desplegado) y la llama del motor crece
con el empuje.
"""
from __future__ import annotations

import math

import pygame
from pygame.math import Vector2

OUTLINE = (14, 12, 22)
GLASS = [(20, 40, 70), (60, 130, 190), (190, 240, 255)]
FLAME = [(255, 250, 220), (255, 190, 80), (240, 90, 40), (140, 40, 60)]

# forma -> (casco, detalles)  · coordenadas en fracciones de la longitud
SHAPES = {
    "dart": {
        "hull": [(0.52, 0.0), (0.26, 0.11), (-0.18, 0.15), (-0.48, 0.12), (-0.52, 0.02), (-0.48, -0.09),
                 (-0.1, -0.12), (0.3, -0.07)],
        "wing": [(-0.02, -0.05), (-0.44, -0.06), (-0.42, -0.24), (-0.3, -0.24)],
        "fin": [(-0.28, 0.13), (-0.48, 0.13), (-0.5, 0.3), (-0.42, 0.3)],
        "canopy": (0.2, 0.07, 0.085),
        "nozzle": (-0.52, 0.02),
        "gear": (0.18, -0.28),
        "belly": -0.1,
    },
    "needle": {
        "hull": [(0.6, 0.0), (0.3, 0.07), (-0.3, 0.1), (-0.5, 0.08), (-0.53, 0.0), (-0.5, -0.07),
                 (-0.3, -0.08), (0.3, -0.05)],
        "wing": [(-0.05, -0.04), (-0.4, -0.05), (-0.48, -0.3), (-0.36, -0.3)],
        "fin": [(0.28, 0.04), (0.16, 0.05), (0.12, 0.14), (0.18, 0.14)],
        "canopy": (0.22, 0.05, 0.06),
        "nozzle": (-0.53, 0.0),
        "gear": (0.15, -0.3),
        "belly": -0.07,
    },
    "hauler": {
        "hull": [(0.46, -0.02), (0.38, 0.16), (-0.42, 0.2), (-0.5, 0.12), (-0.5, -0.12), (-0.42, -0.16),
                 (0.36, -0.14)],
        "wing": [(-0.1, -0.12), (-0.38, -0.12), (-0.36, -0.22), (-0.14, -0.22)],
        "fin": [(-0.2, 0.18), (-0.44, 0.18), (-0.46, 0.3), (-0.3, 0.3)],
        "canopy": (0.3, 0.08, 0.07),
        "nozzle": (-0.5, 0.0),
        "gear": (0.24, -0.3),
        "belly": -0.16,
        "pods": True,
    },
    "delta": {
        "hull": [(0.55, 0.0), (0.1, 0.1), (-0.45, 0.16), (-0.5, 0.05), (-0.5, -0.06), (-0.4, -0.13),
                 (0.1, -0.1)],
        "wing": [(0.15, -0.08), (-0.48, -0.1), (-0.5, -0.32), (-0.36, -0.32)],
        "fin": [(-0.25, 0.14), (-0.46, 0.15), (-0.52, 0.34), (-0.44, 0.34)],
        "canopy": (0.14, 0.06, 0.07),
        "nozzle": (-0.5, 0.0),
        "gear": (0.2, -0.28),
        "belly": -0.11,
        "shield": True,
    },
    "saucer": {
        "hull": [(0.5, -0.02), (0.38, 0.08), (0.12, 0.12), (-0.12, 0.12), (-0.38, 0.08), (-0.5, -0.02),
                 (-0.38, -0.1), (0.38, -0.1)],
        "wing": [(0.3, -0.08), (-0.3, -0.08), (-0.22, -0.16), (0.22, -0.16)],
        "fin": None,
        "canopy": (0.0, 0.12, 0.13),
        "nozzle": (-0.5, -0.02),
        "gear": (0.26, -0.27),
        "belly": -0.13,
        "ring": True,
    },
}


def _poly(c, pts, col, outline=True):
    if outline:
        pygame.draw.polygon(c, OUTLINE, _grow(pts, 1.0))
    pygame.draw.polygon(c, col, pts)


def draw_ship(c: pygame.Surface, design, center: Vector2, forward: Vector2, scale: float, t: float,
              gear: float = 1.0, thrust: float = 0.0, light: float = 0.7, flip: bool = False) -> None:
    """Dibuja la nave con su proa en 'forward' (vector de pantalla) y 'scale' px por unidad."""
    if forward.length_squared() < 1e-9:
        forward = Vector2(1, 0)
    f = forward.normalize()
    up = Vector2(f.y, -f.x)                 # dorso: a la izquierda de la proa en pantalla Y-abajo
    if flip:
        up = -up
    L = design.length * scale
    shp = SHAPES.get(design.shape, SHAPES["dart"])

    def tx(p):
        return (center.x + (f.x * p[0] + up.x * p[1]) * L, center.y + (f.y * p[0] + up.y * p[1]) * L)

    shade = 3 if light > 0.8 else (2 if light > 0.45 else 1)
    hull = design.hull
    base, dark, hi = hull[shade], hull[max(0, shade - 1)], hull[min(3, shade + 1)]

    # Llama del motor (detrás de todo).
    if thrust > 0.02:
        nz = shp["nozzle"]
        k = thrust * (0.8 + 0.2 * math.sin(t * 37))
        tip = (nz[0] - 0.55 * k, nz[1])
        pygame.draw.polygon(c, FLAME[2], [tx((nz[0], nz[1] + 0.07)), tx(tip), tx((nz[0], nz[1] - 0.07))])
        pygame.draw.polygon(c, FLAME[1], [tx((nz[0], nz[1] + 0.045)), tx((nz[0] - 0.33 * k, nz[1])),
                                          tx((nz[0], nz[1] - 0.045))])
        pygame.draw.line(c, FLAME[0], tx(nz), tx((nz[0] - 0.15 * k, nz[1])), max(1, int(0.03 * L)))

    # Tren de aterrizaje.
    if gear > 0.02:
        gx0, gx1 = shp["gear"][0], -shp["gear"][0] - 0.12
        by = shp["belly"]
        drop = 0.2 * gear
        for gx in (gx0, gx1):
            top = (gx, by + 0.02)
            knee = (gx - 0.05 * gear, by - drop * 0.55)
            foot = (gx + 0.02, by - drop)
            w = max(1, int(0.03 * L))
            pygame.draw.line(c, OUTLINE, tx(top), tx(knee), w + 2)
            pygame.draw.line(c, OUTLINE, tx(knee), tx(foot), w + 2)
            pygame.draw.line(c, hull[1], tx(top), tx(knee), w)
            pygame.draw.line(c, hull[1], tx(knee), tx(foot), w)
            pad = [tx((foot[0] - 0.06, foot[1])), tx((foot[0] + 0.06, foot[1])),
                   tx((foot[0] + 0.04, foot[1] + 0.025)), tx((foot[0] - 0.04, foot[1] + 0.025))]
            _poly(c, pad, hull[2])

    # Ala / aleta del fondo, casco, detalles.
    if shp.get("wing"):
        _poly(c, [tx(p) for p in shp["wing"]], dark)
    _poly(c, [tx(p) for p in shp["hull"]], base)
    # Franja de sombra inferior y brillo superior.
    hp = shp["hull"]
    lower = [p for p in hp if p[1] < 0]
    if len(lower) >= 2:
        strip = [tx(p) for p in lower] + [tx((lower[-1][0], 0.0)), tx((lower[0][0], 0.0))]
        pygame.draw.polygon(c, dark, strip)
    top = sorted((p for p in hp if p[1] > 0), key=lambda p: -p[0])
    if len(top) >= 2:
        pygame.draw.lines(c, hi, False, [tx((p[0], p[1] - 0.02)) for p in top], max(1, int(0.025 * L)))
    if shp.get("pods"):
        for px in (-0.3, 0.05):
            pod = [tx((px + 0.2, 0.2)), tx((px, 0.2)), tx((px, 0.28)), tx((px + 0.2, 0.28))]
            _poly(c, pod, hull[2])
    if shp.get("shield"):
        pts = [tx((0.4, -0.05)), tx((-0.4, -0.12)), tx((-0.45, -0.16)), tx((0.3, -0.1))]
        pygame.draw.polygon(c, design.trim, pts)
    if shp.get("ring"):
        pygame.draw.line(c, design.trim, tx((-0.48, -0.02)), tx((0.48, -0.02)), max(1, int(0.03 * L)))
    if shp.get("fin"):
        _poly(c, [tx(p) for p in shp["fin"]], base)
        pygame.draw.line(c, design.trim, tx(shp["fin"][2]), tx(shp["fin"][3]), max(1, int(0.03 * L)))
    # Franja de color del diseño.
    pygame.draw.line(c, design.trim, tx((0.25, 0.0)), tx((-0.4, 0.0)), max(1, int(0.035 * L)))
    # Cabina.
    cx, cy, cr = shp["canopy"]
    q = tx((cx, cy))
    r = max(1, int(cr * L))
    pygame.draw.circle(c, OUTLINE, (int(q[0]), int(q[1])), r + 1)
    pygame.draw.circle(c, GLASS[1], (int(q[0]), int(q[1])), r)
    if r > 2:
        q2 = tx((cx + cr * 0.35, cy + cr * 0.35))
        pygame.draw.circle(c, GLASS[2], (int(q2[0]), int(q2[1])), max(1, r // 3))
    # Tobera y luces de navegación.
    nz = tx(shp["nozzle"])
    pygame.draw.circle(c, OUTLINE, (int(nz[0]), int(nz[1])), max(1, int(0.06 * L)) + 1)
    pygame.draw.circle(c, (90, 90, 110) if thrust < 0.05 else FLAME[1], (int(nz[0]), int(nz[1])), max(1, int(0.06 * L)))
    blink = int(t * 2.0) % 2 == 0
    nose = tx((shp["hull"][0][0] - 0.03, shp["hull"][0][1]))
    c.set_at((int(nose[0]), int(nose[1])), (255, 80, 80) if blink else (120, 30, 30))


def _grow(pts, px):
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    out = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        ln = math.hypot(dx, dy) or 1.0
        out.append((x + dx / ln * px, y + dy / ln * px))
    return out
