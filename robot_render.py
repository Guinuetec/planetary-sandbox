"""Dibujo del explorador robótico a partir de su esqueleto procedural.

Silueta propia (se conserva desde la etapa 2): cabeza en forma de caja con un
único ojo cian alargado, antena con luz, hombreras naranjas, extremidades finas
con articulaciones visibles y pies en cuña. Desde la etapa 19 está construido
como una máquina de exploración:

* torso en dos piezas (pecho achaflanado y cadera) unidas por una columna con
  costillas, panel frontal con un indicador de batería de 3 segmentos;
* mochila con el **carrete del cable**: el cable sale de su buje, el carrete
  gira cuando el cable entra o sale y su anillo brilla en verde al cargar;
* cabeza con visor hundido, ojo que mira (se mueve dentro del visor), sensor
  secundario ámbar, oreja con perno, barbilla y base de antena;
* brazos con hombrera, antebrazo ensanchado y pinza de dos dedos que se abre;
* piernas con muslo, pistón hidráulico, rodillera, espinilla, tobillo y pie
  con suela que rueda de talón a punta;
* luces emisivas (ojo, antena, batería, conector) con un halo suave que se
  nota más en sombra.

Los detalles pequeños solo se dibujan con zoom suficiente (nivel de detalle).
"""
from __future__ import annotations

import math

import pygame
from pygame.math import Vector2

import lighting

OUTLINE = (16, 14, 26)
METAL = [(44, 48, 64), (86, 94, 114), (138, 150, 168), (196, 206, 216), (236, 240, 244)]
PANEL = [(34, 36, 50), (56, 60, 78), (84, 90, 110)]
JOINT = [(28, 30, 42), (70, 76, 92), (120, 128, 144)]
ACCENT = [(150, 70, 20), (232, 132, 38), (255, 196, 90)]
EYE = [(20, 60, 80), (70, 200, 240), (200, 252, 255)]
AMBER = (255, 170, 60)
CHARGE = (120, 255, 170)
CABLE = [(18, 18, 24), (46, 46, 58), (82, 82, 98)]
CABLE_STRIPE = (224, 150, 60)
PLUG = [(60, 62, 72), (150, 154, 166), (214, 218, 226)]
JET = [(255, 240, 190), (255, 170, 60), (220, 80, 40)]

DETAIL_Z = 1.8      # zoom a partir del cual se dibujan remaches, rejillas y pistones
SIMPLE_Z = 0.7      # por debajo: silueta sencilla

_glow_cache: dict = {}


def _battery_color(f: float):
    if f > 0.5:
        return (110, 230, 150)
    if f > 0.2:
        return (255, 200, 80)
    return (255, 80, 80)


def _glow(radius: int, color) -> pygame.Surface:
    key = (radius, color)
    g = _glow_cache.get(key)
    if g is None:
        size = radius * 2 + 1
        g = pygame.Surface((size, size), pygame.SRCALPHA)
        for r in range(radius, 0, -1):
            a = int(55 * (1 - r / (radius + 1)) ** 2)
            pygame.draw.circle(g, (*color, a), (radius, radius), r)
        _glow_cache[key] = g
    return g


def _rotp(p: Vector2, a: float) -> Vector2:
    ca, sa = math.cos(a), math.sin(a)
    return Vector2(p.x * ca - p.y * sa, p.x * sa + p.y * ca)


def draw_robot(c: pygame.Surface, player, pos: Vector2, up_angle: float, cam, t: float) -> None:
    z = cam.zoom
    base = cam.world_to_screen(pos)
    up = cam.world_vec_to_screen(Vector2(math.cos(up_angle), math.sin(up_angle)))
    right = Vector2(-up.y, up.x)
    rig = player.rig
    f = rig.turn_scale if hasattr(rig, "turn_scale") else player.facing
    sq = player.squash
    sx = z / math.sqrt(sq)
    sy = z * sq
    detail = z >= DETAIL_Z

    def tx(p):
        x = p[0] * f
        return (base.x + right.x * x * sx + up.x * p[1] * sy, base.y + right.y * x * sx + up.y * p[1] * sy)

    def ipt(p):
        q = tx(p)
        return (int(round(q[0])), int(round(q[1])))

    sk = rig.skeleton()
    pose = rig.pose
    lx, ly, _ = lighting.light_dir(pos.x, pos.y)
    ls = cam.world_vec_to_screen(Vector2(lx, ly))
    light = up.dot(ls) * 0.5 + right.dot(ls) * (1 if f > 0 else -1) * 0.35 + 0.55
    shade = 3 if light > 0.85 else (2 if light > 0.45 else 1)
    body_col = METAL[shade]
    body_dark = METAL[shade - 1]
    body_hi = METAL[min(4, shade + 1)]
    emissive = 0.55 + 0.45 * (1.0 - min(1.0, max(0.0, light)))     # las luces se notan más en sombra
    lw = max(1, int(round(1.3 * z)))

    # --- Cable (detrás de todo) --------------------------------------------
    draw_cable(c, player.cable, cam, z)

    def poly(pts, col, grow=1.0):
        q = [tx(p) for p in pts]
        pygame.draw.polygon(c, OUTLINE, _grow(q, grow))
        pygame.draw.polygon(c, col, q)
        return q

    def line(a, b, col, w=1):
        pygame.draw.line(c, col, tx(a), tx(b), w)

    def dot(p, col, r):
        q = ipt(p)
        rr = max(1, int(r * z))
        pygame.draw.circle(c, OUTLINE, q, rr + 1)
        pygame.draw.circle(c, col, q, rr)

    def glow(p, col, r):
        if z < 1.0:
            return
        g = _glow(max(2, int(r * z * emissive)), col)
        q = ipt(p)
        c.blit(g, (q[0] - g.get_width() // 2, q[1] - g.get_height() // 2), special_flags=pygame.BLEND_ADD)

    def seg(a, b, wa, wb, col):
        """Pieza alargada que se estrecha de 'a' (ancho wa) a 'b' (ancho wb)."""
        d = b - a
        if d.length_squared() < 1e-9:
            return
        n = Vector2(-d.y, d.x).normalize()
        return poly([a + n * wa, b + n * wb, b - n * wb, a - n * wa], col, 0.8)

    if z < SIMPLE_Z:
        _draw_simple(c, sk, tx, body_col, lw)
        return

    # --- Extremidades del fondo (más oscuras) --------------------------------
    def arm(i, col, jcol, front):
        sh, el, hd = sk.shoulders[i], sk.elbows[i], sk.hands[i]
        seg(sh, el, 0.62, 0.48, col)
        d = hd - el
        dn = d.normalize() if d.length_squared() > 1e-9 else Vector2(0, -1)
        wrist = el + d * 0.78
        seg(el, wrist, 0.5, 0.72, col)                                   # antebrazo ensanchado
        seg(wrist - dn * 0.1, wrist + dn * 0.35, 0.62, 0.62, JOINT[1])  # muñeca
        dot(el, jcol, 0.55)
        # Pinza de dos dedos.
        g = 0.2 + 0.55 * max(0.0, min(1.0, pose.get("grip", 0.3)))
        root = wrist + dn * 0.35
        for s in (1, -1):
            tip = root + _rotp(dn, s * g) * 1.0
            line(root, tip, OUTLINE, max(1, int(0.55 * z)) + 2)
            line(root, tip, JOINT[2] if front else JOINT[1], max(1, int(0.55 * z)))
        if detail and front:
            line(sh + (el - sh) * 0.2, sh + (el - sh) * 0.8, body_hi)

    def leg(i, col, jcol, front):
        hp, kn, ft = sk.hips[i], sk.knees[i], sk.feet[i]
        ankle = Vector2(ft.x, ft.y + 0.6)
        seg(hp, kn, 0.78, 0.6, col)                                      # muslo
        seg(kn, ankle, 0.58, 0.8, col)                                   # espinilla (más gruesa abajo)
        if detail:
            # Pistón hidráulico por detrás de la pierna.
            back = Vector2(-0.55, 0.0)
            line(hp + back, kn + (ankle - kn) * 0.55 + back * 0.8, JOINT[2] if front else JOINT[1])
            line(kn + (ankle - kn) * 0.25, kn + (ankle - kn) * 0.7, body_hi if front else col)
        # Rodillera.
        kd = (ankle - kn)
        kf = Vector2(kd.y, -kd.x).normalize() if kd.length_squared() > 1e-9 else Vector2(1, 0)
        if kf.x < 0:
            kf = -kf
        dot(kn + kf * 0.25, jcol, 0.55)
        # Pie con suela que rueda alrededor del tobillo.
        roll = pose.get("f0r" if i == 0 else "f1r", 0.0)
        shape = [Vector2(-0.85, -0.6), Vector2(1.45, -0.6), Vector2(1.25, 0.0), Vector2(0.2, 0.45),
                 Vector2(-0.75, 0.15)]
        pts = [ankle + _rotp(p, roll) for p in shape]
        poly(pts, col, 1.0)
        sole = [ankle + _rotp(p, roll) for p in (Vector2(-0.85, -0.6), Vector2(1.45, -0.6), Vector2(1.38, -0.32),
                                                 Vector2(-0.8, -0.32))]
        pygame.draw.polygon(c, PANEL[0], [tx(p) for p in sole])
        if detail:
            q = ipt(ankle + _rotp(Vector2(1.2, -0.2), roll))
            c.set_at(q, ACCENT[1])
        dot(ankle, JOINT[0] if not front else JOINT[1], 0.42)

    back_col = METAL[max(0, shade - 2)]
    arm(1, back_col, JOINT[0], False)
    leg(1, back_col, JOINT[0], False)

    # --- Mochila con el carrete ----------------------------------------------
    axis = Vector2(math.sin(sk.lean), math.cos(sk.lean))
    fw = Vector2(axis.y, -axis.x)
    pel, nk = sk.pelvis, sk.neck
    pack = [pel - fw * 1.4 + axis * 0.2, pel - fw * 3.7 + axis * 0.5, pel - fw * 3.95 + axis * 4.0,
            pel - fw * 3.2 + axis * 4.6, pel - fw * 1.5 + axis * 4.5]
    poly(pack, body_dark)
    line(pack[2], pack[3], METAL[shade])
    port = sk.port
    rr = 1.2
    dot(port, PANEL[0], rr)
    ring = CHARGE if rig.charge_glow > 0.05 and int(t * 3) % 2 == 0 else JOINT[2]
    rc = ipt(port)
    rad = max(2, int(rr * z))
    pygame.draw.circle(c, tuple(int(JOINT[2][k] + (ring[k] - JOINT[2][k]) * rig.charge_glow) for k in range(3)),
                       rc, rad, max(1, int(0.35 * z)))
    for k in range(2):                                                   # radios del carrete
        a = rig.reel_angle + k * math.pi / 2
        d = Vector2(math.cos(a), math.sin(a)) * rr * 0.8
        line(port - d, port + d, JOINT[1])
    dot(port, PLUG[1], 0.35)                                             # buje: de aquí sale el cable
    if rig.charge_glow > 0.05:
        glow(port, CHARGE, 2.0 * rig.charge_glow)

    # --- Cadera y columna ----------------------------------------------------
    hip_plate = [pel + fw * 1.5 + axis * 0.6, pel - fw * 1.6 + axis * 0.6, pel - fw * 1.3 - axis * 0.7,
                 pel + fw * 1.2 - axis * 0.7]
    poly(hip_plate, PANEL[1])
    spine0, spine1 = pel + axis * 0.6, pel + axis * 1.5
    seg(spine0, spine1, 0.9, 0.9, JOINT[1])
    if detail:
        for k in (0.3, 0.65):
            m = spine0 + (spine1 - spine0) * k
            line(m - fw * 0.9, m + fw * 0.9, JOINT[0])

    # --- Pecho -----------------------------------------------------------------
    top = NECK_OFFSET = (nk - pel).dot(axis) - 0.3
    chest = [pel + fw * 1.5 + axis * 1.4, pel + fw * 2.5 + axis * 3.2, pel + fw * 2.1 + axis * top,
             pel - fw * 2.0 + axis * top, pel - fw * 1.6 + axis * 1.4]
    poly(chest, body_col)
    # Mitad inferior en sombra y canto superior iluminado.
    pygame.draw.polygon(c, body_dark, [tx(chest[0]), tx(pel + fw * 2.2 + axis * 2.3), tx(pel - fw * 1.8 + axis * 2.3),
                                       tx(chest[4])])
    line(chest[2], chest[3], body_hi, max(1, int(0.5 * z)))
    line(chest[1], chest[2], body_hi)
    # Franja de acento.
    stripe = pel + axis * 2.6
    line(stripe + fw * 2.3, stripe - fw * 1.9, ACCENT[1], max(1, int(0.8 * z)))
    # Panel frontal con indicador de batería (3 segmentos).
    frac = player.battery.fraction
    lit = 0 if frac <= 0.02 else (1 if frac <= 0.34 else (2 if frac <= 0.67 else 3))
    bcol = _battery_color(frac)
    pulse = player.battery.charging and int(t * 4) % 2 == 0
    for k in range(3):
        p0 = pel + fw * 1.55 + axis * (3.0 + k * 0.55)
        on = k < lit or (pulse and k == lit)
        col = (200, 255, 220) if (pulse and k == lit) else (bcol if on else PANEL[0])
        line(p0, p0 + fw * 0.55, col, max(1, int(0.45 * z)))
    if detail:
        for k in (0.0, 0.5, 1.0):                                       # rejilla lateral
            v = pel - fw * (0.6 + k * 0.5) + axis * 3.7
            line(v, v - axis * 0.9, PANEL[1])
        for p in (chest[1] - fw * 0.5, chest[3] + fw * 0.5 - axis * 0.4):   # remaches
            q = ipt(p)
            c.set_at(q, METAL[min(4, shade + 1)])

    # --- Cuello y cabeza ----------------------------------------------------------
    tilt = sk.lean + pose["head"]
    hu = Vector2(math.sin(tilt), math.cos(tilt))
    hf = Vector2(hu.y, -hu.x)
    hc = sk.head
    neck_base = pel + axis * top
    for off in (-0.45, 0.45):
        line(neck_base + fw * off, hc - hu * 2.0 + hf * off, JOINT[1], max(1, int(0.45 * z)) + 1)
    hw, hh = 3.0, 2.2
    head = [hc + hf * hw + hu * hh, hc - hf * (hw - 0.4) + hu * hh,
            hc - hf * hw - hu * (hh - 0.3), hc + hf * (hw + 0.3) - hu * (hh - 0.5)]
    poly(head, body_col)
    # Barbilla más oscura y canto superior iluminado.
    pygame.draw.polygon(c, body_dark, [tx(hc - hf * hw - hu * (hh - 0.3)), tx(hc + hf * (hw + 0.3) - hu * (hh - 0.5)),
                                       tx(hc + hf * (hw + 0.15) - hu * 0.9), tx(hc - hf * (hw - 0.1) - hu * 0.9)])
    line(head[0], head[1], body_hi, max(1, int(0.6 * z)))
    # Oreja con perno.
    ear = hc - hf * 1.1 + hu * 0.1
    dot(ear, JOINT[1], 0.8)
    if detail:
        q = ipt(ear)
        c.set_at(q, METAL[4])
    # Visor hundido con el ojo que mira.
    visor = [hc + hf * 0.15 + hu * 1.0, hc + hf * (hw + 0.05) + hu * 1.0, hc + hf * (hw + 0.2) - hu * 0.35,
             hc + hf * 0.15 - hu * 0.35]
    pygame.draw.polygon(c, PANEL[0], [tx(p) for p in visor])
    look = max(-1.0, min(1.0, pose.get("look", 0.0)))
    blink = (t % 4.3) < 0.12
    ec = hc + hf * (1.65 + 0.55 * look) + hu * 0.32
    e0, e1 = ec - hf * 0.95, ec + hf * 0.95
    if blink:
        line(e0, e1, EYE[0], max(1, int(0.35 * z)))
    else:
        line(e0, e1, EYE[1], max(1, int(0.75 * z)))
        q = ipt(e1 - hf * 0.35)
        c.set_at(q, EYE[2])
        glow(ec, EYE[1], 1.3)
    # Sensor secundario ámbar bajo el visor.
    sens = hc + hf * 2.45 - hu * 0.85
    q = ipt(sens)
    pygame.draw.circle(c, AMBER if int(t * 1.3) % 3 else ACCENT[0], q, max(1, int(0.32 * z)))
    # Antena con base y luz.
    a0, a1 = sk.antenna
    poly([a0 - hf * 0.5 - hu * 0.4, a0 + hf * 0.5 - hu * 0.4, a0 + hf * 0.3 + hu * 0.2, a0 - hf * 0.3 + hu * 0.2],
         JOINT[1], 0.5)
    line(a0, a1, OUTLINE, max(1, int(0.6 * z)) + 1)
    line(a0, a1, METAL[2], max(1, int(0.6 * z)))
    gl = 0.5 + 0.5 * math.sin(t * 4.0)
    tipc = tuple(int(ACCENT[0][k] + (ACCENT[2][k] - ACCENT[0][k]) * gl) for k in range(3))
    q = ipt(a1)
    pygame.draw.circle(c, tipc, q, max(1, int(0.8 * z)))
    glow(a1, ACCENT[1], 1.3 * (0.6 + 0.4 * gl))

    # --- Extremidades delanteras -----------------------------------------------------
    leg(0, body_col, JOINT[2], True)
    arm(0, body_col, JOINT[2], True)
    # Hombrera delantera.
    so = sk.shoulders[0]
    poly([so + fw * 0.95 + axis * 0.35, so + fw * 0.3 + axis * 0.95, so - fw * 0.5 + axis * 0.9,
          so - fw * 1.0 + axis * 0.2, so - fw * 0.6 - axis * 0.45, so + fw * 0.7 - axis * 0.35],
         ACCENT[1] if shade >= 2 else ACCENT[0], 0.8)
    if detail:
        line(so - fw * 0.7 + axis * 0.35, so + fw * 0.7 + axis * 0.35, ACCENT[2])

    # Llamas de los propulsores (en los pies).
    if player.jetting:
        for i in (0, 1):
            ft = sk.feet[i]
            flick = 0.7 + 0.3 * math.sin(t * 40 + i * 2)
            p0 = Vector2(ft.x + 0.2, ft.y - 0.1)
            p1 = Vector2(ft.x + 0.2, ft.y - 2.8 * flick)
            pygame.draw.line(c, JET[2], tx(p0), tx(p1), max(1, int(1.3 * z)))
            pygame.draw.line(c, JET[1], tx(p0), tx(Vector2(p1.x, p1.y * 0.6 + p0.y * 0.4)), max(1, int(0.9 * z)))
            q = ipt(p0)
            c.set_at(q, JET[0])
            glow(p0, JET[1], 2.5)


def _draw_simple(c, sk, tx, col, lw) -> None:
    """Silueta sencilla para zooms muy lejanos."""
    for a, b in ((sk.pelvis, sk.neck), (sk.hips[0], sk.feet[0]), (sk.hips[1], sk.feet[1])):
        pygame.draw.line(c, col, tx(a), tx(b), lw)
    q = tx(sk.head)
    pygame.draw.circle(c, col, (int(q[0]), int(q[1])), max(1, lw))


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
