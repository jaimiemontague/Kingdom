"""Session-local kingdom history and opportunities, grounded in the running world.

The director casts an opportunity, a hero chooses it and a companion can decline.
Only the simulation can attach a site, grant knowledge or pronounce an outcome.
"""
from __future__ import annotations

from collections import Counter
import math

import config
from ai import storyteller
from ai.hero_plans import available
from game.sim.determinism import get_rng
from game.systems.expeditions import Expedition, Lead, active, bearing, center, label, rally_at, slug
from game.systems.hero_lives import HeroLives, life_context, remember, trust


_TRADITIONS = {
    "watch": "The first oath was simple. No one would stand the night watch alone.",
    "survey": "The founders left the margins of their first map blank for each new generation to fill.",
    "trail": "The founders taught their children to read a trail both ways, especially the way home.",
}
_REASONS = {
    "duty": "Someone has to keep watch.",
    "curiosity": "I'd rather see it for myself.",
    "friendship": "We look after our own.",
    "fortune": "There's a living to be made out there.",
    "resolve": "I'm ready to try again.",
}
_NAMES = ("Alder", "Briar", "Ash", "Ember", "Rowan", "Thorn", "Oak", "Willow", "Hearth", "Wren")
_SUFFIXES = ("haven", "stead", "wick", "ford", "fall", "mere", "hold", "vale")
_TOWN = {"ranger_guild", "warrior_guild", "wizard_guild", "rogue_guild", "temple", "inn",
         "guardhouse", "marketplace", "food_stand", "farm", "herald_post", "blacksmith"}


def _id(hero):
    return str(hero.hero_id)


def _share(hero, line):
    if line not in hero.life.news:
        hero.life.news.append(line)
        del hero.life.news[:-6]


def _free(hero, view, now):
    return (not getattr(hero, "_personal_plan", None) and now >= getattr(hero, "_story_rest_until", 0)
            and available(hero, view, now))


def _card(hero):
    return {"id": _id(hero), "name": hero.name, "class": hero.hero_class,
            "personality": hero.personality, "level": hero.level,
            "hp_percent": round(100 * hero.health_percent), "potions": hero.potions,
            "gold": hero.gold, "life": life_context(hero)}


class RealmStories:
    def __init__(self, sim):
        self.sim = sim
        self.castle = sim._castle_building()
        self.rng = get_rng("realm_stories")
        self.name = self.rng.choice(_NAMES) + self.rng.choice(_SUFFIXES)
        self.tradition = self.rng.choice(tuple(_TRADITIONS))
        town = [b for b in sim.buildings if slug(b).endswith("_guild") and active(b)]
        if town and self.castle:
            first = self.rng.choice(town)
            side = bearing(center(self.castle), center(first))
            self.founding = (f"The first recruits of {self.name} swore their oaths at the "
                             f"{label(first)}, {side} of the castle.")
        else:
            self.founding = f"A new banner rose over {self.name}."
        self.theme = self.tradition
        self.cast = ""
        self.news = ()
        self.now = self.next_check = self.next_director = 0
        self.next_plan = 8_000
        self.next_petition = 0
        self.warning = None
        self.alarm = None
        self.trails = {}
        self.cooldowns = {}
        self.expeditions = []
        self.director = self.turn = None
        self.stats = Counter()
        self.lives = HeroLives(sim, self.publish)
        sim.event_bus.subscribe("wave_incoming", self._wave)
        sim.event_bus.subscribe("wave_cleared", self._all_clear)
        sim.event_bus.subscribe("lair_hunt", self._hunt)
        sim.event_bus.subscribe("lair_cleared", self._cleared)

    @property
    def history(self):
        return self.founding + " " + _TRADITIONS[self.tradition]

    def publish(self, line):
        t = self.now // 1000
        self.news = (f"{t // 60}:{t % 60:02d}   {line}",) + self.news[:39]

    def _wave(self, event):
        # A warning can refocus an existing survey. It can't supply a lair.
        self.alarm = (event["name"], self.now + config.STORY_TARGET_COOLDOWN_MS)
        pos = event.get("origin")
        if pos and self.castle:
            direction = bearing(center(self.castle), pos)
            self.warning = (direction, self.now + config.STORY_TARGET_COOLDOWN_MS)
            line = f"The watch warned of the {event['name']} from the {direction}."
        else:
            self.warning = None
            line = f"The watch raised the alarm for the {event['name']}."
        self.publish(line)
        for hero in self.sim.heroes:
            if (hero.is_alive and getattr(hero, "life", None) and not hero.layer and self.castle
                    and hero.distance_to(*center(self.castle)) <= 15 * config.TILE_SIZE):
                _share(hero, line)

    def _all_clear(self, event):
        if self.alarm and self.alarm[0] == event.get("name"):
            self.alarm = None
            self.publish(f"The {event['name']} was defeated.")

    def _cleared(self, event):
        kind = str(event.get("lair_type") or "monster lair").replace("_", " ")
        self.publish(f"The {kind} fell. Scouts have been told to stand down there.")

    def _hunt(self, event):
        if event.get("phase") == "ended" and event.get("outcome") == "scouted" and event.get("members"):
            self.publish(f"{event['members'][0]} scouted a lair and judged it too dangerous to attack alone.")

    def _read_tracks(self):
        # A camp hidden by fog may supply a bearing, never a name or location.
        # A source destroyed before the raiders arrive can offer no lead.
        sites = {str(b.entity_id): b for b in self.sim.lair_system.lairs if active(b)}
        self.trails = {key: expiry for key, expiry in self.trails.items()
                       if key in sites and expiry > self.now}
        for enemy in self.sim.enemies:
            key = getattr(enemy, "raid_source_id", "")
            source = sites.get(key)
            if not source or not enemy.is_alive or getattr(enemy, "layer", 0):
                continue
            if slug(source) != getattr(enemy, "raid_lair_type", ""):
                continue
            if not self.sim._tile_currently_visible(enemy.x, enemy.y):
                continue
            if bearing(center(self.castle), (enemy.x, enemy.y)) != bearing(center(self.castle), center(source)):
                continue
            if key not in self.trails:
                direction = bearing(center(self.castle), center(source))
                line = f"The watch spotted {slug(source).split('_')[0]} raiders {direction} of the castle."
                self.publish(line)
                for h in self.sim.heroes:
                    if h.is_alive and getattr(h, "life", None) and not h.layer and (
                            h.distance_to(enemy.x, enemy.y) <= 7 * config.TILE_SIZE):
                        _share(h, line)
                        remember(h, "raid_sighting", line, self.now)
            self.trails[key] = self.now + config.STORY_TARGET_COOLDOWN_MS

    def update(self, now):
        self.now = now
        self.lives.update(now)
        if not self.castle or self.castle.hp <= 0 or now < self.next_check:
            return
        self.next_check = now + config.HERO_LIFE_SAMPLE_MS
        for trip in tuple(self.expeditions):
            result = trip.update(self.sim, now)
            if result:
                self._finish(trip, result)
        self._read_tracks()
        if self.warning and self.now >= self.warning[1]:
            self.warning = None
        if self.alarm and self.now >= self.alarm[1]:
            self.alarm = None
        self.cooldowns = {key: t for key, t in self.cooldowns.items() if t > now}
        brain = getattr(self.sim.ai_controller, "llm_brain", None)
        if now >= self.next_director or self.director:
            self._direct(brain)
        history = self.history
        for hero in self.sim.heroes:
            if getattr(hero, "life", None):
                hero.realm_history = history
        if self.turn:
            selection = self.turn.read(now)
            if selection is not None:
                pending, self.turn = self.turn, None
                self._resolve(pending.payload, selection, brain)
        if not self.alarm and not self.turn and now >= self.next_plan and len(self.expeditions) < config.STORY_MAX_GROUPS:
            self.next_plan = now + config.STORY_PLAN_INTERVAL_MS
            self._offer(brain)

    def _direct(self, brain):
        if self.director:
            choice = self.director.read(self.now)
            if choice is None:
                return
            opening, roster = self.director.payload
            self.director = None
            if opening and choice.get("tradition") in _TRADITIONS:
                self.tradition = choice["tradition"]
            self.theme = choice.get("theme") if choice.get("theme") in (*_TRADITIONS, "quiet") else self.tradition
            self.cast = choice.get("hero") if choice.get("hero") in roster else ""
            self.stats["director_choices" if self.cast or choice.get("theme") == self.theme else "local_director"] += 1
            return
        opening = not self.next_director
        self.next_director = self.now + config.STORY_DIRECTOR_INTERVAL_MS
        people = [h for h in self.sim.heroes if h.is_alive and getattr(h, "life", None)][:20]
        roster = {_id(h): [h.name, h.hero_class, h.life.goal, h.life.mood, h.life.memories[-1:]] for h in people}
        brief = {"founding": self.founding, "traditions": _TRADITIONS if opening else self.tradition,
                 "recent": self.news[:7], "heroes": roster, "previous_focus": self.theme,
                 "current_trips": [t.lead.objective for t in self.expeditions],
                 "known_raid_trails": len(self.trails), "castle_hp": self.castle.hp}
        self.director = storyteller.ask(brain, storyteller.DIRECTOR, brief, self.now, opening, roster)

    def _leads(self):
        start = center(self.castle)
        used = {t.lead.key for t in self.expeditions} | self.cooldowns.keys()
        groups = {"trail": [], "survey": [], "watch": []}
        for site in self.sim.buildings:
            if not active(site) or str(getattr(site, "entity_id", "")) in used:
                continue
            if getattr(site, "is_lair", False):
                if str(site.entity_id) in self.trails:
                    groups["trail"].append(site)
            elif getattr(site, "is_poi", False):
                if (site in self.sim.pois and not site.is_interacted
                        and site.poi_def.interaction_type not in ("boss", "dungeon", "combat", "loot")
                        and math.dist(start, center(site)) < 75 * config.TILE_SIZE):
                    groups["survey"].append(site)
            elif slug(site) in _TOWN:
                groups["watch"].append(site)
        options = {}
        for kind, sites in groups.items():
            if kind == "watch":
                self.rng.shuffle(sites)
            else:
                sites.sort(key=lambda site: (
                    bool(kind == "survey" and self.warning and bearing(start, center(site)) != self.warning[0]),
                    math.dist(start, center(site))))
            for site in sites[:4]:
                lead = Lead.build(self.sim, self.castle, site, kind)
                if lead:
                    options[lead.key] = lead
                    break
        return options

    def _offer(self, brain):
        if self.castle.is_under_attack or self.theme == "quiet":
            return
        view = self.sim.build_ai_view()
        pool = [h for h in self.sim.heroes if _free(h, view, self.now)]
        if not pool:
            self.next_plan = self.now + 3_000
            return
        options = self._leads()
        if not options:
            return
        self.rng.shuffle(pool)
        scout = any(l.kind == "trail" for l in options.values())
        pool.sort(key=lambda h: (_id(h) != self.cast, scout and h.hero_class != "ranger",
                                 getattr(h, "_story_rest_until", 0)))
        h = pool[0]
        self.cast = ""
        preferred = {"scout": "survey", "study": "survey", "earn": "survey",
                     "protect": "watch", "aid": "watch"}[h.life.drive]
        if scout and (h.hero_class == "ranger" or self.theme == "trail"):
            preferred = "trail"
        elif self.warning and any(l.kind == "survey" and l.direction == self.warning[0] for l in options.values()):
            preferred = "survey"
        elif self.rng.random() < .3:
            preferred = self.theme
        if h.life.mood in ("grieving", "shaken"):
            preferred = "watch"
        picks = sorted(options.values(), key=lambda l: l.kind != preferred)
        pool = [p for p in pool[1:] if h.life.ties.get(_id(p), 0) >= 0]
        pool.sort(key=lambda p: (-h.life.ties.get(_id(p), 0), p.level if h.life.drive in ("aid", "protect")
                                  else -p.level, h.distance_to(p.x, p.y)))
        allies = {_id(p): p for p in pool[:4]}
        brief = {"you": _card(h), "history": self.history, "focus": self.theme,
                 "recent_warning_from": self.warning[0] if self.warning else "",
                 "offers": {k: l.objective for k, l in options.items()},
                 "potential_allies": {k: [p.name, p.hero_class, p.level, h.life.ties.get(k, 0)]
                                      for k, p in allies.items()}}
        self.turn = storyteller.ask(brain, storyteller.HERO, brief, self.now,
                                    "propose", h, picks, allies)
        self.stats["offered"] += 1

    def _resolve(self, payload, choice, brain):
        view = self.sim.build_ai_view()
        step, h, *data = payload
        if self.alarm or h not in self.sim.heroes or not _free(h, view, self.now):
            self.stats["interrupted"] += 1
            self.next_plan = min(self.next_plan, self.now + 3_000)
            return
        if step == "invite":
            trip, petition, reason = data
            if not self._current(trip.lead):
                return
            ally = trip.friend
            agreed = choice.get("answer") == "join" if choice.get("answer") in ("join", "decline") else (
                ally.life.ties.get(_id(h), 0) >= 0 and (
                    trip.lead.kind != "trail" or ally.life.mood not in ("grieving", "shaken")))
            if not agreed or ally not in self.sim.heroes or not _free(ally, view, self.now):
                if not agreed:
                    remember(h, "declined", f"{ally.name} declined my invitation.", self.now)
                    remember(ally, "declined", f"I declined {h.name}'s invitation.", self.now)
                trip.friend = None
            else:
                response = _REASONS.get(choice.get("reason"), "I'll come with you.")
                remember(h, "invitation", f'{ally.name} agreed to join me. "{response}"', self.now)
                remember(ally, "invitation", f"I agreed to join {h.name}.", self.now)
            self._begin(trip, petition, reason, brain)
            return
        picks, allies = data
        if choice.get("choice") == "pass":
            h._story_rest_until = self.now + config.STORY_HERO_COOLDOWN_MS
            self.stats["declined"] += 1
            return
        preferred = next((l for l in picks if l.key == choice.get("choice")), None)
        source = "llm" if preferred else "system"
        if not preferred:
            choice = {}
        chosen = preferred or picks[0]
        if not self._current(chosen):
            return
        ally = allies.get(choice.get("ally"))
        if not choice and (chosen.kind == "trail" or h.life.drive in ("protect", "aid") or h.life.companion):
            ally = next(iter(allies.values()), None)
        home = h.home_building
        if home is None or not active(home) or home not in self.sim.buildings:
            home = self.castle
        rally = rally_at(self.sim, home, h)
        if not rally:
            return
        trip = Expedition(chosen, h, ally, home, rally, source, self.now)
        trip.resupply = not h.potions and choice.get("supplies", chosen.kind != "watch") is True
        petition = choice.get("petition", chosen.kind == "trail" or not self.next_petition) is True
        reason = _REASONS.get(choice.get("reason"), "I want to " + h.life.goal[0].lower() + h.life.goal[1:] + ".")
        if self.warning and chosen.kind == "survey" and chosen.direction == self.warning[0]:
            reason = f"The alarm came from the {chosen.direction}. I want to check that approach."
        if ally and _free(ally, view, self.now):
            invitation = {"you": _card(ally), "invited_by": h.name, "their_reason": reason,
                          "relationship": ally.life.ties.get(_id(h), 0), "proposal": chosen.objective}
            self.turn = storyteller.ask(brain, storyteller.ALLY, invitation, self.now,
                                        "invite", h, trip, petition, reason)
            return
        trip.friend = None
        self._begin(trip, petition, reason, brain)

    def _current(self, lead):
        return (lead.current(self.sim) and (lead.kind != "trail" or lead.key in self.trails)
                and (lead.kind != "survey" or not lead.site.is_interacted))

    def _begin(self, trip, petition, reason, brain):
        if not self._current(trip.lead) or not active(trip.home) or trip.home not in self.sim.buildings:
            return
        h = trip.leader
        if trip.friend is None and trip.lead.kind == "trail" and h.life.mood in ("shaken", "grieving"):
            return
        self.expeditions.append(trip)
        if self.warning and trip.lead.kind == "survey" and trip.lead.direction == self.warning[0]:
            self.warning = None
        self.stats["chosen_" + trip.source] += 1
        h.plan_reason = reason
        if trip.friend:
            trip.friend.plan_reason = f"I gave {h.name} my word."
        if (petition and brain and self.now >= self.next_petition
                and not any(t.phase == "asking" for t in self.expeditions)):
            who = "I" if not trip.friend else f"{trip.friend.name} and I"
            h.petition = f"May {who} {trip.lead.objective[0].lower() + trip.lead.objective[1:]}?"
            trip.until = self.now + config.STORY_PETITION_TIMEOUT_MS
            trip.advance("asking", self.now)
            self.next_petition = self.now + config.STORY_PETITION_INTERVAL_MS
            self.sim._emit_hud_message(f"{h.name} seeks your counsel. Open hero chat to reply.", (250, 209, 129))
            self.publish(f"{h.name} asked the sovereign for an audience.")
            self.stats["petition"] += 1
        else:
            trip.ready(self.now)

    def answer(self, hero, text):
        trip = getattr(hero, "_personal_plan", None)
        if not trip or trip.leader is not hero or trip.phase != "asking":
            return None
        invalid = trip.update(self.sim, self.now)
        if invalid or not self._current(trip.lead):
            self._finish(trip, invalid or "changed")
            return "The situation changed. I've withdrawn the request."
        reply = text.strip().lower().rstrip(".!?")
        if reply in ("no", "decline", "denied", "stay", "stay here", "don't go"):
            trust(hero, -1)
            remember(hero, "audience", "The Sovereign turned down my request.", self.now)
            self._finish(trip, "refused")
            return "Understood. I'll leave that task be."
        if reply in ("wait", "later", "not yet", "hold on"):
            trip.until = self.now + config.STORY_PETITION_TIMEOUT_MS
            return "I'll wait for word. Ask me again when you're ready."
        together = reply in ("take someone", "take a friend", "bring help", "take someone with you")
        alone = reply in ("go alone", "alone")
        if not (alone or together or reply in ("yes", "go", "approved", "go ahead", "please do",
                                               "of course", "granted", "do it")):
            return None
        if self.alarm:
            trip.until = self.now + config.STORY_PETITION_TIMEOUT_MS
            return "The alarm is sounding. Ask me again after the all-clear."
        if together and not trip.friend:
            return "No one has agreed to join me. Shall I go alone?"
        if alone and trip.friend:
            trip.part(self.now)
        trust(hero, 1)
        remember(hero, "audience", "The Sovereign approved my plan.", self.now)
        trip.ready(self.now)
        return "I'll report back if I make it home. " + hero.plan_reason

    def _finish(self, trip, outcome):
        self.stats[outcome] += 1
        h = trip.leader
        if outcome == "reported":
            line = f"{h.name} returned. “{trip.finding}”"
            if trip.lead.kind == "trail" and not any(getattr(b, "target", None) is trip.lead.site
                                                      for b in self.sim.bounties):
                line += f" {h.name} asked for a bounty on the lair."
            self.publish(line)
            self.sim._emit_hud_message(line, (139, 217, 184))
            remember(h, "report", f"I brought word back to the {label(trip.home)}.", self.now)
            for other in self.sim.heroes:
                if other.is_alive and getattr(other, "life", None) and (
                        other.home_building is trip.home or other.inside_building is trip.home):
                    _share(other, line)
            if trip.together and trip.friend:
                self.lives.bond(h, trip.friend, 2)
        elif outcome == "changed":
            self.publish(f"{h.name}'s expedition was called off. Its destination is no longer available.")
        elif outcome in ("separated", "unconfirmed", "expired") and trip.phase != "asking":
            remember(h, "setback", "I couldn't finish my expedition.", self.now)
        for member in trip.members():
            trip.release(member, self.now)
        self.cooldowns[trip.lead.key] = self.now + config.STORY_TARGET_COOLDOWN_MS
        self.expeditions.remove(trip)
