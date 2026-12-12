"""Cable de carga largo: tendido sobre el terreno entre un punto de carga y el robot.

Modelo
------
* El cable sale de un carrete en la espalda del robot. **Tendido** (`deployed`) es lo
  que está fuera del carrete; **en reserva** es lo que queda dentro (máximo − tendido).
* Mientras está enchufado, el cable va por el suelo desde el poste hasta el robot.
  Como la superficie de un planeta es un perfil polar, ese recorrido es el arco del
  terreno entre el ángulo del poste y el del robot, con el relieve incluido (tabla de
  longitudes acumuladas por planeta). Se lleva la cuenta de las vueltas: si rodeas el
  planeta, el cable te sigue rodeándolo.
* Al caminar, el carrete suelta cable solo. Al volver sobre tus pasos queda **holgura**
  (cable tendido de más, que se dibuja ondulado); con RECOGER se guarda. SOLTAR saca
  cable de más.
* En la longitud máxima el cable retiene al robot. Si sigues tirando, la tensión se
  acumula y, pasado el aguante de la clavija (mejora de resistencia), se suelta del poste.
* Desenchufado, el cable tendido se recoge solo hacia el robot.
* Carga: tras una conexión de CABLE_CONNECT_TIME s, la energía llega a
  CABLE_CHARGE_BASE · eficiencia / (1 + tendido / conductor): cuanto más cable, más lenta.

El tramo corto que cuelga de la espalda del robot sigue siendo el cable físico de
`robot.ChargeCable`; aquí solo se decide a qué punto se engancha su extremo.
"""
from __future__ import annotations

import math

import numpy as np
from pygame.math import Vector2

import settings as S
from physics import perp, wrap_angle
from upgrades import CableStats

TAU = math.tau
TAIL = 9.0                  # cable (u) entre el punto donde toca el suelo y el robot
MAX_ALTITUDE = 420.0        # más alto que esto sobre el planeta del poste, el cable se arranca


# ---------------------------------------------------------------------------
# Longitud de arco del terreno
# ---------------------------------------------------------------------------
def _table(planet):
    t = getattr(planet, "_arc_table", None)
    if t is None:
        h = np.asarray(planet._h, dtype=float)
        n = len(h)
        th = np.arange(n) * (TAU / n)
        x, y = h * np.cos(th), h * np.sin(th)
        seg = np.hypot(np.roll(x, -1) - x, np.roll(y, -1) - y)
        cum = np.concatenate([[0.0], np.cumsum(seg)])
        t = (cum, float(cum[-1]), n)
        planet._arc_table = t
    return t


def arc_at(planet, a: float) -> float:
    """Coordenada de arco (u) del ángulo local sin envolver 'a'."""
    cum, C, n = _table(planet)
    k = math.floor(a / TAU)
    f = (a - k * TAU) / TAU * n
    i = min(int(f), n - 1)
    return k * C + cum[i] + (cum[i + 1] - cum[i]) * (f - i)


def angle_at(planet, s: float) -> float:
    """Ángulo local sin envolver de la coordenada de arco 's' (inversa de arc_at)."""
    cum, C, n = _table(planet)
    k = math.floor(s / C)
    r = s - k * C
    i = int(np.searchsorted(cum, r, side="right")) - 1
    i = max(0, min(n - 1, i))
    seg = cum[i + 1] - cum[i]
    f = (r - cum[i]) / seg if seg > 1e-12 else 0.0
    return k * TAU + (i + f) * (TAU / n)


def circumference(planet) -> float:
    return _table(planet)[1]


class _Pin:
    """Punto fijo al que se engancha el extremo del cable corto (suelo o enchufe)."""

    def __init__(self):
        self.pos = Vector2()

    def socket_pos(self) -> Vector2:
        return self.pos


class Tether:
    def __init__(self, stats: CableStats | None = None):
        self.stats = stats or CableStats()
        self.socket = None          # punto de carga enchufado
        self.planet = None          # planeta sobre el que está tendido
        self.u0 = 0.0               # ángulo (sin envolver) del extremo lejano: poste o punta suelta
        self.u = 0.0                # ángulo (sin envolver) del robot
        self.deployed = 0.0
        self.connect_t = 0.0
        self.stress = 0.0
        self.rate = 0.0             # energía/s que llega ahora mismo
        self.at_limit = False
        self.altitude = 0.0
        self.pin = _Pin()
        self.pin_is_socket = False
        self.events: list[tuple] = []

    # ------------------------------------------------------------------
    @property
    def connected(self) -> bool:
        return self.socket is not None

    @property
    def phase(self) -> str:
        if self.socket is not None:
            return "connecting" if self.connect_t < S.CABLE_CONNECT_TIME else "charging"
        return "retracting" if self.deployed > 0.5 else "idle"

    @property
    def max_length(self) -> float:
        return self.stats.max_length

    @property
    def stored(self) -> float:
        return max(0.0, self.max_length - self.deployed)

    @property
    def sign(self) -> float:
        return 1.0 if self.u >= self.u0 else -1.0

    @property
    def ground_length(self) -> float:
        """Cable apoyado en el suelo entre el extremo lejano y el robot (u)."""
        if self.planet is None:
            return 0.0
        return abs(arc_at(self.planet, self.u) - arc_at(self.planet, self.u0))

    @property
    def path_length(self) -> float:
        return self.ground_length + self.altitude

    @property
    def slack(self) -> float:
        return max(0.0, self.deployed - self.path_length)

    @property
    def tension(self) -> float:
        """0..1: fracción del aguante de la clavija ya consumida."""
        return min(1.0, self.stress / max(self.stats.tolerance, 1e-6))

    def connect_progress(self) -> float:
        return min(1.0, self.connect_t / S.CABLE_CONNECT_TIME)

    def set_stats(self, stats: CableStats) -> None:
        self.stats = stats
        self.deployed = min(self.deployed, stats.max_length)

    def pop_events(self) -> list:
        ev, self.events = self.events, []
        return ev

    # ------------------------------------------------------------------
    def _robot_angle(self, player):
        """Ángulo local del robot sobre el planeta del cable, o None si está en otro sitio."""
        p = self.planet
        if player.planet is p:
            self.altitude = 0.0
            return player.local_angle
        if player.planet is not None:
            return None                                     # posado en otro cuerpo
        alt = p.surface_distance(player.pos)
        if alt > MAX_ALTITUDE:
            return None
        self.altitude = max(0.0, alt)
        return p.local_angle_of(player.pos)

    def connect(self, socket, player) -> None:
        self.socket = socket
        self.planet = socket.planet
        self.u0 = socket.angle
        a = player.local_angle if player.planet is socket.planet else socket.planet.local_angle_of(player.pos)
        self.u = self.u0 + wrap_angle(a - self.u0)
        self.altitude = 0.0
        self.deployed = min(self.max_length, max(self.path_length, min(self.deployed, self.max_length)))
        self.connect_t = 0.0
        self.stress = 0.0
        self.rate = 0.0

    def disconnect(self, reason: str = "manual") -> None:
        if self.socket is None:
            return
        self.socket = None
        self.rate = 0.0
        self.stress = 0.0
        self.events.append(("unplug", reason))

    def stow(self) -> None:
        """Recoge todo el cable al instante (subir a la nave, reaparecer)."""
        self.socket = None
        self.deployed = 0.0
        self.rate = 0.0
        self.stress = 0.0
        self.planet = None

    # ------------------------------------------------------------------
    def update(self, dt: float, player, reel: int = 0) -> float:
        """Avanza el cable. 'reel': −1 recoger, +1 soltar. Devuelve la energía/s que llega."""
        st = self.stats
        if self.planet is None or self.deployed <= 0.0 and self.socket is None:
            self.planet = None
            self.rate = 0.0
            self.pin_is_socket = False
            return 0.0
        a = self._robot_angle(player)
        if a is None:
            if self.socket is not None:
                self.disconnect("away")
            self.stow()
            return 0.0
        self.u += wrap_angle(a - self.u)

        if self.socket is None:
            # Suelto: el carrete lo recoge hacia el robot.
            self.deployed = max(0.0, self.deployed - st.reel_speed * 1.5 * dt)
            s_far = arc_at(self.planet, self.u) - self.sign * max(0.0, self.deployed - self.altitude)
            self.u0 = angle_at(self.planet, s_far)
            self.rate = 0.0
            self.at_limit = False
            self._set_pin()
            if self.deployed <= 0.0:
                self.planet = None
            return 0.0

        # Enchufado.
        P = self.path_length
        if P > self.deployed:
            self.deployed = min(st.max_length, P)              # el carrete suelta solo
        if reel < 0:
            self.deployed = max(min(P, st.max_length), self.deployed - st.reel_speed * dt)
        elif reel > 0:
            self.deployed = min(st.max_length, self.deployed + st.reel_speed * dt)
        over = P - st.max_length
        self.at_limit = over > -0.5
        pulling = False
        if over > 0.0:
            pulling = self._hold_back(player, over)
        if pulling:
            self.stress += dt
            if self.stress >= st.tolerance:
                self.disconnect("tension")
                self._set_pin()
                return 0.0
        else:
            self.stress = max(0.0, self.stress - dt * 2.0)
        self.connect_t += dt
        self.rate = st.charge_rate(self.deployed) if self.connect_t >= S.CABLE_CONNECT_TIME else 0.0
        self._set_pin()
        return self.rate

    def _hold_back(self, player, over: float) -> bool:
        """El cable no da más de sí: retiene al robot. Devuelve si el robot sigue tirando."""
        p = self.planet
        sgn = self.sign
        pulling = player.move_input * sgn > 0
        if player.planet is p:
            s_lim = arc_at(p, self.u0) + sgn * self.stats.max_length
            self.u = angle_at(p, s_lim)
            la = self.u % TAU
            player.local_angle = la
            player.pos = p.surface_point(la)
            if player.ground_speed * sgn > 0:
                player.ground_speed = 0.0
            n = p.surface_normal(la)
            player.vel = perp(n) * player.ground_speed + p.surface_velocity(player.pos)
        else:
            # En el aire: se anula la velocidad que aleja del poste a lo largo de la superficie.
            ang = p.spin_angle + (self.u % TAU)
            tangent = Vector2(-math.sin(ang), math.cos(ang)) * sgn
            rel = player.vel - p.surface_velocity(player.pos)
            out = rel.dot(tangent)
            if out > 0:
                player.vel -= tangent * out
                pulling = True
            radial = Vector2(math.cos(ang), math.sin(ang))
            up = rel.dot(radial)
            if up > 0 and self.ground_length >= self.stats.max_length - 1:
                player.vel -= radial * up
                pulling = True
        return pulling or over > 2.0

    def _set_pin(self) -> None:
        """Extremo del cable corto: el enchufe si estás al lado; si no, el suelo justo detrás."""
        p = self.planet
        if p is None:
            self.pin_is_socket = False
            return
        g = self.ground_length
        if self.socket is not None and g < TAIL + 2.0:
            self.pin.pos = Vector2(self.socket.socket_pos())
            self.pin_is_socket = True
            return
        s = arc_at(p, self.u) - self.sign * min(TAIL, g)
        self.pin.pos = p.surface_point(angle_at(p, s) % TAU, 0.4)
        self.pin_is_socket = False

    # ------------------------------------------------------------------
    def ground_points(self, step: float, max_points: int = 1200) -> list[Vector2]:
        """Puntos de mundo del cable apoyado en el suelo, del extremo lejano al enganche."""
        p = self.planet
        if p is None:
            return []
        s0 = arc_at(p, self.u0)
        s1 = arc_at(p, self.u) - self.sign * min(TAIL, self.ground_length)
        length = abs(s1 - s0)
        if length < 0.5:
            return []
        n = max(2, min(max_points, int(length / max(step, 0.5)) + 1))
        slack = self.slack
        amp = min(2.6, slack / max(length, 1.0) * 6.0) if slack > 0.5 else 0.0
        pts = []
        for i in range(n):
            s = s0 + (s1 - s0) * i / (n - 1)
            lift = 0.35 + (abs(math.sin(s * 0.45)) * amp if 0 < i < n - 1 else 0.0)
            pts.append(p.surface_point(angle_at(p, s) % TAU, lift))
        if self.socket is not None:
            pts.insert(0, Vector2(self.socket.socket_pos()))
        return pts
