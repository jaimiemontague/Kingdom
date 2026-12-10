"""
Bounty system for incentivizing hero behavior.
"""
from config import (
    BOUNTY_EXPIRY_REFUND_FRACTION,
    BOUNTY_EXPIRY_SIM_MIN,
    BOUNTY_VISIBLE_TILE_PAYOUT_FRACTION,
    DEFEND_BOUNTY_CLAIM_RADIUS_TILES,
    DEFEND_BOUNTY_SETTLE_GRACE_MS,
    TILE_SIZE,
)
from game.sim.timebase import now_ms as sim_now_ms
from game.systems.building_threat import building_threatened
from game.systems.protocol import GameSystem, SystemContext


class Bounty:
    """A bounty/reward flag placed by the player."""

    # Simple monotonic id generator (kept local to this module; good enough for a prototype).
    _NEXT_ID = 1

    def __init__(
        self,
        x: float,
        y: float,
        reward: int,
        bounty_type: str = "explore",
        target=None,
        *,
        placed_tile_visible: bool | None = None,
        escrowed: bool = True,
        expires_at_ms: int | None = None,
    ):
        self.x = x
        self.y = y
        self.reward = reward
        # Types:
        # - explore: go to location and claim
        # - attack_lair: attack a lair target (requires target)
        # - defend_building: defend/repair a building target (requires target)
        # - hunt_enemy_type: optional; target should be an enemy_type string
        self.bounty_type = bounty_type
        self.claimed = False
        self.claimed_by = None
        self.target = target  # For non-explore bounties: building/enemy_type/etc

        # --- WK159 lifecycle (exactly-once settlement; wk165 discipline) ---
        # ``settled`` latches on the FIRST terminal outcome (claim / expiry /
        # forfeit / refund); every later settlement path checks it first, so a
        # bounty can never pay AND refund, or refund twice, under any
        # destruction/reset/expiry/completion ordering.
        self.settled = False
        self.settle_outcome = None  # "claimed"|"expired"|"forfeited"|"refunded"|None
        # Whether the treasury actually escrowed the reward (economy.add_bounty).
        # Non-escrowed bounties (legacy/test constructions) never refund.
        self.escrowed = bool(escrowed)
        # Explore-payout rule: captured AT PLACEMENT (None = unknown/legacy ->
        # full pay). True means the tile was already VISIBLE when placed, so a
        # claim pays only BOUNTY_VISIBLE_TILE_PAYOUT_FRACTION to the hero and
        # the remainder is owed back to the treasury (``refund_due``).
        self.placed_tile_visible = placed_tile_visible
        self.refund_due = 0
        # Expiry deadline (sim-ms). Defaults to BOUNTY_EXPIRY_SIM_MIN from
        # placement for every player bounty; pass an explicit value to override.
        if expires_at_ms is None:
            expires_at_ms = int(sim_now_ms()) + int(float(BOUNTY_EXPIRY_SIM_MIN) * 60_000.0)
        self.expires_at_ms = int(expires_at_ms)
        # defend_building settlement: sim-ms when the threat was last seen
        # clear (None while threatened / unknown).
        self._threat_clear_since_ms = None

        # Metadata for AI coordination
        self.bounty_id = Bounty._NEXT_ID
        Bounty._NEXT_ID += 1

        self.created_time_ms = sim_now_ms()
        self.claimed_time_ms = None
        self.assigned_to = None
        self.assigned_time_ms = None

        # Contract metrics (computed by BountySystem; safe fallbacks if never set)
        # NOTE: Keep these names stable; QA + UI rely on them.
        self.responders = 0
        # Back-compat alias for QA tooling (some checks look for this specifically)
        self.responder_count = 0
        self.attractiveness_score = 0.0
        self.attractiveness_tier = "low"  # "low" | "med" | "high"

        # UI metrics (legacy/cache-friendly mirrors; keep in sync with contract fields)
        self.ui_responders = 0
        self.ui_attractiveness = "low"  # "low" | "med" | "high"
        self.ui_score = 0.0

        # Cached text surfaces (avoid per-frame allocations for static/slow-changing labels)
        self._ui_cache_reward_value = None
        self._ui_cache_reward_surf = None
        self._ui_cache_reward_rect = None
        self._ui_cache_meta_key = None  # (responders:int, tier:str)
        self._ui_cache_r_surf = None
        self._ui_cache_a_surf = None
        self._ui_cache_r_w = 0
        
    @property
    def grid_x(self) -> int:
        return int(self.x // TILE_SIZE)
    
    @property
    def grid_y(self) -> int:
        return int(self.y // TILE_SIZE)
    
    def claim(self, hero):
        """Claim this bounty (exactly-once: refuses when already settled)."""
        if not self.claimed and not self.settled:
            self.claimed = True
            self.settled = True
            self.settle_outcome = "claimed"
            self.claimed_by = hero.name
            # WK159: explore bounties placed on an already-VISIBLE tile pay
            # only the configured fraction; the rest is owed back to the
            # treasury (credited by the engine right after the claim batch).
            payout = int(self.reward)
            if (
                self.bounty_type in ("explore", "goto")
                and self.placed_tile_visible is True
                and self.escrowed
            ):
                payout = int(self.reward * float(BOUNTY_VISIBLE_TILE_PAYOUT_FRACTION))
                self.refund_due = max(0, int(self.reward) - payout)
            # Income legibility: what the hero actually received (HUD/event).
            self.paid_out = payout
            # Use normal hero gold flow so taxes apply consistently.
            if hasattr(hero, "add_gold"):
                hero.add_gold(payout)
            else:
                hero.gold += payout
            if hasattr(hero, "increment_career_stat"):
                hero.increment_career_stat("bounties_claimed", 1)
            self.claimed_time_ms = sim_now_ms()
            return True
        return False

    def assign(self, hero_name: str):
        """Mark this bounty as assigned to a hero (best-effort coordination to avoid dogpiles)."""
        self.assigned_to = hero_name
        self.assigned_time_ms = sim_now_ms()
        # Ensure responder fields become >0 as soon as a hero explicitly takes the bounty.
        # This avoids missing short-lived targeting windows due to UI metric cadencing.
        try:
            self.responder_count = max(int(getattr(self, "responder_count", 0) or 0), 1)
        except Exception:
            self.responder_count = 1
        try:
            # Contract field `responders` is currently stored as an int count in this prototype.
            self.responders = max(int(getattr(self, "responders", 0) or 0), 1)
        except Exception:
            self.responders = 1

    def unassign(self):
        self.assigned_to = None
        self.assigned_time_ms = None

    def is_assigned_active(self, now_ms: int, ttl_ms: int) -> bool:
        if not self.assigned_to or self.assigned_time_ms is None:
            return False
        return (now_ms - int(self.assigned_time_ms)) < int(ttl_ms)

    def is_available_for(self, hero_name: str, now_ms: int, ttl_ms: int) -> bool:
        """Whether this bounty is free to be taken by the given hero."""
        if self.claimed:
            return False
        if not self.assigned_to:
            return True
        if self.assigned_to == hero_name:
            return True
        # Allow "stealing" if the assignment is stale.
        return not self.is_assigned_active(now_ms, ttl_ms)

    def is_valid(self, buildings: list, enemies=()) -> bool:
        """
        Whether the bounty still makes sense.

        Note: This is intentionally lightweight; other systems can add richer validity checks.
        """
        if self.claimed or getattr(self, "settled", False):
            return False

        if self.bounty_type in ("explore", "goto"):
            return True

        # Targeted bounties must have a target that still exists.
        if self.target is None:
            return False

        if self.bounty_type == "attack_lair":
            # If target object is still in buildings and has HP, it is valid.
            return (self.target in buildings) and getattr(self.target, "hp", 1) > 0

        if self.bounty_type == "defend_building":
            if self.target not in buildings or getattr(self.target, "hp", 1) <= 0:
                return False
            if building_threatened(self.target, enemies, radius_tiles=6):
                return True
            if hasattr(self.target, "is_constructed") and not getattr(self.target, "is_constructed", True):
                return True
            return False

        if self.bounty_type == "hunt_enemy_type":
            # Valid if target is a non-empty string.
            return isinstance(self.target, str) and bool(self.target.strip())

        # Unknown types default to valid (prototype friendliness)
        return True

    def estimate_risk(self, enemies: list, radius_px: float = TILE_SIZE * 10) -> float:
        """
        Simple risk heuristic: weighted count of nearby enemies.
        Returns a float where higher == riskier.
        """
        if not enemies:
            return 0.0
        r2 = float(radius_px) * float(radius_px)
        risk = 0.0
        for e in enemies:
            if not getattr(e, "is_alive", True):
                continue
            dx = float(e.x) - float(self.x)
            dy = float(e.y) - float(self.y)
            if (dx * dx + dy * dy) <= r2:
                hp_pct = 1.0
                try:
                    hp_pct = float(e.hp) / float(e.max_hp) if getattr(e, "max_hp", 0) else 1.0
                except Exception:
                    hp_pct = 1.0
                atk = float(getattr(e, "attack_power", 5))
                # A small heuristic: high-attack and high-hp enemies contribute more.
                risk += 0.25 + 0.02 * atk + 0.5 * max(0.0, min(1.0, hp_pct))
        return risk

    def get_goal_position(self, buildings: list) -> tuple[float, float]:
        """
        Resolve where a hero should walk to for this bounty.
        For targeted bounties, use the target's center if available.
        """
        if self.bounty_type in ("attack_lair", "defend_building") and self.target is not None:
            if hasattr(self.target, "center_x") and hasattr(self.target, "center_y"):
                return float(self.target.center_x), float(self.target.center_y)
        return float(self.x), float(self.y)
    
    def is_near(self, x: float, y: float, distance: float = TILE_SIZE * 2) -> bool:
        """Check if a position is near this bounty."""
        dx = self.x - x
        dy = self.y - y
        return (dx * dx + dy * dy) <= distance * distance

class BountySystem(GameSystem):
    """Manages bounties in the game."""
    
    def __init__(self):
        self.bounties = []
        self.total_claimed = 0
        self.total_spent = 0

        # UI metric cadence (avoid per-frame O(H*B) scans and allocations)
        self._ui_last_update_ms = 0
        self._ui_update_interval_ms = 250

    def update(self, ctx: SystemContext, dt: float) -> None:
        """Protocol hook (bounty claim processing remains orchestrated by engine)."""
        _ = (ctx, dt)
        
    def place_bounty(
        self,
        x: float,
        y: float,
        reward: int,
        bounty_type: str = "explore",
        target=None,
        *,
        placed_tile_visible: bool | None = None,
        escrowed: bool = True,
        expires_at_ms: int | None = None,
    ) -> Bounty:
        """Place a new bounty."""
        bounty = Bounty(
            x,
            y,
            reward,
            bounty_type,
            target=target,
            placed_tile_visible=placed_tile_visible,
            escrowed=escrowed,
            expires_at_ms=expires_at_ms,
        )
        self.bounties.append(bounty)
        self.total_spent += reward
        return bounty

    def check_claims(self, heroes: list):
        """Check if any heroes can claim bounties.

        WK159: the ASSIGNED hero gets claim preference — when several heroes
        stand in claim range on the same tick, the hero the bounty was
        assigned to collects it (deterministic reorder; no RNG).
        """
        claimed = []
        for bounty in self.bounties:
            if bounty.claimed:
                continue

            # Only location bounties are proximity-claimed.
            # Typed bounties (e.g. attack_lair) are completed by their owning system (ex: lair_cleared).
            if getattr(bounty, "bounty_type", "explore") not in ("explore", "goto"):
                continue

            candidates = heroes
            assigned_name = getattr(bounty, "assigned_to", None)
            if assigned_name:
                preferred = [h for h in heroes if getattr(h, "name", None) == assigned_name]
                if preferred:
                    others = [h for h in heroes if getattr(h, "name", None) != assigned_name]
                    candidates = preferred + others

            for hero in candidates:
                if hero.is_alive and bounty.is_near(hero.x, hero.y):
                    if bounty.claim(hero):
                        claimed.append((bounty, hero))
                        self.total_claimed += 1
                        break

        return claimed

    # ------------------------------------------------------------------
    # WK159 lifecycle pass (driven once per sim tick by SimEngine.update)
    # ------------------------------------------------------------------
    def update_lifecycle(self, now_ms: int, heroes: list, buildings: list, enemies: list):
        """Settle expiry and defend_building outcomes. Returns event records.

        Exactly-once discipline: every terminal path checks-and-sets
        ``bounty.settled`` before touching money state. Returns a list of
        primitive dicts; the ENGINE applies treasury refunds + emits events
        (this system never holds the economy). No RNG, no wall clock.
        """
        now_ms = int(now_ms)
        outcomes: list[dict] = []
        for b in self.bounties:
            if b.claimed or getattr(b, "settled", False):
                continue

            btype = getattr(b, "bounty_type", "explore")

            # --- defend_building settlement (success / forfeit) -------------
            if btype == "defend_building":
                # building_lifecycle.cleanup_destroyed_buildings nulls
                # ``bounty.target`` when the defended building is destroyed
                # (dangling-ref hygiene, runs earlier in the same tick) — a
                # None target on a defend bounty therefore MEANS destroyed.
                target_gone = (
                    b.target is None
                    or (b.target not in buildings)
                    or getattr(b.target, "hp", 1) <= 0
                )
                if target_gone:
                    # Defense failed — escrow is forfeited (no refund).
                    b.settled = True
                    b.settle_outcome = "forfeited"
                    outcomes.append({
                        "kind": "forfeited",
                        "bounty": b,
                        "refund": 0,
                        "reason": "target_destroyed",
                    })
                    continue
                threatened = building_threatened(b.target, enemies, radius_tiles=6)
                under_construction = (
                    hasattr(b.target, "is_constructed")
                    and not getattr(b.target, "is_constructed", True)
                )
                if threatened or under_construction:
                    b._threat_clear_since_ms = None
                else:
                    if b._threat_clear_since_ms is None:
                        b._threat_clear_since_ms = now_ms
                    elif (now_ms - int(b._threat_clear_since_ms)) >= int(DEFEND_BOUNTY_SETTLE_GRACE_MS):
                        # Threat cleared and held clear: pay the defender.
                        hero = self._defend_claimant(b, heroes)
                        if hero is not None:
                            if b.claim(hero):
                                self.total_claimed += 1
                                outcomes.append({
                                    "kind": "claimed",
                                    "bounty": b,
                                    "hero": hero,
                                    "refund": 0,
                                })
                            continue
                        # No hero present at the defended building: no-fault
                        # resolution — 50% refund (user escrow policy).
                        b.settled = True
                        b.settle_outcome = "refunded"
                        refund = (
                            int(b.reward * float(BOUNTY_EXPIRY_REFUND_FRACTION))
                            if b.escrowed
                            else 0
                        )
                        outcomes.append({
                            "kind": "refunded",
                            "bounty": b,
                            "refund": refund,
                            "reason": "threat_cleared_no_hero",
                        })
                        continue

            # --- expiry (all unclaimed player bounties) ----------------------
            if now_ms >= int(getattr(b, "expires_at_ms", now_ms + 1)):
                b.settled = True
                b.settle_outcome = "expired"
                refund = (
                    int(b.reward * float(BOUNTY_EXPIRY_REFUND_FRACTION))
                    if b.escrowed
                    else 0
                )
                outcomes.append({
                    "kind": "expired",
                    "bounty": b,
                    "refund": refund,
                    "reason": "expired",
                })
        return outcomes

    @staticmethod
    def _defend_claimant(bounty, heroes: list):
        """Assigned-hero preference, else nearest alive hero within the claim radius."""
        radius = float(TILE_SIZE) * float(DEFEND_BOUNTY_CLAIM_RADIUS_TILES)
        cx = float(getattr(bounty.target, "center_x", bounty.x))
        cy = float(getattr(bounty.target, "center_y", bounty.y))
        assigned_name = getattr(bounty, "assigned_to", None)
        best = None
        best_d = None
        for hero in heroes:
            if not getattr(hero, "is_alive", False):
                continue
            try:
                d = float(hero.distance_to(cx, cy))
            except Exception:
                continue
            if d > radius:
                continue
            if assigned_name and getattr(hero, "name", None) == assigned_name:
                return hero  # explicit assignment wins outright
            if best_d is None or d < best_d:
                best = hero
                best_d = d
        return best
    
    def get_unclaimed_bounties(self) -> list:
        """Get list of unclaimed, unsettled bounties."""
        return [
            b for b in self.bounties if not b.claimed and not getattr(b, "settled", False)
        ]

    def summarize_for_hero(self, hero, game_state: dict, limit: int = 5) -> list[dict]:
        """
        Build a JSON-friendly list of bounty candidates for a hero.
        Includes distance/risk/validity/assignment so AI/LLM can reason about them.
        """
        buildings = game_state.get("buildings", [])
        enemies = game_state.get("enemies", [])
        now_ms = sim_now_ms()

        summaries = []
        for b in self.get_unclaimed_bounties():
            try:
                goal_x, goal_y = b.get_goal_position(buildings)
                dist_px = float(hero.distance_to(goal_x, goal_y)) if hasattr(hero, "distance_to") else 0.0
            except Exception:
                goal_x, goal_y = float(b.x), float(b.y)
                dist_px = 0.0

            summaries.append(
                {
                    "id": getattr(b, "bounty_id", None),
                    "type": getattr(b, "bounty_type", "explore"),
                    "reward": int(getattr(b, "reward", 0)),
                    "goal": {"x": goal_x, "y": goal_y},
                    "distance_tiles": round(dist_px / TILE_SIZE, 1) if TILE_SIZE else 0.0,
                    "risk": round(float(b.estimate_risk(enemies)), 2),
                    "valid": bool(b.is_valid(buildings, enemies)),
                    "assigned_to": getattr(b, "assigned_to", None),
                    "assigned_active": bool(b.is_assigned_active(now_ms, ttl_ms=15000)),
                }
            )

        # Sort: valid first, then closer, then higher reward
        summaries.sort(key=lambda s: (not s["valid"], s["distance_tiles"], -s["reward"]))
        return summaries[: max(0, int(limit))]

    def update_ui_metrics(self, heroes: list, enemies: list, buildings: list):
        """
        Compute lightweight UI-only bounty metrics:
        - responders: count of living heroes currently targeting this bounty
        - attractiveness tier: based on reward vs local risk (deterministic)

        This avoids importing AI modules (keeps boundaries clean).
        """
        now_ms = int(sim_now_ms())
        interval_ms = int(getattr(self, "_ui_update_interval_ms", 250) or 250)
        last_ms = getattr(self, "_ui_last_update_ms", None)
        if last_ms is not None:
            try:
                if (now_ms - int(last_ms)) < interval_ms:
                    return
            except Exception:
                # If stored value is weird, fall through and recompute.
                pass
        self._ui_last_update_ms = now_ms

        alive_heroes = [h for h in heroes if getattr(h, "is_alive", True)]

        for b in self.get_unclaimed_bounties():
            # responders
            responders = 0
            bid = getattr(b, "bounty_id", None)
            for h in alive_heroes:
                t = getattr(h, "target", None)
                if isinstance(t, dict) and t.get("type") == "bounty":
                    if bid is not None and t.get("bounty_id") == bid:
                        responders += 1
                    elif bid is None and t.get("bounty_ref") is b:
                        responders += 1

            # If assigned, ensure at least 1 responder (best-effort coordination signal).
            if getattr(b, "assigned_to", None):
                responders = max(responders, 1)

            # attractiveness (reward vs risk, small deterministic heuristic)
            reward = float(getattr(b, "reward", 0) or 0.0)
            risk = float(b.estimate_risk(enemies)) if hasattr(b, "estimate_risk") else 0.0
            valid = True
            if hasattr(b, "is_valid"):
                try:
                    valid = bool(b.is_valid(buildings, enemies))
                except Exception:
                    valid = True

            # Score: higher reward helps, risk hurts. Clamp to >= 0 for sanity.
            score = max(0.0, (reward / 50.0) - (1.25 * risk))
            tier = "low"
            if valid and score >= 2.0:
                tier = "high"
            elif valid and score >= 1.0:
                tier = "med"

            # Contract fields (stable)
            prev = int(getattr(b, "responder_count", 0) or 0)
            responders_int = int(responders)
            # Never drop to 0 due to cadencing; keep the max seen until claim/cleanup.
            responders_int = max(prev, responders_int)
            b.responders = int(responders_int)
            b.responder_count = int(responders_int)
            b.attractiveness_score = float(score)
            b.attractiveness_tier = str(tier)

            # UI mirrors (legacy)
            b.ui_responders = int(responders_int)
            b.ui_score = float(score)
            b.ui_attractiveness = str(tier)
    
    def cleanup(self):
        """Remove claimed and settled (expired/forfeited/refunded) bounties."""
        self.bounties = [
            b for b in self.bounties if not b.claimed and not getattr(b, "settled", False)
        ]
