"""Etapa 17: partidas en varias ranuras, con formato versionado.

Cada ranura es un archivo ``saves/slot_N.json`` dentro de la carpeta de
configuración (``storage.config_dir``):

    {"version": 1,
     "meta":    {nombre, creada, guardada, planeta, tiempo jugado, semilla, créditos},
     "profile": Profile.to_dict()       (créditos, minerales, naves, mejoras, barra rápida...),
     "game":    savegame.snapshot()      (nave, robot, cable, mundo, estaciones...)}

* Un archivo que no se puede leer o al que le faltan partes es una ranura **dañada**:
  se muestra como tal, no se carga ni se sobrescribe sin confirmar, y solo se borra
  si el jugador lo pide.
* Una ranura de una **versión más nueva** del juego no se carga (no se sabe leer).
* Las versiones antiguas pasan por ``MIGRATIONS`` hasta la actual.
* La partida guardada antes de existir las ranuras (``profile.json`` +
  ``savegame.json``) se copia una vez a la primera ranura libre; esos archivos no se tocan.
"""
from __future__ import annotations

import json
import math
import os
import time
from dataclasses import dataclass, field

import storage

VERSION = 1
N_SLOTS = 6
DIR = "saves"
INDEX = os.path.join(DIR, "index.json")
DEFAULT_SEED = 2024        # la semilla del mundo actual (World(seed=2024)); preparado para elegirla


def file_name(i: int) -> str:
    return os.path.join(DIR, f"slot_{i}.json")


@dataclass
class SlotInfo:
    index: int
    status: str                      # "empty", "ok", "corrupt" o "newer"
    meta: dict = field(default_factory=dict)

    @property
    def loadable(self) -> bool:
        return self.status == "ok"

    @property
    def name(self) -> str:
        return str(self.meta.get("name") or f"PARTIDA {self.index}")


# Migraciones: versión -> función que convierte los datos a la versión siguiente.
MIGRATIONS: dict = {}


def _read_raw(i: int):
    """(estado, datos). Distingue vacía, dañada y más nueva."""
    p = storage.path(file_name(i))
    if not os.path.exists(p):
        return "empty", None
    try:
        with open(p, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return "corrupt", None
    if not isinstance(data, dict) or not isinstance(data.get("version"), int):
        return "corrupt", None
    v = data["version"]
    if v > VERSION:
        return "newer", data
    while v < VERSION:
        fn = MIGRATIONS.get(v)
        if fn is None:
            return "corrupt", None
        try:
            data = fn(data)
        except Exception:            # noqa: BLE001 - una migración rota deja la ranura como dañada
            return "corrupt", None
        v += 1
        data["version"] = v
    if not isinstance(data.get("profile"), dict) or not isinstance(data.get("game"), dict):
        return "corrupt", None
    if not isinstance(data.get("meta"), dict):
        data["meta"] = {}
    return "ok", data


def _clean_meta(meta) -> dict:
    meta = meta if isinstance(meta, dict) else {}
    out = {"name": str(meta.get("name", ""))[:24]}
    for k in ("created", "saved", "playtime"):
        v = meta.get(k)
        out[k] = float(v) if isinstance(v, (int, float)) and math.isfinite(v) and v >= 0 else 0.0
    out["planet"] = str(meta.get("planet", ""))[:24]
    out["seed"] = meta.get("seed") if isinstance(meta.get("seed"), int) else DEFAULT_SEED
    out["credits"] = meta.get("credits") if isinstance(meta.get("credits"), int) else 0
    return out


def info(i: int) -> SlotInfo:
    status, data = _read_raw(i)
    meta = _clean_meta(data.get("meta")) if data else {}
    return SlotInfo(i, status, meta)


def list_slots() -> list[SlotInfo]:
    return [info(i) for i in range(1, N_SLOTS + 1)]


def read(i: int) -> dict | None:
    """Datos de la ranura listos para cargar, o None si no se puede."""
    status, data = _read_raw(i)
    if status != "ok":
        return None
    data["meta"] = _clean_meta(data["meta"])
    return data


def write(i: int, data: dict) -> bool:
    if not 1 <= i <= N_SLOTS:
        return False
    return storage.save_json(file_name(i), data)


def delete(i: int) -> bool:
    try:
        os.remove(storage.path(file_name(i)))
        return True
    except OSError:
        return False


def first_free() -> int | None:
    for s in list_slots():
        if s.status == "empty":
            return s.index
    return None


def latest() -> SlotInfo | None:
    ok = [s for s in list_slots() if s.loadable]
    return max(ok, key=lambda s: s.meta.get("saved", 0.0)) if ok else None


def new_meta(name: str, seed: int = DEFAULT_SEED) -> dict:
    now = time.time()
    return {"name": name[:24], "created": now, "saved": now, "playtime": 0.0, "planet": "", "seed": seed,
            "credits": 0}


def build(game) -> dict:
    """Todo lo que se guarda de una partida en marcha."""
    import savegame
    p = game.player
    planet = p.planet or game.ship.planet
    meta = dict(game.slot_meta)
    meta.update(saved=time.time(), playtime=round(game.playtime, 2), credits=game.profile.credits,
                planet=planet.name if planet is not None else "ESPACIO")
    return {"version": VERSION, "meta": meta, "profile": game.profile.to_dict(), "game": savegame.snapshot(game)}


def import_legacy() -> int | None:
    """Copia una vez la partida anterior a las ranuras (sin borrar los archivos viejos)."""
    idx = storage.load_json(INDEX)
    if idx.get("legacy_imported"):
        return None
    prof = storage.load_json("profile.json")
    game = storage.load_json("savegame.json")
    slot = None
    if prof or game:
        slot = first_free()
        if slot is not None:
            meta = new_meta("PARTIDA ANTERIOR")
            meta["credits"] = prof.get("credits", 0) if isinstance(prof.get("credits"), int) else 0
            sh = game.get("ship") if isinstance(game.get("ship"), dict) else {}
            meta["planet"] = str(sh.get("body", ""))
            write(slot, {"version": VERSION, "meta": meta, "profile": prof, "game": game})
    idx["legacy_imported"] = True
    storage.save_json(INDEX, idx)
    return slot


def format_playtime(s: float) -> str:
    s = int(s)
    h, m = divmod(s // 60, 60)
    return f"{h}H {m:02d}MIN" if h else f"{m}MIN {s % 60:02d}S"


def format_date(t: float) -> str:
    if not t:
        return "-"
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(t))
