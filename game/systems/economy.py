"""
Economy system for gold, taxes, and transactions.
"""
from collections import deque

from config import STARTING_GOLD, TAX_RATE, BUILDING_COSTS, HERO_HIRE_COST

# ---------------------------------------------------------------------------
# WK159 item 5: tax stance (Low / Normal / High).
#
# The hero-tax reservation site (game/entities/hero_economy.py) reads the
# module-level accessor ``effective_tax_rate()`` lazily so heroes never hold a
# live EconomySystem reference. "normal" returns ``TAX_RATE`` EXACTLY (same
# object, same int math) so default behavior is digest-identical to the
# pre-WK159 constant read. The module global mirrors the authoritative
# per-engine ``EconomySystem.tax_stance`` and is reset to "normal" by
# ``SimEngine._reset_global_sim_state`` (WK68 R0 family) so a stance chosen in
# one in-process engine can never leak into the next build.
# ---------------------------------------------------------------------------
TAX_STANCE_RATES: dict[str, float] = {
    "low": 0.15,
    "normal": TAX_RATE,  # exactly today's 0.25 — digest-identical default
    "high": 0.35,
}

_ACTIVE_TAX_STANCE = "normal"


def effective_tax_rate() -> float:
    """The hero-tax rate under the current stance (TAX_RATE when normal)."""
    return TAX_STANCE_RATES.get(_ACTIVE_TAX_STANCE, TAX_RATE)


def _set_module_tax_stance(stance: str) -> None:
    global _ACTIVE_TAX_STANCE
    _ACTIVE_TAX_STANCE = stance if stance in TAX_STANCE_RATES else "normal"


def reset_tax_stance() -> None:
    """Per-engine-build reset (called by SimEngine._reset_global_sim_state)."""
    _set_module_tax_stance("normal")


# Rolling income window for the HUD income/min readout (WK159 item 6).
INCOME_WINDOW_MS = 60_000


class EconomySystem:
    """Manages the kingdom's economy."""

    def __init__(self):
        self.player_gold = STARTING_GOLD
        self.total_tax_collected = 0
        self.total_spent_by_heroes = 0
        self.transaction_log = []
        # WK159 item 6: realized treasury income events (sim-ms, source, amount).
        # Appended by SimEngine's delta-detection instrumentation; NEVER read by
        # AI/sim decisions (UI read-model only), so it cannot move the digest.
        self._income_events: deque = deque()
        # WK159 item 5: authoritative stance for the UI ("low"|"normal"|"high").
        self.tax_stance = "normal"
        
    def can_afford_building(self, building_type: str) -> bool:
        """Check if player can afford a building."""
        cost = BUILDING_COSTS.get(building_type, 999999)
        return self.player_gold >= cost
    
    def buy_building(self, building_type: str) -> bool:
        """Attempt to purchase a building. Returns True if successful."""
        cost = BUILDING_COSTS.get(building_type, 0)
        if self.player_gold >= cost:
            self.player_gold -= cost
            self.transaction_log.append({
                "type": "building_purchase",
                "building": building_type,
                "cost": cost,
            })
            return True
        return False
    
    def can_afford_hero(self) -> bool:
        """Check if player can afford to hire a hero."""
        return self.player_gold >= HERO_HIRE_COST
    
    def hire_hero(self) -> bool:
        """Attempt to hire a hero. Returns True if successful."""
        if self.player_gold >= HERO_HIRE_COST:
            self.player_gold -= HERO_HIRE_COST
            self.transaction_log.append({
                "type": "hero_hire",
                "cost": HERO_HIRE_COST,
            })
            return True
        return False
    
    def buy_beer(self, inn, brew: str) -> bool:
        """Pay from the treasury, keeping the inn's takings separate from hero spending."""
        from config import INN_BEER_PRICE

        if (inn.building_type != "inn" or not inn.is_constructed or inn.hp <= 0
                or INN_BEER_PRICE <= 0 or self.player_gold < INN_BEER_PRICE):
            return False
        self.player_gold -= INN_BEER_PRICE
        inn.record_drink_purchase(INN_BEER_PRICE)
        self.transaction_log.append({"type": "beer", "item": brew, "cost": INN_BEER_PRICE})
        return True

    def hero_purchase(self, hero_name: str, item_name: str, price: int):
        """Log a hero shop purchase. Tax gold is stashed on the shop via Hero.buy_item."""
        self.total_spent_by_heroes += price
        tax = int(price * TAX_RATE)

        self.transaction_log.append({
            "type": "hero_purchase",
            "hero": hero_name,
            "item": item_name,
            "price": price,
            "tax": tax,
        })

        return tax
    
    def add_bounty(self, amount: int) -> bool:
        """Place a bounty (costs gold)."""
        if self.player_gold >= amount:
            self.player_gold -= amount
            self.transaction_log.append({
                "type": "bounty_placed",
                "amount": amount,
            })
            return True
        return False
    
    def fund_quest(self, amount: int) -> bool:
        """WK126: escrow a quest reward at creation (mirrors add_bounty).

        Debits the treasury up-front; payout on completion reuses
        ``hero.add_gold(reward)`` (25% tax applies, identical to bounty claims).
        On failure the escrow stays consumed (PM decision of record).
        """
        amount = int(amount)
        if amount > 0 and self.player_gold >= amount:
            self.player_gold -= amount
            self.transaction_log.append({
                "type": "quest_funded",
                "amount": amount,
            })
            return True
        return False

    def fund_quest_chain(self, amount: int) -> bool:
        """WK165 (audit P2-13): escrow a quest-chain launch (mirrors fund_quest).

        Debited when a chain is OFFERED through a player-facing launch path.
        Settlement is exactly-once in QuestChainSystem: completion consumes the
        escrow; no-fault failure refunds 50% via ``refund_quest_escrow``.
        """
        amount = int(amount)
        if amount > 0 and self.player_gold >= amount:
            self.player_gold -= amount
            self.transaction_log.append({
                "type": "quest_chain_funded",
                "amount": amount,
            })
            return True
        return False

    def refund_quest_escrow(self, amount: int, *, kind: str = "quest", reference: str = "") -> int:
        """WK165 D8 refund seam: credit a partial escrow refund back to the treasury.

        Called exactly once per quest/chain by the owning system (guarded by
        per-instance settlement flags there). Returns the amount credited.
        """
        amount = int(amount)
        if amount <= 0:
            return 0
        self.player_gold += amount
        self.transaction_log.append({
            "type": "quest_refund",
            "kind": str(kind),
            "reference": str(reference),
            "amount": amount,
        })
        return amount

    def claim_bounty(self, hero_name: str, amount: int):
        """Hero claims a bounty reward."""
        self.transaction_log.append({
            "type": "bounty_claimed",
            "hero": hero_name,
            "amount": amount,
        })

    def get_recent_transactions(self, count: int = 5) -> list:
        """Get the most recent transactions."""
        return self.transaction_log[-count:]

    # ------------------------------------------------------------------
    # WK159 item 2/3: bounty escrow refund (wk165 exactly-once discipline)
    # ------------------------------------------------------------------
    def refund_bounty_escrow(self, amount: int, *, kind: str = "bounty_expired", reference: str = "") -> int:
        """Credit a partial bounty-escrow refund back to the treasury.

        Called exactly once per bounty by the owning settlement site
        (guarded by the per-bounty ``settled`` flag in BountySystem /
        SimEngine). Returns the amount credited. Mirrors
        ``refund_quest_escrow`` (WK165 D8).
        """
        amount = int(amount)
        if amount <= 0:
            return 0
        self.player_gold += amount
        self.transaction_log.append({
            "type": "bounty_refund",
            "kind": str(kind),
            "reference": str(reference),
            "amount": amount,
        })
        return amount

    # ------------------------------------------------------------------
    # WK159 item 5: tax stance command (authoritative state for the UI)
    # ------------------------------------------------------------------
    def set_tax_stance(self, stance: str) -> bool:
        """Set the kingdom tax stance. Returns False on an unknown stance.

        Affects NEW hero income only (heroes' already-stashed taxed_gold is
        untouched). "normal" restores exactly the pre-WK159 TAX_RATE flow.
        """
        stance = str(stance or "").strip().lower()
        if stance not in TAX_STANCE_RATES:
            return False
        if stance == self.tax_stance:
            return True  # repeat-input safe: no duplicate transaction entries
        self.tax_stance = stance
        _set_module_tax_stance(stance)
        self.transaction_log.append({
            "type": "tax_stance_changed",
            "stance": stance,
            "rate": float(TAX_STANCE_RATES[stance]),
        })
        return True

    # ------------------------------------------------------------------
    # WK159 item 4/5: atomic debits for castle upgrade / royal decree
    # ------------------------------------------------------------------
    def pay_for_wall(self, cost: int, ring: int) -> bool:
        if cost <= 0 or self.player_gold < cost:
            return False
        self.player_gold -= cost
        self.transaction_log.append({"type": "town_wall", "cost": cost, "ring": ring})
        return True

    def pay_castle_upgrade(self, cost: int, *, to_level: int) -> bool:
        """Debit the castle-upgrade cost atomically. False (no charge) if unaffordable."""
        cost = int(cost)
        if cost <= 0 or self.player_gold < cost:
            return False
        self.player_gold -= cost
        self.transaction_log.append({
            "type": "castle_upgrade",
            "cost": cost,
            "to_level": int(to_level),
        })
        return True

    def pay_decree(self, decree_id: str, cost: int) -> bool:
        """Debit a royal-decree activation atomically. False (no charge) if unaffordable."""
        cost = int(cost)
        if cost < 0 or self.player_gold < cost:
            return False
        self.player_gold -= cost
        self.transaction_log.append({
            "type": "decree_activated",
            "decree_id": str(decree_id),
            "cost": cost,
        })
        return True

    # ------------------------------------------------------------------
    # WK159 item 6: realized-income ledger (UI read-model only)
    # ------------------------------------------------------------------
    def note_income(self, now_ms: int, source: str, amount: int) -> None:
        """Record a realized treasury credit for the income/min readout.

        Pure UI telemetry: never read back by sim/AI decisions. The window is
        pruned on write and on read so the deque stays bounded.
        """
        amount = int(amount)
        if amount <= 0:
            return
        now_ms = int(now_ms)
        self._income_events.append((now_ms, str(source), amount))
        self._prune_income(now_ms)

    def _prune_income(self, now_ms: int) -> None:
        cutoff = int(now_ms) - INCOME_WINDOW_MS
        events = self._income_events
        while events and events[0][0] < cutoff:
            events.popleft()

    def income_per_min(self, now_ms: int) -> int:
        """Realized treasury income over the trailing 60 sim-seconds."""
        self._prune_income(now_ms)
        return sum(amount for (_ms, _src, amount) in self._income_events)

    def income_breakdown_per_min(self, now_ms: int) -> dict:
        """Per-source realized income over the trailing 60 sim-seconds."""
        self._prune_income(now_ms)
        out: dict[str, int] = {}
        for (_ms, source, amount) in self._income_events:
            out[source] = out.get(source, 0) + amount
        return out

