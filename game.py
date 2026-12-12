"""Bucle principal: entrada, simulación a paso fijo, cámara y render."""
from __future__ import annotations

import math

import pygame
from pygame.math import Vector2

import settings as S
from camera import Camera
from controls import Bindings
from economy import MINERALS, Profile
import savegame
import system_map
from system_map import MAP_ZOOM
import storage
from audio import AudioManager
from ship_designs import SHIPS
from gasgiant import damage_rate, layer_at, pressure_at, temperature_at
import items as IT
from inventory_ui import InventoryUI, UpgradeTreeUI
from ui import NavigationUI, SettingsUI, StationUI
import options as opt
import time
from fx import Shake
from belt import Belt
from health import environment_damage, star_heat
from hud import HUD
from input_state import InputState
from player import Player
from renderer import Renderer
from rocks import Predictor
from world import World

AIM_RATE = 1.8                      # rad/s al ajustar la puntería con W/S

ROCK_EVENT_TEXT = {
    "orbit": ("ROCA EN ÓRBITA DE {}", (140, 220, 255)),
    "capture": ("¡CAPTURA GRAVITATORIA! {}", (255, 214, 110)),
    "escape": ("ROCA PERDIDA EN EL ESPACIO", (200, 170, 255)),
    "melt": ("ROCA FUNDIDA EN LA LAVA", (255, 130, 70)),
    "sink": ("ROCA HUNDIDA EN {}", (230, 200, 170)),
    "vapor": ("ROCA VAPORIZADA POR {}", (255, 190, 110)),
}

DEATH_TEXT = {
    "heat": "SOBRECALENTAMIENTO",
    "star": "INCINERADO EN LA FOTOSFERA",
    "lava": "DAÑOS POR LAVA",
    "pressure": "APLASTADO POR LA PRESIÓN",
    "lightning": "ALCANZADO POR UN RAYO",
    "belt": "CHOQUE CON UN ASTEROIDE",
}


# Nivel del bucle de viento según el ambiente del bioma (Etapa 10).
AMBIENT_WIND = {"snow": 0.3, "dust": 0.25, "ember": 0.15, "spore": 0.12, "glow": 0.1, "glint": 0.12}

ROCK_SOUNDS = {
    "shatter": ("impact", 1.0),
    "land": ("impact", 0.35),
    "splash": ("splash", 0.7),
    "melt": ("sizzle", 0.8),
    "vapor": ("sizzle", 0.8),
}


class Game:
    def __init__(self, scale: int | None = None, world: World | None = None, slot: int | None = None,
                 new_name: str | None = None, audio: AudioManager | None = None, menu: bool = False):
        """slot: ranura de partida (saveslots.py); sin ranura se usan profile.json y savegame.json.
        new_name: empezar una partida nueva con ese nombre en la ranura (sin leer lo que hubiera).
        menu: se ha lanzado desde el menú principal (en pausa, M vuelve a él)."""
        pygame.init()
        pygame.display.set_caption(S.TITLE)
        self.options, saved_keys = opt.load()
        if scale is not None:                 # --scale en la línea de órdenes manda sobre el archivo
            self.options.scale = max(1, int(scale))
        self.scale = self.options.scale
        self.window = None
        self._window_mode = None
        self._make_window()
        self.canvas = pygame.Surface((S.CANVAS_W, S.CANVAS_H))
        self.clock = pygame.time.Clock()
        self.hud = HUD()
        self.audio = audio if audio is not None else AudioManager(enabled=S.AUDIO_ENABLED)
        self.slot = slot
        self.from_menu = menu
        self.exit_to_menu = False
        self.station_log: dict = {}      # visitas y ventas por estación
        slot_data = None
        if slot is not None:
            import saveslots
            slot_data = None if new_name is not None else saveslots.read(slot)
            self.slot_meta = (slot_data["meta"] if slot_data else
                              saveslots.new_meta(new_name or f"PARTIDA {slot}"))
            self.playtime = float(self.slot_meta.get("playtime", 0.0))
        else:
            self.slot_meta = {}
            self.playtime = 0.0
        self._step_phase = 0.0
        self.shake = Shake()
        self.ui_age = 1.0
        self.perf = {"sim": 0.0, "render": 0.0, "frame": 0.0}
        self._veil = None
        self._damage_sound = 0.0
        self.bindings = Bindings(saved_keys)
        self.hud.bindings = self.bindings
        if slot is None:
            prof_data = storage.load_json("profile.json")
        else:
            prof_data = slot_data["profile"] if slot_data else {}
        self.profile = Profile.from_dict(prof_data, SHIPS)
        self.profile.update_capacity(SHIPS[self.profile.active_ship].cargo)
        self.ui = None                    # panel modal abierto (estación, inventario, ajustes)
        self.autosave_timer = 30.0

        seed = self.slot_meta.get("seed")
        self.world = world or World(**({"seed": seed} if isinstance(seed, int) else {}), progress=lambda name, i, n: self._loading(f"GENERANDO {name}", i, n * 2))
        self.player = Player()
        self.camera = Camera(S.CANVAS_W, S.CANVAS_H)
        self.renderer = Renderer(self.canvas)
        self.renderer.prepare(self.world, progress=lambda name, i, n: self._loading(f"PINTANDO {name}", n + i, n * 2))

        self.held: set[int] = set()
        self.jump_pressed = False
        self.paused = False
        self.running = True
        self.accumulator = 0.0
        self.fps = 0.0
        self.step_dt = 1.0 / S.PHYSICS_HZ

        # Lanzamiento de rocas
        self.charging = False
        self.charge = 0.0
        self.aim_mouse = True
        self.aim_elev = 0.6               # puntería con teclado: elevación sobre la horizontal
        self.mouse = Vector2(S.CANVAS_W / 2, S.CANVAS_H / 2)
        self.predictor = Predictor()
        self.prediction = None
        self.predict_timer = 0.0
        self.player_path = None
        self.path_timer = 0.0
        self.map_view = False
        self.map_drawn = None
        self.saved_zoom = S.ZOOM_DEFAULT
        self.last_rock_status = ""
        self.region = ""
        self.safe_spot = None             # (planeta, ángulo local) seco para reaparecer
        self.death_timer = 0.0            # >0: secuencia de muerte en curso
        self.heat = 0.0                   # 0..1 calor estelar en la posición del jugador
        self.deaths = 0

        # Nave activa: posada en la plataforma de la estación de inicio.
        if self.world.ships:
            self.ship = self.world.ships[0]
        else:
            self.ship = self.world.add_ship(SHIPS[self.profile.active_ship])
        self.boarded = False
        self.ship_prev = Vector2(self.ship.pos)

        self.apply_options(window=False)
        self.player.spawn_on(self.world.spawn_planet, self.world.spawn_angle)
        self.apply_upgrades()
        game_data = storage.load_json(savegame.FILE) if slot is None else (slot_data or {}).get("game", {})
        self.restored = savegame.restore(self, game_data)
        self._handle_player_events()
        self.camera.snap(self.player.pos + self.player.up * S.CAM_LIFT, self.player.up_angle)
        self.hud.announce("PLANETARY SANDBOX", "EXPLORA EL SISTEMA · SUBE A TU NAVE (E) PARA VIAJAR")
        if self.restored["ship"] or self.restored["player"]:
            self.hud.toast(f"PARTIDA RESTAURADA EN {self.player.planet.name if self.player.planet else self.ship.planet.name}",
                           (180, 200, 255))

    # ------------------------------------------------------------------
    # Ajustes
    # ------------------------------------------------------------------
    def _make_window(self) -> str:
        """(Re)crea la ventana según escala y pantalla completa. Devuelve un aviso si falla."""
        o = self.options
        mode = (o.scale, o.fullscreen)
        if mode == self._window_mode and self.window is not None:
            return ""
        import display
        self.window, warn = display.make_window(o)
        self.scale = o.scale
        self._window_mode = (o.scale, o.fullscreen)
        return warn

    def apply_options(self, window: bool = True) -> str:
        """Aplica self.options al juego en marcha. Devuelve un aviso (vacío si todo fue bien)."""
        o = self.options
        o.clamp()
        warn = self._make_window() if window else ""
        self.renderer.gas.quality = o.gas_fx
        b = self.world.belt
        rocks, dust = opt.BELT_LEVELS[o.belt_density]
        if b is not None and (b.n_gravel != rocks or len(b.dust_r) != dust):
            nb = Belt(b.inner, b.outer, b.seed, rocks=rocks, dust=dust, clear=b.clear)
            nb.broken[:] = b.broken               # las rocas rotas siguen rotas
            nb.hits = b.hits
            self.world.belt = nb
        self.audio.set_volumes(0.0 if o.mute else o.master, o.sfx, o.music)
        self.camera.rotate_with_player = o.camera_rotate
        self.hud.show_help = o.show_help
        self.hud.show_fps = o.show_fps
        self.hud.show_perf = o.perf_overlay
        self.renderer.shadows_on = o.shadows
        self.renderer.ambient.level = o.ambient
        self.renderer.planets.wind = o.ambient > 0
        self.shake.enabled = o.screen_shake
        if not o.screen_shake:
            self.shake.trauma = 0.0
        return warn

    def toggle_fullscreen(self) -> None:
        self.options.fullscreen = not self.options.fullscreen
        warn = self.apply_options(window=True)
        self.save_options()
        self.hud.toast(warn or ("PANTALLA COMPLETA" if self.options.fullscreen else "MODO VENTANA"), (180, 200, 255))

    def save_options(self) -> bool:
        return opt.save(self.options, self.bindings)

    def open_settings(self) -> None:
        self.open_ui(SettingsUI(self))

    def _loading(self, text: str, i: int, n: int) -> None:
        """Pantalla de carga mientras se generan y pintan los mundos."""
        pygame.event.pump()
        c = self.canvas
        c.fill(S.SPACE_COLOR)
        f = self.hud.font
        W, H = c.get_size()
        f.draw(c, "PLANETARY SANDBOX", (W // 2, H // 2 - 40), (226, 222, 236), 2, (8, 6, 16), "center")
        f.draw(c, text, (W // 2, H // 2), (128, 122, 156), 1, (8, 6, 16), "center")
        w = 220
        pygame.draw.rect(c, (70, 64, 96), (W // 2 - w // 2, H // 2 + 14, w, 5), 1)
        pygame.draw.rect(c, (255, 196, 80), (W // 2 - w // 2 + 1, H // 2 + 15, int((w - 2) * (i + 1) / max(1, n)), 3))
        pygame.transform.scale(c, self.window.get_size(), self.window)
        pygame.display.flip()

    # ------------------------------------------------------------------
    # Entrada
    # ------------------------------------------------------------------
    def handle_event(self, e: pygame.event.Event) -> None:
        if e.type == pygame.QUIT:
            self.running = False
            return
        if self.ui is not None and e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN, pygame.MOUSEWHEEL,
                                              pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION):
            self.held.discard(getattr(e, "key", None))
            self.ui.handle_event(e)
            if self.ui.closed:
                self.close_ui()
            return
        if e.type == pygame.QUIT:
            self.running = False
        elif e.type == pygame.KEYDOWN:
            self.held.add(e.key)
            act = self.bindings.action_for(e.key)
            if e.key == pygame.K_ESCAPE:
                self.paused = not self.paused
                self.charging = False
            elif e.key == pygame.K_F11:
                self.toggle_fullscreen()
            elif self.paused and e.key == pygame.K_q:
                self.running = False
            elif self.paused and e.key == pygame.K_m and self.from_menu:
                self.exit_to_menu = True
                self.running = False
            elif self.paused and e.key == pygame.K_s:
                self.open_settings()
            elif act == "respawn":
                self.respawn()
                self.paused = False
            elif act == "camera":
                self.camera.rotate_with_player = not self.camera.rotate_with_player
                self.options.camera_rotate = self.camera.rotate_with_player
                self.hud.toast("CÁMARA " + ("ROTATIVA" if self.camera.rotate_with_player else "FIJA (NORTE ARRIBA)"),
                               (180, 200, 255))
            elif self.paused:
                pass
            elif act == "jump":
                self.jump_pressed = True
            elif act == "throw":
                self.start_charge(mouse=False)
            elif act == "interact":
                # E es contextual: si no hay nada con lo que interactuar, abre el inventario.
                if self.interact() is None:
                    self.open_ui(InventoryUI(self))
            elif act == "inventory":
                self.open_ui(InventoryUI(self))
            elif act is not None and act.startswith("hotbar"):
                self.select_hotbar(int(act[-1]) - 1)
            elif act == "use_item":
                self.use_item(self.profile.slots.selected_item)
            elif act == "upgrades":
                self.open_ui(UpgradeTreeUI(self))
            elif act == "summon":
                self.summon_ship()
            elif act == "fields":
                self.renderer.show_fields = not self.renderer.show_fields
            elif act == "orbits":
                self.renderer.show_orbits = not self.renderer.show_orbits
                self.hud.toast("VISTA ORBITAL " + ("ACTIVADA" if self.renderer.show_orbits else "DESACTIVADA"),
                               (140, 220, 255))
            elif act == "map":
                if self.boarded and self.ship.landed:
                    self.open_ui(NavigationUI(self))
                else:
                    self.toggle_map()
            elif act == "perf":
                self.options.perf_overlay = not self.options.perf_overlay
                self.hud.show_perf = self.options.perf_overlay
            elif act == "help":
                self.hud.show_help = not self.hud.show_help
                self.options.show_help = self.hud.show_help
            elif act == "zoom_in":
                self.camera.zoom_by(1)
            elif act == "zoom_out":
                self.camera.zoom_by(-1)
            elif act == "zoom_reset":
                self.camera.reset_view()
        elif e.type == pygame.KEYUP:
            self.held.discard(e.key)
            if self.bindings.matches("throw", e.key) and self.charging and not self.aim_mouse:
                self.release_throw()
        elif e.type == pygame.MOUSEWHEEL:
            self.camera.zoom_by(e.y)
        elif e.type == pygame.MOUSEBUTTONDOWN:
            self.mouse = Vector2(e.pos) / self.scale
            if e.button == 1 and not self.paused:
                self.start_charge(mouse=True)
            elif e.button == 3:
                self.camera.dragging = True
            elif e.button == 2:
                self.camera.reset_view()
        elif e.type == pygame.MOUSEBUTTONUP:
            self.mouse = Vector2(e.pos) / self.scale
            if e.button == 1 and self.charging and self.aim_mouse:
                self.release_throw()
            elif e.button == 3:
                self.camera.dragging = False
        elif e.type == pygame.MOUSEMOTION:
            self.mouse = Vector2(e.pos) / self.scale
            if self.camera.dragging:
                self.camera.drag(Vector2(e.rel) / self.scale)
        elif e.type in (pygame.WINDOWFOCUSLOST,):
            self.held.clear()
            self.camera.dragging = False
            self.charging = False

    def build_input(self) -> InputState:
        b, h = self.bindings, self.held
        inp = InputState(
            left=b.held("left", h),
            right=b.held("right", h),
            jump_held=b.held("jump", h),
            jump_pressed=self.jump_pressed,
            sprint=b.held("sprint", h),
            reel=int(b.held("cable_out", h)) - int(b.held("cable_in", h)),
        )
        self.jump_pressed = False
        return inp

    # ------------------------------------------------------------------
    # Interacción (E): cable de carga
    # ------------------------------------------------------------------
    def nearest_charger(self):
        p = self.player
        best, best_d = None, S.CHARGE_REACH
        for ch in self.world.chargers:
            if p.planet is not None and ch.planet is not p.planet:
                continue
            d = (ch.socket_pos() - p.body_center).length()
            if d < best_d:
                best, best_d = ch, d
        return best

    def nearest_terminal(self):
        p = self.player
        for st in self.world.stations:
            if (p.planet is st.planet or p.planet is None) and st.near_terminal(p.body_center, S.STATION_REACH):
                return st
        return None

    def open_ui(self, panel) -> None:
        st = getattr(panel, "station", None)
        if isinstance(panel, StationUI) and st is not None:
            log = self.station_log.setdefault(st.name, {"visits": 0, "sold": 0})
            log["visits"] += 1
        self.camera.dragging = False
        self.ui = panel
        self.ui_age = 0.0
        self.sfx("ui_open")
        self.held.clear()
        self.charging = False

    def close_ui(self) -> None:
        self.ui = None
        self.sfx("ui_close")
        if self.ship.docked is not None:
            self.ship.docked = None
            self.hud.toast("DESATRACADO", (140, 220, 255))
        self.held.clear()
        self.save_profile()

    def interact(self) -> str | None:
        """Acción contextual. Devuelve qué se ha hecho (útil para pruebas)."""
        p = self.player
        if self.boarded:
            if self.ship.landed:
                self.disembark()
                return "disembark"
            if self.ship.diving:
                sky = self.nearest_sky_station()
                if sky is not None:
                    self.dock(sky)
                    return "dock"
                self.open_ui(NavigationUI(self))
                return "navigate"
            return None
        st = self.nearest_terminal()
        if st is not None and p.grounded:
            self.open_ui(StationUI(self, st))
            return "station"
        if self.near_ship():
            self.board()
            return "board"
        if p.tether.connected:
            self._unplug()
            self.hud.toast("CABLE DESCONECTADO · RECOGIENDO", (180, 200, 255))
            self.sfx("unplug", p.pos)
            return "unplug"
        ch = self.nearest_charger()
        if ch is not None:
            p.tether.connect(ch, p)
            ch.in_use = True
            self.world.particles.burst(ch.socket_pos(), ch.normal(), 8, 40, (120, 255, 200), spread=1.2, life=0.3)
            self.hud.toast(f"{p.tether.stats.name} CONECTADO · ESTABLECIENDO CARGA", (120, 255, 180))
            self.sfx("plug", ch.socket_pos())
            return "plug"
        return None

    def _unplug(self) -> None:
        p = self.player
        if p.tether.socket is not None:
            p.tether.socket.in_use = False
        p.tether.disconnect("manual")
        p.tether.pop_events()                 # desconexión pedida: sin aviso de "se ha soltado"
        for ch in self.world.chargers:
            ch.in_use = False

    # ------------------------------------------------------------------
    # Barra rápida, objetos y mejoras (etapa 16)
    # ------------------------------------------------------------------
    def select_hotbar(self, i: int) -> None:
        sl = self.profile.slots
        if sl.select(i):
            self.sfx("ui_move")
        self.hud.hotbar_t = 1.6

    def use_item(self, key, from_panel=None) -> str:
        """Usa un objeto (el activo de la barra o el elegido en el inventario)."""
        res = IT.use(self, key)
        msgs = {"cell": (f"+{int(IT.CELL_ENERGY)} DE BATERÍA · QUEDAN {self.profile.cells} CELDAS", (120, 255, 170)),
                "full": ("LA BATERÍA YA ESTÁ LLENA", (180, 200, 255)),
                "empty": ("NO TE QUEDAN CELDAS", (255, 120, 120)),
                "mineral": ("LOS MINERALES SE VENDEN EN LAS ESTACIONES O SE GASTAN EN MEJORAS", (180, 200, 255)),
                "none": ("HUECO VACÍO", (128, 122, 156))}
        if res == "upgrades":
            self.open_ui(UpgradeTreeUI(self, back=from_panel, branch="robot"))
            return res
        text, col = msgs[res]
        if from_panel is not None:
            from ui import BAD, GOOD
            from_panel.say(text, GOOD if res == "cell" else (BAD if res == "empty" else col))
        else:
            self.hud.toast(text, col)
        if res == "cell":
            self.sfx("charge_ready")
            self.profile.slots.sync(self.profile)
            self.save_profile()
        elif res == "empty":
            self.sfx("error")
        return res

    def on_upgrade(self, key: str) -> None:
        self.apply_upgrades()
        self.save_profile()

    def apply_upgrades(self) -> None:
        """Aplica al robot y al cable las mejoras compradas (upgrades.py)."""
        from upgrades import cable_stats, robot_stats
        lv = self.profile.upgrades
        p = self.player
        p.tether.set_stats(cable_stats(lv))
        rs = robot_stats(lv)
        frac = p.battery.fraction
        p.battery.capacity = rs.battery
        p.battery.charge = frac * rs.battery
        p.drain_mult = rs.drain_mult
        for cause in ("heat", "pressure", "lightning", "lava"):
            p.health.resistances[cause] = rs.resistance

    def cable_info(self) -> dict | None:
        """Estado del cable para el HUD (None si está recogido)."""
        p = self.player
        t = p.tether
        if self.boarded or (t.planet is None and not t.connected):
            return None
        b = p.battery
        eta = (b.capacity - b.charge) / t.rate if t.rate > 0 else None
        return {"phase": t.phase, "name": t.stats.name, "deployed": t.deployed, "max": t.max_length,
                "stored": t.stored, "slack": t.slack, "rate": t.rate, "eta": eta,
                "progress": t.connect_progress(), "tension": t.tension, "at_limit": t.at_limit,
                "full": b.fraction >= 0.999, "t": self.world.time}

    def _cable_feedback(self, dt: float, before) -> None:
        """Sonidos del cable: carrete, conexión establecida, tensión y batería llena."""
        p = self.player
        t = p.tether
        dep0, phase0, frac0 = before
        self._reel_click = getattr(self, "_reel_click", 0.0) + abs(t.deployed - dep0)
        if self._reel_click > 6.0:
            self._reel_click = 0.0
            self.sfx("reel", p.pos, 0.35)
        if phase0 == "connecting" and t.phase == "charging":
            self.sfx("charge_ready", p.pos)
            self.hud.toast(f"CARGANDO · {t.rate:.1f} ENERGÍA/S", (120, 255, 180))
        self._tension_beep = getattr(self, "_tension_beep", 0.0) - dt
        if t.connected and t.tension > 0.3 and self._tension_beep <= 0.0:
            self._tension_beep = 0.35
            self.sfx("tension", p.pos, 0.4 + 0.5 * t.tension)
        if t.connected and frac0 < 0.999 <= p.battery.fraction:
            self.sfx("charge_full", p.pos)
            self.hud.toast("BATERÍA AL 100 %", (120, 255, 180))

    def interaction_prompt(self) -> str:
        p = self.player
        key = self.bindings.label("interact")
        if self.boarded:
            if self.ship.landed:
                return f"{key} BAJAR · {self.bindings.label('map')} NAVEGACIÓN"
            if self.ship.diving:
                sky = self.nearest_sky_station()
                if sky is not None:
                    return f"{key} ATRACAR EN {sky.name}"
                b = self.bindings
                return (f"{b.label('aim_down', True)}/{b.label('aim_up', True)} DESCENDER/ASCENDER · "
                        f"{b.label('left', True)}/{b.label('right', True)} DESPLAZARSE · {key} SALIR DEL DESCENSO")
            return ""
        st = self.nearest_terminal()
        if st is not None and p.grounded:
            return f"{key} TERMINAL DE {st.name}"
        if self.near_ship():
            return f"{key} SUBIR A {self.ship.design.name}"
        if p.tether.connected:
            return f"{key} DESCONECTAR CABLE"
        if self.nearest_charger() is not None:
            return f"{key} CONECTAR CABLE DE CARGA"
        return ""

    # ------------------------------------------------------------------
    # Nave
    # ------------------------------------------------------------------
    def near_ship(self) -> bool:
        p, sh = self.player, self.ship
        return (sh.landed and p.grounded and p.planet is sh.planet
                and (sh.door_pos() - p.body_center).length() < S.SHIP_BOARD_REACH)

    def board(self) -> None:
        self._unplug()
        self.player.tether.stow()             # el carrete recoge todo al subir
        self.charging = False
        self.boarded = True
        self.ship_prev = Vector2(self.ship.pos)
        self.hud.toast("A BORDO DE " + self.ship.design.name, (140, 220, 255))
        self.open_ui(NavigationUI(self))

    def disembark(self) -> None:
        sh = self.ship
        self.boarded = False
        planet = sh.planet
        # Bajar junto a la puerta, del lado de popa.
        off = -sh.facing * (sh.design.length * 0.55 + 6) / max(planet.radius, 1.0)
        ang = self.world.dry_angle_near(planet, sh.angle + off, 0.2)
        self.player.spawn_on(planet, ang)
        self.safe_spot = (planet, ang)
        self.camera.snap(self.player.pos + self.player.up * S.CAM_LIFT, self.player.up_angle)
        self.hud.toast("DESEMBARCO EN " + planet.name, (180, 200, 255))

    def launch_ship(self, dest, station=None) -> str:
        """Ordena a la nave despegar hacia 'dest' (con el jugador a bordo)."""
        res = self.ship.start_trip(self.world, dest, station)
        if res == "ok":
            self.boarded = True
            if self.map_view:
                self.toggle_map()
            self.hud.toast(f"RUMBO A {dest.name} · COMBUSTIBLE {self.ship.trip_cost:.0f}", (255, 214, 110))
        return res

    def summon_ship(self) -> str:
        """Llama a la nave (piloto automático gratuito) al planeta donde está el jugador."""
        p, sh = self.player, self.ship
        if self.boarded:
            return "boarded"
        if not sh.landed:
            self.hud.toast("LA NAVE YA ESTÁ EN VUELO", (255, 170, 120))
            return "busy"
        if not p.grounded or p.planet is None or not self.world.can_land(p.planet):
            self.hud.toast("NECESITAS SUELO FIRME PARA LLAMAR A LA NAVE", (255, 170, 120))
            return "ground"
        if sh.planet is p.planet:
            self.hud.toast(f"{sh.design.name} YA ESTÁ EN {p.planet.name}", (180, 200, 255))
            return "same"
        side = 70.0 / max(p.planet.radius, 1.0)
        res = sh.start_trip(self.world, p.planet, None, free=True, site_angle=p.local_angle + side)
        if res == "ok":
            self.hud.toast(f"{sh.design.name} EN CAMINO (PILOTO AUTOMÁTICO)", (140, 220, 255))
        return res

    def nearest_sky_station(self):
        sh = self.ship
        if not sh.diving:
            return None
        for sky in self.world.sky_stations:
            if sky.planet is sh.planet and sky.near(sh.pos, S.SKY_DOCK_REACH, self.world.time):
                return sky
        return None

    def dock(self, sky) -> None:
        """Atraca en una estación flotante: reposta y abre su terminal comercial."""
        sh = self.ship
        sh.docked = sky
        sh.angle = sky.angle
        sh.fuel = sh.design.fuel
        self.sfx("dock", sh.pos)
        self.hud.toast(f"ATRACADO EN {sky.name} · DEPÓSITO LLENO", (140, 220, 255))
        self.open_ui(StationUI(self, sky))

    def dive_status(self) -> dict | None:
        """Datos del entorno en el gigante gaseoso (a bordo o a pie) para el HUD."""
        if self.boarded and self.ship.diving:
            body, depth, rating = self.ship.planet, self.ship.depth, self.ship.design.depth_rating
        elif not self.boarded and self.player.in_gas is not None:
            body = self.player.in_gas
            depth = body.radius - (self.player.pos - body.center).length()
            rating = S.SUIT_DEPTH_RATING
        else:
            return None
        ly = layer_at(depth)
        gi = self.world.interiors.get(body.name)
        storm = gi is not None and gi.storm_at(body.local_angle_of(self.player.pos), depth) is not None
        return {"body": body.name, "layer": ly.name, "depth": depth, "rating": rating,
                "pressure": pressure_at(depth), "temperature": temperature_at(depth),
                "crush": S.GAS_CRUSH_DEPTH, "storm": storm, "danger": damage_rate(depth, rating) > 0}

    def rescue_ship(self) -> None:
        """La nave vuelve (remolcada) al último lugar donde se posó."""
        sh = self.ship
        planet, ang = sh.home
        sh.state = "landed"
        sh.planet, sh.angle = planet, ang
        sh.depth = 0.0
        sh.docked = None
        sh.target = None
        sh.alt = sh.ride_height
        sh.gear = 1.0
        sh.thrust = 0.0
        sh._place_landed()
        self.ship_prev = Vector2(sh.pos)

    def _update_dive(self, dt: float) -> None:
        """A bordo durante un descenso atmosférico: presión, rayos y HELIO-3."""
        sh, w = self.ship, self.world
        gi = w.interiors.get(sh.planet.name)
        dps = damage_rate(sh.depth, sh.design.depth_rating)
        cause = "pressure"
        if gi is not None:
            strike = gi.strike_damage(sh.pos)
            if strike > 0:
                dps += strike / dt
                cause = "lightning" if strike / dt > dps * 0.5 else cause
                self.hud.toast("¡IMPACTO DE RAYO!", (255, 240, 160))
                self.sfx("damage", sh.pos)
                self.shake.add(0.45)
                w.particles.burst(sh.pos, sh.up, 18, 120, (255, 250, 200), spread=math.pi, life=0.3)
            got = gi.collect(sh.pos, S.GAS_POCKET_REACH)
            if got:
                self._collect_helium(got, sh.pos)
        self._update_health(dt, override=(dps, cause))

    def _collect_helium(self, units: int, where) -> None:
        inv = self.profile.inventory
        added = inv.add("HELIO-3", units)
        self.world.particles.burst(where, Vector2(0, -1), 14, 60, (255, 214, 110), spread=math.pi, life=0.5)
        if added:
            self.profile.collected += added
            self.hud.toast(f"+{added} HELIO-3", (255, 214, 110))
            self.sfx("helium", where)
        else:
            self.sfx("error")
            self.hud.toast("BODEGA LLENA · VENDE EN UNA ESTACIÓN", (255, 170, 120))

    def _update_ship(self, dt: float) -> None:
        w, sh = self.world, self.ship
        self.ship_prev = Vector2(sh.pos)
        if sh.diving and self.boarded and self.death_timer <= 0.0:
            b, h = self.bindings, self.held
            sh.dive_input = (float(b.held("right", h)) - float(b.held("left", h)),
                             float(b.held("aim_down", h)) - float(b.held("aim_up", h)))
        else:
            sh.dive_input = (0.0, 0.0)
        sh.update(dt, w)
        if sh.flying and sh.thrust > 0.05 and w.time % 0.05 < dt:
            back = -sh.forward
            w.particles.burst(sh.pos + back * sh.design.length * 0.5, back, 2, 90 * sh.thrust,
                              (255, 190, 110), spread=0.25, life=0.35, fade_color=(60, 40, 60))
        for ev, body in sh.pop_events():
            if ev == "takeoff":
                self.sfx("takeoff", sh.pos)
                if self.boarded or (sh.pos - self.player.pos).length() < 300:
                    self.shake.add(0.3)
                n = body.radial(sh.angle)
                w.particles.burst(body.surface_point(sh.angle), n, 24, 80, body.biome.atmosphere,
                                  spread=1.4, life=0.8, fade_color=(40, 40, 50))
            elif ev == "belt_hit":
                rock, speed, rad = body
                self._belt_burst(rock, sh.pos, speed, rad)
                if self.boarded:
                    self.player.health.damage(speed * S.BELT_HIT_DAMAGE, "belt")
                    self.shake.add(min(0.7, 0.25 + speed / 900))
                    self.hud.toast("¡IMPACTO CON UN ASTEROIDE!", (255, 160, 120))
            elif ev == "cruise":
                if self.boarded:
                    self.hud.toast("PILOTO AUTOMÁTICO · CRUCERO", (140, 220, 255))
            elif ev == "dive":
                self.sfx("swim", sh.pos, 0.6)
                if self.boarded:
                    self.hud.announce(body.name, "DESCENSO ATMOSFÉRICO · SIN SUPERFICIE")
                    w.visited.add(body.name)
            elif ev == "approach":
                self.sfx("landing", sh.pos)
                if self.boarded:
                    self.hud.toast("APROXIMACIÓN A " + body.name, (255, 214, 110))
            elif ev == "landed":
                self.sfx("land", sh.pos)
                if self.boarded or (sh.pos - self.player.pos).length() < 300:
                    self.shake.add(0.25)
                n = body.radial(sh.angle)
                w.particles.burst(body.surface_point(sh.angle), n, 30, 70, body.biome.atmosphere,
                                  spread=1.5, life=0.9, fade_color=(40, 40, 50))
                if self.boarded:
                    self.hud.announce(body.name, "ATERRIZAJE COMPLETADO")
                    self.disembark()
                else:
                    self.hud.toast(f"{sh.design.name} HA ATERRIZADO EN {body.name}", (140, 220, 255))
        if self.boarded:
            p = self.player
            p.prev_pos = Vector2(self.ship_prev)
            p.pos = Vector2(sh.pos)
            p.vel = Vector2(sh.vel)

    # ------------------------------------------------------------------
    # Economía
    # ------------------------------------------------------------------
    def save_profile(self) -> bool:
        """Guarda el perfil y el estado de la partida (nave, robot, descubrimientos)."""
        if self.slot is not None:
            import saveslots
            return saveslots.write(self.slot, saveslots.build(self))
        ok = storage.save_json("profile.json", self.profile.to_dict())
        return storage.save_json(savegame.FILE, savegame.snapshot(self)) and ok

    def on_trade(self, kind: str, amount: int) -> None:
        st = getattr(self.ui, "station", None)
        if kind == "sell" and st is not None:
            self.station_log.setdefault(st.name, {"visits": 0, "sold": 0})["sold"] += int(amount)
        if kind in ("sell", "buy"):
            self.sfx(kind)
            self.save_profile()

    def on_active_ship_changed(self, station=None) -> None:
        self.profile.update_capacity(SHIPS[self.profile.active_ship].cargo)
        design = SHIPS[self.profile.active_ship]
        if design is not self.ship.design and self.boarded:
            # A bordo (estación flotante): se cambia de nave en el mismo sitio.
            self.ship.design = design
            self.ship.fuel = design.fuel
        elif design is not self.ship.design and not self.boarded:
            # La nave elegida espera en la plataforma de la estación (la anterior queda en el hangar).
            if station is not None:
                self.ship = self.world.add_ship(design, station.planet, station.pad_angle)
            else:
                sh = self.ship
                self.ship = self.world.add_ship(design, sh.planet, sh.angle) if sh.landed else self.ship
        self.save_profile()

    def toggle_map(self) -> None:
        self.map_view = not self.map_view
        if self.map_view:
            self.saved_zoom = self.camera.base_zoom
            self.camera.base_zoom = MAP_ZOOM
        else:
            self.camera.base_zoom = self.saved_zoom
            self.camera.pan = Vector2()
        self.hud.toast("VISTA DE MAPA · ALEJA CON LA RUEDA PARA VER EL SISTEMA" if self.map_view else "VISTA CERCANA",
                       (180, 200, 255))

    def map_fit_zoom(self) -> float:
        return system_map.fit_zoom(self.world, S.CANVAS_W, S.CANVAS_H)

    def map_blend(self) -> float:
        """0: mapa del entorno; 1: sistema entero (según el zoom pedido)."""
        if not self.map_view:
            return 0.0
        # Con el zoom real (no el pedido): el centro se desplaza al ritmo del alejamiento.
        return system_map.blend(self.camera.zoom, self.map_fit_zoom())

    def _map_target(self, pos, ang, vel):
        """En la vista de mapa, al alejarse el centro pasa al Sol y la rotación a 0."""
        if not self.map_view:
            return pos, ang, vel
        fit = self.map_fit_zoom()
        if self.camera.base_zoom < fit * 0.85:
            self.camera.base_zoom = fit * 0.85
        f = self.map_blend()
        return system_map.camera_target(pos, ang, vel, system_map.system_center(self.world), f)

    # ------------------------------------------------------------------
    # Lanzamiento de rocas
    # ------------------------------------------------------------------
    def start_charge(self, mouse: bool) -> None:
        if self.boarded:
            return
        self.charging = True
        self.charge = 0.0
        self.aim_mouse = mouse
        self.predict_timer = 0.0

    def hand_position(self) -> Vector2:
        p = self.player
        return p.pos + p.up * (S.PLAYER_HEIGHT * 0.62) + p.right * (p.facing * 2.5)

    def aim_direction(self) -> Vector2:
        p = self.player
        if self.aim_mouse:
            hand = self.camera.world_to_screen(self.hand_position())
            d = self.camera.screen_vec_to_world(self.mouse - hand)
            if d.length_squared() > 1e-6:
                d = d.normalize()
                side = d.dot(p.right)
                if abs(side) > 0.05:
                    p.facing = 1 if side > 0 else -1
                return d
        e = self.aim_elev
        return p.right * (p.facing * math.cos(e)) + p.up * math.sin(e)

    def throw_speed(self) -> float:
        k = min(1.0, self.charge / S.THROW_CHARGE_TIME)
        return S.THROW_MIN_SPEED + (S.THROW_MAX_SPEED - S.THROW_MIN_SPEED) * k

    def throw_state(self) -> tuple[Vector2, Vector2]:
        """Origen y velocidad inicial de la roca: velocidad del jugador + fuerza del lanzamiento."""
        d = self.aim_direction()
        origin = self.hand_position() + d * 3.0
        planet = self.player.planet
        if planet is not None and planet.contains(origin):
            origin = planet.surface_point(planet.local_angle_of(origin), 2.0)
        return origin, self.player.vel + d * self.throw_speed()

    def release_throw(self) -> int:
        self.charging = False
        origin, vel = self.throw_state()
        k = self.world.throw_rock(origin, vel)
        self.prediction = None
        self.player.squash = 0.86
        self.sfx("throw", origin)
        self.world.particles.burst(origin, (vel - self.player.vel).normalize(), 5, 40, (200, 190, 170),
                                   spread=0.5, life=0.25)
        return k

    # ------------------------------------------------------------------
    # Simulación
    # ------------------------------------------------------------------
    def respawn(self) -> None:
        if self.safe_spot is not None:
            planet, ang = self.safe_spot
        else:
            planet = self.player.last_planet or self.world.spawn_planet
            ang = self.world.dry_angle_near(planet, -math.pi / 2 - planet.spin_angle)
        if self.boarded:
            # Muerte a bordo (p. ej. aplastado en un gigante gaseoso): la nave se remolca.
            self.boarded = False
            self.rescue_ship()
            self.hud.toast(f"{self.ship.design.name} REMOLCADA A {self.ship.planet.name}", (140, 220, 255))
        self._unplug()
        self.player.spawn_on(planet, ang)
        self.charging = False
        self.hud.toast("DE VUELTA EN " + planet.name, (180, 200, 255))
        self.sfx("respawn")

    def step(self, dt: float, inp: InputState) -> None:
        w = self.world
        if self.death_timer > 0.0:
            inp = InputState()        # sin control durante la secuencia de muerte
        w.update(dt)
        self._update_ship(dt)
        self._thunder()
        if self.boarded:
            self.heat = star_heat(w, self.player.pos)
            self._handle_world_events()
            if self.ship.diving:
                self._update_dive(dt)
            return
        self.player.reel = getattr(inp, "reel", 0)
        before = (self.player.tether.deployed, self.player.tether.phase, self.player.battery.fraction)
        self.player.update(dt, inp, w)
        p = self.player
        self._cable_feedback(dt, before)
        self._belt_player(p)
        for g in w.geysers:
            if g.try_trigger(p):
                self.sfx("geyser", g.base())
                w.particles.burst(g.base(), g.normal(), 26, 180, g.planet.biome.atmosphere,
                                  spread=0.35, life=0.7, fade_color=(30, 30, 50))
                if hasattr(g, "target"):
                    self.hud.toast("LANZADERA HACIA " + g.target.name, (255, 214, 110))
                else:
                    self.hud.toast("¡GÉISER!", g.planet.biome.atmosphere)
        center = p.body_center
        for s in w.shards:
            if not s.collected and (s.position(w.time) - center).length() < s.PICK_RADIUS:
                s.collected = True
                self.sfx("shard")
                w.particles.burst(s.position(w.time), p.up, 18, 90, (255, 214, 110),
                                  spread=math.pi, life=0.6, fade_color=(120, 60, 20))
                got, total = w.shards_collected, w.shards_total
                self.hud.toast(f"FRAGMENTO ESTELAR {got}/{total}")
                if got == total:
                    self.hud.announce("¡SISTEMA COMPLETADO!", "HAS REUNIDO TODOS LOS FRAGMENTOS")
        self._explore(p)
        self._footsteps(p)
        self._handle_player_events()
        self._handle_world_events()
        self._update_health(dt)

        if self.charging:
            self.charge += dt
            if not self.aim_mouse:
                up = self.bindings.held("aim_up", self.held)
                down = self.bindings.held("aim_down", self.held)
                self.aim_elev = max(-1.2, min(math.pi - 0.2, self.aim_elev + (up - down) * AIM_RATE * dt))

        if p.in_gas is not None:
            gi = w.interiors.get(p.in_gas.name)
            if gi is not None:
                strike = gi.strike_damage(p.body_center)
                if strike > 0:
                    p.health.damage(strike, "lightning")
                    self.sfx("damage", p.pos)
                    self.shake.add(0.45)
                    self.hud.toast("¡IMPACTO DE RAYO!", (255, 240, 160))
                got = gi.collect(p.body_center, S.GAS_POCKET_REACH)
                if got:
                    self._collect_helium(got, p.body_center)
        elif not p.grounded and self.death_timer <= 0.0:
            near = min(pl.surface_distance(p.pos) for pl in w.planets)
            if near > S.RESPAWN_DISTANCE_FAR or p.air_time > S.RESPAWN_AIR_TIME:
                self.respawn()

    def _update_health(self, dt: float, override=None) -> None:
        """Peligros ambientales, regeneración, muerte y reaparición.

        'override' = (dps, causa) sustituye a los peligros del entorno (a bordo)."""
        p = self.player
        h = p.health
        self.heat = star_heat(self.world, p.pos)
        if self.death_timer > 0.0:
            self.death_timer -= dt
            if self.death_timer <= 0.0:
                self.death_timer = 0.0
                self.respawn()
                h.revive()
            return
        dps, cause = override if override is not None else environment_damage(self.world, p)
        if dps > 0.0:
            h.damage(dps * dt, cause)
            self._damage_sound -= dt
            if self._damage_sound <= 0.0:
                self._damage_sound = 0.6
                self.sfx("damage", None, 0.55)
        else:
            self._damage_sound = 0.0
        h.update(dt)
        if h.dead:
            self.die(h.last_cause)

    def die(self, cause: str) -> None:
        """Inicia la secuencia de muerte: se reaparece en el último lugar seguro sin perder nada."""
        if self.death_timer > 0.0:
            return
        p = self.player
        p.health.kill(cause)
        self.death_timer = S.DEATH_DELAY
        self.deaths += 1
        self.charging = False
        self.sfx("death")
        self.shake.add(0.5)
        self.world.particles.burst(p.body_center, p.up, 30, 140, (255, 150, 90), spread=math.pi,
                                   life=0.9, fade_color=(60, 20, 20))
        self.hud.announce("SISTEMAS CRÍTICOS", DEATH_TEXT.get(cause, "UNIDAD DESTRUIDA") + " · REINICIANDO")

    def _explore(self, p) -> None:
        """Yacimientos de mineral, hitos y regiones."""
        planet = p.planet or p.gravity.dominant
        if planet is None:
            return
        if p.planet is not None and planet.large is None:
            self.region = planet.biome.subtitle
        la = planet.local_angle_of(p.pos)
        r_surf = planet.height_at(la)
        alt = (p.pos - planet.center).length() - r_surf
        if planet.resources and alt < 16:
            for res in planet.resources:
                if res.collected:
                    continue
                da = abs((res.angle - la + math.pi) % math.tau - math.pi) * r_surf
                if da < S.RESOURCE_PICK_RADIUS:
                    self.collect(planet, res)
        if planet.large is None:
            return
        if p.planet is not None:
            reg = planet.region_name_at(p.local_angle)
            if reg != self.region:
                self.region = reg
            if not p.in_water:
                self.safe_spot = (planet, p.local_angle)
        for lm in planet.large.landmarks:
            if lm.discovered:
                continue
            da = abs((lm.angle - la + math.pi) % math.tau - math.pi) * r_surf
            if da < S.DISCOVERY_RADIUS and alt < 200:
                lm.discovered = True
                self.world.discovered.add(lm.name)
                n, tot = len(self.world.discovered), self.world.landmarks_total
                self.sfx("discover")
                self.hud.announce(lm.name, f"HITO DESCUBIERTO EN {planet.name} · {n}/{tot}")

    # ------------------------------------------------------------------
    # Audio
    # ------------------------------------------------------------------
    def sfx(self, name: str, where=None, volume: float = 1.0) -> bool:
        """Efecto de sonido; 'where' (mundo) da la panorámica y atenúa con la distancia."""
        pan = 0.5
        if where is not None:
            s = self.camera.world_to_screen(Vector2(where))
            pan = 0.5 + max(-0.4, min(0.4, (s.x / S.CANVAS_W - 0.5) * 0.8))
            off = max(0.0, (s - Vector2(S.CANVAS_W / 2, S.CANVAS_H / 2)).length() - S.CANVAS_W * 0.6)
            volume *= max(0.0, 1.0 - off / S.CANVAS_W)
            if volume <= 0.02:
                return False
        return self.audio.play(name, volume, pan)

    def _footsteps(self, p) -> None:
        """Pasos sincronizados con el ciclo de la animación del robot."""
        ph = p.rig.phase
        walking = p.grounded and p.planet is not None and p.vel.length() > 12 and not p.in_water
        if walking:
            prev = self._step_phase
            for k, edge in enumerate((0.0, 0.5)):
                if (prev - edge) % 1.0 > (ph - edge) % 1.0:
                    self.sfx("step%d" % k, p.pos, 0.55)
                    self._step_dust(p, k)
        self._step_phase = ph

    def _step_dust(self, p, k: int) -> None:
        """Polvo del suelo al apoyar el pie (más al correr); color de la corteza del planeta."""
        speed = abs(p.ground_speed)
        if speed < 60 or p.in_water or p.planet is None or not p.planet.solid:
            return
        ft = p.rig.skeleton().feet[k]
        crust = getattr(p.planet.biome, "crust", None) or [(150, 140, 120)] * 3
        col = crust[min(2, len(crust) - 1)]
        n = p.up * 0.6 - p.right * (0.4 * p.facing)            # hacia arriba y hacia atrás
        count = 4 if speed > S.WALK_SPEED * 1.08 else 2
        self.world.particles.burst(p.world_point(ft.x - 0.6, ft.y), n, count, 18 + speed * 0.08, col,
                                   spread=0.7, life=0.35, gravity=-p.up * 30, fade_color=crust[0])

    def _thunder(self) -> None:
        """Truenos de las tormentas de los gigantes gaseosos (más fuertes cuanto más cerca)."""
        focus = self.player.pos
        for gi in self.world.interiors.values():
            for kind, where in gi.events:
                if kind != "strike":
                    continue
                d = (where - focus).length()
                if d < S.THUNDER_RANGE:
                    self.audio.play("thunder", 1.0 - 0.8 * d / S.THUNDER_RANGE)
                    if d < 300:
                        self.shake.add(0.15)

    def audio_environment(self) -> str:
        """Música según dónde está el jugador."""
        if isinstance(self.ui, StationUI):
            return "station"
        if self.heat > 0.3:
            return "danger"
        if (self.boarded and self.ship.diving) or (not self.boarded and self.player.in_gas is not None):
            return "gas"
        if self.boarded and self.ship.flying:
            return "space"
        p = self.player
        body = p.planet if not self.boarded else self.ship.planet
        if body is None:
            return "space"
        if body.center.length() > S.OUTER_MUSIC_RADIUS:
            return "outer"
        return "surface"

    def update_audio(self, dt: float) -> None:
        a = self.audio
        a.update(dt)
        a.set_environment(self.audio_environment())
        active = self.ui is None and not self.paused
        sh, p = self.ship, self.player
        engine = sh.thrust if (sh.flying and active) else 0.0
        if engine > 0.0 and not self.boarded:
            engine *= 0.5 if (sh.pos - p.pos).length() < S.CANVAS_W else 0.0
        a.loop("engine", 0.25 + 0.6 * engine if engine > 0.02 else 0.0)
        a.loop("jet", 0.5 if (active and not self.boarded and p.jetting) else 0.0)
        wind = 0.0
        if active:
            dive = self.dive_status()
            if dive is not None:
                wind = 0.3 + 0.5 * min(1.0, max(0.0, dive["depth"]) / S.GAS_CRUSH_DEPTH) + (0.2 if dive["storm"] else 0.0)
        heat = min(1.0, self.heat) * 0.8 if active else 0.0
        if active and not self.boarded and p.planet is not None:
            # Sonido ambiental del bioma: viento en mundos con atmósfera, rumor de la lava.
            style = self.renderer.ambient.style
            if p.planet.atm_density > 0 or style is not None:
                wind = max(wind, AMBIENT_WIND.get(style, 0.08))
            if style == "ember":
                heat = max(heat, 0.25)
        a.loop("wind", wind)
        a.loop("heat", heat)

    def collect(self, planet, res) -> int:
        """Recoge un yacimiento; devuelve las unidades guardadas (0 si el inventario está lleno)."""
        inv = self.profile.inventory
        m = MINERALS[res.mineral]
        got = inv.add(res.mineral, res.amount)
        if got <= 0:
            if self.world.time - getattr(self, "_full_warned", -99.0) > 3.0:
                self._full_warned = self.world.time
                self.sfx("error")
                self.hud.toast("INVENTARIO LLENO · VENDE EN UNA ESTACIÓN", (255, 120, 120))
            return 0
        res.collected = True
        res.respawn = S.RESOURCE_RESPAWN
        self.profile.collected += got
        pos = planet.surface_point(res.angle, 3)
        self.sfx("collect", pos)
        self.world.particles.burst(pos, planet.radial(res.angle), 12, 70, m.ramp[3],
                                   spread=1.2, life=0.5, fade_color=m.ramp[0])
        lost = res.amount - got
        self.hud.toast(f"+{got} {m.name}  ({inv.count(res.mineral)})" + (f" · {lost} NO CABEN" if lost else ""),
                       m.ramp[3])
        self.world.inventory = dict(inv.items)
        return got

    def _belt_burst(self, rock: Vector2, toward: Vector2, speed: float, rad: float) -> None:
        """Una roca del cinturón se rompe: sonido, polvo y esquirlas."""
        n = toward - rock
        n = n.normalize() if n.length_squared() > 1e-9 else Vector2(1, 0)
        self.sfx("impact", rock, min(1.0, 0.5 + speed / 600))
        self.world.particles.burst(rock + n * rad * 0.6, n, 26, 50 + speed * 0.25, (164, 142, 118),
                                   spread=math.pi, life=1.1, fade_color=(52, 42, 38))

    def _belt_player(self, p) -> None:
        """El robot en el espacio rebota contra las rocas del cinturón."""
        belt = self.world.belt
        if belt is None or p.grounded or p.planet is not None:
            return
        c = p.body_center
        i = belt.hit_test(c.x, c.y, 7.0, self.world.time)
        if i < 0:
            return
        pos, rad, rv, _ = belt.hazard_state(self.world.time)
        rock = Vector2(float(pos[i, 0]), float(pos[i, 1]))
        rvel = Vector2(float(rv[i, 0]), float(rv[i, 1]))
        n = c - rock
        n = n.normalize() if n.length_squared() > 1e-9 else Vector2(1, 0)
        rel = p.vel - rvel
        vn = rel.dot(n)
        if vn >= 0:
            return                                   # ya se aleja
        speed = -vn
        p.vel = rvel + rel - n * vn * 1.6            # rebote
        push = n * (float(rad[i]) + 7.5) - (c - rock)
        p.pos += push
        p.prev_pos += push
        if speed > 60:
            p.health.damage((speed - 60) * S.BELT_ROBOT_DAMAGE, "belt")
            self.shake.add(min(0.5, speed / 600))
        self.sfx("impact", rock, min(1.0, 0.3 + speed / 400))
        self.world.particles.burst(rock + n * float(rad[i]), n, 8, 40, (164, 142, 118),
                                   spread=1.2, life=0.5, fade_color=(52, 42, 38))

    def _handle_player_events(self) -> None:
        p = self.player
        w = self.world
        for ev in p.pop_events():
            kind = ev[0]
            if kind == "land":
                planet, impact, first = ev[1], ev[2], ev[3]
                self.sfx("land", p.pos, min(1.0, 0.3 + impact / 220))
                if impact > 260:
                    self.shake.add(min(0.45, 0.12 + (impact - 260) / 700))
                n = planet.surface_normal(p.local_angle)
                ramp = planet.surface_ramp_at(p.local_angle)
                count = int(min(20, 4 + impact / 30))
                g = (planet.center - p.pos).normalize() * 120
                w.particles.burst(p.pos, n, count, 40 + impact * 0.15, ramp[min(4, len(ramp) - 1)],
                                  spread=1.3, life=0.45, gravity=g, fade_color=ramp[1])
                if planet.name not in w.visited:
                    w.visited.add(planet.name)
                    self.hud.announce(planet.name, planet.biome.subtitle)
                elif first:
                    self.hud.announce(planet.name, planet.biome.subtitle)
            elif kind == "jump":
                planet = ev[1]
                self.sfx("jump", p.pos)
                ramp = planet.surface_ramp_at(p.local_angle)
                w.particles.burst(p.pos, p.up, 6, 35, ramp[3], spread=1.4, life=0.3, fade_color=ramp[1])
            elif kind == "spawn":
                planet = ev[1]
                w.visited.add(planet.name)
                self.hud.announce(planet.name, planet.biome.subtitle)
            elif kind == "lava":
                self.sfx("sizzle", p.pos)
                self.shake.add(0.3)
                w.particles.burst(p.pos, p.up, 22, 120, (255, 170, 60), spread=0.9, life=0.6,
                                  fade_color=(90, 20, 10))
                p.health.damage(S.LAVA_DAMAGE, "lava")
                self.hud.toast("¡QUEMA! LA LAVA TE EXPULSA", (255, 130, 70))
            elif kind == "swim":
                self.sfx("swim", p.pos, 0.5)
                w.particles.burst(p.pos, -p.up, 4, 30, (190, 230, 255), spread=1.0, life=0.4)
            elif kind == "star":
                self.die("star")
            elif kind == "unplug":
                for ch in w.chargers:
                    ch.in_use = False
                self.sfx("unplug", p.pos)
                w.particles.burst(p.cable.points[-1], p.up, 6, 50, (255, 230, 140), spread=1.5, life=0.25)
                reason = ev[1] if len(ev) > 1 else None
                text = {"tension": "¡TENSIÓN! LA CLAVIJA SE HA SOLTADO DEL POSTE",
                        "away": "CABLE ARRANCADO: TE HAS ALEJADO DEMASIADO"}.get(reason, "EL CABLE SE HA SOLTADO")
                self.hud.toast(text, (255, 200, 120))
            elif kind == "jet":
                if int(p.time * 60) % 2 == 0:
                    for i in (0, 1):
                        ft = p.rig.skeleton().feet[i]
                        w.particles.burst(p.world_point(ft.x, ft.y), -p.up, 1, 90, (255, 190, 90),
                                          spread=0.35, life=0.3, fade_color=(120, 40, 30))
            elif kind == "gas_enter":
                self.sfx("swim", p.pos, 0.7)
                self.hud.toast(f"ATMÓSFERA DE {ev[1].name} · SIN SUPERFICIE · USA LOS PROPULSORES PARA SALIR",
                               (240, 200, 170))
            elif kind == "gas_exit":
                self.hud.toast(f"FUERA DE LA ATMÓSFERA DE {ev[1].name}", (180, 200, 255))

    def _handle_world_events(self) -> None:
        w = self.world
        rocks = w.rocks
        for kind, pos, j, val in rocks.events:
            pv = Vector2(float(pos[0]), float(pos[1]))
            body = w.planets[j] if j is not None and j >= 0 else None
            if kind in ROCK_SOUNDS:
                name, base = ROCK_SOUNDS[kind]
                self.sfx(name, pv, base * min(1.0, 0.4 + float(val) / 200) if kind != "splash" else base)
            if kind == "shatter":
                n = (pv - body.center).normalize() if body else Vector2(0, -1)
                w.particles.burst(pv, n, 14, 40 + val * 0.3, (196, 186, 170), spread=1.4, life=0.55,
                                  fade_color=(70, 64, 60), gravity=-n * 140)
            elif kind == "land":
                n = (pv - body.center).normalize() if body else Vector2(0, -1)
                w.particles.burst(pv, n, 4, 30, (170, 160, 150), spread=1.2, life=0.3)
            elif kind == "splash":
                n = (pv - body.center).normalize()
                w.particles.burst(pv, n, 10, 70, (170, 220, 255), spread=0.8, life=0.45, gravity=-n * 160)
            elif kind == "melt":
                n = (pv - body.center).normalize()
                w.particles.burst(pv, n, 12, 80, (255, 170, 60), spread=0.8, life=0.6, fade_color=(90, 20, 10))
            if kind in ROCK_EVENT_TEXT:
                text, col = ROCK_EVENT_TEXT[kind]
                self.hud.toast(text.format(body.name if body else ""), col)
        rocks.events.clear()
        for a, b, speed, pt in w.orbits.collision_events:
            pa, pb = w.planets[a], w.planets[b]
            pv = Vector2(float(pt[0]), float(pt[1]))
            self.sfx("impact", pv)
            self.shake.add(0.4)
            w.particles.burst(pv, (pv - pb.center).normalize(), 30, 60 + speed * 0.3, (230, 210, 180),
                              spread=math.pi, life=1.0, fade_color=(60, 50, 50))
            if speed > 20:
                self.hud.toast(f"¡IMPACTO {pa.name} · {pb.name}!", (255, 160, 120))
        w.orbits.collision_events.clear()
        k = rocks.last
        if k is not None and 0 <= k < rocks.capacity and rocks.state[k] != 0:
            self.last_rock_status = rocks.status[k]

    # ------------------------------------------------------------------
    def update_predictions(self, real_dt: float) -> None:
        w = self.world
        if self.charging:
            self.predict_timer -= real_dt
            if self.predict_timer <= 0.0 or self.prediction is None:
                origin, vel = self.throw_state()
                self.prediction = self.predictor.predict((origin.x, origin.y), (vel.x, vel.y), w.orbits, w.planets)
                self.predict_timer = S.PREDICT_REFRESH
        else:
            self.prediction = None
        if self.renderer.show_orbits and not self.player.grounded:
            self.path_timer -= real_dt
            if self.path_timer <= 0.0 or self.player_path is None:
                self.player_path = self.predict_player_path()
                self.path_timer = 0.1
        else:
            self.player_path = None

    def predict_player_path(self, steps: int = 150, dt: float = 1 / 30) -> list:
        """Trayectoria balística aproximada del jugador con su gravedad de juego."""
        w = self.world
        pos = Vector2(self.player.pos)
        vel = Vector2(self.player.vel)
        pts = [Vector2(pos)]
        for _ in range(steps):
            g = w.field.sample(pos).vector
            mag = g.length()
            mult = S.FALL_GRAVITY if mag > 1e-3 and vel.dot(g / mag) > 0 else 1.0
            vel += g * (mult * dt)
            pos += vel * dt
            pts.append(Vector2(pos))
            if any(pl.contains(pos) for pl in w.planets
                   if (pos - pl.center).length_squared() < (pl.max_radius + 2) ** 2):
                break
        return pts

    # ------------------------------------------------------------------
    def perf_info(self) -> dict:
        r = self.renderer
        o = self.options
        return {"fps": self.fps, "frame": self.perf["frame"], "sim": self.perf["sim"],
                "render": self.perf["render"], "particles": len(self.world.particles.items),
                "ambient": r.ambient_drawn, "shadows": r.shadow.drawn,
                "belt": getattr(r, "belt_drawn", 0) or 0, "rocks": int((self.world.rocks.state != 0).sum()),
                "zoom": self.camera.zoom,
                "quality": f"GAS {o.gas_fx} · CINTURÓN {o.belt_density} · SOMBRAS {'SÍ' if o.shadows else 'NO'} · "
                           f"AMBIENTE {o.ambient}"}

    def hud_info(self) -> dict:
        p = self.player
        g = p.gravity
        w = self.world
        if p.grounded:
            planet = p.planet
            state = "water" if p.in_water else "ground"
        else:
            planet = g.dominant
            state = "water" if p.in_water else g.state
        rocks = w.rocks
        speed = p.speed()
        gmag = g.magnitude
        if self.boarded and (self.ship.flying or self.ship.diving):
            planet = self.ship.planet if self.ship.diving else None
            state = "space"
            sh = self.ship
            frame = sh.planet.surface_velocity(sh.pos) if sh.planet is not None else Vector2()
            speed = (sh.vel - frame).length()
            gmag = 0.0
        return {
            "planet": planet.name if planet else "ESPACIO",
            "subtitle": planet.biome.subtitle if planet else "",
            "region": self.region if planet is not None and planet.large is not None and p.grounded else "",
            "state": state,
            "gravity": gmag,
            "gravity_screen": self.camera.world_vec_to_screen(g.vector) if gmag > 0 else Vector2(),
            "speed": speed,
            "fps": self.fps,
            "shards": w.shards_collected,
            "shards_total": w.shards_total,
            "cam_rotate": self.camera.rotate_with_player,
            "zoom": self.camera.zoom,
            "inventory": self.profile.inventory.items,
            "credits": self.profile.credits,
            "cargo": self.profile.inventory.count(),
            "cargo_max": self.profile.inventory.capacity,
            "discovered": len(w.discovered),
            "landmarks_total": w.landmarks_total,
            "visited": len(w.visited),
            "rocks": rocks.count(),
            "rocks_max": rocks.capacity,
            "rock_status": self.last_rock_status,
            "orbits": self.renderer.show_orbits,
            "charge": min(1.0, self.charge / S.THROW_CHARGE_TIME) if self.charging else None,
            "throw_speed": self.throw_speed() if self.charging else 0.0,
            "health": p.health.hp,
            "health_max": p.health.max_hp,
            "damage_flash": p.health.flash,
            "heat": self.heat,
            "dead": self.death_timer > 0.0,
            "battery": p.battery.fraction,
            "battery_charging": p.battery.charging,
            "cable": self.cable_info(),
            "profile": self.profile,
            "prompt": self.interaction_prompt(),
            "ship": self.ship_info(),
            "dive": self.dive_status(),
            "world_time": w.time,
        }

    def ship_info(self) -> dict:
        sh = self.ship
        names = {"landed": "POSADA", "takeoff": "DESPEGUE", "cruise": "CRUCERO", "landing": "ATERRIZAJE",
                 "dive": "DESCENSO"}
        return {
            "name": sh.design.name,
            "state": names.get(sh.state, sh.state),
            "fuel": sh.fuel / sh.design.fuel,
            "where": (sh.target.name if sh.target is not None else (sh.planet.name if sh.planet else "")),
            "boarded": self.boarded,
            "flying": sh.flying,
        }

    def frame(self, real_dt: float) -> None:
        """Avanza un frame completo: eventos ya procesados, simula y dibuja."""
        t_start = time.perf_counter()
        real_dt = min(real_dt, S.MAX_FRAME_DT)
        self.autosave_timer -= real_dt
        if self.autosave_timer <= 0:
            self.autosave_timer = 30.0
            self.save_profile()
        if self.ui is not None and self.ui.closed:
            self.close_ui()
        self.profile.slots.sync(self.profile)
        if not self.paused:
            self.playtime += real_dt
        self.hud.hotbar_t = max(0.0, self.hud.hotbar_t - real_dt)
        if self.ui is not None:
            self.ui.update(real_dt)
            self.ui_age += real_dt
            alpha = 1.0
        elif not self.paused:
            self.accumulator += real_dt
            while self.accumulator >= self.step_dt:
                self.step(self.step_dt, self.build_input())
                self.accumulator -= self.step_dt
            alpha = self.accumulator / self.step_dt
            if self.boarded:
                sh = self.ship
                pos = self.ship_prev.lerp(sh.pos, alpha)
                up = sh.planet.radial(sh.angle) if sh.diving else sh.up
                ang = math.atan2(up.y, up.x)
                cruise = sh.state == "cruise"
                saved = self.camera.base_zoom
                if cruise:
                    self.camera.base_zoom = min(saved, S.SHIP_CRUISE_ZOOM)
                elif sh.diving and sh.depth < 60:
                    # Sobre las nubes: alejar la cámara para que se vea la cima de NIMBUS.
                    fit = (S.CANVAS_H * 0.5 - 30) / (70.0 - sh.depth)
                    self.camera.base_zoom = min(saved, max(0.45, fit))
                pos, ang, vel = self._map_target(pos, ang, sh.vel * 0.3)
                self.camera.update(real_dt, pos, ang, vel, sh.flying)
                self.camera.base_zoom = saved
            else:
                pos, ang = self.player.render_state(alpha)
                pos, ang, vel = self._map_target(pos, ang, self.player.vel)
                self.camera.update(real_dt, pos, ang, vel, not self.player.grounded)
            self.update_predictions(real_dt)
            self.hud.update(real_dt)
            self.shake.update(real_dt)
            self._update_ambient(real_dt)
        else:
            alpha = 1.0
        self.update_audio(real_dt)
        t_sim = time.perf_counter()
        self.render(alpha)
        t_end = time.perf_counter()
        k = 0.1
        pf = self.perf
        pf["sim"] += ((t_sim - t_start) * 1000 - pf["sim"]) * k
        pf["render"] += ((t_end - t_sim) * 1000 - pf["render"]) * k
        pf["frame"] += ((t_end - t_start) * 1000 - pf["frame"]) * k

    def _update_ambient(self, dt: float) -> None:
        """Partículas ambientales del bioma bajo la cámara (a pie o con la nave cerca del suelo)."""
        sh, p = self.ship, self.player
        if self.boarded:
            planet = sh.planet if (sh.planet is not None and sh.state != "cruise" and not sh.diving) else None
            pos = sh.pos
        else:
            planet = p.planet or p.gravity.dominant
            pos = p.pos
        if planet is None:
            self.renderer.ambient.update(dt, None, 0.0, self.camera, self.canvas.get_size(), self.world.time)
            return
        self.renderer.ambient.update(dt, planet, planet.local_angle_of(pos), self.camera,
                                     self.canvas.get_size(), self.world.time)

    def render(self, alpha: float) -> None:
        off = self.shake.offset()
        self.camera.pan += off
        try:
            self._render(alpha)
        finally:
            self.camera.pan -= off

    def _ui_transition(self, before: pygame.Surface) -> None:
        """Apertura de menús: el panel se despliega desde su centro (0,2 s) con bordes brillantes."""
        k = min(1.0, self.ui_age / 0.2)
        k = 1 - (1 - k) ** 3
        rect = getattr(self.ui, "RECT", None)
        if rect is None or k >= 1.0:
            return
        c = self.canvas
        h = max(2, int(rect.height * k))
        top = rect.centery - h // 2
        if self._veil is None or self._veil.get_size() != c.get_size():
            self._veil = pygame.Surface(c.get_size(), pygame.SRCALPHA)
            self._veil.fill((4, 3, 12, 150))
        for area in (pygame.Rect(rect.left, rect.top, rect.width, top - rect.top),
                     pygame.Rect(rect.left, top + h, rect.width, rect.bottom - top - h)):
            if area.height > 0:
                c.blit(before, area, area)
                c.blit(self._veil, area, area)
        col = (110, 220, 255)
        pygame.draw.line(c, col, (rect.left, top), (rect.right - 1, top))
        pygame.draw.line(c, col, (rect.left, top + h - 1), (rect.right - 1, top + h - 1))

    def _render(self, alpha: float) -> None:
        aim = None
        if self.charging:
            origin, vel = self.throw_state()
            aim = {"origin": origin, "dir": self.aim_direction(), "charge": min(1.0, self.charge / S.THROW_CHARGE_TIME),
                   "prediction": self.prediction}
        self.renderer.draw(self.world, self.player, self.camera, alpha, aim=aim, player_path=self.player_path,
                           ships=self.world.ships, hide_player=self.boarded)
        if self.map_view:
            self.map_drawn = system_map.draw_overlay(self.canvas, self.renderer.font, self.world, self.camera,
                                                     self.world.time, self.ship, self.player, self.boarded,
                                                     self.map_blend())
        info = self.hud_info()
        self.hud.draw_overlays(self.canvas, info, self.world.time)
        self.hud.draw(self.canvas, info)
        if self.hud.show_perf:
            self.hud.draw_perf(self.canvas, self.perf_info())
        if self.ui is not None:
            animate = self.options.ui_anim and self.ui_age < 0.2
            before = self.canvas.copy() if animate else None
            self.ui.draw(self.canvas, self.world.time)
            if animate:
                self._ui_transition(before)
        elif self.paused:
            self.hud.draw_pause(self.canvas, self.from_menu)
        pygame.transform.scale(self.canvas, self.window.get_size(), self.window)
        pygame.display.flip()

    def run(self, max_frames: int | None = None) -> None:
        self.clock.tick()
        frames = 0
        while self.running:
            if max_frames is not None and frames >= max_frames:
                break
            frames += 1
            for e in pygame.event.get():
                self.handle_event(e)
            dt = self.clock.tick(self.options.fps_cap) / 1000.0
            self.fps = self.clock.get_fps()
            self.frame(dt)
        self.save_profile()
        self.save_options()
        if self.exit_to_menu:
            return
        self.audio.stop_all()
        pygame.quit()
