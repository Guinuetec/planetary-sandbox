"""Bucle principal: entrada, simulación a paso fijo, cámara y render."""
from __future__ import annotations

import math

import pygame
from pygame.math import Vector2

import settings as S
from camera import Camera
from hud import HUD
from input_state import InputState
from player import Player
from renderer import Renderer
from world import World

LEFT_KEYS = (pygame.K_a, pygame.K_LEFT)
RIGHT_KEYS = (pygame.K_d, pygame.K_RIGHT)


class Game:
    def __init__(self, scale: int = S.SCALE):
        pygame.init()
        pygame.display.set_caption(S.TITLE)
        self.scale = scale
        self.window = pygame.display.set_mode((S.CANVAS_W * scale, S.CANVAS_H * scale))
        self.canvas = pygame.Surface((S.CANVAS_W, S.CANVAS_H))
        self.clock = pygame.time.Clock()

        self.world = World()
        self.player = Player()
        self.camera = Camera(S.CANVAS_W, S.CANVAS_H)
        self.renderer = Renderer(self.canvas)
        self.renderer.prepare(self.world)
        self.hud = HUD()

        self.held: set[int] = set()
        self.jump_pressed = False
        self.paused = False
        self.running = True
        self.accumulator = 0.0
        self.fps = 0.0
        self.step_dt = 1.0 / S.PHYSICS_HZ

        self.player.spawn_on(self.world.spawn_planet, self.world.spawn_angle)
        self._handle_player_events()
        self.camera.snap(self.player.pos + self.player.up * S.CAM_LIFT, self.player.up_angle)
        self.hud.announce("PLANETARY SANDBOX", "EXPLORA · SALTA ENTRE PLANETAS · REÚNE FRAGMENTOS")

    # ------------------------------------------------------------------
    # Entrada
    # ------------------------------------------------------------------
    def handle_event(self, e: pygame.event.Event) -> None:
        if e.type == pygame.QUIT:
            self.running = False
        elif e.type == pygame.KEYDOWN:
            self.held.add(e.key)
            if e.key == pygame.K_ESCAPE:
                self.paused = not self.paused
            elif self.paused and e.key == pygame.K_q:
                self.running = False
            elif e.key == pygame.K_r:
                self.respawn()
                self.paused = False
            elif e.key == pygame.K_c:
                self.camera.rotate_with_player = not self.camera.rotate_with_player
                self.hud.toast("CÁMARA " + ("ROTATIVA" if self.camera.rotate_with_player else "FIJA (NORTE ARRIBA)"),
                               (180, 200, 255))
            elif self.paused:
                pass
            elif e.key == pygame.K_SPACE:
                self.jump_pressed = True
            elif e.key == pygame.K_g:
                self.renderer.show_fields = not self.renderer.show_fields
            elif e.key == pygame.K_h:
                self.hud.show_help = not self.hud.show_help
            elif e.key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
                self.camera.zoom_by(1)
            elif e.key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                self.camera.zoom_by(-1)
            elif e.key == pygame.K_0:
                self.camera.reset_view()
        elif e.type == pygame.KEYUP:
            self.held.discard(e.key)
        elif e.type == pygame.MOUSEWHEEL:
            self.camera.zoom_by(e.y)
        elif e.type == pygame.MOUSEBUTTONDOWN:
            if e.button in (1, 3):
                self.camera.dragging = True
            elif e.button == 2:
                self.camera.reset_view()
        elif e.type == pygame.MOUSEBUTTONUP:
            if e.button in (1, 3):
                self.camera.dragging = False
        elif e.type == pygame.MOUSEMOTION:
            if self.camera.dragging:
                self.camera.drag(Vector2(e.rel) / self.scale)
        elif e.type in (pygame.WINDOWFOCUSLOST,):
            self.held.clear()
            self.camera.dragging = False

    def build_input(self) -> InputState:
        inp = InputState(
            left=any(k in self.held for k in LEFT_KEYS),
            right=any(k in self.held for k in RIGHT_KEYS),
            jump_held=pygame.K_SPACE in self.held,
            jump_pressed=self.jump_pressed,
        )
        self.jump_pressed = False
        return inp

    # ------------------------------------------------------------------
    # Simulación
    # ------------------------------------------------------------------
    def respawn(self) -> None:
        planet = self.player.last_planet or self.world.spawn_planet
        dom_angle = -math.pi / 2 - planet.spin_angle
        self.player.spawn_on(planet, dom_angle)
        self.hud.toast("DE VUELTA EN " + planet.name, (180, 200, 255))

    def step(self, dt: float, inp: InputState) -> None:
        self.world.update(dt)
        self.player.update(dt, inp, self.world)
        p = self.player
        for g in self.world.geysers:
            if g.try_trigger(p):
                self.world.particles.burst(g.base(), g.normal(), 26, 180, g.planet.biome.atmosphere,
                                           spread=0.35, life=0.7, fade_color=(30, 30, 50))
                self.hud.toast("¡GÉISER!", g.planet.biome.atmosphere)
        center = p.body_center
        for s in self.world.shards:
            if not s.collected and (s.position(self.world.time) - center).length() < s.PICK_RADIUS:
                s.collected = True
                self.world.particles.burst(s.position(self.world.time), p.up, 18, 90, (255, 214, 110),
                                           spread=math.pi, life=0.6, fade_color=(120, 60, 20))
                got, total = self.world.shards_collected, self.world.shards_total
                self.hud.toast(f"FRAGMENTO ESTELAR {got}/{total}")
                if got == total:
                    self.hud.announce("¡SISTEMA COMPLETADO!", "HAS REUNIDO TODOS LOS FRAGMENTOS")
        self._handle_player_events()

        if not p.grounded:
            near = min(pl.surface_distance(p.pos) for pl in self.world.planets)
            if near > S.RESPAWN_DISTANCE or p.air_time > S.RESPAWN_AIR_TIME:
                self.respawn()

    def _handle_player_events(self) -> None:
        p = self.player
        for ev in p.pop_events():
            kind = ev[0]
            if kind == "land":
                planet, impact, first = ev[1], ev[2], ev[3]
                n = planet.surface_normal(p.local_angle)
                count = int(min(20, 4 + impact / 30))
                g = (planet.center - p.pos).normalize() * 120
                self.world.particles.burst(p.pos, n, count, 40 + impact * 0.15, planet.biome.crust[4],
                                           spread=1.3, life=0.45, gravity=g, fade_color=planet.biome.crust[1])
                if first:
                    self.hud.announce(planet.name, planet.biome.subtitle)
            elif kind == "jump":
                planet = ev[1]
                n = p.up
                self.world.particles.burst(p.pos, n, 6, 35, planet.biome.crust[3], spread=1.4,
                                           life=0.3, fade_color=planet.biome.crust[1])
            elif kind == "spawn":
                planet = ev[1]
                self.hud.announce(planet.name, planet.biome.subtitle)

    # ------------------------------------------------------------------
    def hud_info(self) -> dict:
        p = self.player
        g = p.gravity
        if p.grounded:
            planet = p.planet
            state = "ground"
        else:
            planet = g.dominant
            state = g.state
        return {
            "planet": planet.name if planet else "ESPACIO",
            "subtitle": planet.biome.subtitle if planet else "",
            "state": state,
            "gravity": g.magnitude,
            "gravity_screen": self.camera.world_vec_to_screen(g.vector),
            "speed": p.speed(),
            "fps": self.fps,
            "shards": self.world.shards_collected,
            "shards_total": self.world.shards_total,
            "cam_rotate": self.camera.rotate_with_player,
            "zoom": self.camera.zoom,
        }

    def frame(self, real_dt: float) -> None:
        """Avanza un frame completo: eventos ya procesados, simula y dibuja."""
        real_dt = min(real_dt, S.MAX_FRAME_DT)
        if not self.paused:
            self.accumulator += real_dt
            while self.accumulator >= self.step_dt:
                self.step(self.step_dt, self.build_input())
                self.accumulator -= self.step_dt
            alpha = self.accumulator / self.step_dt
            pos, ang = self.player.render_state(alpha)
            self.camera.update(real_dt, pos, ang, self.player.vel, not self.player.grounded)
            self.hud.update(real_dt)
        else:
            alpha = 1.0
        self.render(alpha)

    def render(self, alpha: float) -> None:
        self.renderer.draw(self.world, self.player, self.camera, alpha)
        self.hud.draw(self.canvas, self.hud_info())
        if self.paused:
            self.hud.draw_pause(self.canvas)
        pygame.transform.scale(self.canvas, self.window.get_size(), self.window)
        pygame.display.flip()

    def run(self) -> None:
        self.clock.tick()
        while self.running:
            for e in pygame.event.get():
                self.handle_event(e)
            dt = self.clock.tick(S.FPS_CAP) / 1000.0
            self.fps = self.clock.get_fps()
            self.frame(dt)
        pygame.quit()
