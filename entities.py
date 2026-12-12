"""Objetos del escenario: géiseres de impulso y fragmentos estelares."""
from __future__ import annotations

import math
import random

from pygame.math import Vector2


class Geyser:
    """Chorro de gas anclado a la superficie que lanza al jugador al espacio."""

    RADIUS = 7.0        # alcance de activación a lo largo de la superficie (u)
    COOLDOWN = 0.8

    def __init__(self, planet, local_angle: float, power: float):
        self.planet = planet
        self.angle = local_angle
        self.power = power
        self.cooldown = 0.0
        self.puff_timer = random.uniform(0, 1)
        self.flash = 0.0

    def base(self) -> Vector2:
        return self.planet.surface_point(self.angle)

    def normal(self) -> Vector2:
        return self.planet.radial(self.angle)

    def update(self, dt: float, particles, color) -> None:
        self.cooldown = max(0.0, self.cooldown - dt)
        self.flash = max(0.0, self.flash - dt * 2.5)
        self.puff_timer -= dt
        if self.puff_timer <= 0:
            self.puff_timer = random.uniform(0.05, 0.12)
            n = self.normal()
            pos = self.base() + n * 1.5
            particles.burst(pos, n, 1, 55, color, spread=0.25, life=0.9, drag=1.2,
                            gravity=n * 10, fade_color=(40, 40, 60))

    def try_trigger(self, player) -> bool:
        if self.cooldown > 0 or player.planet is not self.planet:
            return False
        d = abs((player.local_angle - self.angle + math.pi) % math.tau - math.pi)
        if d * self.planet.height_at(self.angle) > self.RADIUS:
            return False
        self.cooldown = self.COOLDOWN
        self.flash = 1.0
        n = self.normal()
        tangent = Vector2(-n.y, n.x)
        vel = self.launch_direction(n) * self.power + tangent * (player.ground_speed * 0.3) \
            + self.planet.surface_velocity(player.pos)
        player.launch(vel, guide=getattr(self, "target", None))
        return True

    def launch_direction(self, normal: Vector2) -> Vector2:
        return normal


class Launcher(Geyser):
    """Lanzadera: géiser de impulso dirigido hacia otro planeta.

    Apunta al centro del destino desde su posición actual; si el planeta gira
    y el destino queda por debajo del horizonte, dispara en vertical.
    """

    RADIUS = 9.0
    GUIDE_RATE = 0.9    # rad/s máximos de corrección de rumbo en vuelo (como una "estrella lanzadora")

    def __init__(self, planet, target, power: float):
        ang = math.atan2(target.center.y - planet.center.y, target.center.x - planet.center.x)
        super().__init__(planet, ang - planet.spin_angle, power)
        self.target = target

    ARM_TIME = 0.35     # el jugador debe estar este tiempo en el suelo: aterrizar encima no relanza

    def try_trigger(self, player) -> bool:
        if player.ground_time < self.ARM_TIME:
            return False
        return super().try_trigger(player)

    def launch_direction(self, normal: Vector2) -> Vector2:
        d = self.target.center - self.base()
        if d.length_squared() < 1e-6:
            return normal
        d = d.normalize()
        return d if d.dot(normal) > 0.25 else normal


class Shard:
    """Fragmento estelar coleccionable que flota sobre un planeta."""

    PICK_RADIUS = 11.0

    def __init__(self, planet, local_angle: float, altitude: float):
        self.planet = planet
        self.angle = local_angle
        self.altitude = altitude
        self.collected = False
        self.phase = random.uniform(0, math.tau)

    def position(self, t: float) -> Vector2:
        bob = math.sin(t * 2.2 + self.phase) * 2.0
        return self.planet.surface_point(self.angle, self.altitude + bob)


class ChargingPost:
    """Punto de carga anclado a la superficie: el robot enchufa su cable aquí.

    Interfaz común de los puntos de carga (postes y estaciones comerciales):
    planet, base(), normal() y socket_pos().
    """

    HEIGHT = 9.0

    def __init__(self, planet, local_angle: float, name: str = "POSTE DE CARGA"):
        self.planet = planet
        self.angle = local_angle
        self.name = name
        self.in_use = False

    def base(self) -> Vector2:
        return self.planet.surface_point(self.angle)

    def normal(self) -> Vector2:
        return self.planet.radial(self.angle)

    def socket_pos(self) -> Vector2:
        n = self.normal()
        t = Vector2(-n.y, n.x)
        return self.planet.surface_point(self.angle, self.HEIGHT - 2.2) + t * 1.9
