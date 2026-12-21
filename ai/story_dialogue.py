"""Ground the Sovereign's questions in the speaker's life and the current map.

Only simulation prose can give directions or publish leads. Free conversation
can still express a feeling or opinion without adding a point to the map.
"""
from __future__ import annotations

import re

from game.systems.expeditions import active, bearing, center, label, slug
from game.systems.hero_memory import stable_place_id


_DIRECTIONS = re.compile(
    r"\b(?:north\w*|south\w*|east\w*|west\w*|[ns][ew]|beyond|behind|across|"
    r"head to|travel to|seek out|look for|treasure|cache|hoard|rumou?r|ruins?|lair|caves?|"
    r"camp|shrine|dungeon|fortress|hidden|secret|find the|location|coordinates|trail|"
    r"road|directions?|forest|river|bridge|den|crypt|tomb|settlement|outpost|mountains?|"
    r"monastery|tower|village|temple|grove|oasis|bounty|quest|artifact|vault|palace|the keep|"
    r"found a|there is a|there's a|i saw|i spotted|i discovered|buri\w+|[0-9]+\s*[,/]\s*[0-9]+)\b", re.I)
_ASK_MAP = re.compile(r"\b(?:where|locate|directions?|rumou?rs?|any leads|what have you found|map|"
                      r"what have you discovered|is there|how do i find|how do i get|what's nearby)\b", re.I)
_ORDER = re.compile(r"^(?:(?:can|will|would|could) you )?(?:please )?(?:explore|scout|go|move|head|walk|visit|"
                    r"return|leave|buy|drink|use|heal|rest|attack|fight|guard|defend|check|investigate|find)\b")


def _location(hero, realm, message):
    castle = realm.castle
    if not castle:
        return "I can't give you a reliable bearing."
    sites = []
    for site in realm.sim.buildings:
        if site is castle or not active(site):
            continue
        key = stable_place_id(slug(site), site.grid_x, site.grid_y)
        known = hero.known_places.get(key)
        if site is not hero.home_building and (known is None or getattr(known, "is_destroyed", False)):
            continue
        if getattr(site, "is_poi", False) and not site.is_discovered:
            continue
        if getattr(site, "is_lair", False) and not realm.sim._tile_ever_seen(*center(site)):
            continue
        name = label(site).lower()
        place_words = name.replace("/", " ").split()
        if re.search(r"\b" + re.escape(name) + r"\b", message) or ("lair" in message and getattr(site, "is_lair", False) and
                               not any(w in message for w in ("goblin", "skeleton", "bandit", "wolf", "spider"))) or (
                getattr(site, "is_lair", False) and re.search(r"\b" + re.escape(place_words[0]) + r"s?\b", message)):
            sites.append(site)
    if sites:
        nearest = min(sites, key=lambda b: hero.distance_to(*center(b)))
        return f"I know the {label(nearest)}. It's {bearing(center(castle), center(nearest))} of the castle."
    return "I haven't confirmed that for myself. I won't send you chasing a guess."


def _relate(hero, question):
    life = hero.life
    if any(word in question for word in ("who are you", "backstory", "your past", "your story",
                                          "where are you from", "tell me about yourself", "grew up")):
        return f"{life.origin} I want to {life.goal[0].lower() + life.goal[1:]}."
    if any(word in question for word in ("your plans", "what are you doing", "why are you", "your goal",
                                          "your ambition", "your mission", "what are you planning")):
        plan = getattr(hero, "story_plan", "")
        reason = getattr(hero, "plan_reason", "")
        return (f"I'm awaiting your reply. {hero.petition}" if getattr(hero, "petition", "") else
                f"My plan is to {plan[0].lower() + plan[1:]}. {reason}".strip() if plan
                else f"I want to {life.goal[0].lower() + life.goal[1:]}.")
    if any(word in question for word in ("what happened", "been up to", "what have you done",
                                          "your day", "your memories", "remember", "your adventures")):
        memories = life.memories
        if memories:
            return " ".join(memories[-3:])
        return f"I'm just getting started. I want to {life.goal[0].lower() + life.goal[1:]}."
    if any(word in question for word in ("any news", "heard anything", "latest news", "any rumors", "any rumours")):
        return ("Last I heard, " + life.news[-1]) if life.news else "Nothing I can vouch for yet."
    if any(word in question for word in ("your friends", "your companion", "your rival", "your party")):
        company = f"{life.companion} and I ride together in {life.party}." if life.party else ""
        rival = f"I'd like to outdo {life.rival}." if life.rival else ""
        return " ".join(filter(None, (company, rival))) or "I'm still getting to know the others."
    if life.loss and life.loss.lower() in question:
        memory = next((m for m in reversed(life.memories) if life.loss in m and "fell" in m), "")
        return (memory + f" I want to bring my companions home for {life.loss}.").strip()
    return None


def response(realm, hero, message, spoken=None, *, committed=False):
    """Local petitions and factual answers before chat, guard world claims on delivery."""
    if not realm or not getattr(hero, "life", None):
        return spoken
    question = message.strip().casefold()
    if spoken is None:
        reply = realm.answer(hero, question)
        if reply:
            return reply
        if _ORDER.search(question):
            return None
        if any(phrase in question for phrase in ("history of", "our history", "founding", "the lore",
                                                 "kingdom's story", "kingdom's history", "how was this kingdom")):
            return realm.history
        if hero.is_inside_building and ("who is here" in question or "talking to" in question):
            present = [other.name for other in realm.sim.heroes if other is not hero and other.is_alive
                       and other.is_inside_building and other.inside_building is hero.inside_building]
            return ("Here with me are " + ", ".join(present) + ".") if present else "I'm alone in here."
        personal = _relate(hero, question)
        if personal:
            return personal
        if _ASK_MAP.search(question) or _DIRECTIONS.search(question):
            return _location(hero, realm, question)
        return None
    if _DIRECTIONS.search(spoken) or _ASK_MAP.search(spoken):
        if committed:
            return "I'll see to it, Sovereign."
        return _location(hero, realm, question)
    return spoken
