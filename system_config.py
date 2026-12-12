"""Definición declarativa del sistema planetario.

El Sol está en el origen y los planetas principales se colocan a distintas
distancias de él (SLOTS): el más cercano (IGNIS) es volcánico y el más
lejano del sistema interior (CRYON) helado.

Para añadir un cuerpo basta con añadir un PlanetSpec a BODIES: la física
(campo de juego, gravitación newtoniana, colisiones) y el render se
configuran solos a partir de estos datos.

* Los cinco planetas principales usan una receta de worldgen y están
  anclados (fixed) por defecto: atraen a todo pero no se desplazan, lo que
  permite saltar y viajar entre ellos.
* Lunas y asteroides parten de una órbita inicial (periapsis, excentricidad,
  fase, sentido) alrededor de su padre; a partir de ahí su movimiento es
  únicamente el resultado de la integración gravitatoria.
* Tamaños (radius), masas (mass u orbital_g) y rotación (spin) son
  independientes para cada cuerpo.
"""
import math

from planet import PlanetSpec


def orbit_slot(distance: float, angle_deg: float) -> tuple[float, float]:
    """Posición a 'distance' del Sol (en el origen) y 'angle_deg' grados (Y hacia abajo)."""
    a = math.radians(angle_deg)
    return (round(distance * math.cos(a), 1), round(distance * math.sin(a), 1))


# Distancias al Sol de los cuerpos principales (configurables).
SLOTS = {
    "IGNIS": orbit_slot(2400, -110),
    "TERRA": orbit_slot(3900, 20),
    "VERDANT": orbit_slot(5200, 150),
    "TITAN": orbit_slot(6400, -40),
    "CRYON": orbit_slot(7600, -150),
    "NIMBUS": orbit_slot(9000, 75),
}

BODIES = [
    # ------------------------------------------------------------- estrella
    # El Sol es un cuerpo físico: atrae rocas y lunas cercanas (masa/SOI), emite
    # la luz que ilumina cada planeta y su calor daña al jugador al acercarse.
    PlanetSpec("SOL", kind="star", center=(0, 0), radius=320, gravity=760, influence=420,
               spin=0.01, seed=7, orbital_g=300, soi_inner=900, soi_outer=1150,
               temperature=5800, luminosity=1.0),
    # ------------------------------------------------------------ principales
    PlanetSpec("TERRA", kind="planet", recipe="terra", center=SLOTS["TERRA"], radius=380,
               gravity=700, influence=230, spin=0.0, seed=101, orbital_g=200,
               soi_inner=1350, soi_outer=1650, atm_height=90, atm_density=0.9),
    PlanetSpec("VERDANT", kind="planet", recipe="verdant", center=SLOTS["VERDANT"], radius=520,
               gravity=700, influence=230, spin=0.0, seed=202, orbital_g=170,
               soi_inner=1250, soi_outer=1550, atm_height=110, atm_density=1.1),
    PlanetSpec("TITAN", kind="planet", recipe="titan", center=SLOTS["TITAN"], radius=620,
               gravity=700, influence=230, spin=0.0, seed=303, orbital_g=150,
               soi_inner=1650, soi_outer=1950),
    PlanetSpec("CRYON", kind="planet", recipe="cryon", center=SLOTS["CRYON"], radius=470,
               gravity=700, influence=230, spin=0.0, seed=404, orbital_g=180,
               soi_inner=1450, soi_outer=1750, atm_height=70, atm_density=0.5),
    PlanetSpec("IGNIS", kind="planet", recipe="ignis", center=SLOTS["IGNIS"], radius=340,
               gravity=700, influence=230, spin=0.0, seed=505, orbital_g=190,
               soi_inner=1200, soi_outer=1500, atm_height=80, atm_density=1.4),
    # ------------------------------------------------------- gigante gaseoso
    PlanetSpec("NIMBUS", kind="gas", biome="gas", center=SLOTS["NIMBUS"], radius=700,
               gravity=700, influence=230, spin=0.0, seed=606, orbital_g=260,
               soi_inner=2300, soi_outer=2700, atm_height=160, atm_density=1.6),
    # ------------------------------------------------- lunas (las originales)
    PlanetSpec("CENIZA", kind="moon", biome="moon", radius=36, gravity=720, influence=165,
               spin=0.22, seed=37, parent="TERRA", orbit_radius=560, orbit_phase=-1.2, orbital_g=40),
    PlanetSpec("ÁMBAR", kind="moon", biome="desert", radius=58, gravity=680, influence=150,
               spin=0.05, seed=23, parent="TERRA", orbit_radius=980, eccentricity=0.06,
               orbit_phase=2.2, mass=1.15e6),
    PlanetSpec("NIDO", kind="moon", biome="garden", radius=90, gravity=700, influence=150,
               spin=0.03, seed=11, parent="VERDANT", orbit_radius=920, orbit_phase=2.6, mass=5.0e6,
               soi_inner=330, soi_outer=495),   # pesada: su esfera de Hill admite órbitas de rocas
    PlanetSpec("LUMEN", kind="moon", biome="fungal", radius=54, gravity=700, influence=160,
               spin=0.06, seed=53, parent="CRYON", orbit_radius=1130, orbit_phase=0.4, mass=1.5e6),
    PlanetSpec("GLACIAR", kind="moon", biome="ice", radius=72, gravity=690, influence=150,
               spin=0.05, seed=41, parent="CRYON", orbit_radius=700, eccentricity=0.05,
               orbit_phase=3.5, orbital_g=40),
    PlanetSpec("BRASA", kind="moon", biome="volcanic", radius=105, gravity=760, influence=165,
               spin=0.02, seed=67, parent="IGNIS", orbit_radius=880, orbit_phase=1.0, orbital_g=60),
    PlanetSpec("PERLA", kind="asteroid", biome="pearl", radius=26, gravity=700, influence=165,
               spin=0.3, seed=79, parent="TITAN", orbit_radius=950, orbit_phase=4.0, orbital_g=40),
    # ------------------------------------------------ nuevas lunas / asteroides
    PlanetSpec("ESQUIRLA", kind="asteroid", biome="asteroid", radius=18, gravity=650, influence=150,
               spin=0.5, seed=811, parent="TITAN", orbit_radius=1050, eccentricity=0.15,
               orbit_phase=1.4, orbit_dir=-1, orbital_g=30),
    PlanetSpec("BRUMA", kind="moon", biome="frost", radius=46, gravity=690, influence=160,
               spin=0.08, seed=812, parent="NIMBUS", orbit_radius=1150, orbit_phase=0.7, orbital_g=50),
    PlanetSpec("GUIJARRO", kind="asteroid", biome="asteroid", radius=22, gravity=650, influence=150,
               spin=0.4, seed=813, parent="NIMBUS", orbit_radius=1500, eccentricity=0.15,
               orbit_phase=3.6, orbital_g=30),
]

# Las naves (ships.py) son ahora el transporte entre planetas y sustituyen a las
# lanzaderas. El mecanismo de lanzadera (entities.Launcher) sigue disponible:
# LAUNCHERS admite entradas (origen, destino, potencia). LEGACY_LAUNCHERS guarda
# las potencias calibradas para la disposición anterior del sistema.
LAUNCHERS = []

LEGACY_LAUNCHERS = [
    # (origen, destino, potencia) · potencias calibradas por simulación del vuelo
    # del jugador (tests/test_expansion.py comprueba que cada una llega a su destino).
    ("TERRA", "VERDANT", 900.0), ("TERRA", "TITAN", 840.0), ("TERRA", "CRYON", 860.0),
    ("TERRA", "IGNIS", 880.0), ("VERDANT", "TERRA", 840.0), ("TITAN", "TERRA", 920.0),
    ("CRYON", "TERRA", 800.0), ("IGNIS", "TERRA", 820.0), ("VERDANT", "TITAN", 900.0),
    ("TITAN", "VERDANT", 800.0),
]

# Géiseres originales de las lunas: (luna, ángulo local, potencia).
MOON_GEYSERS = [
    ("BRASA", -1.57, 560.0),
    ("NIDO", 0.9, 470.0),
    ("ÁMBAR", 2.4, 400.0),
]

SHARDS_PER_BODY = {
    "TERRA": 5, "VERDANT": 5, "TITAN": 5, "CRYON": 5, "IGNIS": 4,
    "CENIZA": 2, "ÁMBAR": 2, "NIDO": 3, "LUMEN": 2, "GLACIAR": 2, "BRASA": 2,
    "PERLA": 1, "ESQUIRLA": 1, "BRUMA": 2, "GUIJARRO": 1,
}

# Postes de carga para el cable del robot (cuerpo: cantidad). Las estaciones
# comerciales también tienen enchufe. Los mundos remotos no tienen ninguno.
CHARGING_POSTS = {"TERRA": 3, "VERDANT": 2, "TITAN": 2, "CRYON": 1, "IGNIS": 1}

# Estaciones comerciales. 'demand' multiplica el precio base de cada mineral
# (>1: aquí se paga mejor). Los planetas sin entrada no tienen estación.
STATIONS = [
    {"body": "TERRA", "name": "PUERTO ALBA",
     "demand": {"OBSIDIANA": 1.3, "HIELO AZUL": 1.25, "AZUFRE": 1.2, "COBRE": 0.8}},
    {"body": "VERDANT", "name": "MERCADO VERDE",
     "demand": {"HIERRO": 1.3, "TITANIO": 1.2, "AZUFRE": 1.15, "JADE": 0.75}},
    {"body": "TITAN", "name": "FORJA TITÁN",
     "demand": {"JADE": 1.35, "CUARZO": 1.2, "HIELO AZUL": 1.2, "HIERRO": 0.7, "TITANIO": 0.85}},
]
