# planetary-sandbox
2D planetary physics sandbox with radial gravity, procedural planets and exploration.

![Planetary Sandbox: Terra y la estación PUERTO ALBA](docs/screenshots/surface.png)

Un sandbox espacial en 2D inspirado en los mundos esféricos de los juegos de
plataformas en el espacio. Eres un **robot explorador** en un sistema solar con
un **Sol** de verdad, **ocho planetas grandes** que se recorren de punta a punta,
lunas que **orbitan de verdad** (gravitación newtoniana), un **cinturón de
asteroides** y un **gigante gaseoso** en el que puedes sumergirte. Recoges
minerales, los vendes en estaciones, compras naves mejores y viajas entre
mundos con piloto automático.

Todo se genera por código: los gráficos (pixel art por píxel con tramado), los
planetas, la música y los efectos de sonido. No hay imágenes, sonidos ni música
externos.

> Estado del desarrollo, etapas completadas y hoja de ruta: [docs/DEVELOPMENT_STATUS.md](docs/DEVELOPMENT_STATUS.md).

## Requisitos e instalación

- Python 3.12 o superior (probado con Python 3.13)
- [pygame-ce](https://pyga.me/) 2.5 y NumPy (están en `requirements.txt`)

Crea un entorno virtual dentro de la carpeta del proyecto:

```bash
python -m venv .venv
```

Actívalo en Linux o macOS:

```bash
source .venv/bin/activate
```

O en Windows (PowerShell):

```bash
.venv\Scripts\Activate.ps1
```

(En el Símbolo del sistema de Windows, `cmd`, es `.venv\Scripts\activate.bat`. Si PowerShell
bloquea el script, usa `cmd` o ejecuta directamente `.venv\Scripts\python main.py`.)

Instala las dependencias:

```bash
pip install -r requirements.txt
```

Ejecuta el juego:

```bash
python main.py
```

En Windows, si `python` no está en el PATH, usa `py main.py`. En Windows y macOS
las pruebas y el arranque pasan en la integración continua, pero **nadie ha jugado
todavía con una ventana real** en esos sistemas (ver *Problemas conocidos*).

Al arrancar aparece el **menú principal** (NUEVA PARTIDA, CONTINUAR, CARGAR, AJUSTES,
SALIR) sobre un fondo espacial animado. Al entrar en una partida se generan y pintan
los mundos (unos segundos, con pantalla de carga).

![Menú principal](docs/screenshots/main_menu.png)

El juego se dibuja a 640×360 y se escala con un factor entero, que es la
**resolución**: ×1 640×360, ×2 1280×720, ×3 1920×1080, ×4 2560×1440. Se elige en
**Ajustes → GRÁFICOS**, también desde el menú principal. **F11** cambia entre ventana
y **pantalla completa** en cualquier momento; en pantalla completa la imagen se
ajusta al monitor sin deformarse. Ambas cosas se guardan. `python main.py --scale 3`
abre la ventana a 1920×1080 (tiene prioridad sobre el valor guardado).

Sin menú:

- `python main.py --slot 2` juega directamente en la ranura 2 (si está vacía, empieza ahí una partida).
- `python main.py --frames 300` juega 300 frames en la partida más reciente (o en una nueva, en la primera ranura libre) y sale guardando. Es la comprobación de arranque de la integración continua.

### Partidas guardadas y archivos del jugador

Hay **6 ranuras de partida**. Cada una muestra su nombre, el planeta, la fecha y la hora
del último guardado, el tiempo jugado y los créditos.

![Ranuras de partida](docs/screenshots/save_slots.png)

- **NUEVA PARTIDA** pide un nombre y usa la primera ranura libre: **nunca pisa una partida**. Si están todas ocupadas, eliges una y el juego pide confirmación antes de sobrescribirla.
- **CONTINUAR** carga la partida guardada más reciente.
- **CARGAR** lista las ranuras: **ENTER** carga, **N** empieza una partida nueva en esa ranura (pide confirmación si está ocupada) y **SUPR** la borra (también con confirmación).
- Una ranura **dañada** (no se puede leer) o de una **versión más nueva** del juego se muestra como tal y no se carga; se puede borrar.
- En la pausa, **M** guarda y vuelve al menú principal, y **Q** guarda y sale.

Cada ranura (`saves/slot_N.json`, formato versionado) guarda:

- los créditos, minerales, celdas, naves compradas y la activa, las mejoras y el orden del inventario y de la barra rápida;
- la nave (dónde está posada y su combustible);
- el robot: posición, batería e integridad, y el cable si estaba enchufado (con lo tendido);
- los hitos descubiertos, los mundos visitados, los fragmentos recogidos y los yacimientos agotados (con lo que les falta para regenerarse);
- las visitas y ventas en cada estación, el tiempo del mundo, el tiempo jugado y la semilla del mundo (preparada para cuando se pueda elegir).

La partida de versiones anteriores (`profile.json` + `savegame.json`) se copia **una vez** a la primera ranura libre como "PARTIDA ANTERIOR". Esos archivos no se borran.

Las ranuras y los ajustes se guardan en JSON en:

- Windows: `%APPDATA%\PlanetarySandbox`
- macOS: `~/Library/Application Support/PlanetarySandbox`
- Linux: `$XDG_CONFIG_HOME/planetary-sandbox` (o `~/.config/planetary-sandbox`)

Se guarda cada 30 s, al cerrar menús y al salir. Si sales en pleno vuelo o dentro
del gigante gaseoso, al volver la nave está en el último sitio donde se posó y el
robot a su lado.

Variables de entorno opcionales:

- `PLANETARY_SANDBOX_HOME=<carpeta>` guarda todo en otra carpeta (instalación portátil o pruebas).
- `PLANETARY_SANDBOX_MUTE=1` desactiva el audio por completo.

## Controles

Estas son las teclas por defecto. Todas las acciones de teclado se pueden
**reasignar en Ajustes → CONTROLES**, y la barra de ayuda de la pantalla muestra
siempre las teclas asignadas en ese momento.

### A pie

| Tecla / ratón | Acción |
|---|---|
| **A / D** (o ← / →) | Caminar siguiendo la superficie |
| **SHIFT** | Correr (gasta batería) |
| **ESPACIO** | Saltar (mantener = más alto). En el aire, volver a pulsar enciende los **propulsores** (gastan batería). Bajo el agua: brazada |
| **E** | Interactuar: terminal de la estación, subir a la nave, conectar o desconectar el cable de carga. Si no hay nada cerca, abre o cierra el **inventario** |
| **Q (mantener)** | Recoger cable: enrolla la holgura (o tira del cable desenchufado hacia el carrete) |
| **X (mantener)** | Soltar cable del carrete (dejar holgura antes de alejarte) |
| **B** | Llamar a la nave: viene sola con piloto automático hasta donde estés |
| **I** o **TAB** | Inventario |
| **1 – 5** | Elegir hueco de la barra rápida |
| **Z** | Usar el objeto elegido de la barra (celda de energía: +50 de batería; robot: abre el árbol de mejoras) |
| **U** | Árbol de mejoras |
| **Clic izquierdo (mantener)** | Cargar el lanzamiento de una roca apuntando con el ratón; soltar = lanzar |
| **F (mantener) + W / S** | Lanzar con teclado: W/S suben y bajan la puntería; soltar F = lanzar |
| **O** | Vista orbital (órbitas, velocidades, esferas de influencia, trayectoria prevista) |
| **M** | Vista de mapa. Con la **rueda** se aleja hasta el **sistema entero** (centrado en el Sol, con órbitas, nombres, estaciones, la nave y su ruta). A bordo y posado: abre la navegación |
| **Rueda del ratón**, **+ / -** | Zoom |
| **Clic derecho y arrastrar** | Mirar alrededor (la vista vuelve sola al soltar) |
| **Botón central**, **0** | Restablecer zoom y vista |
| **C** | Cámara rotativa (gira con el robot) o fija |
| **G** | Mostrar los campos de gravedad |
| **H** | Mostrar u ocultar la ayuda de controles |
| **F3** | Información de rendimiento (tiempos por frame, partículas, sombras) |
| **R** | Volver al último lugar seguro |
| **ESC** | Pausa. En pausa: **S** abre Ajustes, **M** guarda y vuelve al menú principal y **Q** guarda y sale |
| **F11** | Pantalla completa / ventana |

### En la nave

| Tecla | Acción |
|---|---|
| **E** junto a la nave | Subir. Se abre la **navegación**: elige destino con ↑/↓ y ENTER |
| **E** a bordo y posado | Bajar |
| **M** a bordo y posado | Abrir la navegación |
| Durante el descenso en el gigante gaseoso | **S / W** bajar y subir, **A / D** desplazarse, **E** atracar en la estación flotante si estás cerca (o abrir la navegación para salir) |

El vuelo es automático: despegue, crucero (la ruta rodea el calor del Sol) y
aterrizaje en el destino o en la plataforma de su estación.

### Menús (estación, inventario, navegación, ajustes)

- **↑ / ↓** (o W / S) eligen. **ENTER** confirma. **ESC** cierra. Con el ratón: clic en pestañas, filas y botones; la rueda cambia de fila.
- **1–9** o **← / →** cambian de pestaña (en Ajustes: **1–4** o **TAB**, y **← / →** cambian el valor elegido).
- En la terminal: **ENTER** vende 1, **SHIFT+ENTER** vende el lote y **V** lo vende todo.
- En Ajustes → CONTROLES: **ENTER** y después una tecla reasigna la acción (**ESC** cancela).

## Qué hay en el juego

![Despegue desde Terra](docs/screenshots/takeoff.png)

### El robot

![El robot: reposo, andar, correr, cargar y saltar](docs/screenshots/robot.png)

- Robot con piezas articuladas: mochila con carrete del cable que gira, pecho con medidor de batería, visor con ojo que mira hacia donde vas, pinza de dos dedos y pies que ruedan al pisar.
- Gira con suavidad al cambiar de sentido, hace gestos cuando está quieto (escanea, mueve la antena, cambia el peso), se agacha mientras carga y levanta polvo al correr.
- Animación procedural: piernas con cinemática inversa cuya zancada cambia con la gravedad local, y poses para caminar, correr, saltar, nadar, deslizarse por el hielo y usar los propulsores.
- El **cable de carga** sale de un carrete del robot y se tiende por el suelo siguiendo el relieve hasta el poste:
  - al caminar el carrete lo suelta solo; al volver queda **holgura**, que se recoge con **Q** (y X suelta más);
  - tiene una **longitud máxima** según la mejora (básico 40 u, extendido 140, largo alcance 450, planetario 1400, alcance extremo 3600: llega a la cara opuesta del planeta más grande, FERRUM);
  - al llegar al tope te retiene; si sigues tirando, la clavija aguanta unos segundos (según la mejora de fiabilidad) y luego **se suelta del poste**;
  - despegar, subir a la nave o alejarse volando lo desenchufa, y desenchufado se recoge solo;
  - conectar tarda un segundo; con el cable básico la batería se llena en unos **10 s**, y cuanto **más cable** hay tendido **más lenta** es la carga;
  - el HUD muestra el estado (conectando, cargando, recogiendo, tensión), la longitud tendida, la reserva del carrete y la holgura.
- **Batería**:
  - correr y los propulsores la gastan;
  - se recarga sola con luz solar (despacio, nunca te deja tirado);
  - se recarga rápido enchufando el **cable** a un **poste de carga**. Hay 15 en el sistema, incluidos los de cada estación, y enchufado también se repara.
- **Integridad (salud)**:
  - se regenera tras unos segundos sin daño;
  - hacen daño el calor del Sol si te acercas demasiado, la lava (además te expulsa), la presión y los rayos dentro del gigante gaseoso.
  - Al quedarte sin integridad, el robot se reinicia en el último lugar seguro **sin perder nada**.

### Inventario, barra rápida y mejoras

![Inventario](docs/screenshots/inventory.png)

- **Barra rápida** de 5 huecos, siempre visible abajo a la izquierda. **1–5** eligen hueco y **Z** usa el objeto.
- **Inventario** (E sin nada cerca, I o TAB): la barra rápida y una mochila de 5×3.
  - Arrastra con el ratón para mover un objeto (soltar sobre otro los intercambia).
  - Con el teclado: flechas para moverte, ENTER coge y suelta, 1–5 manda el objeto a la barra. Clic derecho o Z lo usa.
  - Cada tipo de objeto ocupa un hueco con toda su pila y su cantidad.
  - El orden se guarda en el perfil.
- El **robot** es un objeto más, con su propio icono. Se puede mover, pero no tirar, vender ni perder.
- **Celdas de energía**: se compran en la pestaña SUMINISTROS de cualquier estación (¢60, máximo 5). Cada una da +50 de batería.
- **Árbol de mejoras** (U, el botón del inventario o usar el robot). Rama **ROBOT** (capacidad de batería, eficiencia de movimiento, eficiencia de carga, blindaje de exploración) y rama **CABLE DE CARGA** (longitud máxima, velocidad de recogida, eficiencia del conductor, resistencia).
  - Cada mejora muestra su nivel, la descripción, el valor actual y el siguiente, y su estado (disponible, sin recursos, bloqueada o máxima).
  - Cada nivel cuesta créditos y minerales y puede exigir otras mejoras.
  - Al comprar se aplica en el momento. Los datos están en `upgrades.py`, y añadir una rama nueva no exige tocar la interfaz.

![Árbol de mejoras](docs/screenshots/upgrade_tree.png)

### Minerales y comercio

Cada mundo tiene yacimientos que se recogen caminando sobre ellos y vuelven a
dar mineral al cabo de 5 minutos. La mochila lleva 30 unidades, más la bodega de
la nave activa.

| Mineral | Rareza | Valor base | Dónde |
|---|---|---|---|
| HIERRO | Común | ¢8 | Terra, Titán, Ferrum, asteroides |
| COBRE | Común | ¢12 | Terra, Verdant, Ferrum, lunas y asteroides |
| HIELO AZUL | Común | ¢10 | Cryon, Glaciar, Bruma, Témpano |
| AZUFRE | Común | ¢15 | Ignis, Brasa, Umbra |
| OBSIDIANA | Poco común | ¢18 | Ignis, Brasa |
| JADE | Poco común | ¢22 | Verdant, Nido, Umbra |
| CUARZO | Poco común | ¢26 | Terra, Cryon, Selenita y varias lunas |
| TITANIO | Raro | ¢34 | Titán, Ignis, Ferrum, asteroides |
| HELIO-3 | Raro | ¢46 | Bolsas de gas en el interior de NIMBUS |
| CRISTAL ESTELAR | Raro | ¢58 | Selenita |
| XENOLITO | Exótico | ¢140 | Titán, Selenita, Umbra, Velo |

Hay **cinco estaciones**:
- PUERTO ALBA (Terra), MERCADO VERDE (Verdant), FORJA TITÁN (Titán) y PUESTO SELENE (Selenita);
- **CÉFIRO**, una estación **flotante** en las nubes de NIMBUS.

Cada estación paga más o menos según su demanda (▲/▼ en la lista). Todas tienen una plataforma donde la nave reposta.

![Terminal de PUERTO ALBA](docs/screenshots/station.png)

### Naves

| Nave | Precio | Bodega | Combustible | Profundidad nominal | Mejora |
|---|---|---|---|---|---|
| GORRIÓN | inicial | 20 | 100 | 200 | — |
| ALCOTÁN | ¢900 | 24 | 150 | 160 | Postquemador |
| MULA | ¢1.500 | 90 | 220 | 260 | Bodega amplia |
| SALAMANDRA | ¢2.600 | 34 | 200 | 320 | Escudo térmico |
| NAUTILO | ¢3.800 | 40 | 280 | 600 | Sonda atmosférica y escudo térmico |

Las naves se compran en la pestaña NAVES de cualquier estación; la nueva espera
en la plataforma. El combustible se recarga deprisa en las plataformas de las
estaciones (y en CÉFIRO) y despacio en cualquier sitio con luz.

### El sistema solar

| Cuerpo | Tipo | Radio | Identidad |
|---|---|---|---|
| **SOL** | Estrella | 320 | Ilumina cada mundo según su posición; su calor daña al acercarse |
| **TERRA** | Planeta (inicio) | 380 | Océanos, ríos y lagos, playas, praderas, bosques, cordillera nevada |
| **IGNIS** | Planeta volcánico | 340 | Lagos y ríos de lava, ceniza, obsidiana, géiseres, gran caldera |
| **CRYON** | Gigante helado | 470 | Mares congelados (resbalan), glaciares, agujas de hielo |
| **VERDANT** | Mundo selvático | 520 | Selva, pantanos, ríos y lagos; el Árbol Madre |
| **TITAN** | Mundo rocoso colosal | 620 | Montañas, cañones y cráteres profundos |
| **NIMBUS** | Gigante gaseoso | 700 | Sin superficie: se explora sumergiéndose en su atmósfera |
| **SELENITA** | Mundo de cristal | 450 | Dunas de vidrio, catedrales de cuarzo, cristal estelar |
| **FERRUM** | Coloso metálico | 900 | El mayor: llanuras de hierro, arcos magnéticos |
| **UMBRA** | Mundo sombrío de metano | 560 | Lagos y ríos oscuros, flora luminiscente |
| CANTO, ROCALLA, TÉMPANO | Asteroides del cinturón | 28–48 | Se puede aterrizar en ellos |
| 14 lunas y asteroides | Satélites | 18–105 | CENIZA, ÁMBAR, NIDO, LUMEN, GLACIAR, BRASA, PERLA, ESQUIRLA, BRUMA, GUIJARRO, FACETA, ÓXIDO, YUNQUE, VELO |

- Entre los planetas interiores y los exteriores hay un **cinturón de asteroides**:
  - 160 **rocas grandes** con colisión. El piloto automático las esquiva. Si la nave choca, la roca se rompe, la nave rebota y pierde velocidad, y el robot a bordo recibe daño. El robot en el espacio rebota contra ellas, y las rocas que lanzas se rompen (si van muy rápido, rompen también la roca del cinturón). Una roca rota vuelve a formarse al cabo de 90 s.
  - Alrededor de CANTO, ROCALLA y TÉMPANO hay una **zona despejada** sin rocas grandes, para aterrizar y despegar con seguridad.
  - Miles de piedras pequeñas y polvo decorativos, sin colisión. Su densidad se ajusta en Ajustes y no cambia las rocas grandes.
- Cada planeta grande tiene varias regiones con relieve y decoración propios y dos **hitos** que descubrir (16 en total).
- Hay **64 fragmentos estelares** repartidos por el sistema.

![Selenita y PUESTO SELENE](docs/screenshots/selenita.png)

![Mapa del sistema (M y alejar con la rueda)](docs/screenshots/system_map.png)

### El gigante gaseoso NIMBUS

En la navegación, NIMBUS aparece con la marca ▼ y "DESCENSO ATMOSFÉRICO": la nave
llega sobre las nubes y empieza a **descender**. La atmósfera tiene seis capas:

| Capa | Profundidad | Rasgos |
|---|---|---|
| ALTA ATMÓSFERA | sobre las nubes | Viento suave |
| NUBES DE AMONÍACO | 0–120 | Viento en contra; aquí flota CÉFIRO |
| CINTURÓN DE TORMENTAS | 120–260 | Viento fuerte, tormentas con rayos |
| NIEBLA DE AGUA | 260–420 | Visibilidad muy baja |
| ABISMO DE HIDRÓGENO | 420–560 | Presión enorme |
| HIDRÓGENO METÁLICO | 560 o más | Letal |

- La **presión** crece exponencialmente y la **temperatura** linealmente con la profundidad.
- Por debajo de la **profundidad nominal** de tu nave (o de los 90 del traje del robot), la presión daña.
- Los **rayos** de las tormentas también dañan.
- Las bolsas de **HELIO-3** son más ricas cuanto más hondas.
- Si la nave queda destruida, se **remolca** a su último aterrizaje.
- El robot también puede entrar a pie: se hunde despacio y sale con los propulsores.

![Cinturón de tormentas de NIMBUS](docs/screenshots/nimbus_storm.png)

![La estación flotante CÉFIRO](docs/screenshots/nimbus_cefiro.png)

### Lanzar rocas

Mientras mantienes el clic (o F) aparecen la flecha de puntería, un medidor de
fuerza y la **trayectoria prevista**, calculada con la misma gravedad que la
simulación. La velocidad inicial es **la velocidad del robot + dirección × fuerza**
(60–480 u/s). Una roca puede quedar **en órbita** (hay que lanzarla desde más
arriba que la cima más alta), **estrellarse** (se rompe si llega rápido),
**fundirse** en la lava, **salpicar** en el agua o **escapar** del sistema.

### Audio

Toda la música y los efectos se **sintetizan al arrancar** (NumPy):
- pasos sincronizados con la animación, salto, aterrizaje, propulsores, motor de la nave, rayos y truenos, comercio, menús, daño y más;
- seis pistas generativas (superficie, espacio, gigante gaseoso, estación, sistema exterior, peligro) que cambian con **fundido cruzado** según dónde estás.

- sonido ambiental según el bioma (viento en la nieve, el desierto o la ceniza; retumbar de la lava).

Si el sistema no tiene audio, el juego funciona igual, sin sonido.

### Efectos visuales

![Nieve en Cryon](docs/screenshots/cryon_snow.png)

- **Atmósferas según su composición**: cada mundo tiene la suya (TERRA nitrógeno y oxígeno azul, VERDANT húmeda y verdosa, IGNIS de CO2 y ceniza rojiza, CRYON fina con cristales de hielo, UMBRA de metano verde azulado; TITAN y FERRUM apenas un velo de polvo).
  - El color va del horizonte al cénit, se aclara con la altura, casi desaparece de noche y se vuelve naranja en el **amanecer y el atardecer**; el limbo iluminado brilla.
  - **Niebla baja** que llena los valles y deja asomar las cumbres.
  - Dentro de una atmósfera el **cielo se tiñe** de su color y tapa en parte las estrellas; al despegar el tinte se desvanece poco a poco hasta el negro del espacio.
  - Las lunas sin aire tienen el borde recortado contra el espacio; el gigante gaseoso tiene una capa enorme y brillante.
- **Árboles altos procedurales**, distintos en cada planeta y más densos en selvas y bosques: robles, abedules y coníferas de hasta 70 u en TERRA; gigantes de la selva con copa en parasol, raíces tabulares y lianas (hasta 96 u) y sauces en VERDANT; tallos luminosos en espiral en UMBRA; troncos calcinados con brasas en IGNIS; pinos escarchados en CRYON. De lejos se dibujan simplificados.

![Atmósferas: puesta de sol en TERRA y metano en UMBRA](docs/screenshots/atmospheres.png)

![Árboles de cada planeta](docs/screenshots/trees.png)

- **Sombras** tramadas de la vegetación, las estaciones, las naves y el robot, proyectadas en sentido contrario al Sol (alargadas al amanecer y al atardecer, sin sombra de noche).
- **Partículas ambientales** según la región: nieve, ceniza y brasas, polvo, esporas, destellos.
- La vegetación alta se mece con el viento en los planetas con atmósfera.
- **Agua**: oleaje que se calma en la orilla, más oscura cuanto más honda, crestas claras, reflejo del Sol en la cara iluminada, espuma en la orilla y en los ríos poco hondos, y en aguas someras se ve el fondo. Los mares, lagos y ríos se quedan en su cuenca aunque pasen horas (antes se desplazaban poco a poco; corregido en la etapa 20).

![Lago en TERRA](docs/screenshots/ocean.png)
- **Temblor de cámara** en aterrizajes duros, rayos, despegues cercanos, choques y muerte.
- Los menús se abren con una transición corta.
- Al empezar un descenso en NIMBUS la cámara se aleja para que se vea la cima de nubes.

### Ajustes

ESC → **S**. Los cambios se aplican al momento y se guardan al cerrar.

![Ajustes](docs/screenshots/settings.png)

- **Gráficos**: resolución (escala de ventana ×1–×4), pantalla completa, límite de FPS (30/60/144/sin límite), contador de FPS, información de rendimiento, efectos del gigante gaseoso (sin velo / velo / velo + bandas), densidad del cinturón, sombras y partículas ambientales (no / pocas / muchas).
- **Audio**: volumen general, efectos, música y silenciar.
- **Juego**: cámara rotativa, ayuda en pantalla, temblor de cámara y transiciones de menú.
- **Controles**: reasignar cualquier acción o restaurar las teclas predeterminadas.

## Cómo funciona

```
main.py           Punto de entrada (argumentos, arranque)
game.py           Bucle: eventos, simulación a paso fijo (120 Hz), naves, salud, comercio, audio, cámara
settings.py       Constantes de física, juego y render
options.py        Ajustes del jugador (guardados en settings.json) y su aplicación
system_config.py  Cuerpos del sistema (PlanetSpec), estaciones, postes de carga, fragmentos
storage.py        Archivos del usuario (JSON, escritura atómica)
system_map.py     Vista de mapa: paso al sistema completo y superposición (órbitas, nombres, nave)
savegame.py       Estado de la partida: nave, robot, cable, mundo, estaciones
saveslots.py      Ranuras de partida versionadas: listar, leer, guardar, borrar, migrar
menu.py           Menú principal con fondo animado, ranuras, confirmaciones
display.py        Ventana, pantalla completa y resolución
input_state.py    Estado de entrada desacoplado de pygame (permite pruebas)
controls.py       Acciones y teclas reasignables

physics.py        GravityField: gravedad de juego que siente el robot
orbital.py        OrbitalSystem: gravitación newtoniana (leapfrog), choques
rocks.py          Rocas (arrays NumPy) y predicción de trayectoria
planet.py         Planet: perfil polar del terreno, líquidos, regiones, allanado de plataformas
worldgen.py       Generación de los planetas grandes: regiones, relieve, mares, ríos, lagos, hitos
belt.py           Cinturón de asteroides: rocas con colisión, esquiva, grava y polvo
gasgiant.py       Interior del gigante gaseoso: capas, presión, tormentas, HELIO-3, estación flotante
player.py         Movimiento del robot: suelo, aire, agua, lava, hielo, gas, propulsores, cable
robot.py          Esqueleto y animación procedural, batería y cable corto (Verlet)
tether.py         Cable de carga tendido por el suelo: carrete, holgura, tensión, carga según longitud
upgrades.py       Mejoras del robot y del cable: niveles, costes, requisitos, estadísticas
items.py          Objetos, barra rápida + rejilla (Slots), robot fijo, celdas de energía
inventory_ui.py   Inventario con arrastrar y soltar, árbol de mejoras, barra rápida del HUD
ships.py          Naves: despegue, crucero, aterrizaje, descenso atmosférico, rutas
ship_designs.py   Modelos de nave y sus características
economy.py        Minerales, inventario, precios, perfil
stations.py       Estaciones comerciales y elección de su emplazamiento
health.py         Salud y peligros del entorno
lighting.py       Iluminación de cada cuerpo según el Sol
world.py          Construcción y actualización del sistema
entities.py       Géiseres, lanzaderas (heredadas, sin uso) y fragmentos
particles.py      Partículas
fx.py             Sombras, partículas ambientales y temblor de cámara
audio.py          Síntesis de efectos y música, AudioManager

renderer.py       Orquesta el dibujo de todo
large_render.py   Planetas grandes por píxel en coordenadas polares
atmosphere.py     Atmósferas por composición: colores, dispersión aproximada, niebla, tinte del cielo
flora.py          Árboles altos procedurales por especie y su densidad por región
planet_render.py  Cuerpos pequeños por píxel
gas_render.py     Velo atmosférico, tormentas, rayos y estación flotante
star_render.py    El Sol
robot_render.py   El robot
ship_render.py    Las naves
background.py     Nebulosa con tramado y estrellas con paralaje
procgen.py, biomes.py   Ruido, texturas y paletas
camera.py         Seguimiento suave, rotación con la curvatura, zoom
hud.py, ui.py     Interfaz, menús y paneles
pixelfont.py      Fuente bitmap 5×7 propia (con tildes)
tests/            Pruebas (pytest)
```

### Dos gravedades (decisión de diseño)

- **El robot** usa una gravedad *de juego*: radial, intensa y constante cerca de
  la superficie, combinada suavemente entre cuerpos. Así caminar y saltar se
  sienten igual en todos los planetas, sea cual sea su tamaño.
- **Lunas, asteroides pequeños y rocas** usan **gravitación newtoniana**
  integrada con *leapfrog* a paso fijo, con esferas de influencia que mantienen
  estable el sistema.
- El Sol, los planetas grandes y los asteroides del cinturón están **anclados**
  para que la navegación sea jugable.

## Pruebas

```bash
pip install pytest
```

```bash
python -m pytest -q
```

Hay 207 pruebas (unos 4,5 minutos). Cubren la física y las órbitas, las rocas, los planetas
y su agua, el robot, la salud, la economía, las naves y sus viajes, el gigante
gaseoso, el audio, los ajustes y partidas conducidas con eventos reales. Las
pruebas usan una carpeta temporal y nunca tocan los archivos del jugador. Sin
ventana: `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python -m pytest -q`.

La **integración continua** (`.github/workflows/tests.yml`, GitHub Actions) ejecuta
las pruebas y un arranque de 300 frames sin ventana en Linux, Windows y macOS con
Python 3.13, y en Linux con Python 3.11.

## Problemas conocidos

- **Windows y macOS solo comprobados en la integración continua**: las 207 pruebas y un arranque de 300 frames pasan en `windows-latest` y `macos-latest` (GitHub Actions, sin ventana, controladores SDL `dummy`). Nadie ha jugado todavía con ventana, teclado y sonido reales en esos sistemas.
- **Pantalla completa sin probar en un monitor real.** Con el controlador `dummy` se activa sin errores; si falla, el juego vuelve a ventana y avisa.
- **Audio sin escuchar.** Se ha comprobado que los sonidos se generan y se reproducen en sus canales, pero no se han escuchado: la mezcla puede necesitar ajustes.
- **Rendimiento** (Linux sin ventana, sin GPU, a 640×360):
  - 10–15 ms por frame en la superficie (Terra, Verdant, Umbra, Cryon) con todos los efectos; 10–12 ms con los efectos bajos;
  - 7–12 ms en vuelo y en el gigante gaseoso;
  - 10–17 ms cerca de los planetas exteriores.

  En equipos lentos, desactiva las sombras y las partículas ambientales y baja la densidad del cinturón y los efectos del gas en Ajustes.
- En el cinturón solo chocan las rocas grandes (la grava es decorativa), y las rocas lanzadas no chocan entre sí.
