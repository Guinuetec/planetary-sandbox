# Estado del desarrollo — Interplanetary Expansion & Gameplay Update

Documento de traspaso para continuar el trabajo en una nueva sesión.
Última actualización: tras el commit de la Etapa 5 (`992d26d`).

- Rama de trabajo: `claude/interplanetary-expansion` (creada desde `main` @ `5763305`, subida a GitHub).
- **No se ha abierto PR todavía** y **no hay que fusionar en `main`**: al final (Etapa 9) se abre un PR hacia `main` para revisión.
- Pila: Python 3.13, pygame-ce 2.5.8, NumPy. Pruebas: `python -m pytest -q` (127 pruebas, todas pasan, ~2,5 min).
- Pruebas sin ventana: `SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy`. `tests/conftest.py` redirige el perfil guardado a un directorio temporal (`PLANETARY_SANDBOX_HOME`).
- **No se ha podido probar en Windows** (no había ningún equipo Windows conectado). Hay que decirlo claramente en el PR.

## Etapas completadas

| Etapa | Commit | Contenido |
|---|---|---|
| 1 | `87afd54` | Sol físico (`star_render.py`), iluminación por estrella (`lighting.py`), nueva disposición del sistema, salud y peligros (`health.py`), muerte y reaparición |
| 2 | `c0a7477` | Robot con animación procedural (`robot.py`, `robot_render.py`), cable de carga físico (sustituye a la bufanda), batería, propulsores, acciones reasignables (`controls.py`) |
| 3 | `2d385f4` | Minerales e inventario (`economy.py`), créditos, perfil persistente (`storage.py`), estaciones comerciales (`stations.py`), mercado de naves y UI (`ui.py`), diseños de naves (`ship_designs.py`, `ship_render.py`) |
| 4 | `3b5793f` | Naves como transporte (`ships.py`): despegue, crucero con piloto automático que esquiva el calor del Sol, aterrizaje en plataforma o terreno seco, combustible y repostaje, panel de navegación, subir/bajar (E), llamar a la nave (B). `LAUNCHERS = []` (el mecanismo `Launcher` se conserva y se prueba) |
| 5 | `992d26d` | Cinturón de asteroides (`belt.py`), 3 asteroides aterrizables, **exactamente 3 planetas exteriores** (SELENITA, FERRUM, UMBRA) con lunas, puesto PUESTO SELENE, ríos y lagos (`worldgen._carve_hydrology`), rampas de material por receta (metano) |

Archivos de pruebas nuevos: `test_sun_health.py`, `test_robot.py`, `test_economy.py`, `test_ships.py`, `test_outer.py`.

## Estado actual

- Las Etapas 1–5 están terminadas, probadas y subidas.
- Árbol de trabajo limpio; no hay código de la Etapa 6 empezado (no existe `gasgiant.py`).
- NIMBUS (gigante gaseoso, `kind="gas"`) se comporta como antes: `World.can_land(NIMBUS)` es `False` (no aparece en el panel de navegación) y, si el jugador cae dentro, `player._collide` emite `("gas", p)` y `game._handle_player_events` lo hace reaparecer con el aviso "NO TIENE SUPERFICIE".

## Etapa 6 — Gigante gaseoso (lo que pide la especificación)

Sección 4 del encargo: NIMBUS debe poder **entrarse**, con **capas** y **tormentas**, **peligro progresivo**, **sin superficie** y con una **interacción de descenso clara**.

### Diseño previsto (aún sin implementar)

1. **`gasgiant.py`** (nuevo):
   - Capas por profundidad bajo la cima de nubes (`depth = R - distancia_al_centro`), cada una con nombre, color, viento lateral (con el signo alterno por capa) y turbulencia:
     - ALTA ATMÓSFERA: −200..0
     - NUBES DE AMONÍACO: 0..120
     - CINTURÓN DE TORMENTAS: 120..260, con tormentas
     - NIEBLA DE AGUA: 260..420
     - ABISMO DE HIDRÓGENO: 420..560
     - HIDRÓGENO METÁLICO: >560, letal
   - `GasInterior(planet, seed)` con:
     - `depth_of(pos)`, `layer_at(depth)`, `wind_at(angle, depth, t)`;
     - tormentas que se desplazan con el viento y lanzan rayos (eventos "strike");
     - bolsas de gas HELIO-3 que se recogen al atravesarlas y reaparecen (más ricas cuanto más hondas);
     - `damage_rate(depth, rating)`, que vale 0 hasta la profundidad nominal y crece después.
   - Estación flotante **CÉFIRO** a unos 40 u de profundidad: atracar con E abre `StationUI` y reposta. Guárdala aparte de `world.stations`, que solo tiene estaciones de superficie: por ejemplo en `world.sky_stations`. `StationUI` solo necesita `name`, `demand` y `planet`.
2. **`economy.py`**: nuevo mineral `HELIO-3` (valor ~46, rareza 2, forma `orb`, origen "GAS PROFUNDO").
3. **`ship_designs.py`**: campo `depth_rating` en `ShipDesign`. Valores propuestos: GORRION 200, ALCOTAN 160, MULA 260, SALAMANDRA 320, NAUTILO 600 (`atmo_probe`).
4. **`ships.py`**:
   - Nuevo estado `"dive"`. En `_update_cruise`, si `dst.kind == "gas"`, al llegar al punto de aproximación se entra en `dive` (profundidad inicial −170) en lugar de aterrizar.
   - `_update_dive`: lo controla `ship.dive_input = (lateral, vertical)`; ángulo y profundidad en coordenadas del planeta, más el viento de la capa.
   - `start_trip` también debe aceptar el estado `dive`: el despegue parte de `alt = -depth` (sustituir `ride_height` por una altura inicial guardada en `_update_takeoff`).
   - Guardar `ship.home = (planeta, ángulo)` en cada aterrizaje.
5. **`world.py`**: `can_land(NIMBUS)` debe devolver `True`, con la etiqueta "DESCENSO" en `NavigationUI` en lugar de la marca de estación. Crear el `GasInterior` de los cuerpos `gas`.
6. **`game.py`**:
   - Con el jugador a bordo y en `dive`:
     - A/D y W/S (`aim_up`/`aim_down`) mueven la nave;
     - la presión por encima de `depth_rating` daña la salud del jugador (causa `"pressure"`, ya existe en `DEATH_TEXT`) y un rayo cercano también la daña;
     - recoger bolsas de HELIO-3;
     - E atraca en CÉFIRO si está cerca; si no, abre `NavigationUI` para salir.
   - Hoy `step()` sale antes de `_update_health` cuando `boarded`: hay que aplicar salud y muerte también en `dive`.
   - Al morir a bordo: `boarded = False` y la nave vuelve posada a `ship.home`, para no perderla.
   - Texto de ayuda (prompt) del descenso, cámara siguiendo a la nave con la "arriba" radial.
7. **A pie** (`player.py`, `health.py`):
   - Quitar el empujón y la reaparición inmediata en el gas. Dentro del gas: gravedad reducida (~0,2), arrastre (~1,4/s), propulsores operativos y `self.in_gas = cuerpo`.
   - Peligro `hazard_gas_pressure` en `health.HAZARDS`: profundidad nominal del traje ~70 y aplastamiento letal a 560.
   - Excluir el gas de la reaparición por `RESPAWN_AIR_TIME` en `game.step`.
8. **Render y HUD**:
   - Velo atmosférico a pantalla completa según la capa cuando la cámara está dentro del gas: bandas de nubes que se desplazan y destellos de rayo.
   - Dibujar bolsas, tormentas (nubes oscuras y rayos) y CÉFIRO.
   - Indicador de profundidad en el HUD: capas, marca de profundidad nominal, presión y nombre de la capa.
9. **Ajustes nuevos en `settings.py`**: `GAS_GRAVITY`, `GAS_DRAG`, `SUIT_DEPTH_RATING`, `GAS_PRESSURE_DPS`, `GAS_CRUSH_DEPTH`, `LIGHTNING_DAMAGE`, `SHIP_DIVE_SPEED`, `SHIP_DIVE_VSPEED`, `GAS_POCKETS`, `GAS_STORMS`.
10. **Pruebas `tests/test_gasgiant.py`**:
    - las capas y la presión crecen con la profundidad;
    - viaje a NIMBUS que termina en `dive`;
    - control de descenso y ascenso;
    - daño 0 por encima de la profundidad nominal y creciente por debajo;
    - aplastamiento letal y reaparición con la nave devuelta a `home`;
    - recogida de HELIO-3;
    - atraque en CÉFIRO (abre `StationUI` y reposta);
    - salir del descenso hacia otro planeta;
    - a pie: hundirse, recibir daño y escapar con los propulsores;
    - rayos de tormenta.

## Próximos pasos exactos

1. `git checkout claude/interplanetary-expansion && git pull`, y ejecutar `python -m pytest -q`: deben pasar las 127 pruebas.
2. Implementar la Etapa 6 según el diseño de arriba; probarla y hacer capturas sin ventana.
3. Hacer commit "Stage 6: gas giant descent" y `git push -u origin claude/interplanetary-expansion`.
4. Etapa 7: `audio.py` con un AudioManager centralizado:
   - efectos sintetizados con NumPy;
   - música generativa por entorno con fundidos;
   - debe funcionar sin mezclador de audio (modo `dummy`);
   - solo audio original o procedural.
5. Etapa 8: menú de ajustes (gráficos, audio, juego, controles con reasignación mediante `Bindings.rebind`/`dump`) que se guarde con `storage.py` y se aplique de verdad.
6. Etapa 9:
   - pruebas completas y rendimiento;
   - capturas en `docs/`;
   - **reescribir el README**: aún describe las lanzaderas y el sistema antiguo, y le faltan los controles nuevos (E subir a la nave/interactuar, B llamar a la nave, I inventario, M navegación a bordo) y las instrucciones para Windows;
   - PR hacia `main` sin fusionar, indicando que no se probó en Windows.

## Problemas conocidos y tareas pendientes

- **Windows sin probar**: todas las pruebas se han hecho en Linux sin ventana.
- **README desactualizado**: menciona lanzaderas y cinco mundos. Se actualizará en la Etapa 9; este documento refleja el estado real.
- **Posición de la nave no persistente**: al iniciar, la nave activa siempre aparece en la plataforma de PUERTO ALBA (Terra). El perfil sí guarda créditos, inventario y naves.
- **Cambio de nave estando a bordo**: el perfil cambia, pero la nave física no se sustituye hasta otra compra o activación en tierra (`Game.on_active_ship_changed` ignora el cambio con `boarded=True`). Corregirlo en la Etapa 6, porque CÉFIRO permitirá comerciar a bordo: cambiar `design` y limitar `fuel` en el sitio.
- **`Station.floating` y `Station.altitude`** existen pero aún no se usan.
- **`LEGACY_LAUNCHERS`** (system_config) está calibrado para la disposición antigua y no se usa; sirve solo de referencia.
- **Pendientes en algunos terrenos**: superan el límite caminable de 0,95, también en código anterior (Titán ~1,37). La física lo tolera.
- **Rocas del cinturón**: son decorativas, sin colisión (atravesarlo es seguro). Los asteroides aterrizables son cuerpos fijos, como los planetas principales.
- **Rendimiento medido** (Linux sin ventana, lienzo 640×360, escala 1):
  - vuelo Terra→Selenita: mediana de 7,7 ms por frame, p95 de 16,3 ms;
  - planetas exteriores de cerca: 10–17 ms;
  - vista del sistema completo con el cinturón: unos 11 ms.
  - Si va lento, ajustar `settings.BELT_ROCKS` y `BELT_DUST`.
