"""Generación de los planetas principales (mundos grandes explorables).

Cada planeta se describe con una "receta": una secuencia de regiones (biomas)
que ocupan arcos de la circunferencia, hitos (landmarks), un nivel del mar
(agua, lava o hielo) y una paleta de materiales. A partir de la receta se
genera, de forma reproducible con una semilla:

* el perfil de terreno h(θ) (cada región aporta su propio relieve; los bordes
  entre regiones se mezclan suavemente),
* mares/lagos de agua o lava en las zonas bajas (o mar helado en Cryon),
* materiales de superficie y subsuelo por región (lo que se ve en el borde),
* la "cara" del planeta (textura cartesiana que se ve en el disco),
* decoración, recursos coleccionables e hitos.

Las longitudes de onda del relieve se expresan en unidades de mundo, así que
el relieve tiene la misma escala para el jugador sea cual sea el tamaño del
planeta.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from biomes import Biome, hexramp
from procgen import Decoration, fbm, make_decoration

TAU = math.tau

# --------------------------------------------------------------------------
# Materiales (rampas de 6 tonos, de sombra a luz)
# --------------------------------------------------------------------------
MATERIALS = {
    "grass": hexramp("0f2a2a", "1d4a3c", "2f6e4a", "4f9452", "85b860", "c3dc7a"),
    "forest": hexramp("0a2220", "123a30", "1c5a3c", "2e7a44", "52a050", "8cc464"),
    "jungle": hexramp("061e18", "0c3424", "145034", "1e6c40", "349050", "6cbc5e"),
    "meadow": hexramp("142a20", "264a30", "3e6c3a", "5e8e44", "8eb056", "c8d878"),
    "swamp": hexramp("0e1a14", "1a2c20", "28402a", "3a5632", "52703a", "6e8c46"),
    "moss": hexramp("102018", "1c3424", "2c4c2e", "40683a", "5a8848", "7eac5a"),
    "sand": hexramp("2a1a22", "5a3a34", "9a6a48", "d0a060", "ecc888", "fae8b8"),
    "desert": hexramp("2a1622", "5a2a2c", "8f4a32", "c4783e", "e8a858", "f6d28a"),
    "dirt": hexramp("1a1012", "33201e", "4e3028", "6e4634", "8e5e40", "ae7a50"),
    "rock": hexramp("16141c", "2a2632", "423c48", "5e5664", "80788a", "aaa2b2"),
    "snow": hexramp("2a3450", "5a6c8c", "8ea4c0", "bcd0e4", "e2eef8", "ffffff"),
    "ice": hexramp("0d2040", "1c3e6c", "2e6496", "5a96c4", "98cce8", "e0f6ff"),
    "deep_ice": hexramp("081430", "10244e", "1a3a70", "2a5690", "4478ae", "6ea0cc"),
    "tundra": hexramp("1e2026", "3a3e40", "5a6058", "7e8670", "a4ac8a", "cad2ac"),
    "basalt": hexramp("0c0a0e", "1a161c", "2a2228", "3c3036", "524248", "6c5a5e"),
    "ash": hexramp("141216", "2a2628", "423c3c", "5c5452", "7a706a", "9a8e84"),
    "obsidian": hexramp("06040c", "120c1c", "20162e", "302244", "46325e", "644a7c"),
    "lava": hexramp("5a0e0a", "9a1e0a", "d6400e", "f27a1a", "ffb84a", "fff0a0"),
    "water": hexramp("06142e", "0a2448", "10386a", "1a528c", "2e74ac", "5aa0cc"),
    "shallow": hexramp("0a2a3e", "104260", "185e80", "247ea0", "3ea0bc", "78c8d8"),
    "cloud": hexramp("5a6478", "8a94a8", "b4bccc", "d2d8e4", "eaeef4", "ffffff"),
    "titan_rock": hexramp("120e0c", "261e1a", "3e322a", "5a4a3c", "7a6650", "9e8a70"),
    "titan_dark": hexramp("0c0a0a", "1a1614", "2a2420", "3c342e", "52483e", "6a5e50"),
    "titan_red": hexramp("1a0c0a", "341814", "52261c", "723828", "965038", "b86e4c"),
    "core": hexramp("3a0c08", "6a1a0c", "a2340e", "d85e18", "f89a3a", "ffd890"),
    # --- Selenita (cristal)
    "sel_dust": hexramp("1a1828", "2e2a44", "4a4466", "6c6690", "948eb8", "c0bce0"),
    "sel_crystal": hexramp("1c2448", "2e4278", "4a6eaa", "78a4d6", "aed4f2", "e8f8ff"),
    "sel_glass": hexramp("120e2a", "221a4a", "382c70", "584a9a", "8070c4", "b4a8ec"),
    "sel_glow": hexramp("3a4a9a", "4e7ad0", "6ab4f0", "9ae0ff", "c8f4ff", "ffffff"),
    # --- Ferrum (metal)
    "fe_plate": hexramp("101218", "1e222c", "323844", "4c5462", "6e7888", "9aa4b4"),
    "fe_rust": hexramp("1a0e0a", "361a10", "5a2c16", "84421e", "ae6230", "d08a4c"),
    "fe_dark": hexramp("08080c", "121218", "1e1e28", "2c2c3a", "3e3e50", "545468"),
    "fe_slag": hexramp("140c0c", "261616", "3a2220", "54322c", "70463a", "8e5e4c"),
    # --- Umbra (oscuro, metano)
    "um_soil": hexramp("0a0810", "16101e", "22182c", "30223c", "40304e", "544262"),
    "um_moss": hexramp("06100e", "0c1e1c", "142e2a", "1e423a", "2c5a4c", "3e7660"),
    "um_sand": hexramp("140e0a", "241a12", "36281c", "4a3826", "604a32", "7a6040"),
    "um_glow": hexramp("1a3a3a", "1e6060", "2a9088", "4ac4b0", "8ef0d8", "d8fff4"),
}
EMISSIVE_MATERIALS = {"lava", "core", "sel_glow", "um_glow"}

# Rampas de 4 tonos para la decoración de los planetas principales.
DECOR_COLORS = {
    "trunk": hexramp("2a1a22", "4a2e2e", "6e4636", "8e6044"),
    "leaf": hexramp("123a36", "1f6a4e", "3c9a58", "8ccc6a"),
    "pine": hexramp("0a2420", "143c30", "22583c", "4a8050"),
    "palm": hexramp("1a3a24", "2e6a34", "54984a", "9ccc6a"),
    "grass": hexramp("1d4a3c", "2f6e4a", "4f9452", "a6d070"),
    "rock": hexramp("2a2834", "4a4656", "6e6a7a", "a4a0ae"),
    "cactus": hexramp("1a2e2a", "2e5a40", "4e8a50", "9ac070"),
    "flower": hexramp("8a2a50", "d0507a", "f88ca8", "ffd0dc"),
    "flower2": hexramp("8a6a10", "d0a020", "f8d050", "fff0a0"),
    "kelp": hexramp("0a2a20", "145038", "24784a", "4ea060"),
    "crystal": hexramp("3f3a9a", "5a8ae0", "a0d8ff", "f0faff"),
    "ice": hexramp("2e6496", "5a96c4", "98cce8", "e0f6ff"),
    "obsidian": hexramp("120c1c", "2a1e40", "46325e", "7a5a9e"),
    "glow": hexramp("d6400e", "f27a1a", "ffb84a", "fff0a0"),
    "bone": hexramp("6a6a74", "a0a0aa", "d0d0d8", "f4f4f8"),
    "stone": hexramp("2a2a30", "4a4a54", "70707c", "a0a0ac"),
    "metal": hexramp("1a1a24", "34344a", "5a5a78", "9a9ac0"),
    "paint": hexramp("6a1418", "a82028", "e04040", "ff8a80"),
    "white": hexramp("8a8a98", "c0c0cc", "e8e8f0", "ffffff"),
    "beacon": hexramp("2a8aa0", "4cc8d8", "a0f0ff", "ffffff"),
    "stem": hexramp("2a1e40", "5a4a78", "a090c0", "e0d8f0"),
    "cap": hexramp("0e5050", "14807a", "2ab8a0", "9cf8dc"),
    "dead": hexramp("1a1416", "3a2e2c", "5e4c44", "8a7262"),
}
from flora import TREE_COLORS  # noqa: E402  (colores de los árboles altos, etapa 21)
DECOR_COLORS.update(TREE_COLORS)
DECOR_EMISSIVE = ("glow", "beacon", "crystal", "cap", "ember")
DECOR_DENSITY = 2.5     # los mundos grandes llevan más decoración por unidad de arco


# --------------------------------------------------------------------------
# Tipos de región
# --------------------------------------------------------------------------
@dataclass
class RegionType:
    name: str
    style: str                 # rolling | ridged | dunes | terraced | flat
    base: float                # altura media sobre el radio nominal
    amp: float
    wavelength: float
    surface: str
    subsoil: str
    topsoil: float = 4.0
    decor: list = field(default_factory=list)
    features: list = field(default_factory=list)   # ("craters"|"crevasses"|"spikes", densidad, tamaño)
    friction: float = 1.0


REGIONS = {
    # --- Terra
    "ocean": RegionType("OCÉANO", "rolling", -48, 10, 140, "sand", "dirt", 3, [("kelp", 2.4), ("rock", 0.6)]),
    "beach": RegionType("COSTA", "flat", 2, 3, 80, "sand", "sand", 6, [("palm", 1.2), ("rock", 0.5)]),
    "grassland": RegionType("PRADERA", "rolling", 6, 12, 150, "grass", "dirt", 5,
                            [("tree", 0.8), ("grass", 4.0), ("flower", 1.4), ("rock", 0.4)]),
    "forest": RegionType("BOSQUE TEMPLADO", "rolling", 12, 18, 170, "forest", "dirt", 5,
                         [("tree", 2.6), ("pine", 1.4), ("grass", 2.5), ("bush", 1.2)]),
    "mountains": RegionType("CORDILLERA", "ridged", 26, 48, 240, "rock", "rock", 3,
                            [("rock", 1.6), ("pine", 0.6)], [("spikes", 0.6, 16)]),
    "desert": RegionType("DESIERTO", "dunes", 6, 10, 90, "desert", "sand", 7,
                         [("cactus", 1.0), ("rock", 0.7), ("dead_tree", 0.3)]),
    "tundra": RegionType("TUNDRA", "rolling", 8, 9, 130, "snow", "tundra", 4,
                         [("pine", 1.0), ("rock", 0.8)]),
    "hills": RegionType("COLINAS", "rolling", 16, 26, 200, "grass", "dirt", 5,
                        [("tree", 1.0), ("grass", 3.0), ("rock", 0.6)]),
    # --- Ignis
    "basalt_plains": RegionType("LLANURA DE BASALTO", "rolling", 4, 9, 120, "basalt", "basalt", 3,
                                [("rock", 1.6), ("lava_rock", 0.8)], [("craters", 0.5, 22)]),
    "lava_fields": RegionType("CAMPOS DE LAVA", "rolling", -10, 12, 110, "basalt", "basalt", 3,
                              [("lava_rock", 1.8), ("vent", 0.5)]),
    "volcanic_peaks": RegionType("PICOS VOLCÁNICOS", "ridged", 30, 60, 200, "ash", "basalt", 4,
                                 [("rock", 1.0), ("vent", 0.6)], [("spikes", 0.8, 14)]),
    "ash_desert": RegionType("DESIERTO DE CENIZA", "dunes", 6, 8, 100, "ash", "ash", 6,
                             [("dead_tree", 0.7), ("rock", 0.6)]),
    "obsidian_ridges": RegionType("CRESTAS DE OBSIDIANA", "terraced", 18, 30, 160, "obsidian", "basalt", 3,
                                  [("obsidian", 1.8), ("rock", 0.5)]),
    "caldera_land": RegionType("TIERRAS DE LA CALDERA", "rolling", 10, 12, 140, "ash", "basalt", 4,
                               [("vent", 0.8), ("lava_rock", 0.8)]),
    # --- Cryon
    "frozen_sea": RegionType("MAR HELADO", "rolling", -40, 8, 160, "ice", "deep_ice", 6,
                             [("ice_spike", 0.4), ("rock", 0.2)], friction=0.0),
    "glacier": RegionType("GLACIAR", "rolling", 26, 34, 260, "snow", "ice", 6,
                          [("ice_spike", 0.6), ("crystal", 0.5)], [("crevasses", 1.0, 10)], friction=0.0),
    "ice_spires": RegionType("AGUJAS DE HIELO", "ridged", 22, 50, 150, "ice", "deep_ice", 4,
                             [("crystal", 1.6), ("ice_spike", 1.6)], [("spikes", 1.0, 12)]),
    "snow_tundra": RegionType("TUNDRA NEVADA", "rolling", 8, 10, 140, "snow", "tundra", 5,
                              [("pine", 0.8), ("rock", 0.6), ("ice_spike", 0.3)]),
    "crevasse_field": RegionType("CAMPO DE GRIETAS", "rolling", 12, 10, 120, "snow", "ice", 5,
                                 [("crystal", 0.6)], [("crevasses", 2.2, 9)]),
    "snow_hills": RegionType("COLINAS NEVADAS", "rolling", 18, 24, 200, "snow", "tundra", 5,
                             [("pine", 1.2), ("rock", 0.4)]),
    # --- Verdant
    "jungle": RegionType("SELVA", "rolling", 14, 22, 150, "jungle", "dirt", 5,
                         [("giant_tree", 0.9), ("tree", 2.0), ("fern", 3.0), ("bush", 1.6)]),
    "meadow": RegionType("PRADO", "rolling", 6, 8, 180, "meadow", "dirt", 5,
                         [("flower", 3.2), ("grass", 4.0), ("bush", 0.6), ("tree", 0.4)]),
    "deep_forest": RegionType("BOSQUE PROFUNDO", "rolling", 16, 20, 170, "forest", "dirt", 5,
                              [("giant_tree", 0.6), ("pine", 2.4), ("tree", 1.4), ("fern", 2.0), ("mushroom", 0.6)]),
    "swamp": RegionType("PANTANO", "rolling", -6, 7, 90, "swamp", "dirt", 4,
                        [("dead_tree", 0.8), ("fern", 1.6), ("mushroom", 1.0), ("kelp", 1.0)]),
    "lake": RegionType("LAGO", "rolling", -30, 8, 160, "sand", "dirt", 4, [("kelp", 2.0), ("fern", 0.6)]),
    "verdant_hills": RegionType("LOMAS VERDES", "rolling", 22, 30, 220, "grass", "dirt", 5,
                                [("tree", 1.6), ("grass", 3.0), ("flower", 1.0)]),
    "flower_fields": RegionType("CAMPOS DE FLORES", "flat", 4, 4, 120, "meadow", "dirt", 5,
                                [("flower", 5.0), ("grass", 2.0)]),
    # --- Titan
    "highlands": RegionType("ALTIPLANO", "terraced", 40, 40, 260, "titan_rock", "titan_dark", 3,
                            [("rock", 1.2), ("boulder", 0.5)]),
    "crater_field": RegionType("CAMPO DE CRÁTERES", "rolling", 4, 8, 160, "titan_dark", "titan_dark", 3,
                               [("rock", 1.4), ("boulder", 0.3)], [("craters", 1.4, 34)]),
    "canyon": RegionType("CAÑÓN", "rolling", -10, 10, 120, "titan_red", "titan_rock", 3,
                         [("rock", 1.0), ("spire", 0.6)], [("canyons", 0.9, 26)]),
    "giant_mountains": RegionType("MONTAÑAS COLOSALES", "ridged", 60, 110, 320, "titan_rock", "titan_rock", 3,
                                  [("rock", 1.0), ("boulder", 0.4)], [("spikes", 0.7, 20)]),
    "titan_plains": RegionType("LLANURA FERROSA", "rolling", 6, 8, 180, "titan_red", "titan_rock", 3,
                               [("rock", 1.0), ("spire", 0.4)], [("craters", 0.4, 20)]),
    "badlands": RegionType("TIERRAS BALDÍAS", "terraced", 14, 24, 140, "titan_red", "titan_dark", 3,
                           [("spire", 1.0), ("rock", 0.8)]),
    # --- Selenita: mundo de cristal, gravedad baja
    "crystal_plains": RegionType("LLANURA CRISTALINA", "rolling", 6, 7, 160, "sel_dust", "sel_glass", 3,
                                 [("crystal", 2.2), ("rock", 0.6)]),
    "geode_basins": RegionType("CUENCAS DE GEODAS", "rolling", -4, 8, 140, "sel_glass", "sel_crystal", 3,
                               [("crystal", 3.0)], [("craters", 1.2, 30)]),
    "prism_spires": RegionType("AGUJAS PRISMÁTICAS", "ridged", 30, 50, 200, "sel_crystal", "sel_glass", 3,
                               [("crystal", 1.6), ("spire", 0.6)], [("spikes", 1.0, 16)]),
    "glass_dunes": RegionType("DUNAS DE VIDRIO", "dunes", 8, 12, 80, "sel_dust", "sel_dust", 6,
                              [("crystal", 0.5), ("rock", 0.4)], friction=0.7),
    "shard_ridges": RegionType("CRESTAS DE ESQUIRLAS", "terraced", 18, 28, 170, "sel_glass", "sel_crystal", 3,
                               [("crystal", 1.2), ("rock", 0.8)]),
    # --- Ferrum: coloso metálico, gravedad alta
    "iron_plains": RegionType("LLANURA DE HIERRO", "rolling", 4, 9, 220, "fe_rust", "fe_plate", 3,
                              [("rock", 1.0), ("boulder", 0.5)], [("craters", 0.4, 28)]),
    "plate_mesas": RegionType("MESETAS DE PLACAS", "terraced", 30, 44, 280, "fe_plate", "fe_dark", 3,
                              [("rock", 0.6), ("spire", 0.4)]),
    "magnetic_spires": RegionType("AGUJAS MAGNÉTICAS", "rolling", 10, 12, 160, "fe_dark", "fe_plate", 3,
                                  [("spire", 2.0), ("rock", 0.4)], [("spikes", 1.2, 22)]),
    "rust_canyons": RegionType("CAÑONES DE ÓXIDO", "rolling", -6, 10, 140, "fe_rust", "fe_slag", 4,
                               [("rock", 1.0), ("boulder", 0.4)], [("canyons", 1.0, 30)]),
    "iron_mountains": RegionType("MONTES FERROSOS", "ridged", 50, 90, 360, "fe_plate", "fe_dark", 3,
                                 [("boulder", 0.6), ("rock", 0.8)], [("spikes", 0.5, 26)]),
    "slag_flats": RegionType("ESCORIALES", "flat", 2, 4, 140, "fe_slag", "fe_dark", 4,
                             [("vent", 0.8), ("rock", 0.6)], friction=0.85),
    # --- Umbra: mundo oscuro de metano y hongos luminosos
    "umbral_marsh": RegionType("CIÉNAGA UMBRÍA", "rolling", -4, 6, 110, "um_moss", "um_soil", 4,
                               [("fern", 1.4), ("mushroom", 1.6), ("dead_tree", 0.6), ("kelp", 1.6)]),
    "glow_forest": RegionType("BOSQUE LUMINOSO", "rolling", 12, 16, 170, "um_moss", "um_soil", 5,
                              [("mushroom", 3.2), ("dead_tree", 0.8), ("fern", 1.0)]),
    "black_dunes": RegionType("DUNAS NEGRAS", "dunes", 8, 12, 90, "um_sand", "um_sand", 6,
                              [("rock", 0.4), ("dead_tree", 0.3)]),
    "shadow_highlands": RegionType("ALTOS DE SOMBRA", "ridged", 28, 46, 240, "um_soil", "um_soil", 3,
                                   [("crystal", 0.6), ("rock", 1.0)], [("spikes", 0.6, 18)]),
    "methane_shore": RegionType("ORILLA DE METANO", "flat", 2, 3, 80, "um_sand", "um_sand", 6,
                                [("kelp", 1.2), ("mushroom", 0.6)]),
    "methane_sea": RegionType("MAR DE METANO", "rolling", -40, 10, 150, "um_sand", "um_soil", 3,
                              [("kelp", 2.0)]),
}


# --------------------------------------------------------------------------
# Recetas de los cinco planetas principales
# --------------------------------------------------------------------------
@dataclass
class Recipe:
    key: str
    subtitle: str
    regions: list              # [(tipo_región, peso angular)]
    sea_kind: str | None       # "water" | "lava" | "ice" | None
    sea_offset: float          # nivel del mar respecto al radio nominal
    atmosphere: tuple
    atmosphere_width: float
    clouds: tuple | None       # color base de nubes o None
    landmarks: list            # [(tipo, región, nombre)]
    resource: tuple            # (nombre, rampa de 4 tonos)
    resource_count: int
    face: str
    rivers: int = 0            # ríos estrechos tallados en tierra firme (con líquido del mar)
    lakes: int = 0             # lagos interiores por encima del nivel del mar
    ramp_overrides: dict = field(default_factory=dict)   # material -> rampa (p. ej. metano en vez de agua)


RECIPES = {
    "terra": Recipe(
        "terra", "MUNDO OCEÁNICO TEMPLADO",
        [("ocean", 0.20), ("beach", 0.03), ("grassland", 0.11), ("forest", 0.12), ("mountains", 0.12),
         ("hills", 0.05), ("desert", 0.10), ("beach", 0.03), ("ocean", 0.12), ("tundra", 0.07), ("grassland", 0.05)],
        "water", 0.0, (120, 190, 255), 22.0, (235, 240, 250),
        [("lighthouse", "beach", "FARO DEL CABO"), ("peak_flag", "mountains", "PICO ALBA")],
        ("COBRE", hexramp("5a2a14", "a0522a", "e08a48", "ffc890")), 16, "terra", rivers=3, lakes=2),
    "ignis": Recipe(
        "ignis", "MUNDO VOLCÁNICO",
        [("basalt_plains", 0.16), ("lava_fields", 0.15), ("volcanic_peaks", 0.15), ("ash_desert", 0.14),
         ("obsidian_ridges", 0.14), ("caldera_land", 0.16), ("lava_fields", 0.10)],
        "lava", -4.0, (255, 110, 60), 18.0, (70, 56, 60),
        [("caldera", "caldera_land", "GRAN CALDERA"), ("obsidian_arch", "obsidian_ridges", "ARCO DE OBSIDIANA")],
        ("OBSIDIANA", hexramp("1a1028", "3a2a5e", "7a5ab0", "c8a8ff")), 14, "ignis"),
    "cryon": Recipe(
        "cryon", "GIGANTE HELADO",
        [("frozen_sea", 0.20), ("glacier", 0.17), ("ice_spires", 0.14), ("snow_tundra", 0.13),
         ("crevasse_field", 0.13), ("frozen_sea", 0.11), ("snow_hills", 0.12)],
        "ice", -2.0, (170, 220, 255), 20.0, (225, 238, 255),
        [("ice_spire", "ice_spires", "AGUJA BOREAL"), ("ice_ribs", "frozen_sea", "COSTILLAR HELADO")],
        ("HIELO AZUL", hexramp("1a3a7a", "3a7ad0", "8ad0ff", "e8fcff")), 16, "cryon"),
    "verdant": Recipe(
        "verdant", "MUNDO SELVÁTICO",
        [("jungle", 0.17), ("meadow", 0.10), ("deep_forest", 0.15), ("swamp", 0.10), ("lake", 0.08),
         ("verdant_hills", 0.12), ("flower_fields", 0.08), ("jungle", 0.10), ("deep_forest", 0.10)],
        "water", -6.0, (140, 255, 170), 24.0, (230, 250, 236),
        [("mother_tree", "jungle", "ÁRBOL MADRE"), ("stone_circle", "meadow", "CÍRCULO DE PIEDRA")],
        ("JADE", hexramp("0e3a24", "1f7a4a", "4cc47a", "b8ffd0")), 18, "verdant", rivers=4, lakes=1),
    "titan": Recipe(
        "titan", "MUNDO ROCOSO COLOSAL",
        [("highlands", 0.16), ("crater_field", 0.18), ("canyon", 0.12), ("giant_mountains", 0.18),
         ("titan_plains", 0.14), ("badlands", 0.12), ("crater_field", 0.10)],
        None, 0.0, (230, 190, 150), 14.0, None,
        [("titan_peak", "giant_mountains", "MONTE TITÁN"), ("abyss_crater", "crater_field", "CRÁTER ABISAL")],
        ("HIERRO", hexramp("2a2a34", "5a5a6e", "9a9ab4", "e0e0f0")), 18, "titan"),
    # --- Planetas exteriores (más allá del cinturón de asteroides)
    "selenita": Recipe(
        "selenita", "MUNDO DE CRISTAL",
        [("crystal_plains", 0.20), ("geode_basins", 0.16), ("prism_spires", 0.16), ("glass_dunes", 0.16),
         ("shard_ridges", 0.16), ("crystal_plains", 0.16)],
        None, 0.0, (170, 160, 255), 16.0, (200, 196, 240),
        [("crystal_cathedral", "prism_spires", "CATEDRAL DE CUARZO"), ("geode", "geode_basins", "GRAN GEODA")],
        ("CRISTAL ESTELAR", hexramp("2a3a8a", "5a8ae0", "a8e0ff", "ffffff")), 16, "selenita"),
    "ferrum": Recipe(
        "ferrum", "COLOSO METÁLICO",
        [("iron_plains", 0.18), ("plate_mesas", 0.14), ("magnetic_spires", 0.14), ("rust_canyons", 0.14),
         ("iron_mountains", 0.16), ("slag_flats", 0.12), ("iron_plains", 0.12)],
        None, 0.0, (210, 170, 140), 12.0, None,
        [("iron_monolith", "plate_mesas", "MONOLITO FÉRREO"), ("magnet_arch", "magnetic_spires", "ARCO MAGNÉTICO")],
        ("TITANIO", hexramp("2a3040", "5a6a84", "a0b4cc", "eef6ff")), 24, "ferrum"),
    "umbra": Recipe(
        "umbra", "MUNDO SOMBRÍO DE METANO",
        [("methane_sea", 0.18), ("methane_shore", 0.04), ("umbral_marsh", 0.14), ("glow_forest", 0.16),
         ("shadow_highlands", 0.14), ("black_dunes", 0.12), ("methane_shore", 0.04), ("glow_forest", 0.10),
         ("methane_sea", 0.08)],
        "water", -4.0, (120, 230, 200), 20.0, (70, 60, 90),
        [("glow_tree", "glow_forest", "ÁRBOL LUMÍNICO"), ("obelisk", "shadow_highlands", "OBELISCO NEGRO")],
        ("XENOLITO", hexramp("3a1050", "7a2aa0", "c070e0", "f4d0ff")), 16, "umbra",
        rivers=3, lakes=3,
        ramp_overrides={"water": hexramp("0a0c0e", "12181a", "1a2626", "243634", "324a44", "466256"),
                        "shallow": hexramp("12181a", "1a2626", "243634", "324a44", "466256", "5e7e6c")}),
}


# --------------------------------------------------------------------------
# Datos generados
# --------------------------------------------------------------------------
@dataclass
class Landmark:
    name: str
    kind: str
    angle: float
    discovered: bool = False


@dataclass
class ResourceNode:
    angle: float
    collected: bool = False
    phase: float = 0.0
    mineral: str = ""          # clave de economy.MINERALS (se asigna al crear el planeta)
    amount: int = 1            # unidades por recogida
    respawn: float = 0.0       # s restantes hasta volver a estar disponible


@dataclass
class LargeWorld:
    recipe: Recipe
    heights: np.ndarray
    sea_level: np.ndarray          # nivel del líquido por muestra (0 = sin líquido)
    sea_kind: int                  # 0 nada, 1 agua, 2 lava (el hielo es terreno)
    region_id: np.ndarray          # índice de región por muestra
    region_names: list
    surface_mat: np.ndarray        # índice de material por muestra
    subsoil_mat: np.ndarray
    topsoil: np.ndarray
    friction: np.ndarray
    materials: list                # nombres de material (índice -> nombre)
    decorations: list
    landmarks: list
    resources: list
    geyser_angles: list
    biome: Biome


def _periodic_noise(theta: np.ndarray, R: float, wavelength: float, rng) -> np.ndarray:
    n = max(3, int(round(TAU * R / wavelength)))
    vals = rng.uniform(-1.0, 1.0, n)
    x = theta / TAU * n
    i0 = np.floor(x).astype(np.int64)
    f = x - i0
    s = f * f * (3.0 - 2.0 * f)
    return vals[i0 % n] * (1.0 - s) + vals[(i0 + 1) % n] * s


def _fractal(theta, R, wavelength, rng, octaves=3):
    out = np.zeros_like(theta)
    amp, wl, norm = 1.0, wavelength, 0.0
    for _ in range(octaves):
        out += amp * _periodic_noise(theta, R, wl, rng)
        norm += amp
        amp *= 0.5
        wl *= 0.5
    return out / norm


def _region_profile(rt: RegionType, theta, R, rng) -> np.ndarray:
    n = _fractal(theta, R, rt.wavelength, rng)
    if rt.style == "flat":
        return rt.base + rt.amp * n
    if rt.style == "rolling":
        return rt.base + rt.amp * n
    if rt.style == "ridged":
        ridge = (1.0 - np.abs(n)) ** 2
        detail = _fractal(theta, R, rt.wavelength * 0.3, rng, 2)
        return rt.base - rt.amp * 0.3 + rt.amp * ridge + rt.amp * 0.12 * detail
    if rt.style == "dunes":
        s = theta * R / rt.wavelength * TAU + 2.0 * n
        return rt.base + rt.amp * (0.5 + 0.5 * np.sin(s)) ** 1.6 + 3 * n
    if rt.style == "terraced":
        v = rt.base + rt.amp * n
        step = max(6.0, rt.amp * 0.45)
        k = np.floor(v / step)
        fr = v / step - k
        return (k + fr ** 5) * step
    return rt.base + rt.amp * n


def _circular_blur(arr: np.ndarray, width: int) -> np.ndarray:
    if width <= 1:
        return arr
    k = np.ones(width) / width
    n = arr.shape[-1]
    ext = np.concatenate([arr[..., -width:], arr, arr[..., :width]], axis=-1)
    if arr.ndim == 1:
        return np.convolve(ext, k, mode="same")[width:width + n]
    return np.stack([np.convolve(row, k, mode="same")[width:width + n] for row in ext])


def _bump(theta, center, half_width):
    d = (theta - center + math.pi) % TAU - math.pi
    t = np.clip(d / half_width, -1.0, 1.0)
    return np.where(np.abs(d) < half_width, np.cos(t * math.pi / 2) ** 2, 0.0)


def _limit_slope(h, limit: float = 0.95, iterations: int = 4000):
    """Suaviza solo los tramos más empinados que el límite caminable."""
    dth = TAU / len(h)
    for _ in range(iterations):
        dh = (np.roll(h, -1) - np.roll(h, 1)) / (2 * dth)
        steep = np.abs(dh) / h > limit
        if not steep.any():
            break
        m = steep | np.roll(steep, 1) | np.roll(steep, -1)
        sm = 0.25 * np.roll(h, 1) + 0.5 * h + 0.25 * np.roll(h, -1)
        h = np.where(m, sm, h)
    return h


def _slope_max(h) -> float:
    dth = TAU / len(h)
    return float((np.abs(np.roll(h, -1) - np.roll(h, 1)) / (2 * dth) / h).max())


def _clamp_slope(h, limit: float = 0.95):
    """Garantiza la pendiente máxima de forma exacta (tras el suavizado de _limit_slope).

    El suavizado local converge muy despacio en acantilados altos (hace falta del orden de
    anchura² iteraciones). Aquí se recorre el perfil en los dos sentidos y se **eleva** el lado
    bajo de cada escalón demasiado alto, formando un talud: nunca se baja terreno, así que no
    aparece tierra nueva bajo el mar. Sin efecto si el perfil ya cumple el límite.
    """
    if _slope_max(h) <= limit + 1e-3:
        return h
    h = np.array(h, dtype=float)
    n = len(h)
    k = limit * 0.98 * (TAU / n)              # subida máxima por muestra, relativa al radio
    for _ in range(8):
        for order in (range(2 * n), range(2 * n - 1, -1, -1)):
            step = 1 if order.step > 0 else -1
            for j in order:
                i, prev = j % n, (j - step) % n
                lo = h[prev] - k * h[prev]
                if h[i] < lo:
                    h[i] = lo
        if _slope_max(h) <= limit + 1e-3:
            break
    return h


def _settle_water(h, sea_level, sea_abs, max_rounds: int = 50):
    """Asienta el agua tras modificar el relieve.

    * Todo punto por debajo del nivel del mar vuelve a ser mar (como al generarlo).
    * Una charca interior (lago o río) nunca supera su orilla seca más baja: si el
      suavizado bajó una orilla, el nivel baja con ella y se vacía lo que queda por encima.
    """
    s = np.where(h < sea_abs, np.maximum(sea_level, sea_abs), sea_level)
    s = np.where((s > 0) & (s <= h), 0.0, s)
    n = len(h)
    for _ in range(max_rounds):
        wet = s > 0
        if wet.all() or not wet.any():
            break
        changed = False
        # Recorre cada tramo mojado contiguo empezando justo después de un punto seco.
        start = int(np.argmin(wet))
        i = 0
        while i < n:
            j = (start + i) % n
            if not wet[j]:
                i += 1
                continue
            k = i
            while k < n and wet[(start + k) % n]:
                k += 1
            idx = (start + np.arange(i, k)) % n
            left, right = (start + i - 1) % n, (start + k) % n
            bank = min(h[left], h[right])
            level = float(s[idx].max())
            if level > bank and level > sea_abs + 1e-6:
                new = max(float(bank), sea_abs) if (h[idx] < sea_abs).any() else float(bank)
                s[idx] = np.where(h[idx] < new, new, 0.0)
                changed = True
            i = k
        if not changed:
            break
    return s


def _carve_hydrology(h, sea_level, theta, R, sea_abs, recipe, landmarks, rng):
    """Talla ríos (valles estrechos) y lagos (cuencas anchas) en tierra firme y los llena.

    El nivel de cada uno queda unas unidades por debajo de su orilla más baja,
    así que el agua nunca "flota" sobre el terreno. Las pendientes resultantes
    se mantienen caminables (las paredes son curvas cos² suaves).
    """
    n = len(h)
    dth = TAU / n
    taken = [lm.angle for lm in landmarks]
    jobs = [("lake", recipe.lakes), ("river", recipe.rivers)]
    for kind, count in jobs:
        made = 0
        for _try in range(1200):
            if made >= count:
                break
            c = float(rng.uniform(0, TAU))
            hw = (rng.uniform(60, 100) if kind == "lake" else rng.uniform(15, 22)) / R
            i = int(c / dth) % n
            span = int(hw * 1.6 / dth)
            idx = np.arange(i - span, i + span + 1) % n
            seg = h[idx]
            if (sea_level[idx] > 0).any() or seg.min() < sea_abs + 8:
                continue
            if seg.max() - seg.min() > (55 if kind == "lake" else 40):
                continue
            if any(abs((c - b + math.pi) % TAU - math.pi) * R < 160 for b in taken):
                continue
            depth = rng.uniform(18, 26) if kind == "lake" else rng.uniform(7, 10)
            bump = _bump(theta, c, hw)
            h = h - depth * bump
            edge = np.array([int((c - hw) / dth) % n, int((c + hw) / dth) % n])
            level = float(min(h[edge[0]], h[edge[1]])) - (4.0 if kind == "lake" else 2.5)
            fill = (bump > 0) & (h < level)
            sea_level = np.where(fill, np.maximum(sea_level, level), sea_level)
            taken.append(c)
            made += 1
    return h, sea_level


def generate_large_world(recipe_key: str, radius: float, seed: int) -> LargeWorld:
    recipe = RECIPES[recipe_key]
    rng = np.random.default_rng(seed)
    R = float(radius)
    n = int(TAU * R / 0.5)
    theta = np.linspace(0.0, TAU, n, endpoint=False)

    # --- Regiones y sus arcos ---------------------------------------------
    weights = np.array([w for _, w in recipe.regions], dtype=np.float64)
    weights /= weights.sum()
    start = rng.uniform(0, TAU)
    bounds = start + np.concatenate([[0.0], np.cumsum(weights)]) * TAU
    arcs = []
    region_id = np.zeros(n, dtype=np.int32)
    for k, (key, _) in enumerate(recipe.regions):
        a0, a1 = bounds[k], bounds[k + 1]
        arcs.append((key, a0, a1))
        rel = (theta - a0) % TAU
        region_id[rel < (a1 - a0)] = k
    keys = [k for k, _ in recipe.regions]
    region_names = [REGIONS[k].name for k in keys]

    # --- Relieve: cada región su perfil, bordes mezclados -------------------
    onehot = np.zeros((len(keys), n))
    onehot[region_id, np.arange(n)] = 1.0
    feather = max(3, int(70.0 / 0.5))
    w = _circular_blur(_circular_blur(onehot, feather), feather)
    w /= w.sum(0, keepdims=True)
    profiles = np.stack([_region_profile(REGIONS[k], theta, R, rng) for k in keys])
    h = R + (w * profiles).sum(0)

    # --- Rasgos locales: cráteres, grietas, picos, cañones ------------------
    for k, (key, a0, a1) in enumerate(arcs):
        rt = REGIONS[key]
        arc_len = (a1 - a0) * R
        for kind, density, size in rt.features:
            count = max(1, int(round(density * arc_len / 1000.0 * 3)))
            for _ in range(count):
                c = rng.uniform(a0 + 0.1 * (a1 - a0), a1 - 0.1 * (a1 - a0))
                sz = size * rng.uniform(0.6, 1.4)
                if kind == "craters":
                    hw = sz * 1.5 / R
                    bowl = _bump(theta, c, sz / R)
                    rim = _bump(theta, c, hw) - bowl
                    h += -sz * 0.7 * bowl + sz * 0.22 * rim
                elif kind == "crevasses":
                    h -= sz * 1.6 * _bump(theta, c, sz * 0.35 / R)
                elif kind == "spikes":
                    h += sz * 1.4 * _bump(theta, c, sz * 0.8 / R)
                elif kind == "canyons":
                    h -= sz * 1.8 * _bump(theta, c, sz * 1.2 / R)

    # --- Hitos con relieve propio -------------------------------------------
    landmarks = []
    for kind, region_key, name in recipe.landmarks:
        idx = [i for i, a in enumerate(arcs) if a[0] == region_key]
        key, a0, a1 = arcs[idx[0]]
        c = (a0 + a1) / 2.0
        if kind == "caldera":
            h += 70 * _bump(theta, c, 190 / R) - 46 * _bump(theta, c, 45 / R)
        elif kind == "titan_peak":
            h += 120 * _bump(theta, c, 260 / R)
        elif kind == "abyss_crater":
            h += -85 * _bump(theta, c, 120 / R) + 26 * (_bump(theta, c, 170 / R) - _bump(theta, c, 120 / R))
        elif kind == "peak_flag":
            h += 22 * _bump(theta, c, 120 / R)
        elif kind == "crystal_cathedral":
            h += 40 * _bump(theta, c, 160 / R)
        elif kind == "geode":
            h += -50 * _bump(theta, c, 90 / R) + 18 * (_bump(theta, c, 140 / R) - _bump(theta, c, 90 / R))
        elif kind == "iron_monolith":
            h = h * (1 - _bump(theta, c, 90 / R)) + (R + 34) * _bump(theta, c, 90 / R)
        landmarks.append(Landmark(name, kind, float(c)))

    # --- Mar helado: el hielo rellena las cuencas y es terreno sólido -------
    sea_kind = {"water": 1, "lava": 2}.get(recipe.sea_kind, 0)
    sea_abs = R + recipe.sea_offset
    frozen = np.zeros(n, dtype=bool)
    if recipe.sea_kind == "ice":
        frozen = h < sea_abs
        h = np.maximum(h, sea_abs)

    # --- Pendiente máxima caminable -----------------------------------------
    dth = TAU / n
    h = _limit_slope(h)
    if recipe.sea_kind == "ice":
        h = np.maximum(h, sea_abs)
        frozen = frozen | (np.abs(h - sea_abs) < 0.01)

    # El cráter de la caldera se llena de lava aunque esté por encima del mar.
    sea_level = np.zeros(n)
    if sea_kind:
        sea_level = np.where(h < sea_abs, sea_abs, 0.0)
    for lm in landmarks:
        if lm.kind == "caldera":
            near = _bump(theta, lm.angle, 40 / R) > 0
            rim = float(h[near].max()) - 14.0
            sea_level = np.where(near & (h < rim), np.maximum(sea_level, rim), sea_level)

    # --- Ríos y lagos interiores (agua por encima del nivel del mar) ---------
    if sea_kind == 1 and (recipe.rivers or recipe.lakes):
        h, sea_level = _carve_hydrology(h, sea_level, theta, R, sea_abs, recipe, landmarks, rng)
        h = _limit_slope(h)
        # El suavizado puede bajar costas por debajo del mar o de un lago ya llenado:
        # se vuelve a asentar el agua para que nunca quede un muro de agua sobre tierra seca.
        sea_level = _settle_water(h, sea_level, sea_abs)

    # --- Garantía final de pendiente caminable (acantilados que el suavizado no alcanzó) ---
    if _slope_max(h) > 0.95 + 1e-3:
        h = _clamp_slope(h)
        if recipe.sea_kind == "ice":
            frozen = frozen | (np.abs(h - sea_abs) < 0.01)
        if sea_kind:
            sea_level = _settle_water(h, sea_level, sea_abs)

    # --- Materiales -----------------------------------------------------------
    names: list[str] = []

    def mat(name):
        if name not in names:
            names.append(name)
        return names.index(name)

    for base in ("rock", "core", "water", "lava", "cloud"):
        mat(base)
    surf = np.array([mat(REGIONS[k].surface) for k in keys], dtype=np.int32)[region_id]
    sub = np.array([mat(REGIONS[k].subsoil) for k in keys], dtype=np.int32)[region_id]
    tops = np.array([REGIONS[k].topsoil for k in keys])[region_id]
    fric = np.array([REGIONS[k].friction for k in keys])[region_id]
    if recipe.sea_kind == "water":
        under = sea_level > h + 1
        surf = np.where(under, mat("um_sand" if recipe.key == "umbra" else "sand"), surf)
    if recipe.sea_kind == "ice":
        surf = np.where(frozen, mat("ice"), surf)
        fric = np.where(frozen, 0.0, fric)
    if recipe.sea_kind == "lava":
        under = h < sea_abs - 1
        surf = np.where(under, mat("basalt"), surf)
    for m in ("sand", "basalt", "ice", "snow", "deep_ice", "titan_dark", "titan_rock", "grass",
              "forest", "jungle", "shallow", "obsidian", "ash", "desert", "meadow", "titan_red"):
        mat(m)
    face_extra = {"selenita": ("sel_dust", "sel_crystal", "sel_glass", "sel_glow"),
                  "ferrum": ("fe_plate", "fe_rust", "fe_dark", "fe_slag"),
                  "umbra": ("um_soil", "um_moss", "um_sand", "um_glow")}
    for m in face_extra.get(recipe.face, ()):
        mat(m)

    biome = Biome(
        key=recipe.key, subtitle=recipe.subtitle,
        core=MATERIALS["rock"], crust=MATERIALS[REGIONS[keys[0]].surface],
        detail=MATERIALS["rock"], atmosphere=recipe.atmosphere, style="large",
        decor_colors=DECOR_COLORS, emissive_roles=DECOR_EMISSIVE)

    # --- Decoración ---------------------------------------------------------
    slopes = (np.roll(h, -1) - np.roll(h, 1)) / (2 * dth)
    decorations = []
    landmark_angles = [lm.angle for lm in landmarks]
    aquatic = {"kelp"}
    for k, (key, a0, a1) in enumerate(arcs):
        rt = REGIONS[key]
        arc_len = (a1 - a0) * R
        for kind, density in rt.decor:
            count = int(round(density * DECOR_DENSITY * arc_len / 100.0))
            for _ in range(count * 3):
                if count <= 0:
                    break
                a = float(rng.uniform(a0, a1)) % TAU
                i = int(a / TAU * n) % n
                if abs(slopes[i]) / h[i] > 0.55:
                    continue
                wet = sea_kind == 1 and sea_level[i] > h[i] + 2
                hot = sea_kind == 2 and sea_level[i] > h[i]
                if hot or (wet != (kind in aquatic)):
                    continue
                if any(abs((a - b + math.pi) % TAU - math.pi) * R < 40 for b in landmark_angles):
                    continue
                decorations.append(make_large_decoration(kind, a, rng))
                count -= 1
    # Árboles altos procedurales (etapa 21), con su propio generador de azar.
    from flora import place_trees
    decorations += place_trees(arcs, h, sea_level, sea_kind, slopes, R, landmark_angles, seed)

    for lm in landmarks:
        decorations.append(make_landmark(lm, rng))

    # --- Recursos -------------------------------------------------------------
    resources = []
    tries = 0
    while len(resources) < recipe.resource_count and tries < 2000:
        tries += 1
        a = float(rng.uniform(0, TAU))
        i = int(a / TAU * n) % n
        if sea_kind == 2 and sea_level[i] > h[i]:
            continue
        if any(abs((a - r.angle + math.pi) % TAU - math.pi) * R < 120 for r in resources):
            continue
        resources.append(ResourceNode(a, phase=float(rng.uniform(0, TAU))))

    # --- Géiseres naturales (zonas volcánicas y la caldera) -----------------
    geyser_angles = []
    for k, (key, a0, a1) in enumerate(arcs):
        if key in ("caldera_land", "volcanic_peaks", "lava_fields") or (key == "glacier"):
            for _ in range(1 if key == "glacier" else 2):
                for _try in range(30):
                    a = float(rng.uniform(a0, a1)) % TAU
                    i = int(a / TAU * n) % n
                    if sea_level[i] > h[i] or abs(slopes[i]) / h[i] > 0.3:
                        continue
                    geyser_angles.append(a)
                    break

    decorations.sort(key=lambda d: d.angle)
    return LargeWorld(recipe, h, sea_level, sea_kind, region_id, region_names, surf, sub, tops, fric,
                      names, decorations, landmarks, resources, geyser_angles, biome)


# --------------------------------------------------------------------------
# Decoración de mundos grandes
# --------------------------------------------------------------------------
def make_large_decoration(kind: str, angle: float, rng) -> Decoration:
    if kind in ("tree", "grass", "rock", "crystal", "spire", "cactus", "vent", "mushroom"):
        d = make_decoration(kind, angle, rng)
        if kind == "tree":
            # Árboles de mundo grande: más altos.
            d.parts = [(p[0], p[1], [(x * 1.4, y * 1.5) for x, y in p[2]]) if p[0] == "poly" else
                       ((p[0], p[1], (p[2][0] * 1.4, p[2][1] * 1.5), p[3] * 1.4) if p[0] == "circle" else p)
                       for p in d.parts]
            d.height *= 1.5
        return d
    d = Decoration(kind, angle, phase=float(rng.uniform(0, TAU)))
    if kind == "pine":
        h = rng.uniform(14, 26)
        d.parts.append(("poly", "trunk", [(-0.8, -1), (0.8, -1), (0.6, h * 0.4), (-0.6, h * 0.4)]))
        w = h * 0.32
        for i in range(3):
            y0 = h * (0.22 + i * 0.22)
            ww = w * (1.0 - i * 0.25)
            d.parts.append(("poly", "pine", [(-ww, y0), (ww, y0), (0, y0 + h * 0.42)]))
        d.height = h
        d.sway = 0.15
    elif kind == "palm":
        h = rng.uniform(16, 24)
        bend = rng.uniform(-4, 4)
        d.parts.append(("line", "trunk", (0, -1), (bend, h), 2))
        for a in (-2.6, -2.0, -1.1, -0.5, 0.2):
            ln = rng.uniform(7, 10)
            d.parts.append(("line", "palm", (bend, h), (bend + math.cos(a + 1.57) * ln, h + math.sin(a + 1.57) * ln * 0.5 - 2), 2))
        d.height = h
        d.sway = 0.4
    elif kind == "bush":
        r = rng.uniform(3, 5)
        d.parts.append(("circle", "leaf", (-r * 0.6, r * 0.6), r * 0.8))
        d.parts.append(("circle", "leaf", (r * 0.6, r * 0.5), r * 0.7))
        d.parts.append(("circle", "leaf", (0, r), r))
        d.height = r * 2
        d.sway = 0.2
    elif kind == "flower":
        for _ in range(int(rng.integers(2, 5))):
            x = rng.uniform(-4, 4)
            hh = rng.uniform(2.5, 5)
            role = "flower" if rng.random() < 0.6 else "flower2"
            d.parts.append(("line", "grass", (x, -0.5), (x, hh), 1))
            d.parts.append(("circle", role, (x, hh + 0.6), 1.2))
        d.height = 5
        d.sway = 0.8
    elif kind == "fern":
        for s in (-1, 1):
            for i in range(3):
                ln = rng.uniform(4, 7)
                d.parts.append(("line", "leaf", (0, 0), (s * ln * (0.5 + i * 0.25), ln * (1.0 - i * 0.2)), 1))
        d.height = 7
        d.sway = 0.6
    elif kind == "giant_tree":
        h = rng.uniform(40, 60)
        d.parts.append(("poly", "trunk", [(-4, -2), (4, -2), (2.4, h), (-2.4, h)]))
        d.parts.append(("line", "trunk", (0, h * 0.6), (-9, h * 0.8), 2))
        d.parts.append(("line", "trunk", (0, h * 0.7), (10, h * 0.88), 2))
        for _ in range(7):
            d.parts.append(("circle", "leaf", (rng.uniform(-14, 14), h + rng.uniform(-6, 10)), rng.uniform(7, 11)))
        d.height = h + 20
        d.sway = 0.1
    elif kind == "dead_tree":
        h = rng.uniform(8, 14)
        d.parts.append(("line", "dead", (0, -1), (0, h), 2))
        for s in (-1, 1):
            y = h * rng.uniform(0.5, 0.8)
            d.parts.append(("line", "dead", (0, y), (s * rng.uniform(3, 6), y + rng.uniform(2, 5)), 1))
        d.height = h
    elif kind == "kelp":
        h = rng.uniform(8, 20)
        x = 0.0
        y = -1.0
        for i in range(5):
            nx = x + rng.uniform(-2, 2)
            ny = y + h / 5
            d.parts.append(("line", "kelp", (x, y), (nx, ny), 2 if i < 2 else 1))
            x, y = nx, ny
        d.height = h
        d.sway = 1.4
    elif kind == "ice_spike":
        h = rng.uniform(8, 22)
        w = h * 0.22
        d.parts.append(("poly", "ice", [(-w, -1), (w, -1), (w * 0.2, h), (-w * 0.1, h * 0.9)]))
        d.height = h
    elif kind == "obsidian":
        for _ in range(int(rng.integers(2, 4))):
            x0 = rng.uniform(-4, 4)
            ln = rng.uniform(5, 14)
            tilt = rng.uniform(-0.4, 0.4)
            d.parts.append(("poly", "obsidian", [(x0 - 1.8, -1), (x0 + 1.8, -1), (x0 + math.sin(tilt) * ln, ln)]))
        d.height = 12
    elif kind == "lava_rock":
        w = rng.uniform(3, 6)
        hh = rng.uniform(2, 4)
        d.parts.append(("poly", "rock", [(-w, -1), (-w * 0.6, hh), (w * 0.5, hh * 1.1), (w, -1)]))
        d.parts.append(("line", "glow", (-w * 0.4, hh * 0.4), (w * 0.3, hh * 0.7), 1))
        d.height = hh
    elif kind == "boulder":
        w = rng.uniform(7, 12)
        hh = rng.uniform(5, 9)
        pts = [(-w, -2)]
        for i in range(9):
            a = math.pi * i / 8
            pts.append((-math.cos(a) * w * rng.uniform(0.85, 1.1), math.sin(a) * hh * rng.uniform(0.85, 1.1)))
        pts.append((w, -2))
        d.parts.append(("poly", "stone", pts))
        d.height = hh
    return d


def make_landmark(lm: Landmark, rng) -> Decoration:
    d = Decoration("landmark:" + lm.kind, lm.angle, phase=0.0)
    p = d.parts
    k = lm.kind
    if k == "lighthouse":
        p.append(("poly", "stone", [(-10, -2), (10, -2), (8, 6), (-8, 6)]))
        p.append(("poly", "white", [(-6, 6), (6, 6), (4, 52), (-4, 52)]))
        for y in (14, 30):
            p.append(("poly", "paint", [(-5.6, y), (5.6, y), (5.2, y + 8), (-5.2, y + 8)]))
        p.append(("poly", "metal", [(-5, 52), (5, 52), (5, 54), (-5, 54)]))
        p.append(("circle", "beacon", (0, 58), 3.5))
        p.append(("poly", "paint", [(-5, 61), (5, 61), (0, 67)]))
        d.height = 67
    elif k == "peak_flag":
        p.append(("line", "metal", (0, -1), (0, 26), 1))
        p.append(("poly", "paint", [(0, 26), (11, 22.5), (0, 19)]))
        p.append(("poly", "stone", [(-5, -2), (5, -2), (3, 3), (-3, 3)]))
        d.height = 26
    elif k == "caldera":
        p.append(("circle", "glow", (0, 2), 3.0))
        d.height = 4
    elif k == "obsidian_arch":
        p.append(("poly", "obsidian", [(-34, -2), (-22, -2), (-20, 40), (-30, 44)]))
        p.append(("poly", "obsidian", [(22, -2), (34, -2), (30, 44), (20, 40)]))
        p.append(("poly", "obsidian", [(-30, 40), (30, 40), (26, 52), (0, 56), (-26, 52)]))
        p.append(("line", "glow", (-26, 46), (26, 46), 1))
        d.height = 56
    elif k == "ice_spire":
        p.append(("poly", "ice", [(-16, -3), (16, -3), (5, 70), (0, 92), (-4, 74)]))
        p.append(("poly", "crystal", [(-6, -3), (6, -3), (1.5, 60), (0, 84)]))
        p.append(("poly", "ice", [(14, -3), (26, -3), (22, 30)]))
        p.append(("poly", "ice", [(-26, -3), (-14, -3), (-24, 26)]))
        d.height = 92
    elif k == "ice_ribs":
        for i in range(7):
            x = -36 + i * 12
            hh = 22 - abs(i - 3) * 4
            p.append(("line", "bone", (x, -2), (x + 4, hh), 2))
            p.append(("line", "bone", (x + 4, hh), (x + 9, hh - 4), 2))
        p.append(("line", "bone", (-40, 1), (44, 1), 2))
        p.append(("circle", "bone", (50, 5), 6))
        d.height = 24
    elif k == "mother_tree":
        hh = 120
        p.append(("poly", "trunk", [(-16, -4), (16, -4), (9, hh * 0.6), (6, hh), (-6, hh), (-9, hh * 0.6)]))
        for s in (-1, 1):
            p.append(("line", "trunk", (0, hh * 0.55), (s * 34, hh * 0.78), 4))
            p.append(("line", "trunk", (0, hh * 0.75), (s * 26, hh * 0.98), 3))
        for _ in range(16):
            p.append(("circle", "leaf", (rng.uniform(-48, 48), hh + rng.uniform(-22, 22)), rng.uniform(12, 20)))
        for _ in range(6):
            p.append(("circle", "glow", (rng.uniform(-40, 40), hh + rng.uniform(-18, 18)), 1.5))
        d.height = hh + 40
    elif k == "stone_circle":
        for i in range(7):
            x = -42 + i * 14
            hh = rng.uniform(14, 22)
            p.append(("poly", "stone", [(x - 3.5, -2), (x + 3.5, -2), (x + 3, hh), (x - 3, hh + 1)]))
        p.append(("poly", "stone", [(-25, 22), (25, 22), (25, 26), (-25, 26)]))
        p.append(("circle", "beacon", (0, 8), 2.5))
        d.height = 26
    elif k == "titan_peak":
        p.append(("poly", "metal", [(-3, -1), (3, -1), (2, 40), (-2, 40)]))
        p.append(("circle", "beacon", (0, 43), 3))
        p.append(("poly", "stone", [(-9, -2), (9, -2), (6, 4), (-6, 4)]))
        d.height = 46
    elif k == "abyss_crater":
        p.append(("poly", "metal", [(-6, -1), (6, -1), (3, 18), (-3, 18)]))
        p.append(("circle", "beacon", (0, 21), 3))
        d.height = 24
    elif k == "crystal_cathedral":
        for x, hh, w in ((-30, 46, 7), (-16, 70, 9), (0, 104, 12), (15, 78, 9), (29, 52, 7), (40, 30, 5)):
            p.append(("poly", "crystal", [(x - w, -3), (x + w, -3), (x + w * 0.4, hh * 0.85), (x, hh),
                                          (x - w * 0.4, hh * 0.85)]))
            p.append(("line", "beacon", (x, 2), (x, hh * 0.8), 1))
        d.height = 104
    elif k == "geode":
        for i in range(9):
            a = -1.1 + i * 0.275
            x, hh = math.sin(a) * 34, 10 + rng.uniform(6, 16)
            p.append(("poly", "crystal", [(x - 3, -2), (x + 3, -2), (x + math.sin(a) * 6, hh)]))
        p.append(("circle", "beacon", (0, 4), 2.5))
        d.height = 28
    elif k == "iron_monolith":
        p.append(("poly", "metal", [(-9, -2), (9, -2), (8, 96), (-8, 96)]))
        p.append(("poly", "stone", [(-9, 96), (9, 96), (0, 108)]))
        for y in (20, 44, 68):
            p.append(("line", "beacon", (-7, y), (7, y), 1))
        p.append(("poly", "metal", [(-22, -2), (22, -2), (18, 6), (-18, 6)]))
        d.height = 108
    elif k == "magnet_arch":
        for i in range(13):
            a = math.pi * i / 12
            x, y = -math.cos(a) * 36, math.sin(a) * 40
            p.append(("circle", "metal", (x, y), 4.5))
        p.append(("line", "beacon", (-30, 20), (30, 20), 1))
        p.append(("circle", "beacon", (0, 40), 2.5))
        d.height = 46
    elif k == "glow_tree":
        hh = 80
        p.append(("poly", "stem", [(-8, -3), (8, -3), (4, hh), (-4, hh)]))
        for s in (-1, 1):
            p.append(("line", "stem", (0, hh * 0.5), (s * 26, hh * 0.72), 3))
        for _ in range(9):
            p.append(("circle", "cap", (rng.uniform(-34, 34), hh + rng.uniform(-14, 14)), rng.uniform(8, 14)))
        for _ in range(10):
            p.append(("circle", "glow", (rng.uniform(-30, 30), hh + rng.uniform(-14, 14)), 1.5))
        d.height = hh + 28
    elif k == "obelisk":
        p.append(("poly", "obsidian", [(-7, -2), (7, -2), (4, 64), (0, 74), (-4, 64)]))
        p.append(("line", "cap", (0, 6), (0, 60), 1))
        p.append(("poly", "obsidian", [(-14, -2), (14, -2), (11, 5), (-11, 5)]))
        d.height = 74
    return d


# --------------------------------------------------------------------------
# Cara del planeta (textura cartesiana que se ve en el disco)
# --------------------------------------------------------------------------
def _grid_worley(X, Y, cell: float, seed: int):
    """Ruido celular con una semilla por celda (F1, F2) – coste O(9·texels)."""
    rng = np.random.default_rng(seed)
    gx = np.floor(X / cell).astype(np.int64)
    gy = np.floor(Y / cell).astype(np.int64)
    lut_size = 64
    jitter = rng.uniform(0.1, 0.9, (lut_size, lut_size, 2))
    f1 = np.full(np.broadcast(X, Y).shape, 1e9, dtype=np.float32)
    f2 = f1.copy()
    for ox in (-1, 0, 1):
        for oy in (-1, 0, 1):
            cx = gx + ox
            cy = gy + oy
            j = jitter[cx % lut_size, cy % lut_size]
            px = (cx + j[..., 0]) * cell
            py = (cy + j[..., 1]) * cell
            d = np.sqrt((X - px) ** 2 + (Y - py) ** 2).astype(np.float32)
            f2 = np.where(d < f1, f1, np.minimum(f2, d))
            f1 = np.minimum(f1, d)
    return f1, f2


def build_face(world: LargeWorld, radius: float, ext_units: float, texel: float, seed: int):
    """Material (uint8) y variación de tono (int8) de la cara del planeta."""
    names = world.materials
    m = {nm: i for i, nm in enumerate(names)}
    half = int(math.ceil(ext_units / texel))
    coords = (np.arange(-half, half + 1, dtype=np.float32) * texel)
    X = coords[:, None]
    Y = coords[None, :]
    X2 = np.broadcast_to(X, (len(coords), len(coords)))
    Y2 = np.broadcast_to(Y, (len(coords), len(coords)))
    R = radius
    s = R / 380.0           # las formas escalan con el planeta
    n1 = fbm(X / (110 * s) + 17, Y / (110 * s) + 5, seed, 5)
    n2 = fbm(X / (60 * s) + 3, Y / (60 * s) + 9, seed + 5, 4)
    n3 = fbm(X / 24 + 11, Y / 24 + 7, seed + 9, 3)
    mat = np.full(X2.shape, m["rock"], dtype=np.uint8)
    off = np.zeros(X2.shape, dtype=np.int8)
    off[n3 > 0.64] += 1
    off[n3 < 0.36] -= 1
    face = world.recipe.face
    if face == "terra":
        land = n1 > 0.5
        mat[~land] = m["water"]
        mat[(~land) & (n1 > 0.44)] = m["shallow"]
        mat[land] = m["grass"]
        mat[land & (n2 > 0.56)] = m["forest"]
        mat[land & (n2 < 0.36)] = m["desert"]
        mat[land & (n1 > 0.62)] = m["rock"]
        mat[land & (n1 > 0.68)] = m["snow"]
        mat[land & (n1 < 0.52)] = m["sand"]
        clouds = fbm(X / (50 * s) + 40, Y / (26 * s) + 2, seed + 13, 4)
        mat[clouds > 0.66] = m["cloud"]
    elif face == "ignis":
        f1, f2 = _grid_worley(X2 + (n2 - 0.5) * 40, Y2 + (n1 - 0.5) * 40, 60 * s, seed)
        mat[:] = m["basalt"]
        mat[n1 > 0.58] = m["ash"]
        mat[(n2 > 0.62) & (n1 < 0.5)] = m["obsidian"]
        mat[(f2 - f1) < 3.2] = m["lava"]
        mat[n1 < 0.33] = m["lava"]
        off[(f1 < 12) & (mat != m["lava"])] += 1
    elif face == "cryon":
        f1, f2 = _grid_worley(X2 + (n2 - 0.5) * 50, Y2 + (n1 - 0.5) * 50, 70 * s, seed)
        mat[:] = m["snow"]
        mat[n1 < 0.45] = m["ice"]
        mat[n1 < 0.36] = m["deep_ice"]
        mat[(f2 - f1) < 2.5] = m["deep_ice"]
        off[(f2 - f1) < 6] -= 1
        clouds = fbm(X / (40 * s) + 4, Y / (22 * s) + 8, seed + 21, 4)
        mat[clouds > 0.7] = m["cloud"]
    elif face == "verdant":
        mat[:] = m["jungle"]
        mat[n2 > 0.55] = m["forest"]
        mat[n2 < 0.4] = m["meadow"]
        mat[n1 < 0.38] = m["water"]
        mat[(n1 >= 0.38) & (n1 < 0.41)] = m["shallow"]
        rivers = np.abs(fbm(X / (90 * s), Y / (90 * s), seed + 33, 4) - 0.5) < 0.012
        mat[rivers] = m["water"]
        clouds = fbm(X / (44 * s) + 7, Y / (24 * s) + 1, seed + 41, 4)
        mat[clouds > 0.69] = m["cloud"]
    elif face == "titan":
        mat[:] = m["titan_rock"]
        mat[n1 < 0.42] = m["titan_dark"]
        mat[n2 > 0.62] = m["titan_red"]
        ridge = 1.0 - np.abs(fbm(X / (70 * s) + 5, Y / (70 * s), seed + 3, 4) * 2 - 1)
        off[ridge > 0.9] += 1
        crng = np.random.default_rng(seed + 77)
        for _ in range(int(60 * s)):
            ang = crng.uniform(0, TAU)
            dist = math.sqrt(crng.uniform(0, 1)) * R * 0.92
            cx, cy = math.cos(ang) * dist, math.sin(ang) * dist
            cr = crng.uniform(8, 48) * (1.0 if crng.random() < 0.85 else 2.0)
            d = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2)
            off[d < cr * 0.75] -= 1
            off[d < cr * 0.4] -= 1
            off[(d >= cr) & (d < cr + 3.0)] += 1
    elif face == "selenita":
        f1, f2 = _grid_worley(X2 + (n2 - 0.5) * 30, Y2 + (n1 - 0.5) * 30, 46 * s, seed)
        mat[:] = m["sel_dust"]
        mat[n1 < 0.44] = m["sel_glass"]
        mat[n2 > 0.6] = m["sel_crystal"]
        vein = (f2 - f1) < 1.6
        mat[vein & (n2 > 0.52)] = m["sel_glow"]
        off[vein] -= 1
        off[f1 < 9] += 1
        clouds = fbm(X / (60 * s) + 9, Y / (30 * s) + 3, seed + 17, 4)
        mat[clouds > 0.74] = m["cloud"]
    elif face == "ferrum":
        mat[:] = m["fe_plate"]
        mat[n1 < 0.42] = m["fe_rust"]
        mat[n1 < 0.33] = m["fe_slag"]
        mat[n2 > 0.63] = m["fe_dark"]
        # Bandas de placas: líneas rectas que delatan su estructura metálica.
        band = (np.abs(((X2 + Y2 * 0.35) / (38 * s)) % 1.0 - 0.5) < 0.03) & (mat == m["fe_plate"])
        off[band] -= 1
        f1, f2 = _grid_worley(X2, Y2, 120 * s, seed + 3)
        mat[((f2 - f1) < 2.0) & (mat == m["fe_plate"])] = m["fe_dark"]
    elif face == "umbra":
        mat[:] = m["um_soil"]
        mat[n2 > 0.55] = m["um_moss"]
        mat[n2 < 0.36] = m["um_sand"]
        mat[n1 < 0.40] = m["water"]
        mat[(n1 >= 0.40) & (n1 < 0.43)] = m["shallow"]
        glow = (n3 > 0.72) & (n2 > 0.55) & (n1 >= 0.43)
        mat[glow] = m["um_glow"]
        rivers = np.abs(fbm(X / (80 * s), Y / (80 * s), seed + 51, 4) - 0.5) < 0.012
        mat[rivers & (n1 >= 0.40)] = m["water"]
        clouds = fbm(X / (50 * s) + 3, Y / (26 * s) + 6, seed + 61, 4)
        mat[clouds > 0.7] = m["cloud"]
    np.clip(off, -2, 2, out=off)
    return mat, off, half
