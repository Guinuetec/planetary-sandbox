"""Objetos del jugador, barra rápida (5 huecos) e inventario en rejilla (5×3).

Las cantidades no se guardan aquí: salen de la economía que ya existe
(`Profile.inventory` para los minerales, `Profile.cells` para las celdas de
energía). `Slots` solo decide **dónde** está cada objeto: los 20 huecos son
0–4 la barra rápida y 5–19 la rejilla. Cada tipo de objeto ocupa un único
hueco en el que se apilan todas sus unidades.

El robot es un objeto fijo: siempre ocupa exactamente un hueco, se puede
mover pero nunca tirar, vender ni perder (`sync` lo repone si faltara).
"""
from __future__ import annotations

from dataclasses import dataclass

from economy import MINERALS

HOTBAR = 5
GRID_COLS, GRID_ROWS = 5, 3
GRID = GRID_COLS * GRID_ROWS
N_SLOTS = HOTBAR + GRID

ROBOT = "robot"
CELL = "cell"

CELL_MAX = 5            # celdas de energía que se pueden llevar
CELL_PRICE = 60         # ¢ en cualquier estación
CELL_ENERGY = 50.0      # energía que da una celda


@dataclass(frozen=True)
class ItemDef:
    key: str
    name: str
    desc: str
    fixed: bool = False      # no se puede quitar del inventario
    usable: bool = False


SPECIAL = {
    ROBOT: ItemDef(ROBOT, "ROBOT EXPLORADOR", "TU ROBOT. NO SE PUEDE TIRAR NI VENDER. USARLO ABRE EL ÁRBOL DE MEJORAS",
                   fixed=True, usable=True),
    CELL: ItemDef(CELL, "CELDA DE ENERGÍA", f"RECARGA {int(CELL_ENERGY)} DE BATERÍA AL USARLA. "
                  f"SE COMPRA EN LAS ESTACIONES (¢{CELL_PRICE})", usable=True),
}


def known(key) -> bool:
    return isinstance(key, str) and (key in SPECIAL or key in MINERALS)


def item_name(key: str) -> str:
    if key in SPECIAL:
        return SPECIAL[key].name
    return MINERALS[key].name


def quantity(profile, key: str) -> int:
    if key == ROBOT:
        return 1
    if key == CELL:
        return int(getattr(profile, "cells", 0))
    return profile.inventory.count(key)


def is_hotbar(i: int) -> bool:
    return 0 <= i < HOTBAR


class Slots:
    def __init__(self):
        self.slots: list[str | None] = [None] * N_SLOTS
        self.slots[0] = ROBOT
        self.selected = 0                    # hueco activo de la barra rápida (0–4)

    # Consulta -----------------------------------------------------------
    def index_of(self, key: str) -> int | None:
        try:
            return self.slots.index(key)
        except ValueError:
            return None

    @property
    def hotbar(self) -> list[str | None]:
        return self.slots[:HOTBAR]

    @property
    def selected_item(self) -> str | None:
        return self.slots[self.selected]

    def select(self, i: int) -> bool:
        if not is_hotbar(i) or i == self.selected:
            return False
        self.selected = i
        return True

    # Mantenimiento -------------------------------------------------------
    def _first_free(self, order) -> int | None:
        for i in order:
            if self.slots[i] is None:
                return i
        return None

    def sync(self, profile) -> None:
        """Ajusta los huecos a lo que hay: quita lo que se acabó, coloca lo nuevo, repone el robot."""
        seen = set()
        for i, k in enumerate(self.slots):
            if not known(k) or k in seen or (k != ROBOT and quantity(profile, k) <= 0):
                self.slots[i] = None
            else:
                seen.add(k)
        if ROBOT not in seen:
            i = self._first_free(range(N_SLOTS))
            if i is None:                    # imposible con 20 huecos y 12 tipos, pero el robot manda
                i = 0
            self.slots[i] = ROBOT
        new = [CELL] if CELL not in seen and quantity(profile, CELL) > 0 else []
        new += [m.key for m, _ in profile.inventory.sorted_items() if m.key not in seen]
        for k in new:
            # Lo que se usa va a la barra rápida; los minerales, a la rejilla.
            order = (list(range(HOTBAR)) + list(range(HOTBAR, N_SLOTS)) if k == CELL
                     else list(range(HOTBAR, N_SLOTS)) + list(range(HOTBAR)))
            i = self._first_free(order)
            if i is not None:
                self.slots[i] = k

    def move(self, src: int, dst: int) -> bool:
        """Arrastrar y soltar: mueve el contenido de src a dst (intercambia si dst está ocupado)."""
        if not (0 <= src < N_SLOTS and 0 <= dst < N_SLOTS) or src == dst or self.slots[src] is None:
            return False
        self.slots[src], self.slots[dst] = self.slots[dst], self.slots[src]
        return True

    # Persistencia ---------------------------------------------------------
    def to_dict(self) -> dict:
        return {"slots": list(self.slots), "selected": self.selected}

    @classmethod
    def from_dict(cls, data) -> "Slots":
        s = cls()
        if isinstance(data, dict):
            raw = data.get("slots")
            if isinstance(raw, list):
                s.slots = [k if known(k) else None for k in raw[:N_SLOTS]] + [None] * max(0, N_SLOTS - len(raw))
            sel = data.get("selected", 0)
            s.selected = sel if isinstance(sel, int) and is_hotbar(sel) else 0
        return s


# ---------------------------------------------------------------------------
# Usar y comprar objetos
# ---------------------------------------------------------------------------
def use(game, key: str | None) -> str:
    """Usa el objeto. Devuelve qué ha pasado: 'upgrades', 'cell', 'full', 'empty', 'mineral', 'none'."""
    p = game.profile
    if key is None:
        return "none"
    if key == ROBOT:
        return "upgrades"
    if key == CELL:
        if p.cells <= 0:
            return "empty"
        b = game.player.battery
        if b.charge >= b.capacity - 0.5:
            return "full"
        b.charge = min(b.capacity, b.charge + CELL_ENERGY)
        p.cells -= 1
        return "cell"
    return "mineral"


def buy_cells(profile, qty: int = 1) -> tuple[int, str]:
    """Compra hasta qty celdas. Devuelve (compradas, motivo): 'ok', 'full' o 'credits'."""
    n = 0
    why = "ok"
    for _ in range(max(0, qty)):
        if profile.cells >= CELL_MAX:
            why = "full"
            break
        if profile.credits < CELL_PRICE:
            why = "credits"
            break
        profile.credits -= CELL_PRICE
        profile.cells += 1
        n += 1
    return n, why
