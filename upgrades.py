"""Mejoras del robot y del cable: datos, requisitos, costes y estadísticas derivadas.

Todo es tabla: una mejora (`Upgrade`) pertenece a una rama (`BRANCHES`) y tiene niveles
(`Level`). El nivel 0 es el equipo de serie. Cada nivel posterior tiene un coste en
créditos y minerales (la economía existente) y puede exigir niveles de otras mejoras.
Para añadir una rama nueva (minería, sistemas de nave, herramientas de exploración...)
basta con añadirla a BRANCHES y declarar sus mejoras en UPGRADES; la interfaz del árbol
las dibuja sin cambios. Las estadísticas que usa el juego salen de `robot_stats` y
`cable_stats`, nunca de leer niveles sueltos.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import settings as S


@dataclass(frozen=True)
class Level:
    name: str
    value: float
    credits: int = 0
    minerals: dict = field(default_factory=dict)
    requires: dict = field(default_factory=dict)      # {clave de mejora: nivel mínimo}


@dataclass(frozen=True)
class Upgrade:
    key: str
    branch: str
    name: str
    desc: str
    unit: str
    levels: tuple

    @property
    def max_level(self) -> int:
        return len(self.levels) - 1


BRANCHES = (
    ("robot", "ROBOT"),
    ("cable", "CABLE DE CARGA"),
)

# Longitudes de los cinco cables (u). El extremo alcanza la cara opuesta del planeta más
# grande (FERRUM: media circunferencia ≈ 2830 u, algo más con el relieve).
CABLE_LENGTHS = (40.0, 140.0, 450.0, 1400.0, 3600.0)
# Longitud de referencia de cada conductor: con ella la carga va a la mitad de velocidad.
CABLE_CONDUCTOR = (60.0, 160.0, 450.0, 1300.0, 3200.0)

UPGRADES: dict[str, Upgrade] = {u.key: u for u in (
    # --- Robot ---------------------------------------------------------------
    Upgrade("battery", "robot", "CAPACIDAD DE BATERÍA", "MÁS ENERGÍA PARA CORRER Y USAR LOS PROPULSORES", "U", (
        Level("CELDA DE SERIE", 100),
        Level("CELDA DOBLE", 130, 120, {"COBRE": 4}),
        Level("CELDA DE LITIO-TITANIO", 170, 320, {"TITANIO": 3, "COBRE": 4}),
        Level("NÚCLEO DE HELIO-3", 230, 900, {"HELIO-3": 3, "TITANIO": 4}, {"charge_eff": 1}),
    )),
    Upgrade("move_eff", "robot", "EFICIENCIA DE MOVIMIENTO", "CORRER Y LOS PROPULSORES GASTAN MENOS ENERGÍA", "%", (
        Level("SERVOS DE SERIE", 1.0),
        Level("SERVOS AJUSTADOS", 0.85, 150, {"HIERRO": 5}),
        Level("ACTUADORES DE CUARZO", 0.7, 380, {"CUARZO": 3, "HIERRO": 4}, {"battery": 1}),
        Level("PROPULSIÓN IÓNICA", 0.55, 850, {"CRISTAL ESTELAR": 2, "TITANIO": 3}, {"battery": 2}),
    )),
    Upgrade("charge_eff", "robot", "EFICIENCIA DE CARGA", "EL ROBOT ABSORBE MÁS ENERGÍA POR SEGUNDO DEL CABLE", "%", (
        Level("REGULADOR DE SERIE", 1.0),
        Level("REGULADOR DE COBRE", 1.2, 110, {"COBRE": 5}),
        Level("REGULADOR DE JADE", 1.45, 300, {"JADE": 3, "COBRE": 3}),
        Level("REGULADOR SUPERCONDUCTOR", 1.8, 800, {"XENOLITO": 1, "CUARZO": 4}, {"cable_eff": 2}),
    )),
    Upgrade("explore", "robot", "BLINDAJE DE EXPLORACIÓN",
            "RESISTE CALOR, PRESIÓN Y RAYOS PARA EXPLORAR ENTORNOS EXTREMOS", "%", (
                Level("CARCASA DE SERIE", 0.0),
                Level("CAPA REFRACTARIA", 0.2, 200, {"OBSIDIANA": 3, "HIERRO": 3}),
                Level("CASCO PRESURIZADO", 0.35, 480, {"TITANIO": 4, "AZUFRE": 3}, {"battery": 1}),
                Level("ESCUDO ESTELAR", 0.5, 1100, {"CRISTAL ESTELAR": 3, "XENOLITO": 1}, {"move_eff": 2}),
            )),
    # --- Cable -----------------------------------------------------------------
    Upgrade("cable_len", "cable", "LONGITUD MÁXIMA", "CUÁNTO CABLE PUEDES TENDER DESDE UN PUNTO DE CARGA", "U", (
        Level("CABLE BÁSICO", CABLE_LENGTHS[0]),
        Level("CABLE EXTENDIDO", CABLE_LENGTHS[1], 120, {"COBRE": 6}),
        Level("CABLE DE LARGO ALCANCE", CABLE_LENGTHS[2], 350, {"COBRE": 8, "HIERRO": 4}, {"cable_rel": 1}),
        Level("CABLE PLANETARIO", CABLE_LENGTHS[3], 900, {"TITANIO": 4, "COBRE": 10}, {"cable_rel": 2, "reel": 1}),
        Level("CABLE DE ALCANCE EXTREMO", CABLE_LENGTHS[4], 2200, {"CRISTAL ESTELAR": 3, "XENOLITO": 2},
              {"cable_rel": 3, "reel": 2, "cable_eff": 2}),
    )),
    Upgrade("reel", "cable", "VELOCIDAD DE RECOGIDA", "EL CARRETE RECOGE Y SUELTA EL CABLE MÁS DEPRISA", "U/S", (
        Level("CARRETE MANUAL", 30),
        Level("CARRETE MOTORIZADO", 80, 100, {"HIERRO": 5}),
        Level("CARRETE DE ALTO PAR", 200, 300, {"TITANIO": 2, "HIERRO": 4}, {"cable_len": 1}),
        Level("CARRETE MAGNÉTICO", 500, 750, {"CUARZO": 4, "TITANIO": 3}, {"cable_len": 2}),
    )),
    Upgrade("cable_eff", "cable", "EFICIENCIA DEL CONDUCTOR", "MENOS PÉRDIDAS DE CARGA CUANTO MÁS LARGO ES EL CABLE",
            "%", (
                Level("COBRE ESTÁNDAR", 1.0),
                Level("COBRE PURO", 1.4, 140, {"COBRE": 8}),
                Level("BLINDAJE DE CUARZO", 2.0, 400, {"CUARZO": 4, "COBRE": 4}, {"cable_len": 1}),
                Level("SUPERCONDUCTOR", 3.0, 1000, {"XENOLITO": 1, "CRISTAL ESTELAR": 2}, {"charge_eff": 2}),
            )),
    Upgrade("cable_rel", "cable", "RESISTENCIA DEL CABLE",
            "CUÁNTO AGUANTA TENSO ANTES DE QUE LA CLAVIJA SE SUELTE DEL POSTE", "S", (
                Level("CLAVIJA SIMPLE", 1.0),
                Level("CLAVIJA CON SEGURO", 2.5, 90, {"HIERRO": 4}),
                Level("ANCLAJE REFORZADO", 6.0, 260, {"TITANIO": 2, "HIERRO": 4}),
                Level("ANCLAJE MAGNÉTICO", 15.0, 650, {"TITANIO": 4, "CUARZO": 2}, {"cable_len": 2}),
            )),
)}


def level_of(levels: dict, key: str) -> int:
    up = UPGRADES[key]
    try:
        lv = int(levels.get(key, 0))
    except (TypeError, ValueError):
        lv = 0
    return max(0, min(up.max_level, lv))


def value(levels: dict, key: str) -> float:
    return UPGRADES[key].levels[level_of(levels, key)].value


def clean_levels(data) -> dict:
    """Niveles válidos a partir de datos guardados (desconocidos o fuera de rango se descartan)."""
    out = {}
    if isinstance(data, dict):
        for k in UPGRADES:
            lv = level_of(data, k)
            if lv:
                out[k] = lv
    return out


# ---------------------------------------------------------------------------
# Estadísticas derivadas
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class CableStats:
    tier: int = 0
    max_length: float = CABLE_LENGTHS[0]
    conductor: float = CABLE_CONDUCTOR[0]   # longitud a la que la carga va a la mitad (con eficiencia)
    reel_speed: float = 30.0
    tolerance: float = 1.0                   # s de tensión máxima antes de soltarse
    charge_mult: float = 1.0                 # eficiencia de carga del robot

    @property
    def name(self) -> str:
        return UPGRADES["cable_len"].levels[self.tier].name

    def charge_rate(self, deployed: float) -> float:
        """Energía/s que llega al robot con 'deployed' u de cable tendido."""
        return S.CABLE_CHARGE_BASE * self.charge_mult / (1.0 + max(0.0, deployed) / self.conductor)


def cable_stats(levels: dict | None) -> CableStats:
    levels = levels or {}
    tier = level_of(levels, "cable_len")
    return CableStats(
        tier=tier,
        max_length=CABLE_LENGTHS[tier],
        conductor=CABLE_CONDUCTOR[tier] * value(levels, "cable_eff"),
        reel_speed=value(levels, "reel"),
        tolerance=value(levels, "cable_rel"),
        charge_mult=value(levels, "charge_eff"),
    )


@dataclass(frozen=True)
class RobotStats:
    battery: float = 100.0
    drain_mult: float = 1.0
    resistance: float = 0.0


def robot_stats(levels: dict | None) -> RobotStats:
    levels = levels or {}
    return RobotStats(battery=value(levels, "battery"), drain_mult=value(levels, "move_eff"),
                      resistance=value(levels, "explore"))


# ---------------------------------------------------------------------------
# Compra
# ---------------------------------------------------------------------------
def next_level(levels: dict, key: str):
    lv = level_of(levels, key)
    up = UPGRADES[key]
    return up.levels[lv + 1] if lv < up.max_level else None


def missing_requirements(levels: dict, key: str) -> list[tuple[str, int]]:
    nxt = next_level(levels, key)
    if nxt is None:
        return []
    return [(k, lv) for k, lv in nxt.requires.items() if level_of(levels, k) < lv]


def can_buy(profile, key: str) -> tuple[bool, str]:
    """(se puede, motivo). Motivos: 'max', 'locked', 'credits', 'minerals', 'ok'."""
    nxt = next_level(profile.upgrades, key)
    if nxt is None:
        return False, "max"
    if missing_requirements(profile.upgrades, key):
        return False, "locked"
    if profile.credits < nxt.credits:
        return False, "credits"
    inv = profile.inventory
    if any(inv.count(m) < q for m, q in nxt.minerals.items()):
        return False, "minerals"
    return True, "ok"


def buy(profile, key: str) -> str:
    ok, why = can_buy(profile, key)
    if not ok:
        return why
    nxt = next_level(profile.upgrades, key)
    profile.credits -= nxt.credits
    for m, q in nxt.minerals.items():
        profile.inventory.remove(m, q)
    profile.upgrades[key] = level_of(profile.upgrades, key) + 1
    return "ok"


def branch_upgrades(branch: str) -> list[Upgrade]:
    """Mejoras de una rama, en el orden en que se declaran."""
    return [u for u in UPGRADES.values() if u.branch == branch]
