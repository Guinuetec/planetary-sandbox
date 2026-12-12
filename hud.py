"""Interfaz minimalista: datos del planeta, gravedad, velocidad, FPS y controles."""
from __future__ import annotations

import math

import numpy as np

import pygame
from pygame.math import Vector2

from background import BAYER4
from economy import MINERALS
from pixelfont import PixelFont
from ui import mineral_icon

TEXT = (226, 222, 236)
DIM = (128, 122, 156)
FAINT = (70, 64, 96)
SHADOW = (8, 6, 16)
ACCENT = (255, 196, 80)
HEALTH_OK = (110, 220, 150)
ENERGY = (110, 200, 255)
CABLE_COL = (255, 200, 90)
HEALTH_MID = (255, 196, 80)
HEALTH_LOW = (255, 90, 90)

STATE_LABEL = {
    "ground": ("EN SUPERFICIE", (130, 220, 160)),
    "stable": ("CAMPO ESTABLE", (120, 200, 255)),
    "transition": ("TRANSICIÓN", (255, 196, 80)),
    "drift": ("INGRAVIDEZ", (255, 110, 120)),
    "water": ("BAJO EL AGUA", (120, 190, 255)),
    "space": ("A BORDO · VUELO", (140, 220, 255)),
}

CONTROLS = ("A/D CAMINAR · SHIFT CORRER · ESPACIO SALTAR / PROPULSORES · E INTERACTUAR / INVENTARIO · B LLAMAR NAVE · C CÁMARA",
            "1-5 BARRA · Z USAR · U MEJORAS · Q/X CABLE · CLIC LANZAR ROCA · O ÓRBITAS · M MAPA · RUEDA ZOOM · "
            "H AYUDA · ESC PAUSA")


def controls_lines(b) -> tuple[str, str]:
    """Líneas de ayuda con las teclas asignadas ahora (cambian al reasignar en Ajustes)."""
    k = b.short
    return (f"{k('left')}/{k('right')} CAMINAR · {k('sprint')} CORRER · {k('jump')} SALTAR / PROPULSORES · "
            f"{k('interact')} INTERACTUAR / INVENTARIO · {k('summon')} LLAMAR NAVE · {k('camera')} CÁMARA",
            f"{k('hotbar1')}-{k('hotbar5')} BARRA · {k('use_item')} USAR · {k('upgrades')} MEJORAS · "
            f"{k('cable_in')}/{k('cable_out')} CABLE · CLIC LANZAR ROCA · {k('orbits')} ÓRBITAS · {k('map')} MAPA · "
            f"RUEDA ZOOM · {k('help')} AYUDA · ESC PAUSA")


class HUD:
    def __init__(self):
        self.font = PixelFont()
        self.banner = ""
        self.banner_sub = ""
        self.banner_t = 0.0
        self.toasts: list[list] = []
        self.show_help = True
        self.hotbar_t = 0.0          # tiempo que se ve el nombre del objeto elegido en la barra
        self.show_fps = True
        self.show_perf = False
        self.bindings = None              # teclas actuales (Game las asigna)
        self.help_timer = 0.0
        self._dither = None
        self._edge = None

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

        # Integridad (salud).
        if "health" in info:
            self.draw_health(c, x, y2 + 36, info)
        if info.get("ship"):
            self.draw_ship(c, x, y2 + 59, info["ship"])
        if info.get("cable"):
            self.draw_cable(c, x, y2 + 82, info["cable"], info["cable"].get("t", 0.0))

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
        if self.show_fps:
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
        if "credits" in info:
            ry += 12
            f.draw(c, f"¢ {info['credits']}", (W - 10, ry), ACCENT, 1, SHADOW, "right")
            ry += 10
            full = info["cargo"] >= info["cargo_max"]
            f.draw(c, f"CARGA {info['cargo']}/{info['cargo_max']}", (W - 10, ry), (255, 110, 110) if full else DIM, 1,
                   SHADOW, "right")
        items = sorted(info.get("inventory", {}).items(), key=lambda kv: -kv[1])
        for name, cnt in items[:6]:
            ry += 11
            r = f.draw(c, f"{name} {cnt}", (W - 10, ry), TEXT, 1, SHADOW, "right")
            if name in MINERALS:
                c.blit(mineral_icon(name, 10), (r.left - 13, ry - 1))
        if len(items) > 6:
            ry += 10
            f.draw(c, f"+{len(items) - 6} MÁS · I INVENTARIO", (W - 10, ry), FAINT, 1, SHADOW, "right")
        ry += 12
        f.draw(c, f"ROCAS {info.get('rocks', 0)}/{info.get('rocks_max', 0)}", (W - 10, ry), DIM, 1, SHADOW, "right")
        if info.get("rock_status"):
            ry += 10
            f.draw(c, info["rock_status"], (W - 10, ry), (140, 220, 255), 1, SHADOW, "right")
        if info.get("orbits"):
            ry += 10
            f.draw(c, "VISTA ORBITAL", (W - 10, ry), (140, 220, 255), 1, SHADOW, "right")
        if info.get("dive"):
            # El indicador de profundidad empieza debajo de la columna derecha (sin solaparse).
            self.draw_dive(c, info["dive"], info.get("world_time", 0.0), top=min(max(112, ry + 24), H - 170))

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
            f.draw(c, self.banner, (W // 2, 60), col_t, 3, SHADOW, "center")
            if self.banner_sub:
                col_s = tuple(int(v * a) for v in ACCENT)
                f.draw(c, self.banner_sub, (W // 2, 93), col_s, 1, SHADOW, "center")

        # Indicación de interacción.
        prompt_y = H - (58 if self.show_help else 52)
        if info.get("prompt"):
            self.draw_prompt(c, info["prompt"], prompt_y)

        # Avisos (por encima de la indicación si la hay, sin solaparse con su recuadro).
        ty = H - 40 if not self.show_help else H - 46
        if info.get("prompt"):
            ty = prompt_y - 14
        for text, color, life in reversed(self.toasts):
            k = min(1.0, life / 0.5)
            f.draw(c, text, (W // 2, ty), tuple(int(v * k) for v in color), 1, SHADOW, "center")
            ty -= 11

        # Barra rápida (siempre visible, abajo a la izquierda).
        if info.get("profile") is not None:
            from inventory_ui import draw_hotbar
            draw_hotbar(c, f, info["profile"], 10, H - (32 if self.show_help else 8), self.hotbar_t)

        # Controles.
        lines = controls_lines(self.bindings) if self.bindings is not None else CONTROLS
        if self.show_help:
            f.draw(c, lines[0], (W // 2, H - 24), DIM, 1, SHADOW, "center")
            f.draw(c, lines[1], (W // 2, H - 13), DIM, 1, SHADOW, "center")
        else:
            hk = self.bindings.short("help") if self.bindings is not None else "H"
            f.draw(c, f"{hk} AYUDA", (W - 10, H - 14), FAINT, 1, SHADOW, "right")

    # ------------------------------------------------------------------
    def draw_health(self, c: pygame.Surface, x: int, y: int, info: dict) -> None:
        f = self.font
        hp, mx = info["health"], info["health_max"]
        k = max(0.0, min(1.0, hp / mx))
        col = HEALTH_OK if k > 0.5 else (HEALTH_MID if k > 0.25 else HEALTH_LOW)
        f.draw(c, "INTEGRIDAD", (x + 7, y), DIM, 1, SHADOW)
        pygame.draw.rect(c, col, (x, y + 3, 3, 3))
        bx, bw = x + 66, 96
        pygame.draw.rect(c, SHADOW, (bx - 1, y, bw + 2, 7))
        pygame.draw.rect(c, FAINT, (bx - 1, y, bw + 2, 7), 1)
        fill = int(bw * k)
        if fill > 0:
            pygame.draw.rect(c, col, (bx, y + 1, fill, 5))
            pygame.draw.line(c, tuple(min(255, v + 60) for v in col), (bx, y + 1), (bx + fill - 1, y + 1))
        for i in range(1, 4):
            sx = bx + bw * i // 4
            c.set_at((sx, y + 5), SHADOW)
        f.draw(c, f"{hp:.0f}", (bx + bw + 6, y), TEXT if k > 0.25 else HEALTH_LOW, 1, SHADOW)
        if "battery" in info:
            y += 11
            b = info["battery"]
            bcol = ENERGY if b > 0.2 else HEALTH_LOW
            f.draw(c, "ENERGÍA", (x + 7, y), DIM, 1, SHADOW)
            pygame.draw.rect(c, bcol, (x, y + 3, 3, 3))
            pygame.draw.rect(c, SHADOW, (bx - 1, y + 1, bw + 2, 5))
            pygame.draw.rect(c, FAINT, (bx - 1, y + 1, bw + 2, 5), 1)
            if int(bw * b) > 0:
                pygame.draw.rect(c, bcol, (bx, y + 2, int(bw * b), 3))
            tag = "CARGANDO" if info.get("battery_charging") else f"{b * 100:.0f}%"
            f.draw(c, tag, (bx + bw + 6, y), (120, 255, 180) if info.get("battery_charging") else DIM, 1, SHADOW)

    def draw_dive(self, c: pygame.Surface, d: dict, t: float, top: int = 112) -> None:
        """Indicador de profundidad en un gigante gaseoso: capas, profundidad nominal y presión."""
        from gasgiant import LAYERS
        f = self.font
        W, H = c.get_size()
        gx, bot = W - 18, H - 70
        lo, hi = -260.0, d["crush"] + 40.0

        def ty(depth):
            return int(top + (min(hi, max(lo, depth)) - lo) / (hi - lo) * (bot - top))

        pygame.draw.rect(c, SHADOW, (gx - 4, top - 2, 10, bot - top + 4))
        for ly in LAYERS:
            y0, y1 = ty(ly.top), ty(ly.bottom)
            if y1 > y0:
                pygame.draw.rect(c, ly.color, (gx - 3, y0, 8, y1 - y0))
        pygame.draw.rect(c, FAINT, (gx - 4, top - 2, 10, bot - top + 4), 1)
        yr = ty(d["rating"])
        pygame.draw.line(c, (255, 214, 110), (gx - 8, yr), (gx + 7, yr))
        yc = ty(d["crush"])
        pygame.draw.line(c, HEALTH_LOW, (gx - 8, yc), (gx + 7, yc))
        yd = ty(d["depth"])
        col = HEALTH_LOW if d["danger"] else TEXT
        pygame.draw.polygon(c, col, [(gx - 12, yd - 3), (gx - 6, yd), (gx - 12, yd + 3)])
        rx = gx - 16
        f.draw(c, d["layer"], (rx, top - 2), col, 1, SHADOW, "right")
        f.draw(c, f"PROF. {d['depth']:.0f} U", (rx, top + 9), DIM, 1, SHADOW, "right")
        f.draw(c, f"{d['pressure']:.1f} BAR · {d['temperature']:.0f} K", (rx, top + 20), DIM, 1, SHADOW, "right")
        f.draw(c, f"NOMINAL {d['rating']:.0f}", (rx, yr - 4), (255, 214, 110), 1, SHADOW, "right")
        if d["danger"]:
            blink = int(t * 4) % 2 == 0
            f.draw(c, "¡PRESIÓN CRÍTICA!", (rx, top + 31), HEALTH_LOW if blink else DIM, 1, SHADOW, "right")
        elif d.get("storm"):
            f.draw(c, "TORMENTA ELÉCTRICA", (rx, top + 31), (255, 240, 160), 1, SHADOW, "right")

    def draw_ship(self, c: pygame.Surface, x: int, y: int, ship: dict) -> None:
        """Nave activa: nombre, estado, destino y combustible."""
        f = self.font
        col = (140, 220, 255)
        f.draw(c, "NAVE", (x + 7, y), DIM, 1, SHADOW)
        pygame.draw.rect(c, col, (x, y + 3, 3, 3))
        bx, bw = x + 66, 96
        k = max(0.0, min(1.0, ship["fuel"]))
        fcol = (255, 200, 90) if k > 0.2 else HEALTH_LOW
        pygame.draw.rect(c, SHADOW, (bx - 1, y + 1, bw + 2, 5))
        pygame.draw.rect(c, FAINT, (bx - 1, y + 1, bw + 2, 5), 1)
        if int(bw * k) > 0:
            pygame.draw.rect(c, fcol, (bx, y + 2, int(bw * k), 3))
        f.draw(c, f"{k * 100:.0f}%", (bx + bw + 6, y), DIM, 1, SHADOW)
        where = ship["where"]
        verb = "HACIA" if ship["flying"] else "EN"
        text = f"{ship['name']} · {ship['state']} {verb} {where}" if where else f"{ship['name']} · {ship['state']}"
        f.draw(c, text, (x + 7, y + 10), col if ship["boarded"] else DIM, 1, SHADOW)

    def draw_cable(self, c: pygame.Surface, x: int, y: int, cb: dict, t: float = 0.0) -> None:
        """Cable de carga: longitud tendida, estado de la conexión y de la carga."""
        f = self.font
        bx, bw = x + 66, 96
        phase = cb["phase"]
        col = CABLE_COL if phase != "retracting" else DIM
        f.draw(c, "CABLE", (x + 7, y), DIM, 1, SHADOW)
        pygame.draw.rect(c, col, (x, y + 3, 3, 3))
        pygame.draw.rect(c, SHADOW, (bx - 1, y + 1, bw + 2, 5))
        pygame.draw.rect(c, FAINT, (bx - 1, y + 1, bw + 2, 5), 1)
        k = max(0.0, min(1.0, cb["deployed"] / max(cb["max"], 1.0)))
        lcol = HEALTH_LOW if cb["at_limit"] and phase != "retracting" else col
        if int(bw * k) > 0:
            pygame.draw.rect(c, lcol, (bx, y + 2, int(bw * k), 3))
        f.draw(c, f"{cb['deployed']:.0f}/{cb['max']:.0f} U", (bx + bw + 6, y), DIM, 1, SHADOW)
        y += 10
        if phase == "connecting":
            p = cb["progress"]
            dots = "." * (1 + int(t * 4) % 3)
            text, tcol = f"CONECTANDO {p * 100:.0f}%{dots}", ENERGY
            pygame.draw.rect(c, ENERGY, (bx, y + 8, int(bw * p), 1))
        elif phase == "charging":
            if cb["full"]:
                text, tcol = f"BATERÍA LLENA · {cb['rate']:.1f}/S", (120, 255, 180)
            else:
                eta = cb["eta"]
                eta_s = f" · LLENA EN {eta:.0f} S" if eta is not None and eta < 3600 else ""
                text, tcol = f"CARGANDO {cb['rate']:.1f}/S{eta_s}", (120, 255, 180)
        else:
            text, tcol = f"RECOGIENDO · {cb['deployed']:.0f} U FUERA", DIM
        if cb["tension"] > 0.05 and phase != "retracting":
            text, tcol = f"¡TENSIÓN {cb['tension'] * 100:.0f}%! VUELVE O SE SOLTARÁ", HEALTH_LOW
        f.draw(c, text, (x + 7, y), tcol, 1, SHADOW)
        if phase != "retracting":
            extra = f"RESERVA {cb['stored']:.0f} U"
            if cb["slack"] > 1:
                extra += f" · HOLGURA {cb['slack']:.0f} U"
            f.draw(c, f"{cb['name']} · {extra}", (x + 7, y + 10), FAINT, 1, SHADOW)

    def draw_perf(self, c: pygame.Surface, pf: dict) -> None:
        """Información de rendimiento (F3): tiempos medios por frame y carga de efectos."""
        f = self.font
        lines = [
            f"FPS {pf['fps']:.0f} · FRAME {pf['frame']:.1f} MS",
            f"SIMULACIÓN {pf['sim']:.1f} MS · DIBUJO {pf['render']:.1f} MS",
            f"PARTÍCULAS {pf['particles']} · AMBIENTE {pf['ambient']} · SOMBRAS {pf['shadows']}",
            f"ROCAS {pf['rocks']} · CINTURÓN {pf['belt']} · ZOOM {pf['zoom']:.2f}",
            pf["quality"],
        ]
        w = max(f.measure(t) for t in lines) + 12
        x, y = 10, 262
        box = pygame.Surface((w, len(lines) * 10 + 8), pygame.SRCALPHA)
        box.fill((4, 3, 12, 190))
        c.blit(box, (x - 4, y - 4))
        pygame.draw.rect(c, FAINT, (x - 4, y - 4, w, len(lines) * 10 + 8), 1)
        for i, t in enumerate(lines):
            col = TEXT if i == 0 else DIM
            if i == 0 and pf["frame"] > 16.7:
                col = (255, 200, 90)
            f.draw(c, t, (x + 2, y + i * 10), col, 1, SHADOW)

    def draw_prompt(self, c: pygame.Surface, text: str, y: int) -> None:
        f = self.font
        W = c.get_width()
        w = f.measure(text, 1)
        r = pygame.Rect(0, 0, w + 14, 13)
        r.center = (W // 2, y + 4)
        pygame.draw.rect(c, SHADOW, r)
        pygame.draw.rect(c, ACCENT, r, 1)
        f.draw(c, text, (W // 2, y), ACCENT, 1, SHADOW, "center")

    def draw_overlays(self, c: pygame.Surface, info: dict, t: float) -> None:
        """Feedback de daño (bordes rojos) y calor estelar (bordes anaranjados + aviso)."""
        W, H = c.get_size()
        heat = info.get("heat", 0.0)
        flash = info.get("damage_flash", 0.0)
        if heat > 0.02 or flash > 0.02:
            if self._edge is None or self._edge[0] != (W, H):
                self._edge = ((W, H), _edge_masks(W, H))
            masks = self._edge[1]
            if heat > 0.02:
                lvl = min(len(masks) - 1, int(heat * len(masks)))
                pulse = 0.75 + 0.25 * math.sin(t * (4 + 8 * heat))
                col = (int(255 * pulse), int(110 + 60 * (1 - heat)), 40)
                _paint_mask(c, masks[lvl], col)
                if heat > 0.15:
                    txt = "CALOR EXTREMO · ALÉJATE DE LA ESTRELLA" if heat > 0.5 else "TEMPERATURA ELEVADA"
                    f = self.font
                    f.draw(c, txt, (W // 2, 104), col, 1, SHADOW, "center")
            if flash > 0.02:
                lvl = min(len(masks) - 1, int(flash * (len(masks) - 1)))
                _paint_mask(c, masks[lvl], (220, 40, 50))
        if info.get("dead"):
            f = self.font
            f.draw(c, "REINICIANDO UNIDAD...", (W // 2, H // 2 + 30), HEALTH_LOW, 1, SHADOW, "center")

    # ------------------------------------------------------------------
    def draw_pause(self, c: pygame.Surface, menu: bool = False) -> None:
        W, H = c.get_size()
        if self._dither is None or self._dither.get_size() != (W, H):
            self._dither = pygame.Surface((W, H), pygame.SRCALPHA)
            for yy in range(H):
                for xx in range((yy & 1), W, 2):
                    self._dither.set_at((xx, yy), (4, 3, 10, 230))
        c.blit(self._dither, (0, 0))
        f = self.font
        f.draw(c, "PAUSA", (W // 2, H // 2 - 50), TEXT, 4, SHADOW, "center")
        k = self.bindings.short if self.bindings is not None else (lambda a: a[0].upper())
        lines = [("ESC", "CONTINUAR"), (k("respawn"), "VOLVER AL ÚLTIMO LUGAR SEGURO"),
                 (k("camera"), "CAMBIAR CÁMARA"), ("F11", "PANTALLA COMPLETA / VENTANA"), ("S", "AJUSTES")]
        if menu:
            lines.append(("M", "GUARDAR Y VOLVER AL MENÚ PRINCIPAL"))
        lines.append(("Q", "GUARDAR Y SALIR" if menu else "SALIR"))
        y = H // 2 + 2 - (6 if menu else 0)
        for key, text in lines:
            f.draw(c, key, (W // 2 - 8, y), ACCENT, 1, SHADOW, "right")
            f.draw(c, text, (W // 2 + 8, y), TEXT, 1, SHADOW)
            y += 13
        f.draw(c, "PLANETARY SANDBOX", (W // 2, H - 24), FAINT, 1, SHADOW, "center")


def _edge_masks(W: int, H: int, levels: int = 6) -> list:
    """Máscaras tramadas de borde de pantalla, de más fina a más gruesa."""
    xs = np.arange(W)[:, None]
    ys = np.arange(H)[None, :]
    d = np.minimum(np.minimum(xs, W - 1 - xs), np.minimum(ys, H - 1 - ys)).astype(np.float32)
    bay = BAYER4[xs & 3, ys & 3]
    out = []
    for i in range(levels):
        width = 6 + i * 9
        k = np.clip(1.0 - d / width, 0, 1) ** 1.5
        out.append(np.argwhere(k > bay))
    return out


def _paint_mask(c: pygame.Surface, idx, col) -> None:
    arr = pygame.surfarray.pixels3d(c)
    arr[idx[:, 0], idx[:, 1]] = col
    del arr
