"""Estado de la partida que no es del perfil: dónde está la nave y el robot, y qué se ha descubierto.

Se guarda en ``savegame.json`` (junto a ``profile.json``). Solo se guardan lugares
de superficie: si se guarda en pleno vuelo o dentro del gigante gaseoso, la nave
vuelve al último sitio donde se posó y el robot baja a su lado.
Los datos dañados o de otra versión del mundo se ignoran campo a campo.
"""
from __future__ import annotations

import math

VERSION = 1
FILE = "savegame.json"


def _spot(planet, angle) -> dict:
    return {"body": planet.name, "angle": round(float(angle) % math.tau, 6)}


def snapshot(game) -> dict:
    sh = game.ship
    planet, angle = (sh.planet, sh.angle) if sh.landed else sh.home
    data = {
        "version": VERSION,
        "ship": {**_spot(planet, angle), "design": sh.design.key,
                 "fuel": round(float(sh.fuel), 3), "facing": 1 if sh.facing >= 0 else -1},
        "discovered": sorted(game.world.discovered),
        "visited": sorted(game.world.visited),
    }
    p = game.player
    if game.boarded:
        data["boarded"] = True               # al cargar, el robot baja junto a la nave
    elif p.grounded and p.planet is not None and p.planet.solid and not p.in_water:
        data["player"] = _spot(p.planet, p.local_angle)
    elif game.safe_spot is not None:
        data["player"] = _spot(*game.safe_spot)
    return data


def _body(world, entry):
    """(cuerpo, ángulo) si la entrada es válida y el cuerpo tiene superficie; si no, None."""
    if not isinstance(entry, dict):
        return None
    planet = world.by_name.get(entry.get("body"))
    try:
        angle = float(entry.get("angle"))
    except (TypeError, ValueError):
        return None
    if planet is None or not planet.solid or not math.isfinite(angle):
        return None
    return planet, angle % math.tau


def restore(game, data: dict) -> dict:
    """Aplica 'data' a la partida recién creada. Devuelve qué se ha restaurado."""
    done = {"ship": False, "player": False, "discovered": 0}
    if not isinstance(data, dict) or data.get("version") != VERSION:
        return done
    w = game.world

    names = data.get("discovered")
    if isinstance(names, list):
        names = {n for n in names if isinstance(n, str)}
        for _, lm in w.landmarks:
            if lm.name in names:
                lm.discovered = True
                w.discovered.add(lm.name)
        done["discovered"] = len(w.discovered)
    visited = data.get("visited")
    if isinstance(visited, list):
        w.visited.update(n for n in visited if isinstance(n, str) and n in w.by_name)

    ship = data.get("ship")
    spot = _body(w, ship)
    # La nave guardada solo vale si sigue siendo la activa del perfil.
    if spot is not None and ship.get("design") == game.profile.active_ship:
        from ship_designs import SHIPS
        design = SHIPS[game.profile.active_ship]
        planet, angle = spot
        sh = w.add_ship(design, planet, w.dry_angle_near(planet, angle, 0.05))
        try:
            sh.fuel = min(float(design.fuel), max(0.0, float(ship.get("fuel", design.fuel))))
        except (TypeError, ValueError):
            sh.fuel = float(design.fuel)
        if not math.isfinite(sh.fuel):
            sh.fuel = float(design.fuel)
        sh.facing = -1 if ship.get("facing") == -1 else 1
        sh._place_landed()
        game.ship = sh
        game.ship_prev = sh.pos.__class__(sh.pos)
        done["ship"] = True

    if data.get("boarded") and done["ship"]:
        game.disembark()
        done["player"] = True
    else:
        spot = _body(w, data.get("player"))
        if spot is not None:
            planet, angle = spot
            ang = w.dry_angle_near(planet, angle, 0.2)
            game.player.spawn_on(planet, ang)
            game.safe_spot = (planet, ang)
            done["player"] = True
    return done
