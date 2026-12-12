"""Salud del jugador y peligros del entorno.

Health es un componente genérico (puede reutilizarse para naves u otros
seres): puntos de vida, regeneración tras un tiempo sin daño,
invulnerabilidad temporal y registro de la última causa de daño para la
interfaz.

Los peligros ambientales son funciones `(world, player) -> (dps, causa)`
registradas en HAZARDS; añadir uno nuevo (radiación, presión, frío...)
consiste en escribir la función y añadirla a la lista.
"""
from __future__ import annotations

import math

import settings as S


class Health:
    def __init__(self, max_hp: float = S.PLAYER_MAX_HEALTH):
        self.max_hp = float(max_hp)
        self.hp = float(max_hp)
        self.since_damage = 99.0
        self.invulnerable = 0.0
        self.flash = 0.0            # 1 al recibir daño, decae (feedback visual)
        self.last_cause = ""
        self.dead = False
        self.resistances: dict[str, float] = {}   # causa -> fracción de daño absorbida

    @property
    def fraction(self) -> float:
        return max(0.0, self.hp / self.max_hp)

    def damage(self, amount: float, cause: str = "") -> float:
        """Aplica daño; devuelve el daño efectivo."""
        if self.dead or self.invulnerable > 0.0 or amount <= 0.0:
            return 0.0
        amount *= 1.0 - self.resistances.get(cause, 0.0)
        if amount <= 0.0:
            return 0.0
        self.hp = max(0.0, self.hp - amount)
        self.since_damage = 0.0
        self.flash = min(1.0, self.flash + 0.25 + amount / 30.0)
        self.last_cause = cause
        if self.hp <= 0.0:
            self.dead = True
        return amount

    def kill(self, cause: str) -> None:
        if self.dead or self.invulnerable > 0.0:
            return
        self.hp = 0.0
        self.dead = True
        self.flash = 1.0
        self.last_cause = cause

    def heal(self, amount: float) -> None:
        if not self.dead:
            self.hp = min(self.max_hp, self.hp + amount)

    def revive(self) -> None:
        self.hp = self.max_hp
        self.dead = False
        self.since_damage = 99.0
        self.invulnerable = S.RESPAWN_INVULNERABLE
        self.flash = 0.0

    def update(self, dt: float) -> None:
        self.invulnerable = max(0.0, self.invulnerable - dt)
        self.flash = max(0.0, self.flash - dt * 1.8)
        self.since_damage += dt
        if not self.dead and self.since_damage > S.HEALTH_REGEN_DELAY:
            self.hp = min(self.max_hp, self.hp + S.HEALTH_REGEN * dt)


# ---------------------------------------------------------------------------
# Peligros ambientales
# ---------------------------------------------------------------------------
def star_heat(world, pos) -> float:
    """Intensidad 0..1 del calor estelar en pos (0 fuera del radio de calor)."""
    worst = 0.0
    for s in getattr(world, "stars", ()):
        d = math.hypot(pos.x - s.center.x, pos.y - s.center.y)
        if d >= s.heat_radius:
            continue
        k = (s.heat_radius - d) / max(1.0, s.heat_radius - s.radius)
        worst = max(worst, min(1.0, k))
    return worst


def hazard_star_heat(world, player):
    k = star_heat(world, player.pos)
    if k <= 0.0:
        return 0.0, ""
    # Cuadrático: en el borde de la zona apenas hace daño; cerca de la fotosfera es letal.
    return S.STAR_HEAT_DPS * (0.08 + 0.92 * k * k) * 1.6 * k, "heat"


def hazard_gas_pressure(world, player):
    """Presión y calor dentro de un gigante gaseoso (por debajo de la profundidad del traje)."""
    gas = getattr(player, "in_gas", None)
    if gas is None:
        return 0.0, ""
    from gasgiant import damage_rate
    depth = gas.radius - (player.pos - gas.center).length()
    return damage_rate(depth, S.SUIT_DEPTH_RATING), "pressure"


HAZARDS = [hazard_star_heat, hazard_gas_pressure]


def environment_damage(world, player) -> tuple[float, str]:
    """Daño por segundo total del entorno y la causa principal."""
    total, cause, worst = 0.0, "", 0.0
    for fn in HAZARDS:
        dps, c = fn(world, player)
        total += dps
        if dps > worst:
            worst, cause = dps, c
    return total, cause
