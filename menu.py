"""Etapa 17: menú principal con fondo espacial animado.

NUEVA PARTIDA · CONTINUAR · CARGAR · AJUSTES · SALIR

* NUEVA PARTIDA usa la primera ranura libre y pide un nombre. Si todas están
  ocupadas abre la lista de ranuras, y elegir una ocupada pide confirmar que se
  sobrescribe: nunca se pisa una partida sin preguntar.
* CONTINUAR carga la ranura guardada más reciente.
* CARGAR muestra las ranuras (nombre, planeta, fecha y hora, tiempo jugado,
  créditos) y permite cargar, empezar una partida nueva en una ranura
  (sobrescribir pide confirmación) y borrar (con confirmación).
* AJUSTES abre el mismo panel de ajustes del juego (pantalla completa,
  resolución, audio, teclas...).

`MainMenu.run()` devuelve ("new", ranura, nombre), ("load", ranura) o ("quit",).
"""
from __future__ import annotations

import math

import numpy as np
import pygame
from pygame.math import Vector2

import display
import options as opt
import saveslots
import settings as S
from audio import AudioManager
from controls import Bindings
from pixelfont import _GLYPHS, PixelFont
from ship_designs import SHIPS
from ship_render import draw_ship
from ui import ACCENT, BAD, CYAN, DIM, FAINT, GOOD, PANEL, ROW_SEL, SHADOW, TEXT, SettingsUI, Widgets, credits_text

W, H = S.CANVAS_W, S.CANVAS_H
MAIN_ITEMS = (("new", "NUEVA PARTIDA"), ("continue", "CONTINUAR"), ("load", "CARGAR"), ("settings", "AJUSTES"),
              ("quit", "SALIR"))
NAME_MAX = 18
BAYER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], dtype=np.float32) / 16.0


# ---------------------------------------------------------------------------
# Fondo animado: estrellas en tres capas, nebulosa, planeta que gira, luna y una nave
# ---------------------------------------------------------------------------
class SpaceBackground:
    def __init__(self, seed: int = 7):
        rng = np.random.default_rng(seed)
        self.layers = []
        for n, speed, bright in ((140, 2.0, 110), (70, 5.0, 170), (26, 11.0, 235)):
            self.layers.append((rng.uniform(0, W, n), rng.uniform(0, H, n), rng.uniform(0, math.tau, n), speed,
                                bright))
        self.nebula = self._nebula(rng)
        self.R = 118
        self.planet_c = (W - 60, H + 40)
        self._prepare_planet(rng)
        self.ship = SHIPS[S.STARTER_SHIP]

    def _nebula(self, rng) -> pygame.Surface:
        w, h = W // 4, H // 4
        y, x = np.mgrid[0:h, 0:w].astype(np.float32)
        f = np.zeros((h, w), np.float32)
        for _ in range(7):
            cx, cy, r = rng.uniform(0, w), rng.uniform(0, h), rng.uniform(12, 40)
            f += np.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * r * r)) * rng.uniform(0.3, 1.0)
        f = np.clip(f / f.max(), 0, 1)
        rgb = np.zeros((w, h, 3), np.uint8)
        col_a, col_b = np.array([40, 18, 70]), np.array([14, 30, 66])
        mix = (x / w).T[..., None]
        base = col_a * (1 - mix) + col_b * mix
        rgb[:] = (base * f.T[..., None] + np.array(S.SPACE_COLOR) * (1 - f.T[..., None])).astype(np.uint8)
        return pygame.transform.smoothscale(pygame.surfarray.make_surface(rgb), (W, H))

    def _prepare_planet(self, rng) -> None:
        tw, th = 256, 128
        lon = np.linspace(0, math.tau, tw, endpoint=False)[:, None]
        lat = np.linspace(-math.pi / 2, math.pi / 2, th)[None, :]
        h = np.zeros((tw, th), np.float32)
        for _ in range(9):
            a, b, ph = rng.integers(1, 6), rng.integers(1, 5), rng.uniform(0, math.tau)
            h += np.sin(a * lon + ph) * np.cos(b * lat + rng.uniform(0, 3)) / (a + b)
        h = (h - h.min()) / (h.max() - h.min())
        tex = np.zeros((tw, th, 3), np.float32)
        sea, shore, land, high = [np.array(c, np.float32) for c in
                                  ((34, 70, 140), (214, 196, 128), (70, 150, 80), (120, 110, 96))]
        tex[:] = sea
        tex[h > 0.55] = shore
        tex[h > 0.58] = land
        tex[h > 0.76] = high
        polar = np.abs(lat) > 1.25
        tex[np.broadcast_to(polar, (tw, th))] = (230, 236, 245)
        self.tex = tex
        R = self.R
        ys, xs = np.mgrid[-R:R + 1, -R:R + 1].astype(np.float32)
        d2 = xs * xs + ys * ys
        self.mask = d2 <= R * R
        z = np.sqrt(np.clip(R * R - d2, 0, None)) / R
        nx, ny = xs / R, ys / R
        self.u = ((np.arctan2(nx, z) / math.tau) * tw).astype(np.float32)
        self.v = ((np.arcsin(np.clip(ny, -1, 1)) / math.pi + 0.5) * (th - 1)).astype(np.int32)
        light = np.clip(-0.55 * nx - 0.45 * ny + 0.7 * z, 0, 1)
        ys_i, xs_i = np.mgrid[0:2 * R + 1, 0:2 * R + 1]
        thr = BAYER[ys_i % 4, xs_i % 4]
        self.shade = (np.floor(light * 4 + thr) / 4).clip(0.12, 1.0)
        self.rim = (d2 > (R - 2.5) ** 2) & self.mask
        self.surf = pygame.Surface((2 * R + 1, 2 * R + 1), pygame.SRCALPHA)

    def planet_surface(self, t: float) -> pygame.Surface:
        tw = self.tex.shape[0]
        uu = (self.u + t * 6.0).astype(np.int32) % tw
        col = self.tex[uu, self.v] * self.shade[..., None]
        col[self.rim] = col[self.rim] * 0.5 + np.array([120, 170, 255]) * 0.5
        rgb = np.where(self.mask[..., None], col, 0).astype(np.uint8)
        pygame.surfarray.blit_array(self.surf, rgb.transpose(1, 0, 2))
        alpha = pygame.surfarray.pixels_alpha(self.surf)
        alpha[:] = (self.mask.T * 255).astype(np.uint8)
        del alpha
        return self.surf

    def draw(self, c: pygame.Surface, t: float) -> None:
        c.blit(self.nebula, (0, 0))
        for xs, ys, ph, speed, bright in self.layers:
            x = (xs - t * speed) % W
            tw = (0.6 + 0.4 * np.sin(t * 1.7 + ph)) * bright
            for xi, yi, b in zip(x.astype(int), ys.astype(int), tw.astype(int)):
                c.set_at((xi, yi), (b, b, min(255, b + 20)))
        # Luna en órbita detrás y delante del planeta.
        pc = Vector2(self.planet_c)
        a = t * 0.25
        moon = pc + Vector2(math.cos(a) * 190, math.sin(a) * 52 - 60)
        behind = math.sin(a) < 0
        if behind:
            self._moon(c, moon)
        c.blit(self.planet_surface(t), (pc.x - self.R, pc.y - self.R))
        if not behind:
            self._moon(c, moon)
        # Una nave cruza de vez en cuando.
        k = (t % 26.0) / 9.0
        if k < 1.0:
            p = Vector2(-40 + k * (W + 80), 250 - 130 * k)
            draw_ship(c, self.ship, p, Vector2(1, -0.5).normalize(), 1.2, t, gear=0.0, thrust=0.6, light=0.8)

    @staticmethod
    def _moon(c, p) -> None:
        pygame.draw.circle(c, SHADOW, p, 10)
        pygame.draw.circle(c, (150, 146, 160), p, 9)
        pygame.draw.circle(c, (190, 186, 200), p + Vector2(-2, -2), 6)
        pygame.draw.circle(c, (120, 116, 130), p + Vector2(3, 2), 2)


# ---------------------------------------------------------------------------
# Menú
# ---------------------------------------------------------------------------
class MainMenu:
    def __init__(self, audio: AudioManager | None = None):
        pygame.init()
        pygame.display.set_caption(S.TITLE)
        self.options, keys = opt.load()
        self.bindings = Bindings(keys)
        self.scale = self.options.scale
        self.window, warn = display.make_window(self.options)
        self._window_mode = (self.options.scale, self.options.fullscreen)
        self.canvas = pygame.Surface((W, H))
        self.audio = audio if audio is not None else AudioManager(enabled=S.AUDIO_ENABLED)
        self.audio.set_volumes(0.0 if self.options.mute else self.options.master, self.options.sfx,
                               self.options.music)
        self.audio.set_environment("space")
        self.font = PixelFont()
        self.w = Widgets()
        self.bg = SpaceBackground()
        self.clock = pygame.time.Clock()
        self.t = 0.0
        self.imported = saveslots.import_legacy()
        self.screen = "main"            # main · slots · name · confirm
        self.sel = 0
        self.slot_sel = 0
        self.slot_mode = "load"         # load · new
        self.slots = saveslots.list_slots()
        self.name = ""
        self.name_slot = 1
        self.confirm = None             # (texto, acción si sí, sel 0=NO 1=SÍ)
        self.panel = None               # SettingsUI
        self.hits: list = []
        self.msg, self.msg_col, self.msg_t = "", TEXT, 0.0
        self.fade = 1.0                 # 1 = negro (aparece al empezar)
        self.leaving = None             # resultado pendiente mientras se funde a negro
        self.result = None
        if warn:
            self.say(warn, BAD)
        if self.imported:
            self.say(f"TU PARTIDA ANTERIOR ESTÁ EN LA RANURA {self.imported}", GOOD)

    # El panel de ajustes usa estas partes del "juego" -------------------------
    @property
    def profile(self):
        return None

    def apply_options(self, window: bool = True) -> str:
        o = self.options
        o.clamp()
        warn = ""
        if window and (o.scale, o.fullscreen) != self._window_mode:
            self.window, warn = display.make_window(o)
            self.scale = o.scale
            self._window_mode = (o.scale, o.fullscreen)
        self.audio.set_volumes(0.0 if o.mute else o.master, o.sfx, o.music)
        return warn

    def save_options(self) -> bool:
        return opt.save(self.options, self.bindings)

    # Utilidades --------------------------------------------------------------
    def say(self, text: str, col=TEXT) -> None:
        self.msg, self.msg_col, self.msg_t = text, col, 3.0

    def sound(self, name: str) -> None:
        self.audio.play(name)

    def refresh(self) -> None:
        self.slots = saveslots.list_slots()

    def items_enabled(self) -> list[bool]:
        has_save = saveslots.latest() is not None
        return [True, has_save, any(s.status != "empty" for s in self.slots), True, True]

    def finish(self, result) -> None:
        self.leaving = result
        self.sound("ui_open")

    # Acciones ------------------------------------------------------------------
    def choose_main(self, key: str) -> None:
        if key == "new":
            slot = saveslots.first_free()
            if slot is not None:
                self.start_name(slot)
            else:
                self.open_slots("new")
                self.say("TODAS LAS RANURAS ESTÁN OCUPADAS · ELIGE UNA PARA SOBRESCRIBIR", ACCENT)
        elif key == "continue":
            last = saveslots.latest()
            if last is None:
                self.say("NO HAY PARTIDAS GUARDADAS", BAD)
            else:
                self.finish(("load", last.index))
        elif key == "load":
            self.open_slots("load")
        elif key == "settings":
            self.panel = SettingsUI(self)
            self.sound("ui_open")
        elif key == "quit":
            self.result = ("quit",)

    def open_slots(self, mode: str) -> None:
        self.refresh()
        self.slot_mode = mode
        self.screen = "slots"
        ok = [s.index - 1 for s in self.slots if s.loadable]
        self.slot_sel = ok[0] if ok and mode == "load" else 0
        self.sound("ui_open")

    def start_name(self, slot: int) -> None:
        self.name_slot = slot
        self.name = f"PARTIDA {slot}"
        self.screen = "name"
        self.sound("ui_open")

    def ask(self, text: str, action) -> None:
        self.confirm = (text, action, 0)          # NO elegido por defecto
        self.screen = "confirm"
        self.sound("ui_open")

    def slot_load(self) -> None:
        s = self.slots[self.slot_sel]
        if s.loadable:
            self.finish(("load", s.index))
        elif s.status == "empty":
            self.start_name(s.index)
        elif s.status == "corrupt":
            self.say("RANURA DAÑADA · NO SE PUEDE CARGAR (PUEDES BORRARLA)", BAD)
        else:
            self.say("PARTIDA DE UNA VERSIÓN MÁS NUEVA DEL JUEGO", BAD)

    def slot_new(self) -> None:
        s = self.slots[self.slot_sel]
        if s.status == "empty":
            self.start_name(s.index)
        else:
            self._last_screen = "slots"
            self.ask(f"¿SOBRESCRIBIR \"{s.name}\"? SE PERDERÁ ESA PARTIDA", lambda: self.start_name(s.index))

    def slot_delete(self) -> None:
        s = self.slots[self.slot_sel]
        if s.status == "empty":
            self.say("LA RANURA YA ESTÁ VACÍA", DIM)
            return

        def do():
            if saveslots.delete(s.index):
                self.say(f"RANURA {s.index} BORRADA", GOOD)
            else:
                self.say("NO SE HA PODIDO BORRAR", BAD)
            self.refresh()
            self.screen = "slots"
        self._last_screen = "slots"
        self.ask(f"¿BORRAR \"{s.name}\"? NO SE PUEDE DESHACER", do)

    def slot_activate(self) -> None:
        if self.slot_mode == "new":
            self.slot_new()
        else:
            self.slot_load()

    # Entrada -------------------------------------------------------------------
    def handle_event(self, e) -> None:
        if e.type == pygame.QUIT:
            self.result = ("quit",)
            return
        if self.leaving is not None:
            return
        if e.type == pygame.KEYDOWN and e.key == pygame.K_F11 and self.panel is None:
            self.options.fullscreen = not self.options.fullscreen
            warn = self.apply_options(True)
            self.save_options()
            self.say(warn or ("PANTALLA COMPLETA" if self.options.fullscreen else "MODO VENTANA"), CYAN)
            return
        if self.panel is not None:
            if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN, pygame.MOUSEWHEEL):
                self.panel.handle_event(e)
                if self.panel.closed:
                    self.panel = None
                    self.sound("ui_close")
            return
        if e.type == pygame.KEYDOWN:
            getattr(self, f"_key_{self.screen}")(e)
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            pos = Vector2(e.pos) / self.scale
            for rect, act in self.hits:
                if rect.collidepoint(pos.x, pos.y):
                    self.click(act)
                    break
        elif e.type == pygame.MOUSEMOTION:
            pos = Vector2(e.pos) / self.scale
            for rect, act in self.hits:
                if rect.collidepoint(pos.x, pos.y) and act[0] in ("main", "slot"):
                    if act[0] == "main" and self.sel != act[1]:
                        self.sel = act[1]
                        self.sound("ui_move")
                    break

    def click(self, act) -> None:
        kind = act[0]
        if kind == "main":
            self.sel = act[1]
            if self.items_enabled()[act[1]]:
                self.choose_main(MAIN_ITEMS[act[1]][0])
        elif kind == "slot":
            if self.slot_sel == act[1]:
                self.slot_activate()
            self.slot_sel = act[1]
        elif kind == "do":
            getattr(self, act[1])()
        elif kind == "back":
            self.screen = "main"
            self.sound("ui_close")
        elif kind == "yes":
            self._confirm(True)
        elif kind == "no":
            self._confirm(False)
        elif kind == "name_ok":
            self._name_ok()

    def _key_main(self, e) -> None:
        en = self.items_enabled()
        if e.key in (pygame.K_UP, pygame.K_w, pygame.K_DOWN, pygame.K_s):
            d = -1 if e.key in (pygame.K_UP, pygame.K_w) else 1
            i = self.sel
            for _ in range(len(MAIN_ITEMS)):
                i = (i + d) % len(MAIN_ITEMS)
                if en[i]:
                    break
            self.sel = i
            self.sound("ui_move")
        elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            if en[self.sel]:
                self.choose_main(MAIN_ITEMS[self.sel][0])
            else:
                self.sound("error")
        elif e.key == pygame.K_ESCAPE:
            self.sel = len(MAIN_ITEMS) - 1

    def _key_slots(self, e) -> None:
        n = len(self.slots)
        if e.key in (pygame.K_UP, pygame.K_w):
            self.slot_sel = (self.slot_sel - 1) % n
            self.sound("ui_move")
        elif e.key in (pygame.K_DOWN, pygame.K_s):
            self.slot_sel = (self.slot_sel + 1) % n
            self.sound("ui_move")
        elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.slot_activate()
        elif e.key == pygame.K_n:
            self.slot_new()
        elif e.key in (pygame.K_DELETE, pygame.K_BACKSPACE, pygame.K_x):
            self.slot_delete()
        elif e.key == pygame.K_ESCAPE:
            self.screen = "main"
            self.sound("ui_close")

    def _key_name(self, e) -> None:
        if e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self._name_ok()
        elif e.key == pygame.K_ESCAPE:
            self.screen = "main"
            self.sound("ui_close")
        elif e.key == pygame.K_BACKSPACE:
            self.name = self.name[:-1]
        else:
            ch = (getattr(e, "unicode", "") or "").upper()
            if len(ch) == 1 and len(self.name) < NAME_MAX and (ch == " " or ch in _GLYPHS or ch in "ÁÉÍÓÚ"):
                self.name += ch
                self.sound("ui_move")

    def _name_ok(self) -> None:
        name = self.name.strip() or f"PARTIDA {self.name_slot}"
        self.finish(("new", self.name_slot, name))

    def _key_confirm(self, e) -> None:
        text, action, sel = self.confirm
        if e.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_a, pygame.K_d, pygame.K_TAB):
            self.confirm = (text, action, 1 - sel)
            self.sound("ui_move")
        elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self._confirm(sel == 1)
        elif e.key in (pygame.K_s, pygame.K_y):
            self._confirm(True)
        elif e.key in (pygame.K_n, pygame.K_ESCAPE):
            self._confirm(False)

    def _confirm(self, yes: bool) -> None:
        _, action, _ = self.confirm
        self.confirm = None
        self.screen = getattr(self, "_last_screen", "main")
        if yes:
            action()
        else:
            self.sound("ui_close")

    # Bucle -----------------------------------------------------------------------
    def update(self, dt: float) -> None:
        self.t += dt
        self.msg_t = max(0.0, self.msg_t - dt)
        self.audio.update(dt)
        if self.leaving is not None:
            self.fade = min(1.0, self.fade + dt / 0.35)
            if self.fade >= 1.0:
                self.result = self.leaving
        else:
            self.fade = max(0.0, self.fade - dt / 0.6)

    def run(self, max_frames: int | None = None):
        self.clock.tick()
        frames = 0
        while self.result is None:
            if max_frames is not None and frames >= max_frames:
                return ("quit",)
            frames += 1
            for e in pygame.event.get():
                self.handle_event(e)
            dt = self.clock.tick(60) / 1000.0
            self.update(min(dt, 0.1))
            self.draw()
            display.present(self.canvas, self.window)
        self.save_options()
        return self.result

    # Dibujo ------------------------------------------------------------------------
    def draw(self) -> None:
        c = self.canvas
        self.hits = []
        self.bg.draw(c, self.t)
        f = self.font
        bob = math.sin(self.t * 1.3) * 2
        f.draw(c, "PLANETARY", (40, 34 + bob), (110, 220, 255), 4, SHADOW)
        f.draw(c, "SANDBOX", (40, 70 + bob), ACCENT, 4, SHADOW)
        f.draw(c, "EXPLORA · COMERCIA · MEJORA TU ROBOT", (42, 112), DIM, 1, SHADOW)
        if self.screen == "main":
            self.draw_main(c)
        elif self.screen == "slots":
            self.draw_slots(c)
        elif self.screen == "name":
            self.draw_name(c)
        elif self.screen == "confirm":
            self.draw_slots(c) if getattr(self, "_last_screen", "main") == "slots" else self.draw_main(c)
            self.draw_confirm(c)
        if self.panel is not None:
            self.panel.draw(c, self.t)
        if self.msg_t > 0 and self.panel is None:
            a = min(1.0, self.msg_t / 0.4)
            f.draw(c, self.msg, (12, H - 25), tuple(int(v * a) for v in self.msg_col), 1, SHADOW)
        f.draw(c, "F11 PANTALLA COMPLETA · ▲▼ ELEGIR · ENTER ACEPTAR · ESC VOLVER", (12, H - 13), FAINT, 1, SHADOW)
        if self.fade > 0:
            veil = pygame.Surface((W, H))
            veil.set_alpha(int(255 * self.fade))
            c.blit(veil, (0, 0))

    def draw_main(self, c) -> None:
        f = self.font
        en = self.items_enabled()
        y = 146
        for i, (key, label) in enumerate(MAIN_ITEMS):
            r = pygame.Rect(36, y - 4, 200, 20)
            sel = i == self.sel
            if sel:
                pygame.draw.rect(c, ROW_SEL, r)
                pygame.draw.rect(c, ACCENT, r, 1)
                pygame.draw.rect(c, ACCENT, (r.left + 4, r.centery - 2, 4, 4))
            col = (ACCENT if sel else TEXT) if en[i] else FAINT
            f.draw(c, label, (r.left + 14, y), col, 2, SHADOW)
            if key == "continue" and en[i]:
                last = saveslots.latest()
                f.draw(c, f"{last.name} · {last.meta.get('planet') or '?'}", (r.right + 8, y + 4), DIM, 1, SHADOW)
            self.hits.append((r, ("main", i)))
            y += 26

    def draw_slots(self, c) -> None:
        f = self.font
        rect = pygame.Rect(36, 126, 360, 186)
        pygame.draw.rect(c, PANEL, rect)
        pygame.draw.rect(c, FAINT, rect, 1)
        title = "ELIGE UNA RANURA PARA LA PARTIDA NUEVA" if self.slot_mode == "new" else "PARTIDAS GUARDADAS"
        f.draw(c, title, (rect.left + 8, rect.top + 6), ACCENT, 1, SHADOW)
        y = rect.top + 20
        for i, s in enumerate(self.slots):
            r = pygame.Rect(rect.left + 4, y, rect.width - 8, 25)
            if i == self.slot_sel:
                pygame.draw.rect(c, ROW_SEL, r)
                pygame.draw.rect(c, ACCENT, r, 1)
            f.draw(c, str(s.index), (r.left + 6, r.top + 9), ACCENT, 1, SHADOW)
            if s.status == "ok":
                m = s.meta
                f.draw(c, s.name, (r.left + 18, r.top + 3), TEXT, 1, SHADOW)
                f.draw(c, credits_text(m.get("credits", 0)), (r.right - 6, r.top + 3), ACCENT, 1, SHADOW, "right")
                f.draw(c, f"{m.get('planet') or '?'} · {saveslots.format_date(m.get('saved', 0))} · "
                          f"{saveslots.format_playtime(m.get('playtime', 0))}", (r.left + 18, r.top + 14), DIM, 1,
                       SHADOW)
            elif s.status == "empty":
                f.draw(c, "VACÍA", (r.left + 18, r.top + 9), FAINT, 1, SHADOW)
            elif s.status == "corrupt":
                f.draw(c, "RANURA DAÑADA (NO SE PUEDE LEER)", (r.left + 18, r.top + 9), BAD, 1, SHADOW)
            else:
                f.draw(c, "PARTIDA DE UNA VERSIÓN MÁS NUEVA", (r.left + 18, r.top + 9), BAD, 1, SHADOW)
            self.hits.append((r, ("slot", i)))
            y += 27
        s = self.slots[self.slot_sel]
        bx = rect.left
        by = rect.bottom + 4
        buttons = []
        if self.slot_mode == "load":
            buttons.append(("ENTER CARGAR" if s.status != "empty" else "ENTER NUEVA", ("do", "slot_load"),
                            s.status in ("ok", "empty")))
        buttons += [("N NUEVA AQUÍ", ("do", "slot_new"), True),
                    ("SUPR BORRAR", ("do", "slot_delete"), s.status != "empty"),
                    ("ESC VOLVER", ("back",), True)]
        for text, act, on in buttons:
            w = f.measure(text) + 12
            r = pygame.Rect(bx, by, w, 13)
            self.w.button(c, r, text, on)
            self.hits.append((r, act))
            bx += w + 5

    def draw_name(self, c) -> None:
        f = self.font
        rect = pygame.Rect(36, 140, 330, 80)
        pygame.draw.rect(c, PANEL, rect)
        pygame.draw.rect(c, FAINT, rect, 1)
        f.draw(c, f"NUEVA PARTIDA · RANURA {self.name_slot}", (rect.left + 8, rect.top + 7), ACCENT, 1, SHADOW)
        f.draw(c, "NOMBRE DE LA PARTIDA", (rect.left + 8, rect.top + 22), DIM, 1, SHADOW)
        box = pygame.Rect(rect.left + 8, rect.top + 34, rect.width - 16, 18)
        pygame.draw.rect(c, SHADOW, box)
        pygame.draw.rect(c, ACCENT, box, 1)
        cursor = "_" if int(self.t * 2) % 2 == 0 else ""
        f.draw(c, self.name + cursor, (box.left + 5, box.top + 5), TEXT, 1, SHADOW)
        r = pygame.Rect(rect.left + 8, rect.bottom - 18, 100, 13)
        self.w.button(c, r, "ENTER EMPEZAR", True)
        self.hits.append((r, ("name_ok",)))
        r2 = pygame.Rect(r.right + 6, r.top, 80, 13)
        self.w.button(c, r2, "ESC VOLVER", True)
        self.hits.append((r2, ("back",)))

    def draw_confirm(self, c) -> None:
        f = self.font
        text, _, sel = self.confirm
        veil = pygame.Surface((W, H), pygame.SRCALPHA)
        veil.fill((4, 3, 12, 160))
        c.blit(veil, (0, 0))
        w = max(260, f.measure(text) + 30)
        rect = pygame.Rect(W // 2 - w // 2, H // 2 - 34, w, 68)
        self.w.panel(c, rect, "", BAD)
        f.draw(c, text, (W // 2, rect.top + 14), TEXT, 1, SHADOW, "center")
        for i, (label, act) in enumerate((("NO", ("no",)), ("SÍ", ("yes",)))):
            r = pygame.Rect(W // 2 - 70 + i * 80, rect.bottom - 24, 60, 15)
            self.w.button(c, r, label, True, hot=i == sel)
            if i == sel:
                pygame.draw.rect(c, ACCENT, r.inflate(4, 4), 1)
            self.hits.append((r, act))
