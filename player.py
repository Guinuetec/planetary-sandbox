"""Jugador: física de caminar sobre superficies curvas, saltar y aterrizar.

Dos estados:
  * En suelo: posición en coordenadas polares del planeta (ángulo local) y
    una velocidad escalar a lo largo de la superficie. Así se puede dar la
    vuelta completa al planeta sin errores de colisión, y la rotación del
    planeta arrastra al jugador de forma natural.
  * En el aire: integración vectorial libre bajo el campo gravitatorio
    combinado, con sub-pasos para detectar el aterrizaje sobre cualquier
    planeta.
La orientación (vector "arriba") se suaviza siempre hacia la normal de la
superficie o hacia el opuesto de la gravedad, sin saltos bruscos.
"""
from __future__ import annotations

import math

from pygame.math import Vector2

import settings as S
from input_state import InputState
from physics import (GravitySample, approach, approach_angle, perp, unit,
                     vec_angle, wrap_angle)


class Scarf:
    """Bufanda simulada con Verlet: puramente estética, pero física."""

    SEGMENTS = 6
    LENGTH = 2.4

    def __init__(self, anchor: Vector2):
        self.points = [Vector2(anchor) for _ in range(self.SEGMENTS)]
        self.prev = [Vector2(anchor) for _ in range(self.SEGMENTS)]

    def reset(self, anchor: Vector2) -> None:
        for p, q in zip(self.points, self.prev):
            p.update(anchor)
            q.update(anchor)

    def update(self, dt: float, anchor: Vector2, gravity: Vector2, side: Vector2, t: float) -> None:
        self.points[0].update(anchor)
        self.prev[0].update(anchor)
        acc = gravity * 0.22
        for i in range(1, self.SEGMENTS):
            p = self.points[i]
            q = self.prev[i]
            flutter = side * math.sin(t * 9.0 + i * 0.9) * 14.0 * (i / self.SEGMENTS)
            new = p + (p - q) * 0.93 + (acc + flutter) * dt * dt
            q.update(p)
            p.update(new)
        for _ in range(3):
            for i in range(1, self.SEGMENTS):
                a = self.points[i - 1]
                b = self.points[i]
                d = b - a
                ln = d.length()
                if ln > 1e-6:
                    b.update(a + d * (self.LENGTH / ln))


class Player:
    def __init__(self):
        self.pos = Vector2()
        self.vel = Vector2()
        self.up_angle = -math.pi / 2
        self.planet = None            # planeta sobre el que está (None = en el aire)
        self.local_angle = 0.0
        self.ground_speed = 0.0
        self.facing = 1
        self.jump_buffer = 0.0
        self.land_lock = 0.0
        self.jumping = False
        self.air_time = 0.0
        self.last_planet = None
        self.gravity = GravitySample(Vector2(), None)
        self.events: list[tuple] = []
        # animación
        self.walk_phase = 0.0
        self.squash = 1.0
        self.time = 0.0
        self.scarf = Scarf(self.pos)
        # estado anterior para interpolar el render
        self.prev_pos = Vector2()
        self.prev_up_angle = self.up_angle

    # ------------------------------------------------------------------
    @property
    def grounded(self) -> bool:
        return self.planet is not None

    @property
    def up(self) -> Vector2:
        return unit(self.up_angle)

    @property
    def right(self) -> Vector2:
        return perp(self.up)

    @property
    def body_center(self) -> Vector2:
        return self.pos + self.up * (S.PLAYER_HEIGHT * 0.5)

    def speed(self) -> float:
        """Velocidad respecto a la superficie (o absoluta en el aire)."""
        if self.planet is not None:
            return abs(self.ground_speed)
        return self.vel.length()

    def spawn_on(self, planet, local_angle: float) -> None:
        self.planet = planet
        self.local_angle = local_angle
        self.ground_speed = 0.0
        self.pos = planet.surface_point(local_angle)
        n = planet.surface_normal(local_angle)
        self.up_angle = vec_angle(n)
        self.vel = planet.spin_velocity(self.pos)
        self.jumping = False
        self.air_time = 0.0
        self.last_planet = planet
        self.prev_pos = Vector2(self.pos)
        self.prev_up_angle = self.up_angle
        self.scarf.reset(self.pos + n * 9)
        self.events.append(("spawn", planet))

    def queue_jump(self) -> None:
        self.jump_buffer = S.JUMP_BUFFER

    def pop_events(self) -> list[tuple]:
        ev, self.events = self.events, []
        return ev

    # ------------------------------------------------------------------
    def update(self, dt: float, inp: InputState, world) -> None:
        self.prev_pos = Vector2(self.pos)
        self.prev_up_angle = self.up_angle
        self.time += dt
        if inp.jump_pressed:
            self.queue_jump()
        self.jump_buffer = max(0.0, self.jump_buffer - dt)
        self.land_lock = max(0.0, self.land_lock - dt)

        self.gravity = world.field.sample(self.pos)
        if self.planet is not None:
            self._update_ground(dt, inp)
        else:
            self._update_air(dt, inp, world)

        self.squash += (1.0 - self.squash) * min(1.0, dt * 10.0)
        side = self.right * (-self.facing)
        anchor = self.pos + self.up * 9.5 - self.right * (self.facing * 1.5)
        gvec = self.gravity.vector if self.gravity.magnitude > 1 else -self.up * 300
        self.scarf.update(dt, anchor, gvec, side, self.time)

    # ------------------------------------------------------------------
    def _update_ground(self, dt: float, inp: InputState) -> None:
        p = self.planet
        move = inp.move
        gs = self.ground_speed
        if move != 0:
            target = move * S.WALK_SPEED
            same_dir = gs == 0 or (gs > 0) == (move > 0)
            if same_dir and abs(gs) > S.WALK_SPEED:
                rate = S.WALK_DECEL * 0.35   # conserva el impulso de un aterrizaje rápido
            else:
                rate = S.WALK_ACCEL if same_dir else S.TURN_DECEL
            gs = approach(gs, target, rate * dt)
            self.facing = move
        else:
            gs = approach(gs, 0.0, S.WALK_DECEL * dt)
        self.ground_speed = gs

        # Avance angular: la velocidad lineal se reparte según la longitud de arco real.
        self.local_angle = (self.local_angle + gs * dt / p.arc_factor(self.local_angle)) % math.tau
        self.pos = p.surface_point(self.local_angle)
        n = p.surface_normal(self.local_angle)
        t = perp(n)
        self.vel = t * gs + p.spin_velocity(self.pos)
        self.up_angle = approach_angle(self.up_angle, vec_angle(n), S.UP_SMOOTH_GROUND, dt)
        self.walk_phase += abs(gs) * dt * 0.11
        if gs == 0:
            self.walk_phase = 0.0

        if self.jump_buffer > 0.0:
            self._jump(n)

    def _jump(self, n: Vector2) -> None:
        p = self.planet
        radial = p.radial(self.local_angle)
        jdir = (n + radial).normalize()
        self.vel = perp(n) * self.ground_speed + p.spin_velocity(self.pos) + jdir * S.JUMP_SPEED
        self.pos += jdir * 0.5
        self.planet = None
        self.jumping = True
        self.jump_buffer = 0.0
        self.land_lock = S.LAND_LOCK
        self.air_time = 0.0
        self.squash = 1.3
        self.events.append(("jump", p))

    def launch(self, velocity: Vector2) -> None:
        """Impulso externo (géiseres)."""
        if self.planet is not None:
            n = self.planet.surface_normal(self.local_angle)
            self.pos += n * 1.0
        self.vel = Vector2(velocity)
        self.planet = None
        self.jumping = False
        self.land_lock = S.LAND_LOCK * 2
        self.air_time = 0.0
        self.squash = 1.4
        self.events.append(("launch", None))

    # ------------------------------------------------------------------
    def _update_air(self, dt: float, inp: InputState, world) -> None:
        self.air_time += dt
        g = self.gravity
        gvec = g.vector
        gmag = gvec.length()
        down = gvec / gmag if gmag > 1e-3 else -self.up

        v_up = -self.vel.dot(down)
        mult = 1.0
        if v_up > 0:
            if self.jumping and not inp.jump_held:
                mult = S.JUMP_CUT_GRAVITY
        else:
            self.jumping = False
            mult = S.FALL_GRAVITY
        self.vel += gvec * (mult * dt)

        # Control aéreo relativo a la orientación del personaje.
        move = inp.move
        if move != 0:
            right = self.right
            vr = self.vel.dot(right)
            if vr * move < S.AIR_MAX_TANGENT:
                self.vel += right * (move * S.AIR_ACCEL * dt)
            self.facing = move

        sp = self.vel.length()
        if sp > S.MAX_SPEED:
            self.vel *= S.MAX_SPEED / sp

        # Orientación: hacia el opuesto de la gravedad; más rápido cerca del suelo.
        target = vec_angle(-down)
        near = g.dominant is not None and g.dominant.surface_distance(self.pos) < 40
        rate = S.UP_SMOOTH_NEAR if near else S.UP_SMOOTH_AIR
        self.up_angle = approach_angle(self.up_angle, target, rate, dt)

        # Movimiento con sub-pasos y colisiones.
        travel = self.vel * dt
        steps = max(1, int(travel.length() / 2.5) + 1)
        step = travel / steps
        for _ in range(steps):
            self.pos += step
            if self._collide(world):
                return

    def _collide(self, world) -> bool:
        """Devuelve True si el jugador ha aterrizado."""
        for p in world.planets:
            rel = self.pos - p.center
            d2 = rel.length_squared()
            if d2 > (p.max_radius + 2) ** 2:
                continue
            la = math.atan2(rel.y, rel.x) - p.spin_angle
            h = p.height_at(la)
            if d2 >= h * h:
                continue
            n = p.surface_normal(la)
            rel_vel = self.vel - p.spin_velocity(self.pos)
            vn = rel_vel.dot(n)
            if self.land_lock <= 0.0 and vn <= 0.0:
                self._land(p, la, rel_vel, n, -vn)
                return True
            # Aún saliendo del suelo tras un salto: solo se corrige la penetración.
            self.pos = p.surface_point(la, 0.05)
            if vn < 0:
                self.vel -= n * vn
        # Cabeza: evita atravesar una montaña lateralmente.
        head = self.pos + self.up * (S.PLAYER_HEIGHT * 0.8)
        for p in world.planets:
            if p.contains(head):
                la = p.local_angle_of(head)
                target = p.surface_point(la, 0.1)
                self.pos += target - head
                radial = p.radial(la)
                vr = (self.vel - p.spin_velocity(head)).dot(radial)
                if vr < 0:
                    self.vel -= radial * vr
        return False

    def _land(self, p, la: float, rel_vel: Vector2, n: Vector2, impact: float) -> None:
        t = perp(n)
        gs = rel_vel.dot(t)
        cap = S.WALK_SPEED * S.LANDING_SPEED_KEEP
        self.ground_speed = max(-cap, min(cap, gs))
        self.planet = p
        self.local_angle = la % math.tau
        self.pos = p.surface_point(la)
        self.vel = t * self.ground_speed + p.spin_velocity(self.pos)
        self.jumping = False
        self.squash = max(0.62, 1.0 - impact / 900.0)
        first_visit = p is not self.last_planet
        self.last_planet = p
        self.events.append(("land", p, impact, first_visit))
        if self.jump_buffer > 0.0:
            self._jump(n)

    # ------------------------------------------------------------------
    def render_state(self, alpha: float) -> tuple[Vector2, float]:
        """Posición y orientación interpoladas entre los dos últimos pasos físicos."""
        pos = self.prev_pos.lerp(self.pos, alpha)
        ang = self.prev_up_angle + wrap_angle(self.up_angle - self.prev_up_angle) * alpha
        return pos, ang
