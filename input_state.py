"""Estado de entrada desacoplado de pygame (facilita pruebas y repeticiones)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class InputState:
    left: bool = False
    right: bool = False
    jump_held: bool = False
    jump_pressed: bool = False   # flanco de bajada: solo un frame
    sprint: bool = False         # SHIFT: correr
    reel: int = 0                # cable de carga: −1 recoger, +1 soltar (mantener)

    @property
    def move(self) -> int:
        return int(self.right) - int(self.left)
