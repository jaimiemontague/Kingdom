"""Session-local hero biographies, eyewitness memories and social ties.

Only the simulation supplies events. A biography describes an attitude or a
skill, never a place to go, a person to find or an item promised by the map.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import config
from game.events import GameEventType as Event
from game.sim.determinism import get_rng


_CALLINGS = {
    "warrior": ("protect", "I trained with a shield before I took up the sword."),
    "ranger": ("scout", "I learned to read tracks before I could read a map."),
    "wizard": ("study", "I copied spells by hand before I dared to cast one."),
    "rogue": ("earn", "I learned to bargain with an empty purse."),
    "cleric": ("aid", "My first lesson was how to dress a wound."),
}
_GOALS = {
    "protect": ("Keep new recruits alive", "Stand watch over the town", "Break the next assault"),
    "scout": ("Chart a safe route through the wilds", "Find out where raiders gather", "Explore beyond the roads"),
    "study": ("Investigate unfamiliar places", "Learn where the monsters gather", "Study signs of old magic"),
    "earn": ("Make my fortune on bounties", "Save up for better equipment", "Bring home a prize"),
    "aid": ("Keep a companion safe", "Help a wounded ally get home", "Protect the least experienced"),
}
_OUTLOOK = {
    "brave and aggressive": ("protect", "I take the first watch."),
    "greedy but cowardly": ("earn", "I weigh every risk against the reward."),
    "cautious and strategic": ("scout", "I always plan a way back."),
    "balanced and reliable": ("aid", "I keep my word to my companions."),
}
_COMPANIES = ("Ember", "Thistle", "Briar", "Kestrel", "Oak", "Rowan", "Fox", "Juniper")


@dataclass
class HeroLife:
    origin: str
    goal: str
    drive: str
    mood: str = "hopeful"
    stage: str = "recruit"
    trust: int = 0
    companion: str = ""
    companion_id: str = ""
    rival: str = ""
    rival_id: str = ""
    party: str = ""
    loss: str = ""
    ties: dict[str, int] = field(default_factory=dict)
    news: list[str] = field(default_factory=list)
    memories: list[str] = field(default_factory=list)
    _grief_until: int = 0
    _shaken_until: int = 0
    _hurt: bool = False
    _last_kill: int = -1
    _last_battle: int = -1
    _last_purchase: int | None = None
    _room: tuple | None = None
    _heard: deque = field(default_factory=lambda: deque(maxlen=8))


def _biography(hero) -> HeroLife:
    rng = get_rng(f"life/{hero.hero_id}/{hero.name}")
    calling, origin = _CALLINGS.get(hero.hero_class, ("protect", "I joined the realm as a volunteer."))
    outlook, saying = _OUTLOOK.get(getattr(hero, "personality", ""), ("protect", "I look out for others."))
    drive = rng.choice((calling, calling, outlook))
    return HeroLife(f"{origin} {saying}", rng.choice(_GOALS[drive]), drive)


def life_context(hero) -> dict:
    """Return detached, bounded fields for a chat or decision request."""
    life = getattr(hero, "life", None)
    if life is None:
        return {}
    return {
        "goal": life.goal, "origin": life.origin, "drive": life.drive, "mood": life.mood,
        "stage": life.stage, "trust": life.trust, "companion": life.companion,
        "party": life.party, "rival": life.rival, "loss": life.loss,
        "news": life.news[-4:], "memories": life.memories[-5:],
    }


def trust(hero, delta: int) -> None:
    life = getattr(hero, "life", None)
    if life is not None:
        life.trust = max(-10, min(10, life.trust + int(delta)))


def remember(hero, event_type: str, summary: str, now_ms: int) -> None:
    """A small personal history survives a flood of place discoveries."""
    life = getattr(hero, "life", None)
    if life is None or not summary:
        return
    if life.memories and life.memories[-1] == summary:
        return
    life.memories.append(summary)
    del life.memories[:-10]
    hero.record_profile_memory(
        event_type=event_type, sim_time_ms=now_ms, summary=summary,
        tags=("personal",), importance=5 if event_type in ("loss", "near_death", "party") else 3,
    )


def _share(life: HeroLife, fact: str) -> None:
    if fact and fact not in life.news:
        life.news.append(fact)
        del life.news[:-6]


def _available(hero) -> bool:
    return bool(hero and hero.is_alive and not getattr(hero, "is_captured", False))


def _word(slug) -> str:
    return str(getattr(slug, "value", slug)).replace("_", " ")


class HeroLives:
    """Event-driven memories with a cheap, periodic check for visits and injuries."""

    def __init__(self, sim, publish):
        self.sim = sim
        self.publish = publish
        self._roster = {}
        self._count = -1
        self._now = 0
        self._next = 0
        self._fallen = deque(maxlen=8)
        self._attacks = {}
        self._met = {}
        for event, handler in (
            (Event.MOTIVE_CHANGED, self._social),
            (Event.HERO_HEAL, self._heal),
            (Event.HERO_ATTACK, self._battle),
            (Event.HERO_DIED, self._death),
            (Event.ENEMY_KILLED, self._achievement),
            (Event.LAIR_CLEARED, self._achievement),
            (Event.BOUNTY_CLAIMED, self._achievement),
            (Event.QUEST_COMPLETED, self._achievement),
            (Event.QUEST_CHAIN_COMPLETED, self._achievement),
            (Event.HERO_LEVEL_UP, self._achievement),
        ):
            sim.event_bus.subscribe(event, handler)

    def update(self, now_ms: int) -> None:
        self._now = now_ms
        heroes = self.sim.heroes
        if now_ms < self._next and self._count == len(heroes):
            return
        self._next = now_ms + config.HERO_LIFE_SAMPLE_MS
        self._count = len(heroes)
        self._roster = {str(h.hero_id): h for h in heroes if getattr(h, "hero_id", None)}
        self._met = {k: until for k, until in self._met.items() if until > now_ms}
        self._attacks = {k: v for k, v in self._attacks.items() if now_ms - v[0] < 5_000}
        rooms = {}
        for hero in self._roster.values():
            if not _available(hero):
                continue
            if getattr(hero, "life", None) is None:
                hero.life = _biography(hero)
                self._hear_history(hero)
            self._feel(hero)
            room = hero.inside_building if hero.is_inside_building else None
            if room is None:
                hero.life._room = None
                continue
            # Pair actual occupants in roster order. Even a busy inn takes
            # one pass over the roster, with no global pairwise distance scan.
            key = (room.building_type, getattr(room, "grid_x", None), getattr(room, "grid_y", None))
            if hero.life._room != key:
                hero.life._room = key
                self._hear_history(hero)
            other = rooms.pop(key, None)
            if other is None:
                rooms[key] = hero
            elif room is other.inside_building:
                self._meet(hero, other, room)

    def _feel(self, hero) -> None:
        life = hero.life
        del life.news[:-6]
        life.stage = "veteran" if hero.level >= 5 else "adventurer" if hero.level > 1 else "recruit"
        if hero.health_percent < 0.25 and not life._hurt:
            life._hurt = True
            life._shaken_until = self._now + 30_000
            remember(hero, "near_death", "I came close to death.", self._now)
        elif hero.health_percent > 0.65:
            life._hurt = False
        bought = getattr(hero, "last_purchase_ms", None)
        if bought is not None and bought != life._last_purchase:
            life._last_purchase = bought
            item = {"potion": "a potion", "weapon": "a weapon", "armor": "armor"}.get(hero.last_purchase_type)
            if item:
                remember(hero, "purchase", f"I bought {item}.", self._now)
        if life._grief_until > self._now:
            life.mood = "grieving"
        elif life._hurt or life._shaken_until > self._now:
            life.mood = "shaken"
        elif life.trust < 0:
            life.mood = "wary"
        elif life.party or life.trust > 0:
            life.mood = "confident"
        else:
            life.mood = "hopeful" if life.stage == "recruit" else "steady"

    def _hear_history(self, hero) -> None:
        # News of a guildmate's death reaches a recruit through their guild,
        # or a returning hero at their next stop, never mid-expedition.
        for hid, name, role, line in reversed(self._fallen):
            if hid in hero.life._heard or (role != hero.hero_class and hid not in hero.life.ties):
                continue
            hero.life._heard.append(hid)
            _share(hero.life, line)
            remember(hero, "legacy", f"I heard that {name} fell in service.", self._now)
            if hid in hero.life.ties:
                self._grieve(hero, name)
            break

    def _grieve(self, hero, name) -> None:
        life = hero.life
        life.loss = name
        life._grief_until = self._now + 60_000
        life.mood = "grieving"
        life.goal = f"Bring my companions home for {name}"
        life.drive = "protect"

    def _death(self, event) -> None:
        hid = str(event.get("hero_id", ""))
        name = event.get("name")
        if not hid or not name:
            return
        role = event.get("hero_class", "hero")
        killer = _word(event.get("killer_type") or "")
        cause = f"fighting the {killer}" if killer else "in service"
        line = f"{name}, a level {event.get('level', 1)} {role}, fell {cause}."
        self._fallen.append((hid, name, role, line))
        self.publish(line)
        for hero in self._roster.values():
            if not _available(hero) or str(hero.hero_id) == hid:
                continue
            life = getattr(hero, "life", None)
            if not life:
                continue
            if hid == life.companion_id:
                life.party = life.companion = life.companion_id = ""
            if hid == life.rival_id:
                life.rival = life.rival_id = ""
            if (hero.is_inside_building or event.get("is_inside_building")
                    or hero.layer != event.get("layer", 0) or "x" not in event or "y" not in event):
                continue
            if hero.distance_to(event["x"], event["y"]) > config.TILE_SIZE * config.HERO_LIFE_WITNESS_TILES:
                continue
            life._heard.append(hid)
            _share(life, line)
            what = f" fell fighting the {killer}" if killer else " fell"
            remember(hero, "loss", f"{name}{what} close by.", self._now)
            if hid in life.ties:
                self._grieve(hero, name)

    def _pair(self, first, second, kind, cooldown_ms):
        a, b = self._roster.get(str(first)), self._roster.get(str(second))
        if a is b or not _available(a) or not _available(b) or a.layer != b.layer:
            return None
        if not getattr(a, "life", None) or not getattr(b, "life", None):
            return None
        key = (kind, *sorted((a.hero_id, b.hero_id)))
        if self._met.get(key, 0) > self._now:
            return None
        self._met[key] = self._now + cooldown_ms
        return a, b

    def bond(self, a, b, delta: int) -> None:
        """Update two participants in the same completed interaction."""
        if a is b or not delta or not _available(a) or not _available(b):
            return
        if not getattr(a, "life", None) or not getattr(b, "life", None):
            return
        for hero, other in ((a, b), (b, a)):
            ties = hero.life.ties
            key = str(other.hero_id)
            if len(ties) >= 16 and key not in ties:
                least = min(ties, key=lambda x: (x in (hero.life.companion_id, hero.life.rival_id), abs(ties[x]), x))
                del ties[least]
            ties[key] = max(-10, min(10, ties.get(key, 0) + delta))
            if ties[key] >= 0 and hero.life.rival_id == key:
                hero.life.rival_id = hero.life.rival = ""
        if delta < 0:
            if a.life.rival or b.life.rival:
                return
            for hero, other in ((a, b), (b, a)):
                hero.life.rival_id, hero.life.rival = str(other.hero_id), other.name
                remember(hero, "rivalry", f"I aim to outdo {other.name} in battle.", self._now)
            self.publish(f"{a.name} and {b.name} began a friendly rivalry.")
        elif (not a.life.party and not b.life.party
              and min(a.life.ties[str(b.hero_id)], b.life.ties[str(a.hero_id)]) >= config.HERO_LIFE_PARTY_AFFINITY):
            first, second = sorted((str(a.hero_id), str(b.hero_id)))
            companies = list(_COMPANIES)
            get_rng(f"company/{first}/{second}").shuffle(companies)
            taken = {h.life.party for h in self._roster.values() if getattr(h, "life", None) and h.is_alive}
            names = (f"The {company} Companions" for company in companies)
            party = next((name for name in names if name not in taken), f"{a.name}'s Company")
            for hero, other in ((a, b), (b, a)):
                hero.life.companion_id, hero.life.companion = str(other.hero_id), other.name
                hero.life.party = party
                remember(hero, "party", f"I formed {party} with {other.name}.", self._now)
            self.publish(f"{a.name} and {b.name} formed {party}.")

    def _social(self, event) -> None:
        if event.get("phase") != "dwell" or not event.get("partner_id"):
            return
        a = self._roster.get(str(event.get("hero_id")))
        b = self._roster.get(str(event["partner_id"]))
        if a and b and a.is_inside_building and b.is_inside_building and a.inside_building is b.inside_building:
            self._meet(a, b, a.inside_building)

    def _meet(self, a, b, room) -> None:
        if room is None or not self._pair(a.hero_id, b.hero_id, "chat", 45_000):
            return
        place = _word(room.building_type).title()
        for hero, other in ((a, b), (b, a)):
            exchange = f"I spoke with {other.name} at the {place}."
            for fact in reversed(other.life.news):
                if fact not in hero.life.news:
                    _share(hero.life, fact)
                    exchange += f" I heard that {fact}"
                    break
            remember(hero, "conversation", exchange, self._now)
        self.bond(a, b, 1)

    def _heal(self, event) -> None:
        if event.get("applied_heal", 0) <= 0:
            return
        pair = self._pair(event.get("healer_id"), event.get("target_id"), "heal", 20_000)
        if pair:
            a, b = pair
            remember(a, "healed_ally", f"I tended {b.name}'s wounds.", self._now)
            remember(b, "received_heal", f"{a.name} healed me.", self._now)
            self.bond(a, b, 2)

    def _battle(self, event) -> None:
        target = event.get("target_id")
        attacker = event.get("attacker_id")
        if not target or not attacker:
            return
        previous = self._attacks.get(target)
        self._attacks[target] = (self._now, attacker)
        if not previous or self._now - previous[0] > 5_000:
            return
        pair = self._pair(previous[1], attacker, "battle", 25_000)
        if not pair:
            return
        a, b = pair
        for hero, other in ((a, b), (b, a)):
            if hero.life._last_battle < 0 or self._now - hero.life._last_battle > 15_000:
                remember(hero, "combat", f"I fought alongside {other.name}.", self._now)
                hero.life._last_battle = self._now
        # A first encounter between competitive peers can start a contest.
        # Saving each other later can turn rivals into trusted companions.
        compete = (a.hero_class == b.hero_class and not a.life.rival and not b.life.rival
                   and str(b.hero_id) not in a.life.ties
                   and any(h.personality.startswith(("brave", "greedy")) for h in pair))
        self.bond(a, b, -2 if compete else 1)

    def _achievement(self, event) -> None:
        hero = self._roster.get(str(event.get("hero_id") or event.get("assigned_hero_id") or ""))
        if hero is None and event.get("hero"):
            hero = next((h for h in self._roster.values() if h.name == event["hero"]), None)
        if not hero or not getattr(hero, "life", None):
            return
        kind = event["type"]
        if kind == Event.ENEMY_KILLED:
            if hero.life._last_kill >= 0 and self._now - hero.life._last_kill < 30_000:
                return
            hero.life._last_kill = self._now
            foe = _word(event.get("enemy_name") or event.get("enemy", "enemy"))
            line = f"defeated {foe}" if foe.lower().startswith("the ") else f"defeated the {foe}"
        elif kind == Event.LAIR_CLEARED:
            line = f"cleared the {_word(event.get('lair_type', 'lair'))}"
        elif kind == Event.HERO_LEVEL_UP:
            # Avoid crowding out personal events when the first wave gives
            # several levels in quick succession.
            if hero.life.memories and hero.life.memories[-1].startswith("I reached level "):
                hero.life.memories.pop()
            if hero.life.news and hero.life.news[-1].startswith(f"{hero.name} reached level "):
                hero.life.news.pop()
            line = f"reached level {event.get('new_level', hero.level)}"
        else:
            work = "bounty" if kind == Event.BOUNTY_CLAIMED else "quest"
            reward = int(event.get("paid", event.get("reward", event.get("reward_gold", 0))))
            line = f"completed a {work}" + (f" for {reward} gold" if reward else "")
            if reward > 0:
                trust(hero, 1)
        remember(hero, kind, f"I {line}.", self._now)
        if kind != Event.ENEMY_KILLED:
            _share(hero.life, f"{hero.name} {line}.")
