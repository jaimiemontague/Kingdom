"""The models, clips, atlas, fog and HUD work together in a headless game."""
import json
from pathlib import Path
from types import SimpleNamespace

import pygame

import config
from game.graphics.character_models import model_clips
from game.graphics.unit_atlas import FRAME_SIZE, UnitAtlasBuilder
from game.ui import hud_radar
from game.world import TileType, Visibility


def test_manifest_roster_has_unique_rigs_and_every_pose_reaches_the_atlas():
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / "tools/assets_manifest.json").read_text(encoding="utf8"))
    atlas = UnitAtlasBuilder.get()
    seen = set()
    for group, kind, field in (("heroes","hero","classes"), ("enemies","enemy","types"), ("workers","worker","types")):
        for key in manifest[group][field]:
            clips = model_clips(group, key, FRAME_SIZE)
            assert clips and {"idle","walk","dead","hurt"} <= clips.keys(), key
            assert len({pygame.image.tobytes(f,"RGBA") for f in clips["walk"].frames}) > 1, key
            idle = pygame.image.tobytes(clips["idle"].frames[0],"RGBA")
            assert idle not in seen, key
            seen.add(idle)
            for action, clip in clips.items():
                for i, frame in enumerate(clip.frames):
                    entry = (kind,key,action,i)
                    assert entry in atlas._uv_map
                    u,v,w,h = atlas.lookup_uv(*entry)
                    assert 0 <= u < u+w <= 1.000001 and 0 <= v < v+h <= 1.000001
                    rect = frame.get_bounding_rect()
                    assert rect.width and rect.height, entry
                    assert rect.left > 0 and rect.right < FRAME_SIZE, entry
                    assert rect.top > 0 and rect.bottom < FRAME_SIZE, entry


def test_radar_remembers_land_but_drops_enemies_in_fog(monkeypatch):
    inner = pygame.Rect(0, 0, 100, 100)
    pad = hud_radar._RADAR_OVERLAY_PAD
    surface = pygame.Surface((100+2*pad,100+2*pad), pygame.SRCALPHA)
    world = SimpleNamespace(width=1, height=1, tiles=[[TileType.GRASS]],
                            visibility=[[Visibility.UNSEEN]], world_to_grid=lambda x,y:(0,0))
    hud = SimpleNamespace(_pin_slot=SimpleNamespace(hero_id=None), _radar_terrain_cache_key=None,
                          _radar_terrain_surface=None)
    state = dict(world=world,enemies=[SimpleNamespace(x=config.MAP_WIDTH*config.TILE_SIZE/2,
                                                     y=config.MAP_HEIGHT*config.TILE_SIZE/2,hp=10)])

    def sample(ms, visibility):
        monkeypatch.setattr(hud_radar, "sim_now_ms", lambda: ms)
        world.visibility[0][0] = visibility
        hud_radar._compose_radar_overlay(hud,surface,inner,state)
        return surface.get_at((50+pad,50+pad)), surface.get_at((30+pad,30+pad))

    empty, black = sample(0, Visibility.UNSEEN)
    enemy, grass = sample(1000, Visibility.VISIBLE)
    fog, terrain = sample(2000, Visibility.SEEN)
    assert empty == black and enemy != grass and fog == terrain
    assert terrain != black and terrain != grass


def test_guild_loss_stays_in_the_combat_feed_during_a_fight():
    from game.ui.hud_messages import add_message
    hud = SimpleNamespace(messages=[], message_duration=3000)
    add_message(hud, "Warrior Guild destroyed")
    for n in range(7):
        add_message(hud, f"Hero {n} slew a wolf! (+8g, +4xp)")
    assert len(hud.messages) == 5
    assert any(m["text"] == "Warrior Guild destroyed" for m in hud.messages)


def test_reinforcement_hint_only_when_another_hire_is_available():
    from game.ui.hud import _opening_hint, _HIRE_TIP
    guild = SimpleNamespace(is_constructed=True, hp=1, can_hire=lambda: True)
    state = dict(buildings=[guild], gold=config.HERO_HIRE_COST, bounties=[object()])
    assert _opening_hint(state, 1) == _HIRE_TIP
    assert _opening_hint(state, 0) is None
    state["gold"] -= 1
    assert _opening_hint(state, 1) is None
    state["gold"] += 1
    guild.is_constructed = False
    assert _opening_hint(state, 1) is None
    guild.is_constructed = True
    guild.can_hire = lambda: False
    assert _opening_hint(state, 1) is None


def test_royal_objectives_repaint_progress_while_reusing_unchanged_panel():
    from game.ui.royal_objectives import RoyalObjectivesPanel
    pygame.font.init()
    panel = RoyalObjectivesPanel()
    surface = pygame.Surface((1024,768))
    panel.render(surface)
    first = panel._panel_image
    panel.render(surface)
    assert panel._panel_image is first
    panel._seen_hero_ids.add("hero-1")
    panel.render(surface)
    assert panel._panel_image is not first
