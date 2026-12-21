"""Orders, physical passage and construction share the same tile geometry."""

import pytest

import config
from game.entities.enemy import Goblin, SkeletonArcher
from game.entities.peasant import Peasant
from game.sim.timebase import set_sim_now_ms
from game.sim_engine import SimEngine
from game.systems.fortifications import center, T
from game.systems.navigation import get_pathfinding_budget
from game.systems.pathfinding import find_path
from game.systems.wall_plan import InvalidOutline
from game.world import TileType


@pytest.fixture
def town():
    sim = SimEngine()
    sim.setup_initial_state()
    return sim.town_defenses()


def complete(town):
    for section in list(town.work):
        town.finish(section)


def test_free_survey_custom_cost_and_atomic_orders(town, monkeypatch):
    sim = town.sim
    gold = sim.economy.player_gold
    survey = town.survey()
    plan = survey.propose()
    assert not town.rings and not town.reserved_tiles
    assert sim.economy.player_gold == gold
    assert len(plan.gates) == 4
    with pytest.raises(InvalidOutline):
        survey.validate(plan.boundary - {min(plan.boundary)})
    monkeypatch.setattr(config, "WALL_GOLD_PER_TILE", config.WALL_GOLD_PER_TILE + 1)
    with pytest.raises(InvalidOutline):
        town.order(plan)
    assert not town.rings and sim.economy.player_gold == gold
    plan = survey.propose()
    assert plan.cost == (len(plan.boundary) - 8) * config.WALL_GOLD_PER_TILE + 4 * config.WALL_GATE_GOLD
    sim.economy.player_gold = plan.cost - 1
    with pytest.raises(InvalidOutline):
        town.order(plan)
    assert sim.economy.player_gold == plan.cost - 1
    sim.economy.player_gold = gold
    tile = min(plan.boundary)
    old = sim.world.get_tile(*tile)
    sim.world.set_tile(*tile, TileType.WATER)
    with pytest.raises(InvalidOutline):
        town.order(plan)
    sim.world.set_tile(*tile, old)
    town.order(plan)
    assert not sim.world.is_buildable(*tile)
    assert all(not sim.world.is_buildable(*p) for p in plan.landings)
    assert sim.economy.player_gold == gold - plan.cost
    assert not town.blocked
    with pytest.raises(InvalidOutline):
        town.order(plan)
    assert sim.economy.player_gold == gold - plan.cost
    complete(town)
    inner = town.gates[0]
    town.toggle(inner)
    larger = town.survey().propose()
    assert plan.boundary < larger.interior
    town.order(larger)
    complete(town)
    assert inner.locked and not town.gates[4].locked
    assert sim.economy.player_gold == gold - plan.cost - larger.cost
    with pytest.raises(InvalidOutline):
        town.order(larger)


def test_real_gate_passage_and_lock_mid_crossing(town):
    town.order(town.survey().propose())
    complete(town)
    world = town.sim.world
    gate = next(g for g in town.gates if g.side == "West")
    x, y = gate.tiles[0]
    actor = Peasant(*center((x - 1, y)))
    town.sim.peasants.append(actor)
    town.begin_tick(config.WALL_GATE_TRAVEL_S / 2)
    actor.x += T
    town.check_crossings()
    assert actor.x == center((x - 1, y))[0] and 0 < gate.lift < 1
    town.begin_tick(config.WALL_GATE_TRAVEL_S)
    actor.x += T
    town.check_crossings()
    assert actor.x == center((x, y))[0]
    town.toggle(gate)
    town.begin_tick(config.WALL_GATE_TRAVEL_S)
    assert gate.lift == 1
    actor.x += T
    town.check_crossings()
    town.begin_tick(config.WALL_GATE_TRAVEL_S)
    assert not gate.lift and not world.is_walkable(x, y)
    path, _ = find_path(world, (x - 1, y), (x + 1, y), town.sim.buildings)
    assert path and not set(path).intersection(gate.tiles)
    for other in town.gates[1:-1]:
        town.toggle(other)
    assert town.toggle(town.gates[-1]) and not town.gates[-1].locked
    town.toggle(town.gates[-1], confirm=True)
    assert not find_path(world, (x - 1, y), (x + 1, y), town.sim.buildings)[0]


@pytest.mark.parametrize("kind", [Goblin, SkeletonArcher])
def test_raider_hits_stone_before_target_and_breach_is_passable(town, kind):
    town.order(town.survey().propose())
    complete(town)
    sim = town.sim
    gate = next(g for g in town.gates if g.side == "West")
    x, y = gate.tiles[0]
    enemy = kind(*center((x - 1, y)))
    sim.enemies.append(enemy)
    villager = Peasant(*center((x + 1, y)))
    sim.peasants.append(villager)
    enemy.target = villager
    assert town.barrier(villager, enemy) is gate
    town.begin_tick(1)
    assert gate.lift == 0
    enemy.update(.1, [], sim.peasants, sim.buildings, [], sim.world)
    assert gate.hp < gate.max_hp and villager.hp == villager.max_hp
    assert town.alerts
    town.hit(gate, gate.hp, enemy)
    assert not town.barrier(enemy, villager)
    assert all(sim.world.is_walkable(*t) for t in gate.tiles)
    assert gate in town.work and gate.repair_at > town.time


@pytest.mark.parametrize("x_end,y_end", [(min, min), (min, max), (max, min), (max, max)])
def test_raiders_widen_a_broken_corner_then_leave_both_repairs_clear(town, x_end, y_end):
    """Reproduce a packed corner with the real goblin movement and repair crew."""
    sim = town.sim
    plan = town.survey().propose()
    town.order(plan)
    complete(town)
    for gate in town.gates:
        town.toggle(gate, confirm=True)
    xs, ys = zip(*plan.boundary)
    tile = x_end(xs), y_end(ys)
    corner = town.by_tile[tile]
    castle = sim._castle_building()
    # Keep the same target alive long enough to observe the repairs.
    castle.hp = castle.max_hp = 100000
    sim.enemies = [Goblin(*center(tile)) for _ in range(7)]
    for enemy in sim.enemies:
        enemy.target = castle
    town.hit(corner, corner.hp, sim.enemies[0])
    assert tile not in town.gaps and corner in town.work
    diagonal = (tile[0] + (1 if x_end is min else -1), tile[1] + (1 if y_end is min else -1))
    assert diagonal in plan.interior and sim.world.is_walkable(*diagonal)
    assert not find_path(sim.world, tile, diagonal, sim.buildings)[0]
    entered = set()
    openings = set()
    for tick in range(500):
        set_sim_now_ms(tick * 100)
        get_pathfinding_budget().begin_frame()
        town.begin_tick(.1)
        for enemy in sim.enemies:
            enemy.update(.1, [], sim.peasants, sim.buildings, [], sim.world)
        for worker in sim.peasants:
            worker.update(.1, {})
        sim._apply_entity_separation(.1)
        town.check_crossings()
        sim.peasants[:] = [p for p in sim.peasants if p.is_alive and not p.should_despawn]
        openings.update(town.gaps)
        entered.update(e.entity_id for e in sim.enemies
                       if sim.world.world_to_grid(e.x, e.y) in plan.interior)
        assert not entered or openings
        if len(entered) == len(sim.enemies) and not town.work:
            break
    assert any(abs(x - tile[0]) + abs(y - tile[1]) == 1 for x, y in openings)
    assert len(entered) == len(sim.enemies)
    assert not town.work and corner.hp == corner.max_hp and town.sealed


@pytest.mark.slow
def test_two_rings_finish_with_a_lost_hauler_and_no_ordinary_labor(town):
    sim = town.sim
    lost = False
    for _ in range(2):
        town.order(town.survey().propose())
        for tick in range(3000):
            set_sim_now_ms(round((town.time + .1) * 1000))
            get_pathfinding_budget().begin_frame()
            town.begin_tick(.1)
            for worker in sim.peasants:
                worker.update(.1, {})
                if worker.stone and not lost:
                    worker.take_damage(worker.hp)
                    lost = True
            sim._apply_entity_separation(.1)
            town.check_crossings()
            sim.peasants[:] = [p for p in sim.peasants if p.is_alive and not p.should_despawn]
            if not town.work:
                break
        assert not town.work and not town.remaining
    assert lost and len(town.rings) == 2


def test_castle_drawing_save_reprices_and_preserves_pause(town, monkeypatch):
    import pygame
    from types import SimpleNamespace
    from game.ui.building_panel import BuildingPanel

    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((1, 1))
    try:
        sim = town.sim
        engine = SimpleNamespace(paused=True, hud=SimpleNamespace(add_message=lambda *args: None))
        panel = BuildingPanel(1024, 640)
        surface = pygame.Surface((1024, 640))
        panel.seam_game_state = {"sim": sim}
        panel.select_building(sim._castle_building(), [])
        panel.render(surface, [], sim.economy)
        controls = panel.walls
        gold = sim.economy.player_gold
        panel.update_hover(controls.rects["order"].center)
        assert town.preview is controls.plan
        original = controls.plan
        # A projected 3D map click can land on the panel in sim coordinates
        # even though the player clicked well away from the order button.
        from game.input.mouse import handle_mousedown, handle_mousemove
        from game.input_manager import InputEvent
        hidden = SimpleNamespace(visible=False)
        commands = SimpleNamespace(
            _ursina_viewer=True, _engine=engine, paused=False, hud=engine.hud,
            input_manager=SimpleNamespace(get_mouse_pos=lambda: (512, 340)),
            get_game_state=lambda: panel.seam_game_state, economy=sim.economy,
            building_panel=panel, pause_menu=hidden, building_list_panel=hidden,
            build_catalog_panel=hidden, building_menu=SimpleNamespace(selected_building=None),
            try_ursina_select_unit_at_screen=lambda pos: False, try_select_building=lambda pos: True,
        )
        ih = SimpleNamespace(commands=commands, pending_bounty_reward=None, _clear_hero_selection=lambda: None)
        for zoom in (.5, 1.5):
            px, py = controls.rects["order"].center
            projected = (round(round(px / zoom) * zoom), round(round(py / zoom) * zoom))
            handle_mousedown(ih, InputEvent("MOUSEDOWN", button=1, pos=projected))
            assert not town.rings and sim.economy.player_gold == gold
        action = panel.handle_click(controls.rects["edit"].center, sim.economy, panel.seam_game_state)
        controls.activate(engine, action["action"])
        editor = engine.hud.wall_editor
        editor.render(surface)
        # Reroute a length of the north face one tile outward.
        x, y = min(editor.tiles)
        def drag(tool, a, b):
            editor.click(editor.buttons[tool].center)
            editor.click(editor.cell(a).center)
            pos = editor.cell(b).center
            handle_mousemove(ih, InputEvent("MOUSEMOTION", pos=pos, raw_event=SimpleNamespace(buttons=(1, 0, 0))))
            handle_mousemove(ih, InputEvent("MOUSEMOTION", pos=pos))
            assert editor.last is None
        drag("Erase", (x+3, y), (x+5, y))
        editor.render(surface)
        assert not editor.plan and "Save" not in editor.buttons
        drag("Draw", (x+2, y-1), (x+6, y-1))
        assert editor.plan and editor.plan.cost == original.cost + 2 * config.WALL_GOLD_PER_TILE
        editor.render(surface)
        editor.click(editor.buttons["Gate"].center)
        north = next(pair for pair in editor.plan.gates if pair[0][1] == y)
        editor.click(editor.cell((north[0][0]+1, y)).center)
        assert north not in editor.plan.gates
        editor.click(editor.buttons["Save"].center)
        assert engine.hud.wall_editor is None and engine.paused
        assert controls.plan == editor.plan and not town.rings and sim.economy.player_gold == gold
        controls.activate(engine, "order")
        assert town.rings == [editor.plan] and sim.economy.player_gold == gold - editor.plan.cost
        complete(town)
        panel.render(surface, [], sim.economy)
        assert controls.plan and editor.plan.boundary < controls.plan.interior
        controls.activate(engine, "inspect")
        engine.hud.wall_editor.render(surface)
        engine.hud.wall_editor.click(engine.hud.wall_editor.buttons["Lock gate"].center)
        assert town.gates[0].locked
        engine.hud.wall_editor.close()
    finally:
        pygame.quit()


def test_sealed_town_keeps_wave_births_outside_and_masons_repair(town):
    from game.systems.spawner import resolve_enemy_birth_position
    town.order(town.survey().propose())
    complete(town)
    sim = town.sim
    for gate in town.gates:
        town.toggle(gate, confirm=True)
    gate = town.gates[0]
    x, y = gate.tiles[0]
    point = resolve_enemy_birth_position(sim.world, sim.buildings, center((x+1, y)))
    tile = sim.world.world_to_grid(*point)
    assert tile not in town.rings[0].interior | town.rings[0].boundary
    enemy = Goblin(*center((x-1, y)))
    sim.enemies.append(enemy)
    town.hit(gate, gate.hp, enemy)
    assert enemy.entity_id in sim.build_ai_view().wall_attackers
    assert not town.sealed
    town.begin_tick(config.WALL_REPAIR_DELAY_S / 2)
    assert not sim.peasants
    for _ in range(600):
        town.begin_tick(.1)
        get_pathfinding_budget().begin_frame()
        set_sim_now_ms(int(town.time * 1000))
        for builder in sim.peasants:
            builder.update(.1, {})
        town.check_crossings()
        if gate.hp:
            break
    assert gate.hp == gate.max_hp and gate.locked and town.sealed
    assert not town.alerts
