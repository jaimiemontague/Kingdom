"""A paused, centered room with inspectable goods and the people actually inside."""
from __future__ import annotations

from typing import Any

import pygame

from game.graphics import interior_art
from game.ui.building_renderers import normalize_building_type_key
from game.ui.guild_chat import GuildChat
from game.ui.chat_panel import _wrap_text
from game.ui.interior_content import Exhibit, exhibits
from game.ui.interior_hosts import BEERS, HOSTS, host_for
from game.ui.interior_visit import Choice, RoomVisit, VisitBook
from game.ui.theme import UITheme

_INK = (22, 17, 16)
_BRONZE = (142, 99, 56)
_GOLD = (247, 198, 114)
_IVORY = (255, 240, 206)
_MUTED = (211, 195, 169)


def _building_interior_heading(building: Any) -> str:
    key = normalize_building_type_key(getattr(building, "building_type", "building"))
    pretty = getattr(getattr(building, "poi_def", None), "display_name", None)
    return f"{pretty or key.replace('_', ' ').title()} - Interior"


def _visitor_name(person) -> str:
    return getattr(person, "name", None) or f"Peasant {str(person.entity_id).lstrip('p0')}"


def _text(surface, font, text, color, x, y, *, width=None, align="left", shadow=False):
    if width is not None and font.size(text)[0] > width:
        while text and font.size(text + "...")[0] > width:
            text = text[:-1]
        text += "..."
    label = font.render(text, True, color)
    rect = label.get_rect()
    setattr(rect, "mid" + align if align != "center" else "center", (x, y))
    if shadow:
        surface.blit(font.render(text, True, (0, 0, 0)), rect.move(1, 2))
    surface.blit(label, rect)


def _frame(surface, rect, color, active=False):
    pygame.draw.rect(surface, (10, 7, 6), rect.inflate(4, 4), 2)
    pygame.draw.rect(surface, color, rect, 2 if active else 1)
    for x, dx in ((rect.left, 1), (rect.right - 1, -1)):
        for y, dy in ((rect.top, 1), (rect.bottom - 1, -1)):
            pygame.draw.lines(surface, _IVORY if active else _GOLD, False,
                              [(x + dx * 6, y), (x, y), (x, y + dy * 6)])


def _row(bounds, count, size, y, gap):
    x = bounds.centerx - (count * size + (count - 1) * gap) // 2
    return [pygame.Rect(x + i * (size + gap), y, size, size) for i in range(count)]


class BuildingInteriorOverlay:
    """Keep input geometry in HUD pixels, including in the Ursina viewer."""

    def __init__(self, theme: UITheme) -> None:
        self.was_paused = False
        self._theme = theme
        self._overlay = None
        self._fonts = {}
        self.chat = None
        self._book = VisitBook()
        self._session = None
        self.hide()

    def show(self, building: Any, *, engine=None) -> None:
        self.hide()
        self._building = building
        session = getattr(engine, "economy", None)
        if session is not self._session:
            self._book = VisitBook()
            self._session = session
        self.visit = RoomVisit(building, engine, self._book)
        self.visible = True
        self.was_paused = bool(getattr(engine, "paused", False))
        # A hero's inside flag can be set even when the building's roster is full.
        # Workers sheltering in the castle use their own flag. Scan once on entry.
        extra = [h for h in getattr(engine, "heroes", ())
                 if h.is_inside_building and h.inside_building is building]
        if building.building_type == "castle":
            extra.extend(p for p in getattr(engine, "peasants", ()) if p.is_inside_castle)
        self._extra_people = tuple(extra)

    def talk_to(self, hero, panel, available):
        """Keep every visitor conversation in the paused room."""
        if hero not in self._people():
            return False
        if self.chat is None:
            self.chat = GuildChat(panel, available)
        self.chat.talk_to(hero)
        self._selection = hero
        self._signature = None
        return True

    def close_chat(self):
        if self.chat is None:
            return False
        self.chat.panel.end_conversation()
        self.chat = None
        self._selection = None
        self._signature = None
        return True

    def hide(self) -> None:
        self.close_chat()
        self.visible = False
        self._building = None
        self.visit = None
        self._buttons = {}
        self._extra_people = ()
        self._close_rect = None
        self._visitor_rects = []
        self._item_rects = []
        self._selection = None
        self._card = None
        self._signature = None

    def back(self):
        """Escape closes only the top layer, preserving the original pause state."""
        if self.close_chat():
            return True
        engine = self.visit.engine
        if getattr(engine, "building_panel", None):
            for panel in (engine.build_catalog_panel, engine.building_panel.quest_create_panel,
                          engine.hud.quest_journal):
                if panel.visible:
                    panel.close()
                    return True
        if not self.visit.page:
            return False
        self._choose("manage" if self.visit.page in ("walls", "tax") else "")
        return True

    def _choose(self, key):
        self._selection = None
        self._signature = None
        self._buttons.clear()
        self._item_rects.clear()
        self._visitor_rects.clear()
        self.visit.choose(key, self._people())

    def _people(self):
        people = list(getattr(self._building, "occupants", ()))
        for person in self._extra_people:
            if person not in people and (getattr(person, "inside_building", None) is self._building
                                         or getattr(person, "is_inside_castle", False)):
                people.append(person)
        return tuple(p for p in people if getattr(p, "is_alive", True))

    def _font(self, size, *, title=False):
        key = size, title
        if key not in self._fonts:
            family = "georgia,dejavuserif,serif" if title else "tahoma,dejavusans,sans"
            self._fonts[key] = pygame.font.SysFont(family, size, bold=title)
        return self._fonts[key]

    def render(self, surface: pygame.Surface, cursor_pos=None) -> None:
        if not self.visible:
            return
        sw, sh = surface.get_size()
        if self._overlay is None or self._overlay.get_size() != (sw, sh):
            self._overlay = pygame.Surface((sw, sh), pygame.SRCALPHA)
            self._overlay.fill((6, 5, 8, 180))
        surface.blit(self._overlay, (0, 0))
        mouse = cursor_pos if cursor_pos is not None else pygame.mouse.get_pos()
        people = self._people()
        if self.chat and self.chat.panel.hero_target not in people:
            self.close_chat()
        goods = () if self.chat or self.visit.page else exhibits(self._building)
        if self._selection and self._selection not in goods and self._selection not in people:
            self._selection = None
        # Only redraw type, icons and borders on a visual change. All of this
        # work is scoped to the open modal, where the simulation is paused.
        hover = next((key for key, rect in self._buttons.items() if rect.collidepoint(mouse)), None)
        if hover is None and not self.visit.page:
            hover = next((obj for rect, obj in self._visitor_rects + self._item_rects
                          if rect.collidepoint(mouse)), None)
        closing = bool(self._close_rect and self._close_rect.collidepoint(mouse))
        walls = getattr(getattr(self.visit.engine, "building_panel", None), "walls", None)
        signature = (sw, sh, people, goods, self._selection, hover, closing, self.visit.gold,
                     getattr(walls, "plan", None) if self.visit.page == "walls" else None,
                     getattr(self._building, "is_under_attack", False),
                     getattr(self._building, "research_in_progress", None))
        if self._signature != signature:
            self._draw(surface, people, goods, mouse)
            self._signature = signature
        surface.blit(self._card, self._bounds)
        if self.chat:
            anchor = next(r for r, hero in self._visitor_rects if hero is self.chat.panel.hero_target)
            self.chat.render(surface, self._bounds, anchor, self._footer, mouse,
                             self._font(14 if self._footer < 100 else 17),
                             self._font(15 if self._footer < 100 else 18, title=True))
        panel = getattr(self.visit.engine, "building_panel", None)
        if panel and panel.quest_create_panel.visible:
            panel.quest_create_panel.update_hover(mouse)
            panel.quest_create_panel.render(surface, self.visit.economy)

    def _draw(self, surface, people, goods, mouse):
        sw, sh = surface.get_size()
        compact = sw < 860 or sh < 620
        foot = (94 if compact else 116) if self.chat else (124 if compact else 158)
        self._footer = foot
        self._buttons.clear()
        w = max(1, min(1100, sw - 34, int((sh - foot - 38) * 2.16)))
        h = max(1, min(w // 2, sh - foot - 38))
        self._card = canvas = pygame.Surface((w + 12, h + foot + 12))
        self._bounds = canvas.get_rect(center=(sw // 2, sh // 2))
        offset = self._bounds.topleft
        canvas.fill(_INK)
        scene = pygame.Rect(6, 6, w, h)
        building = self._building
        kind = normalize_building_type_key(building.building_type)
        if self.visit.page:
            self._close_rect = None
            canvas.blit(interior_art.backdrop(kind, w, h + foot), scene)
            canvas.fill((150, 150, 150), scene.inflate(0, 2 * foot), special_flags=pygame.BLEND_RGB_MULT)
            _frame(canvas, canvas.get_rect().inflate(-4, -4), _BRONZE)
            self._draw_choices(canvas, mouse, compact)
            return
        canvas.blit(interior_art.backdrop(kind, w, h), scene)
        _frame(canvas, canvas.get_rect().inflate(-4, -4), _BRONZE)
        pygame.draw.line(canvas, _BRONZE, scene.bottomleft, scene.bottomright)
        title = _building_interior_heading(building).removesuffix(" - Interior")
        pad = 16 if compact else 25
        left, right = scene.left + pad, scene.right - pad
        body = self._font(14 if compact else 17)
        small = self._font(13 if compact else 15)
        close = pygame.Rect(right - 88, 21, 88, 33)
        self._close_rect = close.move(offset)
        hot = self._close_rect.collidepoint(mouse)
        pygame.draw.rect(canvas, (78, 51, 27) if hot else _INK, close)
        pygame.draw.rect(canvas, _GOLD if hot else _BRONZE, close, 1)
        _text(canvas, small, "Leave  ×", _IVORY, *close.center, align="center")
        _text(canvas, self._font(23 if compact else 32, title=True), title, _IVORY,
              left, 32 if compact else 42, width=close.left - left - 12, shadow=True)
        count = len(people)
        sub = f"{count} visitor{'s' if count != 1 else ''}" if count else "No visitors"
        if kind == "inn" and not count:
            sub = "No visiting heroes"
        research = getattr(building, "research_in_progress", None)
        if research:
            sub += f"    /    Researching {research}"
        under_attack = getattr(building, "is_under_attack", False)
        if under_attack:
            sub = "UNDER ATTACK    /    " + sub
        _text(canvas, body, sub, (255, 136, 97) if under_attack else _GOLD,
              left + 1, 59 if compact else 76, width=w - 2 * pad, shadow=True)

        # The shelf sits across the foreground. All eleven market goods fit
        # in one row even on the 640 x 480 HUD.
        gap = 6 if compact else 11
        tile = max(8, min(62 if compact else 84, (w - 2 * pad + gap) // max(1, len(goods)) - gap))
        shop = kind in ("marketplace", "blacksmith")
        shelf_y = scene.bottom - tile - (12 if compact else 18)
        if shop and goods:
            ledge = pygame.Rect(scene.left, shelf_y - 10, w, scene.bottom - shelf_y + 10)
            shade = pygame.Surface(ledge.size, pygame.SRCALPHA)
            shade.fill((18, 12, 10, 172))
            canvas.blit(shade, ledge)
            pygame.draw.line(canvas, _BRONZE, ledge.topleft, ledge.topright)
        self._item_rects = []
        self._visitor_rects = []
        hovered = None
        if shop:
            boxes = _row(scene, len(goods), tile, shelf_y, gap)
        else:
            # Pin amenities to the scene. Keep the bar and staircase distinct.
            side = 46 if compact else 60
            anchors = (0.29, 0.89) if kind == "inn" else (0.16, 0.84)
            boxes = [pygame.Rect(scene.x + int(w * x) - side // 2, scene.y + int(h * 0.29), side, side)
                     for x in anchors]
        for box, entry in zip(boxes, goods):
            label = pygame.Rect(box.x, box.bottom, box.w, 0)
            if not shop:
                label.height = small.get_height() + 6
                label.width = min(small.size(entry.name)[0] + 18, int(w * 0.29))
                label.centerx = min(box.centerx, scene.right - label.w // 2 - 8)
            hit = box.union(label).move(offset)
            self._item_rects.append((hit, entry))
            selected = self._selection == entry
            hot = hit.collidepoint(mouse)
            if hot:
                hovered = entry
            self._draw_icon(canvas, box, entry.icon, entry.name)
            _frame(canvas, box, _GOLD if hot or selected else _BRONZE, hot or selected)
            if not shop:
                self._nameplate(canvas, label, entry.name, hot or selected, small)
            if selected:
                x, y = label.midbottom
                pygame.draw.polygon(canvas, _GOLD, [(x - 5, y + 3), (x + 5, y + 3), (x, y + 8)])

        base = shelf_y - 11 if shop and goods else scene.bottom - 1
        space = int(h * (0.32 if shop else 0.40))
        if self.chat:
            # Reserve two lines of dialogue above the helmets even at 640x480.
            space = min(space, max(24, h - (200 if compact else 236)))
        face = max(8, min(int(space / 1.5), (w - 2 * pad) // max(1, len(people)) - 8))
        for box, person in zip(_row(scene, len(people), face, base - face, 8), people):
            name = _visitor_name(person)
            role = getattr(person, "hero_class", "peasant")
            figure = interior_art.visitor(role, face, box.centerx > scene.centerx)
            if figure is not None:
                box = figure.get_rect(midbottom=(box.centerx, base - 12))
                canvas.blit(figure, box)
            else:
                box.bottom = base - 20
                self._draw_icon(canvas, box, role, name)
                _frame(canvas, box, _BRONZE)
            label = pygame.Rect(box.left, base - 23, face, 23)
            hit = box.union(label).move(offset)
            self._visitor_rects.append((hit, person))
            hot = hit.collidepoint(mouse)
            if hot:
                hovered = person
            self._nameplate(canvas, label, name, hot or person is self._selection, small)

        if self.chat:
            return
        host = self.visit.host
        if kind == "inn":
            # The keeper behind the bar is also a direct conversation target.
            tap = pygame.Rect(0, 0, round(w * .08), round(h * .135))
            tap.midbottom = (scene.left + round(w * .653), scene.top + round(h * .52))
            self._buttons["barkeep"] = tap.union(tap.move(0, -21)).move(offset)
            hot = self._buttons["barkeep"].collidepoint(mouse)
            label = pygame.Rect(0, 0, 72 if hot else 29, 21)
            label.midbottom = tap.midtop
            self._nameplate(canvas, label, "Talk" if hot else "...", hot, small)
        portrait = pygame.Rect(left, scene.bottom + 12, foot - 24, foot - 24)
        canvas.blit(interior_art.host_portrait(host.portrait, portrait.w), portrait)
        self._buttons["portrait"] = portrait.move(offset)
        _frame(canvas, portrait, _GOLD, self._buttons["portrait"].collidepoint(mouse))
        start = portrait.right + pad
        detail = hovered or self._selection
        bh = 32 if compact else 39
        dh = foot - bh - 15
        if detail:
            if not isinstance(detail, Exhibit):
                detail = self._person_details(detail)
            self._draw_details(canvas, scene.bottom, dh, start, right, detail, compact)
        else:
            y = scene.bottom + dh // 3
            _text(canvas, self._font(18 if compact else 24, title=True), host.name + "  /  " + host.trade,
                  _IVORY, start, y)
            _text(canvas, body, f"{self.visit.gold:,} gold", _GOLD, right, y, align="right")
            _text(canvas, body, host.greeting, _MUTED, start, y + dh // 3, width=right - start)
        choices = self.visit.home()
        bw = (right - start - gap * (len(choices) - 1)) // len(choices)
        for i, choice in enumerate(choices):
            box = pygame.Rect(start + i * (bw + gap), portrait.bottom - bh, bw, bh)
            self._button(canvas, mouse, choice, box, small if compact else body, primary=i == 0)

    def _button(self, canvas, mouse, choice, rect, font, *, primary=False, note=""):
        hit = rect.move(self._bounds.topleft)
        if choice.enabled:
            self._buttons[choice.key] = hit
        hot = choice.enabled and hit.collidepoint(mouse)
        fill = (97, 60, 30) if hot else (71, 44, 25) if primary else (45, 33, 26)
        ink = _IVORY if choice.enabled else (159, 142, 122)
        if choice.key == "demolish":
            ink = (255, 159, 130)
        pygame.draw.rect(canvas, fill if choice.enabled else (33, 26, 22), rect, border_radius=4)
        pygame.draw.rect(canvas, _GOLD if hot or primary else _BRONZE, rect, 1, border_radius=4)
        if choice.note or note:
            right = rect.right - 14
            _text(canvas, font, choice.note, _GOLD if choice.enabled else ink, right, rect.centery, align="right")
            limit = right - font.size(choice.note)[0] - 16
            if note:
                middle = rect.left + rect.w * 2 // 5
                _text(canvas, font, note, _MUTED, middle, rect.centery, width=limit - middle)
                limit = middle - 8
            _text(canvas, font, choice.label, ink, rect.left + 14, rect.centery, width=limit - rect.left - 14)
        else:
            _text(canvas, font, choice.label, ink, *rect.center, width=rect.w - 6, align="center")

    def _draw_choices(self, canvas, mouse, compact):
        visit = self.visit
        title, description, choices = visit.menu()
        body = self._font(14 if compact else 18)
        small = self._font(13 if compact else 16)
        heading = self._font(20 if compact else 28, title=True)
        pad, side = (14, 76) if compact else (24, 112)
        width = min(canvas.get_width() - 38, 790)
        inner = width - 2 * pad
        text_width = inner - side - pad
        lines = _wrap_text(body, description, text_width)
        step = body.get_linesize() + 2
        top = max(side, 32 + step * len(lines))
        gap, bh = (6, 34) if compact else (9, 46)
        count = 2 if visit.page == "book" else len(choices)
        if visit.page == "book":
            bh = min(85, (inner - 7 * gap) // 8)
        game = visit.game if visit.page == "play" else None
        strip = (42 if compact else 58) if game and game.host.game in ("dice", "forge") else 0
        height = 3 * pad + top + strip + count * (bh + gap) + (32 if compact else 42)
        pane = pygame.Rect(0, 0, width, height)
        pane.center = canvas.get_rect().center
        pygame.draw.rect(canvas, (12, 8, 5), pane.inflate(10, 10), border_radius=5)
        pygame.draw.rect(canvas, _INK, pane)
        _frame(canvas, pane, _BRONZE)
        x, y = pane.left + pad, pane.top + pad
        portrait = pygame.Rect(x, y, side, side)
        canvas.blit(interior_art.host_portrait(visit.host.portrait, side), portrait)
        _frame(canvas, portrait, _GOLD)
        tx = portrait.right + pad
        ty = y + (top - 32 - len(lines) * step) // 2
        _text(canvas, heading, title, _GOLD, tx, ty + 13, width=text_width)
        for i, line in enumerate(lines):
            _text(canvas, body, line, _IVORY, tx, ty + 32 + step // 2 + i * step)
        y += top + pad
        if strip:
            self._game_strip(canvas, pygame.Rect(x, y, inner, strip - gap), game, small)
            y += strip
        if visit.page == "book":
            hosts = [*HOSTS.items(), ("lairs and ruins", host_for("trail"))]
            for i, (location, host) in enumerate(hosts):
                tile = pygame.Rect(x + i % 8 * (bh + gap), y + i // 8 * (bh + gap), bh, bh)
                self._buttons[f"seal:{location}"] = tile.move(self._bounds.topleft)
                stamp = interior_art.host_portrait(host.portrait, bh)
                canvas.blit(stamp, tile)
                earned = host.portrait in visit.book.seals
                if not earned:
                    canvas.fill((100, 100, 100), tile, special_flags=pygame.BLEND_RGB_MULT)
                _frame(canvas, tile, _GOLD if earned else _BRONZE, earned)
                self._nameplate(canvas, pygame.Rect(tile.left, tile.bottom - 19, bh, 19), host.name, earned, small)
        for i, choice in enumerate(choices):
            row = pygame.Rect(x, y + i * (bh + gap), inner, bh)
            note = BEERS[i][1] if visit.page == "bar" else ""
            self._button(canvas, mouse, choice, row, small if note else body, note=note)
        back = pygame.Rect(x, pane.bottom - pad - (32 if compact else 42), 110, 32 if compact else 42)
        self._button(canvas, mouse, Choice("back", "Back"), back, body)
        hint = f"{visit.gold:,} gold"
        if visit.page == "book":
            hint = f"{len(visit.book.seals)} / {len(hosts)} seals"
        elif any(not c.enabled and c.note.endswith("gold") for c in choices):
            hint = "More gold needed    /    " + hint
        _text(canvas, body, hint, _GOLD, pane.right - pad, back.centery, align="right")

    @staticmethod
    def _game_strip(canvas, rect, game, font):
        if game.host.game == "forge":
            step = rect.w // 12
            for i in range(1, 13):
                segment = pygame.Rect(rect.x + (i - 1) * step, rect.y, step - 3, rect.h)
                hot = i <= game.total
                fill = (150 + i * 8, 45 + i * 11, 24) if hot else (49, 40, 33)
                pygame.draw.rect(canvas, fill, segment, border_radius=3)
                if not game.finished and i == game.targets[game.stage]:
                    pygame.draw.rect(canvas, _IVORY, segment, 3, border_radius=3)
                _text(canvas, font, str(i), _IVORY, *segment.center, align="center")
            return
        # Show the latest throw next to the running total.
        die = pygame.Rect(rect.x, rect.y, rect.h, rect.h)
        pygame.draw.rect(canvas, _IVORY, die, border_radius=5)
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                if ((i == j == 0 and game.die % 2)
                        or (i and i == -j and game.die >= 2)
                        or (i and i == j and game.die >= 4)
                        or (i and j == 0 and game.die == 6)):
                    pygame.draw.circle(canvas, _INK, (die.centerx + i * die.w // 4,
                                                      die.centery + j * die.w // 4), die.w // 12)
        _text(canvas, font, f"Your total    {game.total}", _IVORY, die.right + 12, die.centery)
        rival = str(game.rival) if game.finished else f"{game.rival} + ?"
        _text(canvas, font, f"Bram    {rival}", _GOLD, rect.right, die.centery, align="right")

    @staticmethod
    def _nameplate(canvas, label, text, active, font):
        pygame.draw.rect(canvas, (84, 49, 24) if active else _INK, label)
        pygame.draw.rect(canvas, _GOLD if active else _BRONZE, label, 1)
        _text(canvas, font, text, _IVORY, *label.center, width=label.w - 6, align="center")

    def _draw_icon(self, canvas, box, key, name):
        art = interior_art.icon(key, box.width)
        if art is not None:
            canvas.blit(art, box)
        else:
            pygame.draw.rect(canvas, _INK, box)
            _text(canvas, self._theme.font_body, name[:2], _IVORY, *box.center, align="center")

    @staticmethod
    def _person_details(person):
        role = getattr(person, "hero_class", "peasant")
        hero = hasattr(person, "hero_id")
        return Exhibit(role, _visitor_name(person),
                       f"Level {person.level}  ·  {role.title()}" if hero else "Castle worker",
                       "Click to talk." if hero else "Sheltering inside the castle.",
                       f"{person.hp} / {person.max_hp} HP",
                       f"{person.gold} gold" if hero else "")

    def _draw_details(self, canvas, y, h, left, right, entry, compact):
        small = self._font(13 if compact else 15)
        title = self._font(18 if compact else 24, title=True)
        body = self._font(14 if compact else 17)
        room = right - left - max(body.size(entry.stat)[0], title.size(entry.price)[0]) - 16
        _text(canvas, small, entry.source, _GOLD, left, y + h // 5, width=room)
        _text(canvas, title, entry.name, _IVORY, left, y + h // 2, width=room)
        _text(canvas, body, entry.description, _MUTED, left, y + 4 * h // 5, width=room)
        _text(canvas, title, entry.price, _GOLD, right, y + 2 * h // 5, align="right")
        _text(canvas, body, entry.stat, _IVORY, right, y + 7 * h // 10, align="right")

    def handle_click(self, pos: tuple[int, int], game_state=None) -> bool | dict:
        if not self.visible:
            return False
        engine = self.visit.engine
        if getattr(engine, "building_panel", None):
            catalog = engine.build_catalog_panel
            quest = engine.building_panel.quest_create_panel
            confirm = engine.hud.demolish_confirm_overlay
            journal = engine.hud.quest_journal
            if catalog.visible:
                kind = catalog.handle_click(pos, engine.economy, engine.buildings)
                if kind and engine.input_handler.select_building_for_placement(kind):
                    return True
                if not catalog.modal.get_panel_rect().collidepoint(pos):
                    catalog.close()
                return False
            if quest.visible:
                quest.handle_click(pos, engine.economy)
                self._signature = None
                return False
            if journal.visible:
                result = journal.handle_click(pos, game_state or self.visit.state)
                if isinstance(result, dict):
                    engine.apply_hud_pin_action("close_building_interior_unpause")
                    return result
                return False
            if confirm.visible:
                result = confirm.handle_click(pos)
                if result == "confirm":
                    engine.apply_hud_pin_action("confirm_demolish")
                    return True
                if result == "cancel":
                    confirm.hide()
                return False
        for key, rect in self._buttons.items():
            if rect.collidepoint(pos):
                if key == "back":
                    self.back()
                else:
                    self._choose("talk" if key in ("portrait", "barkeep") else key)
                return False
        if self.visit.page:
            return False
        if self._close_rect and self._close_rect.collidepoint(pos):
            return True
        if self.chat:
            if self.chat.close_rect and self.chat.close_rect.collidepoint(pos):
                self.close_chat()
                return False
            if self.chat.send_rect and self.chat.send_rect.collidepoint(pos):
                return {"type": "send_guild_chat"}
        for rect, person in self._visitor_rects:
            if rect.collidepoint(pos) and person in self._people():
                if hasattr(person, "hero_id"):
                    return {"type": "start_conversation", "hero": person}
                self._selection = person
                return False
        for rect, entry in self._item_rects:
            if rect.collidepoint(pos):
                if entry.icon == "ale":
                    self._choose("bar")
                elif entry.icon == self.visit.recruit:
                    self._choose("roster")
                elif entry.icon == "dispatch":
                    self._choose("manage")
                else:
                    self._selection = entry
                return False
        return False
