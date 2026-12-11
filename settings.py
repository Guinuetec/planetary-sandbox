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
ZOOM_MIN = 0.06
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
LIGHT_DIR = (-0.66, -0.56, 0.42)   # luz direccional del "sol" (x, y, z hacia el espectador)
AMBIENT_LIGHT = 0.05
SHADE_LEVELS = 6
ATMOSPHERE_WIDTH = 9.0
SPACE_COLOR = (7, 6, 15)

# --- Mundo ampliado -----------------------------------------------------------
WALK_SPEED_SPRINT = 210.0   # SHIFT: correr para explorar planetas grandes
RESPAWN_DISTANCE_FAR = 6000.0
SYSTEM_RADIUS = 9000.0      # más allá, una roca se considera escapada del sistema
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
ROCK_REST_LIFETIME = 90.0   # segundos que una roca posada permanece en la superficie
PREDICT_DT = 1.0 / 30.0
PREDICT_STEPS = 300         # 10 s de predicción de trayectoria
PREDICT_REFRESH = 0.08      # s entre recálculos de la predicción
