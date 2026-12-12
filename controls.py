"""Acciones de juego y su asignación de teclas (reasignable desde Ajustes).

El juego nunca pregunta por una tecla concreta: pregunta por una acción
("jump", "interact"...). Bindings guarda, para cada acción, la lista de
teclas que la activan; se serializa por nombre de tecla (pygame.key.name),
así el archivo de ajustes es legible y portable entre sistemas.
"""
from __future__ import annotations

import pygame

# acción -> (etiqueta en el menú, teclas por defecto)
ACTIONS: dict[str, tuple[str, tuple[str, ...]]] = {
    "left": ("IZQUIERDA", ("a", "left")),
    "right": ("DERECHA", ("d", "right")),
    "jump": ("SALTAR / NADAR / PROPULSORES", ("space",)),
    "sprint": ("CORRER", ("left shift", "right shift")),
    "interact": ("INTERACTUAR", ("e",)),
    "inventory": ("INVENTARIO", ("i", "tab")),
    "summon": ("LLAMAR A LA NAVE", ("b",)),
    "throw": ("LANZAR ROCA (TECLADO)", ("f",)),
    "aim_up": ("APUNTAR ARRIBA", ("w", "up")),
    "aim_down": ("APUNTAR ABAJO", ("s", "down")),
    "map": ("MAPA DEL SISTEMA", ("m",)),
    "orbits": ("VISTA ORBITAL", ("o",)),
    "camera": ("CÁMARA ROTATIVA / FIJA", ("c",)),
    "fields": ("CAMPOS DE GRAVEDAD", ("g",)),
    "help": ("AYUDA", ("h",)),
    "zoom_in": ("ACERCAR", ("=", "+", "[+]")),
    "zoom_out": ("ALEJAR", ("-", "[-]")),
    "zoom_reset": ("ZOOM NORMAL", ("0",)),
    "respawn": ("VOLVER A LUGAR SEGURO", ("r",)),
    "cable_in": ("RECOGER CABLE (MANTENER)", ("q",)),
    "cable_out": ("SOLTAR CABLE (MANTENER)", ("x",)),
    "use_item": ("USAR OBJETO DE LA BARRA", ("z",)),
    "upgrades": ("ÁRBOL DE MEJORAS", ("u",)),
    "hotbar1": ("BARRA RÁPIDA 1", ("1",)),
    "hotbar2": ("BARRA RÁPIDA 2", ("2",)),
    "hotbar3": ("BARRA RÁPIDA 3", ("3",)),
    "hotbar4": ("BARRA RÁPIDA 4", ("4",)),
    "hotbar5": ("BARRA RÁPIDA 5", ("5",)),
    "perf": ("INFORMACIÓN DE RENDIMIENTO", ("f3",)),
}


def key_code(name: str) -> int | None:
    try:
        return pygame.key.key_code(name)
    except (ValueError, pygame.error):
        return None


def key_label(code: int) -> str:
    name = pygame.key.name(code) or "?"
    return name.upper()


SHORT_NAMES = {"LEFT SHIFT": "SHIFT", "RIGHT SHIFT": "SHIFT", "SPACE": "ESPACIO", "LEFT CTRL": "CTRL",
               "RIGHT CTRL": "CTRL", "LEFT ALT": "ALT", "RIGHT ALT": "ALT", "RETURN": "ENTER"}


class Bindings:
    def __init__(self, data: dict | None = None):
        self.keys: dict[str, list[int]] = {}
        self.reset()
        if data:
            self.load(data)

    def reset(self) -> None:
        self.keys = {}
        for action, (_, names) in ACTIONS.items():
            codes = [c for c in (key_code(n) for n in names) if c is not None]
            self.keys[action] = codes

    def load(self, data: dict) -> None:
        for action, names in data.items():
            if action not in ACTIONS or not isinstance(names, list):
                continue
            codes = [c for c in (key_code(str(n)) for n in names) if c is not None]
            if codes:
                self.keys[action] = codes

    def dump(self) -> dict:
        return {a: [pygame.key.name(k) for k in ks] for a, ks in self.keys.items()}

    def matches(self, action: str, key: int) -> bool:
        return key in self.keys.get(action, ())

    def action_for(self, key: int) -> str | None:
        for a, ks in self.keys.items():
            if key in ks:
                return a
        return None

    def held(self, action: str, held: set) -> bool:
        return any(k in held for k in self.keys.get(action, ()))

    def rebind(self, action: str, key: int) -> None:
        """Asigna 'key' como tecla principal de 'action' y la quita de otras acciones."""
        for a, ks in self.keys.items():
            if a != action and key in ks:
                ks.remove(key)
        rest = [k for k in self.keys.get(action, []) if k != key]
        self.keys[action] = [key] + rest[:1]

    def short(self, action: str) -> str:
        """Nombre corto de la tecla principal (textos de ayuda del HUD)."""
        lab = self.label(action, True)
        return SHORT_NAMES.get(lab, lab)

    def label(self, action: str, first: bool = False) -> str:
        ks = self.keys.get(action, [])
        if not ks:
            return "SIN TECLA"
        return key_label(ks[0]) if first else " / ".join(key_label(k) for k in ks)
