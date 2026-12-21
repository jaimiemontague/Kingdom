"""Player-driven action handlers (hire / build / bounty / HUD pin) — mechanical facade.

WK75 Round B-2c: these are pure mechanical moves of the GameEngine action methods
(WK69 pattern). Each function takes the live ``GameEngine`` as ``engine``; the body is
the original method body with ``self.`` rewritten to ``engine.``. ``game.engine`` keeps
1-line delegating wrappers, so all call sites (input_handler / hud / command_bar) and
tests are unchanged. Behavior is byte-identical.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from config import (
    TILE_SIZE,
    BUILDING_SIZES,
    BOUNTY_REWARD_LOW,
    BOUNTY_REWARD_MED,
    BOUNTY_REWARD_HIGH,
    GOTO_FLAG_BUILDING_PROXIMITY_TILES,
    GOTO_FLAG_COST,
)
from game.entities import Hero
from game.events import GameEventType
from game.sim.hero_housing import rehouse_heroes
from game.types import BountyType, HeroClass
from game.systems.pathfinding import invalidate_blocked_cache
from game.world import Visibility

if TYPE_CHECKING:
    from game.engine import GameEngine


GOTO_BOUNTY_TYPE = "goto"


def _show_goto_flag_error(engine: "GameEngine", message: str) -> None:
    """Route placement failures to the prominent HUD API when it exists."""
    hud = getattr(engine, "hud", None)
    shown = False
    show_center_error = getattr(hud, "show_center_error", None)
    if callable(show_center_error):
        try:
            show_center_error(message, duration_ms=2500)
            shown = True
        except TypeError:
            try:
                show_center_error(message)
                shown = True
            except Exception:
                shown = False
        except Exception:
            shown = False
    if not shown:
        add_message = getattr(hud, "add_message", None)
        if callable(add_message):
            add_message(message, (255, 100, 100))
    audio_system = getattr(engine, "audio_system", None)
    if audio_system is not None:
        audio_system.play_sfx("ui_error")


def _is_visible_world_tile(engine: "GameEngine", world_x: float, world_y: float) -> bool:
    grid_x, grid_y = engine.world.world_to_grid(world_x, world_y)
    visibility = getattr(engine.world, "visibility", None)
    if visibility is None:
        return False
    if grid_y < 0 or grid_x < 0:
        return False
    if grid_y >= len(visibility):
        return False
    row = visibility[grid_y]
    if grid_x >= len(row):
        return False
    return row[grid_x] == Visibility.VISIBLE


def _is_player_owned_non_lair_building(building: object) -> bool:
    if getattr(building, "hp", 1) <= 0:
        return False
    if getattr(building, "is_neutral", False):
        return False
    if getattr(building, "is_poi", False):
        return False
    if getattr(building, "is_lair", False) or hasattr(building, "stash_gold"):
        return False
    raw_type = getattr(building, "building_type", "")
    building_type = str(getattr(raw_type, "value", raw_type) or "").lower()
    return not building_type.endswith("_lair")


def _distance_sq_tiles_to_building(grid_x: int, grid_y: int, building: object) -> float:
    bx = getattr(building, "grid_x", None)
    by = getattr(building, "grid_y", None)
    if bx is not None and by is not None:
        try:
            size = getattr(building, "size", (1, 1)) or (1, 1)
            bw = max(1, int(size[0]))
            bh = max(1, int(size[1]))
            min_x = int(bx)
            max_x = min_x + bw - 1
            min_y = int(by)
            max_y = min_y + bh - 1
            dx = 0 if min_x <= grid_x <= max_x else min(abs(grid_x - min_x), abs(grid_x - max_x))
            dy = 0 if min_y <= grid_y <= max_y else min(abs(grid_y - min_y), abs(grid_y - max_y))
            return float(dx * dx + dy * dy)
        except Exception:
            pass

    center_x = float(getattr(building, "center_x", getattr(building, "x", 0.0)))
    center_y = float(getattr(building, "center_y", getattr(building, "y", 0.0)))
    target_x = (float(grid_x) + 0.5) * TILE_SIZE
    target_y = (float(grid_y) + 0.5) * TILE_SIZE
    dx_tiles = (target_x - center_x) / float(TILE_SIZE)
    dy_tiles = (target_y - center_y) / float(TILE_SIZE)
    return (dx_tiles * dx_tiles) + (dy_tiles * dy_tiles)


def _is_near_player_building(engine: "GameEngine", grid_x: int, grid_y: int) -> bool:
    radius = int(GOTO_FLAG_BUILDING_PROXIMITY_TILES)
    radius_sq = float(radius * radius)
    for building in getattr(engine, "buildings", []) or []:
        if not _is_player_owned_non_lair_building(building):
            continue
        if _distance_sq_tiles_to_building(grid_x, grid_y, building) <= radius_sq:
            return True
    return False


def try_hire_hero(engine: "GameEngine"):
    """Try to hire a hero from the selected guild building or auto-locate one."""
    allowed = frozenset({"warrior_guild", "ranger_guild", "rogue_guild", "wizard_guild", "temple"})

    def _is_hirable_guild(b) -> bool:
        bt = getattr(b, "building_type", "")
        if bt not in allowed:
            return False
        # Match building_panel / navigation: missing is_constructed → treat as built (see Building base).
        return getattr(b, "is_constructed", True) is True

    sel = engine.selected_building
    candidates = []
    if sel is not None and _is_hirable_guild(sel):
        candidates.append(sel)
    candidates.extend(b for b in engine.buildings if b is not sel and _is_hirable_guild(b))

    if not candidates:
        engine.hud.add_message("Requires a constructed guild (Warrior/Ranger/Rogue/Wizard) or Temple!", (255, 100, 100))
        if engine.audio_system is not None:
            engine.audio_system.play_sfx("ui_error")
        return

    guild = next(
        (b for b in candidates if not hasattr(b, "can_hire") or b.can_hire()), None
    )
    if guild is None:
        engine.hud.add_message("Guild is full!", (255, 100, 100))
        if engine.audio_system is not None:
            engine.audio_system.play_sfx("ui_error")
        return

    if not engine.economy.can_afford_hero():
        engine.hud.add_message("Not enough gold to hire!", (255, 100, 100))
        if engine.audio_system is not None:
            engine.audio_system.play_sfx("ui_error")
        return

    from game.systems.navigation import resolve_spawn_position, repair_spawn_position
    legacy = (guild.center_x + TILE_SIZE, guild.center_y)
    if resolve_spawn_position(engine.world, engine.buildings, guild, legacy, stable_key="hire_preflight") is None:
        _show_goto_flag_error(engine, "No safe space beside this guild.")
        return

    # Spawn hero near guild
    class_by_guild = {
        "warrior_guild": HeroClass.WARRIOR.value,
        "ranger_guild": HeroClass.RANGER.value,
        "rogue_guild": HeroClass.ROGUE.value,
        "wizard_guild": HeroClass.WIZARD.value,
        "temple": HeroClass.CLERIC.value,
    }
    hero_class = class_by_guild.get(guild.building_type, HeroClass.WARRIOR.value)
    # WK173 S3: no duplicate names in a session (same single seeded draw).
    sim = getattr(engine, "sim", None)
    taken_fn = getattr(sim, "taken_hero_names", None)
    hero = Hero(
        guild.center_x + TILE_SIZE,
        guild.center_y,
        hero_class=hero_class,
        taken_names=taken_fn() if callable(taken_fn) else None,
    )
    hero.bind_navigation_context(engine.world, engine.buildings)
    if not repair_spawn_position(hero, engine.world, engine.buildings, guild):
        _show_goto_flag_error(engine, "No safe space beside this guild.")
        return
    engine.economy.hire_hero()
    guild.hire_hero()
    # Set the hero's home building to this guild
    hero.home_building = guild

    engine.heroes.append(hero)
    register_name = getattr(sim, "register_hero_name", None)
    if callable(register_name):
        register_name(hero.name)
    if hasattr(hero, "set_event_bus"):
        hero.set_event_bus(engine.event_bus)
    engine.hud.add_message(f"{hero.name} the {hero_class.title()} joins your kingdom!", (100, 255, 100))
    engine.event_bus.emit({
        "type": "hero_hired",
        "x": float(hero.x),
        "y": float(hero.y),
    })


def place_building(engine: "GameEngine", grid_x: int, grid_y: int):
    """Place the selected building."""
    building_type = engine.building_menu.selected_building
    # WK159 item 5: castle-tier build gates (NEW builds only; existing
    # buildings are never restricted). Authoritative check in the sim; the
    # UI lane greys catalog entries from the same read-model.
    # Defensive read: headless harnesses stub `sim` with plain namespaces, and the
    # UI contract already treats gate absence as "allowed".
    _gate_fn = getattr(engine.sim, "building_gate_state", None)
    gate = _gate_fn(building_type) if callable(_gate_fn) else {"allowed": True}
    if not gate.get("allowed", True):
        gate_name = "guilds" if gate.get("gate") == "guilds" else "temples"
        _show_goto_flag_error(
            engine,
            f"Castle Tier {gate.get('tier', 1)} allows {gate.get('cap', 0)} {gate_name} "
            f"(you have {gate.get('count', 0)}). Upgrade the castle!",
        )
        return
    from game.sim.relocation import plan_placement_relocations, relocate_entity
    width, height = BUILDING_SIZES.get(building_type, (1, 1))
    relocations = plan_placement_relocations(engine.sim, (grid_x, grid_y, width, height))
    if relocations is None:
        _show_goto_flag_error(engine, "No safe space to move units clear of this building.")
        return

    if not engine.economy.buy_building(building_type):
        engine.hud.add_message("Not enough gold!", (255, 100, 100))
        if engine.audio_system is not None:
            engine.audio_system.play_sfx("ui_error")
        return

    # Create the building
    building = engine.building_factory.create(building_type, grid_x, grid_y)

    if building is None:
        return

    # WK45: If the player builds over a sapling, remove it (and clear the tile) so it
    # doesn't persist as an invisible blocking TREE tile.
    try:
        w, h = getattr(building, "size", (1, 1))
        engine.sim.remove_trees_in_footprint(int(grid_x), int(grid_y), int(w), int(h))
    except Exception:
        pass

    # Newly placed buildings start unconstructed (1 HP, non-targetable) until a peasant begins building.
    if hasattr(building, "mark_unconstructed"):
        building.mark_unconstructed()

    engine.buildings.append(building)
    rehouse_heroes(engine.sim)
    invalidate_blocked_cache()
    for entity, point in relocations:
        relocate_entity(entity, point)
    if hasattr(building, "set_event_bus"):
        building.set_event_bus(engine.event_bus)
    engine.building_menu.cancel_selection()
    engine.hud.add_message(f"Placed: {building_type.replace('_', ' ').title()} (awaiting construction)", (100, 255, 100))

    # Queue building placement event for EventBus subscribers (Audio/VFX).
    engine.event_bus.emit({
        "type": GameEventType.BUILDING_PLACED.value,
        "x": float(grid_x * TILE_SIZE),
        "y": float(grid_y * TILE_SIZE),
    })


BOUNTY_TIER_REWARDS = {
    "low": int(BOUNTY_REWARD_LOW),
    "med": int(BOUNTY_REWARD_MED),
    "high": int(BOUNTY_REWARD_HIGH),
}


def reward_for_tier(tier: str | None) -> int:
    """WK159 item 2: the reward-tier seam. The hidden Shift/Ctrl $60/$150
    tiers become this explicit parameter ("low"|"med"|"high")."""
    return BOUNTY_TIER_REWARDS.get(str(tier or "low").strip().lower(), int(BOUNTY_REWARD_LOW))


def peek_bounty_target(
    engine: "GameEngine", screen_pos: tuple[int, int], reward: int | None = None, tier: str | None = None
) -> dict:
    """WK159 items 2/3: authoritative hover-preview for an armed bounty.

    Resolves the typed target under the pointer through the SIM resolver
    (eligibility/affordability are never decided UI-side) and reports what a
    click would do. The UI lane renders this and passes ``kind``/``target_id``
    back to ``place_bounty_ex`` as the stale-target expectation.
    """
    if not _bounty_click_hits_world(engine, screen_pos):
        return {"kind": None, "eligible": False, "reason": "hud_chrome"}
    world_x, world_y = engine.pointer_world_xy((screen_pos[0], screen_pos[1]))
    resolved = engine.sim.resolve_typed_bounty_target(world_x, world_y)
    armed_reward = int(reward) if reward is not None else reward_for_tier(tier)
    cost = int(resolved["cost"]) if resolved.get("cost") is not None else armed_reward
    resolved.setdefault("affordable", int(engine.economy.player_gold) >= cost)
    resolved["armed_reward"] = armed_reward
    resolved["effective_cost"] = cost
    return resolved


def place_bounty_ex(
    engine: "GameEngine",
    screen_pos: tuple[int, int] | None = None,
    reward: int | None = None,
    tier: str | None = None,
    expected_kind: str | None = None,
    expected_target_id: str | None = None,
) -> dict:
    """WK159 items 2/3: the full armed-click bounty command (rich state).

    Typed targeting through the real command path: clicking a DISCOVERED lair
    places ATTACK_LAIR (tier-scaled cost = LAIR_BOUNTY_COST x threat_level);
    clicking an OWN THREATENED building (building_threatened) places
    DEFEND_BUILDING at the armed reward; anywhere else places explore (full
    pay only on not-yet-VISIBLE ground). All validation + the atomic debit
    happen in ``SimEngine.place_player_bounty``; this facade adds pointer
    conversion + HUD feedback. Returns the authoritative state dict.
    """
    if screen_pos is not None and not _bounty_click_hits_world(engine, screen_pos):
        return {"ok": False, "placed": False, "reason": "hud_chrome"}
    mouse_pos = screen_pos
    if mouse_pos is None:
        mouse_pos = engine.input_manager.get_mouse_pos() if getattr(engine, "input_manager", None) else pygame.mouse.get_pos()
    world_x, world_y = engine.pointer_world_xy((mouse_pos[0], mouse_pos[1]))
    if screen_pos is not None and not (
        0 <= world_x < engine.world.width * TILE_SIZE
        and 0 <= world_y < engine.world.height * TILE_SIZE
    ):
        return {"ok": False, "placed": False, "reason": "out_of_bounds"}

    # Reward-tier seam: explicit reward wins (legacy armed flow), else tier.
    if reward is None:
        reward = reward_for_tier(tier)

    # Duck-typed engines (test stubs / external harnesses) without the WK159
    # sim command keep the EXACT legacy explore-only contract.
    if not callable(getattr(getattr(engine, "sim", None), "place_player_bounty", None)):
        if not engine.economy.add_bounty(int(reward)):
            engine.hud.add_message("Not enough gold for bounty!", (255, 100, 100))
            if engine.audio_system is not None:
                engine.audio_system.play_sfx("ui_error")
            return {"ok": False, "placed": False, "reason": "insufficient_gold"}
        engine.bounty_system.place_bounty(world_x, world_y, int(reward), BountyType.EXPLORE.value)
        engine.hud.add_message(f"Bounty placed (${int(reward)}). Heroes will respond.", (255, 215, 0))
        engine.event_bus.emit({
            "type": GameEventType.BOUNTY_PLACED.value,
            "x": float(world_x),
            "y": float(world_y),
        })
        return {
            "ok": True,
            "placed": True,
            "reason": None,
            "kind": BountyType.EXPLORE.value,
            "cost": int(reward),
            "x": float(world_x),
            "y": float(world_y),
        }

    state = engine.sim.place_player_bounty(
        float(world_x),
        float(world_y),
        reward=int(reward),
        expected_kind=expected_kind,
        expected_target_id=expected_target_id,
    )

    hud = getattr(engine, "hud", None)
    add_message = getattr(hud, "add_message", None)
    if state.get("ok"):
        kind = str(state.get("kind", "explore"))
        cost = int(state.get("cost", reward))
        if callable(add_message):
            if kind == BountyType.ATTACK_LAIR.value:
                target_name = str(state.get("target_type", "lair")).replace("_", " ").title()
                add_message(f"Attack bounty posted: {target_name} (${cost}).", (255, 215, 0))
            elif kind == BountyType.DEFEND_BUILDING.value:
                target_name = str(state.get("target_type", "building")).replace("_", " ").title()
                add_message(f"Defense bounty posted: {target_name} (${cost}).", (255, 215, 0))
            elif state.get("placed_tile_visible"):
                add_message(
                    f"Bounty placed (${cost}) on explored ground — pays half on claim.",
                    (255, 215, 0),
                )
            else:
                add_message(f"Bounty placed (${cost}). Heroes will respond.", (255, 215, 0))
    else:
        reason = str(state.get("reason", "") or "")
        error_text = {
            "insufficient_gold": "Not enough gold for bounty!",
            "duplicate_bounty": "That target already has a bounty.",
            "stale_target": "Target is gone — bounty not placed.",
        }.get(reason)
        if error_text:
            _show_goto_flag_error(engine, error_text)
    return state


def _bounty_click_hits_world(engine: "GameEngine", screen_pos: tuple[int, int]) -> bool:
    """UI padding and an Ursina raycast miss cannot confirm paid placement."""
    virtual_pos = screen_pos
    if getattr(engine, "_ursina_viewer", False):
        if getattr(engine, "_ursina_pointer_world_sim", None) is None:
            return False
        virtual_pos = engine.input_manager.get_mouse_pos()
    if not engine.screen.get_rect().collidepoint(virtual_pos):
        return False
    return not engine.hud.virtual_pointer_in_hud_chrome(
        virtual_pos, engine.screen, engine.get_game_state()
    )


def place_bounty(
    engine: "GameEngine", screen_pos: tuple[int, int] | None = None, reward: int | None = None
) -> bool:
    """Place a bounty, optionally confirming an armed reward at a map click.

    WK159 items 2/3: this is now a thin bool wrapper over ``place_bounty_ex``
    — the SAME armed click is target-typed by the sim resolver (discovered
    lair -> ATTACK_LAIR at tier-scaled cost; own threatened building ->
    DEFEND_BUILDING at the armed reward; else explore). Call sites
    (input/mouse.py armed flow, EngineCommandHub) are unchanged. The
    BOUNTY_PLACED event is emitted by the sim command (not here) so it fires
    exactly once per placement.
    """
    # Keep legacy direct callers' modifier tiers; armed input supplies its fixed reward.
    if reward is None:
        mods = engine.input_manager.get_key_mods() if getattr(engine, "input_manager", None) else {}
        if not getattr(engine, "input_manager", None):
            pg_mods = pygame.key.get_mods()
            mods = {'ctrl': bool(pg_mods & pygame.KMOD_CTRL), 'shift': bool(pg_mods & pygame.KMOD_SHIFT)}
        if mods.get('ctrl'):
            reward = int(BOUNTY_REWARD_HIGH)
        elif mods.get('shift'):
            reward = int(BOUNTY_REWARD_MED)
        else:
            reward = int(BOUNTY_REWARD_LOW)

    state = place_bounty_ex(engine, screen_pos=screen_pos, reward=int(reward))
    # Failure feedback (message + ui_error sfx) is routed inside
    # place_bounty_ex via _show_goto_flag_error — no duplicate sfx here.
    return bool(state.get("ok", False))


def place_goto_flag(engine: "GameEngine", screen_pos: tuple[int, int] | None = None):
    """Place a validated Go-To Flag bounty at the current mouse position."""
    if screen_pos is None:
        if getattr(engine, "input_manager", None):
            mouse_pos = engine.input_manager.get_mouse_pos()
        else:
            mouse_pos = pygame.mouse.get_pos()
    else:
        mouse_pos = screen_pos

    world_x, world_y = engine.pointer_world_xy((mouse_pos[0], mouse_pos[1]))
    grid_x, grid_y = engine.world.world_to_grid(world_x, world_y)

    if not _is_visible_world_tile(engine, world_x, world_y):
        _show_goto_flag_error(engine, "Go-To Flag needs visible ground.")
        return None

    if not _is_near_player_building(engine, grid_x, grid_y):
        _show_goto_flag_error(
            engine,
            f"Go-To Flag must be within {GOTO_FLAG_BUILDING_PROXIMITY_TILES} tiles of a player building.",
        )
        return None

    if not engine.economy.add_bounty(int(GOTO_FLAG_COST)):
        _show_goto_flag_error(engine, f"Not enough gold for Go-To Flag (${GOTO_FLAG_COST}).")
        return None

    bounty = engine.bounty_system.place_bounty(
        world_x,
        world_y,
        reward=int(GOTO_FLAG_COST),
        bounty_type=GOTO_BOUNTY_TYPE,
    )

    add_message = getattr(getattr(engine, "hud", None), "add_message", None)
    if callable(add_message):
        add_message(f"Go-To Flag placed (${GOTO_FLAG_COST}). Nearby heroes may respond.", (100, 255, 220))

    engine.event_bus.emit({
        "type": GameEventType.BOUNTY_PLACED.value,
        "x": float(world_x),
        "y": float(world_y),
        "bounty_type": GOTO_BOUNTY_TYPE,
        "reward": int(GOTO_FLAG_COST),
    })
    return bounty


# ---------------------------------------------------------------------------
# WK159 items 4/5 — sovereign commands (castle upgrade / tax stance / decree).
# Thin facades: the SIM command is authoritative (validation + atomic debit);
# these add HUD feedback for the pygame/Ursina shell. The UI lane calls them
# through EngineCommandHub and renders the returned state.
# ---------------------------------------------------------------------------

def try_upgrade_castle(engine: "GameEngine") -> dict:
    """Upgrade Castle command ($500 / $1000 — Palace contract revived)."""
    state = engine.sim.upgrade_castle()
    if not state.get("ok"):
        error_text = {
            "insufficient_gold": f"Not enough gold to upgrade the castle (${state.get('upgrade_cost', 0)}).",
            "max_tier": "The castle is already at its highest tier.",
            "no_castle": "No castle to upgrade.",
        }.get(str(state.get("reason")))
        if error_text:
            _show_goto_flag_error(engine, error_text)
    return state


def set_tax_stance(engine: "GameEngine", stance: str) -> dict:
    """Tax stance command (low / normal / high; normal == today's 25%)."""
    state = engine.sim.set_tax_stance(stance)
    if not state.get("ok"):
        _show_goto_flag_error(engine, "Unknown tax stance.")
    return state


def activate_decree(engine: "GameEngine", decree_id: str = "call_to_arms") -> dict:
    """Royal decree command (WK151 architecture; Call to Arms first — D6)."""
    state = engine.sim.activate_decree(decree_id)
    if not state.get("ok"):
        error_text = {
            "insufficient_gold": f"Not enough gold to proclaim (${state.get('cost', 0)}).",
            "cooldown": "The court must rest before another decree.",
            "already_active": "A decree is already in force.",
            "no_threat": "No threat warrants a Call to Arms right now.",
            "disabled": None,  # hidden feature state: no toast
            "unknown_decree": None,
        }.get(str(state.get("reason")), None)
        if error_text:
            _show_goto_flag_error(engine, error_text)
    return state


def apply_hud_pin_action(engine: "GameEngine", action: str) -> None:
    """WK51: Pin / unpin / recall (UI state + camera + selection only)."""
    from game.sim.timebase import now_ms as sim_now_ms

    hud = getattr(engine, "hud", None)
    if hud is None:
        return
    pin_slot = getattr(hud, "_pin_slot", None)
    if pin_slot is None:
        return
    now_ms = int(sim_now_ms())
    if action == "open_memorial":
        engine.paused = True
        setattr(engine, "_ursina_hud_force_upload", True)
        return
    if action == "close_memorial_unpause":
        engine.paused = False
        mc = getattr(hud, "memorial_card", None)
        if mc is not None:
            mc.hide()
        if hasattr(hud, "_pending_memorial"):
            hud._pending_memorial = None
        setattr(engine, "_ursina_hud_force_upload", True)
        return
    if action == "open_building_interior":
        engine.paused = True
        setattr(engine, "_ursina_hud_force_upload", True)
        return
    if action == "close_building_interior_unpause":
        bio = getattr(hud, "building_interior_overlay", None)
        engine.paused = bool(getattr(bio, "was_paused", False))
        if bio is not None:
            bio.hide()
        setattr(engine, "_ursina_hud_force_upload", True)
        return
    if action == "confirm_demolish":
        dco = getattr(hud, "demolish_confirm_overlay", None)
        if dco is not None and dco.visible:
            building = dco.building
            dco.hide()
            if building and building in engine.buildings and building.building_type != "castle":
                building.hp = 0
                engine._cleanup_destroyed_buildings(emit_messages=False)
                building_name = building.building_type.replace("_", " ").title()
                hud.add_message(f"Demolished: {building_name}", (255, 255, 255))
                engine.building_panel.deselect()
                engine.selected_building = None
        setattr(engine, "_ursina_hud_force_upload", True)
        return
    if action == "expand_watch_card":
        if hasattr(hud, "_watch_card_expanded"):
            hud._watch_card_expanded = True
        setattr(engine, "_ursina_hud_force_upload", True)
        return
    if action == "pin_hero":
        sel = getattr(engine, "selected_hero", None)
        if sel is None:
            return
        hid = str(getattr(sel, "hero_id", "") or "").strip()
        if not hid:
            return
        pin_slot.pin(hid, now_ms)
        setattr(engine, "_ursina_hud_force_upload", True)
        return
    if action == "unpin_hero":
        pin_slot.unpin()
        setattr(engine, "_ursina_hud_force_upload", True)
        return
    if action == "recall_pinned_hero":
        if pin_slot.is_fallen() or pin_slot.hero_id is None:
            return
        target = engine._find_hero_by_id(pin_slot.hero_id)
        if target is None:
            return
        engine.selected_hero = target
        engine.center_camera_on_world_pos(float(target.x), float(target.y))
        if hasattr(engine, "hud"):
            try:
                if pin_slot.hero_id is not None and not getattr(engine.hud, "_watch_card_expanded", True):
                    engine.hud._watch_card_expanded = True
            except Exception:
                pass
        return
