"""Etapa 16: inventario en rejilla con barra rápida, iconos de objetos y árbol de mejoras.

- `InventoryUI`: 5 huecos de barra rápida + rejilla 5×3. Arrastrar y soltar con el
  ratón; con el teclado, flechas/WASD mueven el cursor y ENTER coge y suelta. Las
  teclas 1–5 mandan el objeto del cursor a ese hueco de la barra.
- `UpgradeTreeUI`: una pestaña por rama de `upgrades.BRANCHES`; cada mejora es una
  fila de nodos (niveles) unidos por líneas, con una ficha de detalle (descripción,
  valor actual y siguiente, coste en créditos y minerales, requisitos) y compra con
  ENTER o clic.
- `draw_hotbar`: la barra rápida del HUD, siempre visible.
"""
from __future__ import annotations

import pygame
from pygame.math import Vector2

import items as IT
import upgrades as U
from economy import MINERALS, RARITY_COLORS, RARITY_NAMES
from ship_designs import SHIPS
from ui import (ACCENT, BAD, CYAN, DIM, FAINT, GOOD, ROW_SEL, SHADOW, TEXT, Panel, credits_text,
                mineral_icon)
import settings as S

_icons: dict = {}
CELL_COL = (120, 255, 170)


def item_icon(key: str, size: int = 24) -> pygame.Surface:
    """Icono de un objeto: los minerales usan su icono; el robot y la celda tienen el suyo."""
    if key in MINERALS:
        return mineral_icon(key, size)
    ck = (key, size)
    if ck in _icons:
        return _icons[ck]
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    k = size / 12.0

    def R(x, y, w, h):
        return pygame.Rect(round(x * k), round(y * k), max(1, round(w * k)), max(1, round(h * k)))

    if key == IT.ROBOT:
        pygame.draw.rect(s, SHADOW, R(2, 3, 8, 6))
        pygame.draw.rect(s, (150, 156, 176), R(2.6, 3.6, 6.8, 4.8))            # cabeza
        pygame.draw.rect(s, (90, 96, 120), R(2.6, 7.2, 6.8, 1.2))
        pygame.draw.rect(s, (40, 36, 60), R(4, 4.6, 4, 2))                    # visor
        pygame.draw.rect(s, (110, 220, 255), R(6, 5, 1.2, 1.2))               # ojo
        pygame.draw.line(s, (200, 200, 220), (6 * k, 3.4 * k), (7.5 * k, 1.2 * k), max(1, int(k * 0.7)))
        pygame.draw.rect(s, ACCENT, R(7.2, 0.6, 1.2, 1.2))                    # antena
        pygame.draw.rect(s, (70, 74, 96), R(3, 9, 1.6, 2.4))                  # piernas
        pygame.draw.rect(s, (70, 74, 96), R(7.4, 9, 1.6, 2.4))
    elif key == IT.CELL:
        pygame.draw.rect(s, SHADOW, R(3, 2, 6, 9.4))
        pygame.draw.rect(s, (200, 200, 220), R(5, 1, 2, 1.4))
        pygame.draw.rect(s, (40, 70, 60), R(3.6, 2.6, 4.8, 8.2))
        pygame.draw.rect(s, CELL_COL, R(3.6, 5.2, 4.8, 5.6))
        pygame.draw.polygon(s, (255, 250, 200), [(6.6 * k, 3.4 * k), (4.6 * k, 6.8 * k), (6 * k, 6.8 * k),
                                                  (5.2 * k, 9.6 * k), (7.4 * k, 5.8 * k), (6 * k, 5.8 * k)])
    _icons[ck] = s
    return s


def item_color(key: str):
    if key in MINERALS:
        return RARITY_COLORS[MINERALS[key].rarity]
    return CYAN if key == IT.ROBOT else CELL_COL


def wrap(font, text: str, width: int) -> list[str]:
    out, line = [], ""
    for word in text.split():
        t = (line + " " + word).strip()
        if font.measure(t) <= width or not line:
            line = t
        else:
            out.append(line)
            line = word
    if line:
        out.append(line)
    return out


def draw_slot(c, font, rect, key, qty, sel=False, hot=False, ghost=False, number=None) -> None:
    pygame.draw.rect(c, ROW_SEL if hot else SHADOW, rect)
    pygame.draw.rect(c, ACCENT if sel else FAINT, rect, 1)
    if sel:
        pygame.draw.rect(c, ACCENT, rect.inflate(2, 2), 1)
    if number is not None:
        font.draw(c, str(number), (rect.left + 2, rect.top + 2), ACCENT if sel else FAINT, 1)
    if key is None or ghost:
        return
    size = 24 if rect.w >= 30 else 16
    icon = item_icon(key, size)
    c.blit(icon, icon.get_rect(center=(rect.centerx, rect.centery - (1 if rect.w >= 30 else 0))))
    if key != IT.ROBOT:
        font.draw(c, str(qty), (rect.right - 2, rect.bottom - 8), TEXT, 1, SHADOW, "right")
    else:
        pygame.draw.rect(c, CYAN, (rect.right - 4, rect.top + 2, 2, 2))      # marca de objeto fijo


# ---------------------------------------------------------------------------
# Inventario
# ---------------------------------------------------------------------------
class InventoryUI(Panel):
    CELL = 34
    GAP = 3

    def __init__(self, game):
        super().__init__(game)
        self.slots = game.profile.slots
        self.slots.sync(game.profile)
        it = self.slots.selected_item
        self.cursor = self.slots.selected if it is not None else 0
        self.held: int | None = None         # hueco cogido con el teclado
        self.drag: int | None = None         # hueco arrastrado con el ratón
        self.mouse = Vector2()
        self.cells: list[tuple[pygame.Rect, int]] = []

    def rows(self) -> list:
        return list(range(IT.N_SLOTS))

    def slot_rect(self, i: int) -> pygame.Rect:
        x0 = self.RECT.left + 12
        y0 = self.RECT.top + 58
        row, col = divmod(i, IT.GRID_COLS)
        y = y0 + row * (self.CELL + self.GAP) + (14 if row >= 1 else 0)
        return pygame.Rect(x0 + col * (self.CELL + self.GAP), y, self.CELL, self.CELL)

    def slot_at(self, pos) -> int | None:
        for i in range(IT.N_SLOTS):
            if self.slot_rect(i).collidepoint(pos):
                return i
        return None

    # Acciones --------------------------------------------------------------
    def drop(self, src: int, dst: int) -> None:
        if self.slots.move(src, dst):
            self.sound("ui_move")
            k = self.slots.slots[dst]
            where = f"BARRA {dst + 1}" if IT.is_hotbar(dst) else "MOCHILA"
            self.say(f"{IT.item_name(k)} → {where}", TEXT)
        self.cursor = dst

    def activate(self, mod_all: bool = False) -> None:
        if self.held is None:
            if self.slots.slots[self.cursor] is not None:
                self.held = self.cursor
                self.sound("ui_open")
        else:
            src, self.held = self.held, None
            if src != self.cursor:
                self.drop(src, self.cursor)

    def use_cursor(self) -> None:
        self.g.use_item(self.slots.slots[self.cursor], from_panel=self)

    def open_tree(self) -> None:
        self.g.open_ui(UpgradeTreeUI(self.g, back=self))

    def on_click(self, act) -> None:
        if act[0] == "tree":
            self.open_tree()
        elif act[0] == "use":
            self.use_cursor()
        else:
            super().on_click(act)

    def _handle(self, e) -> None:
        b = self.g.bindings
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE or b.matches("interact", e.key) or b.matches("inventory", e.key):
                if self.held is not None and e.key == pygame.K_ESCAPE:
                    self.held = None
                    return
                self.close()
                return
            r, col = divmod(self.cursor, IT.GRID_COLS)
            rows = IT.N_SLOTS // IT.GRID_COLS
            if e.key in (pygame.K_UP, pygame.K_w):
                r = (r - 1) % rows
            elif e.key in (pygame.K_DOWN, pygame.K_s):
                r = (r + 1) % rows
            elif e.key in (pygame.K_LEFT, pygame.K_a):
                col = (col - 1) % IT.GRID_COLS
            elif e.key in (pygame.K_RIGHT, pygame.K_d):
                col = (col + 1) % IT.GRID_COLS
            elif pygame.K_1 <= e.key <= pygame.K_5:
                n = e.key - pygame.K_1
                src = self.held if self.held is not None else self.cursor
                self.held = None
                if self.slots.slots[src] is not None:
                    self.drop(src, n)
                return
            elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.activate()
                return
            elif b.matches("use_item", e.key):
                self.use_cursor()
                return
            elif b.matches("upgrades", e.key):
                self.open_tree()
                return
            self.cursor = r * IT.GRID_COLS + col
            self.sel = self.cursor
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            pos = Vector2(e.pos) / self.g.scale
            self.mouse = pos
            i = self.slot_at(pos)
            if i is not None:
                self.cursor = self.sel = i
                self.held = None
                if self.slots.slots[i] is not None:
                    self.drag = i
                return
            super()._handle(e)
        elif e.type == pygame.MOUSEMOTION:
            self.mouse = Vector2(e.pos) / self.g.scale
        elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
            pos = Vector2(e.pos) / self.g.scale
            src, self.drag = self.drag, None
            if src is None:
                return
            dst = self.slot_at(pos)
            if dst is not None and dst != src:
                self.drop(src, dst)
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 3:
            i = self.slot_at(Vector2(e.pos) / self.g.scale)
            if i is not None:
                self.cursor = self.sel = i
                self.use_cursor()

    # Dibujo ------------------------------------------------------------------
    def draw(self, c: pygame.Surface, t: float) -> None:
        g = self.g
        p = self.profile
        self.slots.sync(p)
        self.hits = []
        self.w.veil(c)
        rect = self.RECT
        f = self.w.font
        self.w.panel(c, rect, "INVENTARIO", ACCENT)
        self.draw_header_right(c, rect)
        x0 = rect.left + 12
        f.draw(c, "BARRA RÁPIDA (1-5)", (x0, rect.top + 47), DIM, 1, SHADOW)
        f.draw(c, f"MOCHILA {IT.GRID_COLS}×{IT.GRID_ROWS}", (x0, self.slot_rect(IT.HOTBAR).top - 11), DIM, 1, SHADOW)
        for i in range(IT.N_SLOTS):
            r = self.slot_rect(i)
            k = self.slots.slots[i]
            ghost = i == self.drag or i == self.held
            draw_slot(c, f, r, k, IT.quantity(p, k) if k else 0, sel=i == self.cursor,
                      hot=IT.is_hotbar(i) and i == self.slots.selected, ghost=ghost,
                      number=i + 1 if IT.is_hotbar(i) else None)
            if ghost and k is not None:
                icon = item_icon(k, 24).copy()
                icon.set_alpha(70)
                c.blit(icon, icon.get_rect(center=r.center))
        # Objeto en la mano (ratón o teclado).
        hand = self.drag if self.drag is not None else self.held
        if hand is not None and self.slots.slots[hand] is not None:
            k = self.slots.slots[hand]
            at = self.mouse if self.drag is not None else Vector2(self.slot_rect(self.cursor).center) + (6, -6)
            icon = item_icon(k, 24)
            c.blit(icon, icon.get_rect(center=(int(at.x), int(at.y))))
        self.draw_details(c, rect)
        hints = [("ÁRBOL DE MEJORAS", ("tree",), True),
                 (f"{g.bindings.short('use_item')} USAR", ("use",), self.slots.slots[self.cursor] is not None),
                 ("E / I / ESC CERRAR", ("close",), True)]
        self.draw_footer(c, rect, hints)

    def draw_details(self, c, rect) -> None:
        f = self.w.font
        p = self.profile
        card = pygame.Rect(rect.left + 206, rect.top + 46, rect.right - 12 - (rect.left + 206), 150)
        pygame.draw.rect(c, SHADOW, card)
        pygame.draw.rect(c, FAINT, card, 1)
        k = self.slots.slots[self.cursor]
        x, y = card.left + 8, card.top + 8
        if k is None:
            f.draw(c, "HUECO VACÍO", (x, y), DIM, 1, SHADOW)
            for n, line in enumerate(wrap(f, "ARRASTRA AQUÍ UN OBJETO, O COGE UNO CON ENTER Y SUÉLTALO AQUÍ CON ENTER",
                                          card.width - 16)):
                f.draw(c, line, (x, y + 14 + n * 11), FAINT, 1, SHADOW)
        else:
            c.blit(item_icon(k, 36), (x, y))
            f.draw(c, IT.item_name(k), (x + 44, y + 2), item_color(k), 2, SHADOW)
            q = IT.quantity(p, k)
            if k in MINERALS:
                m = MINERALS[k]
                sub = f"{RARITY_NAMES[m.rarity]} · ¢{m.value} LA UNIDAD · {q} U = ¢{m.value * q}"
                desc = "MINERAL. SE VENDE EN LAS ESTACIONES Y SE USA PARA COMPRAR MEJORAS"
            elif k == IT.CELL:
                sub = f"{q}/{IT.CELL_MAX} CELDAS"
                desc = IT.SPECIAL[k].desc
            else:
                b = self.g.player.battery
                sub = f"BATERÍA {b.charge:.0f}/{b.capacity:.0f} · {self.g.player.tether.stats.name}"
                desc = IT.SPECIAL[k].desc
            f.draw(c, sub, (x + 44, y + 22), TEXT, 1, SHADOW)
            ly = y + 44
            for line in wrap(f, desc, card.width - 16):
                f.draw(c, line, (x, ly), DIM, 1, SHADOW)
                ly += 11
            where = f"EN LA BARRA RÁPIDA ({self.cursor + 1})" if IT.is_hotbar(self.cursor) else "EN LA MOCHILA"
            f.draw(c, where, (x, card.bottom - 26), FAINT, 1, SHADOW)
            f.draw(c, "1-5 A LA BARRA · ENTER COGER/SOLTAR · CLIC DCHO USAR", (x, card.bottom - 14), FAINT, 1,
                   SHADOW)
        # Resumen de carga y nave.
        inv = p.inventory
        y = card.bottom + 8
        f.draw(c, f"MINERALES {inv.count()}/{inv.capacity} (MOCHILA {S.BACKPACK_CAPACITY} + BODEGA "
                  f"{inv.capacity - S.BACKPACK_CAPACITY})", (card.left, y), DIM, 1, SHADOW)
        self.w.bar(c, card.left, y + 11, card.width, inv.count() / max(1, inv.capacity), ACCENT if inv.free else BAD)
        f.draw(c, f"VALOR ESTIMADO {credits_text(inv.value())}", (card.left, y + 20), ACCENT, 1, SHADOW)
        ship = SHIPS[p.active_ship]
        f.draw(c, f"NAVE ACTIVA: {ship.name} · NAVES {len(p.owned_ships)}/{len(SHIPS)}", (card.left, y + 32), CYAN, 1,
               SHADOW)
        f.draw(c, f"RECOGIDOS {p.collected} · VENDIDOS {p.sold} · GANADO {credits_text(p.earned)}",
               (card.left, y + 44), DIM, 1, SHADOW)


# ---------------------------------------------------------------------------
# Árbol de mejoras
# ---------------------------------------------------------------------------
def format_value(up: U.Upgrade, v: float) -> str:
    if up.unit == "%":
        return f"{round(v * 100)} %"
    return f"{v:g} {up.unit}"


WHY_TEXT = {"max": "NIVEL MÁXIMO", "locked": "BLOQUEADA: FALTAN REQUISITOS", "credits": "CRÉDITOS INSUFICIENTES",
            "minerals": "FALTAN MINERALES", "ok": "DISPONIBLE"}


class UpgradeTreeUI(Panel):
    def __init__(self, game, back=None, branch: str | None = None):
        super().__init__(game)
        self.back = back
        keys = [k for k, _ in U.BRANCHES]
        if branch in keys:
            self.tab = keys.index(branch)

    def tabs(self) -> tuple:
        return tuple(name for _, name in U.BRANCHES)

    def rows(self) -> list:
        return U.branch_upgrades(U.BRANCHES[self.tab][0])

    def close(self) -> None:
        if self.back is not None:
            self.back.closed = False
            self.g.ui = self.back
        else:
            self.closed = True

    def _handle(self, e) -> None:
        if e.type == pygame.KEYDOWN and self.g.bindings.matches("upgrades", e.key):
            self.close()
            return
        super()._handle(e)

    def activate(self, mod_all: bool = False) -> None:
        rows = self.rows()
        if not rows:
            return
        up = rows[min(self.sel, len(rows) - 1)]
        res = U.buy(self.profile, up.key)
        if res == "ok":
            lv = U.level_of(self.profile.upgrades, up.key)
            self.say(f"{up.name} → {up.levels[lv].name}", GOOD)
            self.sound("upgrade")
            self.g.on_upgrade(up.key)
        else:
            self.say(WHY_TEXT[res], BAD if res != "max" else DIM)

    def draw(self, c: pygame.Surface, t: float) -> None:
        self.hits = []
        self.w.veil(c)
        rect = self.RECT
        f = self.w.font
        p = self.profile
        self.w.panel(c, rect, "ÁRBOL DE MEJORAS", GOOD)
        self.draw_header_right(c, rect)
        y = self.draw_tabs(c, rect)
        rows = self.rows()
        self.sel = min(self.sel, len(rows) - 1)
        x = rect.left + 10
        node_x0 = x + 150
        step = 26
        for i, up in enumerate(rows):
            lv = U.level_of(p.upgrades, up.key)
            ok, why = U.can_buy(p, up.key)
            r = pygame.Rect(x - 4, y - 3, 284, 26)
            if i == self.sel:
                pygame.draw.rect(c, ROW_SEL, r)
                pygame.draw.rect(c, FAINT, r, 1)
            f.draw(c, up.name, (x, y + 1), TEXT, 1, SHADOW)
            state = {"max": ("MÁXIMO", CYAN), "locked": ("BLOQUEADA", BAD), "ok": ("DISPONIBLE", GOOD)}.get(
                why, ("SIN RECURSOS", DIM))
            f.draw(c, f"NIVEL {lv}/{up.max_level} · {state[0]}", (x, y + 11), state[1], 1, SHADOW)
            # Nodos de nivel unidos por líneas.
            ny = y + 9
            for n in range(up.max_level + 1):
                nx = node_x0 + n * step
                if n:
                    col = GOOD if n <= lv else (ACCENT if n == lv + 1 and ok else FAINT)
                    pygame.draw.line(c, col, (nx - step + 6, ny), (nx - 6, ny), 2 if n <= lv else 1)
                nr = pygame.Rect(nx - 5, ny - 5, 11, 11)
                if n <= lv:
                    pygame.draw.rect(c, GOOD, nr)
                    pygame.draw.rect(c, SHADOW, nr, 1)
                elif n == lv + 1:
                    pygame.draw.rect(c, SHADOW, nr)
                    pygame.draw.rect(c, ACCENT if ok else (BAD if why == "locked" else DIM), nr, 1)
                    if why == "locked":
                        pygame.draw.line(c, BAD, nr.topleft, nr.bottomright)
                else:
                    pygame.draw.rect(c, SHADOW, nr)
                    pygame.draw.rect(c, FAINT, nr, 1)
            self.hits.append((r, ("row", i)))
            y += 30
        if rows:
            self.draw_card(c, rect, rows[self.sel])
        up = rows[self.sel] if rows else None
        ok = bool(up) and U.can_buy(p, up.key)[0]
        self.draw_footer(c, rect, [("ENTER MEJORAR", ("do", "one"), ok), ("◀ ▶ RAMA", None, False),
                                   ("ESC VOLVER" if self.back else "ESC CERRAR", ("close",), True)])

    def draw_card(self, c, rect, up: U.Upgrade) -> None:
        f = self.w.font
        p = self.profile
        card = pygame.Rect(rect.left + 300, rect.top + 50, rect.right - 12 - (rect.left + 300), rect.height - 76)
        pygame.draw.rect(c, SHADOW, card)
        pygame.draw.rect(c, FAINT, card, 1)
        x, y = card.left + 8, card.top + 8
        lv = U.level_of(p.upgrades, up.key)
        cur = up.levels[lv]
        f.draw(c, up.name, (x, y), TEXT, 1, SHADOW)
        y += 12
        for line in wrap(f, up.desc, card.width - 16):
            f.draw(c, line, (x, y), DIM, 1, SHADOW)
            y += 10
        y += 4
        f.draw(c, f"ACTUAL: {cur.name}", (x, y), CYAN, 1, SHADOW)
        f.draw(c, format_value(up, cur.value), (card.right - 8, y), CYAN, 1, SHADOW, "right")
        y += 12
        nxt = U.next_level(p.upgrades, up.key)
        if nxt is None:
            f.draw(c, "NIVEL MÁXIMO ALCANZADO", (x, y + 4), GOOD, 1, SHADOW)
            return
        f.draw(c, f"SIGUIENTE: {nxt.name}", (x, y), ACCENT, 1, SHADOW)
        f.draw(c, format_value(up, nxt.value), (card.right - 8, y), ACCENT, 1, SHADOW, "right")
        y += 16
        f.draw(c, "COSTE", (x, y), FAINT, 1)
        y += 11
        col = GOOD if p.credits >= nxt.credits else BAD
        f.draw(c, credits_text(nxt.credits), (x, y), col, 1, SHADOW)
        f.draw(c, f"TIENES {credits_text(p.credits)}", (card.right - 8, y), DIM, 1, SHADOW, "right")
        y += 11
        for m, q in nxt.minerals.items():
            have = p.inventory.count(m)
            c.blit(mineral_icon(m, 12), (x, y - 2))
            f.draw(c, f"{MINERALS[m].name} X{q}", (x + 16, y), GOOD if have >= q else BAD, 1, SHADOW)
            f.draw(c, f"TIENES {have}", (card.right - 8, y), DIM, 1, SHADOW, "right")
            y += 12
        if nxt.requires:
            y += 4
            f.draw(c, "REQUISITOS", (x, y), FAINT, 1)
            y += 11
            for k, need in nxt.requires.items():
                have = U.level_of(p.upgrades, k)
                done = have >= need
                f.draw(c, f"{'✓' if done else '✗'} {U.UPGRADES[k].name} NIVEL {need}", (x, y),
                       GOOD if done else BAD, 1, SHADOW)
                y += 11


# ---------------------------------------------------------------------------
# Barra rápida del HUD
# ---------------------------------------------------------------------------
def draw_hotbar(c, font, profile, x: int, bottom: int, label_t: float = 0.0) -> pygame.Rect:
    """Dibuja los 5 huecos (siempre visibles) con el activo resaltado. Devuelve su rectángulo."""
    slots = profile.slots
    cell, gap = 22, 2
    y = bottom - cell
    for i in range(IT.HOTBAR):
        r = pygame.Rect(x + i * (cell + gap), y, cell, cell)
        k = slots.slots[i]
        draw_slot(c, font, r, k, IT.quantity(profile, k) if k else 0, sel=i == slots.selected, number=i + 1)
    k = slots.selected_item
    if k is not None and label_t > 0:
        a = min(1.0, label_t / 0.4)
        col = tuple(int(v * a) for v in item_color(k))
        font.draw(c, IT.item_name(k), (x, y - 11), col, 1, SHADOW)
    return pygame.Rect(x, y, IT.HOTBAR * (cell + gap) - gap, cell)
