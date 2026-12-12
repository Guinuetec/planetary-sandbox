"""Estado de la partida que no es del perfil: dónde está la nave y el robot, y qué se ha descubierto.

Se guarda dentro de cada ranura de partida (``saveslots.py``) o, sin ranura, en
``savegame.json`` (junto a ``profile.json``). Además de la nave y el robot guarda
(etapa 17) la batería y la integridad, el cable tendido, los yacimientos agotados
y los fragmentos recogidos, las visitas y ventas en cada estación y el tiempo del mundo. Solo se guardan lugares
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
    w = game.world
    data["robot"] = {"battery": round(float(p.battery.charge), 3), "hp": round(float(p.health.hp), 3)}
    data["world"] = {
        "time": round(float(w.time), 3),
        "resources": {pl.name: [[i, round(float(r.respawn), 2)] for i, r in enumerate(pl.resources) if r.collected]
                      for pl in w.planets if any(r.collected for r in getattr(pl, "resources", ()))},
        "shards": [i for i, sh_ in enumerate(w.shards) if sh_.collected],
    }
    data["stations"] = {k: dict(v) for k, v in getattr(game, "station_log", {}).items()}
    t = p.tether
    if t.connected and not game.boarded and t.socket in w.chargers:
        data["tether"] = {"socket": w.chargers.index(t.socket), "u": round(float(t.u), 6),
                          "deployed": round(float(t.deployed), 3)}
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
    _restore_extra(game, data, done)
    return done


def _num(v, lo, hi):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return min(hi, max(lo, v)) if math.isfinite(v) else None


def _restore_extra(game, data: dict, done: dict) -> None:
    w = game.world
    p = game.player
    robot = data.get("robot")
    if isinstance(robot, dict):
        b = _num(robot.get("battery"), 0.0, p.battery.capacity)
        if b is not None:
            p.battery.charge = b
        hp = _num(robot.get("hp"), 1.0, p.health.max_hp)
        if hp is not None:
            p.health.hp = hp
        done["robot"] = True
    world = data.get("world")
    if isinstance(world, dict):
        t = _num(world.get("time"), 0.0, 1e9)
        if t is not None:
            w.time = t
        res = world.get("resources")
        if isinstance(res, dict):
            for name, entries in res.items():
                pl = w.by_name.get(name)
                if pl is None or not isinstance(entries, list):
                    continue
                for e in entries:
                    if (isinstance(e, list) and len(e) == 2 and isinstance(e[0], int)
                            and 0 <= e[0] < len(pl.resources)):
                        left = _num(e[1], 0.0, 1e6)
                        if left:
                            pl.resources[e[0]].collected = True
                            pl.resources[e[0]].respawn = left
        shards = world.get("shards")
        if isinstance(shards, list):
            for i in shards:
                if isinstance(i, int) and 0 <= i < len(w.shards):
                    w.shards[i].collected = True
    st = data.get("stations")
    if isinstance(st, dict) and hasattr(game, "station_log"):
        names = {s.name for s in w.stations} | {s.name for s in w.sky_stations}
        for name, v in st.items():
            if name in names and isinstance(v, dict):
                game.station_log[name] = {k: int(_num(v.get(k), 0, 1e12) or 0) for k in ("visits", "sold")}
    teth = data.get("tether")
    if isinstance(teth, dict) and done["player"] and not game.boarded:
        i = teth.get("socket")
        if isinstance(i, int) and 0 <= i < len(w.chargers):
            ch = w.chargers[i]
            u = _num(teth.get("u"), -1e4, 1e4)
            dep = _num(teth.get("deployed"), 0.0, p.tether.max_length)
            if ch.planet is p.planet and u is not None and dep is not None:
                from tether import wrap_angle
                import settings as S
                t = p.tether
                t.connect(ch, p)
                t.u = u + wrap_angle(p.local_angle - u)        # conserva las vueltas al planeta
                if abs(t.u - t.u0) * ch.planet.radius > t.max_length * 1.2:
                    t.disconnect("away")
                    t.stow()
                    t.pop_events()
                    return
                t.deployed = min(t.max_length, max(dep, t.path_length))
                t.connect_t = S.CABLE_CONNECT_TIME
                ch.in_use = True
                done["tether"] = True
