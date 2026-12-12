"""Interfaces modales de estilo sci-fi: terminal de estación e inventario.

Mientras un panel está abierto la simulación se detiene (como en la pausa).
Todos los paneles se manejan con teclado (W/S o flechas para elegir,
A/D o 1-3 para cambiar de pestaña, ENTER para la acción, ESC para cerrar) y
con el ratón (clic en filas, pestañas y botones).
"""
from __future__ import annotations

import math

import pygame
from pygame.math import Vector2

import settings as S
from economy import MINERALS, RARITY_COLORS, RARITY_NAMES, buy_ship, sell, sell_all, sell_price, set_active_ship
from pixelfont import PixelFont
from ship_designs import ABILITY_NAMES, SHIPS
from ship_render import draw_ship

TEXT = (226, 222, 236)
DIM = (128, 122, 156)
FAINT = (70, 64, 96)
SHADOW = (8, 6, 16)
ACCENT = (255, 196, 80)
CYAN = (110, 220, 255)
GOOD = (110, 230, 150)
BAD = (255, 100, 100)
PANEL = (12, 10, 24)
ROW_SEL = (34, 30, 60)

_icon_cache: dict = {}


# ---------------------------------------------------------------------------
# Iconos de minerales (procedurales)
# ---------------------------------------------------------------------------
def mineral_icon(key: str, size: int = 12) -> pygame.Surface:
    ck = (key, size)
    if ck in _icon_cache:
        return _icon_cache[ck]
    m = MINERALS[key]
    s = pygame.Surface((size, size), pygame.SRCALPHA)
    r = m.ramp
    k = size / 12.0

    def P(pts):
        return [(x * k, y * k) for x, y in pts]

    if m.shape == "nugget":
        body = P([(2, 7), (3, 3), (7, 2), (10, 4), (10, 8), (7, 10), (3, 10)])
        pygame.draw.polygon(s, SHADOW, body)
        pygame.draw.polygon(s, r[1], P([(3, 7), (4, 4), (7, 3), (9, 5), (9, 8), (7, 9), (4, 9)]))
        pygame.draw.polygon(s, r[2], P([(4, 5), (7, 3), (8, 5), (6, 6)]))
        pygame.draw.rect(s, r[3], (int(5 * k), int(4 * k), max(1, int(k)), max(1, int(k))))
    elif m.shape == "crystal":
        for x0, h, col in ((2, 6, r[1]), (7, 7, r[1]), (4, 9, r[2])):
            pts = P([(x0, 11), (x0, 11 - h + 2), (x0 + 1.5, 11 - h), (x0 + 3, 11 - h + 2), (x0 + 3, 11)])
            pygame.draw.polygon(s, SHADOW, pts, 0)
            inner = P([(x0 + 0.6, 10.6), (x0 + 0.6, 11 - h + 2.3), (x0 + 1.5, 11 - h + 0.8),
                       (x0 + 2.4, 11 - h + 2.3), (x0 + 2.4, 10.6)])
            pygame.draw.polygon(s, col, inner, 0)
        pygame.draw.line(s, r[3], (5.5 * k, 4 * k), (5.5 * k, 9 * k))
    elif m.shape == "shard":
        pts = P([(6, 1), (10, 8), (6, 11), (2, 7)])
        pygame.draw.polygon(s, SHADOW, pts)
        pygame.draw.polygon(s, r[1], P([(6, 2.2), (9, 8), (6, 10), (3, 7)]))
        pygame.draw.polygon(s, r[2], P([(6, 2.2), (7.5, 6), (6, 7), (3.5, 6.5)]))
        pygame.draw.line(s, r[3], (6 * k, 3 * k), (5 * k, 6 * k))
    elif m.shape == "orb":
        c = (6 * k, 6 * k)
        pygame.draw.circle(s, SHADOW, c, 5 * k)
        pygame.draw.circle(s, r[1], c, 4.2 * k)
        pygame.draw.circle(s, r[2], (5 * k, 5 * k), 2.6 * k)
        pygame.draw.circle(s, r[3], (4.4 * k, 4.4 * k), max(1, 1.0 * k))
    else:   # slab
        pts = P([(2, 6), (6, 2), (10, 6), (6, 10)])
        pygame.draw.polygon(s, SHADOW, pts)
        pygame.draw.polygon(s, r[1], P([(3, 6), (6, 3), (9, 6), (6, 9)]))
        pygame.draw.polygon(s, r[2], P([(3, 6), (6, 3), (6, 6)]))
        pygame.draw.line(s, r[3], (5 * k, 4 * k), (4 * k, 5 * k))
    _icon_cache[ck] = s
    return s


# ---------------------------------------------------------------------------
# Primitivas de interfaz
# ---------------------------------------------------------------------------
class Widgets:
    def __init__(self):
        self.font = PixelFont()
        self._veil = None

    def veil(self, c: pygame.Surface) -> None:
        if self._veil is None or self._veil.get_size() != c.get_size():
            self._veil = pygame.Surface(c.get_size(), pygame.SRCALPHA)
            self._veil.fill((4, 3, 12, 150))
        c.blit(self._veil, (0, 0))

    def panel(self, c, rect: pygame.Rect, title: str = "", accent=ACCENT) -> None:
        pygame.draw.rect(c, PANEL, rect)
        pygame.draw.rect(c, FAINT, rect, 1)
        x0, y0, x1, y1 = rect.left, rect.top, rect.right - 1, rect.bottom - 1
        L = 8
        for (ax, ay, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            pygame.draw.line(c, accent, (ax, ay), (ax + dx * L, ay))
            pygame.draw.line(c, accent, (ax, ay), (ax, ay + dy * L))
        if title:
            self.font.draw(c, title, (rect.left + 10, rect.top + 7), TEXT, 2, SHADOW)

    def button(self, c, rect: pygame.Rect, text: str, active=True, hot=False) -> pygame.Rect:
        col = ACCENT if active else FAINT
        pygame.draw.rect(c, (30, 24, 40) if hot else SHADOW, rect)
        pygame.draw.rect(c, col, rect, 1)
        self.font.draw(c, text, (rect.centerx, rect.centery - 4), col if active else DIM, 1, None, "center")
        return rect

    def bar(self, c, x, y, w, frac, col, h=4) -> None:
        pygame.draw.rect(c, SHADOW, (x - 1, y - 1, w + 2, h + 2))
        pygame.draw.rect(c, FAINT, (x - 1, y - 1, w + 2, h + 2), 1)
        fw = int(w * max(0.0, min(1.0, frac)))
        if fw > 0:
            pygame.draw.rect(c, col, (x, y, fw, h))


def credits_text(n: int) -> str:
    return f"¢ {n:,}".replace(",", ".")


# ---------------------------------------------------------------------------
# Panel base
# ---------------------------------------------------------------------------
class Panel:
    RECT = pygame.Rect(48, 26, 544, 300)

    def __init__(self, game):
        self.g = game
        self.w = Widgets()
        self.sel = 0
        self.tab = 0
        self.hits: list[tuple[pygame.Rect, tuple]] = []   # zonas clicables -> acción
        self.msg = ""
        self.msg_col = TEXT
        self.msg_t = 0.0
        self.closed = False

    @property
    def profile(self):
        return self.g.profile

    def say(self, text: str, col=TEXT) -> None:
        self.msg, self.msg_col, self.msg_t = text, col, 2.5
        if col == BAD:
            self.sound("error")

    def sound(self, name: str) -> None:
        au = getattr(self.g, "audio", None)
        if au is not None:
            au.play(name)

    def close(self) -> None:
        self.closed = True

    def tabs(self) -> tuple:
        return ()

    def rows(self) -> list:
        return []

    def activate(self, mod_all: bool = False) -> None:
        pass

    # Entrada -------------------------------------------------------------
    def handle_event(self, e) -> None:
        before = (self.sel, self.tab)
        self._handle(e)
        if (self.sel, self.tab) != before and not self.closed:
            self.sound("ui_move")

    def _handle(self, e) -> None:
        b = self.g.bindings
        if e.type == pygame.KEYDOWN:
            n = len(self.rows())
            if e.key == pygame.K_ESCAPE or b.matches("interact", e.key) or b.matches("inventory", e.key):
                self.close()
            elif e.key in (pygame.K_UP, pygame.K_w):
                self.sel = (self.sel - 1) % max(1, n)
            elif e.key in (pygame.K_DOWN, pygame.K_s):
                self.sel = (self.sel + 1) % max(1, n)
            elif e.key in (pygame.K_LEFT, pygame.K_a) and self.tabs():
                self.set_tab(self.tab - 1)
            elif e.key in (pygame.K_RIGHT, pygame.K_d) and self.tabs():
                self.set_tab(self.tab + 1)
            elif pygame.K_1 <= e.key <= pygame.K_9 and self.tabs():
                self.set_tab(e.key - pygame.K_1)
            elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.activate(mod_all=bool(e.mod & pygame.KMOD_SHIFT))
            else:
                self.on_key(e.key)
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            pos = Vector2(e.pos) / self.g.scale
            for rect, act in self.hits:
                if rect.collidepoint(pos.x, pos.y):
                    self.on_click(act)
                    break
        elif e.type == pygame.MOUSEWHEEL:
            n = len(self.rows())
            self.sel = (self.sel - e.y) % max(1, n)

    def on_key(self, key: int) -> None:
        pass

    def set_tab(self, i: int) -> None:
        if self.tabs():
            self.tab = i % len(self.tabs())
            self.sel = 0

    def on_click(self, act) -> None:
        kind = act[0]
        if kind == "tab":
            self.set_tab(act[1])
        elif kind == "row":
            if self.sel == act[1]:
                self.activate()
            self.sel = act[1]
        elif kind == "close":
            self.close()
        elif kind == "do":
            self.activate(mod_all=act[1] == "all")
        elif kind == "sell_all":
            self.sell_everything()

    def sell_everything(self) -> None:
        pass

    def update(self, dt: float) -> None:
        self.msg_t = max(0.0, self.msg_t - dt)

    # Dibujo --------------------------------------------------------------
    def draw_tabs(self, c, rect) -> int:
        x = rect.left + 10
        y = rect.top + 30
        for i, name in enumerate(self.tabs()):
            w = self.w.font.measure(name) + 16
            r = pygame.Rect(x, y, w, 13)
            active = i == self.tab
            pygame.draw.rect(c, ROW_SEL if active else SHADOW, r)
            pygame.draw.rect(c, ACCENT if active else FAINT, r, 1)
            self.w.font.draw(c, f"{i + 1} {name}", (r.centerx, r.top + 3), ACCENT if active else DIM, 1, None, "center")
            self.hits.append((r, ("tab", i)))
            x += w + 6
        return y + 20

    def draw_header_right(self, c, rect) -> None:
        f = self.w.font
        inv = self.profile.inventory
        f.draw(c, credits_text(self.profile.credits), (rect.right - 12, rect.top + 8), ACCENT, 2, SHADOW, "right")
        f.draw(c, f"CARGA {inv.count()}/{inv.capacity}", (rect.right - 12, rect.top + 30), DIM, 1, SHADOW, "right")

    def draw_footer(self, c, rect, hints: list) -> None:
        f = self.w.font
        y = rect.bottom - 16
        x = rect.left + 10
        for text, act, active in hints:
            w = f.measure(text) + 12
            r = pygame.Rect(x, y - 2, w, 12)
            if act is not None:
                self.w.button(c, r, text, active)
                self.hits.append((r, act))
            else:
                f.draw(c, text, (x, y), DIM, 1, SHADOW)
            x += w + 6
        if self.msg_t > 0:
            f.draw(c, self.msg, (rect.right - 12, y), self.msg_col, 1, SHADOW, "right")

    def draw_mineral_rows(self, c, rect, y, station=None, selectable=True) -> int:
        f = self.w.font
        items = self.profile.inventory.sorted_items()
        x = rect.left + 10
        cols = (x + 18, x + 140, x + 230, x + 290, x + 360)
        f.draw(c, "MINERAL", (cols[0], y), FAINT, 1)
        f.draw(c, "RAREZA", (cols[1], y), FAINT, 1)
        f.draw(c, "CANT.", (cols[2], y), FAINT, 1)
        f.draw(c, "PRECIO" if station else "VALOR", (cols[3], y), FAINT, 1)
        f.draw(c, "TOTAL", (cols[4], y), FAINT, 1)
        y += 12
        if not items:
            f.draw(c, "SIN MINERALES · EXPLORA LOS PLANETAS Y RECOGE YACIMIENTOS", (x, y + 6), DIM, 1, SHADOW)
            return y + 20
        self.sel = min(self.sel, len(items) - 1)
        for i, (m, q) in enumerate(items):
            r = pygame.Rect(x - 4, y - 2, rect.width - 20, 14)
            if selectable and i == self.sel:
                pygame.draw.rect(c, ROW_SEL, r)
                pygame.draw.rect(c, FAINT, r, 1)
            c.blit(mineral_icon(m.key), (x, y - 1))
            f.draw(c, m.name, (cols[0], y + 1), TEXT, 1, SHADOW)
            f.draw(c, RARITY_NAMES[m.rarity], (cols[1], y + 1), RARITY_COLORS[m.rarity], 1, SHADOW)
            f.draw(c, str(q), (cols[2], y + 1), TEXT, 1, SHADOW)
            price = sell_price(m.key, station) if station else m.value
            pc = TEXT
            tag = ""
            if station:
                mult = station.demand.get(m.key, 1.0)
                if mult > 1.01:
                    pc, tag = GOOD, " ▲"
                elif mult < 0.99:
                    pc, tag = BAD, " ▼"
            f.draw(c, f"¢{price}{tag}", (cols[3], y + 1), pc, 1, SHADOW)
            f.draw(c, f"¢{price * q}", (cols[4], y + 1), ACCENT, 1, SHADOW)
            self.hits.append((r, ("row", i)))
            y += 15
            if y > rect.bottom - 44:
                break
        return y


# ---------------------------------------------------------------------------
# Terminal de estación
# ---------------------------------------------------------------------------
class StationUI(Panel):
    def __init__(self, game, station):
        super().__init__(game)
        self.station = station

    def tabs(self) -> tuple:
        return ("VENDER", "NAVES", "INVENTARIO", "SUMINISTROS")

    def rows(self) -> list:
        if self.tab == 0:
            return self.profile.inventory.sorted_items()
        if self.tab == 1:
            return list(SHIPS.values())
        if self.tab == 3:
            return ["cell"]
        return []

    def on_key(self, key: int) -> None:
        if key == pygame.K_v and self.tab == 0:
            self.sell_everything()

    def sell_everything(self) -> None:
        gain = sell_all(self.profile, self.station)
        if gain:
            self.say(f"VENDIDO TODO · +{credits_text(gain)}", GOOD)
            self.g.on_trade("sell", gain)
        else:
            self.say("NO HAY NADA QUE VENDER", DIM)

    def activate(self, mod_all: bool = False) -> None:
        rows = self.rows()
        if not rows:
            return
        self.sel = min(self.sel, len(rows) - 1)
        if self.tab == 0:
            m, q = rows[self.sel]
            gain = sell(self.profile, m.key, q if mod_all else 1, self.station)
            if gain:
                self.say(f"+{credits_text(gain)} · {m.name}", GOOD)
                self.g.on_trade("sell", gain)
        elif self.tab == 1:
            d = rows[self.sel]
            p = self.profile
            if d.key in p.owned_ships:
                if p.active_ship == d.key:
                    self.say(f"{d.name} YA ES TU NAVE ACTIVA", DIM)
                else:
                    set_active_ship(p, d.key)
                    self.g.on_active_ship_changed(self.station)
                    self.say(f"{d.name} ES AHORA TU NAVE ACTIVA", CYAN)
            else:
                res = buy_ship(p, d)
                if res == "ok":
                    set_active_ship(p, d.key)
                    self.g.on_active_ship_changed(self.station)
                    self.g.on_trade("buy", d.price)
                    self.say(f"¡{d.name} COMPRADA! YA ESTÁ EN LA PLATAFORMA", GOOD)
                else:
                    self.say(f"CRÉDITOS INSUFICIENTES · FALTAN {credits_text(d.price - p.credits)}", BAD)
                    self.g.on_trade("denied", 0)
        elif self.tab == 3:
            import items as IT
            n, why = IT.buy_cells(self.profile, IT.CELL_MAX if mod_all else 1)
            if n:
                self.profile.slots.sync(self.profile)
                self.say(f"+{n} CELDA{'S' if n > 1 else ''} DE ENERGÍA", GOOD)
                self.g.on_trade("buy", n * IT.CELL_PRICE)
            elif why == "full":
                self.say(f"YA LLEVAS EL MÁXIMO ({IT.CELL_MAX})", DIM)
            else:
                self.say(f"CRÉDITOS INSUFICIENTES · CUESTA {credits_text(IT.CELL_PRICE)}", BAD)
                self.g.on_trade("denied", 0)

    def draw(self, c: pygame.Surface, t: float) -> None:
        self.hits = []
        self.w.veil(c)
        rect = self.RECT
        self.w.panel(c, rect, self.station.name, CYAN)
        f = self.w.font
        kind = "ESTACIÓN FLOTANTE" if getattr(self.station, "floating", False) else "ESTACIÓN COMERCIAL"
        log = getattr(self.g, "station_log", {}).get(self.station.name, {})
        f.draw(c, f"{kind} · {self.station.planet.name} · VISITAS {log.get('visits', 0)}",
               (rect.left + 10 + f.measure(self.station.name, 2) + 10, rect.top + 13), DIM, 1, SHADOW)
        self.draw_header_right(c, rect)
        y = self.draw_tabs(c, rect)
        if self.tab == 0:
            self.draw_mineral_rows(c, rect, y, self.station)
            items = self.profile.inventory.sorted_items()
            total = sum(sell_price(m.key, self.station) * q for m, q in items)
            self.draw_footer(c, rect, [("ENTER VENDER 1", ("do", "one"), bool(items)),
                                       ("SHIFT+ENTER VENDER LOTE", ("do", "all"), bool(items)),
                                       (f"V VENDER TODO (¢{total})", ("sell_all",), bool(items)),
                                       ("ESC SALIR", ("close",), True)])
        elif self.tab == 1:
            self.draw_ships(c, rect, y, t)
        elif self.tab == 3:
            self.draw_supplies(c, rect, y)
        else:
            draw_inventory_body(self, c, rect, y, self.station)
            self.draw_footer(c, rect, [("ESC SALIR", ("close",), True)])

    def draw_supplies(self, c, rect, y) -> None:
        import items as IT
        from inventory_ui import item_icon, wrap
        f = self.w.font
        p = self.profile
        x = rect.left + 10
        r = pygame.Rect(x - 4, y - 2, rect.width - 20, 44)
        pygame.draw.rect(c, ROW_SEL, r)
        pygame.draw.rect(c, FAINT, r, 1)
        self.hits.append((r, ("row", 0)))
        c.blit(item_icon(IT.CELL, 36), (x, y + 2))
        f.draw(c, IT.SPECIAL[IT.CELL].name, (x + 44, y + 4), TEXT, 1, SHADOW)
        f.draw(c, f"LLEVAS {p.cells}/{IT.CELL_MAX}", (x + 44, y + 16), CYAN, 1, SHADOW)
        ok = p.credits >= IT.CELL_PRICE and p.cells < IT.CELL_MAX
        f.draw(c, credits_text(IT.CELL_PRICE), (r.right - 8, y + 4), ACCENT if ok else BAD, 1, SHADOW, "right")
        ly = y + 52
        for line in wrap(f, IT.SPECIAL[IT.CELL].desc + ". SE USA DESDE LA BARRA RÁPIDA (1-5 Y USAR) O EL INVENTARIO",
                         rect.width - 24):
            f.draw(c, line, (x, ly), DIM, 1, SHADOW)
            ly += 11
        self.draw_footer(c, rect, [("ENTER COMPRAR 1", ("do", "one"), ok),
                                   ("SHIFT+ENTER LLENAR", ("do", "all"), ok), ("ESC SALIR", ("close",), True)])

    def draw_ships(self, c, rect, y, t) -> None:
        f = self.w.font
        p = self.profile
        x = rect.left + 10
        ships = list(SHIPS.values())
        self.sel = min(self.sel, len(ships) - 1)
        for i, d in enumerate(ships):
            r = pygame.Rect(x - 4, y - 2, 196, 22)
            if i == self.sel:
                pygame.draw.rect(c, ROW_SEL, r)
                pygame.draw.rect(c, FAINT, r, 1)
            f.draw(c, d.name, (x, y + 1), TEXT, 1, SHADOW)
            f.draw(c, d.role, (x, y + 11), DIM, 1, SHADOW)
            if d.key == p.active_ship:
                tag, col = "ACTIVA", CYAN
            elif d.key in p.owned_ships:
                tag, col = "EN PROPIEDAD", GOOD
            else:
                tag, col = credits_text(d.price), ACCENT if p.credits >= d.price else BAD
            f.draw(c, tag, (x + 186, y + 1), col, 1, SHADOW, "right")
            self.hits.append((r, ("row", i)))
            y += 25
        # Ficha de la nave elegida, comparada con la activa.
        d = ships[self.sel]
        cur = SHIPS[p.active_ship]
        card = pygame.Rect(rect.left + 214, rect.top + 50, rect.width - 226, rect.height - 76)
        pygame.draw.rect(c, SHADOW, card)
        pygame.draw.rect(c, FAINT, card, 1)
        bob = math.sin(t * 2.0) * 2
        draw_ship(c, d, Vector2(card.centerx, card.top + 40 + bob), Vector2(1, 0), 2.6, t, gear=0.0,
                  thrust=0.45 + 0.15 * math.sin(t * 5), light=0.9)
        f.draw(c, d.name + " · " + d.role, (card.left + 8, card.top + 76), TEXT, 1, SHADOW)
        stats = [("VELOCIDAD", d.speed, cur.speed, 2000, "U/S"), ("COMBUSTIBLE", d.fuel, cur.fuel, 300, ""),
                 ("BODEGA", d.cargo, cur.cargo, 100, "U")]
        sy = card.top + 92
        for name, v, cv, mx, unit in stats:
            f.draw(c, name, (card.left + 8, sy), DIM, 1, SHADOW)
            self.w.bar(c, card.left + 90, sy + 2, 120, v / mx, CYAN)
            diff = v - cv
            dcol = GOOD if diff > 0 else (BAD if diff < 0 else DIM)
            dtxt = f"{'+' if diff > 0 else ''}{diff:.0f}" if diff else "="
            f.draw(c, f"{v:.0f}{unit}", (card.left + 218, sy), TEXT, 1, SHADOW)
            f.draw(c, dtxt, (card.right - 8, sy), dcol, 1, SHADOW, "right")
            sy += 13
        ab = ", ".join(ABILITY_NAMES.get(a, a) for a in d.abilities) or "NINGUNA"
        f.draw(c, "HABILIDADES: " + ab, (card.left + 8, sy + 2), ACCENT if d.abilities else DIM, 1, SHADOW)
        f.draw(c, d.description, (card.left + 8, sy + 14), DIM, 1, SHADOW)
        if d.key in p.owned_ships:
            action = "ENTER USAR ESTA NAVE" if d.key != p.active_ship else "NAVE ACTIVA"
            ok = d.key != p.active_ship
        else:
            action, ok = f"ENTER COMPRAR {credits_text(d.price)}", p.credits >= d.price
        self.draw_footer(c, rect, [(action, ("do", "one"), ok), ("ESC SALIR", ("close",), True)])


# ---------------------------------------------------------------------------
# Inventario (I)
# ---------------------------------------------------------------------------
def draw_inventory_body(panel: Panel, c, rect, y, station=None) -> None:
    f = panel.w.font
    p = panel.profile
    inv = p.inventory
    x = rect.left + 10
    f.draw(c, f"CAPACIDAD {inv.count()}/{inv.capacity}  (MOCHILA {S.BACKPACK_CAPACITY} + BODEGA "
              f"{inv.capacity - S.BACKPACK_CAPACITY})", (x, y), DIM, 1, SHADOW)
    panel.w.bar(c, x + 300, y + 2, 120, inv.count() / max(1, inv.capacity), ACCENT if inv.free else BAD)
    y += 14
    # Rejilla de minerales con icono grande.
    cells = inv.sorted_items()
    cw, ch = 104, 44
    for i, (m, q) in enumerate(cells):
        cx = x + (i % 5) * (cw + 2)
        cy = y + (i // 5) * (ch + 2)
        r = pygame.Rect(cx, cy, cw, ch)
        pygame.draw.rect(c, SHADOW, r)
        pygame.draw.rect(c, RARITY_COLORS[m.rarity] if i == panel.sel and panel.tab == 2 else FAINT, r, 1)
        c.blit(mineral_icon(m.key, 24), (cx + 4, cy + 4))
        f.draw(c, m.name, (cx + 32, cy + 5), TEXT, 1, SHADOW)
        f.draw(c, f"X{q}", (cx + 32, cy + 16), ACCENT, 1, SHADOW)
        f.draw(c, RARITY_NAMES[m.rarity], (cx + 4, cy + 32), RARITY_COLORS[m.rarity], 1, SHADOW)
        price = sell_price(m.key, station) if station else m.value
        f.draw(c, f"¢{price}", (cx + cw - 4, cy + 32), DIM, 1, SHADOW, "right")
    if not cells:
        f.draw(c, "INVENTARIO VACÍO", (x, y + 4), DIM, 1, SHADOW)
    gy = y + max(1, math.ceil(len(cells) / 5)) * (ch + 2) + 8
    total = sum((sell_price(m.key, station) if station else m.value) * q for m, q in cells)
    f.draw(c, f"VALOR ESTIMADO {credits_text(total)}", (x, gy), ACCENT, 1, SHADOW)
    ship = SHIPS[p.active_ship]
    f.draw(c, f"NAVE ACTIVA: {ship.name} · BODEGA {ship.cargo} · NAVES {len(p.owned_ships)}/{len(SHIPS)}",
           (x, gy + 12), CYAN, 1, SHADOW)
    f.draw(c, f"MINERALES RECOGIDOS {p.collected} · VENDIDOS {p.sold} · GANADO {credits_text(p.earned)}",
           (x, gy + 24), DIM, 1, SHADOW)


# ---------------------------------------------------------------------------
# Navegación de la nave (elegir destino)
# ---------------------------------------------------------------------------
KIND_NAMES = {"planet": "PLANETA", "moon": "LUNA", "asteroid": "ASTEROIDE", "gas": "GIGANTE GASEOSO"}


class NavigationUI(Panel):
    def __init__(self, game):
        super().__init__(game)
        self._rows = None

    def rows(self) -> list:
        if self._rows is None:
            g = self.g
            ship = g.ship
            out = []
            for p in g.world.planets:
                if not g.world.can_land(p) or p is ship.planet:
                    continue
                st = g.world.station_on(p)
                d = (p.center - ship.pos).length() - p.max_radius
                out.append((p, st, d, ship.trip_fuel(g.world, p)))
            out.sort(key=lambda r: r[2])
            self._rows = out
        return self._rows

    def activate(self, mod_all: bool = False) -> None:
        rows = self.rows()
        if not rows:
            return
        p, st, d, cost = rows[min(self.sel, len(rows) - 1)]
        res = self.g.launch_ship(p, st)
        if res == "ok":
            self.close()
        elif res == "fuel":
            self.say("COMBUSTIBLE INSUFICIENTE · REPOSTA EN UNA ESTACIÓN O AL SOL", BAD)

    def draw(self, c: pygame.Surface, t: float) -> None:
        self.hits = []
        self.w.veil(c)
        rect = self.RECT
        ship = self.g.ship
        d = ship.design
        self.w.panel(c, rect, "NAVEGACIÓN", CYAN)
        f = self.w.font
        f.draw(c, f"{d.name} · DESDE {ship.planet.name if ship.planet else 'ESPACIO'}",
               (rect.left + 10 + f.measure("NAVEGACIÓN", 2) + 10, rect.top + 13), DIM, 1, SHADOW)
        f.draw(c, "COMBUSTIBLE", (rect.right - 150, rect.top + 10), DIM, 1, SHADOW)
        self.w.bar(c, rect.right - 150, rect.top + 22, 136, ship.fuel / d.fuel, ACCENT)
        f.draw(c, f"{ship.fuel:.0f}/{d.fuel:.0f} · ALCANCE {ship.range_left() / 1000:.1f}K U", (rect.right - 12, rect.top + 30),
               TEXT, 1, SHADOW, "right")
        rows = self.rows()
        x, y = rect.left + 10, rect.top + 46
        f.draw(c, "DESTINO", (x + 2, y), FAINT, 1)
        f.draw(c, "DIST.", (x + 150, y), FAINT, 1)
        f.draw(c, "COMB.", (x + 200, y), FAINT, 1)
        y += 12
        self.sel = min(self.sel, max(0, len(rows) - 1))
        first = max(0, min(self.sel - 8, len(rows) - 17))
        for i in range(first, min(len(rows), first + 17)):
            p, st, dist, cost = rows[i]
            r = pygame.Rect(x - 4, y - 2, 252, 13)
            if i == self.sel:
                pygame.draw.rect(c, ROW_SEL, r)
                pygame.draw.rect(c, FAINT, r, 1)
            ok = cost <= ship.fuel
            pygame.draw.rect(c, p.biome.atmosphere, (x, y + 2, 4, 4))
            mark = " ▼" if p.kind == "gas" else (" ¢" if st else "")
            f.draw(c, p.name + mark, (x + 8, y), TEXT if ok else DIM, 1, SHADOW)
            f.draw(c, f"{dist / 1000:.1f}K", (x + 150, y), DIM, 1, SHADOW)
            f.draw(c, f"{cost:.0f}", (x + 200, y), GOOD if ok else BAD, 1, SHADOW)
            self.hits.append((r, ("row", i)))
            y += 13
        # Mapa esquemático del sistema con la ruta.
        card = pygame.Rect(rect.left + 270, rect.top + 46, rect.width - 282, rect.height - 72)
        pygame.draw.rect(c, SHADOW, card)
        pygame.draw.rect(c, FAINT, card, 1)
        w = self.g.world
        ext = max((p.center.length() + p.max_radius) for p in w.planets) * 1.05
        scale = min(card.width, card.height) / (2 * ext)
        cen = Vector2(card.center)

        def mp(v):
            return cen + Vector2(v) * scale

        for p in w.planets:
            if p.kind in ("planet", "gas") or p.kind == "star":
                rr = p.center.length() * scale
                if rr > 3 and p.kind != "star":
                    pygame.draw.circle(c, (30, 28, 50), (int(cen.x), int(cen.y)), int(rr), 1)
        belt = getattr(w, "belt", None)
        if belt is not None:
            for rad in (belt.inner, belt.outer):
                pygame.draw.circle(c, (60, 50, 40), (int(cen.x), int(cen.y)), int(rad * scale), 1)
        for p in w.planets:
            q = mp(p.center)
            if p.kind == "star":
                pygame.draw.circle(c, (255, 200, 90), (int(q.x), int(q.y)), 4)
            else:
                rad = 2 if p.kind in ("planet", "gas") else 1
                pygame.draw.circle(c, p.biome.atmosphere, (int(q.x), int(q.y)), rad)
        if rows:
            p, st, dist, cost = rows[self.sel]
            a, b = mp(ship.pos), mp(p.center)
            route = [ship.pos] + [wp for wp in plan_route_for_ui(self.g, p) if wp is not None] + [p.center]
            prev = mp(route[0])
            for v in route[1:]:
                cur = mp(v)
                n = max(2, int((cur - prev).length() / 3))
                for k in range(n):
                    if (k + int(t * 8)) % 2 == 0:
                        q = prev.lerp(cur, k / n)
                        c.set_at((int(q.x), int(q.y)), ACCENT)
                prev = cur
            pygame.draw.circle(c, ACCENT, (int(b.x), int(b.y)), 4, 1)
            pygame.draw.circle(c, CYAN, (int(a.x), int(a.y)), 2)
            f.draw(c, f"{p.name} · {KIND_NAMES.get(p.kind, '')}", (card.left + 6, card.top + 5), TEXT, 1, SHADOW)
            if p.kind == "gas":
                sky = next((s for s in self.g.world.sky_stations if s.planet is p), None)
                f.draw(c, "DESCENSO ATMOSFÉRICO · SIN SUPERFICIE", (card.left + 6, card.top + 16), ACCENT, 1, SHADOW)
                f.draw(c, (f"ESTACIÓN FLOTANTE {sky.name}" if sky else "SIN ESTACIÓN") +
                       f" · PROF. NOMINAL {ship.design.depth_rating:.0f} U", (card.left + 6, card.top + 27),
                       GOOD if sky else DIM, 1, SHADOW)
            else:
                f.draw(c, ("ESTACIÓN " + st.name) if st else "SIN ESTACIÓN", (card.left + 6, card.top + 16),
                       GOOD if st else DIM, 1, SHADOW)
            eta = dist / d.speed + 6
            f.draw(c, f"TIEMPO ESTIMADO {eta:.0f} S", (card.left + 6, card.bottom - 12), DIM, 1, SHADOW)
        self.draw_footer(c, rect, [("ENTER DESPEGAR", ("do", "one"), bool(rows)), ("ESC CERRAR", ("close",), True)])


def plan_route_for_ui(game, dest):
    from ships import plan_route
    return plan_route(game.world, game.ship.pos, dest, game.ship.planet)


# ---------------------------------------------------------------------------
# Ajustes (Etapa 8): gráficos, audio, juego y controles
# ---------------------------------------------------------------------------
YES_NO = ("NO", "SÍ")
GAS_FX_NAMES = ("SIN VELO", "VELO", "VELO + BANDAS")
LEVEL_NAMES = ("BAJA", "MEDIA", "ALTA")

# opción -> (etiqueta, tipo, parámetros)
OPTION_ROWS = {
    "scale": ("RESOLUCIÓN (ESCALA DE VENTANA)", "int", (1, 4)),
    "fullscreen": ("PANTALLA COMPLETA", "bool", None),
    "fps_cap": ("LÍMITE DE FPS", "choice", None),
    "show_fps": ("CONTADOR DE FPS", "bool", None),
    "gas_fx": ("EFECTOS DEL GIGANTE GASEOSO", "int", (0, 2)),
    "belt_density": ("DENSIDAD DEL CINTURÓN", "int", (0, 2)),
    "shadows": ("SOMBRAS PROYECTADAS", "bool", None),
    "ambient": ("PARTÍCULAS AMBIENTALES Y VIENTO", "int", (0, 2)),
    "perf_overlay": ("INFORMACIÓN DE RENDIMIENTO (F3)", "bool", None),
    "master": ("VOLUMEN GENERAL", "vol", None),
    "sfx": ("EFECTOS", "vol", None),
    "music": ("MÚSICA", "vol", None),
    "mute": ("SILENCIAR TODO", "bool", None),
    "camera_rotate": ("CÁMARA ROTATIVA (GIRA CON EL ROBOT)", "bool", None),
    "show_help": ("AYUDA EN PANTALLA", "bool", None),
    "screen_shake": ("TEMBLOR DE CÁMARA", "bool", None),
    "ui_anim": ("TRANSICIONES DE MENÚ", "bool", None),
}
SETTINGS_TABS = (
    ("GRÁFICOS", ("scale", "fullscreen", "fps_cap", "show_fps", "gas_fx", "belt_density", "shadows", "ambient",
                  "perf_overlay")),
    ("AUDIO", ("master", "sfx", "music", "mute")),
    ("JUEGO", ("camera_rotate", "show_help", "screen_shake", "ui_anim")),
    ("CONTROLES", None),
)


class SettingsUI(Panel):
    """Cada cambio se aplica al momento (Game.apply_options) y se guarda al cerrar."""

    def __init__(self, game):
        super().__init__(game)
        self.capture = None          # acción que espera una tecla nueva

    @property
    def opts(self):
        return self.g.options

    def tabs(self) -> tuple:
        return tuple(name for name, _ in SETTINGS_TABS)

    def rows(self) -> list:
        from controls import ACTIONS
        keys = SETTINGS_TABS[self.tab][1]
        if keys is None:
            return [("action", a) for a in ACTIONS] + [("reset", None)]
        return [("option", k) for k in keys]

    def value_text(self, key: str) -> str:
        v = getattr(self.opts, key)
        kind = OPTION_ROWS[key][1]
        if kind == "bool":
            return YES_NO[int(v)]
        if kind == "vol":
            return f"{round(v * 100):d} %"
        if key == "scale":
            return f"X{v}  ({S.CANVAS_W * v}X{S.CANVAS_H * v})"
        if key == "fps_cap":
            return "SIN LÍMITE" if v == 0 else str(v)
        if key == "gas_fx":
            return GAS_FX_NAMES[v]
        if key == "belt_density":
            return LEVEL_NAMES[v]
        if key == "ambient":
            return ("NO", "POCAS", "MUCHAS")[v]
        return str(v)

    def change(self, key: str, delta: int, wrap: bool = False) -> None:
        from options import FPS_CAPS
        o = self.opts
        kind, par = OPTION_ROWS[key][1], OPTION_ROWS[key][2]
        v = getattr(o, key)
        if kind == "bool":
            v = not v
        elif kind == "vol":
            v = round(v + 0.1 * delta, 2)
            v = (0.0 if v > 1.001 else 1.0 if v < -0.001 else v) if wrap else max(0.0, min(1.0, v))
        elif kind == "choice":
            i = FPS_CAPS.index(v) if v in FPS_CAPS else 0
            i = (i + delta) % len(FPS_CAPS) if wrap else max(0, min(len(FPS_CAPS) - 1, i + delta))
            v = FPS_CAPS[i]
        else:
            lo, hi = par
            v = v + delta
            v = (lo + (v - lo) % (hi - lo + 1)) if wrap else max(lo, min(hi, v))
        if v == getattr(o, key):
            return
        setattr(o, key, v)
        msg = self.g.apply_options(window=key in ("scale", "fullscreen"))
        if msg:
            self.say(msg, BAD)
        self.sound("ui_move")

    def activate(self, mod_all: bool = False) -> None:
        rows = self.rows()
        kind, key = rows[min(self.sel, len(rows) - 1)]
        if kind == "option":
            self.change(key, 1, wrap=True)
        elif kind == "action":
            self.capture = key
            self.sound("ui_open")
        elif kind == "reset":
            self.g.bindings.reset()
            self.say("TECLAS PREDETERMINADAS RESTAURADAS", GOOD)

    def close(self) -> None:
        self.capture = None
        self.g.save_options()
        self.closed = True

    def _handle(self, e) -> None:
        if e.type == pygame.KEYDOWN and self.capture is not None:
            if e.key == pygame.K_ESCAPE:
                self.say("CANCELADO", DIM)
            else:
                from controls import ACTIONS
                self.g.bindings.rebind(self.capture, e.key)
                self.say(f"{ACTIONS[self.capture][0]}: {self.g.bindings.label(self.capture, True)}", GOOD)
                self.sound("ui_close")
            self.capture = None
            return
        if e.type == pygame.KEYDOWN:
            n = len(self.rows())
            row = self.rows()[min(self.sel, n - 1)]
            if e.key == pygame.K_ESCAPE:
                self.close()
            elif e.key in (pygame.K_UP, pygame.K_w):
                self.sel = (self.sel - 1) % n
            elif e.key in (pygame.K_DOWN, pygame.K_s):
                self.sel = (self.sel + 1) % n
            elif e.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d) and row[0] == "option":
                self.change(row[1], 1 if e.key in (pygame.K_RIGHT, pygame.K_d) else -1)
            elif e.key == pygame.K_TAB or (pygame.K_1 <= e.key <= pygame.K_4):
                self.set_tab(self.tab + 1 if e.key == pygame.K_TAB else e.key - pygame.K_1)
            elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.activate()
            return
        super()._handle(e)

    def draw(self, c: pygame.Surface, t: float) -> None:
        from controls import ACTIONS
        self.hits = []
        self.w.veil(c)
        rect = self.RECT
        self.w.panel(c, rect, "AJUSTES", CYAN)
        f = self.w.font
        y = self.draw_tabs(c, rect)
        rows = self.rows()
        self.sel = min(self.sel, len(rows) - 1)
        visible = (rect.bottom - 30 - y) // 14
        first = max(0, min(self.sel - visible + 1, len(rows) - visible))
        x = rect.left + 10
        for i in range(first, min(len(rows), first + visible)):
            kind, key = rows[i]
            r = pygame.Rect(x - 4, y - 2, rect.width - 20, 13)
            if i == self.sel:
                pygame.draw.rect(c, ROW_SEL, r)
                pygame.draw.rect(c, FAINT, r, 1)
            if kind == "option":
                f.draw(c, OPTION_ROWS[key][0], (x, y + 1), TEXT, 1, SHADOW)
                val = self.value_text(key)
                if i == self.sel and OPTION_ROWS[key][1] != "bool":
                    val = "< " + val + " >"
                f.draw(c, val, (rect.right - 16, y + 1), ACCENT, 1, SHADOW, "right")
                if OPTION_ROWS[key][1] == "vol":
                    self.w.bar(c, rect.right - 190, y + 2, 60, getattr(self.opts, key), CYAN, 3)
            elif kind == "action":
                f.draw(c, ACTIONS[key][0], (x, y + 1), TEXT, 1, SHADOW)
                txt = "PULSA UNA TECLA... (ESC CANCELA)" if self.capture == key else self.g.bindings.label(key)
                f.draw(c, txt, (rect.right - 16, y + 1), GOOD if self.capture == key else ACCENT, 1, SHADOW, "right")
            else:
                f.draw(c, "RESTAURAR TECLAS PREDETERMINADAS", (x, y + 1), CYAN, 1, SHADOW)
            self.hits.append((r, ("row", i)))
            y += 14
        hint = ("▲▼ ELEGIR · < > CAMBIAR" if SETTINGS_TABS[self.tab][1] is not None
                else "▲▼ ELEGIR · ENTER REASIGNAR TECLA")
        self.draw_footer(c, rect, [("ESC GUARDAR Y CERRAR", ("close",), True), ("TAB / 1-4 PESTAÑA", None, False),
                                   (hint, None, False)])
