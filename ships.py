"""Naves: el transporte principal entre planetas (sustituyen a las lanzaderas).

Una nave es un objeto físico del mundo con estados:

  landed   posada sobre su tren de aterrizaje (coordenadas del planeta: gira y
           orbita con él). Se puede subir y bajar; repone combustible con luz
           solar y, en la plataforma de una estación, rápidamente.
  takeoff  despegue animado: recoge el tren, se eleva siguiendo la normal y
           gira la proa hacia el espacio con empuje creciente.
  cruise   piloto automático en el espacio: sigue una ruta de puntos de paso
           que esquiva la zona de calor del Sol y los cuerpos que se cruzan
           (es la evolución de la corrección de rumbo de las antiguas
           lanzaderas). Acelera hasta su velocidad de crucero y frena al
           llegar. Consume combustible según la distancia recorrida.
  dive     descenso atmosférico en un gigante gaseoso (sin superficie): el
           piloto controla profundidad y desplazamiento lateral (dive_input),
           el viento de cada capa arrastra la nave y la presión por debajo de
           su profundidad nominal daña la cabina (lo aplica el juego).
  landing  aterrizaje animado: desciende hacia el punto elegido (la
           plataforma de la estación si la hay, o terreno seco y llano),
           endereza el casco y despliega el tren.

El destino puede moverse (lunas): la aproximación final y el aterrizaje se
calculan en coordenadas del cuerpo de destino.
"""
from __future__ import annotations

import math

from pygame.math import Vector2

import lighting
import settings as S
from physics import perp, wrap_angle

TAKEOFF_TIME = 2.4
LANDING_TIME = 3.0
APPROACH_ALT = 170.0


class Ship:
    def __init__(self, design, planet, angle: float, world=None):
        self.design = design
        self.fuel = float(design.fuel)
        self.state = "landed"
        self.planet = planet            # cuerpo sobre el que está o hacia el que va
        self.angle = angle              # ángulo local de aterrizaje
        self.alt = self.ride_height     # altura del centro sobre el terreno (despegue/aterrizaje)
        self.pos = Vector2()
        self.vel = Vector2()
        self.heading = 0.0              # ángulo de la proa (mundo)
        self.facing = 1                 # proa hacia +tangente o -tangente cuando está posada
        self.gear = 1.0
        self.thrust = 0.0
        self.timer = 0.0
        self.target = None              # cuerpo de destino
        self.target_station = None
        self.waypoints: list = []
        self.travelled = 0.0
        self.trip_cost = 0.0
        self.autopilot_free = False     # llamada de emergencia: no consume combustible
        self.site_angle = None
        self.depth = 0.0                # profundidad bajo la cima de nubes (estado dive)
        self.dive_input = (0.0, 0.0)    # (lateral, vertical): vertical > 0 desciende
        self.docked = None              # estación flotante en la que está atracada
        self.home = (planet, angle)     # último lugar donde se posó (para rescates)
        self._takeoff_alt0 = None
        self.events: list = []
        self.avoid_belt = True          # el piloto automático esquiva las rocas del cinturón
        self.world = world
        self._place_landed()

    # ------------------------------------------------------------------
    @property
    def ride_height(self) -> float:
        from ship_render import SHAPES
        shp = SHAPES.get(self.design.shape, SHAPES["dart"])
        return (0.2 - shp["belly"] + 0.03) * self.design.length

    @property
    def landed(self) -> bool:
        return self.state == "landed"

    @property
    def flying(self) -> bool:
        return self.state in ("takeoff", "cruise", "landing")

    @property
    def diving(self) -> bool:
        return self.state == "dive"

    @property
    def forward(self) -> Vector2:
        return Vector2(math.cos(self.heading), math.sin(self.heading))

    @property
    def up(self) -> Vector2:
        """Dorso de la nave: lejos del cuerpo más cercano."""
        f = self.forward
        n = Vector2(-f.y, f.x)
        if self.planet is not None and n.dot(self.pos - self.planet.center) < 0:
            n = -n
        return n

    def range_left(self) -> float:
        return self.fuel / self.design.fuel_per_1000 * 1000.0

    def trip_fuel(self, world, dest) -> float:
        dist = (dest.center - self.pos).length() - dest.max_radius
        detour = 1.0 + 0.12 * len(plan_route(world, self.pos, dest, self.planet)[:-1])
        return max(0.0, dist) * detour / 1000.0 * self.design.fuel_per_1000

    def door_pos(self) -> Vector2:
        return self.pos - self.up * (self.ride_height * 0.6)

    # ------------------------------------------------------------------
    def _place_landed(self) -> None:
        p = self.planet
        self.pos = p.surface_point(self.angle, self.alt)
        n = p.radial(self.angle)
        t = perp(n) * self.facing
        self.heading = math.atan2(t.y, t.x)
        self.vel = p.surface_velocity(self.pos)

    def start_trip(self, world, dest, station=None, free: bool = False, site_angle=None) -> str:
        """Despega hacia 'dest'. Devuelve "ok", "fuel", "same" o "busy".

        'site_angle' fuerza el punto de aterrizaje (llamada de la nave hacia el jugador)."""
        if not (self.landed or self.diving):
            return "busy"
        if dest is self.planet:
            return "same"
        cost = self.trip_fuel(world, dest)
        if not free and cost > self.fuel + 1e-6:
            return "fuel"
        self.target = dest
        self.target_station = station
        self.site_angle = site_angle
        self.trip_cost = cost
        self.autopilot_free = free
        self.travelled = 0.0
        # Desde un descenso se despega desde la profundidad actual.
        self._takeoff_alt0 = -self.depth if self.diving else None
        self.docked = None
        self.state = "takeoff"
        self.timer = 0.0
        self.events.append(("takeoff", self.planet))
        return "ok"

    # ------------------------------------------------------------------
    def update(self, dt: float, world) -> None:
        if self.state == "landed":
            self._update_landed(dt, world)
        elif self.state == "takeoff":
            self._update_takeoff(dt, world)
        elif self.state == "cruise":
            self._update_cruise(dt, world)
        elif self.state == "landing":
            self._update_landing(dt, world)
        elif self.state == "dive":
            self._update_dive(dt, world)

    def _update_landed(self, dt: float, world) -> None:
        self.gear = min(1.0, self.gear + dt * 2)
        self.thrust = max(0.0, self.thrust - dt * 3)
        self.alt = self.ride_height
        self._place_landed()
        at_pad = any(st.planet is self.planet and abs(wrap_angle(st.pad_angle - self.angle)) * self.planet.radius < 30
                     for st in world.stations)
        irr = lighting.irradiance(self.pos.x, self.pos.y)
        rate = S.SHIP_PAD_REFUEL if at_pad else S.SHIP_SOLAR_REFUEL * max(0.3, min(1.5, irr))
        self.fuel = min(self.design.fuel, self.fuel + rate * dt)

    def _update_takeoff(self, dt: float, world) -> None:
        p = self.planet
        self.timer += dt
        k = min(1.0, self.timer / TAKEOFF_TIME)
        self.gear = max(0.0, 1.0 - k * 2.5)
        self.thrust = 0.4 + 0.6 * k
        ease = k * k
        a0 = self.ride_height if self._takeoff_alt0 is None else self._takeoff_alt0
        self.alt = a0 + (APPROACH_ALT - a0) * ease
        n = p.radial(self.angle)
        t = perp(n) * self.facing
        tang_a = math.atan2(t.y, t.x)
        norm_a = math.atan2(n.y, n.x)
        # La proa gira de la horizontal hacia arriba (y algo hacia el destino).
        to = self.target.center - self.pos
        aim = math.atan2(to.y, to.x)
        out = norm_a + max(-0.6, min(0.6, wrap_angle(aim - norm_a)))
        self.heading = tang_a + wrap_angle(out - tang_a) * min(1.0, k * 1.4)
        old = Vector2(self.pos)
        self.pos = p.surface_point(self.angle, self.alt)
        self.vel = (self.pos - old) / dt if dt > 0 else Vector2()
        if k >= 1.0:
            self.state = "cruise"
            self.waypoints = plan_route(world, self.pos, self.target, self.planet)
            self.vel = self.forward * 260.0 + p.surface_velocity(self.pos)
            self.planet = None
            self.events.append(("cruise", self.target))

    def approach_point(self) -> Vector2:
        return self.target.surface_point(self.angle, APPROACH_ALT)

    def _choose_landing_site(self, world) -> None:
        dst = self.target
        if dst.kind == "gas":
            # Sin superficie: se entra en el descenso junto a la estación flotante, si la hay.
            sky = self.target_station or next((s for s in getattr(world, "sky_stations", ())
                                               if s.planet is dst), None)
            self.angle = sky.angle if sky is not None else dst.local_angle_of(self.pos)
            self.target_station = sky
            return
        st = self.target_station or world.station_on(dst)
        if self.site_angle is not None:
            self.angle = world.dry_angle_near(dst, self.site_angle)
            self.target_station = None
        elif st is not None:
            self.angle = st.pad_angle
            self.target_station = st
        else:
            ang = dst.local_angle_of(self.pos)
            self.angle = world.dry_angle_near(dst, ang)

    def _update_cruise(self, dt: float, world) -> None:
        dst = self.target
        # Elegir sitio en cuanto el destino está cerca (el ángulo de aproximación depende de por dónde llegamos).
        dist_dst = (dst.center - self.pos).length()
        if dist_dst < dst.max_radius + 1400 and getattr(self, "_site_for", None) is not dst:
            self._choose_landing_site(world)
            self._site_for = dst
            self.waypoints = [None]
        if self.waypoints and self.waypoints[0] is not None:
            goal = self.waypoints[0]
            final = False
        else:
            goal = self.approach_point() if getattr(self, "_site_for", None) is dst else dst.center
            final = getattr(self, "_site_for", None) is dst
        to = goal - self.pos
        dist = to.length()
        if not final and dist < 400 and self.waypoints:
            self.waypoints.pop(0)
            if not self.waypoints:
                self.waypoints = []
            return
        top = self.design.speed
        frame_v = dst.velocity if final else Vector2()
        want = min(top, math.sqrt(2 * S.SHIP_ACCEL * max(0.0, dist - 20)) + 60) if final else top
        desired = to.normalize() * want if dist > 1e-6 else Vector2()
        belt = getattr(world, "belt", None) if world is not None else None
        if belt is not None and self.avoid_belt and (not final or dist > 150) and desired.length_squared() > 1:
            # Esquivar las rocas del cinturón: desvío lateral proporcional a la urgencia.
            look = max(350.0, self.vel.length() * 1.6)
            ax, ay = belt.avoidance(self.pos.x, self.pos.y, self.vel.x, self.vel.y,
                                    self.hit_radius, world.time, look)
            if ax or ay:
                desired = (desired.normalize() + Vector2(ax, ay) * 1.8).normalize() * want
        dv = desired + frame_v - self.vel
        step = S.SHIP_ACCEL * dt
        if dv.length() > step:
            dv.scale_to_length(step)
        self.vel += dv
        move = self.vel * dt
        self.pos += move
        rel = self.vel - frame_v
        if rel.length_squared() > 25:
            self.heading = math.atan2(rel.y, rel.x)
        self.thrust = min(1.0, 0.35 + dv.length() / max(step, 1e-6) * 0.65)
        d = move.length()
        self.travelled += d
        if not self.autopilot_free:
            self.fuel = max(0.0, self.fuel - d / 1000.0 * self.design.fuel_per_1000)
        self.gear = 0.0
        if belt is not None:
            self._belt_contact(belt, world.time)
        if final and dist < 40 and dst.kind == "gas":
            self.state = "dive"
            self.planet = dst
            self.depth = -APPROACH_ALT
            self.target = None
            self._site_for = None
            self.autopilot_free = False
            self.vel = Vector2()
            self.events.append(("dive", dst))
            return
        if final and dist < 40:
            self.state = "landing"
            self.planet = dst
            self.timer = 0.0
            self.alt = max(self.ride_height, dst.surface_distance(self.pos))
            self._land_start_alt = self.alt
            self._land_start_heading = self.heading
            self.events.append(("approach", dst))

    @property
    def hit_radius(self) -> float:
        return self.design.length * 0.45

    def _belt_contact(self, belt, t: float) -> None:
        """Choque con una roca del cinturón: la roca se rompe y la nave rebota y pierde velocidad."""
        i = belt.hit_test(self.pos.x, self.pos.y, self.hit_radius, t)
        if i < 0:
            return
        pos, rad, rv, _ = belt.hazard_state(t)
        rock = Vector2(float(pos[i, 0]), float(pos[i, 1]))
        rvel = Vector2(float(rv[i, 0]), float(rv[i, 1]))
        n = self.pos - rock
        n = n.normalize() if n.length_squared() > 1e-9 else Vector2(1, 0)
        rel = self.vel - rvel
        speed = rel.length()
        vn = rel.dot(n)
        if vn < 0:
            rel -= n * vn * 1.4                 # rebote amortiguado
        self.vel = rvel + rel * 0.45
        self.pos = rock + n * (float(rad[i]) + self.hit_radius + 1.0)
        belt.shatter(i)
        self.events.append(("belt_hit", (rock, speed, float(rad[i]))))

    def _update_landing(self, dt: float, world) -> None:
        p = self.planet
        self.timer += dt
        k = min(1.0, self.timer / LANDING_TIME)
        ease = 1 - (1 - k) ** 2
        self.alt = self._land_start_alt + (self.ride_height - self._land_start_alt) * ease
        n = p.radial(self.angle)
        # Proa hacia el lado por el que se llega, terminando en horizontal.
        t = perp(n)
        self.facing = 1 if Vector2(math.cos(self._land_start_heading), math.sin(self._land_start_heading)).dot(t) >= 0 else -1
        ta = math.atan2(t.y * self.facing, t.x * self.facing)
        self.heading = self._land_start_heading + wrap_angle(ta - self._land_start_heading) * min(1.0, k * 1.6)
        self.gear = max(0.0, min(1.0, (k - 0.45) * 2.2))
        self.thrust = 0.75 * (1 - k) + 0.15
        old = Vector2(self.pos)
        self.pos = p.surface_point(self.angle, self.alt)
        self.vel = (self.pos - old) / dt if dt > 0 else Vector2()
        if k >= 1.0:
            self.state = "landed"
            self.alt = self.ride_height
            self.thrust = 0.0
            self.target = None
            self._site_for = None
            self.autopilot_free = False
            self._place_landed()
            self.home = (p, self.angle)
            self.events.append(("landed", p))

    def _update_dive(self, dt: float, world) -> None:
        p = self.planet
        gi = world.interiors.get(p.name) if hasattr(world, "interiors") else None
        lat, vert = self.dive_input
        if self.docked is not None:
            lat = vert = 0.0
            self.fuel = min(self.design.fuel, self.fuel + S.SHIP_PAD_REFUEL * dt)
        r = max(p.radius - self.depth, 40.0)
        wind = gi.wind_at(self.angle, self.depth) if gi is not None and self.docked is None else 0.0
        turb = gi.turbulence_at(self.angle, self.depth) if gi is not None and self.docked is None else 0.0
        shake = math.sin(world.time * 9.1 + self.angle * 30) * turb * 18.0
        v_lat = lat * S.SHIP_DIVE_SPEED + wind
        self.angle = (self.angle + v_lat / r * dt) % math.tau
        self.depth = max(-APPROACH_ALT - 60.0, min(S.GAS_CRUSH_DEPTH + 40.0,
                                                   self.depth + (vert * S.SHIP_DIVE_VSPEED + shake) * dt))
        if lat:
            self.facing = 1 if lat > 0 else -1
        old = Vector2(self.pos)
        self.pos = p.center + p.radial(self.angle) * (p.radius - self.depth)
        self.vel = (self.pos - old) / dt if dt > 0 else Vector2()
        n = p.radial(self.angle)
        t = perp(n) * self.facing
        tilt = max(-0.5, min(0.5, -vert * 0.35 + math.sin(world.time * 7.3) * turb * 0.08))
        self.heading = math.atan2(t.y, t.x) + tilt * self.facing
        self.gear = 0.0
        self.thrust = 0.3 + 0.5 * min(1.0, abs(lat) + abs(vert))

    def pop_events(self) -> list:
        ev, self.events = self.events, []
        return ev


# ---------------------------------------------------------------------------
# Ruta del piloto automático
# ---------------------------------------------------------------------------
def plan_route(world, start: Vector2, dest, src=None) -> list:
    """Puntos de paso de start a dest esquivando estrellas y cuerpos interpuestos."""
    pts = []
    a = Vector2(start)
    b = Vector2(dest.center)
    for _ in range(4):
        hit = None
        best_t = 2.0
        for body in world.planets:
            if body is dest or body is src or body.spec.parent is not None:
                continue
            clear = body.heat_radius * 1.25 if body.kind == "star" else body.max_radius + 260
            ab = b - a
            L2 = ab.length_squared()
            if L2 < 1e-6:
                continue
            t = max(0.0, min(1.0, (body.center - a).dot(ab) / L2))
            if t <= 0.0 or t >= 1.0:
                continue
            closest = a + ab * t
            if (closest - body.center).length() < clear and t < best_t:
                hit, best_t = (body, closest, clear), t
        if hit is None:
            break
        body, closest, clear = hit
        side = closest - body.center
        if side.length_squared() < 1e-6:
            ab = b - a
            side = Vector2(-ab.y, ab.x)
        wp = body.center + side.normalize() * (clear * 1.35)
        pts.append(wp)
        a = wp
    pts.append(None)        # marcador: después viene el destino
    return pts
