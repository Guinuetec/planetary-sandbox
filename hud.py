"""Interfaz minimalista: datos del planeta, gravedad, velocidad, FPS y controles."""
from __future__ import annotations


import pygame
from pygame.math import Vector2

from pixelfont import PixelFont

TEXT = (226, 222, 236)
DIM = (128, 122, 156)
FAINT = (70, 64, 96)
SHADOW = (8, 6, 16)
ACCENT = (255, 196, 80)

STATE_LABEL = {
    "ground": ("EN SUPERFICIE", (130, 220, 160)),
    "stable": ("CAMPO ESTABLE", (120, 200, 255)),
    "transition": ("TRANSICIÓN", (255, 196, 80)),
    "drift": ("INGRAVIDEZ", (255, 110, 120)),
    "water": ("BAJO EL AGUA", (120, 190, 255)),
}

CONTROLS = ("A/D CAMINAR · SHIFT CORRER · ESPACIO SALTAR/NADAR · CLIC IZQ. MANTENER: LANZAR ROCA · F+W/S",
            "O ÓRBITAS · M MAPA · RUEDA ZOOM · CLIC DCHO.: MIRAR · C CÁMARA · G CAMPOS · H AYUDA · ESC PAUSA")


class HUD:
    def __init__(self):
        self.font = PixelFont()
        self.banner = ""
        self.banner_sub = ""
        self.banner_t = 0.0
        self.toasts: list[list] = []
        self.show_help = True
        self.help_timer = 0.0
        self._dither = None

    def announce(self, title: str, subtitle: str = "") -> None:
        self.banner = title
        self.banner_sub = subtitle
        self.banner_t = 3.2

    def toast(self, text: str, color=ACCENT) -> None:
        self.toasts.append([text, color, 2.4])
        self.toasts = self.toasts[-3:]

    def update(self, dt: float) -> None:
        self.banner_t = max(0.0, self.banner_t - dt)
        for t in self.toasts:
            t[2] -= dt
        self.toasts = [t for t in self.toasts if t[2] > 0]

    # ------------------------------------------------------------------
    def draw(self, c: pygame.Surface, info: dict) -> None:
        W, H = c.get_size()
        f = self.font

        # Bloque superior izquierdo: planeta.
        x, y = 10, 9
        f.draw(c, info["planet"], (x, y), TEXT, 2, SHADOW)
        sub = info["subtitle"]
        if info.get("region"):
            sub = info["region"] + " · " + sub
        f.draw(c, sub, (x, y + 21), DIM, 1, SHADOW)
        pygame.draw.line(c, FAINT, (x, y + 33), (x + 172, y + 33))

        label, col = STATE_LABEL[info["state"]]
        y2 = y + 39
        pygame.draw.rect(c, col, (x, y2 + 3, 3, 3))
        f.draw(c, "GRAVEDAD", (x + 7, y2), DIM, 1, SHADOW)
        f.draw(c, label, (x + 66, y2), col, 1, SHADOW)
        f.draw(c, f"{info['gravity']:.0f} U/S²".replace("²", "2"), (x + 66, y2 + 10), DIM, 1, SHADOW)
        f.draw(c, "VELOCIDAD", (x + 7, y2 + 22), DIM, 1, SHADOW)
        f.draw(c, f"{info['speed']:.0f} U/S", (x + 66, y2 + 22), TEXT, 1, SHADOW)

        # Brújula de gravedad (dirección en pantalla).
        cx, cy = x + 161, y2 + 15
        pygame.draw.circle(c, FAINT, (cx, cy), 11, 1)
        g = info["gravity_screen"]
        if g.length_squared() > 1e-6:
            d = g.normalize()
            k = min(1.0, info["gravity"] / 700.0)
            tip = Vector2(cx, cy) + d * (4 + 6 * k)
            pygame.draw.line(c, col, (cx, cy), tip, 1)
            side = Vector2(-d.y, d.x)
            pygame.draw.polygon(c, col, [tip + d * 2, tip + side * 2, tip - side * 2])
        c.set_at((cx, cy), TEXT)

        # Superior derecha: FPS y fragmentos.
        f.draw(c, f"FPS {info['fps']:.0f}", (W - 10, 9), DIM, 1, SHADOW, "right")
        shard_txt = f"{info['shards']}/{info['shards_total']}"
        r = f.draw(c, shard_txt, (W - 10, 21), ACCENT, 1, SHADOW, "right")
        sx = r.left - 8
        pts = [(sx, 22), (sx + 3, 25), (sx, 28), (sx - 3, 25)]
        pygame.draw.polygon(c, ACCENT, pts)
        f.draw(c, "CÁMARA " + ("ROTATIVA" if info["cam_rotate"] else "FIJA"), (W - 10, 33), FAINT, 1, SHADOW, "right")
        f.draw(c, f"ZOOM {info['zoom']:.2f}", (W - 10, 43), FAINT, 1, SHADOW, "right")
        ry = 57
        f.draw(c, f"HITOS {info.get('discovered', 0)}/{info.get('landmarks_total', 0)} · MUNDOS {info.get('visited', 0)}",
               (W - 10, ry), DIM, 1, SHADOW, "right")
        for name, cnt in sorted(info.get("inventory", {}).items()):
            ry += 10
            f.draw(c, f"{name} {cnt}", (W - 10, ry), TEXT, 1, SHADOW, "right")
        ry += 12
        f.draw(c, f"ROCAS {info.get('rocks', 0)}/{info.get('rocks_max', 0)}", (W - 10, ry), DIM, 1, SHADOW, "right")
        if info.get("rock_status"):
            ry += 10
            f.draw(c, info["rock_status"], (W - 10, ry), (140, 220, 255), 1, SHADOW, "right")
        if info.get("orbits"):
            ry += 10
            f.draw(c, "VISTA ORBITAL", (W - 10, ry), (140, 220, 255), 1, SHADOW, "right")

        # Medidor de carga del lanzamiento.
        ch = info.get("charge")
        if ch is not None:
            bw = 90
            bx, by = W // 2 - bw // 2, H - 64
            pygame.draw.rect(c, FAINT, (bx - 1, by - 1, bw + 2, 6), 1)
            col_c = (int(140 + 115 * ch), int(220 - 60 * ch), int(255 - 175 * ch))
            pygame.draw.rect(c, col_c, (bx, by, int(bw * ch), 4))
            f.draw(c, f"FUERZA {info.get('throw_speed', 0):.0f} U/S", (W // 2, by - 11), TEXT, 1, SHADOW, "center")

        # Banner de llegada a un planeta.
        if self.banner_t > 0:
            a = min(1.0, self.banner_t / 0.6, (3.2 - self.banner_t) / 0.3 + 0.0001)
            col_t = tuple(int(v * a) for v in TEXT)
            f.draw(c, self.banner, (W // 2, 54), col_t, 3, SHADOW, "center")
            if self.banner_sub:
                col_s = tuple(int(v * a) for v in ACCENT)
                f.draw(c, self.banner_sub, (W // 2, 86), col_s, 1, SHADOW, "center")

        # Avisos.
        ty = H - 40 if not self.show_help else H - 46
        for text, color, life in reversed(self.toasts):
            k = min(1.0, life / 0.5)
            f.draw(c, text, (W // 2, ty), tuple(int(v * k) for v in color), 1, SHADOW, "center")
            ty -= 11

        # Controles.
        if self.show_help:
            f.draw(c, CONTROLS[0], (W // 2, H - 24), DIM, 1, SHADOW, "center")
            f.draw(c, CONTROLS[1], (W // 2, H - 13), DIM, 1, SHADOW, "center")
        else:
            f.draw(c, "H AYUDA", (W - 10, H - 14), FAINT, 1, SHADOW, "right")

    # ------------------------------------------------------------------
    def draw_pause(self, c: pygame.Surface) -> None:
        W, H = c.get_size()
        if self._dither is None or self._dither.get_size() != (W, H):
            self._dither = pygame.Surface((W, H), pygame.SRCALPHA)
            for yy in range(H):
                for xx in range((yy & 1), W, 2):
                    self._dither.set_at((xx, yy), (4, 3, 10, 230))
        c.blit(self._dither, (0, 0))
        f = self.font
        f.draw(c, "PAUSA", (W // 2, H // 2 - 50), TEXT, 4, SHADOW, "center")
        lines = [("ESC", "CONTINUAR"), ("R", "VOLVER AL ÚLTIMO LUGAR SEGURO"),
                 ("C", "CAMBIAR CÁMARA"), ("O", "VISTA ORBITAL"), ("M", "MAPA DEL SISTEMA"), ("Q", "SALIR")]
        y = H // 2 + 2
        for key, text in lines:
            f.draw(c, key, (W // 2 - 8, y), ACCENT, 1, SHADOW, "right")
            f.draw(c, text, (W // 2 + 8, y), TEXT, 1, SHADOW)
            y += 13
        f.draw(c, "PLANETARY SANDBOX", (W // 2, H - 24), FAINT, 1, SHADOW, "center")
