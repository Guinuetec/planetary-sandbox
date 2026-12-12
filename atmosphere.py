"""Atmósferas visuales según la composición (etapa 21).

Cada cuerpo recibe un `AtmosphereProfile` con su composición y los colores que
produce: cénit, horizonte, puesta de sol, niebla baja y densidad. El dibujo usa
una aproximación barata de la dispersión de la luz:

* el color va del horizonte (abajo, más claro y saturado) al cénit (arriba);
* la intensidad cae con la altura (≈ (1 - h)², la densidad del aire);
* en el lado de día se ve fuerte, de noche casi desaparece;
* en el terminador (Sol rasante) el color tira hacia el de la puesta;
* junto al limbo iluminado hay un brillo (el camino óptico más largo);
* la niebla se acumula por debajo de una altitud absoluta: llena valles y
  hondonadas y deja asomar las cumbres.

Solo es aspecto: la física del rozamiento sigue usando `Planet.atm_density`.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class AtmosphereProfile:
    key: str
    composition: str          # texto para el HUD / documentación
    zenith: tuple             # color del cielo alto
    horizon: tuple            # color junto al suelo
    sunset: tuple             # color con el Sol rasante
    density: float            # 0 = sin aire visible, 1 = muy densa
    height: float             # altura visual de la capa (u)
    glow: float               # brillo del limbo iluminado (0–1)
    fog: tuple = (0, 0, 0)    # color de la niebla baja
    fog_density: float = 0.0  # 0–1
    fog_height: float = 0.0   # espesor de la niebla sobre el nivel de referencia (u)
    sky_reach: float = 4.0    # el cielo tiñe la pantalla hasta height*sky_reach de altitud

    @property
    def visible(self) -> bool:
        return self.density > 0.0


NONE = AtmosphereProfile("none", "SIN ATMÓSFERA", (0, 0, 0), (0, 0, 0), (0, 0, 0), 0.0, 0.0, 0.0)

PROFILES = {
    # Nitrógeno-oxígeno: cielo azul, horizonte pálido, puestas naranjas, bruma de mañana.
    "terra": AtmosphereProfile("terra", "N2 · O2", (60, 120, 230), (170, 215, 255), (255, 140, 80),
                               0.85, 26.0, 0.7, (200, 220, 235), 0.35, 14.0),
    # Selva húmeda: más densa, verdosa por el vapor y el polen, niebla espesa.
    "verdant": AtmosphereProfile("verdant", "N2 · O2 · VAPOR", (70, 150, 150), (170, 245, 190),
                                 (255, 190, 110), 1.0, 30.0, 0.6, (190, 235, 205), 0.55, 20.0),
    # Volcánica: CO2 y ceniza, rojiza y opaca, niebla de ceniza baja.
    "ignis": AtmosphereProfile("ignis", "CO2 · SO2 · CENIZA", (90, 40, 40), (230, 110, 60),
                               (255, 70, 40), 0.95, 22.0, 0.5, (110, 80, 72), 0.6, 16.0),
    # Helada: nitrógeno fino con cristales de hielo, cian pálido, neblina de hielo.
    "cryon": AtmosphereProfile("cryon", "N2 FINO · CRISTALES DE HIELO", (110, 170, 230), (205, 235, 255),
                               (255, 200, 230), 0.5, 22.0, 0.8, (225, 240, 255), 0.3, 10.0),
    # Metano: verde azulado oscuro, sin apenas luz, niebla de hidrocarburos.
    "umbra": AtmosphereProfile("umbra", "N2 · CH4 · HIDROCARBUROS", (30, 70, 70), (90, 190, 160),
                               (200, 160, 90), 0.9, 26.0, 0.45, (60, 90, 84), 0.5, 18.0),
    # Coloso rocoso: casi sin aire, un velo de polvo ocre.
    "titan": AtmosphereProfile("titan", "TRAZAS · POLVO", (120, 90, 70), (230, 190, 150), (240, 150, 90),
                               0.25, 14.0, 0.3, (170, 140, 110), 0.15, 8.0),
    # Coloso metálico: polvo de óxido en suspensión.
    "ferrum": AtmosphereProfile("ferrum", "ARGÓN · POLVO DE ÓXIDO", (110, 70, 60), (215, 160, 125),
                                (240, 120, 70), 0.3, 14.0, 0.3, (150, 110, 90), 0.2, 8.0),
    # Cristal: neón muy tenue, violeta.
    "selenita": AtmosphereProfile("selenita", "NEÓN TENUE", (110, 90, 220), (200, 190, 255), (255, 170, 230),
                                  0.3, 16.0, 0.9),
    # Gigante gaseoso: hidrógeno y helio, capa enorme y brillante.
    "gas": AtmosphereProfile("gas", "H2 · He · NH3", (150, 120, 200), (255, 220, 170), (255, 150, 90),
                             1.0, 60.0, 1.0, sky_reach=3.0),
    # Lunas con algo de aire.
    "garden": AtmosphereProfile("garden", "N2 · O2 FINO", (90, 150, 220), (180, 230, 210), (255, 170, 110),
                                0.45, 10.0, 0.5),
    "fungal": AtmosphereProfile("fungal", "ESPORAS EN SUSPENSIÓN", (90, 60, 120), (170, 140, 210),
                                (230, 150, 200), 0.35, 9.0, 0.4),
}

# Lunas y asteroides sin aire: el limbo se ve recortado contra el espacio.
AIRLESS_BIOMES = {"moon", "desert", "ice", "volcanic", "pearl", "asteroid", "belt", "frost"}


def profile_for(planet) -> AtmosphereProfile:
    """Perfil de un cuerpo: por receta (planetas grandes), tipo o bioma."""
    kind = getattr(planet, "kind", "planet")
    if kind == "star":
        return NONE
    if kind == "gas":
        return PROFILES["gas"]
    large = getattr(planet, "large", None)
    if large is not None:
        return PROFILES.get(large.recipe.key, NONE)
    key = getattr(getattr(planet, "biome", None), "key", "")
    if key in PROFILES:
        return PROFILES[key]
    if kind in ("moon", "asteroid") or key in AIRLESS_BIOMES:
        return NONE
    return NONE


# ----------------------------------------------------------------------
def smoothstep(e0: float, e1: float, x: float) -> float:
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def mix(a, b, t: float) -> tuple:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def sky_color(prof: AtmosphereProfile, h: float, sun: float) -> tuple[tuple, float]:
    """Color y opacidad del aire a la altura relativa h (0 suelo, 1 techo) con el Sol a 'sun'.

    sun es el coseno entre la vertical del lugar y la dirección del Sol
    (1 = mediodía, 0 = horizonte, < 0 = noche). Devuelve ((r, g, b), alfa 0–1).
    """
    if not prof.visible:
        return (0, 0, 0), 0.0
    h = min(1.0, max(0.0, h))
    day = smoothstep(-0.25, 0.35, sun)
    col = mix(prof.horizon, prof.zenith, math.sqrt(h))
    night = 0.22 + 0.78 * day
    col = (col[0] * night, col[1] * night, col[2] * night)
    dusk = min(1.0, math.exp(-((sun - 0.05) / 0.2) ** 2) * (1.0 - 0.7 * h))
    col = mix(col, prof.sunset, dusk)
    alpha = prof.density * (1.0 - h) ** 2 * (0.18 + 0.82 * day)
    alpha = max(alpha, 0.75 * prof.density * dusk * (1.0 - h))
    return col, min(1.0, alpha)


def camera_sky(world, focus, light_dir) -> tuple[tuple, float, AtmosphereProfile | None]:
    """Tinte del cielo para quien está en 'focus' (posición de mundo).

    Devuelve (color, alfa, perfil). Alfa 0 fuera de toda atmósfera o de noche
    cerrada; crece al bajar hacia la superficie (transición espacio↔atmósfera).
    """
    # Manda el cuerpo cuya superficie está más cerca (una luna sin aire dentro del
    # alcance del cielo de su planeta no hereda el cielo del planeta).
    best = None
    for p in world.planets:
        if p.kind == "star":
            continue
        d = focus.distance_to(p.center)
        gap = d - p.max_radius
        if best is None or gap < best[0]:
            best = (gap, d, p)
    if best is None:
        return (0, 0, 0), 0.0, None
    _, d, p = best
    prof = profile_for(p)
    if not prof.visible or p.kind == "gas" or d >= p.max_radius + prof.height * prof.sky_reach:
        return (0, 0, 0), 0.0, None
    best = (d, p, prof)
    d, p, prof = best
    ang = p.local_angle_of(focus)
    alt = max(0.0, d - p.height_at(ang))
    f = 1.0 - min(1.0, alt / (prof.height * prof.sky_reach))
    up = (focus - p.center) / max(d, 1e-6)
    sun = up.x * light_dir[0] + up.y * light_dir[1]
    col, a = sky_color(prof, 1.0 - f, sun)
    # El cielo de día tapa las estrellas pero nunca del todo (estética espacial).
    return col, min(0.62, a * f * 0.9), prof
