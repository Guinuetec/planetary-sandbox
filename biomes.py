"""Biomas: paletas, estilo de textura, parámetros de terreno y decoración.

Cada rampa de color va de sombra (índice 0) a luz (índice 5). Las paletas
están elegidas a mano para que cada planeta tenga una identidad clara y,
a la vez, todas convivan sobre el mismo fondo espacial frío.
"""
from __future__ import annotations

from dataclasses import dataclass, field


def hexramp(*codes: str) -> list[tuple[int, int, int]]:
    out = []
    for c in codes:
        c = c.lstrip("#")
        out.append((int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)))
    return out


@dataclass
class Biome:
    key: str
    subtitle: str
    core: list            # rampa del núcleo / roca profunda
    crust: list           # rampa de la capa superficial
    detail: list          # rampa de vetas, estratos, lava, cristales...
    atmosphere: tuple
    style: str            # estilo de textura procedural
    detail_emissive: bool = False
    crust_thickness: float = 6.0
    roughness: float = 1.0
    mountains: int = 2
    mountain_height: float = 0.14   # fracción del radio
    mountain_width: float = 0.35    # radianes
    mesa: bool = False
    decor: list = field(default_factory=list)          # [(tipo, densidad por 100u)]
    decor_colors: dict = field(default_factory=dict)   # rol -> rampa de 4 tonos
    emissive_roles: tuple = ()
    star_tint: tuple = (255, 230, 140)


BIOMES: dict[str, Biome] = {}


def _add(b: Biome) -> None:
    BIOMES[b.key] = b


_add(Biome(
    key="garden",
    subtitle="PLANETA JARDÍN",
    core=hexramp("1a1426", "2e2236", "4a3442", "6b4b4b", "8e6a58", "b08d6a"),
    crust=hexramp("0f2a2a", "1d4a3c", "2f6e4a", "4f9452", "85b860", "c3dc7a"),
    detail=hexramp("22222e", "3a3a4a", "565668", "77788a", "9c9eae", "c9cad4"),
    atmosphere=(120, 220, 200),
    style="garden",
    crust_thickness=7.0,
    roughness=1.0,
    mountains=2,
    mountain_height=0.16,
    mountain_width=0.42,
    decor=[("tree", 1.0), ("grass", 3.2), ("rock", 0.9)],
    decor_colors={
        "trunk": hexramp("2a1a22", "4a2e2e", "6e4636", "8e6044"),
        "leaf": hexramp("123a36", "1f6a4e", "3c9a58", "8ccc6a"),
        "grass": hexramp("1d4a3c", "2f6e4a", "4f9452", "a6d070"),
        "rock": hexramp("2a2834", "4a4656", "6e6a7a", "a4a0ae"),
    },
))

_add(Biome(
    key="desert",
    subtitle="DESIERTO DE MESETAS",
    core=hexramp("1e1020", "3d1a2a", "6a2c2e", "9a4630", "c46a36", "e09a4c"),
    crust=hexramp("2a1622", "5a2a2c", "8f4a32", "c4783e", "e8a858", "f6d28a"),
    detail=hexramp("331a28", "5e2e36", "8c4a40", "b8724e", "d89a66", "f0c48c"),
    atmosphere=(255, 170, 110),
    style="desert",
    crust_thickness=5.0,
    roughness=0.7,
    mountains=2,
    mountain_height=0.2,
    mountain_width=0.32,
    mesa=True,
    decor=[("spire", 0.7), ("rock", 1.4), ("cactus", 0.8)],
    decor_colors={
        "rock": hexramp("3d1a2a", "7a3a32", "b0603c", "e8a060"),
        "cactus": hexramp("1a2e2a", "2e5a40", "4e8a50", "9ac070"),
        "glow": hexramp("ffb060", "ffd080", "fff0b0", "ffffff"),
    },
))

_add(Biome(
    key="ice",
    subtitle="MUNDO GLACIAL",
    core=hexramp("0d1430", "1a2850", "263f74", "3a5f96", "5c86b6", "8ab0d2"),
    crust=hexramp("1c2a4a", "3a5880", "6890b8", "9cc4e0", "cfe8f4", "f4fcff"),
    detail=hexramp("2a1e5a", "3f3a9a", "5a6ad0", "7aa0f0", "a8d4ff", "e4f6ff"),
    atmosphere=(170, 220, 255),
    style="ice",
    crust_thickness=6.0,
    roughness=0.8,
    mountains=3,
    mountain_height=0.15,
    mountain_width=0.28,
    decor=[("crystal", 1.5), ("rock", 0.6)],
    decor_colors={
        "crystal": hexramp("3f3a9a", "5a8ae0", "a0d8ff", "f0faff"),
        "rock": hexramp("1a2850", "3a5f96", "6a90c0", "b0d0ec"),
    },
    emissive_roles=("crystal",),
))

_add(Biome(
    key="moon",
    subtitle="LUNA DE CENIZA",
    core=hexramp("121218", "22222c", "363642", "4e4e5c", "6c6c7a", "8e8e9c"),
    crust=hexramp("1a1a22", "30303c", "4a4a58", "6a6a78", "90909e", "bcbcc8"),
    detail=hexramp("0e0e14", "1a1a24", "2a2a36", "3c3c4a", "54546a", "707088"),
    atmosphere=(170, 170, 210),
    style="moon",
    crust_thickness=3.0,
    roughness=1.4,
    mountains=1,
    mountain_height=0.12,
    mountain_width=0.5,
    decor=[("rock", 2.2)],
    decor_colors={
        "rock": hexramp("1a1a22", "3a3a46", "62626e", "a0a0ac"),
    },
))

_add(Biome(
    key="volcanic",
    subtitle="FORJA VOLCÁNICA",
    core=hexramp("120808", "2a0e10", "3e1414", "521c18", "6e2a1c", "8a3a22"),
    crust=hexramp("141014", "241c22", "382a30", "4e3a3e", "6a5050", "8a6a64"),
    detail=hexramp("5a0e0a", "9a1e0a", "d6400e", "f27a1a", "ffb84a", "fff0a0"),
    atmosphere=(255, 110, 60),
    style="volcanic",
    detail_emissive=True,
    crust_thickness=5.0,
    roughness=1.2,
    mountains=3,
    mountain_height=0.13,
    mountain_width=0.3,
    decor=[("vent", 0.45), ("rock", 1.3)],
    decor_colors={
        "rock": hexramp("141014", "2e2228", "4e3a3e", "7a6060"),
        "glow": hexramp("d6400e", "f27a1a", "ffb84a", "fff0a0"),
    },
    emissive_roles=("glow",),
))

_add(Biome(
    key="fungal",
    subtitle="BOSQUE BIOLUMINISCENTE",
    core=hexramp("140c24", "24143c", "3a1e58", "542a74", "703c8e", "8e54a8"),
    crust=hexramp("1a1030", "33205a", "4e3486", "6e4cae", "9a70cc", "c8a0e6"),
    detail=hexramp("0a2a2a", "0e5050", "14807a", "2ab8a0", "6ce8c4", "c4fff0"),
    atmosphere=(190, 140, 255),
    style="fungal",
    detail_emissive=True,
    crust_thickness=6.0,
    roughness=0.9,
    mountains=2,
    mountain_height=0.12,
    mountain_width=0.38,
    decor=[("mushroom", 1.4), ("grass", 1.6)],
    decor_colors={
        "stem": hexramp("2a1e40", "5a4a78", "a090c0", "e0d8f0"),
        "cap": hexramp("0e5050", "14807a", "2ab8a0", "9cf8dc"),
        "grass": hexramp("24143c", "4e3486", "7a5cbe", "b490e0"),
    },
    emissive_roles=("cap",),
))

_add(Biome(
    key="pearl",
    subtitle="ASTEROIDE NACARADO",
    core=hexramp("1c1424", "3a2838", "5e4250", "866270", "b08c96", "dcbcc0"),
    crust=hexramp("241a2a", "4a3848", "7a6070", "a88c9a", "d4bcc4", "fff0f0"),
    detail=hexramp("1a2a3a", "2a4a5a", "3e7480", "62a4a8", "9cd4cc", "e0fff4"),
    atmosphere=(255, 200, 220),
    style="pearl",
    crust_thickness=3.0,
    roughness=0.6,
    mountains=1,
    mountain_height=0.18,
    mountain_width=0.6,
    decor=[("coral", 1.6)],
    decor_colors={
        "coral": hexramp("5a2a40", "a04a68", "e07c96", "ffc4d0"),
    },
))

_add(Biome(
    key="gas",
    subtitle="GIGANTE GASEOSO",
    core=hexramp("1a1024", "3a2238", "6a3a44", "9a5a4e", "c48a66", "e8bc8c"),
    crust=hexramp("221a2a", "4a3a48", "7e6a6a", "b49e88", "dcc8a8", "f8ecd0"),
    detail=hexramp("0c2030", "164058", "246a80", "3a98a4", "68c4c0", "b4ecdc"),
    atmosphere=(240, 200, 170),
    style="gas",
))

_add(Biome(
    key="star",
    subtitle="ESTRELLA · NO HAY SUPERFICIE",
    core=hexramp("3a0a06", "7a1e08", "b8420c", "e8761a", "ffb040", "ffe08a"),
    crust=hexramp("5a1408", "a0300a", "dc5c12", "ff9426", "ffc862", "fff0c0"),
    detail=hexramp("200404", "4a0c06", "7a1c08", "a83410", "d85a1c", "ff8a30"),
    atmosphere=(255, 190, 110),
    style="gas",
))

_add(Biome(
    key="asteroid",
    subtitle="ASTEROIDE",
    core=hexramp("141016", "28222a", "40383e", "5a5054", "786c6c", "9a8c88"),
    crust=hexramp("1a1618", "302a2c", "4a4244", "665c5c", "887c78", "aca09a"),
    detail=hexramp("1c1410", "3a2818", "5e4022", "86602e", "b08a44", "d8b866"),
    atmosphere=(150, 140, 150),
    style="moon",
    crust_thickness=2.0,
    roughness=3.2,
    mountains=2,
    mountain_height=0.3,
    mountain_width=0.7,
    decor=[("rock", 1.5)],
    decor_colors={"rock": hexramp("1a1618", "3a3436", "5e5656", "8e8480")},
))

_add(Biome(
    key="belt",
    subtitle="ASTEROIDE DEL CINTURÓN",
    core=hexramp("120e0e", "241c1a", "382c26", "4e3e34", "685444", "846c56"),
    crust=hexramp("16120e", "2a221c", "42362c", "5e4c3c", "7c6650", "9e8468"),
    detail=hexramp("1a1a22", "30323e", "4a4e60", "686e84", "8c94aa", "b4bcd0"),
    atmosphere=(170, 150, 130),
    style="moon",
    crust_thickness=2.4,
    roughness=3.6,
    mountains=3,
    mountain_height=0.35,
    mountain_width=0.6,
    decor=[("rock", 1.8), ("crystal", 0.4)],
    decor_colors={"rock": hexramp("1e1814", "3e3228", "64503e", "927658"),
                  "crystal": hexramp("3a3a7a", "5a7ad0", "9ad0ff", "eaf8ff")},
))

_add(Biome(
    key="frost",
    subtitle="LUNA DE ESCARCHA",
    core=hexramp("10182a", "1e2c48", "2e4468", "466488", "6a8aaa", "94b4cc"),
    crust=hexramp("26304a", "4a5a78", "7488a8", "a4b8d0", "d0e0ee", "f4fbff"),
    detail=hexramp("142a3a", "1e4a5e", "2a7086", "4c9cb0", "86ccd6", "d0f6f8"),
    atmosphere=(200, 230, 255),
    style="ice",
    crust_thickness=4.0,
    roughness=1.0,
    mountains=2,
    mountain_height=0.12,
    mountain_width=0.4,
    decor=[("crystal", 1.2), ("rock", 0.6)],
    decor_colors={
        "crystal": hexramp("2a5a8a", "5aa0d0", "a8e0f4", "f4ffff"),
        "rock": hexramp("1e2c48", "466488", "7a9abc", "c0d8ec"),
    },
    emissive_roles=("crystal",),
))
