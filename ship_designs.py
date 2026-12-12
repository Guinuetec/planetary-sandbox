"""Catálogo de naves (configurable y ampliable).

Cada diseño define sus estadísticas de juego y su aspecto procedural: la
nave se dibuja a partir de estos parámetros (forma del casco, alas, color,
tamaño), sin imágenes. Para añadir una nave basta con añadir un ShipDesign.

Habilidades (abilities):
  * "heat_shield": resiste el calor estelar (la nave y el robot dentro).
  * "atmo_probe": soporta la presión de los gigantes gaseosos.
  * "afterburner": crucero más rápido (ya incluido en 'speed').
  * "cargo_bay": bodega ampliada (ya incluida en 'cargo').
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ShipDesign:
    key: str
    name: str
    role: str
    speed: float            # velocidad de crucero (u/s)
    fuel: float             # capacidad de combustible (unidades)
    cargo: int              # unidades de mineral de la bodega
    price: int
    hull: tuple             # 4 tonos del casco (sombra -> brillo)
    trim: tuple             # color de acento
    shape: str              # dart | hauler | delta | saucer | needle
    length: float           # longitud del casco (u)
    abilities: tuple = field(default_factory=tuple)
    description: str = ""

    # Profundidad nominal en un gigante gaseoso (u bajo la cima de nubes): por
    # debajo, la presión y el calor dañan la cabina.
    DEPTH_RATINGS = {"GORRION": 200.0, "ALCOTAN": 160.0, "MULA": 260.0, "SALAMANDRA": 320.0, "NAUTILO": 600.0}

    @property
    def depth_rating(self) -> float:
        return self.DEPTH_RATINGS.get(self.key, 200.0)

    @property
    def fuel_per_1000(self) -> float:
        """Consumo por cada 1000 u recorridas (las naves grandes gastan más)."""
        return 3.2 + self.length * 0.04


def _h(*codes):
    return tuple(tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) for c in codes)


SHIPS: dict[str, ShipDesign] = {d.key: d for d in (
    ShipDesign("GORRION", "GORRIÓN", "LANZADERA", 1100, 100, 20, 0,
               _h("3a3e4e", "7a8296", "bcc4d2", "eef2f6"), (232, 132, 38), "dart", 30,
               (), "NAVE DE INICIO. AUTONOMÍA PARA EL SISTEMA INTERIOR."),
    ShipDesign("ALCOTAN", "ALCOTÁN", "INTERCEPTORA", 1900, 150, 24, 900,
               _h("2a1e2e", "6a2a3e", "c04a5a", "ff9aa0"), (255, 210, 90), "needle", 28,
               ("afterburner",), "MUY RÁPIDA. IDEAL PARA RUTAS LARGAS."),
    ShipDesign("MULA", "MULA", "CARGUERO", 950, 220, 90, 1500,
               _h("2e2a1a", "6a5a2a", "b09a4a", "f0dc90"), (90, 200, 255), "hauler", 40,
               ("cargo_bay",), "BODEGA ENORME Y DEPÓSITOS GRANDES."),
    ShipDesign("SALAMANDRA", "SALAMANDRA", "EXPLORADORA SOLAR", 1400, 200, 34, 2600,
               _h("3a1a0e", "8a3a12", "e07a2a", "ffd08a"), (255, 240, 200), "delta", 32,
               ("heat_shield",), "ESCUDO TÉRMICO: SE ACERCA AL SOL SIN DAÑO."),
    ShipDesign("NAUTILO", "NAUTILO", "SONDA PROFUNDA", 1250, 280, 40, 3800,
               _h("0e2a3a", "1a5a7a", "3aa0c0", "a8f0ff"), (150, 255, 200), "saucer", 34,
               ("atmo_probe", "heat_shield"), "CASCO PRESURIZADO PARA GIGANTES GASEOSOS."),
)}

ABILITY_NAMES = {
    "heat_shield": "ESCUDO TÉRMICO",
    "atmo_probe": "SONDA ATMOSFÉRICA",
    "afterburner": "POSTQUEMADOR",
    "cargo_bay": "BODEGA AMPLIA",
}
