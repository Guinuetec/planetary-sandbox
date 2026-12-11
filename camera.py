"""Cámara 2D con seguimiento suave, rotación alineada con el jugador y zoom.

Transformación mundo -> lienzo:
    s = R(rotation) * (p - pos) * zoom + centro + pan
"""
from __future__ import annotations

import math

from pygame.math import Vector2

import settings as S
from physics import smooth_factor, wrap_angle


class Camera:
    def __init__(self, width: int, height: int):
        self.w = width
        self.h = height
        self.center = Vector2(width / 2, height / 2)
        self.pos = Vector2()
        self.rotation = 0.0
        self.zoom = S.ZOOM_DEFAULT
        self.base_zoom = S.ZOOM_DEFAULT
        self.rotate_with_player = True
        self.pan = Vector2()          # desplazamiento manual con el ratón (px de lienzo)
        self.dragging = False
        self._cos = 1.0
        self._sin = 0.0

    # ------------------------------------------------------------------
    def snap(self, target: Vector2, up_angle: float) -> None:
        self.pos = Vector2(target)
        self.rotation = self._target_rotation(up_angle)
        self.zoom = self.base_zoom
        self._update_trig()

    def _target_rotation(self, up_angle: float) -> float:
        if not self.rotate_with_player:
            return 0.0
        return -math.pi / 2 - up_angle

    def _update_trig(self) -> None:
        self._cos = math.cos(self.rotation)
        self._sin = math.sin(self.rotation)

    def zoom_by(self, steps: float) -> None:
        self.base_zoom = max(S.ZOOM_MIN, min(S.ZOOM_MAX, self.base_zoom * (1.12 ** steps)))

    def reset_view(self) -> None:
        self.base_zoom = S.ZOOM_DEFAULT
        self.pan = Vector2()

    def drag(self, delta: Vector2) -> None:
        self.pan += delta
        self._clamp_pan()

    def _clamp_pan(self) -> None:
        mx = self.w / 2 - S.CAM_MARGIN
        my = self.h / 2 - S.CAM_MARGIN
        self.pan.x = max(-mx, min(mx, self.pan.x))
        self.pan.y = max(-my, min(my, self.pan.y))

    # ------------------------------------------------------------------
    def update(self, dt: float, player_pos: Vector2, up_angle: float, vel: Vector2,
               airborne: bool) -> None:
        up = Vector2(math.cos(up_angle), math.sin(up_angle))
        look = vel * S.CAM_LOOKAHEAD
        if look.length() > S.CAM_LOOKAHEAD_MAX:
            look.scale_to_length(S.CAM_LOOKAHEAD_MAX)
        target = player_pos + up * S.CAM_LIFT + look
        self.pos += (target - self.pos) * smooth_factor(S.CAM_POS_SMOOTH, dt)

        rot_rate = S.CAM_ROT_SMOOTH_AIR if airborne else S.CAM_ROT_SMOOTH
        tr = self._target_rotation(up_angle)
        self.rotation = wrap_angle(self.rotation + wrap_angle(tr - self.rotation) * smooth_factor(rot_rate, dt))

        target_zoom = self.base_zoom * (S.ZOOM_AIR_FACTOR if airborne else 1.0)
        self.zoom += (target_zoom - self.zoom) * smooth_factor(S.CAM_ZOOM_SMOOTH, dt)

        if not self.dragging:
            self.pan *= math.exp(-S.CAM_PAN_RETURN * dt)
        self._update_trig()

        # Mantener siempre visible al jugador.
        sp = self.world_to_screen(player_pos)
        m = S.CAM_MARGIN
        dx = min(0.0, sp.x - m) + max(0.0, sp.x - (self.w - m))
        dy = min(0.0, sp.y - m) + max(0.0, sp.y - (self.h - m))
        if dx or dy:
            self.pos += self.screen_vec_to_world(Vector2(dx, dy))

    # ------------------------------------------------------------------
    def world_to_screen(self, p: Vector2) -> Vector2:
        x = (p.x - self.pos.x) * self.zoom
        y = (p.y - self.pos.y) * self.zoom
        return Vector2(x * self._cos - y * self._sin + self.center.x + self.pan.x,
                       x * self._sin + y * self._cos + self.center.y + self.pan.y)

    def world_vec_to_screen(self, v: Vector2) -> Vector2:
        """Rota un vector de mundo a pantalla, sin escalar."""
        return Vector2(v.x * self._cos - v.y * self._sin, v.x * self._sin + v.y * self._cos)

    def screen_vec_to_world(self, v: Vector2) -> Vector2:
        x = v.x / self.zoom
        y = v.y / self.zoom
        return Vector2(x * self._cos + y * self._sin, -x * self._sin + y * self._cos)

    def screen_to_world(self, s: Vector2) -> Vector2:
        return self.pos + self.screen_vec_to_world(s - self.center - self.pan)
