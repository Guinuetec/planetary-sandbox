# Estado del desarrollo — Planetary Sandbox

Documento de traspaso para continuar el trabajo en otra sesión. Se actualiza al terminar cada etapa.

- Rama de trabajo: `claude/interplanetary-expansion` (creada desde `main` @ `5763305`, subida a GitHub).
- **No se fusiona nada en `main`** (lo hace el usuario). Las etapas 1–5 se fusionaron en el PR #3. Las etapas 6–9 están en el PR #4 (https://github.com/Guinuetec/planetary-sandbox/pull/4), sin fusionar; los commits siguientes de esta rama se añaden a ese PR mientras siga abierto.
- Pila: Python 3.13, pygame-ce 2.5.8, NumPy. El juego es **2D** (planetas circulares vistos de canto) y conserva esa arquitectura.
- Pruebas: `python -m pytest -q`.
  - Sin ventana: `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy`.
  - `tests/conftest.py` guarda el perfil en un directorio temporal (`PLANETARY_SANDBOX_HOME`).
- **No se ha podido probar en Windows** (no había ningún equipo Windows conectado). Hay que indicarlo en el PR.

## Etapas completadas

| Etapa | Commit | Contenido |
|---|---|---|
| 1 | `87afd54` | Sol físico (`star_render.py`), iluminación por estrella (`lighting.py`), disposición del sistema, salud y peligros (`health.py`) |
| 2 | `c0a7477` | Robot con animación procedural (`robot.py`, `robot_render.py`), cable de carga, batería, propulsores, acciones reasignables (`controls.py`) |
| 3 | `2d385f4` | Minerales e inventario (`economy.py`), créditos, perfil persistente (`storage.py`), estaciones (`stations.py`), mercado de naves y UI (`ui.py`) |
| 4 | `3b5793f` | Naves como transporte (`ships.py`): despegue, crucero con piloto automático, aterrizaje, combustible, navegación, E subir/bajar, B llamar a la nave |
| 5 | `992d26d` | Cinturón de asteroides (`belt.py`), 3 asteroides aterrizables, 3 planetas exteriores (SELENITA, FERRUM, UMBRA) con lunas, PUESTO SELENE, ríos y lagos |
| 6 | `95ec7d6` | Gigante gaseoso NIMBUS explorable (ver abajo) |
| 7 | `45cf75d` | Audio procedural: efectos y música por entorno (ver abajo) |
| 8 | `3dc6b46` | Menú de ajustes con guardado y reasignación de teclas (ver abajo) |
| 9 | `9710a84` | Preparación de la versión: README nuevo, capturas, correcciones encontradas en la revisión final (ver abajo) |
| 10 | `2de4474` | Pulido visual y sensación de juego: sombras, partículas ambientales, viento, temblor, transiciones, rendimiento (ver abajo) |
| 11 | `a9beede` | Persistencia de la partida: nave, robot, hitos y mundos visitados (ver abajo) |
| 12 | `9965b74` | Cinturón con colisión y piloto automático que esquiva (ver abajo) |
| 13 | `1306fe4` | Vista de mapa hasta el sistema completo, con superposición (ver abajo) |
| 14 | `e4ca0d6` | Pendientes caminables, integración continua en Linux/Windows/macOS, `--frames` (ver abajo) |
| 15 | `0aad4af` | Cable de carga avanzado: tendido por el suelo, carrete, 5 longitudes, tensión, carga según la longitud (ver abajo) |
| 16 | `5a0a3d7` | Barra rápida, inventario 5×3 con arrastrar y soltar, robot como objeto fijo, celdas de energía, árbol de mejoras (ver abajo) |
| 17 | `218ed6b` | Menú principal animado, 6 ranuras de partida versionadas, F11 pantalla completa, partida completa en la ranura (ver abajo) |
| 19 | `cf6e5f7` | Robot rediseñado: piezas, articulaciones, pinza, carrete, giro suave, gestos en reposo, pose de carga, polvo al pisar (ver abajo) |
| 20 | `bdc9abf` | Fallo de los océanos que se deslizaban con el tiempo (causa raíz corregida) y agua con profundidad, crestas, reflejos, espuma y transparencia (ver abajo) |
| 21 | (ver git log) | Atmósferas según la composición (dispersión aproximada, puestas de sol, niebla baja, tinte del cielo al entrar) y árboles altos procedurales por especie y bioma (ver abajo) |

### Etapa 6: gigante gaseoso (hecha)

- **`gasgiant.py`**:
  - 6 capas por profundidad bajo la cima de nubes, cada una con color, viento y turbulencia propios: ALTA ATMÓSFERA, NUBES DE AMONÍACO, CINTURÓN DE TORMENTAS, NIEBLA DE AGUA, ABISMO DE HIDRÓGENO e HIDRÓGENO METÁLICO.
  - Presión exponencial (`pressure_at`) y temperatura lineal (`temperature_at`).
  - `damage_rate(depth, rating)`: 0 hasta la profundidad nominal, creciente después y letal en el hidrógeno metálico.
  - Tormentas que derivan con el viento y lanzan rayos.
  - Bolsas de **HELIO-3** que se regeneran y son más ricas cuanto más hondas.
  - Estación flotante `SkyStation` **CÉFIRO**.
- **Descenso en nave** (`ships.py`, estado `dive`):
  - Se elige NIMBUS en navegación (marca ▼, "DESCENSO ATMOSFÉRICO"); la nave llega sobre CÉFIRO.
  - W/S bajan y suben, A/D desplazan; el viento de cada capa arrastra la nave.
  - Cada nave tiene `depth_rating`: GORRIÓN 200, ALCOTÁN 160, MULA 260, SALAMANDRA 320, NAUTILO 600.
  - E atraca en CÉFIRO (abre su terminal y llena el depósito) o abre la navegación para salir del descenso.
- **Supervivencia a bordo** (`game.py`):
  - La presión por debajo de la profundidad nominal y los rayos dañan la salud.
  - Al morir, la nave se remolca a su último aterrizaje (`ship.home`) y el jugador reaparece en su último lugar seguro.
- **A pie** (`player.py`, `health.py`):
  - Ya no hay reaparición instantánea: el robot entra en la atmósfera.
  - Flotabilidad y arrastre: se hunde a unos 25 u/s; los propulsores permiten salir.
  - Peligro `hazard_gas_pressure`, con profundidad nominal del traje de 90; los rayos dañan y se recoge HELIO-3.
- **Render** (`gas_render.py`):
  - Velo atmosférico tramado (Bayer) del color de la capa, que se oscurece con la profundidad, con bandas de nubes arrastradas por el viento y destello de rayo.
  - Nubes de tormenta, rayos, bolsas y la estación flotante (globos, casco, plataforma y hélices).
  - Calidad configurable con `settings.GAS_FX_QUALITY` (0, 1 o 2).
- **HUD**: indicador de profundidad (capas, profundidad nominal, aplastamiento, presión en bar, temperatura en K, avisos "PRESIÓN CRÍTICA" y "TORMENTA ELÉCTRICA").
- Corregido: cambiar de nave estando a bordo (desde CÉFIRO) sustituye la nave en el sitio.
- **Pruebas**: `tests/test_gasgiant.py` (10). La prueba antigua `test_gas_giant_has_no_surface` se adaptó: ahora se entra en la atmósfera y nunca se aterriza.
- **Rendimiento** del descenso (Linux sin ventana, 640×360): mediana de 11–12 ms por frame, máximo unos 20 ms.

### Etapa 7: audio (hecha)

- **`audio.py`**: todo el sonido se sintetiza con NumPy al arrancar (unos 0,05 s); no hay archivos de audio ni música de terceros.
  - 33 efectos: pasos (2 variantes), salto, aterrizaje, chapoteo, recogida, HELIO-3, venta, compra, navegación de menús, abrir y cerrar, error, daño, muerte, reaparición, enchufar y desenchufar el cable, lanzamiento, impacto, salpicadura, chisporroteo, géiser, despegue, aproximación, trueno, atraque, hito y fragmento.
  - 4 bucles continuos: motor de la nave, propulsores, viento y calor estelar.
  - 6 pistas generativas en bucle estéreo (superficie, espacio, gas, estación, sistema exterior, peligro). Se generan la primera vez que se necesitan.
- **`AudioManager`**:
  - antirrebote por efecto; panorámica estéreo; 2 canales de música con fundido cruzado de 2,2 s; 4 canales reservados para bucles;
  - si `pygame.mixer` falla, queda desactivado sin errores y sigue anotando el historial `played` (lo usan las pruebas);
  - `PLANETARY_SANDBOX_MUTE=1` lo desactiva (`settings.AUDIO_ENABLED`).
- **Integración en `game.py`**:
  - `sfx(name, where, volume)` da panorámica según la posición en pantalla y atenúa lo que está fuera de ella.
  - Los pasos siguen el ciclo de la animación del robot (`rig.phase`).
  - Los truenos suenan según la distancia (`THUNDER_RANGE`).
  - Los sonidos de interfaz salen de `ui.py` (`Panel.sound`): mover la selección, mensajes de error.
  - La música cambia con el entorno (`audio_environment`): estación abierta → peligro por calor (>0,3) → gas → vuelo → planeta exterior (más allá de `OUTER_MUSIC_RADIUS`) → superficie.
- **Pruebas**: `tests/test_audio.py` (14) cubre la síntesis, las pistas en bucle, el gestor con y sin mezclador, y los sonidos y la música en el juego (pasos, salto, aterrizaje, viaje en nave, estación, descenso en gas).
- **Limitación**: se ha probado con el controlador de audio `dummy` de SDL. Se comprueba que los sonidos se crean y reproducen en canales, pero **nadie los ha escuchado**; los niveles de mezcla pueden necesitar ajustes a oído.
- **Rendimiento**: el audio añade unos 0,4 ms por frame (22,6 frente a 22,2 ms en la superficie de Terra, Linux sin ventana).

### Etapa 8: ajustes (hecha)

- **`options.py`**: `Options` (gráficos, audio, juego) se guarda junto con las teclas en `settings.json` mediante `storage.py`. Los valores dañados o fuera de rango se ignoran o se recortan.
- **Menú** `ui.SettingsUI`: se abre con **S en el menú de pausa** (ESC). Tiene 4 pestañas:
  - **GRÁFICOS**: escala de ventana ×1–×4, pantalla completa, límite de FPS (30/60/144/sin límite), contador de FPS, efectos del gigante gaseoso (sin velo / velo / velo + bandas) y densidad del cinturón (baja/media/alta).
  - **AUDIO**: volumen general, efectos, música y silenciar.
  - **JUEGO**: cámara rotativa y ayuda en pantalla.
  - **CONTROLES**: ENTER reasigna la acción elegida (ESC cancela); una fila restaura las teclas predeterminadas.
- **Cada cambio se aplica al momento** (`Game.apply_options`):
  - la ventana se recrea;
  - `GasRenderer.quality` sustituye a la lectura directa de `settings.GAS_FX_QUALITY`;
  - el cinturón se regenera con menos rocas (es decorativo, así que no se pierde estado);
  - `AudioManager.set_volumes`, la cámara, `hud.show_help` y `hud.show_fps` se actualizan;
  - el límite de FPS lo usa el bucle principal.
- El archivo se guarda al cerrar el menú y al salir.
- `--scale` en la línea de órdenes manda sobre el valor guardado.
- Las teclas C y H también actualizan sus ajustes.
- La barra de ayuda del HUD y el menú de pausa muestran las **teclas asignadas en ese momento** (`hud.controls_lines`, `Bindings.short`).
- Una acción sin tecla muestra "SIN TECLA".
- **Pruebas**: `tests/test_options.py` (9) cubre los datos dañados, el guardado y la carga, la aplicación real de cada ajuste, el cambio de tamaño de ventana, que la pantalla completa no rompe nada, el flujo completo del menú desde la pausa (volumen, reasignar, ESC durante la captura, guardado en disco, tecla nueva funcionando), restaurar teclas, el límite de FPS en el bucle y los textos de ayuda tras reasignar.
- **Limitación**: la pantalla completa (`FULLSCREEN | SCALED`) solo se ha probado con el controlador de vídeo `dummy`, donde se activa sin error. **No se ha comprobado en un monitor real.** Si `set_mode` falla, el juego vuelve a ventana y avisa.

### Etapa 9: preparación de la versión (hecha)

- **README.md reescrito** (en español), verificado contra el código:
  - instalación en Linux, macOS y Windows (PowerShell y `cmd`);
  - dónde se guardan los archivos y las variables de entorno;
  - controles a pie, en la nave y en los menús;
  - minerales con su rareza, valor y dónde aparecen; naves con sus características; el sistema solar y las capas de NIMBUS;
  - audio, ajustes, arquitectura, pruebas y problemas conocidos.
- **Capturas nuevas** en `docs/screenshots/`: superficie, estación, ajustes, despegue, Selenita, tormentas de NIMBUS y CÉFIRO. `docs/screenshot.png` y `docs/system.png` (versión anterior) se conservan sin usar.
- **Instalación limpia comprobada**: entorno virtual nuevo, `pip install -r requirements.txt` (pygame-ce 2.5.8, NumPy 2.5.5), 162 pruebas pasan y `main.py` arranca.
- **Errores encontrados al revisar las capturas y corregidos**:
  - **Muro de agua junto a PUERTO ALBA**. Tenía dos causas:
    1. `stations.best_site` devolvía el ángulo pedido aunque estuviera bajo el agua si no encontraba sitio seco en ±0,45 rad. La estación se construía en el fondo del mar. Ahora amplía la búsqueda hasta encontrar tierra seca.
    2. `Planet.flatten` tenía la condición invertida y borraba el agua que seguía por encima del terreno. Así quedaba una zanja seca con paredes de agua. Ahora solo seca lo que la plataforma deja por encima del agua.
  - **Agua sobre orillas rebajadas**: el segundo `_limit_slope` (tras ríos y lagos) podía bajar orillas. Se añade `worldgen._settle_water`; en UMBRA había un caso de 0,6 u.
  - **Avisos superpuestos** a la indicación de interacción (p. ej. "DESEMBARCO EN…" sobre "E SUBIR A…"). Los avisos van ahora encima del recuadro.
  - **Indicador de profundidad** del gigante gaseoso superpuesto a la lista de minerales. Ahora empieza debajo de la columna derecha.
- **Pruebas nuevas** en `tests/test_outer.py` (2): ningún líquido queda por encima de su orilla seca ni hay tierra seca bajo el nivel del mar; las estaciones, sus plataformas y la aparición están en seco.
- La aparición en Terra cambió de sitio, porque ahora la estación está en tierra firme. Las pruebas de caminar, lado diurno y caída siguen pasando.

### Etapa 10: pulido visual y sensación de juego (hecha)

- **Rendimiento primero**: `large_render.LargeBodyVisual.draw` calcula cada capa (suelo, banda de superficie, cielo) solo sobre los píxeles que la necesitan. Comprobado píxel a píxel contra la versión anterior en 162 escenas: 0 píxeles distintos, 4,65 → 3,34 ms de media (~28 % más rápido).
- **`fx.py`** (nuevo):
  - `ShadowCaster`: sombras tramadas (Bayer 2×2) a lo largo de la superficie, en sentido contrario al Sol; más largas con el Sol bajo, ninguna de noche. Proyectan sombra la vegetación alta (hasta 48), las estaciones, las naves posadas y el robot.
  - `Ambient`: partículas por región o bioma (nieve, brasas, polvo, esporas, brillo, destellos). Niveles 0/55/130; solo con zoom ≥ 0,45; nada en el Sol ni en el gas.
  - `Shake`: temblor por "trauma" (decae 1,6/s, desplazamiento = trauma² · 5 px). Se activa con aterrizajes duros, lava, rayos, despegues y aterrizajes cercanos, muerte, choques orbitales y truenos cercanos.
- **Viento**: la vegetación alta se mece en planetas con atmósfera (`planet_render`, desactivado con las partículas a 0).
- **Cámara del descenso en NIMBUS**: con profundidad < 60 el zoom se reduce (mínimo 0,45) para que la cima de nubes quede en pantalla. A −170 u el zoom es 0,63; en la cima, el normal.
- **UI**: transición de 0,2 s al abrir menús; recuadro de rendimiento con F3 (tiempos de simulación y dibujo, partículas, sombras).
- **Sonido ambiental**: viento según el bioma y retumbar cerca de la lava.
- **Ajustes nuevos** (`options.py`, guardados): sombras, partículas ambientales (NO/POCAS/MUCHAS), información de rendimiento, temblor de cámara, transiciones de menú. Acción reasignable `perf` (F3).
- **No hay** posprocesado de pantalla completa: todos los efectos se dibujan con la misma paleta y tramado.
- **Rendimiento medido** (mediana ms/frame, Linux sin ventana, 640×360):

  | Ajustes | TERRA | VERDANT | UMBRA | CRYON |
  |---|---|---|---|---|
  | Bajos (sin gas, sin cinturón, sin sombras ni partículas) | 11,5 | 10,5 | 10,7 | 9,8 |
  | Altos | 13,9 | 14,7 | 11,0 | 10,3 |

- **Pruebas**: `tests/test_fx.py` (9): estilos, partículas y niveles, sombras de día y de noche y su dirección, temblor, ajustes aplicados, temblor al aterrizar fuerte, zoom del descenso, transición de menú y recuadro de rendimiento, sonido de viento.
- **Capturas**: `docs/screenshots/surface.png` renovada y `docs/screenshots/cryon_snow.png` nueva.

### Etapa 11: persistencia de la partida (hecha)

- **`savegame.py`** (nuevo) guarda `savegame.json` junto a `profile.json`, con la misma frecuencia (cada 30 s, al cerrar menús, al comerciar y al salir):
  - la nave activa: cuerpo, ángulo, combustible y orientación. Si está en vuelo o en el gigante gaseoso se guarda `Ship.home`, su último aterrizaje;
  - el robot: el punto donde está si pisa tierra seca (también lunas y asteroides), si no `safe_spot`. Si va a bordo, al cargar baja junto a la nave;
  - hitos descubiertos y mundos visitados.
- **Validación**: versión distinta, cuerpo inexistente o sin superficie (Sol, NIMBUS), ángulo no finito, combustible inválido (se limita a 0..depósito), nave que ya no es la activa del perfil, tipos erróneos: cada campo inválido se ignora y se usa el valor de una partida nueva. Los ángulos pasan por `dry_angle_near`.
- Al cargar se muestra "PARTIDA RESTAURADA EN …".
- **Pruebas**: `tests/test_savegame.py` (18): reinicio completo con dos mundos distintos, guardado en pleno vuelo, robot en una luna pequeña, 13 casos de datos dañados, combustible y orientación fuera de rango, archivo corrupto. `tests/conftest.py` borra `savegame.json` antes de cada prueba para que las demás empiecen en el punto de inicio.
- **Comprobado a mano** (sin ventana, carpeta temporal): el guardado automático escribe el archivo a los 30 s y un segundo arranque lo carga sin errores.

### Etapa 12: cinturón con colisión (hecha)

- **`belt.py`**:
  - 160 **rocas peligrosas** (`HAZARDS`, tamaño 14–46) con un generador propio (`seed + 7`), así que son las mismas con cualquier ajuste de densidad. La grava decorativa se limita a un tamaño de 12: toda roca grande que se ve es peligrosa.
  - `hazard_state(t)` (posiciones, radios de choque, velocidades orbitales, activas), `hit_test`, `shatter` (rota durante `BROKEN_TIME` = 90 s; no se dibuja ni choca) y `avoidance` (desvío lateral según la roca más amenazante en un pasillo por delante).
  - **Zonas despejadas** alrededor de CANTO, ROCALLA y TÉMPANO (radio + 320): las rocas peligrosas se encogen en un borde de 140 u y dentro no existen. Es una convención de juego, como el anclaje de los cuerpos: sin ella, las órbitas de las rocas cruzan los asteroides aterrizables y el choque en la aproximación final era inevitable.
- **Nave** (`ships.py`): en crucero, y en la aproximación final hasta 150 u del punto de llegada, el piloto automático suma el desvío a la velocidad deseada (`Ship.avoid_belt`). Si choca: la roca se rompe, la nave rebota amortiguada, sale de la roca y emite `belt_hit`.
- **Juego** (`game.py`): `belt_hit` da sonido, esquirlas, temblor, aviso y daño al robot a bordo (`BELT_HIT_DAMAGE` · velocidad). El robot en el espacio rebota contra las rocas (`_belt_player`), con daño por encima de 60 u/s. Causa de muerte "CHOQUE CON UN ASTEROIDE".
- **Rocas lanzadas** (`World._belt_rocks`): se rompen contra las rocas del cinturón; por encima de `BELT_BREAK_SPEED` (500 u/s) rompen también la del cinturón.
- Cambiar la densidad en Ajustes reconstruye el cinturón conservando las zonas despejadas y las rocas rotas.
- **Medido** (160 viajes desde TERRA a 8 destinos, 4 momentos distintos y las 5 naves): sin esquivar, 18 choques; esquivando, **0**. Todos aterrizan, y el tiempo total de viaje sube un 1 % (2404 → 2428 s).
- **Pruebas**: `tests/test_belt.py` (11): rocas independientes de la densidad, zonas despejadas, choque de la nave (rotura, rebote, regeneración), 6 rutas que chocan sin esquivar y no chocan esquivando, rocas lanzadas lenta y rápida, rebote y daño del robot, cambio de densidad. `test_options` y `test_outer` usan ahora `n_gravel` (el número de rocas decorativas), porque `count` incluye las peligrosas.
- Comprobado visualmente: el cinturón se dibuja igual y no hay saltos en el borde de las zonas despejadas.

### Etapa 13: mapa del sistema completo (hecha)

- **Se conserva** el comportamiento de M: abre el mapa con el zoom de antes (0,075) alrededor del jugador, y otra pulsación lo cierra y recupera el zoom. La prueba antigua `test_map_view_and_shards` pasa sin cambios.
- **`system_map.py`** (nuevo):
  - `fit_zoom`: el zoom con el que cabe todo el sistema (cuerpos y cinturón) con rotación 0 (≈0,0076 a 640×360). `settings.ZOOM_MIN` baja de 0,008 a 0,006 para poder llegar.
  - `blend`: 0 con el zoom del mapa cercano, 1 con el del sistema (interpolación logarítmica suavizada). Se calcula con el zoom **real** de la cámara, así el centro se desplaza al ritmo del alejamiento y la nave no sale de la pantalla durante la transición.
  - `camera_target`: mezcla el objetivo de la cámara (jugador o nave) con el Sol y lleva la rotación a 0 (norte arriba).
  - `draw_overlay`: órbitas de los cuerpos principales, bordes del cinturón, punto mínimo y nombre de cada cuerpo, estaciones de superficie y flotantes, la nave (y su ruta en vuelo) y el robot. Las etiquetas no se solapan: un cuerpo principal prueba debajo, encima, derecha e izquierda; una luna sin sitio no se rotula.
- En el mapa, la rueda no aleja más allá de 0,85 · `fit_zoom`. Al cerrar el mapa se borra el desplazamiento manual.
- **Rendimiento** (mediana ms/frame): mapa cercano 8,6; intermedio 11,2; sistema completo 12,5.
- **Pruebas**: `tests/test_map.py` (4): la mezcla va de 0 a 1 y es monótona; `fit_zoom` contiene todos los cuerpos; con eventos reales (M y rueda) el mapa llega al sistema centrado en el Sol con rotación 0, marca todos los cuerpos principales, las órbitas, todas las estaciones, la nave y el robot, y al cerrar vuelve al zoom y a la posición del jugador; la ruta y la nave se marcan durante un crucero.
- Captura nueva: `docs/screenshots/system_map.png`.

### Etapa 14: verificación y robustez (hecha)

- **Pendientes caminables**: `_limit_slope` (suavizado local) necesita del orden de anchura² iteraciones en acantilados altos y se quedaba en su tope de 4000 con TITAN (1,37), SELENITA (1,05) y FERRUM (1,06) por encima del límite. Nuevo `worldgen._clamp_slope`, que se aplica al final y solo si hace falta:
  - recorre el perfil en los dos sentidos y **eleva** el lado bajo de cada escalón (talud); nunca excava, así que no aparece tierra bajo el mar. Después se vuelve a asentar el agua;
  - comprobado contra la versión anterior: TERRA, VERDANT, CRYON, IGNIS y UMBRA son idénticos byte a byte, y el agua de todos los planetas también. Cambian 1397/431/932 muestras de TITAN/SELENITA/FERRUM (como mucho 15,3/2,6/5,5 u). Pendiente máxima ahora: 0,95 en todos.
- **`main.py --frames N`**: juega N frames y sale por el camino normal (guarda). Lo usa la CI como comprobación de arranque.
- **Integración continua** (`.github/workflows/tests.yml`): pruebas y arranque de 300 frames (comprobando que se escriben `profile.json`, `savegame.json` y `settings.json`) en ubuntu, windows y macos con Python 3.13, y en ubuntu con Python 3.11.
  - **Primera ejecución** (run 48986149752, commit `e4ca0d6`): las cuatro configuraciones en verde. 207 pruebas pasan en cada una (Linux 3,5 min, macOS 4,5 min, Windows 5,6 min) y el arranque también.
  - Es la primera vez que el juego se ejecuta en Windows y macOS, aunque sin ventana real.
- **Python 3.11** comprobado también en local (entorno virtual limpio, NumPy 2.4.6).
- **Revisión final**: partida guardada en una luna en órbita → al cargar, el robot está sobre su superficie y sigue caminando sin daño.
- **Pruebas nuevas** (3): todas las superficies sólidas cumplen la pendiente, `_clamp_slope` es exacto, solo sube y no cambia un perfil válido, y `main.py --frames` sale con código 0 y guarda.

### Etapa 15: cable de carga avanzado (hecha)

Petición "Three new development phases", fase 1. Las fases 2 y 3 son las etapas 16 y 17; la antigua etapa 15 (taladros) pasa a ser la 18.

- **`upgrades.py`** (nuevo): datos de todas las mejoras, en dos ramas ampliables (`BRANCHES`).
  - **Robot**: batería (100→230), eficiencia de movimiento (gasto ×1→×0,55), eficiencia de carga (×1→×1,8) y exploración (resistencia al calor, la presión, los rayos y la lava, 0→50 %).
  - **Cable**: longitud (5 niveles con nombre: BÁSICO 40 u, EXTENDIDO 140, DE LARGO ALCANCE 450, PLANETARIO 1400, DE ALCANCE EXTREMO 3600), velocidad del carrete (30→500 u/s), conductor (×1→×3) y fiabilidad (aguanta la tensión 1→15 s).
  - Cada nivel cuesta créditos y minerales y puede pedir niveles de otras mejoras. `can_buy`/`buy` usan el `Profile` existente. Los niveles se guardan en `profile.json` (`upgrades`), y al cargar se limpian los valores dañados.
  - Los niveles se compran en el árbol de mejoras (etapa 16).
- **`tether.py`** (nuevo): el cable largo es un recorrido sobre la superficie del planeta, con la posición expresada como longitud de arco (tablas por planeta, `arc_at`/`angle_at`). Por eso sigue el relieve y puede dar media vuelta al planeta.
  - Tendido automático al caminar. Al volver queda **holgura**, que se dibuja como un cable flojo; **Q** la recoge y **X** suelta más del carrete. Se guarda el sobrante y se ve la reserva.
  - Al llegar a la longitud máxima el robot queda **retenido** (en el aire se anula la velocidad hacia fuera). Si sigues tirando se acumula tensión; pasado el tiempo de fiabilidad la clavija **se suelta del poste**.
  - Despegar, subir a la nave o alejarse más de 420 u del suelo lo arranca. Desenchufado, el cable se recoge solo a 1,5× la velocidad del carrete.
  - **Carga**: conectar tarda 1 s. Luego `CABLE_CHARGE_BASE` (11/s) × eficiencia / (1 + tendido/conductor). Con el básico una batería vacía se llena en unos 10 s (medido: 8,5–12 s en la prueba). Más cable → más lento; las mejoras lo compensan.
  - El cable corto de Verlet (`robot.ChargeCable`) se conserva: une el robot con el último punto del cable tendido, así sigue colgando y balanceándose.
- **HUD**: barra de longitud (roja en el tope), estado (CONECTANDO %, CARGANDO x/S · LLENA EN n S, BATERÍA LLENA, RECOGIENDO, ¡TENSIÓN n%!), nombre del cable, reserva y holgura. Sonidos nuevos: carrete, carga lista, aviso de tensión, batería llena.
- **Dibujo**: `renderer._draw_tether` dibuja solo el tramo visible, con franjas si hay zoom y pulsos de energía mientras carga. Captura: `docs/screenshots/cable.png`.
- **Pruebas**: `tests/test_cable.py` (15):
  - tablas de arco;
  - carga básica en unos 10 s, carga más lenta con más cable y más rápida con mejoras;
  - los 5 niveles retienen al robot en su longitud;
  - el extremo llega a la cara opuesta de FERRUM y sigue cargando;
  - holgura, Q y X; recogida tras desenchufar; la fiabilidad alarga el tiempo antes de soltarse; despegar arranca el cable;
  - teclado real (E, D, A, Q, X) con HUD y dibujo;
  - compra y guardado de mejoras.
  - `tests/test_robot.py` está adaptado a la nueva API.
- **Comprobado en el juego** (sin ventana, capturas revisadas): básico y planetario en TERRA, el cable sigue el relieve, la holgura se recoge y al desenchufar se recoge solo.

### Etapa 16: inventario, barra rápida y árbol de mejoras (hecha)

Petición "Three new development phases", fase 2.

- **`items.py`** (nuevo): `Slots` con 20 huecos (0–4 barra rápida, 5–19 rejilla 5×3) y el hueco activo de la barra.
  - Las **cantidades no se duplican**: salen de `Profile.inventory` (minerales, la economía de siempre) y de `Profile.cells`. `Slots` solo guarda dónde está cada tipo.
  - Cada tipo ocupa un hueco con toda su pila. No se pueden partir pilas; la capacidad sigue siendo la de la mochila + bodega en unidades.
  - `sync` quita lo que se acabó y coloca lo nuevo (lo que se usa, en la barra; los minerales, en la rejilla). También **repone el robot** si faltara: siempre hay exactamente uno.
  - `move` es arrastrar y soltar: mueve, o intercambia si el destino está ocupado. No existe ninguna operación para tirar objetos.
  - Se guarda en `profile.json` (`slots`, `cells`), y los datos dañados se limpian al cargar.
- **Objetos**:
  - **robot** (fijo; usarlo abre el árbol de mejoras en la rama ROBOT);
  - **celda de energía** (consumible nuevo: +50 de batería; se compra en la pestaña nueva **SUMINISTROS** de las estaciones, ¢60, máximo 5; con la batería llena no se gasta);
  - **minerales** (usarlos solo explica para qué sirven).
- **Teclas nuevas** (reasignables en Ajustes): 1–5 barra rápida, Z usar objeto, U árbol de mejoras.
  - **E es contextual**: si no hay terminal, nave, cable ni poste cerca, abre y cierra el inventario.
  - I y TAB siguen abriéndolo.
  - La ayuda de la parte inferior se ha reorganizado para que quepan.
- **`inventory_ui.py`** (nuevo):
  - **`InventoryUI`** sustituye al panel anterior (`ui.InventoryUI`, eliminado; la pestaña INVENTARIO de las estaciones no cambia). Arrastrar y soltar con el ratón: el juego pasa ahora a los paneles también `MOUSEBUTTONUP` y `MOUSEMOTION`. Con el teclado: flechas, ENTER coge y suelta, 1–5 manda a la barra, Z o clic derecho usan. Hay una ficha con icono, descripción, cantidad y valor, más el resumen de carga y nave.
  - **`UpgradeTreeUI`** tiene una pestaña por rama de `upgrades.BRANCHES`. Cada mejora es una fila de nodos por nivel unidos por líneas (comprado, siguiente disponible, bloqueado o pendiente). La ficha muestra la descripción, el valor actual y el siguiente, el coste con lo que tienes y los requisitos. ENTER o clic compran (sonido `upgrade`) y `Game.on_upgrade` aplica y guarda. Desde el inventario, ESC vuelve a él.
  - **Barra rápida del HUD**: siempre visible abajo a la izquierda, con el hueco activo resaltado y el nombre del objeto al cambiar.
- **Iconos** procedurales nuevos para el robot y la celda. La fuente añade ✓ ✗ → × ◀ ▶.
- **Pruebas**: `tests/test_inventory.py` (10).
  - disposición y `sync`;
  - 3000 operaciones aleatorias sin perder nunca el robot;
  - guardado y datos dañados;
  - teclas 1–5, Z con celdas, E contextual (con poste sigue enchufando);
  - arrastrar y soltar con eventos de ratón reales (mover, intercambiar, soltar fuera) y el orden guardado en disco;
  - coger y soltar con teclado y mandar a la barra;
  - árbol de mejoras: sin recursos, compra con efecto inmediato, requisito bloqueado, volver al inventario;
  - compra de celdas en la estación.
- **Comprobado en el juego** (sin ventana, capturas revisadas): `docs/screenshots/inventory.png` y `docs/screenshots/upgrade_tree.png`.

### Etapa 17: menú principal, pantalla completa y ranuras de partida (hecha)

Petición "Three new development phases", fase 3.

- **`menu.py`** (nuevo): menú principal (NUEVA PARTIDA, CONTINUAR, CARGAR, AJUSTES, SALIR) sobre un fondo animado: estrellas en tres capas con parpadeo, nebulosa, un planeta que gira (textura procedural proyectada en esfera con tramado de Bayer), una luna que pasa por delante y por detrás y una nave que cruza.
  - Se maneja con teclado y ratón. Tiene fundidos de entrada y salida, y los sonidos y la música son los del juego (entorno "space").
  - AJUSTES abre el mismo `SettingsUI` del juego: el menú le ofrece `options`, `bindings`, `audio`, `apply_options` y `save_options`.
- **NUEVA PARTIDA**:
  - pide un nombre y usa la **primera ranura libre**; una ranura dañada no cuenta como libre;
  - con todo lleno, abre la lista y sobrescribir pide confirmación (NO elegido por defecto);
  - el menú nunca borra al empezar: la ranura se escribe cuando la partida nueva arranca.
- **CARGAR**: ENTER carga, N nueva aquí, SUPR o X borra con confirmación. Las ranuras dañadas o de una versión más nueva se ven pero no se cargan.
- **`saveslots.py`** (nuevo): 6 ranuras `saves/slot_N.json` con `version`, `meta` (nombre, creada, guardada, planeta, tiempo jugado, semilla, créditos), `profile` y `game`.
  - Lectura con estados `empty`, `ok`, `corrupt` y `newer`.
  - Cadena de `MIGRATIONS` para versiones antiguas (vacía por ahora; probada con una migración simulada).
  - La partida anterior (`profile.json` + `savegame.json`) se copia una vez a una ranura; esos archivos no se borran.
  - `storage.save_json` crea ahora subcarpetas.
- **`savegame.py`** guarda además, campo a campo y con validación:
  - batería e integridad;
  - el **cable enchufado** (poste, ángulo con vueltas y longitud tendida);
  - los yacimientos agotados con su tiempo de regeneración y los fragmentos recogidos;
  - `Game.station_log` (visitas y ventas por estación, visible en la terminal);
  - el tiempo del mundo.
  - El tiempo jugado y la semilla van en `meta`. `World(seed=2024)` es la única semilla que existe hoy; se guarda para cuando se pueda elegir.
- **`Game(slot=, new_name=, audio=, menu=)`**: con ranura lee y escribe ahí. Sin ranura sigue usando `profile.json` y `savegame.json` (lo usan las pruebas antiguas).
  - Cuenta el tiempo jugado (no en pausa).
  - En pausa, M guarda y vuelve al menú si se lanzó desde él, y Q guarda y sale.
- **`main.py`**: menú → partida → (M) menú… El audio se comparte entre el menú y la partida.
  - `--slot N` y `--frames N` juegan sin menú, en la ranura pedida, la más reciente o la primera libre (nunca pisan otra).
  - La CI comprueba ahora `saves/slot_1.json` (que se pueda cargar) y `settings.json`.
- **`display.py`** (nuevo): crear la ventana (ventana o `FULLSCREEN|SCALED`; si falla, vuelve a ventana y avisa) y nombres de resolución (×1–×4 = 640×360 … 2560×1440).
  - **F11** alterna pantalla completa en el juego y en el menú, y se guarda.
  - La opción de Ajustes se llama ahora "RESOLUCIÓN (ESCALA DE VENTANA)".
  - Los paneles y el menú convierten el ratón dividiendo por la escala; en pantalla completa SDL (`SCALED`) ya entrega coordenadas lógicas.
- **Pruebas**: `tests/test_slots.py` (10):
  - ranuras: listar, la más reciente, la primera libre, borrar, límites;
  - dañadas, más nuevas, meta saneada y migraciones;
  - importación única de la partida anterior;
  - **ida y vuelta completa** de una partida por una ranura (créditos, minerales, celdas, mejoras, barra rápida, naves, batería, integridad, posición, cable enchufado con su longitud, combustible y lugar de la nave, yacimientos, fragmentos, mundos visitados, estaciones, tiempo del mundo y tiempo jugado);
  - menú: la partida nueva no pisa, todo lleno pide confirmar (NO/SÍ), continuar, cargar, la dañada no carga pero se borra, cancelar un borrado, clics a escala 2;
  - ajustes y F11 se guardan;
  - F11 y resoluciones ×1–×3 en el juego;
  - M solo vuelve al menú si se lanzó desde él;
  - el robot sigue en su hueco tras guardar en una ranura.
  - `test_game` comprueba que `--frames` escribe la ranura 1 y que una segunda ejecución continúa la misma partida.
- **Comprobado** sin ventana:
  - un guion con eventos reales sobre `main.main()`: menú → nueva partida → pausa → M → menú → CONTINUAR → pausa → Q, que acaba con una sola ranura;
  - capturas `docs/screenshots/main_menu.png` y `save_slots.png`;
  - el fondo del menú tarda unos 6–8 ms por frame.

### Etapa 19: rediseño visual del robot (hecha)

Petición "Exploration & Visual Expansion", etapa 19. La etapa 18 (taladros) sigue sin empezar, como pide la hoja de ruta.

- **`robot_render.py`**: `draw_robot` rehecho con la misma silueta (cabeza de caja con visor, antena, mochila, franja naranja):
  - mochila con **carrete** del cable (radios que giran al soltar o recoger, aro verde cuando carga) y el cable sale del eje del carrete (`PORT`);
  - pecho achaflanado con medidor de batería de 3 segmentos (late al cargar), rejillas y remaches de cerca, columna con costillas;
  - cabeza con barbilla, oreja con perno, visor hundido, ojo que mira hacia donde va (`look`) y parpadea, sensor ámbar secundario;
  - brazos que se estrechan, muñequera y **pinza de dos dedos** que se abre (`grip`); hombrera naranja;
  - piernas con pistón hidráulico, rodillera y **pie que rueda** sobre el tobillo con suela oscura;
  - brillos aditivos pequeños (ojo, antena, carrete, propulsores); por debajo de zoom 0,7 una silueta simplificada y los detalles finos desde 1,8.
- **`robot.py`**:
  - **giro suave**: `turn` va de −1 a 1 en unos 0,2 s en vez de cambiar de golpe; el cuerpo se "estrecha" al girar (`turn_scale`), la pelvis baja y la cabeza se adelanta. `Player.world_point` usa ese mismo factor, así el cable sigue pegado al carrete durante el giro;
  - **gestos en reposo** deterministas tras 1,5 s quieto: escanear, mover la antena, cambiar el peso de pierna, abrir y cerrar la pinza, mirar arriba; se cortan al moverse;
  - **pose de carga** (agachado, cabeza baja, antena arriba) cuando está enchufado y quieto, con transición suave;
  - al andar: el pie rueda talón-punta, balanceo lateral, antena que rebota, la pinza se cierra al correr.
- **`game.py`**: **polvo al pisar** (`_step_dust`) en cada paso al ir rápido, del color de la corteza del planeta; no en el agua.
- **Pruebas** `tests/test_robot_visual.py` (6): giro suave y continuidad del punto del cable, al menos 3 gestos distintos en 20 s que paran al moverse, pose y brillo de carga, rodadura de pies, carrete que gira, polvo al pisar y dibujo a zoom 0,5/1,4/2,6/6.
- **Comprobado** sin ventana: hoja de estados × zooms (`docs/screenshots/robot.png`: reposo, andar, correr, cargar, saltar a zoom 1, 2 y 5) y recortes en el juego a zoom 1,4 y 2,6; la tira de giro muestra el paso suave.

### Etapa 20: océanos que se deslizaban y aspecto del agua (hecha)

- **Síntoma**: al cabo de un rato los mares, lagos y ríos de los planetas grandes "se movían": aparecía agua sobre tierra seca y algunas cuencas se quedaban vacías, aunque al nadar el robot seguía encontrando el agua donde estaba al principio.
- **Causa raíz** (`large_render.py`): el oleaje se precalculaba en un array `sea_wave = nivel_del_mar[celda] + ola[celda]` y al dibujar se leía con el índice desplazado `(celda + int(t*9)) % n`. Ese desplazamiento debía mover solo la ola, pero movía también el **nivel del mar de cada celda**: el nivel de una celda se leía en otra, unas 9 celdas (4,5 u) más lejos por segundo de juego. La física (`Planet.liquid_at`) siempre usó el nivel correcto, así que lo dibujado y lo simulado se separaban con el tiempo. Además el período de la ola (24 celdas) no dividía `n`, lo que dejaba una costura que también se desplazaba.
  - Medido antes del arreglo (celdas secas dibujadas con agua): TERRA 0 a t=0, 13 a t=1 s, 168 a t=60 s, 190 a t=600 s; lo mismo en VERDANT, IGNIS (lava) y UMBRA.
  - Revisado y descartado: el giro del planeta (`spin_angle` se reduce a [0, 2π)), la conversión local/mundo (la misma en el dibujo y en la física) y la precisión de `world.time` (doble precisión).
- **Arreglo**: el nivel de cada celda es fijo y la ola es un término aparte, `sea_surface(celdas, t)`: dos senos con un **número entero de crestas por vuelta** (sin costura), fases reducidas a [0, 2π) en doble precisión (vale para cualquier `t`), y amplitud que se calma con poca columna de agua. La superficie se calcula una vez por celda y por frame y luego se consulta por píxel.
- **Aspecto del agua**: oscurece de forma gradual con la profundidad, línea clara en la superficie, crestas, **reflejo del Sol** tramado en la cara iluminada, **espuma** donde hay poca agua (orillas, ríos), y **transparencia** en aguas someras (junto al lecho se ve el material del fondo, tramado y más oscuro). La lava conserva su brillo.
- **Pruebas** `tests/test_ocean.py` (4): nunca hay agua dibujada sobre celdas secas ni falta donde hay agua, para tiempos de 0 a 10⁷ s y en todos los planetas con mar; lo dibujado coincide con `liquid_at`; ola sin costura y acotada con `t` enorme; y una costa dibujada a t=0, 1 h y 24 h conserva el agua en el mismo sitio. Con el código anterior fallan 3 de las 4 (comprobado).
- **Comprobado**: capturas de una costa de TERRA a t=0, 10 min y 2 h (zoom 2,6 y 1,0) con el agua en su cuenca; `docs/screenshots/ocean.png`. Dibujo del planeta a 640×360 con la costa en pantalla: unos 17 ms a zoom 2,6 y 10 ms a zoom 1 (antes 20 y 15; la medida varía entre ejecuciones).

### Etapa 21: atmósferas y vegetación (hecha)

- **`atmosphere.py`** (nuevo): un `AtmosphereProfile` por cuerpo con su composición (texto), colores de cénit, horizonte y puesta, densidad, altura, brillo del limbo y niebla. `profile_for(planet)` elige por receta (planetas grandes), tipo (gigante gaseoso) o bioma; las lunas y asteroides sin aire no tienen perfil. Solo es aspecto: el rozamiento sigue usando `atm_density`.
  - `sky_color(perfil, h, sol)`: aproximación de la dispersión. Del horizonte al cénit según la altura; opacidad ≈ (1 − h)²; de día fuerte y de noche casi nada; en el terminador tira al color de la puesta; brillo del limbo iluminado.
  - `camera_sky(world, pos, luz)`: tinte del cielo para quien está en `pos`. Manda el cuerpo cuya superficie está más cerca (una luna sin aire dentro del alcance del cielo de su planeta no hereda ese cielo), y la opacidad crece al bajar (transición espacio↔atmósfera, hasta 4 alturas de capa).
- **`large_render.py`**: la capa de aire usa una tabla (Sol × altura → color y opacidad) construida con `sky_color`, colores empaquetados y cobertura tramada en dos niveles (mezcla al 50 % con una operación de bits y color pleno). Con eso la atmósfera nueva no cuesta más que la anterior. **Niebla** por debajo de una altitud absoluta (percentil 40 del relieve + espesor): llena valles y cuencas y deja asomar cumbres. Las **nubes** tienen densidad continua con bordes tramados, sombreado de arriba abajo y derivan despacio con el viento.
- **`planet_render.py`**: los cuerpos pequeños sin aire ya no tienen halo; los que lo tienen usan el color de su perfil.
- **`renderer.py`**: `_draw_sky` tiñe el fondo con el color del cielo (alfa máx. 0,62 para que la estética espacial siga ahí).
- **`flora.py`** (nuevo): 8 especies de árbol procedurales (roble, abedul, conífera alta, gigante emergente, sauce, tallo luminoso, tronco calcinado, pino escarchado). Cada una con altura (14–96 u), ramificación recursiva, forma de copa (redonda, cónica, parasol, colgante, bulbos, desnuda, escarchada), raíces tabulares, lianas o brasas. Cada árbol lleva una versión simplificada (`lod`).
  - `REGION_TREES` reparte las especies por región (`TREE_DENSITY` = 4 árboles por cada 100 u y peso): bosque y selva densos, pradera rala, sin árboles en TITAN, FERRUM ni SELENITA. Se colocan con su propio generador de azar, así el resto del mundo (yacimientos, hitos, géiseres) no cambia. Nunca en el agua ni en pendientes fuertes; `World` quita los que caen encima de un poste de carga o del punto de aparición.
  - `draw_decorations` usa la versión simplificada si el árbol mide menos de 44 px en pantalla y omite el relleno interior de los árboles pequeños.
  - Recuento en la semilla 2024: TERRA 35, VERDANT 86, UMBRA 40, CRYON 21, IGNIS 5.
- **Pruebas** `tests/test_atmosphere_flora.py` (8): perfiles distintos por tipo de cuerpo (rocosos, gaseoso, lunas sin aire); modelo de dispersión (altura, día/noche, puesta más roja); transición espacio↔atmósfera monótona, sin cielo de noche ni en una luna sin aire; halo dibujado solo donde hay aire; tabla igual al modelo y niebla entre valles y cumbres; especies variadas con versión simplificada; árboles por planeta según el bioma, nunca en el agua ni sobre postes; generación determinista.
- **Comprobado** con capturas: TERRA, VERDANT, IGNIS, CRYON y UMBRA a mediodía y al atardecer a zoom 2,0/1,4/0,5/0,3 (`docs/screenshots/atmospheres.png`), lunas sin aire frente a NIDO y NIMBUS desde fuera, y cada especie de cerca (`docs/screenshots/trees.png`).
- **Rendimiento** (dibujo completo a 640×360 en este contenedor, medida con mucho ruido entre ejecuciones): TERRA igual que antes (≈15 ms a zoom 1,4); en la selva de VERDANT, con unos 40 árboles en pantalla, ≈17–23 ms frente a ≈11–14 ms antes. El coste extra está en dibujar las piezas de los árboles con `pygame.draw`; la atmósfera no añade coste.

## Estado actual

- Etapas 1–17 y 19–21 terminadas. 260 pruebas pasan en Linux (las 242 hasta la etapa 17 también en Windows y macOS: CI run 48995448907). La etapa 18 (taladros) sigue sin empezar; etapas 22–24 en curso.
- `main.py` arranca y funciona (comprobado 12 s sin ventana).

## Hoja de ruta (petición "Development Roadmap Expansion")

| Etapa | Qué es | Estado |
|---|---|---|
| 7 | Audio: `audio.py`, un AudioManager centralizado con efectos sintetizados con NumPy y música generativa por entorno con fundidos. Funciona sin mezclador. Solo audio original o procedural | hecha |
| 8 | Menú de ajustes (gráficos, audio, juego, controles con reasignación `Bindings.rebind`/`dump`), guardado con `storage.py` y aplicado de verdad | hecha |
| 9 | Preparación de la versión: README completo y preciso (instalación, controles, funciones, problemas conocidos, instrucciones para Windows), pruebas finales, capturas en `docs/` | hecha |
| 10 | Pulido visual y sensación de juego: tramado coherente, sombras, materiales, vegetación y detalles, mejores estaciones y naves, contador de FPS e información de rendimiento, transiciones de UI, partículas ambientales, sonido ambiental, cámara. Con ajustes para los efectos caros | hecha |
| 11 | Persistencia de la partida: guardar y restaurar la nave activa (cuerpo, posada o en plataforma, combustible) y dónde está el robot; datos dañados → valores seguros | hecha |
| 12 | Cinturón con colisión: las rocas del cinturón chocan con la nave en crucero y con las rocas lanzadas; el piloto automático las esquiva | hecha |
| 13 | Mapa del sistema completo: la vista de mapa puede alejarse hasta ver todo el sistema centrado en el Sol, con cuerpos, estaciones y la nave | hecha |
| 14 | Verificación y robustez: integración continua con pruebas en Linux, Windows y macOS (GitHub Actions), pendientes caminables, revisión final | hecha |
| 15 | Cable de carga avanzado (fase 1 de "Three new development phases"): 5 longitudes, tendido por el relieve, carrete, carga según la longitud, estado en el HUD | hecha |
| 16 | Barra rápida de 5 huecos (teclas 1–5), inventario 5×3 con arrastrar y soltar, el robot como objeto fijo, interfaz "Árbol de mejoras" (ramas robot y cable) que usa `upgrades.py` | hecha |
| 17 | Menú principal, pantalla completa y resolución, partidas en varias ranuras con formato versionado | hecha |
| 18 | **Futuro**: minería avanzada con taladros mejorables y naves de carga modulares | no empezar |
| 19 | Rediseño visual y de animación del robot (petición "Exploration & Visual Expansion") | hecha |
| 20 | Fallo de los océanos que se mueven con el tiempo (causa raíz + pruebas) y mejor aspecto del agua | hecha |
| 21 | Atmósferas según la composición y árboles altos procedurales según el bioma | hecha |
| 22 | Escala planetaria: planetas más grandes, el Sol mayor que NIMBUS, modelo de escala documentado | pendiente |
| 23 | Cuevas abisales de TITAN con transparencia local del planeta | pendiente |
| 24 | Mejoras de calidad de vida: navegación, balizas, objetivos, avisos, accesibilidad | pendiente |

## Próximos pasos exactos

1. `git checkout claude/interplanetary-expansion && git pull`, y ejecutar `python -m pytest -q`: deben pasar las 260 pruebas.
2. Etapas 15–17 terminadas. Conviene que el usuario revise el PR #4 (sin fusionar). La etapa 18 (taladros y naves de carga) solo cuando lo pida.
3. Para lanzar el juego a mano sin tocar la configuración real: `PLANETARY_SANDBOX_HOME=<carpeta temporal> python main.py` (menú) o `... python main.py --slot 1` (sin menú).

## Problemas conocidos y tareas pendientes

- **Windows y macOS**: pruebas y arranque en verde en la CI (sin ventana). Nadie ha jugado con ventana real en esos sistemas.
- **Pantalla completa sin probar en un monitor real**: con el controlador `dummy` F11 no falla y la preferencia se guarda; el ajuste al monitor con bandas depende de SDL (`SCALED`) y nadie lo ha visto.
- **Menú principal**: probado con eventos reales sin ventana; nadie lo ha usado con ratón y teclado reales. Cada vuelta al menú vuelve a generar el mundo al entrar en una partida (unos segundos).
- **Audio sin escuchar**: solo probado con el controlador `dummy`; la mezcla puede necesitar ajustes.
- **Rendimiento en superficie**: 10–15 ms por frame (ver Etapa 10). Los 22 ms anteriores se midieron en la aparición antigua y no son comparables.
- **Cable**: se guarda si estaba enchufado; un cable desenchufado que se estaba recogiendo aparece recogido al cargar. Bajo el agua el cable va por el fondo, porque sigue el perfil del terreno.
- **Partida guardada**: no se guardan las rocas lanzadas, la posición de las lunas en su órbita, las rocas rotas del cinturón (se recomponen en 90 s) ni las reservas de HELIO-3 dentro de NIMBUS. La demanda de las estaciones es fija, así que no hay nada que guardar de ella. Las naves del hangar no tienen posición: esperan en la estación donde se cambia de nave.
- **`Station.floating` y `Station.altitude`** no se usan: las estaciones flotantes son `gasgiant.SkyStation`.
- **`LEGACY_LAUNCHERS`** está calibrado para la disposición antigua y no se usa; sirve solo de referencia.
- **Cinturón**: solo chocan las 160 rocas grandes; la grava y el polvo son decorativos. Las rocas lanzadas no chocan entre sí.
- **Gigante gaseoso**:
  - el robot a pie no puede recoger minerales sólidos dentro del gas (no hay);
  - las tormentas solo existen en su capa;
  - la temperatura forma parte del daño de presión (no hay un indicador de calor separado).
- **Rendimiento medido** (Linux sin ventana, 640×360):
  - vuelo Terra→Selenita: mediana de 7,7 ms por frame;
  - planetas exteriores de cerca: 10–17 ms;
  - descenso en NIMBUS: 11–12 ms.
