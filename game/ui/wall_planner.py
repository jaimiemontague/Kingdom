"""Castle order controls and the paused, top-down wall survey."""

from __future__ import annotations

import pygame

from game.systems.wall_plan import InvalidOutline
from game.ui.kingdom_chrome import INK, PANEL, EDGE, CREAM, BRASS, MUTED, MINT, CORAL, emblem
from game.world import TileType


def label(surface, font, text, pos, color=CREAM, *, centered=False):
    image = font.render(text, True, color)
    surface.blit(image, image.get_rect(center=pos) if centered else pos)


def button(surface, font, rect, text, active, hovered):
    color = (133, 92, 41) if active else (40, 60, 76)
    if hovered:
        color = (166, 117, 54) if active else (57, 86, 103)
    pygame.draw.rect(surface, color, rect, border_radius=4)
    pygame.draw.rect(surface, BRASS if active else EDGE, rect, 1, border_radius=4)
    label(surface, font, text, rect.center, centered=True)


class WallControls:
    """Cache the exact order the player saw. Always revalidate on purchase."""

    def __init__(self, town):
        self.town = town
        self.plan = None
        self.key = None
        self.custom = False
        self.rects = {}
        self.hovered = None
        self.error = ""

    def reset_hover(self):
        self.town.preview = None
        self.rects.clear()
        self.hovered = None

    def hit(self, panel, pos):
        return next((k for k, r in self.rects.items()
                     if panel._rect_in_viewport(r) and r.collidepoint(pos)), None)

    def hover(self, panel, pos):
        self.hovered = self.hit(panel, pos)
        self.town.preview = self.plan if self.hovered in ("order", "edit") else None

    def refresh(self):
        town = self.town
        key = (len(town.rings), len(town.sim.buildings), bool(town.remaining))
        if key == self.key:
            return
        self.key = key
        self.error = ""
        if town.remaining or len(town.rings) >= 2:
            self.plan = None
            self.custom = False
        else:
            self.survey = town.survey()
            try:
                if self.custom and self.plan:
                    self.plan = self.survey.validate(self.plan.boundary, self.plan.gates)
                else:
                    self.plan = self.survey.propose()
            except InvalidOutline as exc:
                self.error = str(exc)
                self.plan = None
                self.custom = False
        if self.hovered in ("order", "edit"):
            town.preview = self.plan

    def render(self, panel, surface, y):
        self.refresh()
        self.rects.clear()
        town = self.town
        width = panel.panel_width - 20

        def row(key, text, accent=False):
            nonlocal y
            rect = pygame.Rect(10, y, width, 28)
            self.rects[key] = rect.move(panel.panel_x, panel.panel_y - panel.menu_scroll_px)
            font = panel.font_normal if panel.font_normal.size(text)[0] < width - 8 else panel.font_small
            button(surface, font, rect, text, accent, self.hovered == key)
            y += 32

        if self.plan:
            title = "Fortify Town" if not town.rings else "Fortify ×2"
            row("order", f"{title}   ·   {self.plan.cost}g", True)
            row("edit", "Edit Wall Outline")
        elif self.error:
            row("edit", "Edit Wall Outline")
        if town.rings:
            row("inspect", "Walls & Gates")
        if town.remaining:
            total = len(town.rings[-1].boundary) - len(town.rings[-1].gates)
            text = f"Ring {len(town.rings)}    {total - town.remaining} / {total} built"
            label(surface, panel.font_small, text, (12, y), MINT)
            y += 17
        elif self.plan and self.plan.cost > town.sim.economy.player_gold:
            label(surface, panel.font_small, "More gold needed", (12, y), CORAL)
            y += 17
        return y + 4

    def activate(self, engine, action):
        if action == "order":
            if not self.plan:
                return
            try:
                self.town.order(self.plan)
            except InvalidOutline as exc:
                engine.hud.show_center_error(str(exc))
                self.key = None
                return
            engine.hud.add_message(f"Wall ordered for {self.plan.cost} gold. Masons dispatched.", BRASS)
            self.plan = None
            self.reset_hover()
        else:
            WallEditor(engine, self, edit=action == "edit")


def render_controls(panel, surface, y):
    sim = panel.seam_game_state.get("sim")
    if not callable(getattr(sim, "town_defenses", None)):
        return y
    if panel.walls is None or panel.walls.town.sim is not sim:
        panel.walls = WallControls(sim.town_defenses())
    return panel.walls.render(panel, surface, y)


def inspect_section(engine, pos):
    town = getattr(engine.world, "fortifications", None)
    if not town or not town.rings:
        return False
    if getattr(engine, "_ursina_viewer", False) and engine._ursina_pointer_world_sim is None:
        return False
    tile = engine.world.world_to_grid(*engine.pointer_world_xy(pos))
    section = town.by_tile.get(tile)
    if not section:
        return False
    WallEditor(engine, WallControls(town), edit=False, selected=section)
    return True


class WallEditor:
    def __init__(self, engine, controls, *, edit, selected=None):
        self.engine = engine
        self.controls = controls
        self.town = controls.town
        self.survey = self.town.survey()
        self.visible = True
        self.paused = engine.paused
        self.edit = edit
        self.selected = selected or next(iter(self.town.gates), None)
        self.confirm = False
        self.message = ""
        self.tool = "Draw"
        self.last = None
        self.history = []
        self.buttons = {}
        self.cursor = None
        self.map_rect = None
        self.backing = None
        self.shade = None
        self.title = pygame.font.Font(None, 32)
        self.font = pygame.font.Font(None, 21)
        self.small = pygame.font.Font(None, 17)
        self.tiles = set()
        self.gates = None
        if edit:
            self.reset()
            if controls.custom and controls.plan:
                self.tiles = set(controls.plan.boundary)
                self.gates = controls.plan.gates
                self.validate()
        engine.hud.wall_editor = self
        engine.paused = True
        self.town.preview = None

    def close(self):
        self.visible = False
        self.engine.paused = self.paused
        self.engine.hud.wall_editor = None

    def reset(self):
        try:
            plan = self.survey.propose()
            self.tiles = set(plan.boundary)
        except InvalidOutline:
            self.tiles = set(self.survey.default)
        self.gates = None
        self.validate()

    def validate(self):
        self.message = ""
        try:
            self.plan = self.survey.validate(self.tiles, self.gates)
        except InvalidOutline as exc:
            self.message = str(exc)
            self.plan = None

    def tile(self, pos):
        if self.map_rect and self.map_rect.collidepoint(pos):
            return (self.left + (pos[0] - self.map_rect.x) // self.step,
                    self.top + (pos[1] - self.map_rect.y) // self.step)
        return None

    def remember(self):
        self.history.append((self.tiles.copy(), self.gates))
        self.history = self.history[-50:]

    def stroke(self, t):
        if self.last == t:
            return
        x, y = self.last or t
        a, b = t
        # Fill skipped cells along both axes even on fast drags.
        line = {(i, y) for i in range(min(x, a), max(x, a) + 1)}
        line.update((a, j) for j in range(min(y, b), max(y, b) + 1))
        if self.tool == "Draw":
            self.tiles.update(line)
        else:
            self.tiles.difference_update(line)
        self.last = t
        self.gates = None
        self.validate()

    def move(self, pos, held):
        self.cursor = pos
        t = self.tile(pos)
        if self.last and held and t:
            self.stroke(t)
        elif not held or not t:
            self.last = None

    def move_gate(self, tile):
        if not self.plan or tile not in self.tiles:
            self.message = "Choose a straight span on a closed outline."
            return
        x, y = tile
        gates = list(self.plan.gates)
        for dx, dy in ((1, 0), (0, 1)):
            if (x + dx, y + dy) not in self.tiles:
                continue
            eligible = [i for i, (a, b) in enumerate(gates) if b[0] - a[0] == dx]
            if not eligible:
                continue
            index = min(eligible, key=lambda i: abs(gates[i][0][dx] - tile[dx]))
            gates[index] = (tile, (x + dx, y + dy))
            try:
                plan = self.survey.validate(self.tiles, gates)
            except InvalidOutline:
                continue
            self.remember()
            self.gates = plan.gates
            self.validate()
            return
        self.message = "Choose a straight span with clear approaches."

    def click(self, pos):
        self.last = None
        action = next((k for k, r in self.buttons.items() if r.collidepoint(pos)), None)
        if action in ("Cancel", "Done"):
            self.close()
        elif action == "Save" and self.plan:
            self.controls.plan = self.plan
            self.controls.custom = True
            self.engine.hud.add_message(f"Outline saved. Order at the castle for {self.plan.cost} gold.", MINT)
            self.close()
        elif action in ("Draw", "Erase", "Gate"):
            self.tool = action
            self.validate()
        elif action == "Reset":
            self.remember()
            self.reset()
        elif action == "Undo" and self.history:
            self.tiles, self.gates = self.history.pop()
            self.validate()
        elif action in ("Lock gate", "Unlock gate", "Confirm lock"):
            self.message = self.town.toggle(self.selected, confirm=self.confirm)
            self.confirm = bool(self.message)
        elif (t := self.tile(pos)) is not None:
            if not self.edit:
                self.selected = self.town.by_tile.get(t, self.selected)
                self.confirm = False
                self.message = ""
            elif self.tool == "Gate":
                self.move_gate(t)
            else:
                self.remember()
                self.stroke(t)

    def cell(self, tile):
        return pygame.Rect(self.map_rect.x + (tile[0] - self.left) * self.step,
                           self.map_rect.y + (tile[1] - self.top) * self.step,
                           self.step, self.step)

    def background(self, surface, area):
        if self.backing and self.backing[0] == area:
            surface.blit(self.backing[1], area)
            return
        tiles = self.town.reserved_tiles | self.tiles
        xs, ys = zip(*tiles)
        cx, cy = (min(xs) + max(xs)) // 2, (min(ys) + max(ys)) // 2
        span = max(max(xs) - min(xs), max(ys) - min(ys)) + (13 if self.edit else 7)
        self.step = max(1, area.w // span)
        count = area.w // self.step
        self.left, self.top = cx - count // 2, cy - count // 2
        self.map_rect = pygame.Rect(0, 0, count * self.step, count * self.step)
        self.map_rect.center = area.center
        world = self.town.sim.world
        prev = surface.get_clip()
        surface.set_clip(self.map_rect)
        for x in range(self.left, self.left + count):
            for y in range(self.top, self.top + count):
                r = self.cell((x, y))
                tile = world.get_tile(x, y)
                color = {TileType.PATH: (125, 110, 77), TileType.WATER: (43, 94, 132)}.get(tile, (45, 79, 67))
                pygame.draw.rect(surface, color, r.inflate(-1, -1))
                if tile == TileType.TREE:
                    pygame.draw.circle(surface, (77, 121, 83), r.center, max(1, r.w // 3))
        for b in self.survey.lots:
            if (getattr(b, "is_lair", False) or hasattr(b, "poi_def")) and not world.is_tile_visible_at(b.center_x, b.center_y):
                continue
            r = self.cell((b.grid_x, b.grid_y))
            r.size = b.size[0] * self.step, b.size[1] * self.step
            pygame.draw.rect(surface, INK, r)
            pygame.draw.rect(surface, BRASS if b is self.survey.castle else MUTED, r.inflate(-3, -3))
            if b is self.survey.castle and r.w > 22:
                label(surface, self.small, "Keep", r.center, INK, centered=True)
        surface.set_clip(prev)
        self.backing = (area.copy(), surface.subsurface(area).copy())

    def render(self, surface):
        w, h = surface.get_size()
        if self.shade is None or self.shade.get_size() != (w, h):
            self.shade = pygame.Surface((w, h), pygame.SRCALPHA)
            self.shade.fill((5, 10, 19, 185))
        surface.blit(self.shade, (0, 0))
        size = min(680, h - 94, w - 260)
        card = pygame.Rect(0, 0, size + 232, size + 70)
        card.center = (w // 2, h // 2)
        pygame.draw.rect(surface, INK, card, border_radius=8)
        pygame.draw.rect(surface, BRASS, card, 1, border_radius=8)
        area = pygame.Rect(card.x + 14, card.y + 43, size, size)
        surface.blit(emblem("castle"), (area.x, card.y + 12))
        label(surface, self.title, "Edit Wall Outline" if self.edit else "Walls & Gates", (area.x + 29, card.y + 9))
        self.background(surface, area)
        for t, s in self.town.by_tile.items():
            color = CORAL if s.locked or s.built and not s.hp else BRASS if s.gate else CREAM
            pygame.draw.rect(surface, color if s.built else MUTED, self.cell(t).inflate(-1, -1))
        if self.edit:
            gates = {t for pair in self.plan.gates for t in pair} if self.plan else set()
            for t in self.tiles:
                color = BRASS if t in gates else MINT if self.survey.clear(t) else CORAL
                pygame.draw.rect(surface, color, self.cell(t).inflate(-1, -1))
        elif self.selected:
            for t in self.selected.tiles:
                pygame.draw.rect(surface, INK, self.cell(t).inflate(-3, -3), 2)
                pygame.draw.rect(surface, MINT, self.cell(t).inflate(3, 3), 2)
        if self.cursor and (tile := self.tile(self.cursor)):
            pygame.draw.rect(surface, CREAM, self.cell(tile), 2)
        x = area.right + 14
        y = area.y
        self.buttons.clear()

        def row(text, accent=False):
            nonlocal y
            rect = pygame.Rect(x, y, 188, 29)
            self.buttons[text] = rect
            button(surface, self.font, rect, text, accent, bool(self.cursor and rect.collidepoint(self.cursor)))
            y += 34

        if self.edit:
            label(surface, self.font, f"Ring {len(self.town.rings)+1}    /    Estimate", (x, y), MUTED)
            cost = f"{self.plan.cost:,} gold" if self.plan else "Incomplete"
            label(surface, self.title, cost, (x, y + 20), BRASS if self.plan else CORAL)
            if self.plan:
                label(surface, self.small, f"{len(self.tiles) - 8} wall tiles   +   4 gates", (x, y + 49), MINT)
            y += 73
            for name in ("Draw", "Erase", "Gate", "Undo", "Reset"):
                row(name, self.tool == name)
            hint = "Click a span to move its gate." if self.tool == "Gate" else "Drag to change the outline."
            label(surface, self.small, hint, (x, y + 4), MUTED)
            label(surface, self.small, "Save first. Order at the castle.", (x, y + 22), MUTED)
            y = area.bottom - 64
            if self.plan:
                row("Save", True)
            else:
                y += 34
            row("Cancel")
        else:
            s = self.selected
            label(surface, self.font, f"Ring {s.ring}    /    {s.side}", (x, y), MUTED)
            label(surface, self.title, "Gate" if s.gate else "Stone wall", (x, y+24))
            label(surface, self.font, f"{s.status}    {s.hp}/{s.max_hp}", (x, y + 56), BRASS)
            y += 89
            if s.gate and s.hp:
                row("Confirm lock" if self.confirm else "Unlock gate" if s.locked else "Lock gate", True)
            for line in ("Select a wall or gate on", "the map to inspect it.", "", "Automatic gates rise for",
                         "friendly traffic. Locked gates", "block both directions."):
                label(surface, self.small, line, (x, y + 9), MUTED)
                y += 17
            y = area.bottom - 30
            row("Done")
        foot = self.message or ("Green wall   /   Gold gate   /   Gray building" if self.edit
                                else "Gold gate   /   Red lock or breach   /   White wall")
        label(surface, self.small, foot, (area.x, area.bottom + 5), CORAL if self.message else MUTED)
