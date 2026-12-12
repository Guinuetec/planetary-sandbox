"""Economía: catálogo de minerales, inventario, créditos y mercado.

Todo es configurable desde aquí:
  * MINERALS: nombre, valor base, rareza y aspecto del icono de cada mineral.
  * RECIPE_MINERALS / SMALL_BODY_MINERALS: qué minerales aparecen en cada
    planeta (pesos relativos) y cuántas unidades da cada yacimiento.
  * Los precios de venta de cada estación (Station.demand) multiplican el
    valor base, así que vender en el sitio adecuado compensa el viaje.

El inventario es la base de un futuro sistema de fabricación: guarda
cantidades por clave de mineral y conoce su capacidad (mochila del robot +
bodega de la nave activa).
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

import settings as S


@dataclass(frozen=True)
class Mineral:
    key: str
    name: str
    value: int              # créditos por unidad (precio base)
    rarity: int             # 0 común, 1 poco común, 2 raro, 3 exótico
    ramp: tuple             # 4 tonos (sombra -> brillo) para icono y yacimiento
    shape: str              # nugget | crystal | shard | orb | slab
    origin: str             # descripción breve


RARITY_NAMES = ("COMÚN", "POCO COMÚN", "RARO", "EXÓTICO")
RARITY_COLORS = ((170, 170, 186), (110, 220, 150), (110, 190, 255), (255, 140, 230))


def _hex(*codes):
    return tuple(tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) for c in codes)


MINERALS: dict[str, Mineral] = {m.key: m for m in (
    Mineral("HIERRO", "HIERRO", 8, 0, _hex("2a2a34", "5a5a6e", "9a9ab4", "e0e0f0"), "nugget", "METAL COMÚN"),
    Mineral("COBRE", "COBRE", 12, 0, _hex("5a2a14", "a0522a", "e08a48", "ffc890"), "nugget", "CONDUCTOR"),
    Mineral("HIELO AZUL", "HIELO AZUL", 10, 0, _hex("1a3a7a", "3a7ad0", "8ad0ff", "e8fcff"), "crystal", "HIELO"),
    Mineral("OBSIDIANA", "OBSIDIANA", 18, 1, _hex("1a1028", "3a2a5e", "7a5ab0", "c8a8ff"), "shard", "VOLCÁNICO"),
    Mineral("JADE", "JADE", 22, 1, _hex("0e3a24", "1f7a4a", "4cc47a", "b8ffd0"), "slab", "GEMA ORGÁNICA"),
    Mineral("CUARZO", "CUARZO", 26, 1, _hex("4a3a5a", "9a86b8", "e0d0ff", "ffffff"), "crystal", "CRISTAL"),
    Mineral("TITANIO", "TITANIO", 34, 2, _hex("24303a", "4e6a7c", "8ab4c8", "e0f4ff"), "slab", "ALEACIÓN LIGERA"),
    Mineral("AZUFRE", "AZUFRE", 15, 0, _hex("4a3a08", "9a8414", "e0cc30", "fff7a0"), "nugget", "VOLCÁNICO"),
    Mineral("CRISTAL ESTELAR", "CRISTAL ESTELAR", 58, 2, _hex("3a1a4a", "8a3ab0", "e08aff", "fff0ff"), "crystal",
            "CRISTAL EXTERIOR"),
    Mineral("HELIO-3", "HELIO-3", 46, 2, _hex("3a2a10", "a07a2a", "ffd06a", "fff6d8"), "orb", "GAS PROFUNDO"),
    Mineral("XENOLITO", "XENOLITO", 140, 3, _hex("0a2a2a", "128a7a", "40ffd0", "e0fff8"), "orb", "RARO ALIENÍGENA"),
)}

# Minerales por receta de planeta grande: [(clave, peso)].
RECIPE_MINERALS = {
    "terra": [("COBRE", 6), ("HIERRO", 4), ("CUARZO", 1)],
    "ignis": [("OBSIDIANA", 6), ("AZUFRE", 4), ("TITANIO", 1)],
    "cryon": [("HIELO AZUL", 7), ("CUARZO", 2), ("XENOLITO", 0.3)],
    "verdant": [("JADE", 6), ("COBRE", 2), ("XENOLITO", 0.25)],
    "titan": [("HIERRO", 6), ("TITANIO", 3), ("XENOLITO", 0.25)],
    "selenita": [("CRISTAL ESTELAR", 5), ("CUARZO", 4), ("XENOLITO", 0.6)],
    "ferrum": [("HIERRO", 4), ("TITANIO", 5), ("COBRE", 2)],
    "umbra": [("XENOLITO", 2.5), ("JADE", 3), ("AZUFRE", 2)],
}

# Cuerpos pequeños (por bioma): [(clave, peso)] y número de yacimientos.
SMALL_BODY_MINERALS = {
    "moon": [("HIERRO", 5), ("TITANIO", 2)],
    "desert": [("COBRE", 5), ("CUARZO", 1)],
    "garden": [("JADE", 5), ("COBRE", 1)],
    "fungal": [("CUARZO", 3), ("XENOLITO", 1)],
    "ice": [("HIELO AZUL", 5), ("CUARZO", 1)],
    "frost": [("HIELO AZUL", 4), ("CUARZO", 2)],
    "volcanic": [("OBSIDIANA", 4), ("AZUFRE", 3)],
    "pearl": [("CUARZO", 4), ("CRISTAL ESTELAR", 1)],
    "asteroid": [("HIERRO", 4), ("TITANIO", 3), ("XENOLITO", 0.5)],
    "belt": [("HIERRO", 5), ("TITANIO", 3), ("COBRE", 2), ("XENOLITO", 0.4)],
}


def pick_mineral(table, rng: random.Random) -> str:
    total = sum(w for _, w in table)
    x = rng.uniform(0, total)
    for key, w in table:
        x -= w
        if x <= 0:
            return key
    return table[-1][0]


def node_amount(key: str, rng: random.Random) -> int:
    """Unidades que da un yacimiento: los minerales comunes, más."""
    r = MINERALS[key].rarity
    return rng.randint(*((2, 4), (1, 3), (1, 2), (1, 1))[r])


# ---------------------------------------------------------------------------
# Inventario
# ---------------------------------------------------------------------------
class Inventory:
    def __init__(self, capacity: int = S.BACKPACK_CAPACITY):
        self.items: dict[str, int] = {}
        self.capacity = capacity

    def count(self, key: str | None = None) -> int:
        if key is not None:
            return self.items.get(key, 0)
        return sum(self.items.values())

    @property
    def free(self) -> int:
        return max(0, self.capacity - self.count())

    def add(self, key: str, qty: int = 1) -> int:
        """Añade hasta llenar la capacidad; devuelve cuántas unidades caben."""
        if key not in MINERALS or qty <= 0:
            return 0
        n = min(qty, self.free)
        if n > 0:
            self.items[key] = self.items.get(key, 0) + n
        return n

    def remove(self, key: str, qty: int = 1) -> int:
        have = self.items.get(key, 0)
        n = min(have, max(0, qty))
        if n:
            left = have - n
            if left:
                self.items[key] = left
            else:
                del self.items[key]
        return n

    def value(self) -> int:
        return sum(MINERALS[k].value * q for k, q in self.items.items())

    def sorted_items(self) -> list[tuple[Mineral, int]]:
        return sorted(((MINERALS[k], q) for k, q in self.items.items()), key=lambda t: (-t[0].rarity, t[0].name))

    def to_dict(self) -> dict:
        return dict(self.items)

    def load(self, data: dict) -> None:
        self.items = {k: int(v) for k, v in data.items() if k in MINERALS and int(v) > 0}


# ---------------------------------------------------------------------------
# Perfil del jugador: créditos, inventario y naves
# ---------------------------------------------------------------------------
@dataclass
class Profile:
    credits: int = S.START_CREDITS
    inventory: Inventory = field(default_factory=Inventory)
    owned_ships: list = field(default_factory=lambda: [S.STARTER_SHIP])
    active_ship: str = S.STARTER_SHIP
    earned: int = 0
    sold: int = 0
    collected: int = 0
    upgrades: dict = field(default_factory=dict)   # {clave de mejora: nivel} (upgrades.py)
    cells: int = 0                                  # celdas de energía (items.py)
    slots: object = field(default_factory=lambda: _new_slots())   # barra rápida + rejilla (items.Slots)

    def update_capacity(self, ship_cargo: int) -> None:
        self.inventory.capacity = S.BACKPACK_CAPACITY + int(ship_cargo)

    def to_dict(self) -> dict:
        return {"credits": self.credits, "inventory": self.inventory.to_dict(), "owned_ships": list(self.owned_ships),
                "active_ship": self.active_ship, "earned": self.earned, "sold": self.sold,
                "collected": self.collected, "upgrades": dict(self.upgrades), "cells": self.cells,
                "slots": self.slots.to_dict()}

    @classmethod
    def from_dict(cls, data: dict, ship_keys) -> "Profile":
        p = cls()
        p.credits = max(0, int(data.get("credits", p.credits)))
        p.inventory.load(data.get("inventory", {}))
        owned = [k for k in data.get("owned_ships", []) if k in ship_keys]
        if S.STARTER_SHIP not in owned:
            owned.insert(0, S.STARTER_SHIP)
        p.owned_ships = owned
        act = data.get("active_ship", S.STARTER_SHIP)
        p.active_ship = act if act in owned else S.STARTER_SHIP
        p.earned = int(data.get("earned", 0))
        p.sold = int(data.get("sold", 0))
        p.collected = int(data.get("collected", 0))
        from upgrades import clean_levels
        p.upgrades = clean_levels(data.get("upgrades", {}))
        from items import CELL_MAX, Slots
        try:
            p.cells = max(0, min(CELL_MAX, int(data.get("cells", 0))))
        except (TypeError, ValueError):
            p.cells = 0
        p.slots = Slots.from_dict(data.get("slots"))
        p.slots.sync(p)
        return p


def _new_slots():
    from items import Slots
    return Slots()


# ---------------------------------------------------------------------------
# Mercado
# ---------------------------------------------------------------------------
def sell_price(key: str, station) -> int:
    m = MINERALS[key]
    mult = station.demand.get(key, 1.0) if station is not None else 1.0
    return max(1, int(round(m.value * mult)))


def sell(profile: Profile, key: str, qty: int, station) -> int:
    """Vende qty unidades (o las que haya); devuelve los créditos obtenidos."""
    n = profile.inventory.remove(key, qty)
    if n <= 0:
        return 0
    gain = n * sell_price(key, station)
    profile.credits += gain
    profile.earned += gain
    profile.sold += n
    return gain


def sell_all(profile: Profile, station) -> int:
    total = 0
    for key in list(profile.inventory.items):
        total += sell(profile, key, profile.inventory.count(key), station)
    return total


def buy_ship(profile: Profile, design) -> str:
    """Compra una nave. Devuelve "ok", "owned" o "funds"."""
    if design.key in profile.owned_ships:
        return "owned"
    if profile.credits < design.price:
        return "funds"
    profile.credits -= design.price
    profile.owned_ships.append(design.key)
    return "ok"


def set_active_ship(profile: Profile, key: str) -> bool:
    if key not in profile.owned_ships:
        return False
    profile.active_ship = key
    return True
