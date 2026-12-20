"""WK161 (W9 "Heroes You Believe") — ambient AI believability contracts.

Covers the 06-side items: ambient throttle + trace-on-switch, arrival dwell /
payoffs (rest AT the actual target), commit_until expiry, the legacy-dice
fold (pre-gate byte-neutral), social linger, real-switch-only motive_changed
events, the read-only motive semantics the hero panel reads, and the
quest/bounty recall-resist rule (findings-ledger item 1).

Unit-level stubs only (same pattern as tests/test_wk145_* / test_wk167_*);
engine-level behavior evidence lives in .cursor/plans/evidence/wk161/.
"""

from __future__ import annotations

from math import hypot
from types import SimpleNamespace

import pytest

from ai.behaviors import daily_life
from config import TILE_SIZE
from game.entities.hero import HeroState


class _Hero:
    def __init__(self, hero_id, name, hero_class="warrior", personality="balanced and reliable",
                 x=0.0, y=0.0, *, hp=100, max_hp=100, gold=0):
        self.hero_id = hero_id
        self.name = name
        self.hero_class = hero_class
        self.personality = personality
        self.x = float(x)
        self.y = float(y)
        self.hp = int(hp)
        self.max_hp = int(max_hp)
        self.gold = int(gold)
        self.state = HeroState.IDLE
        self.target = None
        self.target_position = None
        self.intent = "idle"
        self.last_decision = None
        self.damage_since_left_home = 0
        self.home_building = None
        self.is_alive = True
        self.is_inside_building = False
        self.inside_building = None
        self.inside_timer = 0.0
        self.rested_at = []
        self.taxes_moved = 0
        self.layer = 0

    @property
    def health_percent(self):
        return float(self.hp) / float(self.max_hp) if self.max_hp else 1.0

    def distance_to(self, x, y):
        return hypot(self.x - float(x), self.y - float(y))

    def set_target_position(self, x, y):
        self.target_position = (float(x), float(y))
        self.state = HeroState.MOVING

    def record_decision(self, *, action, reason, now_ms, context):
        self.last_decision = {"action": action, "reason": reason, "now_ms": int(now_ms), "context": dict(context)}

    def start_resting_at_building(self, building, *, duration_sec=None):
        self.rested_at.append(building)
        self.is_inside_building = True
        self.inside_building = building
        self.state = HeroState.RESTING
        return True

    def transfer_taxes_to_home(self):
        self.taxes_moved += 1

    def enter_building_briefly(self, building, duration_sec):
        self.is_inside_building = True
        self.inside_building = building
        self.inside_timer = duration_sec


class _Building:
    def __init__(self, building_type, x, y, **attrs):
        self.building_type = building_type
        self.center_x = float(x)
        self.center_y = float(y)
        self.entity_id = attrs.pop("entity_id", building_type)
        self.hp = attrs.pop("hp", 100)
        self.max_hp = attrs.pop("max_hp", 100)
        self.size = attrs.pop("size", (2, 2))
        for key, value in attrs.items():
            setattr(self, key, value)


class _PoiDef:
    def __init__(self, display_name, interaction_type="shrine", difficulty_tier=1, size=(1, 1)):
        self.display_name = display_name
        self.interaction_type = interaction_type
        self.difficulty_tier = difficulty_tier
        self.size = size


class _Poi:
    def __init__(self, grid_x, grid_y, poi_def):
        self.grid_x = int(grid_x)
        self.grid_y = int(grid_y)
        self.poi_def = poi_def
        self.is_discovered = True
        self.is_seen = True
        self.is_depleted = False


class _FixedAI:
    def __init__(self):
        self._debug_log = lambda *args, **kwargs: None

    def set_intent(self, hero, intent):
        hero.intent = str(intent or "idle")

    def record_decision(self, hero, *, action, reason, intent="idle", inputs_summary=None, source="", now_ms=None):
        hero.record_decision(action=action, reason=reason, now_ms=int(now_ms or 0),
                             context={"intent": intent, "source": source, "inputs_summary": dict(inputs_summary or {})})


class _Bus:
    def __init__(self):
        self.events = []

    def emit(self, event):
        self.events.append(dict(event))


def _view(buildings, heroes, *, pois=(), bus=None, castle=None, chains=()):
    commands = SimpleNamespace(_sim=SimpleNamespace(event_bus=bus)) if bus is not None else None
    return SimpleNamespace(world=None, buildings=list(buildings), heroes=list(heroes), pois=list(pois),
                           enemies=[], bounties=[], castle=castle, commands=commands,
                           quest_chains=tuple(chains))


@pytest.fixture(autouse=True)
def _clean_memory():
    daily_life.reset_ambient_memory()
    yield
    daily_life.reset_ambient_memory()


@pytest.fixture
def clock(monkeypatch):
    box = {"now": 20_000}
    monkeypatch.setattr(daily_life, "sim_now_ms", lambda: box["now"])
    return box


def _candidate(motive, target_key, xy, primitive, ref=None, detail=""):
    return daily_life.AmbientCandidate(motive=motive, target_key=target_key, target_xy=xy, primitive=primitive,
                                       target_ref=ref, base_score=0.0, commit_ms=20_000, cooldown_ms=45_000,
                                       cluster_key="", detail=detail)


# ---------------------------------------------------------------------------
# Item 5 — ambient throttle + trace only on switch
# ---------------------------------------------------------------------------

def test_throttle_holds_between_evaluations_and_never_traces_holds(clock, monkeypatch):
    ai = _FixedAI()
    inn = _Building("inn", 20 * TILE_SIZE, 10 * TILE_SIZE)
    hero = _Hero("t1", "Tam", x=10 * TILE_SIZE, y=10 * TILE_SIZE, gold=40)
    view = _view([inn], [hero])
    calls = {"n": 0}
    cand = _candidate("social_linger", "social:inn", (inn.center_x, inn.center_y), "patrol", inn, "inn")

    def build(*_a, **_k):
        calls["n"] += 1
        return [cand]

    monkeypatch.setattr(daily_life, "build_daily_life_candidates", build)
    assert daily_life.try_daily_life(ai, hero, view) is True  # initial selection (full eval)
    assert calls["n"] == 1
    # Interrupted mid-route: hero IDLE again, far from the target.
    for step in range(1, 6):  # 5 x 100 ms inside the 1 s window
        hero.state, hero.target_position = HeroState.IDLE, None
        clock["now"] = 20_000 + 100 * step
        assert daily_life.try_daily_life(ai, hero, view) is True
        assert hero.state == HeroState.MOVING
    assert calls["n"] == 1, "alternatives must not be re-scored inside the 1 s throttle window"
    snap = daily_life.get_ambient_snapshot(hero)
    assert snap["hold_count"] == 5 and snap["last_hold"]["reason"] == "throttled_hold"
    assert [e["reason"] for e in snap["behavior_trace"]] == ["initial_selection"]
    hero.state, hero.target_position = HeroState.IDLE, None
    clock["now"] = 21_100
    assert daily_life.try_daily_life(ai, hero, view) is True
    assert calls["n"] == 2  # next full evaluation after >= 1 s


def test_critical_health_is_never_throttled(clock, monkeypatch):
    ai = _FixedAI()
    castle = _Building("castle", 20 * TILE_SIZE, 10 * TILE_SIZE)
    hero = _Hero("t2", "Ula", x=10 * TILE_SIZE, y=10 * TILE_SIZE, hp=20)
    view = _view([castle], [hero], castle=castle)
    calls = {"n": 0}
    cand = _candidate("safe_rest", "rest:castle", (castle.center_x, castle.center_y), "rest_at_target", castle)

    def build(*_a, **_k):
        calls["n"] += 1
        return [cand]

    monkeypatch.setattr(daily_life, "build_daily_life_candidates", build)
    for step in range(4):
        hero.state, hero.target_position = HeroState.IDLE, None
        clock["now"] = 20_000 + 100 * step
        assert daily_life.try_daily_life(ai, hero, view) is True
    assert calls["n"] == 4


# ---------------------------------------------------------------------------
# Item 3 — arrival dwell / payoffs / expiry
# ---------------------------------------------------------------------------

def test_arrival_dwell_is_deterministic_6_to_12_seconds(clock):
    ai = _FixedAI()
    durations = []
    for _ in range(2):
        daily_life.reset_ambient_memory()
        hero = _Hero("d1", "Dara", x=10 * TILE_SIZE, y=10 * TILE_SIZE)
        mem = daily_life.get_ambient_memory(hero)
        mem.update({"active_motive": "kingdom_roam", "active_target_key": "building:market",
                    "active_target_xy": (10 * TILE_SIZE, 10 * TILE_SIZE), "active_primitive": "patrol",
                    "trip_issued": True, "issued_target_position": (10 * TILE_SIZE, 10 * TILE_SIZE)})
        assert daily_life.try_daily_life(ai, hero, _view([], [hero])) is True
        snap = daily_life.get_ambient_snapshot(hero)
        assert snap["dwell_kind"] == "linger"
        durations.append(snap["linger_until_ms"] - clock["now"])
    assert durations[0] == durations[1]
    assert 6_000 <= durations[0] <= 9_000  # kingdom_roam band


def test_wounded_safe_rest_rests_at_the_actual_temple_not_home(clock):
    ai = _FixedAI()
    home = _Building("warrior_guild", 40 * TILE_SIZE, 40 * TILE_SIZE, entity_id="guild")
    temple = _Building("temple_agrela", 12 * TILE_SIZE, 10 * TILE_SIZE, entity_id="temple", size=(3, 3))
    hero = _Hero("r1", "Rhea", "cleric", "cautious and strategic", 10 * TILE_SIZE, 10 * TILE_SIZE, hp=40)
    hero.home_building = home
    view = _view([home, temple], [hero])
    cands = daily_life.build_daily_life_candidates(ai, hero, view, now_ms=clock["now"])
    rest = [c for c in cands if c.motive == "safe_rest"]
    assert rest and rest[0].target_ref is temple and rest[0].primitive == "rest_at_target"
    daily_life._apply_ambient_candidate(ai, hero, view, rest[0], now_ms=clock["now"], significance=30.0,
                                        previous_motive="", previous_target_key="", reason="initial_selection",
                                        significance_delta=0.0)
    assert hero.target == {"type": "patrol"}, "must not publish going_home (that resolved to the home guild)"
    # Movement arrives beside the temple and clears to IDLE.
    hero.x, hero.y = hero.target_position
    hero.target_position, hero.state = None, HeroState.IDLE
    clock["now"] += 100
    assert daily_life.try_daily_life(ai, hero, view) is True
    assert hero.rested_at == [temple]
    assert hero.state == HeroState.RESTING
    assert daily_life.get_ambient_snapshot(hero)["dwell_kind"] == "rest"


def test_castle_rest_banks_taxes_like_the_direct_prompt_rest(clock):
    ai = _FixedAI()
    home = _Building("warrior_guild", 40 * TILE_SIZE, 40 * TILE_SIZE, entity_id="guild")
    castle = _Building("castle", 12 * TILE_SIZE, 10 * TILE_SIZE, entity_id="castle", size=(4, 4))
    hero = _Hero("r2", "Bors", x=12 * TILE_SIZE, y=12 * TILE_SIZE, hp=50)
    hero.home_building = home
    mem = daily_life.get_ambient_memory(hero)
    mem.update({"active_motive": "safe_rest", "active_target_key": "rest:castle",
                "active_target_xy": (castle.center_x, castle.center_y), "active_target_ref": castle,
                "active_primitive": "rest_at_target", "trip_issued": True,
                "issued_target_position": (hero.x, hero.y)})
    assert daily_life.try_daily_life(ai, hero, _view([home, castle], [hero], castle=castle)) is True
    assert hero.rested_at == [castle] and hero.taxes_moved == 1


def test_overdue_trip_expires_after_commit_window_plus_grace(clock, monkeypatch):
    ai = _FixedAI()
    market = _Building("marketplace", 30 * TILE_SIZE, 10 * TILE_SIZE, entity_id="market")
    inn = _Building("inn", 10 * TILE_SIZE, 30 * TILE_SIZE, entity_id="inn")
    hero = _Hero("e1", "Edda", x=10 * TILE_SIZE, y=10 * TILE_SIZE)
    view = _view([market, inn], [hero])
    stuck = _candidate("opportunity_check", "opp:market", (market.center_x, market.center_y), "patrol", market)
    other = _candidate("kingdom_roam", "building:inn", (inn.center_x, inn.center_y), "patrol", inn)
    monkeypatch.setattr(daily_life, "build_daily_life_candidates", lambda *_a, **_k: [stuck, other])
    monkeypatch.setattr(daily_life, "score_daily_life_candidate",
                        lambda _ai, _h, c, _v, *, now_ms=None, ignore_memory_penalties=False:
                        (30.0 if c is stuck else 20.0) - (0.0 if ignore_memory_penalties or now_ms is None
                        or now_ms >= daily_life.get_ambient_memory(hero)["target_cooldowns"].get(c.target_key, 0)
                        else 100.0))
    daily_life._write_ambient_memory(hero, stuck, now_ms=clock["now"])
    mem = daily_life.get_ambient_memory(hero)
    mem["target_cooldowns"] = {}
    mem["trip_issued"] = True
    mem["issued_target_position"] = (market.center_x, market.center_y)
    commit_until = mem["commit_until_ms"]
    clock["now"] = commit_until + daily_life._AMBIENT_TRIP_EXPIRY_GRACE_MS - 1
    assert daily_life.try_daily_life(ai, hero, view) is True
    assert daily_life.get_ambient_snapshot(hero)["active_target_key"] == "opp:market"  # still held
    hero.state, hero.target_position = HeroState.IDLE, None
    clock["now"] = commit_until + daily_life._AMBIENT_TRIP_EXPIRY_GRACE_MS + 1_500
    assert daily_life.try_daily_life(ai, hero, view) is True
    snap = daily_life.get_ambient_snapshot(hero)
    assert "commit_expired" in [e["reason"] for e in snap["behavior_trace"]]
    assert snap["active_target_key"] == "building:inn"


def test_inside_timed_visit_is_never_rerouted(clock):
    ai = _FixedAI()
    inn = _Building("inn", 10 * TILE_SIZE, 10 * TILE_SIZE)
    hero = _Hero("i1", "Ivo", x=inn.center_x, y=inn.center_y, gold=80)
    hero.is_inside_building, hero.inside_building, hero.inside_timer = True, inn, 6.0
    assert daily_life.try_daily_life(ai, hero, _view([inn], [hero])) is True
    assert hero.state == HeroState.IDLE and hero.target_position is None


# ---------------------------------------------------------------------------
# Item 3 — legacy dice fold (pre-gate neutral)
# ---------------------------------------------------------------------------

def test_legacy_dice_gate_is_neutral_before_6s(monkeypatch):
    monkeypatch.setattr(daily_life, "sim_now_ms", lambda: 5_999)
    hero = _Hero("g1", "Gil")
    hero.is_inside_building = True  # would block post-gate
    assert daily_life.legacy_dice_roll_allowed(hero, "drink") is True
    daily_life.note_legacy_dice_trip(_FixedAI(), hero, _view([], [hero]), "drink", _Building("inn", 0, 0))
    assert daily_life._AMBIENT_MEMORY == {}, "pre-gate fold must not touch ambient memory"


def test_legacy_drink_roll_cooldown_inside_and_dwell_gates(clock):
    ai = _FixedAI()
    bus = _Bus()
    inn = _Building("inn", 14 * TILE_SIZE, 10 * TILE_SIZE, entity_id="inn")
    hero = _Hero("g2", "Gwen", x=10 * TILE_SIZE, y=10 * TILE_SIZE, gold=200)
    view = _view([inn], [hero], bus=bus)
    assert daily_life.legacy_dice_roll_allowed(hero, "drink") is True
    hero.set_target_position(13 * TILE_SIZE, 10 * TILE_SIZE)
    hero.target = {"type": "get_drink", "inn": inn}
    daily_life.note_legacy_dice_trip(ai, hero, view, "drink", inn)
    snap = daily_life.get_ambient_snapshot(hero)
    assert snap["active_motive"] == "social_linger" and snap["active_primitive"] == "get_drink"
    assert snap["drink_roll_until_ms"] == clock["now"] + 60_000
    assert daily_life.legacy_dice_roll_allowed(hero, "drink") is False  # 60 s cooldown
    assert daily_life.legacy_dice_roll_allowed(hero, "poi") is True     # independent kind
    assert bus.events[-1]["type"] == "motive_changed" and bus.events[-1]["bark"] == "Time for a drink!"
    clock["now"] += 61_000
    assert daily_life.legacy_dice_roll_allowed(hero, "drink") is True
    hero.is_inside_building = True
    assert daily_life.legacy_dice_roll_allowed(hero, "drink") is False  # never from inside
    hero.is_inside_building = False
    mem = daily_life.get_ambient_memory(hero)
    mem["active_motive"] = ""
    mem["linger_until_ms"] = clock["now"] + 5_000
    assert daily_life.legacy_dice_roll_allowed(hero, "drink") is False  # dwelling


# ---------------------------------------------------------------------------
# Items 2/4 — motive_changed on real switches only; social linger
# ---------------------------------------------------------------------------

def test_motive_changed_emits_on_switch_never_on_hold(clock, monkeypatch):
    ai = _FixedAI()
    bus = _Bus()
    inn = _Building("inn", 20 * TILE_SIZE, 10 * TILE_SIZE)
    hero = _Hero("m1", "Mira", x=10 * TILE_SIZE, y=10 * TILE_SIZE, gold=40)
    view = _view([inn], [hero], bus=bus)
    cand = _candidate("social_linger", "social:inn", (inn.center_x, inn.center_y), "get_drink", inn, "inn")
    monkeypatch.setattr(daily_life, "build_daily_life_candidates", lambda *_a, **_k: [cand])
    assert daily_life.try_daily_life(ai, hero, view) is True
    assert [e["type"] for e in bus.events] == ["motive_changed"]
    ev = bus.events[0]
    assert ev["motive"] == "social_linger" and ev["phrase"] == "Off to the Inn" and ev["bark"] == "Off to the Inn!"
    for step in range(1, 30):  # holds (throttled and full) never re-emit
        hero.state, hero.target_position = HeroState.IDLE, None
        clock["now"] = 20_000 + 250 * step
        daily_life.try_daily_life(ai, hero, view)
    assert len(bus.events) == 1


def test_social_company_is_not_crowding_and_pairs_a_bark(clock):
    ai = _FixedAI()
    bus = _Bus()
    market = _Building("marketplace", 20 * TILE_SIZE, 10 * TILE_SIZE, entity_id="market")
    friend = _Hero("s0", "Aldric", x=20 * TILE_SIZE, y=12 * TILE_SIZE)
    friend.enter_building_briefly(market, 8)
    hero = _Hero("s1", "Brina", x=19 * TILE_SIZE, y=11 * TILE_SIZE)
    view = _view([market], [friend, hero], bus=bus)
    fmem = daily_life.get_ambient_memory(friend)
    fmem.update({"dwell_motive": "social_linger", "dwell_target_key": "social:market",
                 "linger_until_ms": clock["now"] + 8_000, "last_cluster_key": daily_life._cluster_key(market.center_x, market.center_y),
                 "active_target_xy": None})
    cand = daily_life.AmbientCandidate(
        motive="social_linger", target_key="social:market", target_xy=(market.center_x, market.center_y),
        primitive="patrol", target_ref=market, cluster_key=daily_life._cluster_key(market.center_x, market.center_y),
        detail="marketplace")
    assert daily_life._crowding_penalty(cand, hero, view, company_exempt=True, now_ms=clock["now"]) == 0.0
    assert daily_life._crowding_penalty(cand, hero, view) > 0.0
    assert daily_life._co_linger_bonus(cand, hero, view, now_ms=clock["now"]) == pytest.approx(1.5)
    # Arrival at the market while Aldric dwells there -> paired dwell bark.
    mem = daily_life.get_ambient_memory(hero)
    mem.update({"active_motive": "social_linger", "active_target_key": "social:market",
                "active_target_xy": (market.center_x, market.center_y), "active_target_ref": market,
                "active_primitive": "patrol", "active_detail": "marketplace", "trip_issued": True,
                "issued_target_position": (hero.x, hero.y)})
    assert daily_life.try_daily_life(ai, hero, view) is True
    assert bus.events[-1]["partner"] == "Aldric"
    assert bus.events[-1]["bark"] == "Chats with Aldric"
    info = daily_life.describe_hero_motive(hero, now_ms=clock["now"])
    assert info["phrase"] == "Chatting with Aldric at the Marketplace" and info["phase"] == "dwell"


# ---------------------------------------------------------------------------
# Item 1 — read-only motive semantics for the hero panel
# ---------------------------------------------------------------------------

def test_describe_motive_names_real_targets_only(clock):
    hero = _Hero("p1", "Pell", x=0, y=0)
    poi = _Poi(5, 5, _PoiDef("Old Shrine"))
    mem = daily_life.get_ambient_memory(hero)
    mem.update({"active_motive": "poi_scout", "active_target_ref": poi, "active_primitive": "visit_poi",
                "active_detail": "Old Shrine", "last_switch_ms": clock["now"] - 3_000,
                "issued_target_position": (5.5 * TILE_SIZE, 5.5 * TILE_SIZE)})
    hero.set_target_position(5.5 * TILE_SIZE, 5.5 * TILE_SIZE)
    info = daily_life.describe_hero_motive(hero, now_ms=clock["now"])
    assert info["phrase"] == "Scouting the Old Shrine" and info["intent_label"] == "Scouting"
    # Stale memory (hero walking somewhere else) is never reported as intent.
    hero.set_target_position(40 * TILE_SIZE, 40 * TILE_SIZE)
    hero.target = {"type": "explore_frontier"}
    assert daily_life.describe_hero_motive(hero, now_ms=clock["now"])["phrase"] == "Exploring the frontier"
    hero.target = None
    hero.set_target_position(5.5 * TILE_SIZE, 5.5 * TILE_SIZE)
    home = _Building("warrior_guild", 0, 0)
    hero.home_building = home
    mem.update({"active_motive": "home_or_guild_time", "active_target_ref": home, "active_primitive": "going_home"})
    assert daily_life.describe_hero_motive(hero, now_ms=clock["now"])["phrase"] == "Heading home to rest"
    mem.update({"active_motive": "social_linger", "active_target_ref": _Building("inn", 0, 0),
                "active_primitive": "get_drink"})
    assert daily_life.describe_hero_motive(hero, now_ms=clock["now"])["phrase"] == "Off to the Inn"
    # Commitments outrank stale ambient memory; bounties keep their own label.
    hero.target = {"type": "visit_poi", "quest_chain_id": "1", "quest_chain_phase_title": "Scout the Fortress",
                   "target_name": "Blackbanner Fortress"}
    assert daily_life.describe_hero_motive(hero)["phrase"] == "Questing: Scout the Fortress (Blackbanner Fortress)"
    hero.target = {"type": "bounty", "bounty_id": 3}
    assert daily_life.describe_hero_motive(hero) is None
    # No memory at all -> the description never creates one.
    stranger = _Hero("p2", "Nobody")
    daily_life.describe_hero_motive(stranger)
    assert "p2" not in daily_life._AMBIENT_MEMORY


# ---------------------------------------------------------------------------
# Item 6 — commitment vs castle recall (findings ledger item 1)
# ---------------------------------------------------------------------------

def _router_ai(calls):
    from ai.behaviors import bounty_pursuit, defense

    return SimpleNamespace(
        record_decision=lambda hero, **kw: calls.append(("decision", kw.get("action"))),
        set_intent=lambda hero, intent: setattr(hero, "intent", intent),
        defense_behavior=SimpleNamespace(building_threatened=lambda view, b, r: getattr(b, "threatened", False)),
        bounty_behavior=bounty_pursuit,
        _defense=defense,
    )


def _chain(hero_id, *, tx=90 * TILE_SIZE, ty=10 * TILE_SIZE):
    return {"chain_id": 7, "chain_type": "blackbanners_toll", "name": "The Blackbanner's Toll",
            "status": "active", "assigned_hero_id": hero_id, "current_phase_id": "scout_fortress",
            "current_phase_title": "Scout the Fortress", "target_name": "Blackbanner Fortress",
            "target_position": (tx, ty), "phases": ()}


def test_committed_far_hero_resists_generic_recall_unless_castle_critical(monkeypatch):
    from ai import task_router

    # WK169 adaptation: this test originally ran at t=30 s, which is now inside
    # the opening all-hands window (task_router._RECALL_RESIST_OPENING_GRACE_MS
    # = 150 s, where commitment-resist is deliberately inactive — pinned in
    # tests/test_wk169_normal_triage.py). The wk161 rule itself is unchanged, so
    # the same assertions now run at t=200 s, past the window.
    now = 200_000
    assert now >= task_router._RECALL_RESIST_OPENING_GRACE_MS
    monkeypatch.setattr(task_router, "sim_now_ms", lambda: now)
    calls = []
    ai = _router_ai(calls)
    castle = _Building("castle", 10 * TILE_SIZE, 10 * TILE_SIZE, hp=1000, max_hp=1000)
    hero = _Hero("q1", "Quinn", x=40 * TILE_SIZE, y=10 * TILE_SIZE)
    view = _view([castle], [hero], castle=castle, chains=(_chain("q1"),))
    assert task_router._recall_gate(ai, hero, view, castle, now, recall_kind="castle") is True
    assert ("decision", "resist_recall") in calls
    assert getattr(hero, "_recall_resume", None) is None
    # Local hero (within 10 tiles) answers the rally and keeps a resume note.
    near = _Hero("q2", "Nell", x=14 * TILE_SIZE, y=10 * TILE_SIZE)
    view2 = _view([castle], [near], castle=castle, chains=(_chain("q2"),))
    assert task_router._recall_gate(ai, near, view2, castle, now, recall_kind="castle") is False
    assert near._recall_resume["kind"] == "chain"
    # Castle below 50% HP: even the far hero comes home.
    castle.hp = 400
    far = _Hero("q3", "Fara", x=40 * TILE_SIZE, y=10 * TILE_SIZE)
    view3 = _view([castle], [far], castle=castle, chains=(_chain("q3"),))
    assert task_router._recall_gate(ai, far, view3, castle, now, recall_kind="castle") is False
    # Uncommitted heroes are recalled exactly as before.
    free = _Hero("q4", "Free", x=40 * TILE_SIZE, y=10 * TILE_SIZE)
    castle.hp = 1000
    assert task_router._recall_gate(ai, free, _view([castle], [free], castle=castle), castle, now,
                                    recall_kind="castle") is False
    assert getattr(free, "_recall_resume", None) is None


def test_recalled_chain_hero_resumes_its_leg_once_the_threat_clears(monkeypatch):
    from ai import task_router

    monkeypatch.setattr(task_router, "sim_now_ms", lambda: 40_000)
    calls = []
    ai = _router_ai(calls)
    castle = _Building("castle", 10 * TILE_SIZE, 10 * TILE_SIZE, hp=1000, max_hp=1000, threatened=True)
    hero = _Hero("q5", "Rook", x=13 * TILE_SIZE, y=10 * TILE_SIZE)
    view = _view([castle], [hero], castle=castle, chains=(_chain("q5"),))
    assert task_router._recall_gate(ai, hero, view, castle, 40_000, recall_kind="castle") is False
    hero.target = {"type": "defend_castle"}
    hero.state = HeroState.MOVING
    assert task_router._maybe_resume_after_recall(ai, hero, view, 40_100) is False  # still threatened
    castle.threatened = False
    assert task_router._maybe_resume_after_recall(ai, hero, view, 40_200) is True
    assert hero.target["type"] == "visit_poi" and hero.target["quest_chain_id"] == "7"
    assert hero.target_position == (90 * TILE_SIZE, 10 * TILE_SIZE)
    assert ("decision", "resume_chain") in calls
    assert hero._recall_resume is None


def test_recall_gate_is_inert_without_commitments_digest_shape(monkeypatch):
    """No chains, no bounties (the WK67 digest world): the gate never resists,
    never writes a resume note, and never records a decision."""
    from ai import task_router

    calls = []
    ai = _router_ai(calls)
    castle = _Building("castle", 10 * TILE_SIZE, 10 * TILE_SIZE)
    hero = _Hero("q6", "Plain", x=60 * TILE_SIZE, y=10 * TILE_SIZE)
    assert task_router._recall_gate(ai, hero, _view([castle], [hero], castle=castle), castle, 1_000,
                                    recall_kind="castle") is False
    assert calls == [] and getattr(hero, "_recall_resume", None) is None
    assert task_router._maybe_resume_after_recall(ai, hero, _view([castle], [hero], castle=castle), 1_000) is False


# ---------------------------------------------------------------------------
# Item 6 (same Director rule, need-recalls + on-the-trail continuity)
# ---------------------------------------------------------------------------

def test_chain_assignee_gets_no_daily_life_errands(clock):
    ai = _FixedAI()
    inn = _Building("inn", 20 * TILE_SIZE, 10 * TILE_SIZE)
    hero = _Hero("c1", "Cass", x=10 * TILE_SIZE, y=10 * TILE_SIZE, gold=300)
    view = _view([inn], [hero], chains=(_chain("c1"),))
    assert daily_life.try_daily_life(ai, hero, view) is False
    assert "c1" not in daily_life._AMBIENT_MEMORY
    # Not the assignee -> ordinary daily life.
    other = _Hero("c2", "Odo", x=10 * TILE_SIZE, y=10 * TILE_SIZE, gold=300)
    assert daily_life.try_daily_life(ai, other, _view([inn], [other], chains=(_chain("c1"),))) is True


def test_far_assignee_defers_new_meals_only(monkeypatch):
    from ai import task_router

    stand = _Building("food_stand", 10 * TILE_SIZE, 10 * TILE_SIZE)
    ai = SimpleNamespace(hunger_behavior=SimpleNamespace(find_nearest_food_stand=lambda hero, buildings: stand))
    hero = _Hero("f1", "Fara", x=60 * TILE_SIZE, y=10 * TILE_SIZE)
    hero.hunger_urgent = True
    view = _view([stand], [hero], chains=(_chain("f1"),))
    assert task_router._defer_new_meal_for_chain(ai, hero, view) is True
    hero.target = {"type": "buy_meal", "food_stand": stand}
    assert task_router._defer_new_meal_for_chain(ai, hero, view) is False  # in-progress meal runs
    hero.target = None
    hero.x = 14 * TILE_SIZE
    assert task_router._defer_new_meal_for_chain(ai, hero, view) is False  # local: eat
    hero.x, hero.hp = 60 * TILE_SIZE, 40
    assert task_router._defer_new_meal_for_chain(ai, hero, view) is False  # hurt: normal cycle
    hero.hp = 100
    assert task_router._defer_new_meal_for_chain(ai, hero, _view([stand], [hero])) is False  # no chain


def test_idle_assignee_goes_straight_back_on_the_trail(monkeypatch):
    from ai import task_router

    calls = []
    ai = _router_ai(calls)
    hero = _Hero("t1", "Tor", x=30 * TILE_SIZE, y=10 * TILE_SIZE)
    hero.potions = 1
    view = _view([], [hero], chains=(_chain("t1"),))
    assert task_router._maybe_continue_chain_leg(ai, hero, view, 50_000) is True
    assert hero.target["quest_chain_id"] == "7" and hero.state == HeroState.MOVING
    assert ("decision", "continue_phase") in calls
    # Throttled for 1 s; a generic patrol fallback is pre-empted after that.
    hero.target, hero.state = {"type": "patrol"}, HeroState.MOVING
    assert task_router._maybe_continue_chain_leg(ai, hero, view, 50_500) is False
    assert task_router._maybe_continue_chain_leg(ai, hero, view, 51_100) is True
    # Resupply (no potions) and survival (< 50% HP) stay with the chain moment.
    hero.state, hero.potions = HeroState.IDLE, 0
    assert task_router._maybe_continue_chain_leg(ai, hero, view, 60_000) is False
    hero.potions, hero.hp = 1, 40
    assert task_router._maybe_continue_chain_leg(ai, hero, view, 70_000) is False


def test_chain_goal_inside_a_footprint_is_staged_on_a_face_axis():
    from ai import task_router

    lair = _Building("bandit_camp", 21.5 * TILE_SIZE, 11.5 * TILE_SIZE, size=(3, 3), grid_x=20, grid_y=10)
    goal = (lair.center_x, lair.center_y)
    hero = _Hero("s1", "Sly", x=goal[0] - 6 * TILE_SIZE, y=goal[1] + 7 * TILE_SIZE)  # SW diagonal
    hero.target = {"type": "visit_poi", "quest_chain_id": "7"}
    hero.set_target_position(*goal)
    view = SimpleNamespace(buildings=[lair], world=None)
    task_router._stage_chain_leg_approach(hero, view, 10_000)
    assert hero.target["approach_target"] == goal
    sx, sy = hero.target_position
    assert sx == goal[0] and sy == pytest.approx(goal[1] + (1.5 + 3.5) * TILE_SIZE)  # south face axis
    # Already in a face band: the leg is left alone.
    on_axis = _Hero("s2", "Ash", x=goal[0] - 7 * TILE_SIZE, y=goal[1] + 0.5 * TILE_SIZE)
    on_axis.target = {"type": "visit_poi", "quest_chain_id": "7"}
    on_axis.set_target_position(*goal)
    task_router._stage_chain_leg_approach(on_axis, view, 10_000)
    assert on_axis.target_position == goal and "approach_target" not in on_axis.target
    # Reachable goals (not inside any footprint) are never touched.
    free = _Hero("s3", "Fay", x=0.0, y=0.0)
    free.target = {"type": "visit_poi", "quest_chain_id": "7"}
    free.set_target_position(5 * TILE_SIZE, 5 * TILE_SIZE)
    task_router._stage_chain_leg_approach(free, view, 10_000)
    assert free.target_position == (5 * TILE_SIZE, 5 * TILE_SIZE)
