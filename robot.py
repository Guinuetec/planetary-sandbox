"""Explorador robótico: esqueleto procedural, cable de carga y batería.

RobotRig
    Esqueleto 2D en coordenadas del cuerpo (x hacia delante según 'facing',
    y hacia arriba, unidades de mundo). Cada paso físico se calcula una pose
    objetivo a partir del estado del jugador (reposo, caminar, correr, saltar,
    caer, aterrizar, nadar, deslizar sobre hielo, propulsores) y la pose
    actual se acerca a ella suavemente, de modo que las transiciones nunca
    saltan. Las piernas usan cinemática inversa de dos huesos (cadera ->
    rodilla -> pie) hacia objetivos de pie generados por el ciclo de paso;
    los brazos, cinemática directa. La gravedad local cambia la cadencia y la
    amplitud (zancadas más largas y lentas con poca gravedad, más agachado
    con mucha).

ChargeCable
    Cable físico (Verlet) que sale de un conector en la espalda y termina en
    una clavija. Siente la gravedad real del punto donde está, la inercia del
    robot y choca con el terreno, así que cuelga, se arrastra o ondea según el
    movimiento. Puede enchufarse a un punto de carga: entonces el extremo
    queda fijo en el enchufe y, si el robot se aleja demasiado, se suelta.

Battery
    Energía para correr y para los propulsores; se recarga con el cable
    enchufado y, lentamente, con luz solar (nunca te deja tirado).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from pygame.math import Vector2

import settings as S

# --------------------------------------------------------------------------
# Dimensiones del esqueleto (unidades de mundo)
# --------------------------------------------------------------------------
HIP_Y = 5.0
THIGH = 2.9
SHIN = 2.7
NECK_Y = 9.6
SHOULDER_Y = 9.0
UPPER_ARM = 2.5
FOREARM = 2.4
HEAD_Y = 11.9
PORT = (-3.1, 6.4)          # buje del carrete del cable, en la mochila (x hacia delante)

POSE_KEYS = ("pelvis", "lean", "head", "f0x", "f0y", "f1x", "f1y",
             "a0s", "a0e", "a1s", "a1e", "antenna", "crouch",
             "f0r", "f1r", "grip", "look", "sway")
# f0r/f1r: inclinación de cada pie (rodar talón-punta) · grip: apertura de la pinza (0–1)
# look: hacia dónde mira el ojo dentro del visor (−1..1) · sway: desplazamiento del torso (delante/detrás)

# Gestos de reposo: (duración en s, nombre). Se eligen de forma determinista a partir del tiempo.
FIDGETS = (("scan", 2.4), ("antenna", 1.1), ("shift", 1.8), ("hand", 1.6), ("look_up", 1.8))


def _two_bone(hip: Vector2, foot: Vector2, l1: float, l2: float, bend: float = 1.0) -> Vector2:
    """Rodilla de una pierna de dos huesos (IK analítica); bend=+1 dobla hacia delante."""
    d = foot - hip
    dist = d.length()
    if dist < 1e-6:
        return hip + Vector2(0, -l1)
    dist_c = min(dist, l1 + l2 - 1e-3)
    a = (l1 * l1 - l2 * l2 + dist_c * dist_c) / (2 * dist_c)
    h = math.sqrt(max(0.0, l1 * l1 - a * a))
    u = d / dist
    mid = hip + u * a
    n = Vector2(-u.y, u.x) * bend
    # La rodilla apunta hacia delante (+x)
    if n.x < 0:
        n = -n
    return mid + n * h


@dataclass
class Skeleton:
    """Puntos del esqueleto en coordenadas del cuerpo, listos para dibujar."""
    pelvis: Vector2
    chest: Vector2
    neck: Vector2
    head: Vector2
    lean: float
    hips: tuple
    knees: tuple
    feet: tuple
    shoulders: tuple
    elbows: tuple
    hands: tuple
    antenna: tuple
    port: Vector2
    state: str


class RobotRig:
    RATE = 14.0         # suavizado de la pose (1/s)

    def __init__(self):
        self.idle_time = 0.0
        self.fidget = None
        self._fidget_n = 0
        self.pose = self._target_idle(0.0, 1.0)
        self.state = "idle"
        self.land_timer = 0.0
        self.t = 0.0
        self.stroke = 0.0
        self.phase = 0.0        # fase propia del ciclo de paso (ciclos)
        self.turn = 1.0         # orientación dibujada (−1..1): sigue a 'facing' con un giro suave
        self.turning = 0.0      # 1 durante un giro (agacha un poco y mueve la cabeza primero)
        self.idle_time = 0.0    # tiempo seguido en reposo (los gestos empiezan pasado un rato)
        self.fidget = None      # (nombre, inicio, duración)
        self._fidget_n = 0
        self.reel_angle = 0.0   # giro del carrete de la mochila (sigue al cable)
        self._reel_len = 0.0
        self.charge_glow = 0.0  # 0..1 brillo del conector al cargar (con fundido)

    # ------------------------------------------------------------------
    @staticmethod
    def _base(**kw) -> dict:
        d = dict(pelvis=HIP_Y, lean=0.0, head=0.0, f0x=0.9, f0y=0.0, f1x=-0.9, f1y=0.0,
                 a0s=-0.25, a0e=0.35, a1s=0.25, a1e=0.35, antenna=0.0, crouch=0.0,
                 f0r=0.0, f1r=0.0, grip=0.3, look=0.0, sway=0.0)
        d.update(kw)
        return d

    def _target_idle(self, t: float, gk: float) -> dict:
        breath = math.sin(t * 2.1) * 0.18
        look = math.sin(t * 0.37) * 0.12 + math.sin(t * 0.91) * 0.05
        d = self._base(pelvis=HIP_Y - 0.15 + breath * 0.5, head=look, antenna=math.sin(t * 1.3) * 0.15,
                       a0s=-0.18 + breath * 0.3, a1s=0.18 - breath * 0.3, look=math.sin(t * 0.53) * 0.4,
                       grip=0.25 + 0.1 * math.sin(t * 0.8))
        self._apply_fidget(d, t)
        return d

    def _apply_fidget(self, d: dict, t: float) -> None:
        """Pequeños movimientos mecánicos de reposo, uno cada pocos segundos."""
        if self.fidget is None:
            if self.idle_time < 1.5:
                return
            gap = 2.5 + (self._fidget_n * 1.7) % 2.5            # pausas distintas, sin azar
            if self.idle_time - getattr(self, "_fidget_end", 0.0) < gap:
                return
            name, dur = FIDGETS[self._fidget_n % len(FIDGETS)]
            self._fidget_n += 1
            self.fidget = (name, self.idle_time, dur)
        name, start, dur = self.fidget
        k = (self.idle_time - start) / dur
        if k >= 1.0:
            self.fidget = None
            self._fidget_end = self.idle_time
            return
        env = math.sin(math.pi * k)                            # entra y sale con suavidad
        if name == "scan":                                     # mira a un lado y a otro
            d["head"] += 0.35 * math.sin(k * math.tau) * env
            d["look"] = math.sin(k * math.tau) * env
        elif name == "antenna":                                # la antena da unos golpecitos
            d["antenna"] += 0.5 * math.sin(k * 6 * math.pi) * env
        elif name == "shift":                                  # cambia el peso de pie
            d["sway"] += 0.5 * env
            d["f0x"] += 0.4 * env
            d["pelvis"] -= 0.25 * env
        elif name == "hand":                                   # revisa la pinza
            d["a0s"] = -0.18 + (1.25 - (-0.18)) * env
            d["a0e"] = 0.35 + 1.2 * env
            d["grip"] = 0.3 + 0.6 * abs(math.sin(k * 3 * math.pi))
            d["head"] -= 0.25 * env
            d["look"] = 0.8 * env
        elif name == "look_up":                                # mira al cielo
            d["head"] += 0.35 * env
            d["antenna"] += 0.3 * env

    def _target_charge(self, t: float) -> dict:
        """Cargando: se relaja, baja un poco y la antena se yergue."""
        hum = math.sin(t * 5.0) * 0.04
        return self._base(pelvis=HIP_Y - 0.45 + hum, lean=-0.04, head=-0.12, antenna=0.25 + hum * 3,
                          a0s=0.12, a0e=0.55, a1s=0.28, a1e=0.5, f0x=0.7, f1x=-1.0, grip=0.1,
                          look=-0.3, crouch=0.15, sway=-0.15)

    def _target_walk(self, phase: float, speed01: float, run: bool, gk: float) -> dict:
        """Ciclo de paso: objetivos de pie + balanceo de brazos opuesto."""
        ph = phase * math.tau
        stride = (1.7 + 1.5 * speed01) * (1.35 if run else 1.0) / max(0.6, gk ** 0.35)
        lift = (0.9 + 0.9 * speed01) * (1.6 if run else 1.0) / max(0.6, gk ** 0.5)
        feet, rolls = [], []
        for i in (0, 1):
            p = ph + math.pi * i
            x = stride * math.sin(p)
            # Levanta el pie más al principio del vuelo (despega de punta, apoya de talón).
            c = math.cos(p)
            y = lift * max(0.0, c) * (1.0 + 0.35 * math.sin(p))
            feet.append((x + (0.3 if run else 0.0), max(0.0, y)))
            # Rodar talón-punta: en el aire la punta sube al avanzar y baja al despegar.
            # (positivo = punta arriba; al final del apoyo se levanta el talón: punta abajo).
            rolls.append(0.45 * math.sin(p) * max(0.0, c) + 0.5 * min(0.0, math.sin(p)) * max(0.0, -c))
        bob = abs(math.cos(ph)) * (0.55 if run else 0.3)
        swing = math.sin(ph) * (1.1 if run else 0.7) * (0.6 + 0.4 * speed01)
        elbow = 1.35 if run else 0.45
        return self._base(pelvis=HIP_Y - 0.25 - (0.45 if run else 0.0) + bob,
                          lean=(0.22 if run else 0.07) * (0.5 + 0.5 * speed01),
                          head=-0.05, f0x=feet[0][0], f0y=feet[0][1], f1x=feet[1][0], f1y=feet[1][1],
                          a0s=-swing, a0e=elbow, a1s=swing, a1e=elbow,
                          antenna=-0.35 * speed01 - (0.3 if run else 0.0) + 0.12 * math.sin(ph * 2),
                          f0r=rolls[0], f1r=rolls[1], grip=0.15 if run else 0.3,
                          look=0.5, sway=0.18 * math.sin(ph * 2))

    def _target_air(self, rising: bool, vy_n: float) -> dict:
        if rising:
            return self._base(pelvis=HIP_Y + 0.6, lean=0.05, f0x=1.2, f0y=1.9, f1x=-0.4, f1y=1.2,
                              a0s=-2.5, a0e=0.4, a1s=-2.1, a1e=0.6, antenna=0.45, head=0.1)
        k = min(1.0, vy_n)
        return self._base(pelvis=HIP_Y + 0.2, lean=-0.05, f0x=1.0, f0y=0.3 + 0.5 * (1 - k), f1x=-0.8,
                          f1y=0.6, a0s=-1.6 - 0.5 * k, a0e=0.3, a1s=-1.2 - 0.4 * k, a1e=0.5,
                          antenna=-0.6 * k, head=-0.15)

    def _target_land(self, k: float) -> dict:
        return self._base(pelvis=HIP_Y - 1.7 * k, crouch=k, lean=0.18 * k, f0x=1.3, f1x=-1.1,
                          a0s=0.45 * k - 0.2, a0e=0.9, a1s=0.3 * k, a1e=0.9, antenna=-0.8 * k, head=-0.2 * k)

    def _target_swim(self, t: float) -> dict:
        s = self.stroke
        kick = math.sin(t * 9.0) * 0.8
        return self._base(pelvis=HIP_Y + 0.3, lean=0.35, f0x=-0.6 + kick, f0y=0.9, f1x=-0.6 - kick, f1y=0.9,
                          a0s=-2.6 + 2.4 * s, a0e=0.25, a1s=-2.2 + 2.0 * s, a1e=0.4,
                          antenna=0.3 * math.sin(t * 3.0), head=0.25)

    def _target_slide(self, t: float, dir_sign: float) -> dict:
        wob = math.sin(t * 7.0) * 0.12
        return self._base(pelvis=HIP_Y - 0.6, lean=-0.18 * dir_sign, f0x=1.8, f0y=0.0, f1x=-1.4, f1y=0.0,
                          a0s=1.4 + wob, a0e=0.1, a1s=-1.6 - wob, a1e=0.1, antenna=0.5 * dir_sign, head=0.15)

    def _target_jet(self, t: float) -> dict:
        wob = math.sin(t * 13.0) * 0.08
        return self._base(pelvis=HIP_Y + 0.3, lean=0.1, f0x=0.25, f0y=0.6 + wob, f1x=-0.25, f1y=0.5 - wob,
                          a0s=0.55, a0e=0.3, a1s=0.75, a1e=0.3, antenna=-0.9, head=0.05)

    # ------------------------------------------------------------------
    def update(self, dt: float, player) -> None:
        self.t += dt
        t = self.t
        g = player.gravity.magnitude if player.gravity is not None else 700.0
        gk = max(0.2, g / 700.0) if g > 1 else 0.3
        self.land_timer = max(0.0, self.land_timer - dt)
        if player.in_water:
            self.stroke = max(0.0, self.stroke - dt * 2.5)
        if player.grounded:
            gs = abs(player.ground_speed)
            fric = player.planet.friction_at(player.local_angle) if player.planet is not None else 1.0
            sliding = fric < 0.3 and gs > 40 and player.move_input == 0
            if player.in_water and gs < 5:
                state, target = "swim", self._target_swim(t)
            elif self.land_timer > 0.0:
                state, target = "land", self._target_land(self.land_timer / 0.28)
            elif sliding:
                state, target = "slide", self._target_slide(t, 1.0 if player.ground_speed * player.facing > 0 else -1.0)
            elif gs <= 4 and player.battery.charging and not player.in_water:
                state, target = "charge", self._target_charge(t)
            elif gs > 4:
                run = gs > S.WALK_SPEED * 1.08
                speed01 = min(1.0, gs / S.WALK_SPEED_SPRINT)
                state = "run" if run else "walk"
                # Cadencia estilizada (no ligada al suelo: el robot es pequeño y rápido);
                # con poca gravedad los pasos son más lentos.
                hz = (4.4 if run else 1.2 + 2.0 * min(1.0, gs / S.WALK_SPEED)) * min(1.2, gk ** 0.4)
                self.phase = (self.phase + hz * dt) % 1.0
                target = self._target_walk(self.phase, speed01, run, gk)
            else:
                state, target = "idle", self._target_idle(t, gk)
        else:
            if player.in_water:
                state, target = "swim", self._target_swim(t)
            elif player.jetting:
                state, target = "jet", self._target_jet(t)
            else:
                down = player.gravity.vector
                vy = -player.vel.dot(down.normalize()) if down.length_squared() > 1 else 0.0
                rising = vy > 20
                state = "jump" if rising else "fall"
                target = self._target_air(rising, max(0.0, -vy) / 400.0)
        self.idle_time = self.idle_time + dt if state == "idle" else 0.0
        if state != "idle":
            self.fidget = None
        # Giro: la orientación dibujada sigue a 'facing' en ~0,15 s; durante el giro
        # el robot se agacha un poco y la cabeza se adelanta al cuerpo.
        face = 1.0 if player.facing >= 0 else -1.0
        prev = self.turn
        self.turn += (face - self.turn) * (1.0 - math.exp(-16.0 * dt))
        if abs(face - self.turn) < 0.01:
            self.turn = face
        self.turning = min(1.0, max(self.turning - dt * 5.0, abs(self.turn - prev) / max(dt, 1e-6) / 8.0))
        if self.turning > 0.0:
            target = dict(target)
            target["pelvis"] -= 0.5 * self.turning
            target["head"] += 0.25 * self.turning
            target["look"] = 1.0
        # Carrete: gira con el cable que entra o sale.
        teth = getattr(player, "tether", None)
        if teth is not None:
            dl = teth.deployed - self._reel_len
            self._reel_len = teth.deployed
            self.reel_angle = (self.reel_angle + dl / 1.2) % math.tau
        cg = 1.0 if player.battery.charging else 0.0
        self.charge_glow += (cg - self.charge_glow) * min(1.0, dt * 4.0)

        self.state = state
        k = 1.0 - math.exp(-self.RATE * dt * (3.0 if state in ("walk", "run") else 1.0))
        pose = self.pose
        for key in POSE_KEYS:
            pose[key] += (target[key] - pose[key]) * k

    @property
    def turn_scale(self) -> float:
        """Factor horizontal con signo para dibujar y anclar (nunca 0: el giro no aplasta del todo)."""
        t = self.turn
        return math.copysign(max(0.18, abs(t)), t if t != 0 else 1.0)

    def on_land(self, impact: float) -> None:
        if impact > 120:
            self.land_timer = 0.28 * min(1.0, impact / 500.0) + 0.08

    def on_swim(self) -> None:
        self.stroke = 1.0

    # ------------------------------------------------------------------
    def skeleton(self) -> Skeleton:
        p = self.pose
        lean = p["lean"]
        pelvis = Vector2(p["sway"] * 0.5, p["pelvis"])
        up = Vector2(math.sin(lean), math.cos(lean))          # eje del torso (x delante, y arriba)
        fw = Vector2(up.y, -up.x)
        chest = pelvis + up * (SHOULDER_Y - HIP_Y)
        neck = pelvis + up * (NECK_Y - HIP_Y)
        head = neck + up * (HEAD_Y - NECK_Y) + fw * 0.2
        hips = (pelvis + fw * 0.45, pelvis - fw * 0.45)
        feet = (Vector2(p["f0x"], p["f0y"]), Vector2(p["f1x"], p["f1y"]))
        knees = tuple(_two_bone(h, f, THIGH, SHIN) for h, f in zip(hips, feet))
        shoulders = (chest + fw * 0.35, chest - fw * 0.35)
        elbows, hands = [], []
        for i, sh in enumerate(shoulders):
            sa = p["a0s"] if i == 0 else p["a1s"]
            ea = p["a0e"] if i == 0 else p["a1e"]
            # Ángulo 0 = brazo colgando; positivo hacia delante.
            el = sh + _rot(-up, -sa) * UPPER_ARM
            hand = el + _rot(-up, -(sa + ea)) * FOREARM
            elbows.append(el)
            hands.append(hand)
        top = head + up * 2.3
        ant = p["antenna"]
        tip = top + _rot(up, ant * 0.6) * 2.6
        port = pelvis + up * (PORT[1] - HIP_Y) + fw * PORT[0]
        return Skeleton(pelvis, chest, neck, head, lean, hips, knees, feet, tuple(shoulders),
                        tuple(elbows), tuple(hands), (top, tip), port, self.state)


def _rot(v: Vector2, a: float) -> Vector2:
    """Rota v un ángulo a (positivo = de +y hacia +x, es decir 'hacia delante')."""
    c, s = math.cos(a), math.sin(a)
    return Vector2(v.x * c + v.y * s, -v.x * s + v.y * c)


# --------------------------------------------------------------------------
# Cable de carga
# --------------------------------------------------------------------------
class ChargeCable:
    SEGMENTS = 12
    SEG_LEN = 1.4
    DAMPING = 0.985
    MAX_STRETCH = 1.55          # al superar este factor de la longitud, se desenchufa

    def __init__(self, anchor: Vector2):
        self.points = [Vector2(anchor) for _ in range(self.SEGMENTS + 1)]
        self.prev = [Vector2(anchor) for _ in range(self.SEGMENTS + 1)]
        self.socket = None          # objeto con .socket_pos() (punto de carga o enganche al suelo)
        self.plug_dir = Vector2(0, 1)
        self.seg_len = self.SEG_LEN # el cable largo (tether.py) lo alarga si el robot vuela
        self.auto_release = True    # se suelta por estiramiento (sin cable largo que lo gestione)
        self.show_plug = True       # dibujar la clavija en el extremo

    @property
    def length(self) -> float:
        return self.SEGMENTS * self.SEG_LEN

    @property
    def connected(self) -> bool:
        return self.socket is not None

    def reset(self, anchor: Vector2, down: Vector2) -> None:
        for i, (p, q) in enumerate(zip(self.points, self.prev)):
            v = anchor + down * (i * self.SEG_LEN * 0.35)
            p.update(v)
            q.update(v)

    def connect(self, socket) -> None:
        self.socket = socket

    def disconnect(self) -> None:
        self.socket = None

    def update(self, dt: float, anchor: Vector2, anchor_vel: Vector2, gravity: Vector2, ground) -> bool:
        """Integra el cable. Devuelve True si se ha desenchufado por tensión."""
        pts, prev = self.points, self.prev
        pts[0].update(anchor)
        prev[0].update(anchor - anchor_vel * dt)
        g = gravity if gravity.length_squared() > 1 else Vector2()
        dt2 = dt * dt
        for i in range(1, len(pts)):
            p = pts[i]
            q = prev[i]
            vel = (p - q) * self.DAMPING
            q.update(p)
            p.update(p + vel + g * dt2)
        end = None
        if self.socket is not None:
            end = self.socket.socket_pos()
            pts[-1].update(end)
            prev[-1].update(end)
        L = self.seg_len
        for it in range(6):
            for i in range(1, len(pts)):
                a = pts[i - 1]
                b = pts[i]
                d = b - a
                ln = d.length()
                if ln < 1e-6:
                    continue
                diff = (ln - L) / ln
                if i == 1:
                    b -= d * diff                     # el anclaje del robot manda
                elif end is not None and i == len(pts) - 1:
                    a += d * diff
                else:
                    a += d * (diff * 0.5)
                    b -= d * (diff * 0.5)
            if ground is not None:
                self._collide(ground)
        if end is not None:
            pts[-1].update(end)
        d = pts[-1] - pts[-2]
        if d.length_squared() > 1e-6:
            self.plug_dir = d.normalize()
        if self.auto_release and end is not None and (end - anchor).length() > self.length * self.MAX_STRETCH:
            self.socket = None
            return True
        return False

    def _collide(self, planet) -> None:
        c = planet.center
        for i in range(1, len(self.points)):
            p = self.points[i]
            rel = p - c
            d2 = rel.length_squared()
            if d2 > (planet.max_radius + 1.0) ** 2:
                continue
            la = math.atan2(rel.y, rel.x) - planet.spin_angle
            h = planet.height_at(la) + 0.35
            if d2 < h * h:
                d = math.sqrt(d2) or 1.0
                target = c + rel * (h / d)
                p.update(target)
                # Rozamiento con el suelo: se pierde la velocidad tangencial.
                q = self.prev[i]
                sv = planet.surface_velocity(p) * (1 / S.PHYSICS_HZ)
                q.update(q + (p - sv - q) * 0.5)


# --------------------------------------------------------------------------
# Batería
# --------------------------------------------------------------------------
class Battery:
    REARM = 0.15        # tras agotarse, no se puede usar hasta recuperar este 15 %

    def __init__(self, capacity: float = S.BATTERY_CAPACITY):
        self.capacity = capacity
        self._charge = capacity
        self.charging = False
        self.depleted = False

    @property
    def charge(self) -> float:
        return self._charge

    @charge.setter
    def charge(self, v: float) -> None:
        self._charge = max(0.0, min(self.capacity, v))
        if self._charge <= 0.0:
            self.depleted = True
        elif self._charge >= self.capacity * self.REARM:
            self.depleted = False

    @property
    def fraction(self) -> float:
        return self._charge / self.capacity

    @property
    def empty(self) -> bool:
        """Sin energía utilizable (agotada y aún sin recuperar el mínimo)."""
        return self.depleted or self._charge <= 0.0

    def drain(self, amount: float) -> bool:
        """Consume energía; devuelve False si no se puede usar."""
        if self.empty:
            return False
        self.charge = self._charge - amount
        return True

    def recharge(self, amount: float) -> None:
        self.charge = self._charge + amount
