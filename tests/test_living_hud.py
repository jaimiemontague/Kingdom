"""Personal plans and verified news are observations, never chat or quest mutations."""

import pygame
import pytest

from game.entities.hero import Hero
from game.sim.hero_profile import build_hero_profile_snapshot
from game.systems.hero_lives import HeroLife, remember
from game.ui.chat_panel import ChatPanel, PETITION_HINT
from game.ui.guild_chat import GuildChat
from game.ui.hud import HUD
from game.ui.quest_journal_panel import QuestJournalPanel, collect_journal_data
from game.ui.theme import UITheme
from game.ui.widgets import TextLabel


@pytest.fixture(autouse=True)
def _pygame(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield
    pygame.quit()


def _scout():
    hero = Hero(100, 100, hero_id="scout", hero_class="ranger", name="Freya")
    hero.life = HeroLife(
        goal="Explore the frontier.", origin="Raised by scouts.", drive="scout",
        companion="Nova", rival="Tor", party="The Foxes", trust=1,
        news=["Nova and Freya shared a meal."],
    )
    hero.story_plan = "Return to the guild."
    hero.plan_reason = "I gave Nova my word."
    hero.petition = "May I take Nova with me?"
    return hero


def test_hero_sheet_shows_plan_and_ties_with_scrollable_chat(monkeypatch):
    surface = pygame.Surface((1024, 576))
    hud = HUD(*surface.get_size())
    hero = _scout()
    memory = "I promised to accompany Nova on the long journey home to the guild."
    remember(hero, "invitation", memory, 10)
    hero.last_llm_action = {"action": "move_to", "target": "Fake tower"}
    state = {"heroes": [hero], "selected_hero": hero, "bounties": [],
             "selected_hero_profile": build_hero_profile_snapshot(hero)}
    seen = []
    original = TextLabel.render

    def capture(screen, font, text, pos, color, **kwargs):
        seen.append(text)
        return original(screen, font, text, pos, color, **kwargs)

    monkeypatch.setattr(TextLabel, "render", staticmethod(capture))
    hud.render(surface, state)
    copy = " ".join(seen)
    for field in (hero.petition, hero.story_plan, hero.plan_reason, memory,
                  hero.life.goal, hero.life.origin, hero.life.news[-1],
                  hero.life.companion, hero.life.rival, hero.life.party, "Trusts you"):
        assert field in copy
    assert "Fake tower" not in copy
    panel = hud._hero_panel
    assert panel._petition_rect
    assert hud.handle_click(panel._petition_rect.center, state) == {"type": "start_conversation", "hero": hero}
    hud._chat_panel.start_conversation(hero)
    hud.render(surface, state)
    assert panel._petition_rect is None
    assert hud._chat_panel._scroll_offset == 0
    hud._chat_panel.end_conversation()
    hud.render(surface, state)
    assert panel.apply_menu_scroll(-100)
    hud.render(surface, state)
    assert panel.menu_scroll_px > 0
    assert panel._inventory_button_visible and panel._chat_button_visible
    assert not panel._petition_rect
    hero.petition = ""
    panel.apply_menu_scroll(100)
    hud.render(surface, state)
    assert panel._petition_rect is None


def test_temporary_petition_never_enters_conversation_history():
    hero = _scout()
    panel = ChatPanel(UITheme())
    chat = GuildChat(panel, True)
    chat.talk_to(hero)
    panel.receive_response("Welcome.")
    before = hero.conversation_history.copy()
    chat._transcript(panel.theme.font_body, 400)
    assert any(line[0] == hero.petition for line in chat._lines)
    assert any(line[0] == PETITION_HINT for line in chat._lines)
    assert panel._display_history(hero, before)[-1]["text"] == hero.petition
    surface = pygame.Surface((640, 480))
    panel.render(surface, surface.get_rect(), {})
    panel.render_watch_band(surface, surface.get_rect(), {"heroes": [hero]}, hero.hero_id)
    hero.petition = ""
    chat._transcript(panel.theme.font_body, 400)
    assert [row[0] for row in chat._lines] == ["Welcome."]
    assert panel._display_history(hero, before) == before
    assert panel.conversation_history == hero.conversation_history == before


@pytest.mark.parametrize("size", [(1024, 576), (1920, 1080)])
def test_herald_has_its_own_scroll_and_never_replaces_quests(size):
    panel = QuestJournalPanel(*size)
    panel.open()
    surface = pygame.Surface(size)
    news = [f"{i}:01   Report {i} from the guild." for i in reversed(range(25))]
    state = {"kingdom_name": "Alderhaven", "kingdom_history": "The guild welcomed its first recruits.",
             "kingdom_news": news, "resolved_quest_chains": [{"chain_id": 3, "name": "Silent Tower"}]}
    before = collect_journal_data(state)
    panel.render(surface, state)
    assert panel.handle_click(panel.tab_rects["herald"].center, state)
    lines = panel.render(surface, state)
    assert "The Alderhaven Herald" in lines and state["kingdom_history"] in lines
    assert lines.index(news[0]) < lines.index(news[-1])
    assert not (panel._abandon_rects or panel._hero_rects or panel._center_rects)
    assert panel.apply_scroll(-3) and panel.scroll_px > 0
    news.insert(0, "Freya returned from her patrol.")
    assert news[0] in panel.render(surface, state)
    assert panel.handle_click(panel.tab_rects["chronicle"].center, state)
    assert panel.scroll_px == 0
    assert news[0] not in panel.render(surface, state)
    assert collect_journal_data(state) == before
    assert before["chronicle"][0].name == "Silent Tower"
