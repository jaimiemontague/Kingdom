"""A paused, centered room with inspectable goods and the people actually inside."""
from __future__ import annotations

from typing import Any

import pygame

from game.graphics import interior_art
from game.ui.building_renderers import normalize_building_type_key
from game.ui.guild_chat import GuildChat
from game.ui.interior_content import Exhibit, exhibits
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
        self.hide()

    def show(self, building: Any, *, engine=None) -> None:
        self.hide()
        self._building = building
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
        """Keep the paused room open for conversations in inns, guilds and temples."""
        kind = normalize_building_type_key(self._building.building_type)
        if not (kind in ("inn", "temple") or kind.endswith("_guild") or kind.startswith("temple_")):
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
        self._extra_people = ()
        self._close_rect = None
        self._visitor_rects = []
        self._item_rects = []
        self._selection = None
        self._card = None
        self._signature = None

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
        goods = () if self.chat else exhibits(self._building)
        if self._selection and self._selection not in goods and self._selection not in people:
            self._selection = None
        # Only redraw type, icons and borders on a visual change. All of this
        # work is scoped to the open modal, where the simulation is paused.
        hover = next((obj for rect, obj in self._visitor_rects + self._item_rects
                      if rect.collidepoint(mouse)), None)
        closing = bool(self._close_rect and self._close_rect.collidepoint(mouse))
        signature = (sw, sh, people, goods, self._selection, hover, closing,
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

    def _draw(self, surface, people, goods, mouse):
        sw, sh = surface.get_size()
        compact = sw < 860 or sh < 620
        foot = self._footer = 94 if compact else 116
        w = max(1, min(1100, sw - 34, int((sh - foot - 38) * 2.16)))
        h = max(1, min(w // 2, sh - foot - 38))
        self._card = canvas = pygame.Surface((w + 12, h + foot + 12))
        self._bounds = canvas.get_rect(center=(sw // 2, sh // 2))
        offset = self._bounds.topleft
        canvas.fill(_INK)
        scene = pygame.Rect(6, 6, w, h)
        building = self._building
        kind = normalize_building_type_key(building.building_type)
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
        detail = hovered or self._selection
        if detail is None and not shop and len(goods) == 1:
            detail = goods[0]
        if detail is None:
            if shop:
                heading = f"{len(goods)} item{'s' if len(goods) != 1 else ''} for sale" if goods else "No stock available"
            else:
                heading = "Inside the " + title
            hint = "Select an item to inspect it." if shop else "Select a feature to inspect it."
            if not goods:
                hint = "There is nothing on display."
            if people:
                hint += "   Click a hero to talk." if hasattr(people[0], "hero_id") else "   Select a worker to inspect."
            _text(canvas, self._font(18 if compact else 23, title=True), heading, _IVORY,
                  scene.centerx, scene.bottom + foot * 2 // 5, align="center", width=w - 24)
            _text(canvas, body, hint, _MUTED, scene.centerx, scene.bottom + foot * 2 // 3,
                  width=w - 24, align="center")
        else:
            if not isinstance(detail, Exhibit):
                detail = self._person_details(detail)
            self._draw_details(canvas, scene.bottom, foot, left, right, detail, compact)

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

    def handle_click(self, pos: tuple[int, int]) -> bool | dict:
        if not self.visible:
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
                self._selection = entry
                return False
        return False
