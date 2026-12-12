"""Dibujo del explorador robótico a partir de su esqueleto procedural.

El robot tiene una silueta propia: cabeza en forma de caja con un único ojo
cian alargado, antena con luz, hombros con hombreras, extremidades finas con
articulaciones redondas visibles, pies en cuña y un conector en la espalda
del que sale el cable de carga (con una clavija al final). Una franja
naranja en el pecho y la luz de batería le dan color.
"""
from __future__ import annotations

import math

import pygame
from pygame.math import Vector2

import lighting

OUTLINE = (16, 14, 26)
METAL = [(44, 48, 64), (86, 94, 114), (138, 150, 168), (196, 206, 216), (236, 240, 244)]
JOINT = [(28, 30, 42), (70, 76, 92), (120, 128, 144)]
ACCENT = [(150, 70, 20), (232, 132, 38), (255, 196, 90)]
EYE = [(20, 60, 80), (70, 200, 240), (200, 252, 255)]
CABLE = [(18, 18, 24), (46, 46, 58), (82, 82, 98)]
CABLE_STRIPE = (224, 150, 60)
PLUG = [(60, 62, 72), (150, 154, 166), (214, 218, 226)]
JET = [(255, 240, 190), (255, 170, 60), (220, 80, 40)]


def _battery_color(f: float):
    if f > 0.5:
        return (110, 230, 150)
    if f > 0.2:
        return (255, 200, 80)
    return (255, 80, 80)


def draw_robot(c: pygame.Surface, player, pos: Vector2, up_angle: float, cam, t: float) -> None:
    z = cam.zoom
    base = cam.world_to_screen(pos)
    up = cam.world_vec_to_screen(Vector2(math.cos(up_angle), math.sin(up_angle)))
    right = Vector2(-up.y, up.x)
    f = player.facing
    sq = player.squash
    sx = z / math.sqrt(sq)
    sy = z * sq

    def tx(p):
        x = p[0] * f
        return (base.x + right.x * x * sx + up.x * p[1] * sy, base.y + right.y * x * sx + up.y * p[1] * sy)

    sk = player.rig.skeleton()
    lx, ly, _ = lighting.light_dir(pos.x, pos.y)
    ls = cam.world_vec_to_screen(Vector2(lx, ly))
    light = up.dot(ls) * 0.5 + right.dot(ls) * f * 0.35 + 0.55
    shade = 3 if light > 0.85 else (2 if light > 0.45 else 1)
    body_col = METAL[shade]
    body_dark = METAL[shade - 1]
    lw = max(1, int(round(1.3 * z)))

    # --- Cable (detrás de todo) --------------------------------------------
    draw_cable(c, player.cable, cam, z)

    def limb(a, b, col, width):
        pa, pb = tx(a), tx(b)
        pygame.draw.line(c, OUTLINE, pa, pb, width + 2)
        pygame.draw.line(c, col, pa, pb, width)

    def joint(p, col, r=0.75):
        q = tx(p)
        rr = max(1, int(r * z))
        pygame.draw.circle(c, OUTLINE, (int(q[0]), int(q[1])), rr + 1)
        pygame.draw.circle(c, col, (int(q[0]), int(q[1])), rr)

    def foot(k, a, col):
        heel = Vector2(a.x - 0.7, a.y + 0.15)
        toe = Vector2(a.x + 1.3, a.y + 0.05)
        top = Vector2(a.x + 0.2, a.y + 0.9)
        pts = [tx(heel), tx(toe), tx(top)]
        pygame.draw.polygon(c, OUTLINE, _grow(pts, 1.0))
        pygame.draw.polygon(c, col, pts)

    def arm(i, col, jcol):
        sh, el, hd = sk.shoulders[i], sk.elbows[i], sk.hands[i]
        limb(sh, el, col, lw)
        limb(el, hd, col, lw)
        joint(el, jcol, 0.6)
        q = tx(hd)
        pygame.draw.circle(c, OUTLINE, (int(q[0]), int(q[1])), max(1, int(0.8 * z)) + 1)
        pygame.draw.circle(c, col, (int(q[0]), int(q[1])), max(1, int(0.8 * z)))

    def leg(i, col, jcol):
        hp, kn, ft = sk.hips[i], sk.knees[i], sk.feet[i]
        limb(hp, kn, col, lw + (1 if z > 1.6 else 0))
        limb(kn, Vector2(ft.x, ft.y + 0.6), col, lw)
        joint(kn, jcol, 0.7)
        foot(i, ft, col)

    # Extremidades del fondo (más oscuras).
    arm(1, METAL[max(0, shade - 2)], JOINT[0])
    leg(1, METAL[max(0, shade - 2)], JOINT[0])

    # --- Torso ---------------------------------------------------------------
    axis = Vector2(math.sin(sk.lean), math.cos(sk.lean))
    fw = Vector2(axis.y, -axis.x)
    pel, nk = sk.pelvis, sk.neck
    torso = [pel + fw * 1.7 - axis * 0.3, pel - fw * 1.9 - axis * 0.3,
             nk - fw * 2.4 - axis * 0.2, nk + fw * 2.2 - axis * 0.2]
    pts = [tx(p) for p in torso]
    pygame.draw.polygon(c, OUTLINE, _grow(pts, 1.0))
    pygame.draw.polygon(c, body_col, pts)
    # Panel inferior más oscuro y franja de acento.
    pygame.draw.polygon(c, body_dark, [tx(torso[0]), tx(torso[1]), tx(torso[1] + axis * 1.3), tx(torso[0] + axis * 1.3)])
    stripe_a = pel + axis * 2.6
    pygame.draw.line(c, ACCENT[1], tx(stripe_a + fw * 1.9), tx(stripe_a - fw * 2.1), max(1, int(0.9 * z)))
    # Conector del cable en la espalda.
    port = sk.port
    pp = [tx(port + fw * 0.2 + axis * 0.8), tx(port - fw * 0.9 + axis * 0.8),
          tx(port - fw * 0.9 - axis * 0.8), tx(port + fw * 0.2 - axis * 0.8)]
    pygame.draw.polygon(c, OUTLINE, _grow(pp, 0.6))
    pygame.draw.polygon(c, JOINT[1], pp)
    # Luz de batería en el pecho.
    bl = tx(pel + axis * 3.6 + fw * 1.0)
    bcol = _battery_color(player.battery.fraction)
    if player.battery.charging and int(t * 4) % 2 == 0:
        bcol = (200, 255, 220)
    pygame.draw.circle(c, bcol, (int(bl[0]), int(bl[1])), max(1, int(0.6 * z)))
    # Hombrera.
    so = sk.shoulders[0]
    q = tx(so)
    pygame.draw.circle(c, OUTLINE, (int(q[0]), int(q[1])), max(1, int(1.15 * z)) + 1)
    pygame.draw.circle(c, ACCENT[1] if shade >= 2 else ACCENT[0], (int(q[0]), int(q[1])), max(1, int(1.15 * z)))

    # --- Cabeza ------------------------------------------------------------
    tilt = sk.lean + player.rig.pose["head"]
    hu = Vector2(math.sin(tilt), math.cos(tilt))
    hf = Vector2(hu.y, -hu.x)
    hc = sk.head
    hw, hh = 3.0, 2.2
    head = [hc + hf * hw + hu * hh, hc - hf * (hw - 0.4) + hu * hh,
            hc - hf * hw - hu * (hh - 0.3), hc + hf * (hw + 0.3) - hu * (hh - 0.5)]
    pts = [tx(p) for p in head]
    pygame.draw.polygon(c, OUTLINE, _grow(pts, 1.0))
    pygame.draw.polygon(c, body_col, pts)
    pygame.draw.line(c, METAL[min(4, shade + 1)], tx(head[0]), tx(head[1]), max(1, int(0.6 * z)))
    # Ojo: ranura alargada en la cara frontal que parpadea de vez en cuando.
    blink = (t % 4.3) < 0.12
    e0 = hc + hf * 0.6 + hu * 0.3
    e1 = hc + hf * 2.7 + hu * 0.3
    if blink:
        pygame.draw.line(c, EYE[0], tx(e0), tx(e1), max(1, int(0.4 * z)))
    else:
        pygame.draw.line(c, EYE[0], tx(e0), tx(e1), max(1, int(1.4 * z)))
        pygame.draw.line(c, EYE[1], tx(e0 + hf * 0.2), tx(e1 - hf * 0.2), max(1, int(0.8 * z)))
        q = tx(e1 - hf * 0.5)
        c.set_at((int(q[0]), int(q[1])), EYE[2])
    # Antena con luz.
    a0, a1 = sk.antenna
    pygame.draw.line(c, OUTLINE, tx(a0), tx(a1), max(1, int(0.7 * z)) + 1)
    pygame.draw.line(c, METAL[2], tx(a0), tx(a1), max(1, int(0.7 * z)))
    glow = 0.5 + 0.5 * math.sin(t * 4.0)
    tip = tuple(int(ACCENT[0][k] + (ACCENT[2][k] - ACCENT[0][k]) * glow) for k in range(3))
    q = tx(a1)
    pygame.draw.circle(c, tip, (int(q[0]), int(q[1])), max(1, int(0.9 * z)))

    # Extremidades delanteras.
    leg(0, body_col, JOINT[2])
    arm(0, body_col, JOINT[2])

    # Llamas de los propulsores (en los pies).
    if player.jetting:
        for i in (0, 1):
            ft = sk.feet[i]
            flick = 0.7 + 0.3 * math.sin(t * 40 + i * 2)
            p0 = Vector2(ft.x + 0.2, ft.y - 0.1)
            p1 = Vector2(ft.x + 0.2, ft.y - 2.8 * flick)
            pygame.draw.line(c, JET[2], tx(p0), tx(p1), max(1, int(1.3 * z)))
            pygame.draw.line(c, JET[1], tx(p0), tx(Vector2(p1.x, p1.y * 0.6 + p0.y * 0.4)), max(1, int(0.9 * z)))
            q = tx(p0)
            c.set_at((int(q[0]), int(q[1])), JET[0])


def draw_cable(c: pygame.Surface, cable, cam, z: float) -> None:
    pts = [cam.world_to_screen(p) for p in cable.points]
    if len(pts) < 2:
        return
    w = max(1, int(round(0.9 * z)))
    pygame.draw.lines(c, OUTLINE, False, pts, w + 2)
    pygame.draw.lines(c, CABLE[1], False, pts, w)
    # Franja aislante cada pocos segmentos.
    for i in range(2, len(pts) - 1, 3):
        pygame.draw.line(c, CABLE_STRIPE, pts[i], pts[i + 1], max(1, w - 1))
    if not getattr(cable, "show_plug", True):
        return
    # Clavija.
    end = cable.points[-1]
    d = cam.world_vec_to_screen(cable.plug_dir)
    if d.length_squared() < 1e-6:
        d = Vector2(0, 1)
    d = d.normalize()
    n = Vector2(-d.y, d.x)
    s = cam.world_to_screen(end)
    L, W = 1.8 * z, 0.9 * z
    body = [s - n * W, s + n * W, s + n * W + d * L, s - n * W + d * L]
    pygame.draw.polygon(c, OUTLINE, _grow(body, 1.0))
    pygame.draw.polygon(c, PLUG[1], body)
    for k in (-0.45, 0.45):
        a = s + d * L + n * (W * k)
        pygame.draw.line(c, PLUG[2], a, a + d * max(1.0, 0.8 * z), 1)
    if cable.connected:
        q = s + d * L * 0.5
        pygame.draw.circle(c, (120, 255, 180), (int(q.x), int(q.y)), max(1, int(0.5 * z)))


def _grow(pts, px):
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    out = []
    for x, y in pts:
        dx, dy = x - cx, y - cy
        ln = math.hypot(dx, dy) or 1.0
        out.append((x + dx / ln * px, y + dy / ln * px))
    return out
