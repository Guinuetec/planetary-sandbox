"""Vista de mapa (M): del entorno del jugador al sistema solar completo.

Al abrir el mapa la cámara se aleja alrededor del jugador (como antes). Si se sigue
alejando con la rueda, la vista pasa poco a poco al sistema entero: el centro se
desplaza hacia el Sol y la rotación vuelve a 0 (norte arriba). La superposición
marca órbitas, el cinturón, nombres, estaciones, la nave (con su ruta) y el robot.
"""
from __future__ import annotations

import math

import pygame
from pygame.math import Vector2

MAP_ZOOM = 0.075                    # zoom al abrir el mapa (entorno del jugador)
ORBIT_COL = (70, 90, 130)
BELT_COL = (110, 96, 84)
LABEL_COL = (200, 210, 230)
STATION_COL = (255, 214, 110)
SHIP_COL = (120, 230, 255)
PLAYER_COL = (255, 140, 160)
ROUTE_COL = (120, 230, 255)


def sun_of(world):
    return world.stars[0] if world.stars else None


def system_center(world) -> Vector2:
    s = sun_of(world)
    return Vector2(s.center) if s is not None else Vector2()


def fit_zoom(world, W: int, H: int) -> float:
    """Zoom con el que cabe todo el sistema (cuerpos y cinturón) con rotación 0."""
    c = system_center(world)
    mx = my = 1.0
    for p in world.planets:
        d = p.center - c
        mx = max(mx, abs(d.x) + p.max_radius)
        my = max(my, abs(d.y) + p.max_radius)
    if world.belt is not None:
        mx = max(mx, world.belt.outer)
        my = max(my, world.belt.outer)
    return min((W / 2 - 14) / mx, (H / 2 - 22) / my)


def blend(zoom: float, fit: float) -> float:
    """0 con el zoom del mapa cercano, 1 con el sistema entero (interpolación logarítmica)."""
    if zoom >= MAP_ZOOM:
        return 0.0
    if zoom <= fit:
        return 1.0
    k = (math.log(MAP_ZOOM) - math.log(zoom)) / (math.log(MAP_ZOOM) - math.log(fit))
    k = max(0.0, min(1.0, k))
    return k * k * (3 - 2 * k)       # suave en los extremos


def camera_target(pos: Vector2, up_angle: float, vel: Vector2, center: Vector2, f: float):
    """Mezcla el objetivo de la cámara (jugador o nave) con el centro del sistema."""
    if f <= 0.0:
        return pos, up_angle, vel
    north = -math.pi / 2                                   # con este "arriba" la rotación es 0
    da = (north - up_angle + math.pi) % math.tau - math.pi
    return Vector2(pos).lerp(center, f), up_angle + da * f, vel * (1.0 - f)


# ---------------------------------------------------------------------------
def _dotted_circle(c, cam, center: Vector2, radius: float, col, step_px: float = 5.0) -> None:
    W, H = c.get_size()
    sc = cam.world_to_screen(center)
    rr = radius * cam.zoom
    if rr < 3 or sc.x + rr < 0 or sc.x - rr > W or sc.y + rr < 0 or sc.y - rr > H:
        return
    n = max(24, min(900, int(math.tau * rr / step_px)))
    for i in range(n):
        a = math.tau * i / n
        x, y = sc.x + math.cos(a) * rr, sc.y + math.sin(a) * rr
        if 0 <= x < W and 0 <= y < H:
            c.set_at((int(x), int(y)), col)


def _dotted_line(c, a: Vector2, b: Vector2, col, step: float = 4.0) -> None:
    W, H = c.get_size()
    d = b - a
    n = int(d.length() / step)
    for i in range(n + 1):
        p = a + d * (i / max(n, 1))
        if 0 <= p.x < W and 0 <= p.y < H:
            c.set_at((int(p.x), int(p.y)), col)


def _mix(col, k: float):
    return tuple(int(v * k) for v in col)


def draw_overlay(c: pygame.Surface, font, world, cam, t: float, ship, player, boarded: bool, f: float) -> dict:
    """Dibuja la superposición del mapa. Devuelve lo que ha marcado (para pruebas)."""
    W, H = c.get_size()
    drawn = {"orbits": 0, "labels": [], "stations": 0, "ship": False, "player": False, "route": 0}
    center = system_center(world)
    vis = 0.35 + 0.65 * f                                 # la superposición se intensifica al alejarse

    # Órbitas de los cuerpos principales alrededor del Sol y bordes del cinturón.
    for p in world.planets:
        if p.kind == "star" or p.spec.parent:
            continue
        _dotted_circle(c, cam, center, (p.center - center).length(), _mix(ORBIT_COL, vis), 6.0)
        drawn["orbits"] += 1
    if world.belt is not None:
        for r in (world.belt.inner, world.belt.outer):
            _dotted_circle(c, cam, center, r, _mix(BELT_COL, vis), 4.0)

    # Cuerpos: un punto mínimo para que se vean y su nombre si son pequeños en pantalla.
    # Primero los cuerpos principales; un nombre que se solaparía con otro no se escribe.
    taken: list[pygame.Rect] = []
    # Sitio reservado para las etiquetas de la nave y del robot (se dibujan después).
    if ship is not None:
        s = cam.world_to_screen(ship.pos)
        taken.append(pygame.Rect(int(s.x) + 5, int(s.y) - 11, font.measure("NAVE") + 4, 10))
    if player is not None and not boarded:
        s = cam.world_to_screen(player.pos)
        taken.append(pygame.Rect(int(s.x) + 4, int(s.y) + 1, font.measure("TÚ") + 4, 10))
    for p in sorted(world.planets, key=lambda b: bool(b.spec.parent)):
        sc = cam.world_to_screen(p.center)
        rr = p.max_radius * cam.zoom
        if not (-40 < sc.x < W + 40 and -20 < sc.y < H + 20):
            continue
        moon = bool(p.spec.parent)
        if rr < 2.5:
            pygame.draw.circle(c, p.biome.atmosphere, (int(sc.x), int(sc.y)), 1 if moon else 2)
        if rr < 40 and (not moon or f < 0.5):
            w = font.measure(p.name)
            g = max(rr, 2)
            # Debajo, encima, a la derecha o a la izquierda (posición del texto centrado en x).
            cands = [(sc.x, sc.y + g + 3), (sc.x, sc.y - g - 11),
                     (sc.x + g + 4 + w / 2, sc.y - 4), (sc.x - g - 4 - w / 2, sc.y - 4)]
            if moon:
                cands = cands[:2]
            spot = None
            for x, y in cands:
                rect = pygame.Rect(int(x - w / 2) - 2, int(y) - 1, w + 4, 10)
                if rect.collidelist(taken) < 0:
                    spot = (x, y)
                    break
            if spot is None:
                if moon:
                    continue                  # las lunas ceden el sitio
                spot = cands[0]               # los cuerpos principales siempre llevan nombre
            taken.append(pygame.Rect(int(spot[0] - w / 2) - 2, int(spot[1]) - 1, w + 4, 10))
            col = LABEL_COL if not moon else _mix(LABEL_COL, 0.7)
            font.draw(c, p.name, spot, col, align="center")
            drawn["labels"].append(p.name)

    # Estaciones (de superficie y flotantes).
    marks = [st.planet.surface_point(st.angle) for st in world.stations]
    marks += [s.pos(t) for s in getattr(world, "sky_stations", [])]
    for m in marks:
        s = cam.world_to_screen(m)
        if 0 <= s.x < W and 0 <= s.y < H:
            x, y = int(s.x), int(s.y) - 6
            pygame.draw.polygon(c, STATION_COL, [(x, y - 3), (x + 3, y), (x, y + 3), (x - 3, y)])
            drawn["stations"] += 1

    blink = (t * 2.0) % 1.0 < 0.7
    # Ruta de la nave en crucero.
    if ship is not None and ship.flying and ship.target is not None:
        pts = [ship.pos] + [w for w in ship.waypoints if w is not None] + [ship.target.center]
        scr = [cam.world_to_screen(p) for p in pts]
        for a, b in zip(scr, scr[1:]):
            _dotted_line(c, a, b, ROUTE_COL)
            drawn["route"] += 1
    # Nave.
    if ship is not None:
        s = cam.world_to_screen(ship.pos)
        if -10 < s.x < W + 10 and -10 < s.y < H + 10 and ship.design.length * cam.zoom < 14:
            fw = cam.world_vec_to_screen(ship.forward)
            fw = fw.normalize() if fw.length_squared() > 1e-9 else Vector2(1, 0)
            sd = Vector2(-fw.y, fw.x)
            tri = [s + fw * 6, s - fw * 4 + sd * 4, s - fw * 4 - sd * 4]
            pygame.draw.polygon(c, SHIP_COL if blink or boarded else _mix(SHIP_COL, 0.5), tri)
            font.draw(c, "NAVE", (s.x + 7, s.y - 10), SHIP_COL)
            drawn["ship"] = True
    # Robot (si no va a bordo).
    if player is not None and not boarded:
        s = cam.world_to_screen(player.pos)
        if 0 <= s.x < W and 0 <= s.y < H and cam.zoom < 0.3:
            if blink:
                pygame.draw.circle(c, PLAYER_COL, (int(s.x), int(s.y)), 3, 1)
            c.set_at((int(s.x), int(s.y)), PLAYER_COL)
            font.draw(c, "TÚ", (s.x + 6, s.y + 2), PLAYER_COL)
            drawn["player"] = True

    title = "MAPA DEL SISTEMA" if f > 0.5 else "MAPA"
    font.draw(c, f"{title} · RUEDA ACERCAR / ALEJAR · M CERRAR", (W // 2, 8), LABEL_COL, align="center")
    return drawn
