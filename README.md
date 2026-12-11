# planetary-sandbox
2D planetary physics sandbox with radial gravity, procedural planets and exploration.

![Planetary Sandbox](docs/screenshot.png)

Un pequeño sandbox espacial en 2D: un astronauta recorre planetas diminutos,
camina alrededor de ellos y salta de uno a otro gracias a la **gravedad radial**.
Todo el apartado visual (planetas, texturas, decoración, personaje, fondo y
fuente de texto) se genera por código: no hay imágenes externas.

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
640×360 y se escala con un factor entero).

## Controles

| Tecla / ratón | Acción |
|---|---|
| **A / D** (o ← / →) | Caminar a izquierda / derecha siguiendo la superficie |
| **ESPACIO** | Saltar (mantener = salto más alto; soltar antes = salto corto) |
| **Rueda del ratón**, **+ / -** | Zoom |
| **Arrastrar con el ratón** | Mirar alrededor (la vista vuelve sola al soltar) |
| **Botón central**, **0** | Restablecer zoom y vista |
| **C** | Cámara rotativa (el "arriba" del personaje es siempre arriba) / cámara fija |
| **G** | Mostrar los campos de gravedad |
| **H** | Mostrar / ocultar la ayuda de controles |
| **R** | Volver al último planeta visitado |
| **ESC** | Pausa (en pausa, **Q** sale) |

Con la cámara rotativa (por defecto) **D siempre mueve hacia la derecha de la
pantalla**, tanto en la parte superior como en la inferior o lateral del
planeta. Con la cámara fija, A/D son relativos al personaje: mantener D le
hace dar vueltas completas al planeta sin invertir el sentido.

## Qué hay en el sistema

| Planeta | Bioma | Particularidad |
|---|---|---|
| NIDO | Jardín | Planeta inicial; géiser hacia LUMEN |
| ÁMBAR | Desierto de mesetas | Mesetas de cima plana; géiser hacia CENIZA |
| CENIZA | Luna de ceniza | Pequeña y con rotación real: arrastra al jugador |
| GLACIAR | Mundo glacial | Fracturas de hielo, cristales; gira despacio |
| LUMEN | Bosque bioluminiscente | Hongos y manchas que brillan |
| BRASA | Forja volcánica | Placas de basalto con grietas de lava; géiser hacia PERLA |
| PERLA | Asteroide nacarado | El más pequeño; solo se llega bien con el géiser |

Hay 20 **fragmentos estelares** flotando sobre los planetas para tener un
objetivo mientras se explora.

## Arquitectura

```
main.py          Punto de entrada (argumentos, arranque)
game.py          Bucle: eventos -> InputState, simulación a paso fijo (120 Hz), cámara, render
settings.py      Constantes de física, cámara y render
input_state.py   Estado de entrada desacoplado de pygame (permite pruebas y repeticiones)

physics.py       Vectores y ángulos; GravityField: suma de campos radiales de todos los planetas
planet.py        Planet: perfil de terreno polar h(θ), normales, rotación, peso gravitatorio
player.py        Player: estados suelo/aire, salto, aterrizaje, orientación suavizada, bufanda (Verlet)
world.py         Disposición del sistema, géiseres y fragmentos
entities.py      Geyser y Shard
particles.py     Partículas (polvo, vapor, chispas)

procgen.py       Ruido de valor/fractal/celular, terreno, texturas y decoración procedurales
biomes.py        Paletas (rampas de 6 tonos), estilos de textura y decoración por bioma
camera.py        Seguimiento suave, rotación alineada con el jugador, zoom, arrastre con ratón
renderer.py      Orquesta el dibujo del mundo; personaje, géiseres, fragmentos, partículas
planet_render.py Planetas por píxel con NumPy: iluminación esférica + tramado Bayer + atmósfera
background.py    Nebulosa con tramado, estrellas con paralaje y sol
hud.py           Interfaz minimalista y pantalla de pausa
pixelfont.py     Fuente bitmap 5×7 propia (con tildes)
tests/           Pruebas de física e integración (pytest)
```

La simulación (`physics`, `planet`, `player`, `world`, `entities`) no importa
nada de dibujo; el render solo lee el estado. Así se puede probar la física sin
ventana y añadir sistemas nuevos sin tocar el render.

### Física

- **Gravedad radial combinada.** Cada planeta atrae hacia su centro con
  intensidad completa hasta un poco por encima de su cima más alta y decae con
  `smoothstep` hasta su radio de influencia. El vector total es la suma de
  todos los planetas, así que entre dos campos la dirección de la gravedad gira
  de forma continua (estado *Transición* en el HUD). Fuera de todo campo queda
  una atracción tenue hacia el planeta más cercano (*Ingravidez*).
- **En la superficie**, el jugador se guarda en coordenadas polares del planeta
  (ángulo local + velocidad a lo largo de la superficie). El avance angular usa
  la longitud de arco real del terreno, la orientación sigue la normal real
  (incluidas las pendientes de las montañas) y la rotación del planeta arrastra
  al jugador. No hay forma de "hundirse" ni de salirse por error al recorrer
  todo el perímetro.
- **En el aire**, integración vectorial con sub-pasos de ≤2,5 u para detectar
  el aterrizaje sobre cualquier planeta. La velocidad tangencial se conserva al
  saltar y al aterrizar (inercia), y el "arriba" del personaje se alinea
  suavemente con la gravedad local.
- Salto con altura variable, *buffer* de salto y un breve bloqueo de re-aterrizaje.

### Render

- Se dibuja a 640×360 y se escala ×2 (pixel art nítido).
- Cada planeta tiene texturas locales precalculadas (distancia a la superficie,
  material, tono iluminado, atmósfera). Por frame, cada píxel se lleva al
  sistema local del planeta y se consultan esas tablas; la luz se cuantiza en
  una rampa de 6 colores con **tramado Bayer fijo en pantalla**, así el
  patrón no tiembla cuando la cámara gira.
- El sol es una luz direccional fija en el mundo: al girar la cámara giran la
  iluminación y el propio sol del fondo, de forma coherente.

## Pruebas

```bash
pip install pytest
```

```bash
python -m pytest -q
```

Las pruebas cubren: gravedad hacia el centro en todo el perímetro, cambio
suave de dirección entre planetas, vuelta completa caminando con A y con D,
orientación según la normal, saltos que vuelven a caer en planetas grandes y
pequeños, conservación de la inercia, salto a un planeta vecino, los tres
géiseres, el arrastre de un planeta en rotación, y una partida completa
conducida con eventos reales de teclado y ratón (caminar, saltar, pausa, zoom,
modos de cámara y que el jugador nunca salga de pantalla).

## Ampliar

- **Nuevo planeta:** añade un `PlanetSpec` en `world.py` (y, si quieres, un
  bioma en `biomes.py`: paletas, estilo de textura en `procgen.build_planet_texture`
  y tipos de decoración en `procgen.make_decoration`).
- **Nuevos objetos:** clases en `entities.py` actualizadas desde `Game.step` y
  dibujadas en `renderer.py`.
- **Ajuste del "tacto":** todas las constantes de movimiento y cámara están en `settings.py`.
