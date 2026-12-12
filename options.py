"""Ajustes del jugador (Etapa 8): gráficos, audio, juego y controles.

Se guardan en 'settings.json' (storage.py) y se aplican de verdad al juego en
marcha con Options.apply(game). Los valores desconocidos o fuera de rango del
archivo se ignoran o se recortan, así un archivo dañado nunca impide arrancar.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields

import settings as S
import storage

FILE = "settings.json"

# Densidad del cinturón: (rocas, motas de polvo)
BELT_LEVELS = ((800, 1800), (1800, 4000), (S.BELT_ROCKS, S.BELT_DUST))
FPS_CAPS = (30, 60, 144, 0)          # 0 = sin límite


@dataclass
class Options:
    # Gráficos
    scale: int = S.SCALE              # escala entera de la ventana (1..4)
    fullscreen: bool = False
    fps_cap: int = S.FPS_CAP
    show_fps: bool = True
    gas_fx: int = S.GAS_FX_QUALITY    # 0..2
    belt_density: int = 2             # 0 baja · 1 media · 2 alta
    shadows: bool = True              # sombras proyectadas por el Sol
    ambient: int = 2                  # partículas ambientales y balanceo: 0 no · 1 pocas · 2 muchas
    perf_overlay: bool = False        # información de rendimiento (F3)
    # Audio
    master: float = 0.8
    sfx: float = 0.8
    music: float = 0.55
    mute: bool = False
    # Juego
    camera_rotate: bool = True
    show_help: bool = True
    screen_shake: bool = True
    ui_anim: bool = True              # transición al abrir menús

    # ------------------------------------------------------------------
    @classmethod
    def from_dict(cls, data: dict | None) -> "Options":
        o = cls()
        if not isinstance(data, dict):
            return o
        for f in fields(cls):
            if f.name not in data:
                continue
            v, cur = data[f.name], getattr(o, f.name)
            try:
                if isinstance(cur, bool):
                    v = bool(v)
                elif isinstance(cur, int):
                    v = int(v)
                elif isinstance(cur, float):
                    v = float(v)
            except (TypeError, ValueError):
                continue
            setattr(o, f.name, v)
        o.clamp()
        return o

    def clamp(self) -> None:
        self.scale = max(1, min(4, self.scale))
        if self.fps_cap not in FPS_CAPS:
            self.fps_cap = S.FPS_CAP
        self.gas_fx = max(0, min(2, self.gas_fx))
        self.belt_density = max(0, min(len(BELT_LEVELS) - 1, self.belt_density))
        self.ambient = max(0, min(2, self.ambient))
        for k in ("master", "sfx", "music"):
            setattr(self, k, round(max(0.0, min(1.0, getattr(self, k))), 2))

    def to_dict(self) -> dict:
        return asdict(self)


def load() -> tuple[Options, dict]:
    """Devuelve (opciones, teclas guardadas)."""
    data = storage.load_json(FILE)
    controls = data.get("controls") if isinstance(data.get("controls"), dict) else {}
    return Options.from_dict(data.get("options")), controls


def save(opts: Options, bindings) -> bool:
    return storage.save_json(FILE, {"options": opts.to_dict(), "controls": bindings.dump()})
