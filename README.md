# planetary-sandbox
2D planetary physics sandbox with radial gravity, procedural planets and exploration.

![Planetary Sandbox](docs/screenshot.png)

> **En desarrollo (rama `claude/interplanetary-expansion`):** naves, economía, robot,
> Sol físico, cinturón de asteroides y tres mundos exteriores ya están implementados;
> parte de este README aún describe la versión anterior (lanzaderas, cinco mundos).
> Estado real, etapas completadas y próximos pasos: [docs/DEVELOPMENT_STATUS.md](docs/DEVELOPMENT_STATUS.md).

Un sandbox espacial en 2D: un astronauta explora un sistema solar con **cinco
grandes planetas** recorribles de punta a punta, lunas que **orbitan de verdad**
(gravitación newtoniana integrada), un gigante gaseoso y asteroides. Camina
alrededor de mundos esféricos, salta a las lunas cuando pasan por encima, viaja
entre planetas con lanzaderas y **lanza rocas** que pueden quedar en órbita,
estrellarse, fundirse en la lava o escapar del sistema. Todo el apartado visual
se genera por código: no hay imágenes externas.

## Requisitos e instalación

- Python 3.12 o superior
- [pygame-ce](https://pyga.me/) y NumPy

```bash
python -m venv .venv
```

```bash
source .venv/bin/activate        # Windows: .venv\Scripts\activate
```

```bash
pip install -r requirements.txt
```

```bash
python main.py
```

`python main.py --scale 3` abre la ventana a 1920×1080 (el juego se dibuja a
640×360 y se escala con un factor entero). Al arrancar se generan los mundos
(unos segundos, con pantalla de carga).

## Controles

| Tecla / ratón | Acción |
|---|---|
| **A / D** (o ← / →) | Caminar siguiendo la superficie |
| **SHIFT** | Correr (para recorrer los planetas grandes) |
| **ESPACIO** | Saltar (mantener = más alto). Bajo el agua: brazada |
| **Clic izquierdo (mantener)** | Cargar el lanzamiento de una roca apuntando con el ratón; soltar = lanzar |
| **F (mantener) + W / S** | Lanzar con teclado: W/S suben y bajan la puntería, soltar F = lanzar |
| **O** | Vista orbital (órbitas, velocidades, esferas de influencia, trayectoria prevista) |
| **M** | Vista de mapa del sistema (zoom lejano) |
| **Rueda del ratón**, **+ / -** | Zoom (de la superficie a todo el sistema) |
| **Clic derecho y arrastrar** | Mirar alrededor (la vista vuelve sola al soltar) |
| **Botón central**, **0** | Restablecer zoom y vista |
| **C** | Cámara rotativa (sigue la curvatura) / cámara fija |
| **G** | Mostrar los campos de gravedad de juego |
| **H** | Mostrar / ocultar la ayuda de controles |
| **R** | Volver al último lugar seguro |
| **ESC** | Pausa (en pausa, **Q** sale) |

> Cambio respecto a la versión anterior: el **clic izquierdo** ahora lanza rocas;
> para mirar alrededor se arrastra con el **clic derecho**.

### Lanzar rocas

Mientras mantienes el clic (o F) aparecen la **flecha de puntería**, un
**medidor de fuerza** y la **trayectoria prevista** de la roca, calculada con la
misma gravedad que la simulación (incluye el movimiento futuro de las lunas y el
rozamiento atmosférico). Una **X** marca el punto de impacto y un círculo con
distancia marca la **máxima aproximación** a cada cuerpo cercano.

La velocidad inicial es **la velocidad del jugador + dirección × fuerza**
(60–480 u/s): lanzar corriendo o desde una luna que se mueve cambia la
trayectoria. Según cómo la lances, una roca puede:

- **quedar en órbita** de un planeta o de una luna. Una órbita que empieza en
  el suelo vuelve a cortar el suelo, así que hay que lanzar desde más arriba que
  la cima más alta: por ejemplo, sube a Pico Alba en Terra, salta y lánzala en
  horizontal a ~230–260 u/s en lo alto del salto; o salta en la luna NIDO y
  lánzala a ~150 u/s (o ~210 u/s en el sentido contrario). La trayectoria
  prevista muestra si la órbita se cierra sin tocar el suelo;
- **estrellarse** (se rompe en pedazos si llega rápido, o se queda posada sobre
  la superficie y viaja con ella);
- **fundirse** en la lava, **salpicar y frenarse** en el agua o **hundirse** en
  el gigante gaseoso;
- **escapar** del planeta (por encima de ~380 u/s desde Terra) o del sistema;
- **desviarse** al pasar cerca de una luna, o ser **capturada** al rozar una
  atmósfera.

El HUD muestra cuántas rocas hay activas (máximo configurable,
`MAX_ROCKS = 48`) y el estado de la última: *EN ÓRBITA DE…*, *CAÍDA HACIA…*,
*ESCAPANDO DE…*

## El sistema solar

| Cuerpo | Tipo | Radio | Identidad |
|---|---|---|---|
| **TERRA** | Planeta (inicio) | 380 | Océanos, playas, praderas, bosques, cordillera nevada, desierto y tundra |
| **IGNIS** | Planeta volcánico | 340 | Lagos y ríos de lava, roca oscura, ceniza, crestas de obsidiana, géiseres, gran caldera |
| **CRYON** | Gigante helado | 470 | Mares congelados (resbalan), glaciares, agujas de hielo, campos de grietas |
| **VERDANT** | Mundo selvático | 520 | Selva, bosque profundo, pantanos, lagos, colinas y campos de flores; el Árbol Madre |
| **TITAN** | Mundo rocoso colosal | 620 | El mayor: montañas de +200 u, cañones y cráteres profundos (Monte Titán, Cráter Abisal) |
| NIMBUS | Gigante gaseoso | 700 | Bandas y una gran tormenta; **no tiene superficie** |
| CENIZA, ÁMBAR | Lunas de Terra | 36, 58 | Ceniza pasa muy bajo: se puede saltar a ella cuando está encima |
| NIDO | Luna de Verdant | 90 | Jardín con géiser |
| LUMEN, GLACIAR | Lunas de Cryon | 54, 72 | Bosque bioluminiscente / hielo |
| BRASA | Luna de Ignis | 105 | Forja volcánica con géiser |
| PERLA, ESQUIRLA | Asteroides de Titán | 26, 18 | Esquirla orbita en sentido contrario y en órbita elíptica |
| BRUMA, GUIJARRO | Satélites de Nimbus | 46, 22 | Luna de escarcha y asteroide en órbita elíptica |

Las siete lunas originales se conservan como cuerpos secundarios (con sus
biomas, decoración y fragmentos); los cinco planetas principales son de 3 a 6
veces más grandes que la mayor de ellas.

Cada planeta principal tiene **varias regiones** (5–9 biomas distintos que se
suceden a lo largo del perímetro), relieve propio, decoración (árboles, palmeras,
pinos, helechos, agujas de hielo, obsidiana, rocas…), **dos hitos**
(Faro del Cabo, Pico Alba, Gran Caldera, Arco de Obsidiana, Aguja Boreal,
Costillar Helado, Árbol Madre, Círculo de Piedra, Monte Titán, Cráter Abisal) y
un **recurso** recolectable (cobre, obsidiana, hielo azul, semillas, hierro).
El HUD lleva la cuenta de hitos descubiertos, recursos, mundos visitados y
**fragmentos estelares** (42 en total).

### Viajar

- **Caminar** alrededor de cualquier planeta: la vuelta completa a Titán
  corriendo dura ~21 s. El agua se cruza por el fondo (más lento) o nadando;
  la lava expulsa al jugador hacia arriba; el hielo apenas frena.
- **Saltar a una luna** cuando pasa por encima: su gravedad se suma a la del
  planeta (por ejemplo, Ceniza sobre Terra).
- **Lanzaderas** (plataformas doradas con flecha y nombre del destino): conectan
  Terra con los otros cuatro planetas y Verdant con Titán. Como una "estrella
  lanzadora", corrigen suavemente el rumbo al salir del campo del planeta de
  origen; hay que estar un instante sobre ellas para que disparen.
- **Géiseres**: en las lunas originales y en Ignis/Cryon.

## Cómo funciona

```
main.py          Punto de entrada (argumentos, arranque)
game.py          Bucle: eventos -> InputState, simulación a paso fijo (120 Hz), lanzamiento de rocas,
                 predicción, exploración (recursos/hitos), cámara, render
settings.py      Constantes de física, órbitas, rocas, cámara y render
system_config.py Configuración del sistema: cuerpos (PlanetSpec), lanzaderas, géiseres, fragmentos
input_state.py   Estado de entrada desacoplado de pygame (permite pruebas y repeticiones)

physics.py       GravityField: gravedad de juego (radial, combinada) que siente el jugador
orbital.py       OrbitalSystem: gravitación newtoniana entre cuerpos (leapfrog), choques, elementos orbitales
rocks.py         RockSystem (rocas en arrays NumPy) y Predictor (trayectoria prevista)
planet.py        Planet: perfil polar h(θ), normales, rotación, líquidos, fricción, regiones, masa
worldgen.py      Generación de los planetas grandes: regiones, relieve, mares, materiales, decoración, hitos
player.py        Player: suelo/aire/agua, lava, hielo, carrera, lanzaderas guiadas, bufanda (Verlet)
world.py         Construcción del sistema, géiseres, lanzaderas, fragmentos; actualización
entities.py      Geyser, Launcher y Shard
particles.py     Partículas

procgen.py       Ruido, terreno, texturas y decoración procedurales (cuerpos pequeños)
biomes.py        Paletas y estilos por bioma
camera.py        Seguimiento suave, rotación alineada con la curvatura, zoom, arrastre
renderer.py      Orquesta el dibujo: planetas, rocas, puntería, trayectoria, vista orbital, lanzaderas…
planet_render.py Cuerpos pequeños por píxel (texturas precalculadas) y decoración con recorte por arco visible
large_render.py  Planetas grandes y gigante gaseoso por píxel en coordenadas polares
background.py    Nebulosa con tramado, estrellas con paralaje y sol
hud.py           Interfaz, medidor de fuerza y pantalla de pausa
pixelfont.py     Fuente bitmap 5×7 propia (con tildes)
tests/           Pruebas de física, órbitas, rocas, planetas e integración (pytest)
```

### Dos gravedades (decisión de diseño)

- **El jugador** usa la gravedad *de juego* del original: radial, intensa y
  constante cerca de la superficie (700 u/s²), que se combina suavemente entre
  cuerpos. Así caminar, saltar y aterrizar se sienten igual en todos los
  planetas, sea cual sea su tamaño.
- **Lunas, asteroides y rocas** usan **gravitación newtoniana**
  `a = G·M / (r² + ε²)` de todos los cuerpos, integrada con **leapfrog**
  (kick-drift-kick, simpléctico) a paso fijo configurable (`ORBIT_DT = 1/240 s`).
  Cada cuerpo tiene una **esfera de influencia** (`soi_inner`/`soi_outer`): su
  atracción se desvanece fuera de ella, lo que mantiene estables las lunas de
  un sistema compacto (una aproximación de "cónicas parcheadas").
- Los cinco planetas principales y Nimbus están **anclados** por defecto
  (`fixed`), para que las lanzaderas y la navegación sean jugables; cualquier
  cuerpo puede declararse libre en `system_config.py` y entonces se mueve y
  choca (choques inelásticos con conservación del momento).
- Las órbitas de las lunas **no están animadas**: se colocan con la velocidad
  orbital inicial (circular o elíptica, `eccentricity`) y a partir de ahí todo
  sale de la integración.
- Las rocas son partículas de prueba (sin masa); sufren rozamiento en las
  atmósferas (lo que permite la **captura atmosférica**).

### Añadir un cuerpo

Añade un `PlanetSpec` a `BODIES` en `system_config.py`: radio, `mass` u
`orbital_g`, `parent` + `orbit_radius` (periapsis) + `eccentricity` +
`orbit_phase` + `orbit_dir`, `spin`, bioma (o `recipe` para un planeta grande
de `worldgen.RECIPES`), atmósfera (`atm_height`, `atm_density`). La física no
necesita cambios.

### Render

- Se dibuja a 640×360 y se escala ×2 (pixel art nítido).
- **Cuerpos pequeños:** texturas locales precalculadas y consultadas por píxel.
- **Planetas grandes:** por píxel en coordenadas polares (perfil de terreno,
  nivel del mar, capa superficial y subsuelo por región, agua/lava con oleaje,
  nubes y atmósfera) más una "cara" gruesa del planeta (continentes, coladas de
  lava, glaciares, cráteres) que lo hace reconocible de lejos. Solo se procesan
  los píxeles del disco visible y se escribe con paleta de 32 bits.
- Decoración recortada al arco visible (búsqueda binaria) y simplificada con
  zoom lejano; los cuerpos fuera de pantalla no se procesan.
- Luz direccional fija en el mundo y tramado Bayer fijo en pantalla.

## Pruebas

```bash
pip install pytest
```

```bash
python -m pytest -q
```

57 pruebas. Además de las originales (adaptadas a la nueva disposición):
órbita circular estable y órbita elíptica que cumple Kepler (periapsis,
apoapsis, periodo, energía), lunas cuyo movimiento sale de la integración y
siguen ligadas tras 2 minutos, captura atmosférica, escape, choque luna-planeta
con conservación del momento y sin interpenetración, interacción luna-luna,
roca en órbita de un planeta y de una luna (también lanzada desde lo alto de un salto, como en el juego), rocas que se rompen, se posan, se
funden, salpican y se hunden, desvío por la gravedad de una luna, muchas rocas a
la vez y reciclaje al llegar al máximo, rendimiento con 48 rocas y con 41
cuerpos, los cinco planetas (tamaño, identidad, aspecto distinto de lejos,
vuelta completa caminando, gravedad radial en todo el perímetro, salto),
lanzaderas que llegan a su destino, agua/lava/hielo, gigante gaseoso, géiseres,
y una partida conducida con eventos reales (lanzar con ratón y teclado,
trayectoria real frente a la prevista, vista orbital, cámara que sigue la
curvatura, recursos, hitos, mapa y fragmentos).

## Limitaciones conocidas

- El jugador no usa la gravedad newtoniana (ver *Dos gravedades*); la vista
  orbital muestra su trayectoria prevista con su propia gravedad de juego.
- Las rocas no chocan entre sí ni atraen a nada; las esferas de influencia
  cortan la gravedad lejana, así que los sistemas no son N cuerpos "puros".
- Los planetas principales están anclados (no orbitan una estrella).
- Las lanzaderas llegan a su destino en la gran mayoría de los casos (36 de 40
  vuelos simulados en cuatro momentos distintos), pero una luna en movimiento
  puede interceptar el vuelo cerca del destino (entonces se aterriza en ella).
- Una roca solo puede orbitar si se lanza desde más arriba que la cima más alta
  del cuerpo; las ventanas de velocidad para orbitar una luna son estrechas.
- La predicción de trayectoria cuesta ~10 ms y se recalcula cada 0,08 s.
- Probado en Linux sin ventana real (SDL "dummy"); no probado en Windows ni con
  aceleración gráfica.
