"""Sistema de partículas simple (polvo, vapor, chispas)."""
from __future__ import annotations

import math
import random

from pygame.math import Vector2


class Particle:
    __slots__ = ("pos", "vel", "acc", "life", "max_life", "color", "size", "drag", "fade_color")

    def __init__(self, pos, vel, acc, life, color, size, drag, fade_color):
        self.pos = Vector2(pos)
        self.vel = Vector2(vel)
        self.acc = Vector2(acc)
        self.life = life
        self.max_life = life
        self.color = color
        self.size = size
        self.drag = drag
        self.fade_color = fade_color


class ParticleSystem:
    MAX = 900

    def __init__(self):
        self.items: list[Particle] = []

    def emit(self, pos, vel, life, color, size=1, acc=(0, 0), drag=0.0, fade_color=None):
        if len(self.items) >= self.MAX:
            self.items.pop(0)
        self.items.append(Particle(pos, vel, acc, life, color, size, drag, fade_color))

    def burst(self, pos: Vector2, normal: Vector2, count: int, speed: float, color, spread=1.2,
              life=0.5, gravity: Vector2 | None = None, size=1, fade_color=None, drag=2.0):
        base = math.atan2(normal.y, normal.x)
        acc = gravity if gravity is not None else Vector2()
        for _ in range(count):
            a = base + random.uniform(-spread, spread)
            s = speed * random.uniform(0.35, 1.0)
            self.emit(pos, Vector2(math.cos(a), math.sin(a)) * s, life * random.uniform(0.6, 1.2),
                      color, size, acc, drag, fade_color)

    def update(self, dt: float) -> None:
        alive = []
        for p in self.items:
            p.life -= dt
            if p.life <= 0:
                continue
            p.vel += p.acc * dt
            if p.drag:
                p.vel *= max(0.0, 1.0 - p.drag * dt)
            p.pos += p.vel * dt
            alive.append(p)
        self.items = alive
