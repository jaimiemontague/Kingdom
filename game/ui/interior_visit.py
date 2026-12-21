"""Choices available in a paused room. Use the same transactions as the building card."""
from __future__ import annotations

from dataclasses import dataclass

import config
from game.content.buildings import BUILDING_DEFS
from game.ui import sovereign_seams
from game.ui.building_renderers import normalize_building_type_key
from game.ui.interior_hosts import BEERS, RoomGame, host_for


@dataclass(frozen=True)
class Choice:
    key: str
    label: str
    note: str = ""
    enabled: bool = True


class VisitBook:
    """Small keepsakes for this playthrough, independent of heroes and inventories."""

    def __init__(self):
        self.seals = set()
        self.tasted = set()
        self.rounds = 0


class RoomVisit:
    def __init__(self, building, engine, book):
        self.building = building
        self.kind = normalize_building_type_key(building.building_type)
        self.host = host_for(self.kind)
        self.engine = engine
        self.book = book
        self.economy = getattr(engine, "economy", None)
        self.state = {"engine": engine, "sim": getattr(engine, "sim", None), "economy": self.economy}
        self.page = ""
        self.message = ""
        self.game = None
        self.news_index = 0
        definition = BUILDING_DEFS.get(self.kind)
        self.recruit = definition.hero_class if definition else None

    @property
    def gold(self):
        return int(getattr(self.economy, "player_gold", 0))

    def home(self):
        h = self.host
        choices = [Choice("talk", "Talk to " + h.name), Choice("play", h.pastime)]
        if self.kind == "inn":
            choices.append(Choice("bar", "Order a beer"))
        elif self.recruit:
            choices.append(Choice("roster", "Recruit " + self.recruit))
        elif self.kind == "herald_post":
            choices.append(Choice("quest", "Create quest"))
        elif self.kind == "castle":
            choices.append(Choice("build", "Build buildings"))
        else:
            choices.append(Choice("book", "Seal book"))
        choices.append(Choice("manage", "Manage"))
        return choices

    def report(self, people):
        b = self.building
        if self.kind == "inn":
            guests = [p.name for p in people if hasattr(p, "hero_id")]
            if not guests:
                return "Just us at the moment. The first one through that door gets the stool by the fire."
            others = f" and {len(guests) - 3} more" if len(guests) > 3 else ""
            return "At the tables now, " + ", ".join(guests[:3]) + others + ". Click a guest to talk."
        if self.recruit:
            return f"We have {b.heroes_hired} of {b.max_heroes} places filled. Each new {self.recruit} costs {config.HERO_HIRE_COST} gold."
        if self.kind == "guardhouse":
            return f"We have mustered {b.guards_spawned} guards. The archers can reach {b.attack_range / config.TILE_SIZE:g} tiles."
        if self.kind == "trading_post":
            return f"The caravans have earned {b.total_income_generated} gold. Each arrival adds {b.income_amount} more."
        if self.kind in ("castle", "palace"):
            return f"The treasury holds {self.gold:,} gold. The masonry stands at {b.hp} of {b.max_hp} HP."
        if self.kind in ("marketplace", "blacksmith"):
            stock = b.get_available_items()
            if not stock:
                return "The shelves are bare just now."
            item = min(stock, key=lambda x: x["price"])
            return f"Best price today? {item['name']} at {item['price']} gold. We have {len(stock)} items on display."
        if self.kind == "food_stand":
            return f"A hot meal for a hungry hero costs {config.FOOD_MEAL_COST_GOLD} gold. I throw in the spoon."
        if self.kind == "herald_post":
            news = getattr(getattr(self.state["sim"], "stories", None), "news", ())
            return news[0] if news else "No reports in yet. I can put up a notice for the heroes if you like."
        if getattr(b, "is_lair", False):
            return f"Threat level {b.threat_level}. The stash holds {b.stash_gold} gold. Heroes have to clear it first."
        if getattr(b, "poi_def", None):
            return b.poi_def.description.partition(". ")[0].rstrip(".") + "."
        return f"There's {getattr(b, 'stored_tax_gold', 0)} gold set aside for the collector."

    def _paid(self, key, label, cost):
        return Choice(key, label, f"{cost} gold", self.gold >= cost)

    def orders(self):
        b = self.building
        if self.recruit:
            if b.can_hire():
                yield self._paid("hire", "Recruit " + self.recruit, config.HERO_HIRE_COST)
            else:
                yield Choice("hire", "All places filled", enabled=False)
        if self.kind == "inn":
            yield Choice("bar", "Order a beer", f"{config.INN_BEER_PRICE} gold each")
        if self.kind in ("palace", "marketplace"):
            if b.can_upgrade():
                label = "Upgrade market" if self.kind == "marketplace" else f"Upgrade palace to level {b.level + 1}"
                yield self._paid("upgrade", label, b.get_upgrade_cost())
            else:
                yield Choice("upgrade", "Fully upgraded", enabled=False)
        if self.kind == "marketplace" and not b.potions_researched and not getattr(b, "research_in_progress", None):
            yield self._paid("potions", "Research potions", config.POTION_RESEARCH_COST)
        if self.kind == "blacksmith":
            for option in b.available_research:
                name = option["name"]
                if not b.can_research(name):
                    yield Choice(name, name, "Complete", False)
                elif not getattr(b, "research_in_progress", None):
                    yield self._paid(name, name, option["cost"])
        if self.kind == "herald_post":
            yield Choice("quest", "Create quest")
            yield Choice("journal", "Quest journal")
        if self.kind == "castle":
            up = sovereign_seams.read_castle_upgrade(self.state, b)
            yield Choice("build", "Build buildings")
            cost = up["next_cost"]
            yield Choice("tier", "Upgrade castle", f"{cost} gold" if cost else up["reason"],
                         bool(up["can_upgrade"] and up["action"] and self.gold >= (cost or 0)))
            tax = sovereign_seams.read_tax_stance(self.state)
            yield Choice("tax", "Set taxes", (tax["current"] or "").title(), tax["available"])
            if callable(getattr(self.state["sim"], "town_defenses", None)):
                yield Choice("walls", "Walls and gates")
        elif not getattr(b, "is_lair", False):
            yield Choice("demolish", "Demolish...", "Confirm first")
        yield Choice("book", "Seal book", f"{len(self.book.seals)} collected")

    def _walls(self):
        from game.ui.wall_planner import WallControls
        panel = self.engine.building_panel
        town = self.state["sim"].town_defenses()
        if panel.walls is None or panel.walls.town is not town:
            panel.walls = WallControls(town)
        panel.walls.refresh()
        return panel.walls

    def menu(self):
        """Build only when the cached room changes. The longest list has five rows."""
        b, h = self.building, self.host
        if self.page == "talk":
            topic = "Who's here?" if self.kind == "inn" else "How are things here?"
            return h.name + "  /  " + h.trade, self.message or h.greeting, [
                Choice("follow" if self.message == h.reply else "story",
                       h.follow_up if self.message == h.reply else h.question),
                Choice("report", topic), Choice("news", "Any news from town?"), *self.home()[1:3]]
        if self.page == "bar":
            tasted = self.book.tasted
            intro = f"Choose a tankard. You've tried {len(tasted)} of {len(BEERS)} brews."
            return "On tap", intro, [
                Choice(f"pour:{i}", name, ("Tried    " if i in tasted else "") + f"{config.INN_BEER_PRICE} gold",
                       self.gold >= config.INN_BEER_PRICE)
                for i, (name, _, _) in enumerate(BEERS)]
        if self.page == "drink":
            return self.drink, self.message, [Choice("toast", "Raise a toast"), Choice("bar", "See the casks"),
                                              Choice("talk", "Talk to Bram"), Choice("play", h.pastime)]
        if self.page == "play":
            g = self.game
            if g.finished:
                note = "  You earned the " + h.trade.lower() + "'s seal." if g.won else ""
                return h.pastime, g.prompt + note, [Choice("play", "Play again"), Choice("book", "Seal book")]
            return h.pastime, g.prompt + " " + g.hint, [Choice(f"answer:{i}", a) for i, a in enumerate(g.answers)]
        if self.page == "roster":
            members = [hero.name for hero in getattr(self.engine, "heroes", ())
                       if hero.is_alive and hero.home_building is b]
            roster = ", ".join(members) or "No members yet."
            status = f"{b.heroes_hired} / {b.max_heroes} places filled. {roster}"
            return self.recruit.title() + " recruitment", self.message or status, [next(self.orders()), Choice("manage", "Building orders")]
        if self.page == "tax":
            tax = sovereign_seams.read_tax_stance(self.state)
            from game.systems.economy import TAX_STANCE_RATES
            return "Hero taxes", f"Current rate: {tax['current']}. Choose a new levy.", [
                Choice("rate:" + k, k.title(), f"{v:.0%}", k != tax["current"]) for k, v in TAX_STANCE_RATES.items()]
        if self.page == "walls":
            controls = self._walls()
            town = controls.town
            options = []
            if controls.plan:
                options.append(self._paid("wall:order", "Fortify town" if not town.rings else "Second ring", controls.plan.cost))
            if controls.plan or controls.error:
                options.append(Choice("wall:edit", "Edit wall outline"))
            if town.rings:
                options.append(Choice("wall:inspect", "Inspect walls and gates"))
            status = f"{len(town.rings)} rings ordered. {town.remaining} sections left to build."
            return "Walls and gates", self.message or controls.error or status, options
        if self.page == "book":
            return "Seal book", self.message or "Win a host's game to earn their seal. Pick a portrait to see where to play.", []
        status = f"{int(b.hp)} / {int(b.max_hp)} HP"
        if self.recruit:
            status += f"  ·  {b.heroes_hired} / {b.max_heroes} heroes"
        if self.kind == "castle":
            status += f"  ·  Castle tier {sovereign_seams.read_castle_upgrade(self.state, b)['tier']}"
        if self.kind == "inn":
            status += f"  ·  {b.drink_income_gold} gold earned"
        if hasattr(b, "stored_tax_gold"):
            status += f"  ·  {b.stored_tax_gold} gold awaiting collection"
        if getattr(b, "research_in_progress", None):
            status += f"  ·  Researching {b.research_in_progress}"
        return "Building orders", self.message or status, list(self.orders())

    def choose(self, key, people):
        h, b, engine = self.host, self.building, self.engine
        self.message = ""
        action, _, value = key.partition(":")
        if key in ("", "talk", "bar", "book", "manage", "roster", "tax", "walls", "play"):
            self.page = key
            if key == "play":
                self.book.rounds += 1
                self.game = RoomGame(h, self.book.rounds)
        elif action == "answer":
            self.game.choose(int(value))
            if self.game.won:
                self.book.seals.add(h.portrait)
        elif action == "seal":
            owner = host_for(value)
            place = value.replace("_", " ").title()
            status = "Seal earned." if owner.portrait in self.book.seals else "Seal unclaimed."
            self.message = f"{owner.name}  ·  {place}  ·  {owner.pastime}. {status}"
        elif key == "story":
            self.message = h.reply
        elif key == "follow":
            self.message = h.ending
        elif key == "report":
            self.message = self.report(people)
        elif key == "news":
            news = getattr(getattr(self.state["sim"], "stories", None), "news", ())
            self.message = news[self.news_index % len(news)] if news else "No word from town just yet. Ask me again later."
            self.news_index += 1
        elif key == "toast":
            guest = next((p for p in people if hasattr(p, "hero_id")), None)
            self.message = (f"To {guest.name}! The room answers with a clatter of mugs." if guest else
                            "To the kingdom! Bram taps his mug against yours.")
        elif engine and b in engine.buildings and b.is_constructed and b.hp > 0:
            self._order(action, value)
        else:
            self.message = "This building is no longer available."

    def _order(self, action, value):
        b, engine, economy = self.building, self.engine, self.economy
        if action == "pour":
            index = int(value)
            name, _, note = BEERS[index]
            if economy.buy_beer(b, name):
                self.page = "drink"
                self.book.tasted.add(index)
                self.drink = name
                self.message = f"Bram pours you a tankard for {config.INN_BEER_PRICE} gold. {note}"
            return
        if action == "hire":
            # try_hire_hero otherwise falls back to a different open guild.
            if not b.can_hire() or not economy.can_afford_hero():
                return
            engine.selected_building = b
            before = len(engine.heroes)
            engine.try_hire_hero()
            self.message = (f"{engine.heroes[-1].name} joins us!   {b.heroes_hired} / {b.max_heroes} places filled."
                            if len(engine.heroes) > before else "No safe space beside this hall.")
        elif action == "tier":
            up = sovereign_seams.read_castle_upgrade(self.state, b)
            if up["can_upgrade"] and up["action"]:
                up["action"]()
        elif action == "rate":
            sovereign_seams.read_tax_stance(self.state)["setter"](value)
            self.page = "manage"
        elif action == "upgrade":
            if b.upgrade(economy):
                self.message = "Market upgraded. Gold arrives faster." if self.kind == "marketplace" else f"Palace upgraded to level {b.level}."
        elif action == "potions":
            b.start_research_potions(economy)
        elif action == "build":
            engine.build_catalog_panel.open()
        elif action == "wall":
            controls = self._walls()
            if value == "order" and controls.plan and controls.plan.cost > self.gold:
                return
            controls.activate(engine, value)
            if value == "order":
                self.message = "Masons dispatched." if controls.town.remaining else "The wall order could not be placed."
        elif action == "quest":
            engine.building_panel.quest_create_panel.open(b, self.state)
        elif action == "journal":
            engine.hud.quest_journal.open()
        elif action == "demolish":
            engine.hud.demolish_confirm_overlay.show(b)
        elif self.kind == "blacksmith":
            b.research(action, economy)
