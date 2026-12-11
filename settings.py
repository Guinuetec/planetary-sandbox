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
RESPAWN_AIR_TIME = 14.0

# --- Gravedad ---------------------------------------------------------------
GRAVITY_CORE_BAND = 55.0    # altura sobre la cima más alta con gravedad completa
AMBIENT_PULL = 120.0         # atracción débil fuera de todo campo (evita perderse)
GRAVITY_TRANSITION = 0.15   # el 2º planeta debe aportar al menos este % para hablar de transición

# --- Cámara ---------------------------------------------------------------
ZOOM_DEFAULT = 1.4
ZOOM_MIN = 0.45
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
