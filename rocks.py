"""Rocas lanzables: objetos físicos que sienten la gravedad de todos los cuerpos.

Se guardan en arrays NumPy de capacidad fija (settings.MAX_ROCKS), sin crear
objetos por roca, y se integran en el mismo paso leapfrog que los cuerpos
celestes (OrbitalSystem.step). Aquí se resuelven después del paso:

* choques con el terreno (posarse o romperse según la velocidad de impacto),
* lagos de lava (se funden), agua y atmósferas (rozamiento: permite la
  captura por frenado atmosférico) y gigantes gaseosos (se hunden),
* escape del sistema y captura gravitatoria (paso de órbita abierta a
  cerrada alrededor de un cuerpo).
"""
from __future__ import annotations

import math

import numpy as np

import settings as S
from orbital import orbital_elements

FREE, FLYING, RESTING = 0, 1, 2


class RockSystem:
    def __init__(self, capacity: int = S.MAX_ROCKS):
        self.capacity = capacity
        self.pos = np.zeros((capacity, 2))
        self.vel = np.zeros((capacity, 2))
        self.acc = np.zeros((capacity, 2))
        self.state = np.zeros(capacity, dtype=np.int8)
        self.body = np.full(capacity, -1, dtype=np.int32)
        self.angle = np.zeros(capacity)            # ángulo local cuando está posada
        self.birth = np.zeros(capacity, dtype=np.int64)
        self.rest_time = np.zeros(capacity)
        self.size = np.ones(capacity)
        self.rot = np.zeros(capacity)              # rotación visual
        self.rot_speed = np.zeros(capacity)
        self.in_liquid = np.zeros(capacity, dtype=bool)
        self.bound_to = np.full(capacity, -1, dtype=np.int32)   # cuerpo al que está ligada (órbita)
        self.was_unbound = np.zeros(capacity, dtype=bool)
        self.status = [""] * capacity
        self.counter = 0
        self.last = -1
        self.events: list[tuple] = []
        self.stats = {"thrown": 0, "landed": 0, "shattered": 0, "escaped": 0, "melted": 0,
                      "sunk": 0, "captured": 0, "orbits": 0}
        self._class_timer = 0.0
        self._rng = np.random.default_rng(5)

    # ------------------------------------------------------------------
    def flying_indices(self) -> np.ndarray:
        return np.flatnonzero(self.state == FLYING)

    def count(self, state=None) -> int:
        if state is None:
            return int((self.state != FREE).sum())
        return int((self.state == state).sum())

    def spawn(self, pos, vel, orbits) -> int:
        free = np.flatnonzero(self.state == FREE)
        if free.size:
            k = int(free[0])
        else:
            resting = np.flatnonzero(self.state == RESTING)
            pool = resting if resting.size else np.arange(self.capacity)
            k = int(pool[np.argmin(self.birth[pool])])
        self.counter += 1
        self.pos[k] = pos
        self.vel[k] = vel
        self.acc[k] = orbits.field(self.pos[k:k + 1])[0]
        self.state[k] = FLYING
        self.body[k] = -1
        self.birth[k] = self.counter
        self.rest_time[k] = 0.0
        self.size[k] = self._rng.uniform(1.6, 2.6)
        self.rot[k] = self._rng.uniform(0, math.tau)
        self.rot_speed[k] = self._rng.uniform(-6, 6)
        self.in_liquid[k] = False
        self.bound_to[k] = -1
        self.was_unbound[k] = False
        self.status[k] = "EN VUELO"
        self.last = k
        self.stats["thrown"] += 1
        return k

    def remove(self, k: int) -> None:
        self.state[k] = FREE
        self.body[k] = -1

    # ------------------------------------------------------------------
    def post_step(self, dt: float, planets, orbits) -> None:
        """Choques, rozamiento, escape y rocas posadas (tras el paso orbital)."""
        idx = self.flying_indices()
        if idx.size:
            self.rot[idx] += self.rot_speed[idx] * dt
            P = self.pos[idx]
            d = orbits.pos[None, :, :] - P[:, None, :]
            dist = np.sqrt((d * d).sum(-1))                      # (K, N)

            # Atmósferas: rozamiento relativo al cuerpo (frenado y captura).
            for j, b in enumerate(planets):
                if b.atm_density <= 0.0:
                    continue
                alt = dist[:, j] - b.mean_radius
                m = alt < b.atm_height
                if not m.any():
                    continue
                rho = np.exp(-np.maximum(alt[m], 0.0) / (b.atm_height * 0.35))
                k_ids = idx[m]
                bv = orbits.vel[j]
                rel = self.vel[k_ids] - bv
                self.vel[k_ids] = bv + rel * np.exp(-b.atm_density * rho * dt)[:, None]

            # Choques con el terreno, líquidos y gigantes gaseosos.
            cand_k, cand_j = np.nonzero(dist < orbits.rmax[None, :] + 3.0)
            for ck, cj in zip(cand_k.tolist(), cand_j.tolist()):
                k = int(idx[ck])
                if self.state[k] != FLYING:
                    continue
                self._contact(k, planets[cj], cj, float(dist[ck, cj]), dt)

            # Escape del sistema.
            far = np.flatnonzero((np.abs(self.pos[idx]) > S.SYSTEM_RADIUS).any(1))
            for f in far:
                k = int(idx[f])
                self.stats["escaped"] += 1
                self.events.append(("escape", self.pos[k].copy(), None, 0.0))
                self.remove(k)

        # Rocas posadas: viajan con su cuerpo.
        for k in np.flatnonzero(self.state == RESTING).tolist():
            b = planets[int(self.body[k])]
            p = b.surface_point(float(self.angle[k]), self.size[k] * 0.6)
            self.pos[k] = (p.x, p.y)
            sv = b.surface_velocity(p)
            self.vel[k] = (sv.x, sv.y)
            self.rest_time[k] += dt
            if self.rest_time[k] > S.ROCK_REST_LIFETIME:
                self.remove(k)

        self._class_timer -= dt
        if self._class_timer <= 0.0:
            self._class_timer = 0.2
            self._classify(planets, orbits)

    def _contact(self, k: int, b, j: int, dist: float, dt: float) -> None:
        px, py = self.pos[k]
        la = math.atan2(py - b.center.y, px - b.center.x) - b.spin_angle
        h = b.height_at(la)
        level, liquid = b.liquid_at(la)
        if liquid and dist < level:
            if liquid == 2:
                self.stats["melted"] += 1
                self.events.append(("melt", self.pos[k].copy(), j, 0.0))
                self.remove(k)
                return
            if not self.in_liquid[k]:
                self.in_liquid[k] = True
                self.events.append(("splash", self.pos[k].copy(), j, 0.0))
            bv = np.array((b.velocity.x, b.velocity.y))
            self.vel[k] = bv + (self.vel[k] - bv) * math.exp(-3.0 * dt)
        if dist > h + self.size[k] * 0.5:
            return
        from pygame.math import Vector2
        sv = b.surface_velocity(Vector2(px, py))
        rel = self.vel[k] - (sv.x, sv.y)
        speed = float(math.hypot(rel[0], rel[1]))
        if b.kind == "star":
            self.stats["melted"] += 1
            self.events.append(("vapor", self.pos[k].copy(), j, speed))
            self.remove(k)
        elif b.kind == "gas":
            self.stats["sunk"] += 1
            self.events.append(("sink", self.pos[k].copy(), j, speed))
            self.remove(k)
        elif speed > S.ROCK_SHATTER_SPEED:
            self.stats["shattered"] += 1
            self.events.append(("shatter", self.pos[k].copy(), j, speed))
            self.remove(k)
        else:
            self.state[k] = RESTING
            self.body[k] = j
            self.angle[k] = la % math.tau
            self.rest_time[k] = 0.0
            self.status[k] = "POSADA EN " + b.name
            self.stats["landed"] += 1
            self.events.append(("land", self.pos[k].copy(), j, speed))

    def _classify(self, planets, orbits) -> None:
        """Estado orbital de cada roca respecto al cuerpo dominante."""
        for k in self.flying_indices().tolist():
            j = orbits.dominant_body(self.pos[k])
            b = planets[j]
            rel_p = self.pos[k] - orbits.pos[j]
            rel_v = self.vel[k] - orbits.vel[j]
            el = orbital_elements(rel_p, rel_v, b.mu)
            if el["energy"] < 0.0 and el["apoapsis"] < b.soi_outer:
                if el["periapsis"] > b.max_radius + 1.0:
                    self.status[k] = f"EN ÓRBITA DE {b.name}"
                    if self.bound_to[k] != j:
                        # Captura: estaba libre (escapando) o ligada a otro cuerpo.
                        if self.was_unbound[k] or self.bound_to[k] != -1:
                            self.events.append(("capture", self.pos[k].copy(), j, el["e"]))
                            self.stats["captured"] += 1
                        else:
                            self.events.append(("orbit", self.pos[k].copy(), j, el["e"]))
                            self.stats["orbits"] += 1
                        self.bound_to[k] = j
                else:
                    self.status[k] = f"CAÍDA HACIA {b.name}"
                    self.bound_to[k] = -1
            else:
                self.status[k] = f"ESCAPANDO DE {b.name}"
                self.bound_to[k] = -1
                self.was_unbound[k] = True


# --------------------------------------------------------------------------
# Predicción de trayectorias (apuntado y visualización)
# --------------------------------------------------------------------------
class Predictor:
    """Predice la trayectoria de una roca teniendo en cuenta el movimiento futuro
    de los cuerpos (que se cachea y se reutiliza entre predicciones)."""

    def __init__(self, steps: int = S.PREDICT_STEPS, dt: float = S.PREDICT_DT):
        self.steps = steps
        self.dt = dt
        self._future = None
        self._t0 = -1e9

    def _bodies(self, orbits):
        if self._future is None or orbits.time - self._t0 > 0.5:
            self._future = orbits.future_bodies(self.steps + int(0.6 / self.dt) + 2, self.dt)
            self._t0 = orbits.time
        off = int(round((orbits.time - self._t0) / self.dt))
        return self._future, off

    def predict(self, pos, vel, orbits, planets, steps: int | None = None) -> dict:
        steps = self.steps if steps is None else steps
        F, off = self._bodies(orbits)
        dt = self.dt
        p = np.array(pos, dtype=np.float64).reshape(1, 2)
        v = np.array(vel, dtype=np.float64).reshape(1, 2)
        a = orbits.field(p, F[off])
        n = orbits.n
        pts = np.empty((steps + 1, 2))
        pts[0] = p[0]
        best = np.full(n, np.inf)
        best_pt = np.zeros((n, 2))
        impact = None
        last = steps
        drag_bodies = [(j, b) for j, b in enumerate(planets) if b.atm_density > 0]
        for s in range(steps):
            v += a * (0.5 * dt)
            p += v * dt
            bp = F[min(off + s + 1, len(F) - 1)]
            a = orbits.field(p, bp)
            v += a * (0.5 * dt)
            dvec = bp - p[0]
            dist = np.sqrt((dvec * dvec).sum(1))
            for j, b in drag_bodies:
                alt = dist[j] - b.mean_radius
                if alt < b.atm_height:
                    rho = math.exp(-max(alt, 0.0) / (b.atm_height * 0.35))
                    bv = (F[min(off + s + 2, len(F) - 1)][j] - bp[j]) / dt
                    v[0] = bv + (v[0] - bv) * math.exp(-b.atm_density * rho * dt)
            surf = dist - orbits.radius
            closer = surf < best
            if closer.any():
                best = np.where(closer, surf, best)
                best_pt[closer] = p[0]
            pts[s + 1] = p[0]
            hits = np.flatnonzero(dist < orbits.rmax + 1.0)
            for j in hits.tolist():
                b = planets[j]
                spin = b.spin_angle + b.spin_speed * dt * (s + 1)
                la = math.atan2(p[0, 1] - bp[j, 1], p[0, 0] - bp[j, 0]) - spin
                if dist[j] <= b.height_at(la) or b.kind in ("gas", "star") and dist[j] <= b.radius:
                    impact = (j, p[0].copy())
                    break
                level, liquid = b.liquid_at(la)
                if liquid == 2 and dist[j] < level:
                    impact = (j, p[0].copy())
                    break
            if impact is not None:
                last = s + 1
                break
        return {"points": pts[:last + 1], "impact": impact, "closest": best, "closest_pt": best_pt}
