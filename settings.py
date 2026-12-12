"""Configuración global de Planetary Sandbox.

Todas las magnitudes físicas están en "unidades de mundo" (u) y segundos.
El mundo usa el mismo convenio que la pantalla: X hacia la derecha, Y hacia abajo.
"""

TITLE = "Planetary Sandbox"

# --- Pantalla -------------------------------------------------------------
# El juego se dibuja en un lienzo de baja resolución y se escala con un
# factor entero: aspecto de pixel art nítido y dithering legible.
CANVAS_W = 640
CANVAS_H = 360
SCALE = 2
FPS_CAP = 144
PHYSICS_HZ = 120            # paso fijo de la simulación
MAX_FRAME_DT = 0.1          # evita la "espiral de la muerte" tras un parón

# --- Jugador --------------------------------------------------------------
PLAYER_HEIGHT = 13.0
WALK_SPEED = 120.0          # velocidad máxima caminando (u/s)
WALK_ACCEL = 650.0
WALK_DECEL = 900.0          # frenado sin input
TURN_DECEL = 1500.0         # frenado al invertir el sentido
LANDING_SPEED_KEEP = 1.35   # inercia máxima conservada al aterrizar (x WALK_SPEED)
AIR_ACCEL = 380.0
AIR_MAX_TANGENT = 150.0
JUMP_SPEED = 300.0
JUMP_CUT_GRAVITY = 2.4      # gravedad extra al soltar ESPACIO durante la subida
FALL_GRAVITY = 1.1
JUMP_BUFFER = 0.13          # margen para pulsar salto justo antes de aterrizar
LAND_LOCK = 0.08            # tras saltar, no se puede re-aterrizar durante este tiempo
MAX_SPEED = 900.0
UP_SMOOTH_GROUND = 18.0     # suavizado de orientación en suelo
UP_SMOOTH_AIR = 4.0         # suavizado de orientación en el aire
UP_SMOOTH_NEAR = 9.0        # cerca de una superficie, se alinea más rápido
RESPAWN_DISTANCE = 1500.0   # distancia a la superficie más cercana que fuerza reaparecer
RESPAWN_AIR_TIME = 25.0    # los viajes entre planetas grandes son largos

# --- Gravedad ---------------------------------------------------------------
GRAVITY_CORE_BAND = 55.0    # altura sobre la cima más alta con gravedad completa
AMBIENT_PULL = 120.0         # atracción débil fuera de todo campo (evita perderse)
GRAVITY_TRANSITION = 0.15   # el 2º planeta debe aportar al menos este % para hablar de transición

# --- Cámara ---------------------------------------------------------------
ZOOM_DEFAULT = 1.4
ZOOM_MIN = 0.006            # permite ver el sistema entero (vista de mapa)
ZOOM_MAX = 2.6
ZOOM_AIR_FACTOR = 0.8       # se aleja un poco en el aire para ver destinos
CAM_POS_SMOOTH = 6.5
CAM_ROT_SMOOTH = 4.5
CAM_ROT_SMOOTH_AIR = 2.6
CAM_ZOOM_SMOOTH = 2.8
CAM_LIFT = 26.0             # el centro de cámara queda un poco por encima del jugador
CAM_LOOKAHEAD = 0.16
CAM_LOOKAHEAD_MAX = 55.0
CAM_MARGIN = 48             # px del lienzo: el jugador nunca sale de este margen
CAM_PAN_RETURN = 2.5

# --- Render ---------------------------------------------------------------
LIGHT_DIR = (-0.66, -0.56, 0.42)   # luz por defecto si no hay estrellas (x, y, z hacia el espectador)
LIGHT_ELEVATION = 0.42      # componente z de la luz de las estrellas (hacia el espectador)
AMBIENT_LIGHT = 0.05
SHADE_LEVELS = 6
ATMOSPHERE_WIDTH = 9.0
SPACE_COLOR = (7, 6, 15)

# --- Mundo ampliado -----------------------------------------------------------
WALK_SPEED_SPRINT = 210.0   # SHIFT: correr para explorar planetas grandes
RESPAWN_DISTANCE_FAR = 6000.0
SYSTEM_RADIUS = 40000.0     # más allá, una roca se considera escapada del sistema
LARGE_BODY_RADIUS = 200.0   # a partir de este radio se usa el render de planeta grande
LARGE_TEXEL = 2.0           # unidades de mundo por texel de la textura de cara (planetas grandes)
DISCOVERY_RADIUS = 70.0     # distancia (u) para descubrir un hito
RESOURCE_PICK_RADIUS = 9.0

# Agua / lava / hielo (planetas grandes)
WATER_GRAVITY = 0.35        # fracción de gravedad al nadar
WATER_DRAG = 2.2            # 1/s
SWIM_IMPULSE = 190.0
SWIM_COOLDOWN = 0.28
WATER_WALK_FACTOR = 0.6
LAVA_BOUNCE = 430.0
ICE_DECEL_FACTOR = 0.12     # fricción sobre hielo (fracción del frenado normal)
ICE_ACCEL_FACTOR = 0.45

# --- Física orbital -----------------------------------------------------------
ORBITAL_G = 1.0             # constante gravitatoria (las masas están en unidades de juego)
ORBIT_DT = 1.0 / 240.0      # paso del integrador orbital (leapfrog); configurable
ORBIT_SOFTENING = 4.0       # suavizado (u) para evitar singularidades
BODY_RESTITUTION = 0.25     # coeficiente de restitución en choques entre cuerpos

# --- Rocas --------------------------------------------------------------------
MAX_ROCKS = 48              # rocas activas simultáneas (configurable)
THROW_MIN_SPEED = 60.0
THROW_MAX_SPEED = 480.0
THROW_CHARGE_TIME = 1.1     # segundos para la carga completa
ROCK_SHATTER_SPEED = 150.0  # por encima de esta velocidad de impacto, la roca se rompe
BELT_BREAK_SPEED = 500.0    # una roca lanzada más rápida rompe también la roca del cinturón
BELT_HIT_DAMAGE = 0.12      # daño al robot a bordo por cada u/s de impacto de la nave contra el cinturón
BELT_ROBOT_DAMAGE = 0.08    # daño al robot por u/s al chocar en el espacio con una roca del cinturón
ROCK_REST_LIFETIME = 90.0   # segundos que una roca posada permanece en la superficie
PREDICT_DT = 1.0 / 30.0
PREDICT_STEPS = 300         # 10 s de predicción de trayectoria
PREDICT_REFRESH = 0.08      # s entre recálculos de la predicción

# --- Estrellas -----------------------------------------------------------------
STAR_HEAT_FACTOR = 3.4      # radio de calor = radio · factor · sqrt(luminosidad)
STAR_REFERENCE_DISTANCE = 4000.0
STAR_HEAT_DPS = 70.0        # daño por segundo justo sobre la fotosfera (crece al acercarse)
STAR_CORONA = 0.85          # grosor de la corona visible (fracción del radio)

# --- Salud -----------------------------------------------------------------------
PLAYER_MAX_HEALTH = 100.0
HEALTH_REGEN = 6.0          # puntos/s cuando no se recibe daño
HEALTH_REGEN_DELAY = 3.0    # s sin daño antes de regenerar
LAVA_DAMAGE = 18.0          # por contacto con lava (además del rebote)
RESPAWN_INVULNERABLE = 2.0  # s de invulnerabilidad tras reaparecer
DEATH_DELAY = 1.6           # s de pantalla de "sistemas críticos" antes de reaparecer

# --- Robot: batería, propulsores y cable --------------------------------------
BATTERY_CAPACITY = 100.0
SPRINT_DRAIN = 2.0          # energía/s al correr
JET_THRUST = 980.0          # u/s² de los propulsores (supera la gravedad de superficie)
JET_DRAIN = 22.0            # energía/s con los propulsores encendidos
JET_MAX_SPEED = 260.0       # velocidad relativa máxima que pueden imprimir los propulsores
SOLAR_RECHARGE = 0.6        # energía/s con luz solar de referencia (nunca te deja tirado)
CABLE_RECHARGE = 25.0       # (antes de la Etapa 15) energía/s enchufado; ahora ver CABLE_CHARGE_BASE
CABLE_CHARGE_BASE = 11.0    # energía/s junto al poste con el cable básico (≈10 s de 0 a 100 %)
CABLE_CONNECT_TIME = 1.0    # s de conexión antes de que empiece a llegar energía
CABLE_HEAL = 8.0            # salud/s enchufado (a la velocidad de carga base; escala con ella)
CHARGE_REACH = 16.0         # distancia máxima para enchufar el cable (u)

# --- Economía -------------------------------------------------------------------
BACKPACK_CAPACITY = 30      # unidades de mineral que lleva el robot (más la bodega de la nave)
START_CREDITS = 0
STARTER_SHIP = "GORRION"
RESOURCE_RESPAWN = 300.0    # s hasta que un yacimiento agotado vuelve a dar mineral
STATION_REACH = 16.0        # distancia al terminal para abrir el comercio

# --- Naves ---------------------------------------------------------------------
SHIP_ACCEL = 700.0          # u/s² del piloto automático
SHIP_PAD_REFUEL = 30.0      # combustible/s en la plataforma de una estación
SHIP_SOLAR_REFUEL = 0.5     # combustible/s posada en cualquier sitio con luz (nunca te deja tirado)
SHIP_BOARD_REACH = 26.0     # distancia para subir a la nave (u)
SHIP_CRUISE_ZOOM = 0.32     # zoom de cámara durante el crucero

# --- Cinturón de asteroides (decorativo; los asteroides aterrizables son cuerpos) ---
BELT_ROCKS = 3200           # rocas visibles del cinturón (rendimiento: bájalo en equipos lentos)
BELT_DUST = 7000            # motas de polvo del cinturón

# --- Gigante gaseoso (gasgiant.py) ---
GAS_PRESSURE_SCALE = 110.0      # u de profundidad por cada ×e de presión
GAS_TOP_TEMPERATURE = 130.0     # K en la cima de nubes
GAS_TEMPERATURE_GRADIENT = 4.2  # K por unidad de profundidad
GAS_PRESSURE_DPS = 6.0          # daño base por exceso de profundidad
GAS_CRUSH_DEPTH = 560.0         # hidrógeno metálico: letal
GAS_GRAVITY = 0.08              # fracción de la gravedad dentro del gas (flotabilidad)
GAS_DRAG = 2.2                  # 1/s de arrastre dentro del gas (velocidad límite de hundimiento ~25 u/s)
SUIT_DEPTH_RATING = 90.0        # profundidad nominal del traje del robot
GAS_POCKETS = 26                # bolsas de HELIO-3
GAS_POCKET_RESPAWN = 120.0      # s hasta que una bolsa se regenera
GAS_POCKET_REACH = 26.0
GAS_STORMS = 4                  # células de tormenta simultáneas
LIGHTNING_DAMAGE = 12.0
LIGHTNING_REACH = 60.0
SHIP_DIVE_SPEED = 140.0         # u/s laterales en descenso
SHIP_DIVE_VSPEED = 95.0         # u/s verticales en descenso
SKY_DOCK_REACH = 60.0           # distancia de atraque a la estación flotante
GAS_FX_QUALITY = 2              # 0 sin velo atmosférico, 1 simple, 2 completo

# ---------------------------------------------------------------------------
# Audio (Etapa 7): efectos sintetizados y música generativa (audio.py)
# ---------------------------------------------------------------------------
import os as _os
AUDIO_ENABLED = _os.environ.get("PLANETARY_SANDBOX_MUTE", "") not in ("1", "true", "yes")
THUNDER_RANGE = 900.0            # distancia (mundo) a la que se oyen los truenos
OUTER_MUSIC_RADIUS = 12800.0     # más allá del cinturón suena la música del sistema exterior
