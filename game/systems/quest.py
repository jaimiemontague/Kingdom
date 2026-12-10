"""WK126 — Quest data model + QuestSystem (Herald's Post on-map quests).

Deliberately a near-clone of the bounty system (game/systems/bounty.py): the
player funds a reward (gold escrow at creation, ``economy.fund_quest``), a hero
accepts the offer at a Quest-Giver NPC, and the system detects completion and
pays the accepted hero via ``hero.add_gold(reward)`` (the existing 25%-tax
payout path — no new payout plumbing).

Quest types (the Wave-2 contract vocabulary):
    "raid_lair"       target = lair object        (completes via LAIR_CLEARED routing)
    "slay_enemy_type" target = enemy_type str     (ENEMY_KILLED counter; ``count`` kills)
    "find_poi"        target = POI object         (accepting-hero proximity poll)
    "explore_far"     target = (tile_x, tile_y)   (fog SEEN poll around the tile)

DIGEST RAILS (WK126 central constraint — tests/test_wk67_ai_boundary.py):
``QuestSystem.update`` EARLY-RETURNS (no events, no RNG, no state mutation)
when ``self.quests`` is empty, and the system draws NO randomness ever. The
event-routing hooks (``on_lair_cleared`` / ``on_enemy_killed``) early-return the
same way. The WK67 digest scenario contains zero quests, so every path here is
structurally unreachable in it.

Determinism: time only from ``game.sim.timebase.now_ms``; NO RNG in this module.

Failure policy (PM decision of record, WK133 kickoff): rewards are GOLD-ONLY;
on failure the escrow is CONSUMED (no refund) and the giver becomes re-armable;
``QUEST_FAILED`` is emitted.
"""
from __future__ import annotations

from collections import namedtuple

from config import (
    QUEST_EXPLORE_REVEAL_RADIUS_TILES,
    TILE_SIZE,
)
from game.events import GameEventType
from game.sim.timebase import now_ms as sim_now_ms
from game.systems.protocol import GameSystem, SystemContext

# The four in-scope quest types (rare-item quests are deferred — no loot system).
QUEST_TYPES = ("raid_lair", "slay_enemy_type", "find_poi", "explore_far")

# Arrival radius for find_poi completion (mirrors the 2-tile proximity used by
# bounty claims / POI interactions). WK168: measured to the target's
# footprint reach hull (``footprint_reach_point``), not its center.
_FIND_POI_ARRIVAL_PX = TILE_SIZE * 2

# explore_far: the accepting hero must actually be the one at the frontier when
# the tiles flip SEEN — "nearby" = within (reveal radius + hero vision slack).
_EXPLORE_HERO_NEARBY_PX = TILE_SIZE * (QUEST_EXPLORE_REVEAL_RADIUS_TILES + 5)

# ---------------------------------------------------------------------------
# WK165 (audit P1-9): accepted-quest stall watchdog + timeout. Raw string event
# type until GameEventType grows a member (Agent 03 owns game/events.py; the
# EventBus normalizes plain strings already).
# ---------------------------------------------------------------------------
QUEST_STALLED_EVENT = "quest_stalled"

# Per-type sim-time budgets for an ACCEPTED quest before the watchdog emits
# QUEST_STALLED and re-pins the hero; after the grace window the quest fails
# with reason "expired" (D8: 50% escrow refund — no-fault for the player).
_QUEST_STALL_BUDGET_MS = {
    "raid_lair": 360_000,
    "slay_enemy_type": 600_000,
    "find_poi": 300_000,
    "explore_far": 480_000,
}
_QUEST_EXPIRE_GRACE_MS = 120_000

# D8 refund policy (audit P2-13): no-fault failures refund 50% of the escrow.
# Hero death/capture forfeits (the player's champion failed on the job).
_REFUND_REASONS = frozenset({"target_gone", "giver_destroyed", "expired"})

# QUEST_HERO_RETURNED bookkeeping (audit P2-14): emitted for real when the
# completing hero next arrives home (bounded list; stale entries dropped).
_RETURN_HOME_RADIUS_PX = TILE_SIZE * 2
_RETURN_TRACK_TTL_MS = 180_000
_RETURN_TRACK_CAP = 8


# ---------------------------------------------------------------------------
# Plain-data AI snapshots (the T4 boundary contract — immutable, no live refs).
# ``SimEngine.build_ai_view`` fills ``view.quests`` / ``view.quest_givers`` with
# tuples of these; Agent 06 reads attributes only.
# ---------------------------------------------------------------------------
QuestAiInfo = namedtuple(
    "QuestAiInfo",
    [
        "quest_id",     # int
        "giver_id",     # str — owning Herald's Post Building.entity_id
        "quest_type",   # one of QUEST_TYPES
        "target",       # plain-data target summary (NEVER an object ref):
                        #   raid_lair/find_poi -> target building's entity_id str
                        #   slay_enemy_type    -> the enemy_type str
                        #   explore_far        -> "gx,gy" tile str
        "reward",       # int gold (player-escrowed)
        "is_open",      # bool — funded, unaccepted, not completed/failed
        "accepted_by",  # str hero_id or None
        "x",            # float world px of the objective (0.0 for slay_enemy_type)
        "y",
        "count",        # int — N kills for slay_enemy_type, else 1
        "progress",     # int — kill counter for slay, 0/1 otherwise
    ],
)

QuestGiverAiInfo = namedtuple(
    "QuestGiverAiInfo",
    [
        "giver_id",        # str — owning post's Building.entity_id
        "x",               # float world px (NPC stands beside its post)
        "y",
        "is_open",         # bool — the post has an open (unaccepted) quest
        "interact_radius", # float px — arrival radius at the NPC
    ],
)


class Quest:
    """A player-funded quest offer attached to a Herald's Post quest-giver."""

    _NEXT_ID = 1

    def __init__(self, giver_id, quest_type, target, reward, *, count=1, created_time_ms=None):
        self.quest_id = Quest._NEXT_ID
        Quest._NEXT_ID += 1
        self.giver_id = str(giver_id)
        self.quest_type = str(quest_type)  # see QUEST_TYPES
        self.target = target               # lair obj | enemy_type str | poi obj | (tile_x, tile_y)
        self.count = max(1, int(count)) if self.quest_type == "slay_enemy_type" else 1
        self.progress = 0
        self.reward = int(reward)          # PLAYER-funded gold (escrowed at creation)
        self.funded = True
        self.accepted_by = None            # hero_id (str) once a hero takes it
        self.accepted_by_name = None       # display-name mirror for HUD messages
        self.accepted_time_ms = None
        self.completed = False
        self.failed = False
        self.created_time_ms = (
            int(created_time_ms) if created_time_ms is not None else int(sim_now_ms())
        )
        # WK165 watchdog/refund bookkeeping.
        self.stalled_at_ms = None       # set once when QUEST_STALLED fires
        self.refund_gold = 0            # D8 refund decided at failure (paid once)

    @property
    def is_open(self) -> bool:
        """Funded, unaccepted, not finished — drives the '!' marker + AI candidates."""
        return bool(self.funded) and self.accepted_by is None and not self.completed and not self.failed

    def accept(self, hero) -> bool:
        """A hero takes this offer. Returns False if it is no longer open."""
        if not self.is_open:
            return False
        self.accepted_by = str(getattr(hero, "hero_id", "") or "")
        self.accepted_by_name = str(getattr(hero, "name", "") or "")
        self.accepted_time_ms = int(sim_now_ms())
        return True

    def is_target_alive(self, buildings: list) -> bool:
        """Whether the quest's objective still exists (pre/post acceptance)."""
        if self.quest_type == "raid_lair":
            return (self.target in buildings) and getattr(self.target, "hp", 1) > 0
        if self.quest_type == "find_poi":
            return self.target in buildings
        # slay_enemy_type: valid while target is a non-empty enemy-type string.
        if self.quest_type == "slay_enemy_type":
            return isinstance(self.target, str) and bool(self.target.strip())
        # explore_far: a map tile never disappears.
        return True

    def get_goal_position(self) -> tuple[float, float]:
        """World-px objective position (0,0 for slay_enemy_type — hunt anywhere)."""
        if self.quest_type in ("raid_lair", "find_poi") and self.target is not None:
            return (
                float(getattr(self.target, "center_x", getattr(self.target, "x", 0.0))),
                float(getattr(self.target, "center_y", getattr(self.target, "y", 0.0))),
            )
        if self.quest_type == "explore_far" and isinstance(self.target, (tuple, list)):
            tx, ty = self.target
            return (
                (float(tx) + 0.5) * TILE_SIZE,
                (float(ty) + 0.5) * TILE_SIZE,
            )
        return (0.0, 0.0)

    def target_summary(self) -> str:
        """Plain-data target identifier for the AI boundary (never an object)."""
        if self.quest_type == "slay_enemy_type":
            return str(self.target)
        if self.quest_type == "explore_far" and isinstance(self.target, (tuple, list)):
            return f"{int(self.target[0])},{int(self.target[1])}"
        return str(getattr(self.target, "entity_id", "") or "")

    def to_ai_info(self) -> QuestAiInfo:
        gx, gy = self.get_goal_position()
        return QuestAiInfo(
            quest_id=int(self.quest_id),
            giver_id=str(self.giver_id),
            quest_type=str(self.quest_type),
            target=self.target_summary(),
            reward=int(self.reward),
            is_open=bool(self.is_open),
            accepted_by=self.accepted_by,
            x=float(gx),
            y=float(gy),
            count=int(self.count),
            progress=int(self.progress),
        )


class QuestSystem(GameSystem):
    """Holds quests; registered/ticked on SimEngine mirroring BountySystem.

    DIGEST GUARD #2: ``update`` early-returns (no events, no RNG, no mutation)
    when there are no quests. This module never draws RNG at all.
    """

    def __init__(self):
        self.quests: list[Quest] = []
        self.total_completed = 0
        self.total_failed = 0
        # WK165: refunds decided in bus-hook failure paths (no economy in
        # scope) are queued and paid on the next update() tick, exactly once.
        self._pending_refunds: list[tuple[int, int]] = []  # (quest_id, amount)
        # WK165 (audit P2-14): completing heroes tracked until they get home.
        self._pending_returns: list[dict] = []

    # ------------------------------------------------------------------
    # Creation / lookup (escrow is debited by the caller — SimEngine.create_quest
    # runs economy.fund_quest BEFORE calling this; the UI never calls this raw).
    # ------------------------------------------------------------------
    def create_quest(self, giver_id, quest_type, target, reward, *, count=1) -> Quest:
        quest = Quest(giver_id, quest_type, target, reward, count=count)
        self.quests.append(quest)
        return quest

    def has_open_quest_for(self, giver_id) -> bool:
        gid = str(giver_id)
        return any(q.is_open and q.giver_id == gid for q in self.quests)

    def open_quest_for(self, giver_id) -> Quest | None:
        """The first open offer on this giver (what a hero is shown on arrival).

        Ordering guarantee (WK165, audit P2-19): ``self.quests`` is append-only
        creation-ordered, so this is deterministically the OLDEST open offer.
        """
        gid = str(giver_id)
        for q in self.quests:
            if q.is_open and q.giver_id == gid:
                return q
        return None

    def get_quest(self, quest_id) -> Quest | None:
        """WK165 (audit P2-19): stable id lookup so the accept path can bind
        the exact quest that was SHOWN to the hero, not whichever offer happens
        to be first-open by the time the decision arrives (Agent 06 consumes)."""
        qid = int(quest_id)
        for q in self.quests:
            if int(q.quest_id) == qid:
                return q
        return None

    def get_active_quests(self) -> list[Quest]:
        return [q for q in self.quests if not q.completed and not q.failed]

    # ------------------------------------------------------------------
    # Tick (GameSystem protocol)
    # ------------------------------------------------------------------
    def update(self, ctx: SystemContext, dt: float) -> None:
        # DIGEST GUARD #2 — complete no-op when there are no quests (and no
        # deferred bookkeeping, which can only exist after quests existed).
        if not self.quests and not self._pending_refunds and not self._pending_returns:
            return
        _ = dt

        heroes = ctx.heroes or []
        buildings = ctx.buildings or []
        now = int(sim_now_ms())

        self._flush_pending_refunds(ctx.economy)
        self._tick_pending_returns(heroes, getattr(ctx, "castle", None), ctx.event_bus, now)

        for quest in self.quests:
            if quest.completed or quest.failed:
                continue

            # Target gone before/after acceptance -> fail (D8: 50% refund —
            # the objective was cleared/removed through no fault of the hero).
            if not quest.is_target_alive(buildings):
                self._fail(quest, ctx.event_bus, reason="target_gone", economy=ctx.economy)
                continue

            if quest.accepted_by is None:
                continue

            hero = _find_hero(heroes, quest.accepted_by)
            if hero is None or not getattr(hero, "is_alive", True):
                self._fail(quest, ctx.event_bus, reason="hero_died", economy=ctx.economy)
                continue
            if getattr(hero, "is_captured", False):
                # WK165 (audit P1-9): capture keeps is_alive True — a captured
                # hero can never finish the job; fail loudly instead of dangling.
                self._fail(quest, ctx.event_bus, reason="hero_captured", economy=ctx.economy)
                continue

            # WK165 (audit P1-9): accepted-quest watchdog — stall event +
            # re-pin at the budget, hard "expired" failure after the grace.
            if self._tick_quest_watchdog(quest, hero, ctx, now):
                continue

            if quest.quest_type == "find_poi":
                # WK168: footprint-aware arrival — a 5x5 POI's center is
                # unstandable, so measure to its reach hull (1x1 -> center).
                gx, gy = footprint_reach_point(
                    hero, quest.get_goal_position(), footprint_reach_rect(quest.target)
                )
                if _dist_sq(hero, gx, gy) <= _FIND_POI_ARRIVAL_PX * _FIND_POI_ARRIVAL_PX:
                    self._complete(quest, hero, ctx.event_bus)
            elif quest.quest_type == "explore_far":
                if self._explore_far_done(quest, hero, ctx.world):
                    self._complete(quest, hero, ctx.event_bus)
            elif quest.quest_type == "slay_enemy_type":
                # Progress is incremented by on_enemy_killed; double-check here so
                # a quest can never get stuck if the hook completed-check races.
                if quest.progress >= quest.count:
                    self._complete(quest, hero, ctx.event_bus)
            elif quest.quest_type == "raid_lair":
                # raid_lair completes via on_lair_cleared (LAIR_CLEARED routing);
                # WK133 QA gap 1: re-pin a raider who got pulled into combat and
                # came back IDLE with no target (quest would otherwise dangle).
                self._repin_idle_raider(quest, hero)

        # Drop finished quests (mirrors BountySystem.cleanup) — the giver becomes
        # re-armable because has_open_quest_for / open_quest_for no longer match.
        if any(q.completed or q.failed for q in self.quests):
            self.quests = [q for q in self.quests if not q.completed and not q.failed]

    # ------------------------------------------------------------------
    # WK165 watchdog / refunds / hero-returned tracking
    # ------------------------------------------------------------------
    def _tick_quest_watchdog(self, quest: Quest, hero, ctx: SystemContext, now: int) -> bool:
        """Stall + expiry for an accepted quest. True -> quest was failed."""
        accepted_ms = quest.accepted_time_ms
        if accepted_ms is None:
            return False
        budget = int(_QUEST_STALL_BUDGET_MS.get(quest.quest_type, 360_000))
        age = now - int(accepted_ms)
        if age <= budget:
            return False
        if quest.stalled_at_ms is None:
            quest.stalled_at_ms = int(now)
            if ctx.event_bus is not None:
                ctx.event_bus.emit(
                    {
                        "type": QUEST_STALLED_EVENT,
                        "quest_id": int(quest.quest_id),
                        "quest_type": str(quest.quest_type),
                        "giver_id": str(quest.giver_id),
                        "reason": "quest_timeout",
                        "hero": str(quest.accepted_by_name or ""),
                        "hero_id": str(quest.accepted_by or ""),
                        "time_ms": int(now),
                    }
                )
            # Remediation: the raid_lair-style re-pin, generalized (P1-9).
            self._repin_hero_toward_goal(quest, hero)
            return False
        if age > budget + _QUEST_EXPIRE_GRACE_MS:
            self._fail(quest, ctx.event_bus, reason="expired", economy=ctx.economy)
            return True
        return False

    @staticmethod
    def _repin_hero_toward_goal(quest: Quest, hero) -> None:
        """Point a fit, idle/roaming accepted hero back at the objective.

        slay_enemy_type has no fixed goal position — no re-pin (the timeout
        alone bounds it). Wounded heroes keep their retreat/rest cycle."""
        if quest.quest_type == "slay_enemy_type":
            return
        from game.entities.hero import HeroState  # lazy: avoid entity import cycle

        max_hp = float(getattr(hero, "max_hp", 0) or 0)
        if max_hp > 0 and float(getattr(hero, "hp", 0) or 0) < 0.6 * max_hp:
            return
        if getattr(hero, "is_inside_building", False):
            return
        if getattr(hero, "state", None) not in (HeroState.IDLE, HeroState.MOVING):
            return
        set_target_position = getattr(hero, "set_target_position", None)
        if not callable(set_target_position):
            return
        gx, gy = quest.get_goal_position()
        set_target_position(float(gx), float(gy))
        hero.state = HeroState.MOVING

    def _flush_pending_refunds(self, economy) -> None:
        if not self._pending_refunds:
            return
        pay = getattr(economy, "refund_quest_escrow", None)
        if not callable(pay):
            return
        pending, self._pending_refunds = self._pending_refunds, []
        for quest_id, amount in pending:
            pay(amount, kind="quest", reference=f"quest:{int(quest_id)}")

    def _tick_pending_returns(self, heroes: list, castle, event_bus, now: int) -> None:
        """Audit P2-14: emit QUEST_HERO_RETURNED when the hero really gets home."""
        if not self._pending_returns:
            return
        kept: list[dict] = []
        for entry in self._pending_returns:
            if now - int(entry.get("completed_ms", 0)) > _RETURN_TRACK_TTL_MS:
                continue
            hero = _find_hero(heroes, entry.get("hero_id", ""))
            if hero is None or not getattr(hero, "is_alive", True) or getattr(hero, "is_captured", False):
                continue
            home = getattr(hero, "home_building", None) or castle
            if home is None:
                continue
            hx = float(getattr(home, "center_x", getattr(home, "x", 0.0)))
            hy = float(getattr(home, "center_y", getattr(home, "y", 0.0)))
            if _dist_sq(hero, hx, hy) <= _RETURN_HOME_RADIUS_PX * _RETURN_HOME_RADIUS_PX:
                if event_bus is not None:
                    event_bus.emit(
                        {
                            "type": GameEventType.QUEST_HERO_RETURNED.value,
                            "quest_id": int(entry.get("quest_id", 0)),
                            "hero": str(entry.get("hero_name", "") or ""),
                            "hero_id": str(entry.get("hero_id", "") or ""),
                            "time_ms": int(now),
                        }
                    )
                continue
            kept.append(entry)
        self._pending_returns = kept

    # ------------------------------------------------------------------
    # Event-routing hooks (called from SimEngine._route_combat_events)
    # ------------------------------------------------------------------
    def on_lair_cleared(self, lair_obj, heroes: list, event_bus) -> None:
        """raid_lair completion: match accepted quests whose target IS that lair."""
        if not self.quests:
            return
        for quest in self.quests:
            if quest.completed or quest.failed:
                continue
            if quest.quest_type != "raid_lair" or quest.target is not lair_obj:
                continue
            if quest.accepted_by is None:
                # Lair cleared before any hero took the offer: objective is gone.
                self._fail(quest, event_bus, reason="target_gone")
                continue
            hero = _find_hero(heroes, quest.accepted_by)
            if hero is None or not getattr(hero, "is_alive", True):
                self._fail(quest, event_bus, reason="hero_died")
                continue
            self._complete(quest, hero, event_bus)

    def on_enemy_killed(self, enemy_type: str, killer_hero, event_bus) -> None:
        """slay_enemy_type progress: kills by the ACCEPTING hero of the right type."""
        if not self.quests:
            return
        if killer_hero is None:
            return
        killer_id = str(getattr(killer_hero, "hero_id", "") or "")
        etype = str(enemy_type or "")
        for quest in self.quests:
            if quest.completed or quest.failed:
                continue
            if quest.quest_type != "slay_enemy_type" or quest.accepted_by is None:
                continue
            if quest.accepted_by != killer_id or str(quest.target) != etype:
                continue
            quest.progress += 1
            if quest.progress >= quest.count:
                self._complete(quest, killer_hero, event_bus)

    def on_giver_destroyed(self, giver_id, event_bus) -> None:
        """WK133: the giver's Herald's Post was destroyed (NPC culled).

        An OPEN (unaccepted) offer on that giver is unreachable forever — there
        is no NPC left to walk to — so it FAILS (escrow consumed per the PM
        decision of record, ``QUEST_FAILED`` emitted) and is dropped immediately
        so ``view.quests`` stops carrying it. An ACCEPTED quest SURVIVES: the
        hero is already on the job and completion pays normally.
        """
        if not self.quests:
            return  # DIGEST GUARD — complete no-op when there are no quests.
        gid = str(giver_id)
        dropped = False
        for quest in self.quests:
            if quest.completed or quest.failed:
                continue
            if quest.giver_id == gid and quest.accepted_by is None:
                self._fail(quest, event_bus, reason="giver_destroyed")
                dropped = True
        if dropped:
            self.quests = [q for q in self.quests if not q.completed and not q.failed]

    # ------------------------------------------------------------------
    # Completion / failure internals
    # ------------------------------------------------------------------
    @staticmethod
    def _repin_idle_raider(quest: Quest, hero) -> None:
        """WK133 QA gap 1: an accepted raider who finished an interrupting fight
        or rest/shop detour can lose attack access before the lair dies. Re-point
        a fit, accepted raider at the still-alive lair and clear stale
        inside-building attack gates. Wounded raiders keep their normal
        retreat/rest cycle instead of being thrown back at the lair to die."""
        from game.entities.hero import HeroState  # lazy: avoid entity import cycle

        max_hp = float(getattr(hero, "max_hp", 0) or 0)
        if max_hp > 0 and float(getattr(hero, "hp", 0)) < 0.6 * max_hp:
            return
        if getattr(hero, "is_inside_building", False):
            pop_out = getattr(hero, "pop_out_of_building", None)
            if callable(pop_out):
                try:
                    pop_out()
                except Exception:
                    hero.is_inside_building = False
                    hero.inside_building = None
                    hero.inside_timer = 0.0
            else:
                hero.is_inside_building = False
                hero.inside_building = None
                hero.inside_timer = 0.0
            hero.can_attack = True
            hero.attack_blocked_reason = ""
        if getattr(hero, "state", None) not in (HeroState.IDLE, HeroState.MOVING):
            return
        if getattr(hero, "target", None) not in (None, quest.target):
            return
        lair = quest.target
        hero.target = lair  # live-entity target: the MOVING/FIGHTING path raids it
        hero.set_target_position(
            float(getattr(lair, "center_x", getattr(lair, "x", hero.x))),
            float(getattr(lair, "center_y", getattr(lair, "y", hero.y))),
        )
        hero.state = HeroState.MOVING
    def _explore_far_done(self, quest: Quest, hero, world) -> bool:
        """All tiles within QUEST_EXPLORE_REVEAL_RADIUS_TILES of the target tile are
        SEEN (or better) AND the accepting hero is the one nearby."""
        if not isinstance(quest.target, (tuple, list)) or len(quest.target) != 2:
            return False
        if world is None:
            return False
        visibility = getattr(world, "visibility", None)
        if not visibility:
            return False
        from game.world import Visibility

        tx, ty = int(quest.target[0]), int(quest.target[1])
        width = int(getattr(world, "width", 0))
        height = int(getattr(world, "height", 0))
        r = int(QUEST_EXPLORE_REVEAL_RADIUS_TILES)
        for gy in range(max(0, ty - r), min(height, ty + r + 1)):
            row = visibility[gy]
            for gx in range(max(0, tx - r), min(width, tx + r + 1)):
                if row[gx] < Visibility.SEEN:
                    return False
        gx_px, gy_px = quest.get_goal_position()
        return _dist_sq(hero, gx_px, gy_px) <= _EXPLORE_HERO_NEARBY_PX * _EXPLORE_HERO_NEARBY_PX

    def _complete(self, quest: Quest, hero, event_bus) -> None:
        quest.completed = True
        self.total_completed += 1
        # Existing taxed payout path — identical to bounty claims (25% hero tax).
        if hasattr(hero, "add_gold"):
            hero.add_gold(quest.reward)
        else:  # pragma: no cover — prototype-friendly fallback (mirrors Bounty.claim)
            hero.gold += quest.reward
        # WK165 (audit P2-14): track the hero until they really arrive home,
        # then QUEST_HERO_RETURNED fires for its (previously dead) consumer.
        self._pending_returns.append(
            {
                "quest_id": int(quest.quest_id),
                "hero_id": str(getattr(hero, "hero_id", "") or ""),
                "hero_name": str(getattr(hero, "name", "") or ""),
                "completed_ms": int(sim_now_ms()),
            }
        )
        if len(self._pending_returns) > _RETURN_TRACK_CAP:
            del self._pending_returns[: len(self._pending_returns) - _RETURN_TRACK_CAP]
        if event_bus is not None:
            hero_name = str(getattr(hero, "name", "") or "")
            event_bus.emit(
                {
                    "type": GameEventType.QUEST_COMPLETED.value,
                    "quest_id": int(quest.quest_id),
                    "quest_type": str(quest.quest_type),
                    "giver_id": str(quest.giver_id),
                    "reward": int(quest.reward),
                    "hero": hero_name,
                    "hero_id": str(getattr(hero, "hero_id", "") or ""),
                }
            )
            event_bus.emit(
                {
                    "type": GameEventType.HUD_MESSAGE.value,
                    "text": f"{hero_name} completed a quest! (+{int(quest.reward)}g)",
                    "color": (255, 215, 0),
                }
            )

    def _fail(self, quest: Quest, event_bus, *, reason: str, economy=None) -> None:
        """WK165 D8 refund policy (supersedes the WK133 all-forfeit decision):
        no-fault failures (target_gone / giver_destroyed / expired) refund 50%
        of the escrow, exactly once; hero death/capture forfeits. The giver
        becomes re-armable either way. Legacy reason strings ("target_gone",
        "hero_died") are kept — HUD copy and wk126 pins consume them — with the
        WK165 additions ("hero_captured", "expired") joining the taxonomy."""
        quest.failed = True
        self.total_failed += 1
        refund = (quest.reward // 2) if str(reason) in _REFUND_REASONS else 0
        if refund > 0:
            quest.refund_gold = int(refund)
            pay = getattr(economy, "refund_quest_escrow", None)
            if callable(pay):
                pay(refund, kind="quest", reference=f"quest:{int(quest.quest_id)}")
            else:
                self._pending_refunds.append((int(quest.quest_id), int(refund)))
        if event_bus is not None:
            event_bus.emit(
                {
                    "type": GameEventType.QUEST_FAILED.value,
                    "quest_id": int(quest.quest_id),
                    "quest_type": str(quest.quest_type),
                    "giver_id": str(quest.giver_id),
                    "reward": int(quest.reward),
                    "reason": str(reason),
                    # WK165 reason-rich payload: names + refund decision.
                    "hero": str(quest.accepted_by_name or ""),
                    "hero_id": str(quest.accepted_by or ""),
                    "refund": int(refund),
                }
            )
            event_bus.emit(
                {
                    "type": GameEventType.HUD_MESSAGE.value,
                    "text": (
                        "A quest failed — half the reward was returned."
                        if refund > 0
                        else "A quest failed — the reward is forfeit."
                    ),
                    "color": (220, 20, 60),
                }
            )


def _find_hero(heroes: list, hero_id: str):
    target = str(hero_id)
    for hero in heroes:
        if str(getattr(hero, "hero_id", "")) == target:
            return hero
    return None


def _dist_sq(entity, x: float, y: float) -> float:
    dx = float(getattr(entity, "x", 0.0)) - float(x)
    dy = float(getattr(entity, "y", 0.0)) - float(y)
    return dx * dx + dy * dy


# ---------------------------------------------------------------------------
# WK168: footprint-aware reach — the ONE shared helper for every proximity
# completion check (find_poi here; quest_chain scout/collect/deliver/claim/
# rescue phases import it). A building/POI goal sits at its footprint CENTER,
# which is blocked: a 5x5 target's closest legal standing point is ~3.0 tiles
# from center, so a 2-tile center check is structurally unreachable there.
#
# Reach is measured to the footprint's REACH HULL instead: the rect spanned by
# the centers of the footprint's tiles (the footprint bounds inset half a tile
# per side), centred on the target's own center and expanded by the unchanged
# reach radius. A 1x1 footprint collapses to its center point, so 1x1 targets
# keep the legacy center check bit-for-bit. Point/entity targets (enemies carry
# an int ``size`` and no grid) have no hull and keep center distance. Pure
# geometry: no RNG, no time, no mutation (digest-inert).
# ---------------------------------------------------------------------------
def footprint_tiles(target) -> tuple[int, int, int, int] | None:
    """``(grid_x, grid_y, w, h)`` of a building/POI footprint, else None.

    Only objects with a 2-length ``size`` AND grid coordinates qualify — live
    enemies/heroes (int ``size``, no grid) and plain points are never footprints.
    """
    if target is None:
        return None
    size = getattr(target, "size", None)
    if not isinstance(size, (tuple, list)) or len(size) != 2:
        return None
    gx = getattr(target, "grid_x", None)
    gy = getattr(target, "grid_y", None)
    if gx is None or gy is None:
        return None
    try:
        w, h = int(size[0]), int(size[1])
        return int(gx), int(gy), w, h
    except (TypeError, ValueError):
        return None


def footprint_reach_rect(target) -> tuple[float, float, float, float] | None:
    """World-px ``(min_x, min_y, max_x, max_y)`` reach hull of a footprint target.

    Centred on the target's own center (``center_x``/``center_y``, falling back
    to ``x``/``y``) with half-extents ``(size - 1) * TILE_SIZE / 2`` — so a 1x1
    hull is exactly its center point. None for point/entity targets.
    """
    tiles = footprint_tiles(target)
    if tiles is None:
        return None
    _gx, _gy, w, h = tiles
    if w < 1 or h < 1:
        return None
    try:
        cx = float(getattr(target, "center_x", getattr(target, "x", 0.0)))
        cy = float(getattr(target, "center_y", getattr(target, "y", 0.0)))
    except (TypeError, ValueError):
        return None
    half_w = float(w - 1) * float(TILE_SIZE) / 2.0
    half_h = float(h - 1) * float(TILE_SIZE) / 2.0
    return (cx - half_w, cy - half_h, cx + half_w, cy + half_h)


def footprint_reach_point(entity, target_position, reach_rect=None) -> tuple[float, float]:
    """The point a reach check measures ``entity``'s distance to.

    With a reach hull: the hull point nearest the entity (entity clamped into
    the rect). Without one (entity/point targets): ``target_position`` itself.
    A degenerate 1x1 hull clamps to exactly its center floats, so callers'
    unchanged radius comparisons stay bit-identical for 1x1 targets.
    """
    if reach_rect is None:
        return float(target_position[0]), float(target_position[1])
    ex = float(getattr(entity, "x", 0.0))
    ey = float(getattr(entity, "y", 0.0))
    min_x, min_y, max_x, max_y = (float(v) for v in reach_rect)
    return min(max(ex, min_x), max_x), min(max(ey, min_y), max_y)
