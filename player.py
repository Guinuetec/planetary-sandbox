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

En los planetas grandes además hay agua (nadar: gravedad reducida, arrastre e
impulsos con SALTAR), lava (rebota y quema), hielo (poca fricción) y SHIFT
para correr. Las lunas se mueven por la simulación orbital, así que todas las
velocidades relativas usan planet.surface_velocity (traslación + rotación).
"""
from __future__ import annotations

import math

from pygame.math import Vector2

import lighting
import settings as S
from health import Health
from input_state import InputState
from robot import Battery, ChargeCable, RobotRig
from tether import Tether
from physics import (GravitySample, approach, approach_angle, perp, unit,
                     vec_angle, wrap_angle)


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
        self.rig = RobotRig()
        self.cable = ChargeCable(self.pos)
        self.tether = Tether()            # cable largo tendido por el suelo (Etapa 15)
        self.reel = 0                     # −1 recoger cable, +1 soltar (entrada de este paso)
        self.battery = Battery()
        self.drain_mult = 1.0             # mejora de eficiencia de movimiento
        self.jetting = False          # propulsores encendidos (en el aire, SALTAR otra vez)
        self.jet_ready = False        # el salto se ha soltado desde que se despegó
        self.move_input = 0
        # estado anterior para interpolar el render
        self.prev_pos = Vector2()
        self.prev_up_angle = self.up_angle
        # entorno
        self.in_water = False
        self.swim_cooldown = 0.0
        self.medium = None            # planeta cuyo líquido rodea al jugador
        self.in_gas = None            # gigante gaseoso en cuya atmósfera flota
        self.guide = None             # destino de una lanzadera (corrección de rumbo suave)
        self.guide_src = None
        self.ground_time = 0.0        # tiempo seguido en el suelo (las lanzaderas esperan un instante)
        self.health = Health()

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
        self.vel = planet.surface_velocity(self.pos)
        self.in_water = False
        self.in_gas = None
        self.jumping = False
        self.air_time = 0.0
        self.last_planet = planet
        self.prev_pos = Vector2(self.pos)
        self.prev_up_angle = self.up_angle
        self.jetting = False
        self.tether.stow()
        self.cable.disconnect()
        self.cable.seg_len = self.cable.SEG_LEN
        self.cable.reset(self.world_point(-2.6, 6.6), -n)
        self.events.append(("spawn", planet))

    def world_point(self, bx: float, by: float) -> Vector2:
        """Punto del cuerpo (x hacia delante según facing, y hacia arriba) en coordenadas de mundo."""
        up = self.up
        right = perp(up)
        return self.pos + right * (bx * self.rig.turn_scale) + up * by

    def queue_jump(self) -> None:
        self.jump_buffer = S.JUMP_BUFFER

    def pop_events(self) -> list[tuple]:
        ev, self.events = self.events, []
        return ev

    # ------------------------------------------------------------------
    def update(self, dt: float, inp: InputState, world) -> None:
        self.move_input = inp.move
        self.prev_pos = Vector2(self.pos)
        self.prev_up_angle = self.up_angle
        self.time += dt
        if inp.jump_pressed:
            self.queue_jump()
        self.jump_buffer = max(0.0, self.jump_buffer - dt)
        self.land_lock = max(0.0, self.land_lock - dt)
        self.swim_cooldown = max(0.0, self.swim_cooldown - dt)

        self.gravity = world.field.sample(self.pos)
        if self.planet is not None:
            self.ground_time += dt
            self._update_ground(dt, inp)
        else:
            self._update_medium(world)
            self._update_air(dt, inp, world)

        self.squash += (1.0 - self.squash) * min(1.0, dt * 10.0)
        self._update_systems(dt, world)

    def _update_systems(self, dt: float, world) -> None:
        """Animación procedural, batería (solar / cable) y física del cable."""
        self.rig.update(dt, self)
        irr = lighting.irradiance(self.pos.x, self.pos.y)
        self.battery.recharge(S.SOLAR_RECHARGE * min(2.0, irr) * dt)
        port = self.rig.skeleton().port
        anchor = self.world_point(port.x, port.y)
        gvec = self.gravity.vector if self.gravity.magnitude > 1 else -self.up * 120
        ground = self.planet or self.gravity.dominant
        if ground is not None and not ground.solid:
            ground = None
        rate = self.tether.update(dt, self, self.reel)
        for ev in self.tether.pop_events():
            self.events.append(ev)
        self._hook_cable(anchor)
        if self.cable.update(dt, anchor, self.vel, gvec, ground):
            self.events.append(("unplug", "stretch"))
        self.battery.charging = self.tether.connected
        if rate > 0.0:
            self.battery.recharge(rate * dt)
            self.health.heal(S.CABLE_HEAL * rate / S.CABLE_CHARGE_BASE * dt)

    def _hook_cable(self, anchor: Vector2) -> None:
        """Engancha el extremo del cable corto: al enchufe, al suelo (cable tendido) o a nada."""
        t, c = self.tether, self.cable
        if t.planet is None:
            if c.socket is t.pin:
                c.socket = None
            c.seg_len = c.SEG_LEN
            c.show_plug = True
            return
        c.socket = t.pin
        c.auto_release = False
        c.show_plug = t.pin_is_socket
        need = (t.pin.pos - anchor).length() * 1.12
        c.seg_len = max(c.SEG_LEN, need / c.SEGMENTS)

    # ------------------------------------------------------------------
    def _update_ground(self, dt: float, inp: InputState) -> None:
        p = self.planet
        move = inp.move
        gs = self.ground_speed
        la = self.local_angle
        level, liquid = p.liquid_at(la)
        submerged = liquid != 0 and p.height_at(la) < level
        if submerged and liquid == 2:
            self._lava_bounce(p, la)
            return
        self.in_water = submerged
        fric = p.friction_at(la)
        decel_k = S.ICE_DECEL_FACTOR + (1.0 - S.ICE_DECEL_FACTOR) * fric
        accel_k = S.ICE_ACCEL_FACTOR + (1.0 - S.ICE_ACCEL_FACTOR) * fric
        sprint = getattr(inp, "sprint", False) and not self.battery.empty
        if sprint and abs(gs) > S.WALK_SPEED * 0.5:
            self.battery.drain(S.SPRINT_DRAIN * self.drain_mult * dt)
        top = S.WALK_SPEED_SPRINT if sprint else S.WALK_SPEED
        if submerged:
            top *= S.WATER_WALK_FACTOR
        if move != 0:
            target = move * top
            same_dir = gs == 0 or (gs > 0) == (move > 0)
            if same_dir and abs(gs) > top:
                rate = S.WALK_DECEL * 0.35 * decel_k   # conserva el impulso de un aterrizaje rápido
            else:
                rate = S.WALK_ACCEL * accel_k if same_dir else S.TURN_DECEL * decel_k
            gs = approach(gs, target, rate * dt)
            self.facing = move
        else:
            gs = approach(gs, 0.0, S.WALK_DECEL * decel_k * dt)
        self.ground_speed = gs

        # Avance angular: la velocidad lineal se reparte según la longitud de arco real.
        self.local_angle = (self.local_angle + gs * dt / p.arc_factor(self.local_angle)) % math.tau
        self.pos = p.surface_point(self.local_angle)
        n = p.surface_normal(self.local_angle)
        t = perp(n)
        self.vel = t * gs + p.surface_velocity(self.pos)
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
        self.vel = perp(n) * self.ground_speed + p.surface_velocity(self.pos) + jdir * S.JUMP_SPEED
        self.pos += jdir * 0.5
        self.planet = None
        self.jumping = True
        self.jump_buffer = 0.0
        self.land_lock = S.LAND_LOCK
        self.air_time = 0.0
        self.squash = 1.3
        self.jet_ready = False
        self.events.append(("jump", p))

    def launch(self, velocity: Vector2, guide=None) -> None:
        """Impulso externo (géiseres y lanzaderas; estas guían el vuelo hacia su destino)."""
        self.guide = guide
        self.guide_src = self.planet
        if self.planet is not None:
            n = self.planet.surface_normal(self.local_angle)
            self.pos += n * 1.0
        self.vel = Vector2(velocity)
        self.planet = None
        self.jumping = False
        self.land_lock = S.LAND_LOCK * 2
        self.air_time = 0.0
        self.squash = 1.4
        self.jet_ready = False
        self.jetting = False
        self.events.append(("launch", None))

    def _lava_bounce(self, p, la: float) -> None:
        """Tocar lava: rebote hacia arriba y evento de quemadura."""
        n = p.radial(la)
        level, _ = p.liquid_at(la)
        self.pos = p.center + n * (max(level, p.height_at(la)) + 1.5)
        self.vel = n * S.LAVA_BOUNCE + p.surface_velocity(self.pos)
        self.planet = None
        self.jumping = False
        self.in_water = False
        self.land_lock = S.LAND_LOCK * 3
        self.air_time = 0.0
        self.squash = 1.45
        self.events.append(("lava", p))

    def _update_medium(self, world) -> None:
        """Detecta si el jugador (en el aire) está dentro de agua o lava."""
        p = self.gravity.dominant or self.last_planet
        self.in_water = False
        self.medium = None
        if p is None or p.large is None or not p.large.sea_kind:
            return
        rel = self.pos - p.center
        la = math.atan2(rel.y, rel.x) - p.spin_angle
        level, liquid = p.liquid_at(la)
        if liquid == 0 or rel.length_squared() >= level * level:
            return
        if liquid == 2:
            self._lava_bounce(p, la)
            return
        self.in_water = True
        self.medium = p

    # ------------------------------------------------------------------
    def _update_air(self, dt: float, inp: InputState, world) -> None:
        self.air_time += dt
        g = self.gravity
        gvec = g.vector
        gmag = gvec.length()
        down = gvec / gmag if gmag > 1e-3 else -self.up

        gas = self._gas_body(world)
        if gas is not self.in_gas:
            self.events.append(("gas_enter" if gas is not None else "gas_exit", gas or self.in_gas))
            self.in_gas = gas
        if gas is not None:
            # Dentro de un gigante gaseoso: sin suelo; la flotabilidad reduce la
            # gravedad y el gas frena. Los propulsores permiten volver a subir.
            flow = gas.surface_velocity(self.pos)
            self.vel += gvec * (S.GAS_GRAVITY * dt)
            self.vel = flow + (self.vel - flow) * math.exp(-S.GAS_DRAG * dt)
            self.jumping = False
            self._update_jets(dt, inp, down)
        elif self.in_water:
            # Nadar: gravedad reducida, arrastre respecto al agua y brazadas con SALTAR.
            p = self.medium
            flow = p.surface_velocity(self.pos)
            self.vel += gvec * (S.WATER_GRAVITY * dt)
            self.vel = flow + (self.vel - flow) * math.exp(-S.WATER_DRAG * dt)
            if self.jump_buffer > 0.0 and self.swim_cooldown <= 0.0:
                self.vel += -down * S.SWIM_IMPULSE
                self.swim_cooldown = S.SWIM_COOLDOWN
                self.jump_buffer = 0.0
                self.land_lock = S.LAND_LOCK
                self.events.append(("swim", p))
                self.rig.on_swim()
            self.jumping = False
            self.jetting = False
        else:
            v_up = -self.vel.dot(down)
            mult = 1.0
            if v_up > 0:
                if self.jumping and not inp.jump_held:
                    mult = S.JUMP_CUT_GRAVITY
            else:
                self.jumping = False
                mult = S.FALL_GRAVITY
            self.vel += gvec * (mult * dt)
            self._update_jets(dt, inp, down)

        # Control aéreo relativo a la orientación del personaje.
        move = inp.move
        if move != 0:
            right = self.right
            vr = self.vel.dot(right)
            if vr * move < S.AIR_MAX_TANGENT:
                self.vel += right * (move * S.AIR_ACCEL * dt)
            self.facing = move

        if self.guide is not None:
            self._steer(dt)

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

    def _update_jets(self, dt: float, inp: InputState, down: Vector2) -> None:
        """Propulsores: pulsar SALTAR de nuevo en el aire y mantenerlo (consume batería)."""
        if not inp.jump_held:
            self.jet_ready = True
            self.jetting = False
            return
        if not self.jetting:
            if not (inp.jump_pressed and self.jet_ready and self.air_time > 0.05):
                return
            self.jetting = True
            self.jumping = False
            self.jump_buffer = 0.0
        if not self.battery.drain(S.JET_DRAIN * self.drain_mult * dt):
            self.jetting = False
            return
        thrust = (-down + self.right * (self.move_input * 0.45))
        thrust = thrust.normalize()
        ref = self.gravity.dominant.surface_velocity(self.pos) if self.gravity.dominant is not None else Vector2()
        if (self.vel - ref).dot(thrust) < S.JET_MAX_SPEED:
            self.vel += thrust * (S.JET_THRUST * dt)
        self.events.append(("jet", None))

    def _steer(self, dt: float) -> None:
        """Vuelo de lanzadera: gira la velocidad hacia el destino hasta entrar en su campo."""
        tgt = self.guide
        src = self.guide_src
        if src is not None and (self.pos - src.center).length_squared() < src.influence_radius ** 2:
            return          # aún dentro del campo del planeta de salida
        to = tgt.center - self.pos
        dist = to.length()
        if dist < tgt.core_radius or self.air_time > 20.0:
            self.guide = None
            return
        rel = self.vel - tgt.velocity
        sp = rel.length()
        if sp < 1e-3:
            return
        want = math.atan2(to.y, to.x)
        cur = math.atan2(rel.y, rel.x)
        d = wrap_angle(want - cur)
        rate = 0.9 * dt
        cur += max(-rate, min(rate, d))
        rel = Vector2(math.cos(cur), math.sin(cur)) * max(sp, 260.0)
        self.vel = rel + tgt.velocity

    def _gas_body(self, world):
        """Gigante gaseoso en cuya atmósfera (bajo la cima de nubes) está el robot."""
        for p in world.planets:
            if p.kind == "gas" and (self.pos - p.center).length_squared() < p.radius * p.radius:
                return p
        return None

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
            if p.kind == "star":
                # Tocar la fotosfera es letal: el juego gestiona la muerte.
                self.events.append(("star", p))
                self.pos = p.surface_point(la, 4.0)
                self.vel = p.surface_velocity(self.pos) + p.radial(la) * 120.0
                return True
            if p.kind == "gas":
                continue        # sin superficie: se entra en la atmósfera (ver _update_air)
            n = p.surface_normal(la)
            rel_vel = self.vel - p.surface_velocity(self.pos)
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
            if p.kind != "gas" and p.contains(head):
                la = p.local_angle_of(head)
                target = p.surface_point(la, 0.1)
                self.pos += target - head
                radial = p.radial(la)
                vr = (self.vel - p.surface_velocity(head)).dot(radial)
                if vr < 0:
                    self.vel -= radial * vr
        return False

    def _land(self, p, la: float, rel_vel: Vector2, n: Vector2, impact: float) -> None:
        t = perp(n)
        gs = rel_vel.dot(t)
        cap = S.WALK_SPEED * S.LANDING_SPEED_KEEP
        self.ground_speed = max(-cap, min(cap, gs))
        self.planet = p
        self.ground_time = 0.0
        self.guide = None
        self.local_angle = la % math.tau
        self.pos = p.surface_point(la)
        self.vel = t * self.ground_speed + p.surface_velocity(self.pos)
        self.jumping = False
        self.squash = max(0.62, 1.0 - impact / 900.0)
        self.jetting = False
        self.jet_ready = False
        self.rig.on_land(impact)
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
