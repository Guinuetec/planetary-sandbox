"""Física orbital: gravitación newtoniana entre cuerpos celestes y rocas.

* Cada cuerpo atrae con  a = G·M / (r² + ε²)  hacia su centro, multiplicado
  por un factor de "esfera de influencia" (SOI) que vale 1 dentro de
  soi_inner y cae suavemente a 0 en soi_outer. Dentro de la SOI la gravedad
  es newtoniana pura (órbitas de Kepler: circulares, elípticas, de escape);
  el corte lejano mantiene estable un sistema compacto y jugable.
* Los cuerpos interactúan entre sí (lunas <-> planetas, lunas <-> lunas).
  Un cuerpo "fijo" (anchored) atrae pero no se mueve: es el caso por
  defecto de los cinco planetas principales. Con fixed=False también se
  mueven (se prueba en los tests).
* Integración: leapfrog kick-drift-kick (simpléctico, de segundo orden), con
  paso configurable (settings.ORBIT_DT). Las rocas se integran en el mismo
  paso que los cuerpos, de forma vectorizada con NumPy.
* Choques entre cuerpos: colisión inelástica con corrección de penetración
  y conservación del momento.

Las rocas son partículas de prueba (masa despreciable): sienten la gravedad
pero no perturban a los cuerpos.
"""
from __future__ import annotations

import math

import numpy as np

import settings as S


class OrbitalSystem:
    def __init__(self, bodies, G: float = S.ORBITAL_G, softening: float = S.ORBIT_SOFTENING):
        self.bodies = bodies
        self.n = len(bodies)
        self.G = G
        self.eps2 = softening * softening
        self.pos = np.array([[b.center.x, b.center.y] for b in bodies], dtype=np.float64)
        self.vel = np.array([[b.velocity.x, b.velocity.y] for b in bodies], dtype=np.float64)
        self.mass = np.array([b.mass for b in bodies], dtype=np.float64)
        self.gm = self.G * self.mass
        self.fixed = np.array([b.fixed for b in bodies], dtype=bool)
        self.soi_in = np.array([b.soi_inner for b in bodies], dtype=np.float64)
        self.soi_out = np.array([b.soi_outer for b in bodies], dtype=np.float64)
        self.soi_span = np.maximum(self.soi_out - self.soi_in, 1e-6)
        self.radius = np.array([b.collision_radius for b in bodies], dtype=np.float64)
        self.rmax = np.array([b.max_radius for b in bodies], dtype=np.float64)
        self.inv_mass = np.where(self.fixed, 0.0, 1.0 / np.maximum(self.mass, 1e-9))
        self.acc = self.body_acc(self.pos)
        self.time = 0.0
        self.collision_events: list[tuple] = []
        self._pair_i, self._pair_j = np.triu_indices(self.n, 1)

    # ------------------------------------------------------------------
    # Campo gravitatorio
    # ------------------------------------------------------------------
    def _taper(self, r: np.ndarray) -> np.ndarray:
        t = np.clip((r - self.soi_in) / self.soi_span, 0.0, 1.0)
        return 1.0 - t * t * (3.0 - 2.0 * t)

    def field(self, points: np.ndarray, body_pos: np.ndarray | None = None) -> np.ndarray:
        """Aceleración gravitatoria (K,2) en K puntos debida a todos los cuerpos."""
        bp = self.pos if body_pos is None else body_pos
        d = bp[None, :, :] - points[:, None, :]                 # (K, N, 2)
        r2 = d[..., 0] * d[..., 0] + d[..., 1] * d[..., 1]
        r = np.sqrt(r2)
        f = self.gm / (r2 + self.eps2) * self._taper(r) / np.maximum(r, 1e-9)
        return np.einsum("kn,knc->kc", f, d)

    def body_acc(self, pos: np.ndarray) -> np.ndarray:
        d = pos[None, :, :] - pos[:, None, :]                   # d[i, j] = pos_j - pos_i
        r2 = d[..., 0] * d[..., 0] + d[..., 1] * d[..., 1]
        r = np.sqrt(r2)
        f = self.gm[None, :] / (r2 + self.eps2) * self._taper(r) / np.maximum(r, 1e-9)
        np.fill_diagonal(f, 0.0)
        acc = np.einsum("ij,ijc->ic", f, d)
        acc[self.fixed] = 0.0
        return acc

    def dominant_body(self, point) -> int:
        """Índice del cuerpo que más atrae en un punto (para clasificar órbitas)."""
        p = np.asarray(point, dtype=np.float64)
        d = self.pos - p
        r2 = (d * d).sum(1)
        r = np.sqrt(r2)
        a = self.gm / (r2 + self.eps2) * self._taper(r)
        return int(np.argmax(a))

    # ------------------------------------------------------------------
    # Integración
    # ------------------------------------------------------------------
    def step(self, dt: float, rocks=None) -> None:
        """Avanza dt con sub-pasos leapfrog de como mucho ORBIT_DT."""
        n_sub = max(1, int(math.ceil(dt / S.ORBIT_DT - 1e-9)))
        h = dt / n_sub
        for _ in range(n_sub):
            self._leapfrog(h, rocks)

    def _leapfrog(self, h: float, rocks) -> None:
        half = 0.5 * h
        self.vel += self.acc * half
        idx = None
        if rocks is not None:
            idx = rocks.flying_indices()
            if idx.size:
                rocks.vel[idx] += rocks.acc[idx] * half
                rocks.pos[idx] += rocks.vel[idx] * h
        self.pos += self.vel * h
        self.acc = self.body_acc(self.pos)
        self.vel += self.acc * half
        if idx is not None and idx.size:
            a = self.field(rocks.pos[idx])
            rocks.acc[idx] = a
            rocks.vel[idx] += a * half
        self.time += h
        self._resolve_collisions()
        self._sync()

    def _resolve_collisions(self) -> None:
        i, j = self._pair_i, self._pair_j
        d = self.pos[j] - self.pos[i]
        dist = np.sqrt((d * d).sum(1))
        hit = dist < (self.radius[i] + self.radius[j])
        if not hit.any():
            return
        for k in np.flatnonzero(hit):
            a, b = int(i[k]), int(j[k])
            wa, wb = self.inv_mass[a], self.inv_mass[b]
            if wa + wb == 0.0:
                continue
            dd = float(dist[k]) or 1e-6
            n = d[k] / dd
            overlap = self.radius[a] + self.radius[b] - dd
            self.pos[a] -= n * overlap * wa / (wa + wb)
            self.pos[b] += n * overlap * wb / (wa + wb)
            vn = float(np.dot(self.vel[b] - self.vel[a], n))
            if vn < 0.0:
                jimp = -(1.0 + S.BODY_RESTITUTION) * vn / (wa + wb)
                self.vel[a] -= n * jimp * wa
                self.vel[b] += n * jimp * wb
                if -vn > 5.0:
                    self.collision_events.append((a, b, -vn, (self.pos[a] + n * self.radius[a]).copy()))

    def _sync(self) -> None:
        for k, b in enumerate(self.bodies):
            if not self.fixed[k]:
                b.center.update(self.pos[k, 0], self.pos[k, 1])
                b.velocity.update(self.vel[k, 0], self.vel[k, 1])

    # ------------------------------------------------------------------
    # Energía / momento (diagnóstico y pruebas)
    # ------------------------------------------------------------------
    def momentum(self) -> np.ndarray:
        m = np.where(self.fixed, 0.0, self.mass)
        return (self.vel * m[:, None]).sum(0)

    # ------------------------------------------------------------------
    # Predicción
    # ------------------------------------------------------------------
    def future_bodies(self, steps: int, dt: float) -> np.ndarray:
        """Posiciones futuras de los cuerpos (steps+1, N, 2) sin rocas."""
        pos = self.pos.copy()
        vel = self.vel.copy()
        acc = self.acc.copy()
        out = np.empty((steps + 1, self.n, 2))
        out[0] = pos
        for s in range(1, steps + 1):
            vel += acc * (0.5 * dt)
            pos += vel * dt
            acc = self.body_acc(pos)
            vel += acc * (0.5 * dt)
            out[s] = pos
        return out


# --------------------------------------------------------------------------
# Elementos orbitales (para clasificar y dibujar órbitas)
# --------------------------------------------------------------------------
def orbital_elements(rel_pos, rel_vel, mu: float) -> dict:
    """Elementos de la cónica osculadora respecto a un cuerpo de parámetro mu=G·M."""
    rx, ry = float(rel_pos[0]), float(rel_pos[1])
    vx, vy = float(rel_vel[0]), float(rel_vel[1])
    r = math.hypot(rx, ry)
    v2 = vx * vx + vy * vy
    h = rx * vy - ry * vx
    rv = rx * vx + ry * vy
    ex = ((v2 - mu / r) * rx - rv * vx) / mu
    ey = ((v2 - mu / r) * ry - rv * vy) / mu
    e = math.hypot(ex, ey)
    energy = 0.5 * v2 - mu / r
    p = h * h / mu
    periapsis = p / (1.0 + e)
    apoapsis = p / (1.0 - e) if e < 1.0 else math.inf
    a = -mu / (2.0 * energy) if energy < 0 else math.inf
    period = math.tau * math.sqrt(a ** 3 / mu) if a != math.inf else math.inf
    return {"e": e, "energy": energy, "p": p, "periapsis": periapsis, "apoapsis": apoapsis,
            "a": a, "period": period, "omega": math.atan2(ey, ex), "h": h, "r": r}


def conic_points(el: dict, center, max_r: float, n: int = 96) -> list[tuple[float, float]]:
    """Puntos de la cónica (elipse o rama de hipérbola) hasta max_r del foco."""
    e, p, w = el["e"], el["p"], el["omega"]
    if p <= 0:
        return []
    cx, cy = float(center[0]), float(center[1])
    if e < 1.0:
        nu_lo, nu_hi = -math.pi, math.pi
    else:
        lim = math.acos(-1.0 / e) * 0.995
        nu_lo, nu_hi = -lim, lim
    pts = []
    for k in range(n + 1):
        nu = nu_lo + (nu_hi - nu_lo) * k / n
        den = 1.0 + e * math.cos(nu)
        if den <= 1e-6:
            continue
        rr = p / den
        if rr > max_r:
            if pts and pts[-1] is not None:
                pts.append(None)    # corte de segmento
            continue
        a = w + nu
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    return pts
