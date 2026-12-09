"""Finite R1 capture tool. Runtime requires a separate native release manifest.

Reads completed native frames without advancing simulation or rendering extra frames.
The source arm and shared assets are pinned by the sibling probe's complete loader.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import sys
import time

DRAFT_ONLY = False
SOURCE_PATH = Path(__file__).resolve()
KINDS = ('warrior', 'ranger', 'rogue', 'wizard', 'cleric', 'Goblin', 'Spider',
         'Warchief', 'Guard', 'Peasant', 'BuilderPeasant', 'TaxCollector')
BURSTS_MS = ((1000, 3000), (6000, 8000), (13000, 14000))
TRANSITIONS = ('stop', 'resume', 'windup_cancel', 'hurt', 'interior_exit',
               'capture_release', 'layer_transfer', 'identity_or_session_reset')
PHASES_MS = ((0, 3000, 'cardinal'), (3000, 6000, 'diagonal'),
             (6000, 9000, 'slope'), (9000, 12000, 'stop_resume'),
             (12000, 18000, 'strike_cancel_hurt'), (18000, 24000, 'transitions'))


@contextmanager
def native_asset_context(root, manifest, out):
    """Latch Ursina's launch root before import, as the WK154 capture does.

    Only shared pinned assets are read from the workspace. The installed frozen
    finder still owns every game/config/main import and prevents code fallback.
    """
    import __main__
    assert not any(n == 'ursina' or n.startswith('ursina.') for n in sys.modules)
    prior_argv, prior_main_file = sys.argv, getattr(__main__, '__file__', None)
    sys.argv = [str(root/'main.py'), '--renderer', 'ursina', '--no-llm']
    __main__.__file__ = str(root/'main.py')
    try:
        cache_root=(out/'derived_cache').resolve()
        assert cache_root.is_relative_to(out.resolve())
        cache_root.mkdir(exist_ok=False)
        assert not any(path.is_file() for path in cache_root.rglob('*'))
        from panda3d.core import BamCache, Filename, loadPrcFileData
        panda_root=cache_root/'panda'
        panda_root.mkdir()
        loadPrcFileData('wk155-capture-cache', 'model-cache-dir '+Filename.fromOsSpecific(str(panda_root)).getFullpath())
        panda_cache=BamCache.getGlobalPtr()
        panda_cache.setRoot(Filename.fromOsSpecific(str(panda_root)))
        assert Path(panda_cache.getRoot().toOsSpecific()).resolve()==panda_root
        import config
        from game.paths import PROJECT_ROOT, ASSETS_DIR
        from ursina import application
        from panda3d.core import getModelPath
        assert Path(config.__file__).resolve() == root/'config.py'
        assert PROJECT_ROOT.resolve() == root and ASSETS_DIR.resolve() == root/'assets'
        assert application.asset_folder.resolve() == root
        assert application.base is None, 'Asset diagnostic must precede native window creation'
        # Ursina may also find old BAMs through its recursive workspace search.
        # Bind those immutable inputs as well as isolating all newly written caches.
        for relative,expected_hash in manifest['derived_cache_inputs'].items():
            assert hashlib.sha256((root/relative).read_bytes()).hexdigest()==expected_hash,relative
        application.models_compressed_folder=cache_root/'ursina_models'
        application.textures_compressed_folder=cache_root/'ursina_textures'
        application.models_compressed_folder.mkdir()
        application.textures_compressed_folder.mkdir()
        from ursina import texture_importer
        texture_importer.thumbhash_path=application.textures_compressed_folder/'thumbhashes.json'
        # Runtime environment scanning and prefab OBJ references use these two
        # flat directories. Do not mirror unused raw-download folder hierarchies.
        runtime_obj_parents=('assets/models/environment','assets/models/buildings')
        runtime_obj_inputs=[relative for relative in manifest['asset_hashes']
                            if relative.lower().endswith('.obj') and
                            Path(relative).parent.as_posix() in runtime_obj_parents]
        assert len(runtime_obj_inputs)==16,'Pinned native OBJ source inventory changed'
        for relative in runtime_obj_parents:
            (application.models_compressed_folder/relative).mkdir(parents=True,exist_ok=True)
        generated_initialization_files={path.relative_to(cache_root).as_posix():hashlib.sha256(path.read_bytes()).hexdigest()
                                        for path in cache_root.rglob('*') if path.is_file()}
        manifest['_derived_cache_root']=str(cache_root)
        checks = []
        for relative in ('assets/models/environment/grass_tuft_a.glb',
                         'assets/models/environment/tree_default.glb',
                         'assets/models/environment/rock.glb'):
            expected = root/relative
            assert relative in manifest['asset_hashes'] and expected.is_file(), relative
            resolved = Filename(relative)
            assert resolved.resolveFilename(getModelPath().getValue()), relative
            assert Path(resolved.toOsSpecific()).resolve() == expected.resolve(), relative
            checks.append({'path':relative, 'sha256':manifest['asset_hashes'][relative],
                           'resolved':str(expected)})
        yield {'workspace_asset_root':str(ASSETS_DIR.resolve()),
               'ursina_asset_folder':str(application.asset_folder.resolve()),
               'panda_model_path':str(getModelPath()), 'resolution_checks':checks,
               'shared_pinned_assets':len(manifest['asset_hashes']),
               'derived_cache_root':str(cache_root),'panda_cache_root':str(panda_root),
               'ursina_models_cache':str(application.models_compressed_folder),
               'ursina_textures_cache':str(application.textures_compressed_folder),
               'new_derived_cache_initial_files':[],
               'generated_cache_initialization_files':generated_initialization_files,
               'runtime_obj_inputs':runtime_obj_inputs,
               'preexisting_reachable_cache_inputs':manifest['derived_cache_inputs'],
               'production_import_policy':'complete accepted archive; no workspace code fallback'}
    finally:
        sys.argv = prior_argv
        if prior_main_file is None:
            del __main__.__file__
        else:
            __main__.__file__ = prior_main_file


def primitive(value):
    """Presentation/event payload copy only, explicitly not a full-state serializer."""
    if value is None or isinstance(value,(str,int,float,bool)):
        return value
    if isinstance(value,(list,tuple)):
        return [primitive(v) for v in value]
    if isinstance(value,dict):
        return {str(k):primitive(v) for k,v in value.items()}
    return {'unserialized_type':type(value).__name__}


def public_id(actor):
    # Matches accepted UnitDTO fallback; collector address is within-arm only.
    return str(getattr(actor,'hero_id',None) or getattr(actor,'entity_id',None) or id(actor))


class NativeFixture:
    """One reviewed candidate; real producers and a finite action table only."""
    def __init__(self, engine, speed, helper, out, camera_schedule):
        import config
        from game.entities import Castle,WarriorGuild,Marketplace,Hero,Guard,Peasant,TaxCollector
        from game.entities.neutral_buildings import House
        from game.entities.builder_peasant import BuilderPeasant
        from game.entities.enemy import Goblin,Spider,GoblinWarchief
        from game.world import TileType
        from game.systems.pathfinding import invalidate_blocked_cache
        from game.sim.timebase import set_time_multiplier
        assert config.TILE_SIZE==32 and engine._FIXED_SIM_DT==.05
        self.engine,self.helper,self.out=engine,helper,out
        self.completed=0
        self.start_ms=int(engine.sim._sim_now_ms)
        self.actors,self.actions,self.transitions,self.producer_events={},{},[],[]
        self.gaps={'layer_transfer':'Accepted native coverage gap: unchanged fixture has no legal dungeon; R0 owns layer controls'}
        self.action_receipts,self.update_receipts=[],[]
        self.viewer=None
        self.camera_schedule=camera_schedule
        self.pitch=25
        self.pending_cancel=None
        self.initial_session=int(engine._combat_presentation.session_id)
        sim,world=engine.sim,engine.world
        sim.remove_trees_in_footprint(96,96,64,64)
        for y in range(96,160):
            for x in range(96,160):
                world.set_tile(x,y,TileType.GRASS)
        assert world.heightmap is not None
        for gy,row in enumerate(world.heightmap):
            tile_y=gy*world.height/(world.heightmap_grid_h-1)
            if not 96<=tile_y<=160:
                continue
            for gx in range(len(row)):
                tile_x=gx*world.width/(world.heightmap_grid_w-1)
                if 96<=tile_x<=160:
                    row[gx]=2*max(0,min(1,(tile_x-129)/12))
        castle=Castle(144,140)
        guild=WarriorGuild(100,143)
        market=Marketplace(140,130)
        house=House(140,135,is_constructed=False)
        interior=WarriorGuild(144,116)
        buildings=[castle,guild,market,house,interior]
        for b in (castle,guild,market,interior):
            b.is_constructed=b.construction_started=True
        market.take_damage(40)
        house.start_construction()
        guild.add_tax_gold(25)
        engine.buildings=buildings
        self.interior=interior
        blocked=set()
        for b in buildings:
            footprint={(b.grid_x+x,b.grid_y+y) for x in range(b.size[0]) for y in range(b.size[1])}
            assert not blocked.intersection(footprint),'Candidate building footprints overlap'
            blocked.update(footprint)
        self.rows=dict(zip(('warrior','ranger','rogue','wizard','cleric'),(8,13,18,23,28)))
        engine.heroes=[]
        for kind,row in self.rows.items():
            actor=Hero(*self.point(16,row),kind,hero_id='r1_'+kind,name='R1 '+kind.title())
            actor.home_building=guild
            actor.set_event_bus(engine.event_bus)
            actor.bind_navigation_context(world,buildings)
            actor.set_target_position(*self.point(25,row))
            self.actors[kind]=actor
            engine.heroes.append(actor)
        for alias,cls,xy,target in (('goblin',Goblin,(10,8),'warrior'),
                                    ('spider',Spider,(4,18),'rogue'),
                                    ('warchief',GoblinWarchief,(10,28),'cleric')):
            actor=cls(*self.point(*xy))
            actor.target=self.actors[target]
            self.actors[alias]=actor
        engine.enemies=[self.actors[k] for k in ('goblin','spider','warchief')]
        guard=Guard(*self.point(0,18),home_building=castle)
        guard.find_target(engine.enemies)
        assert guard.target is self.actors['spider'],'Reviewed initial Guard pursuit was not realized'
        self.actors['guard']=guard
        engine.guards=[guard]
        self.actors['peasant']=Peasant(*self.point(4,36))
        self.actors['builder']=BuilderPeasant(*self.point(4,41),castle=castle,target_building=house)
        engine.peasants=[self.actors[k] for k in ('peasant','builder')]
        self.actors['collector']=TaxCollector(castle)
        sim.tax_collector=self.actors['collector']
        sim.pois,sim.quest_givers=[],[]
        sim.spawner.spawn=lambda _dt,*,buildings=None:[]
        sim.lair_system.lairs=[]
        sim.lair_system.spawn_enemies=lambda _dt,_buildings:[]
        sim.wave_event_system.update=lambda _ctx,_dt:None
        sim._worker_scale_shot_hold=True
        neutral=sim.neutral_building_system
        neutral._spawn_timer=0.0
        neutral.spawn_interval_sec=61.0
        assert neutral._pending_plot is None
        neutral._spawn_builder=lambda *_args,**_kwargs:None  # Existing builder stays; no casualty refill.
        engine.ai_controller=None
        world.flatten_building_footprints(buildings)
        invalidate_blocked_cache()
        engine.process_command('/revealmap')
        multiplier=config.SPEED_NORMAL if speed=='normal' else config.SPEED_FAST
        set_time_multiplier(multiplier)
        self.ids={public_id(actor):alias for alias,actor in self.actors.items()}
        assert len(self.ids)==12,'Duplicate native fixture identity'
        for alias,actor in self.actors.items():
            if alias!='collector':
                result=helper.independent_segment(world,buildings,(actor.x,actor.y),(actor.x,actor.y),32)
                assert result['legal'],(alias,result)
        terrain={'width':world.heightmap_grid_w,'height':world.heightmap_grid_h,'samples':world.heightmap}
        helper.write_json(out/'heightmap.json',terrain)
        self.metadata={'candidate':'09-R1-A','validated':False,'start_sim_ms':self.start_ms,
                       'start_sim_tick':int(engine._sim_tick_counter),
                       'multiplier':multiplier,'fixed_step_seconds':.05,'initial_session':self.initial_session,
                       'heightmap_file':'heightmap.json','heightmap_sha256':helper.digest((out/'heightmap.json').read_bytes()),
                       'actors':[{'alias':a,'public_id':public_id(e),'incarnation':i+1,'initial':helper.sample(e)}
                                 for i,(a,e) in enumerate(self.actors.items())],
                       'buildings':[{'type':type(b).__name__,'grid':[b.grid_x,b.grid_y],'size':list(b.size)} for b in buildings],
                       'interventions':['fixed terrain/buildings/actors before renderer construction','hero AI disabled once',
                                        'real Marketplace damage40 and resumed House construction','guild tax stash25',
                                        'enemy births/regular-worker refill/neutral auto-plots disabled once',
                                        'finite intent/transfer controls; no per-frame XY or health protection']}
        self.event_callback=lambda event:self.producer_events.append({'sim_ms':int(sim._sim_now_ms),'event':primitive(event)})
        engine.event_bus.subscribe('*',self.event_callback)

    @staticmethod
    def point(u,v):
        return ((96+u+.5)*32,(96+v+.5)*32)

    def transition(self,name,alias,details=None):
        if not any(item['name']==name for item in self.transitions):
            self.transitions.append({'name':name,'alias':alias,'trigger_sim_ms':int(self.engine.sim._sim_now_ms),
                                     'details':primitive(details),'first_displayed_frame':None})

    def action(self,key,fn):
        if key in self.actions:
            return
        self.actions[key]=True
        result=fn()
        self.action_receipts.append({'action':key,'preceding_completed_sim_ms':int(self.engine.sim._sim_now_ms),
                                     'completed_steps':self.completed,'result':primitive(result)})

    def apply_boundary_actions(self):
        from game.entities.hero import HeroState
        from game.systems.navigation import exterior_destination_for
        now=int(self.engine.sim._sim_now_ms)-self.start_ms
        living=lambda:[(a,self.actors[a]) for a in self.rows if self.actors[a].is_alive]
        def goals(x,offset):
            for alias,actor in living():
                actor.set_target_position(*self.point(x,self.rows[alias]+offset))
        if now>=3000:self.action('diagonal',lambda:goals(33,8))
        if now>=6000:
            self.action('slope',lambda:goals(45,8))
            self.pitch=42 if now<9000 else 25
        if now>=9000:
            def stop():
                for _,actor in living():
                    actor.state,actor.target_position=HeroState.IDLE,None
                self.transition('stop','warrior',{'intervention_only':True})
            self.action('stop',stop)
        if now>=10000:self.action('resume',lambda:goals(45,8))
        if now>=12000:
            def engage():
                targets={'warrior':'goblin','ranger':'goblin','rogue':'spider','wizard':'warchief','cleric':'warchief'}
                for alias,actor in living():
                    target=self.actors[targets[alias]]
                    if target.is_alive:
                        actor.target=target
                        actor.set_target_position(target.x,target.y)
            self.action('engage',engage)
        goblin,ranger=self.actors['goblin'],self.actors['ranger']
        if 14000<=now<15000 and 'cancel_request' not in self.actions:
            if goblin.is_alive and ranger.is_alive and goblin.attack_windup_seq and goblin.target is not ranger:
                self.pending_cancel={'sequence':goblin.attack_windup_seq,'deadline':goblin.attack_windup_resolve_ms}
                self.action('cancel_request',lambda:setattr(goblin,'target',ranger))
        if 18000<=now<20000 and ranger.is_alive:
            def approach():
                ranger.target=None
                goal=exterior_destination_for(ranger,self.engine.world,self.engine.buildings,self.interior,
                                               (self.interior.center_x,self.interior.center_y))
                if goal is not None:ranger.set_target_position(*goal)
                return goal
            self.action('interior_approach',approach)
            gx,gy=self.interior.grid_x,self.interior.grid_y
            left,top,right,bottom=gx*32,gy*32,(gx+self.interior.size[0])*32,(gy+self.interior.size[1])*32
            distance=math.hypot(max(left-ranger.x,0,ranger.x-right),max(top-ranger.y,0,ranger.y-bottom))
            legal=self.helper.independent_segment(self.engine.world,self.engine.buildings,
                                                   (ranger.x,ranger.y),(ranger.x,ranger.y),32)['legal']
            if legal and distance<=32:
                self.action('interior_entry',lambda:ranger.enter_building_briefly(self.interior,.6))
        wizard=self.actors['wizard']
        if now>=20500 and wizard.is_alive:
            self.action('capture',lambda:wizard.begin_capture(captor_boss_id='r1_fixture',captor_boss_name='R1 Fixture',
                                                             location_id='r1_native',source_chain_id='r1_control'))
        if now>=20800 and wizard.is_alive:
            def release():
                capture=wizard.release_capture()
                if capture is not None:self.transition('capture_release','wizard',{'actual_release':True})
                return capture is not None
            self.action('release',release)
        if self.viewer is not None:
            self.apply_camera()

    def after_update(self,before,event_start):
        now=int(self.engine.sim._sim_now_ms)-self.start_ms
        if now>=10000 and now<12000:
            for alias in self.rows:
                actor=self.actors[alias]
                candidates=[row for row in self.motion.rows[-24:] if row.get('id')==self.motion.actor_key(actor)
                            and row.get('time_ms')==self.engine.sim._sim_now_ms and row.get('category')=='movement_intent']
                own=candidates[-1].get('own_delta_provisional') if candidates else None
                if own is not None and math.hypot(*own)>.5:
                    self.transition('resume',alias,{'own_delta_provisional':own,'own_motion_validated':False})
                    break
        goblin=self.actors['goblin']
        events=self.producer_events[event_start:]
        if self.pending_cancel and not goblin.attack_windup_seq:
            landed=any(e['event'].get('type')=='enemy_attack_landed' and
                       e['event'].get('attacker_id')==public_id(goblin) and
                       e['event'].get('attack_seq')==self.pending_cancel['sequence'] for e in events)
            if not landed:self.transition('windup_cancel','goblin',self.pending_cancel)
            self.pending_cancel=None
        if 12000<=now<=18000:
            for row in events:
                event=row['event']
                alias=self.ids.get(str(event.get('target_id','')))
                if alias and event.get('type') in ('hero_attack','enemy_attack_landed','guard_damage_observed') and event.get('applied_damage',0)>0:
                    self.transition('hurt',alias,event)
        ranger=self.actors['ranger']
        if before['ranger']['inside'] and not ranger.is_inside_building:
            legal=self.helper.independent_segment(self.engine.world,self.engine.buildings,
                                                   (ranger.x,ranger.y),(ranger.x,ranger.y),32)['legal']
            if legal:self.transition('interior_exit','ranger',{'actual_legal_exit':True})
        if now>=23000:
            def reset():
                old=self.engine._combat_presentation.session_id
                self.engine._combat_presentation.reset()
                self.transition('identity_or_session_reset','warrior',{'kind':'presentation_session_only',
                                 'before':old,'after':self.engine._combat_presentation.session_id})
            self.action('presentation_session_reset',reset)

    def apply_camera(self):
        from ursina import camera,Vec3
        from game.graphics.terrain_height import get_terrain_height
        now=int(self.engine.sim._sim_now_ms)-self.start_ms
        selected=next((item for item in self.camera_schedule['schedule']
                       if item['elapsed_ms'][0]<=now<item['elapsed_ms'][1]),None)
        if selected is None:
            selected={'key':'context_42' if self.pitch==42 else 'context_25',
                      'focus_world_xz':[124.,-133.],'span_tiles':62.,'pitch_deg':self.pitch,
                      'expected_aliases':list(self.actors)}
            # Finite approved still presets; never follow a moving actor.
            presets={'stop':([140.,-129.],14.,list(self.rows)),
                     'resume':([140.,-129.],14.,list(self.rows)),
                     'windup_cancel':([137.,-115.],12.,['warrior','ranger','goblin']),
                     'interior_exit':([144.,-117.],8.,['ranger']),
                     'capture_release':([140.,-127.5],8.,['wizard'])}
            pending=next((event for event in self.transitions if event['first_displayed_frame'] is None
                          and event['name'] in presets),None)
            if pending is not None:
                focus,span,aliases=presets[pending['name']]
                selected={'key':'T_'+pending['name'],'focus_world_xz':focus,'span_tiles':span,
                          'pitch_deg':25,'expected_aliases':aliases}
        if selected['key']==getattr(self,'applied_camera_key',None):
            return
        focus_x,focus_z=selected['focus_world_xz']
        focus_y=get_terrain_height(focus_x,focus_z)
        distance=(selected['span_tiles']/2)/math.tan(math.radians(42)/2)
        pitch=math.radians(selected['pitch_deg'])
        camera.fov=42
        camera.position=Vec3(focus_x,focus_y+distance*math.sin(pitch),focus_z-distance*math.cos(pitch))
        camera.look_at(Vec3(focus_x,focus_y,focus_z))
        camera.world_rotation_z=0
        self.viewer.engine.zoom=self.viewer.engine.default_zoom*self.viewer._ursina_reference_fov/42
        self.applied_camera_key=selected['key']
        self.requested_camera={'position':[float(v) for v in camera.world_position],
                               'rotation':[float(v) for v in camera.world_rotation],'fov':42,
                               'pitch':selected['pitch_deg'],'schedule_key':selected['key'],
                               'focus_world':[focus_x,focus_y,focus_z],'span_tiles':selected['span_tiles'],
                               'expected_aliases':list(selected['expected_aliases'])}


def prepare_native_fixture(viewer,speed):
    from ursina import window
    from game.graphics import terrain_height
    fixture=viewer.engine._wk155_native_fixture
    fixture.viewer=viewer
    viewer.engine.ai_controller=None  # UrsinaApp ordinarily assigns its AI factory after engine construction.
    window.size=(1536,864)
    assert getattr(viewer,'_editor_camera',None) is None
    assert getattr(getattr(viewer.engine.hud,'_pin_slot',None),'hero_id',None) is None
    viewer._camera_active_layer=0
    fixture.apply_camera()
    return fixture


class PoseAdapter:
    """Pass-through taps on existing resolver/anchor/clock calls; no extra sampling."""
    def __init__(self,viewer,fixture):
        from game.graphics import instanced_unit_renderer as inst
        from game.graphics import ursina_units_anim as anim
        from game.graphics import unit_ground_anchor as ground
        self.viewer,self.renderer,self.fixture=viewer,viewer.renderer,fixture
        self.restores=[]
        self.context=None
        self.rows={}
        self.opaque_cache={}
        self.active=False
        def copy_opaque(row,clip,index):
            key=(row['kind'],row['alias'],row['pose_key'][0],index)
            if key not in self.opaque_cache:
                surface=clip.frames[index]
                rect=surface.get_bounding_rect(min_alpha=21)  # Shader discards alpha<.08.
                self.opaque_cache[key]={'cell_size':list(surface.get_size()),
                                       'bbox_xyxy':[rect.x,rect.y,rect.right,rect.bottom]}
            row['selected_frame_alpha_bounds']=dict(self.opaque_cache[key])
        def patch(owner,name,replacement):
            original=getattr(owner,name)
            self.restores.append((owner,name,original))
            setattr(owner,name,replacement)
            return original
        original_resolve=inst.InstancedUnitRenderer._resolve_unit_anim_clip_frame
        def resolve(renderer,dto,clips,base_clip_fn):
            if not self.active or renderer is not getattr(self.renderer,'_instanced_unit_renderer',None):
                return original_resolve(renderer,dto,clips,base_clip_fn)
            self.context=str(dto.entity_id)
            result=original_resolve(renderer,dto,clips,base_clip_fn)
            row=self.rows[self.context]
            row['pose_key']=primitive(result)
            clip=clips[result[0]]
            row['clip_metadata']={'frames':len(clip.frames),'frame_time_seconds':clip.frame_time_sec,'loop':clip.loop}
            copy_opaque(row,clip,result[1])
            row['native_anim_state']=primitive(renderer._unit_anim_state.get(self.context))
            return result
        patch(inst.InstancedUnitRenderer,'_resolve_unit_anim_clip_frame',resolve)
        original_sync=type(self.renderer)._sync_unit_atlas_billboard
        def sync(renderer,ent,obj_id,dto,*args,**kwargs):
            if renderer is not self.renderer or not self.active:
                return original_sync(renderer,ent,obj_id,dto,*args,**kwargs)
            prior=self.context
            self.context=str(obj_id)
            try:
                result=original_sync(renderer,ent,obj_id,dto,*args,**kwargs)
                row=self.rows[self.context]
                row.update(legacy_enabled=bool(ent.enabled),legacy_position=[float(v) for v in ent.position],
                           legacy_scale=[float(v) for v in ent.scale],
                           retained_appearance=primitive(getattr(ent,'_ks_last_appearance_key',None)),
                           depth_foot=primitive(getattr(ent,'_ks_depth_foot',None)),
                           opacity=float(getattr(ent,'_ks_entry_opacity',1)))
                return result
            finally:
                self.context=prior
        patch(type(self.renderer),'_sync_unit_atlas_billboard',sync)
        original_compute=type(self.renderer)._compute_anim_frame
        def compute(renderer,obj_id,dto,*args,**kwargs):
            result=original_compute(renderer,obj_id,dto,*args,**kwargs)
            if renderer is self.renderer and self.active:
                assert self.context==str(obj_id),'Legacy resolver/anchor context mismatch'
                self.rows[self.context]['pose_key']=primitive(result)
                self.rows[self.context]['native_anim_state']=primitive(renderer._unit_anim_state.get(str(obj_id)))
                row=self.rows[self.context]
                clip=renderer._clips_cache[(row['unit_type'],row['class_key'])][result[0]]
                copy_opaque(row,clip,result[1])
            return result
        patch(type(self.renderer),'_compute_anim_frame',compute)
        for module in (inst,anim):
            original=getattr(module,'anim_clock_seconds')
            def clock(*args,_original=original,**kwargs):
                value=_original(*args,**kwargs)
                if self.active and self.context is not None:
                    self.rows[self.context]['actual_clock_calls'].append(float(value))
                return value
            patch(module,'anim_clock_seconds',clock)
        for module in (inst,ground):
            original=getattr(module,'anchored_center')
            def anchor(center,height,unit_type,class_key,*args,_original=original,**kwargs):
                result=_original(center,height,unit_type,class_key,*args,**kwargs)
                if self.active and self.context is not None:
                    row=self.rows[self.context]
                    assert not row['submitted'],'Duplicate body anchor within one submission'
                    row.update(submitted=True,ground_xy=[float(center[0])*32,-float(center[2])*32],
                               ground_height=float(center[1])-float(height)/2,
                               anchor_input=[float(v) for v in center],anchored_center=[float(v) for v in result],
                               native_height=float(height),unit_type=unit_type,class_key=class_key)
                    if self.renderer._instancing_enabled():
                        row['native_width']=float(inst.GUARD_SCALE_X if class_key=='guard' else
                            inst.PEASANT_SCALE_X if unit_type=='worker' else height)
                        self.context=None
                return result
            patch(module,'anchored_center',anchor)

    def begin(self,snapshot):
        self.context=None
        self.rows={}
        dtos=list(snapshot.hero_dtos)+list(snapshot.enemy_dtos)+list(snapshot.peasant_dtos)+list(snapshot.guard_dtos)
        if snapshot.tax_collector_dto is not None:dtos.append(snapshot.tax_collector_dto)
        for dto in dtos:
            key=str(dto.entity_id)
            alias=self.fixture.ids.get(key)
            admission=None
            if alias is None:
                # Actual boss offspring are incidental observations, never new
                # measurement aliases or scripted fixture actors. Unattributed
                # births remain a hard failure.
                matches=[(i,entry) for i,entry in enumerate(self.fixture.producer_events)
                         if entry['event'].get('type')=='boss_ability_resolved'
                         and entry['event'].get('ability_id')=='rally'
                         and self.fixture.ids.get(str(entry['event'].get('boss_id')))=='warchief'
                         and key in entry['event'].get('spawned_enemy_ids',())]
                if len(matches)!=1 or dto.kind!='enemy' or str(dto.enemy_type).lower()!='goblin':
                    raise RuntimeError('Unattributed actor birth expands the native fixture: '+key)
                ledger_index,entry=matches[0]
                event=entry['event']
                born_ids=list(event['spawned_enemy_ids'])
                assert len(born_ids)==len(set(born_ids))==int(event['spawned_count'])<=3
                assert int(entry['sim_ms'])<=int(snapshot.sim_time_ms)
                actor=next((actor for actor in self.viewer.engine.enemies if public_id(actor)==key),None)
                assert actor is not None,'Incidental DTO has no matching actual producer-owned actor'
                if not hasattr(self,'incidental'):
                    self.incidental={}
                    self.fixture.incidental_actors={}
                alias='incidental_enemy:'+key
                admission={'alias':alias,'public_id':key,'cohort':'incidental',
                           'birth_sim_ms':int(event.get('time_ms',entry['sim_ms'])),
                           'producer_ledger_index':ledger_index,'producer_type':event['type'],
                           'parent_id':str(event['boss_id']),'ability_id':event['ability_id'],
                           'spawned_enemy_ids':born_ids,'spawned_count':int(event['spawned_count'])}
                if key in self.incidental:assert self.incidental[key]==admission
                self.incidental[key]=admission
                assert len(self.incidental)<=3,'More organic actors than the reviewed single rally'
                self.fixture.incidental_actors[key]=actor
                incarnation=self.fixture.motion.identity(actor)
            else:
                incarnation=list(self.fixture.actors).index(alias)+1
            assert key not in self.rows,'Duplicate DTO identity'
            self.rows[key]={'alias':alias,'public_id':key,'incarnation':incarnation,
                            'kind':dto.kind,'submitted':False,'in_view':None,'actual_clock_calls':[],
                            'fog_visible':bool(self.viewer.engine.world.is_tile_visible_at(dto.x,dto.y)),
                            'layer':dto.layer,'inside':bool(dto.is_inside_building or dto.is_inside_castle),
                            'state_name':dto.state_name,'is_alive':dto.is_alive,'dto_xy':[dto.x,dto.y],
                            'relocation_seq':dto.relocation_seq,'anim_trigger':dto.anim_trigger,
                            'anim_trigger_seq':dto.anim_trigger_seq,'windup_seq':dto.attack_windup_seq,
                            'windup_started_ms':dto.attack_windup_started_ms,
                            'windup_deadline_ms':dto.attack_windup_resolve_ms,
                            'gait_phase_cycles':None,'stride_px':None,'interpolated_own_xy':None,
                            'missing_motion_reason':'No reviewed distance-gait fields in immutable before-arm adapter',
                            'pose_key':None,'ground_xy':None,'anchored_center':None,'opacity':None,
                            'native_anim_state':None,'guard_strike_id':None}
            if admission is not None:
                self.rows[key]['cohort']='incidental'
                self.rows[key]['organic_birth']=dict(admission)
        self.active=True

    def end(self):
        from game.graphics import terrain_height
        self.active=False
        self.context=None
        assert terrain_height._heightmap is self.viewer.engine.world.heightmap,'Prepared terrain/sampled feet diverged'
        instance=getattr(self.renderer,'_instanced_unit_renderer',None)
        instanced=self.renderer._instancing_enabled()
        for key,row in self.rows.items():
            state=instance._facing_by_id if instanced else self.renderer._unit_facing_state
            row['facing']=state.get(key,(None,))[0]
            if not instanced and row['submitted']:
                row['native_width']=abs(row['legacy_scale'][0])
            if row['alias']=='guard':
                row['guard_strike_id']=next((entry['event']['tool_strike_id']
                    for entry in reversed(self.fixture.producer_events)
                    if entry['event'].get('type')=='guard_damage_observed'),None)
            if instanced and row['submitted']:
                fade=getattr(getattr(self.renderer,'_inside_presentation',None),'fades',{}).get(key)
                row['opacity']=float(fade.opacity) if row['inside'] and fade is not None else 1.0

    def close(self):
        for owner,name,original in reversed(self.restores):
            setattr(owner,name,original)
        self.restores.clear()


def displayed_record(viewer,snapshot,frame):
    import config
    fixture=viewer.engine._wk155_native_fixture
    rows=list(fixture.pose.rows.values())
    current_motion={row['id']:row for row in fixture.motion.rows[-48:]
                    if row.get('time_ms')==snapshot.sim_time_ms}
    for row in rows:
        actor=fixture.actors.get(row['alias'])
        if actor is None:
            actor=fixture.incidental_actors[row['public_id']]
        motion=current_motion.get(fixture.motion.actor_key(actor))
        row['actual_motion_sample']=({key:motion.get(key) for key in
            ('time_ms','dt_ms','category','total_delta','separation_delta','own_delta_provisional','own_motion_eligible')}
            if motion is not None else None)
    current_ids={row['public_id'] for row in rows}
    absent=[{'alias':alias,'public_id':public_id(actor),'reason':'absent_from_current_snapshot',
             'alive':bool(getattr(actor,'is_alive',True))}
            for alias,actor in fixture.actors.items() if public_id(actor) not in current_ids]
    return {'sim_ms':int(snapshot.sim_time_ms),'sim_tick':int(frame.sim_tick_id),
            'blend':float(frame.sim_blend_fraction),'render_time_ms':float(frame.render_time_ms),
            'session':int(frame.presentation_session_id),'paused':bool(frame.paused),
            'clock_branch':'deterministic' if config.DETERMINISTIC_SIM else 'live',
            'backend':'instanced' if viewer.renderer._instancing_enabled() else 'legacy',
            'completed_positive_steps':fixture.completed,'actors':rows,'absent_actors':absent,
            'camera_schedule_key':fixture.requested_camera['schedule_key'],
            'expected_aliases':list(fixture.requested_camera['expected_aliases']),
            'presentation_events':[{'seq':e.seq,'type':e.type,'time_ms':e.time_ms,
                                    'visible_at_emit':e.visible_at_emit,'payload':primitive(dict(e.payload))}
                                   for e in frame.presentation_events],
            'transition_events':[dict(e) for e in fixture.transitions
                                 if e['first_displayed_frame'] is None and e['trigger_sim_ms']<=snapshot.sim_time_ms]}


def save_completed_frame(base, path):
    """Same read-only framebuffer pattern as capture_clipping_audit._save_framebuffer."""
    from panda3d.core import Filename, PNMImage
    texture = base.win.getScreenshot()
    if texture is None:
        raise RuntimeError('Completed framebuffer unavailable')
    image = PNMImage()
    if not texture.store(image) or not image.write(Filename.fromOsSpecific(str(path.resolve()))):
        raise RuntimeError('Completed framebuffer could not be saved')
    return [int(image.getXSize()), int(image.getYSize())]


class Capture:
    def __init__(self,viewer,out,helper,finder,manifest,arm,backend,speed,*,target_steps=480,purpose='native'):
        self.viewer, self.out, self.helper = viewer, out, helper
        self.finder, self.manifest, self.arm = finder, manifest, arm
        self.backend, self.speed = backend, speed
        self.target_steps,self.purpose=target_steps,purpose
        self.submission, self.pending, self.last_frame = 0, None, None
        self.frames, self.shots, self.missing, self.events = [], [], [], set()
        self.slots = [ms for start,end in BURSTS_MS for ms in range(start,end,50)]
        self.next_slot, self.start_ms, self.last_ms = 0, None, None
        self.started_wall = time.monotonic()  # Observer watchdog only, outside simulation.
        self.finished = False
        self.fixture = prepare_native_fixture(viewer, speed)
        self.start_ms = int(self.fixture.start_ms)
        self.fixture.motion=helper.MotionObserver(viewer.engine.sim)
        self.fixture.motion.__enter__()
        self.fixture.pose=PoseAdapter(viewer,self.fixture)
        self.restores=[]
        self.transition_frames=[]
        self.errors=[]
        self.install_update_boundaries()

    def install_update_boundaries(self):
        from game.entities.guard import Guard
        engine=self.viewer.engine
        original_update=engine.update
        def update(dt):
            assert self.fixture.completed<self.target_steps,'An update beyond the declared terminal boundary was attempted'
            assert dt==.05,'Native fixture requires original50ms fixed-step branch'
            start=int(engine.sim._sim_now_ms)
            before={a:self.helper.sample(e) for a,e in self.fixture.actors.items()}
            event_start=len(self.fixture.producer_events)
            returned=[]
            self.fixture.motion.step(lambda:returned.append(original_update(dt)))
            end=int(engine.sim._sim_now_ms)
            if end-start!=50:
                self.errors.append({'kind':'incomplete_fixed_step','before':start,'after':end})
                raise RuntimeError('Paused/terminal/no-op update is not a completed native step')
            self.fixture.completed+=1
            self.fixture.after_update(before,event_start)
            self.fixture.apply_boundary_actions()
            self.fixture.update_receipts.append({'before_ms':start,'after_ms':end,
                                                  'completed_positive_steps':self.fixture.completed})
            return returned[0]
        self.restores.append((engine,'update',original_update))
        engine.update=update
        original_tick=engine.tick_simulation
        def tick(actual_render_dt):
            remaining=self.target_steps-self.fixture.completed
            assert remaining>0,'Native loop continued after terminal frame should have quit'
            had_local='_MAX_TICKS_PER_FRAME' in engine.__dict__
            original_cap=engine._MAX_TICKS_PER_FRAME
            engine._MAX_TICKS_PER_FRAME=min(original_cap,remaining)
            try:
                return original_tick(actual_render_dt)
            finally:
                if had_local:engine._MAX_TICKS_PER_FRAME=original_cap
                else:del engine.__dict__['_MAX_TICKS_PER_FRAME']
        self.restores.append((engine,'tick_simulation',original_tick))
        engine.tick_simulation=tick
        original_guard=Guard.update
        def guard_update(actor,*args,**kwargs):
            if actor is not self.fixture.actors['guard']:
                return original_guard(actor,*args,**kwargs)
            targets=[(e,float(e.hp)) for e in engine.enemies]
            cooldown=actor.attack_cooldown
            result=original_guard(actor,*args,**kwargs)
            if actor.attack_cooldown>cooldown:
                for target,hp in targets:
                    damage=max(0,hp-max(0,float(target.hp)))
                    if damage:
                        seq=1+sum(e['event'].get('type')=='guard_damage_observed' for e in self.fixture.producer_events)
                        self.fixture.producer_events.append({'sim_ms':int(engine.sim._sim_now_ms),
                            'event':{'type':'guard_damage_observed','attacker_id':public_id(actor),
                                     'target_id':public_id(target),'tool_strike_id':seq,'applied_damage':damage,
                                     'source':'actual Guard.update damage plus cooldown reset'}})
            return result
        self.restores.append((Guard,'update',original_guard))
        Guard.update=guard_update

    def close(self):
        for owner,name,original in reversed(self.restores):
            setattr(owner,name,original)
        self.restores.clear()
        self.fixture.pose.close()
        self.fixture.motion.__exit__(None,None,None)
        subscribers=self.viewer.engine.event_bus._subscribers
        subscribers[:]=[(kind,fn) for kind,fn in subscribers if fn is not self.fixture.event_callback]

    def submitted(self, snapshot, frame):
        record = displayed_record(self.viewer, snapshot, frame)
        assert record['backend'] == self.backend
        assert record['clock_branch'] == 'live', 'R1 must not silently use deterministic animation clock'
        # Copy primitive values now so later updates cannot mutate a recorded frame.
        self.pending = json.loads(json.dumps(record, allow_nan=False))
        self.submission += 1

    def finish(self, reason):
        if self.finished:
            return
        self.finished = True
        self.missing.extend({'slot_sim_ms': ms, 'reason': 'run_ended_before_slot'}
                            for ms in self.slots[self.next_slot:])
        self.helper.write_json(self.out/'motion_trace.json',{'rows':self.fixture.motion.rows,
                              'transfers':self.fixture.motion.transfers,'pushes':self.fixture.motion.pushes,
                              'separation_phases':self.fixture.motion.separation_phases,
                              'coverage_validated':False})
        self.helper.write_json(self.out/'producer_ledger.json',{'events':self.fixture.producer_events,
                              'actions':self.fixture.action_receipts,'updates':self.fixture.update_receipts,
                              'transitions':self.fixture.transitions,'full_neutrality_serializer':False})
        cache_root=Path(self.manifest['_derived_cache_root'])
        self.helper.write_json(self.out/'derived_cache_inventory.json',{
            'policy':'new per-run derived outputs; preexisting reachable inputs separately pinned',
            'files':{path.relative_to(cache_root).as_posix():hashlib.sha256(path.read_bytes()).hexdigest()
                     for path in cache_root.rglob('*') if path.is_file()}})
        self.helper.write_json(self.out/'manifest.json', {
            'case': 'R1', 'arm': self.arm, 'backend': self.backend, 'speed': self.speed,
            'purpose':self.purpose,'requested_positive_steps':self.target_steps,
            'seed':3,'reason':reason,'fixture':self.fixture.metadata,'phases_ms':PHASES_MS,
            'requested_cadence_per_sim_second': 20, 'actual_frames': self.frames,
            'shots': self.shots, 'missing_slots': self.missing,
            'missing_transitions': sorted(set(TRANSITIONS)-self.events),
            'transition_frames':self.transition_frames,'declared_native_gaps':self.fixture.gaps,
            'camera_schedule':self.manifest['camera_schedule'],
            'original_measurement_aliases':list(self.fixture.actors),
            'incidental_actors':list(getattr(self.fixture.pose,'incidental',{}).values()),
            'cohort_policy':'Original12 aliases alone define planned exposure/metric denominators; producer-verified rally offspring are labelled incidental and render normally.',
            'derived_cache_inventory':'derived_cache_inventory.json',
            'completed_positive_steps':self.fixture.completed,'errors':self.errors,
            'observer_neutrality_validated':False,'fixture_runtime_validated':False,
            'instrumented_capture_is_performance_evidence': False, 'acceptance': None,
            'source': {'archive_sha256': self.manifest['arms'][self.arm]['archive_sha256'],
                       'measurement_manifest_sha256':self.manifest['_measurement_manifest_sha256'],
                       'asset_hashes':self.manifest['asset_hashes'],
                       'effective_environment':{key:os.environ.get(key) for key in
                           ('PYTHONHASHSEED','SIM_SEED','DETERMINISTIC_SIM','KINGDOM_FAST_DT_SCALING',
                            'KINGDOM_URSINA_EDITORCAMERA','KINGDOM_URSINA_INSTANCING')},
                       'loaded_files': self.finder.loaded,
                       'capture_sha256': hashlib.sha256(SOURCE_PATH.read_bytes()).hexdigest(),
                       'probe_sha256': hashlib.sha256(Path(self.helper.__file__).read_bytes()).hexdigest()}})

    def after_render(self, task):
        from direct.showbase import ShowBaseGlobal
        from ursina import application
        # Native Panda frame identity; verify the installed API during future promotion.
        frame_id = int(ShowBaseGlobal.globalClock.getFrameCount())
        if frame_id == self.last_frame or self.pending is None:
            if time.monotonic()-self.started_wall > 120:
                self.finish('wall_watchdog_no_completed_frame')
                application.quit()
                return task.done
            return task.cont
        self.last_frame = frame_id
        record, self.pending = self.pending, None
        sim_ms = int(record['sim_ms'])
        if self.last_ms is not None and sim_ms < self.last_ms:
            self.finish('clock_regression_requires_separate_reset_control')
            application.quit()
            return task.done
        self.last_ms = sim_ms
        elapsed_ms = sim_ms-self.start_ms
        record.update({'native_frame_id': frame_id, 'submission_id': self.submission,
                       'elapsed_sim_ms': elapsed_ms, 'observer_wall_seconds': time.monotonic()-self.started_wall})
        from ursina import camera
        from panda3d.core import Point2,Point3,Vec3
        base=application.base
        record['effective_camera']={'position':[float(v) for v in camera.world_position],
                                    'rotation':[float(v) for v in camera.world_rotation],
                                    'up':[float(v) for v in camera.up], 'fov':float(camera.fov),
                                    'right':[float(v) for v in camera.right],
                                    'lens_aspect':float(base.camLens.getAspectRatio()),
                                    'resolution':[int(base.win.getXSize()),int(base.win.getYSize())]}
        record['requested_camera']=dict(self.fixture.requested_camera)
        for key in ('position','rotation'):
            if any(abs(a-b)>1e-4 for a,b in zip(record['effective_camera'][key],record['requested_camera'][key])):
                self.errors.append({'kind':'effective_camera_drift','frame':frame_id,'component':key})
        if record['effective_camera']['resolution']!=[1536,864] or abs(float(camera.fov)-42)>1e-4:
            self.errors.append({'kind':'effective_camera_resolution_or_fov','frame':frame_id})
        for row in record['actors']:
            row['presentation_session']=record['session']
            center=row.get('anchored_center')
            if center is not None:
                projected=Point2()
                row['in_view']=bool(base.camLens.project(base.cam.getRelativePoint(base.render,Point3(*center)),projected))
                row['projected_center']=[float(projected[0]),float(projected[1])]
                def project(point):
                    ndc=Point2()
                    valid=bool(base.camLens.project(base.cam.getRelativePoint(base.render,Point3(*point)),ndc))
                    return {'ndc':[float(ndc.x),float(ndc.y)],
                            'pixel':[(float(ndc.x)+1)*768,(1-float(ndc.y))*432],
                            'in_frame':valid and -1<=ndc.x<=1 and -1<=ndc.y<=1}
                def corners(box):
                    left,top,right,bottom=box
                    width,height=row['native_width'],row['native_height']
                    return [project(Point3(*center)+Vec3(*camera.right)*(x-.5)*width+
                                    Vec3(*camera.up)*(.5-y)*height)
                            for x,y in ((left,top),(right,top),(right,bottom),(left,bottom))]
                cell=corners((0,0,1,1))
                row['projected_cell_corners']=cell
                row['full_cell_in_frame']=all(p['in_frame'] for p in cell)
                alpha=row.get('selected_frame_alpha_bounds')
                if alpha is not None:
                    width,height=alpha['cell_size']
                    left,top,right,bottom=alpha['bbox_xyxy']
                    left,right=left/width,right/width
                    if row['facing'] is not None and row['facing']<0:left,right=1-right,1-left
                    body=corners((left,top/height,right,bottom/height))
                    row['projected_opaque_corners']=body
                    row['opaque_body_in_frame']=all(p['in_frame'] for p in body)
                    pixels=[p['pixel'] for p in body]
                    row['opaque_bounds_px']=[min(p[0] for p in pixels),min(p[1] for p in pixels),
                                             max(p[0] for p in pixels),max(p[1] for p in pixels)]
                row['projected_ground_anchor']=project((row['anchor_input'][0],row['ground_height'],row['anchor_input'][2]))
                row['occlusion_status']='requires native PNG inspection; projection is not visibility proof'
            else:
                row['in_view']=False
            row['expected_in_current_group']=row['alias'] in record['expected_aliases']
        if self.errors:
            self.frames.append(record)
            self.finish('invalid_native_frame_contract')
            application.quit()
            return task.done
        self.frames.append(record)
        due = []
        while self.next_slot < len(self.slots) and self.slots[self.next_slot] <= elapsed_ms:
            due.append(self.slots[self.next_slot])
            self.next_slot += 1
        # One actual frame may satisfy only the latest unexpired50ms slot.
        requested_slot = due[-1] if due and elapsed_ms-due[-1] < 50 else None
        for slot in due:
            if slot != requested_slot:
                self.missing.append({'slot_sim_ms': slot, 'reason': 'no_distinct_displayed_frame',
                                     'next_actual_native_frame_id': frame_id, 'actual_elapsed_sim_ms': elapsed_ms})
        transition_names = []
        for event in record.get('transition_events', []):
            name = event['name']
            assert name in TRANSITIONS, 'Undeclared transition must not expand the capture cohort'
            actual=next(e for e in self.fixture.transitions if e['name']==name)
            if actual['first_displayed_frame'] is None:
                actual['first_displayed_frame']=frame_id
                row=next((r for r in record['actors'] if r['alias']==event['alias']),None)
                exposed=bool(row and row['submitted'] and row['in_view'] and (row['opacity'] or 0)>0)
                if name=='identity_or_session_reset':
                    exposed=record['session']==event['details']['after']
                elif name=='hurt':
                    exposed=bool(exposed and row['pose_key'] and row['pose_key'][0]=='hurt')
                elif name=='interior_exit':
                    exposed=bool(exposed and not row['inside'])
                elif name=='windup_cancel':
                    exposed=bool(exposed and row['windup_seq']!=event['details']['sequence'])
                self.transition_frames.append({'name':name,'trigger_sim_ms':event['trigger_sim_ms'],
                                                'first_native_frame_id':frame_id,'selected_pose_exposed':exposed,
                                                'requires_image_inspection':True,'motion_contract_validated':False})
                if exposed:self.events.add(name)
                transition_names.append(name)
        terminal=self.fixture.completed==self.target_steps
        if requested_slot is not None or transition_names or terminal:
            assert len(self.shots) < 108, 'Declared finite image cap exceeded'
            path = self.out/f'frame_{frame_id:08d}.png'
            dimensions = save_completed_frame(application.base, path)
            assert dimensions == [1536,864], 'Native fixture resolution was not realized'
            self.shots.append({'native_frame_id': frame_id, 'submission_id': self.submission,
                               'requested_slot_sim_ms': requested_slot, 'elapsed_sim_ms': elapsed_ms,
                               'transitions':transition_names,'terminal_frame':terminal,
                               'camera_schedule_key':record['camera_schedule_key'],
                               'expected_aliases':record['expected_aliases'],
                               'file':path.name,'resolution':dimensions,
                               'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
        if terminal or time.monotonic()-self.started_wall > 120:
            if terminal:
                assert elapsed_ms==self.target_steps*50
                assert record['sim_tick']-self.fixture.metadata['start_sim_tick']==self.target_steps
            self.finish('completed_declared_steps_first_native_frame' if terminal else 'wall_watchdog')
            application.quit()
            return task.done
        return task.cont


def main():
    if DRAFT_ONLY:
        raise SystemExit('Uninstalled draft: runtime validation, promotion and baseline release required.')
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--arm', required=True)
    parser.add_argument('--mode',choices=('validate-fixture','validate-assets','validate-native','native','validate-controlled','controlled'),default='native')
    parser.add_argument('--controlled-part',choices=('all','interior','remainder'),default='all')
    parser.add_argument('--steps',type=int,default=10,help='Manifest-bounded short native validation: at most60 positive50ms updates')
    parser.add_argument('--backend', choices=('instanced','legacy'), required=True)
    parser.add_argument('--speed', choices=('normal','fast'), required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8-sig'))
    manifest['_measurement_manifest_sha256']=hashlib.sha256(args.manifest.read_bytes()).hexdigest()
    required_mode={'validate-fixture':'validate','validate-assets':'native_validation',
                   'validate-native':'native_validation','native':'native',
                   'validate-controlled':'controlled_validation','controlled':'controlled'}[args.mode]
    assert required_mode in manifest['release']['allowed_modes'],'Requested constructor/native mode has not been released'
    if args.mode=='controlled':
        assert args.controlled_part in manifest['release']['controlled_parts']
    if args.mode=='native':
        assert manifest.get('owner_contracts_complete')
    if args.mode=='validate-native':
        assert 1<=args.steps<=min(60,int(manifest['release']['max_native_validation_steps']))
    assert os.environ.get('PYTHONHASHSEED') == '0'
    for key,value in {'PYTHON_DOTENV_DISABLED':'1', 'DETERMINISTIC_SIM':'0', 'SIM_SEED':'3',
                      'KINGDOM_FAST_DT_SCALING':'0','KINGDOM_URSINA_EDITORCAMERA':'0',
                      'KINGDOM_URSINA_INSTANCING':'1' if args.backend=='instanced' else '0'}.items():
        os.environ[key] = value
    if args.mode in ('validate-fixture','validate-controlled','controlled'):
        os.environ['SDL_VIDEODRIVER']='dummy'
        os.environ['SDL_AUDIODRIVER']='dummy'
    args.out.mkdir(parents=True, exist_ok=False)
    camera_path=args.root/manifest['camera_schedule']['path']
    assert hashlib.sha256(camera_path.read_bytes()).hexdigest()==manifest['camera_schedule']['sha256']
    manifest['_camera_schedule_data']=json.loads(camera_path.read_text(encoding='utf-8'))
    assert manifest['_camera_schedule_data']['resolution']==[1536,864]
    assert hashlib.sha256(SOURCE_PATH.read_bytes()).hexdigest()==manifest['harness_files']['tools/capture_motion_quality.py']
    helper_path = SOURCE_PATH.with_name('probe_motion_quality.py')
    assert hashlib.sha256(helper_path.read_bytes()).hexdigest()==manifest['harness_files']['tools/probe_motion_quality.py']
    spec = importlib.util.spec_from_file_location('_wk155_motion_adapter', helper_path)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    finder = helper.install_arm(args.root.resolve(), manifest, args.arm)
    if args.mode in ('validate-controlled','controlled'):
        run_controlled(args,manifest,helper,finder)
        return
    if args.mode=='validate-fixture':
        from game.engine import GameEngine
        engine=GameEngine(headless=True)
        fixture=NativeFixture(engine,args.speed,helper,args.out,manifest['_camera_schedule_data'])
        assert int(engine.sim._sim_now_ms)==fixture.start_ms
        helper.write_json(args.out/'result.json',{'purpose':'native_fixture_constructor_validation',
                          'fixture':fixture.metadata,'completed_sim_steps':0,'native_rendering_validated':False,
                          'layer_gap':fixture.gaps,'acceptance':None,
                          'source':{'archive_sha256':manifest['arms'][args.arm]['archive_sha256'],
                                    'loaded_files':finder.loaded,'manifest_sha256':manifest['_measurement_manifest_sha256']}})
        return
    with native_asset_context(args.root.resolve(),manifest,args.out) as assets:
        helper.write_json(args.out/'asset_resolution.json',assets)
        if args.mode=='validate-assets':
            helper.write_json(args.out/'result.json',{'purpose':'native_asset_path_validation',
                              'completed_sim_steps':0,'native_window_created':False,'acceptance':None,
                              'assets':assets,'loaded_files':finder.loaded,
                              'manifest_sha256':manifest['_measurement_manifest_sha256']})
            return
        run_native(args,manifest,helper,finder)


def run_native(args,manifest,helper,finder):
    from game.graphics.ursina_app import UrsinaApp
    from game.engine import GameEngine
    from ursina import application
    original_init = UrsinaApp.__init__
    original_engine_init=GameEngine.__init__
    captures = []
    preparing_viewer=False
    def prepare_engine(engine,*positional,**keywords):
        original_engine_init(engine,*positional,**keywords)
        if preparing_viewer:
            engine._wk155_native_fixture=NativeFixture(engine,args.speed,helper,args.out,manifest['_camera_schedule_data'])
    GameEngine.__init__=prepare_engine
    def install(viewer, *positional, **keywords):
        nonlocal preparing_viewer
        preparing_viewer=True
        try:
            original_init(viewer,*positional,**keywords)
        finally:
            preparing_viewer=False
        manager = application.base.taskMgr
        ig_tasks = manager.getTasksNamed('igLoop')
        assert len(ig_tasks)==1 and ig_tasks[0].getSort()==50, 'Unverified native frame task order'
        capture=Capture(viewer,args.out,helper,finder,manifest,args.arm,args.backend,args.speed,
                        target_steps=args.steps if args.mode=='validate-native' else 480,purpose=args.mode)
        captures.append(capture)
        original_update = viewer.renderer.update
        capture.restores.append((viewer.renderer,'update',original_update))
        def observe_update(snapshot, frame):
            capture.fixture.pose.begin(snapshot)
            try:
                result=original_update(snapshot,frame)
            finally:
                capture.fixture.pose.end()
            capture.submitted(snapshot, frame)
            return result
        viewer.renderer.update = observe_update
        manager.add(capture.after_render, 'wk155-motion-completed-frame', sort=52)
    UrsinaApp.__init__ = install
    try:
        import main as game_main
        game_main.main()
    finally:
        UrsinaApp.__init__ = original_init
        GameEngine.__init__=original_engine_init
        for capture in captures:
            try:
                capture.finish('application_returned')
            finally:
                capture.close()


R0_MOTIONS = ('straight', 'right_angle', 'reversal', 'stationary_shove', 'stopped_moving')
R0_RESETS = ('pause', 'paused_relocation', 'interior', 'fog', 'frustum', 'layer',
             'capture', 'death', 'empty_reuse', 'session', 'clock_regression',
             'speed_change', 'windup_pause', 'recovery_pause', 'windup_cancel', 'hurt')


@contextmanager
def controlled_resources():
    """Only GPU/resource endpoints are sinks; all unit algorithms stay real."""
    from types import SimpleNamespace
    import ursina
    from ursina import Vec3
    from game.graphics import ursina_entity_render_collab as entity_module
    from game.graphics import ursina_unit_overlays as overlays
    from game.graphics.unit_atlas import UnitAtlasBuilder
    restores = []
    resources = []

    class Body:
        # Explicit resource surface. Missing methods fail rather than disappearing
        # behind a permissive __getattr__. Camera-mask hide is not body disable.
        def __init__(self, **kwargs):
            self.children, self.loose_children, self.calls = [], [], []
            self.position, self.scale, self.rotation = Vec3(0), Vec3(1), Vec3(0)
            self.enabled, self.text, self.parent, self.destroyed = True, '', None, False
            for key, value in kwargs.items():
                setattr(self, key, value)
            if isinstance(self.parent, Body):
                self.parent.children.append(self)
            resources.append(self)

        def __setattr__(self, key, value):
            if key in ('position', 'scale', 'rotation'):
                value = Vec3(value, value, value) if isinstance(value, (int, float)) else Vec3(*value)
            object.__setattr__(self, key, value)

        x = property(lambda s: s.position.x, lambda s, v: setattr(s.position, 'x', v))
        y = property(lambda s: s.position.y, lambda s, v: setattr(s.position, 'y', v))
        z = property(lambda s: s.position.z, lambda s, v: setattr(s.position, 'z', v))
        scale_x = property(lambda s: s.scale.x, lambda s, v: setattr(s.scale, 'x', v))
        scale_y = property(lambda s: s.scale.y, lambda s, v: setattr(s.scale, 'y', v))
        scale_z = property(lambda s: s.scale.z, lambda s, v: setattr(s.scale, 'z', v))
        rotation_y = property(lambda s: s.rotation.y, lambda s, v: setattr(s.rotation, 'y', v))
        world_position = property(lambda s: s.position)
        world_scale = property(lambda s: s.scale)
        world_x = property(lambda s: s.x)
        world_z = property(lambda s: s.z)

        def setTransparency(self, value): self.calls.append(('transparency', value))
        def set_depth_test(self, value): self.calls.append(('depth_test', value))
        def set_depth_write(self, value): self.calls.append(('depth_write', value))
        def set_bin(self, *value): self.calls.append(('bin', value))
        def set_shader_input(self, *value): self.calls.append(('shader_input', value))
        def hide(self, mask): self.calls.append(('camera_mask', mask))
        def get_tight_bounds(self, relative): return None

    class Atlas:
        def lookup_uv(self, *key): return (0., 0., .01, .01)
        def get_ursina_texture(self): return None

    def destroy(body):
        body.destroyed, body.enabled = True, False
        if isinstance(body.parent, Body) and body in body.parent.children:
            body.parent.children.remove(body)

    def patch(owner, key, value):
        old = owner.__dict__[key] if isinstance(owner, type) else getattr(owner, key)
        restores.append((owner, key, old))
        setattr(owner, key, value)

    atlas = Atlas()
    patch(entity_module, 'Entity', Body)
    patch(overlays, 'Entity', Body)
    patch(overlays, 'Text', Body)
    patch(ursina, 'Text', Body)
    patch(ursina, 'destroy', destroy)
    patch(ursina, 'camera', SimpleNamespace(up=(0., math.cos(math.radians(25)), -math.sin(math.radians(25)))))
    patch(UnitAtlasBuilder, 'get', staticmethod(lambda: atlas))
    try:
        yield Body, atlas, resources
    finally:
        for owner, key, old in reversed(restores):
            setattr(owner, key, old)


def controlled_renderer(backend, body, atlas):
    from panda3d.core import NodePath, PandaNode
    from game.graphics.ursina_renderer import UrsinaRenderer
    from game.graphics.ursina_entity_render_collab import UrsinaEntityRenderCollab
    from game.graphics.instanced_unit_renderer import InstancedUnitRenderer, MAX_INSTANCES
    from game.graphics.unit_health_bar_policy import UnitHealthBarPolicy
    from game.graphics.combat_feedback import CombatFeedback

    class Buffer:
        def __init__(self): self.data = bytearray(MAX_INSTANCES * 48)
        def modify_ram_image(self): return self.data
        def reload(self): pass

    renderer = object.__new__(UrsinaRenderer)
    renderer._entities = {'r0_building': body(position=(10, 0, -10), scale=(3, 1, 3))}
    renderer._unit_anim_state, renderer._unit_facing_state, renderer._clips_cache = {}, {}, {}
    renderer._entity_render = UrsinaEntityRenderCollab(renderer)
    renderer._instancing_mode_latched = backend == 'instanced'
    renderer._selected_unit_id = None
    from types import SimpleNamespace
    renderer._combat_vfx = SimpleNamespace(feedback=CombatFeedback(enabled=True, numbers=True))
    renderer._instanced_unit_renderer = None
    if backend == 'instanced':
        instance = object.__new__(InstancedUnitRenderer)
        instance._initialized, instance._atlas_builder, instance._geom = True, atlas, object()
        instance._instance_buffer, instance._instance_buffer_inside, instance._hp_bar_buffer = Buffer(), Buffer(), Buffer()
        instance._geom_node_outside = NodePath(PandaNode('r0_outside'))
        instance._geom_node_inside = NodePath(PandaNode('r0_inside'))
        instance._hp_bar_geom_node = NodePath(PandaNode('r0_bars'))
        instance._shadow_geom_node = None
        instance._unit_anim_state, instance._interp_pos_by_id, instance._facing_by_id = {}, {}, {}
        instance._inside_ids, instance._overflow_logged = set(), False
        instance._hp_bar_policy = UnitHealthBarPolicy()
        renderer._instanced_unit_renderer = instance
    return renderer


def controlled_stream(case, tick, world):
    """Synthetic values only: real DTO shapes, no imagined W3 motion fields."""
    from game.sim.render_dto import UnitDTO
    from game.sim.snapshot import RenderSnapshot, PresentationEvent
    from game.world import Visibility
    t = tick * 50
    dx, dy = t * .04, 0.
    if case == 'right_angle': dx, dy = min(t, 600) * .04, max(t - 600, 0) * .04
    if case == 'reversal': dx = min(t, 600) * .04 - max(t - 600, 0) * .04
    if case == 'stationary_shove': dx = 6. if t >= 600 else 0.
    if case == 'stopped_moving': dx = min(t, 400) * .04
    reset_active = 600 <= t < 800
    hidden = case == 'fog' and reset_active
    for row in world.visibility:
        row[:] = [Visibility.UNSEEN if hidden else Visibility.VISIBLE] * world.width
    dtos = []
    for index, alias in enumerate(KINDS):
        kind = 'hero' if index < 5 else 'enemy' if index < 8 else 'guard' if index == 8 else 'peasant' if index < 11 else 'tax_collector'
        state = 'MOVING_TO_GUILD' if kind == 'tax_collector' else 'MOVING'
        if kind == 'tax_collector' and case == 'straight' and 400 <= t < 800:
            state = 'RETURNING'  # Same physical path, actual worker clip switch.
        if case == 'stationary_shove': state = 'IDLE'
        if case in ('windup_pause', 'windup_cancel', 'recovery_pause'): state = 'ATTACKING'
        x, y = 320. + index * 32. + dx, 320. + dy
        relocation = int(case == 'paused_relocation' and t >= 600)
        if relocation: x += 64.
        inside = case == 'interior' and 600 <= t < 900 and kind == 'hero'
        alive = not (case == 'death' and t >= 600)
        trigger = 'hurt' if case == 'hurt' and t >= 600 else 'attack' if case in ('windup_pause', 'recovery_pause') and t >= 600 else None
        if kind == 'guard' and trigger == 'attack': trigger = None
        combat_target = x - 32. if kind in ('hero', 'enemy', 'guard') and case in ('windup_pause', 'recovery_pause', 'windup_cancel') and 400 <= t < 800 else None
        # The before producer exposes enemy windup metadata. Guard strike IDs
        # remain unavailable; ATTACKING exercises its actual existing base clip.
        windup = kind == 'enemy' and case in ('windup_pause', 'windup_cancel') and 400 <= t < (550 if case == 'windup_cancel' else 600)
        dto = UnitDTO(entity_id='r0_' + alias, kind=kind, x=x, y=y, facing=1,
            is_alive=alive, hp=90. if trigger == 'hurt' else 100., max_hp=100., size=24 if alias == 'Warchief' else 18,
            state_name=state, state=state, anim_trigger=trigger, anim_trigger_seq=int(trigger is not None),
            hero_class=alias if kind == 'hero' else 'warrior', enemy_type={'Warchief':'goblin_warchief'}.get(alias, alias.lower()),
            name=alias, target_x=combat_target, render_worker_type='peasant_builder' if alias == 'BuilderPeasant' else 'peasant',
            layer=int(case == 'layer' and reset_active and kind in ('hero', 'enemy')),
            is_inside_building=inside, inside_building_id='r0_building' if inside else None,
            inside_building_center=(640., 320.) if inside else None, relocation_seq=relocation,
            attack_windup_seq=1 if windup else 0, attack_windup_started_ms=400 if windup else 0,
            attack_windup_resolve_ms=600 if windup else 0, attack_windup_target_x=combat_target if windup else None,
            attack_windup_target_y=y if windup else None)
        if case == 'capture' and reset_active and kind == 'hero': continue
        if case == 'empty_reuse' and reset_active: continue
        dtos.append(dto)
    snapshot = RenderSnapshot(world=world, sim_time_ms=t,
        hero_dtos=tuple(d for d in dtos if d.kind == 'hero'), enemy_dtos=tuple(d for d in dtos if d.kind == 'enemy'),
        peasant_dtos=tuple(d for d in dtos if d.kind == 'peasant'), guard_dtos=tuple(d for d in dtos if d.kind == 'guard'),
        tax_collector_dto=next((d for d in dtos if d.kind == 'tax_collector'), None))
    events = ()
    if case in ('windup_pause', 'recovery_pause', 'hurt') and t >= 600:
        events = (PresentationEvent(1, 'enemy_attack_landed', 600, True,
                  {'x':320., 'y':320., 'layer':0, 'target_id':'r0_warrior', 'target_kind':'hero', 'applied_damage':10}),)
    if case == 'session' and 400 <= t < 600:
        events = (PresentationEvent(1, 'enemy_attack_landed', 400, True,
                  {'x':320., 'y':320., 'layer':0, 'target_id':'r0_warrior', 'target_kind':'hero', 'applied_damage':10}),)
    if case == 'death' and t >= 600:
        events = (PresentationEvent(1, 'hero_died', 600, True,
                  {'x':320., 'y':320., 'layer':0, 'hero_id':'r0_warrior', 'hero_class':'warrior'}),
                  PresentationEvent(2, 'enemy_died', 600, True,
                  {'x':480., 'y':320., 'layer':0, 'enemy_id':'r0_Goblin', 'enemy_type':'goblin'}))
    return snapshot, events


def controlled_case(backend, clock_mode, case, schedule, body, atlas):
    from types import SimpleNamespace
    from dataclasses import asdict, replace
    import config
    from game.world import Visibility
    from game.sim.snapshot import PresentationFrameState
    from game.graphics import ursina_units_anim as anim
    from game.graphics import terrain_height
    assert terrain_height._heightmap is None, 'Controlled flat plane requires an untouched height sampler'
    world = SimpleNamespace(width=64, height=64, heightmap=None,
                            visibility=[[Visibility.VISIBLE] * 64 for _ in range(64)])
    world.is_tile_visible_at = lambda x, y: world.visibility[int(y // 32)][int(x // 32)] == Visibility.VISIBLE
    renderer = controlled_renderer(backend, body, atlas)
    viewer = SimpleNamespace(renderer=renderer, engine=SimpleNamespace(world=world))
    fixture = SimpleNamespace(ids={'r0_' + k:k for k in KINDS}, actors=dict.fromkeys(KINDS), producer_events=[])
    pose = PoseAdapter(viewer, fixture)
    prior = (anim.time, anim.get_time_multiplier, anim._live_clock_wall, anim._live_clock_value,
             anim._live_clock_paused, config.DETERMINISTIC_SIM)
    wall = [100.]
    multiplier = [.5 if clock_mode == 'normal' else 1.]
    anim.time = SimpleNamespace(perf_counter=lambda: wall[0])
    anim.get_time_multiplier = lambda: multiplier[0]
    anim._live_clock_wall, anim._live_clock_value, anim._live_clock_paused = None, 0., False
    config.DETERMINISTIC_SIM = clock_mode == 'deterministic'
    frames, extra_wall = [], 0.
    ticks = range(25) if schedule in ('A', 'B') else range(0, 25, int(schedule))
    slots = [(tick, blend, False, 'ordinary') for tick in ticks
             for blend in ((0., .25, .5, .75) if schedule == 'A' and tick < 24 else (0.,))]
    pause_tick = 10 if case == 'windup_pause' else 14 if case == 'recovery_pause' else 12
    if case in ('pause', 'paused_relocation', 'windup_pause', 'recovery_pause'):
        at = next(i for i, slot in enumerate(slots) if slot[0] == pause_tick)
        slots[at:at] = [(pause_tick - 1 if case == 'paused_relocation' else pause_tick, 0., True, 'pause_enter'),
                       (pause_tick - 1 if case == 'paused_relocation' else pause_tick, 0., True, 'pause_repeat')]
    slots.append(slots[-1][:3] + ('repeat_final',))
    try:
        for ordinal, (tick, blend, paused, boundary) in enumerate(slots):
            stream_tick = tick
            snapshot, events = controlled_stream(case, stream_tick, world)
            if case == 'paused_relocation' and boundary == 'pause_repeat':
                # Commit while paused: timestamp and tick stay held; only the
                # exceptional position and relocation sequence change.
                moved = lambda dto: replace(dto, x=dto.x + 64., relocation_seq=1)
                snapshot = replace(snapshot, hero_dtos=tuple(map(moved, snapshot.hero_dtos)),
                    enemy_dtos=tuple(map(moved, snapshot.enemy_dtos)), peasant_dtos=tuple(map(moved, snapshot.peasant_dtos)),
                    guard_dtos=tuple(map(moved, snapshot.guard_dtos)), tax_collector_dto=moved(snapshot.tax_collector_dto))
            display_ms = tick * 50 + blend * 50
            if boundary.startswith('pause'): extra_wall += .1
            initial_multiplier = .5 if clock_mode == 'normal' else 1.
            wall_elapsed = display_ms / 1000 / initial_multiplier
            if case == 'speed_change' and tick >= 12:
                multiplier[0] = 1. if clock_mode == 'normal' else .5
                wall_elapsed = .6 / initial_multiplier + (display_ms - 600) / 1000 / multiplier[0]
            wall[0] = 100. + wall_elapsed + extra_wall
            render_ms = display_ms - (400 if case == 'clock_regression' and tick >= 12 else 0)
            frame = PresentationFrameState(sim_tick_id=tick, sim_blend_fraction=blend, paused=paused,
                render_time_ms=render_ms, presentation_session_id=2 if case == 'session' and tick >= 12 else 1,
                presentation_events=events)
            renderer._frame_tick_id, renderer._frame_blend, renderer._frame_paused = tick, blend, paused
            renderer._render_time_ms, renderer._camera_active_layer = render_ms, int(case == 'layer' and 13 <= tick < 16)
            renderer._frame_visible_rect = (0, 0, -1, -1) if case == 'frustum' and 12 <= tick < 16 else (0, 0, 63, 63)
            feedback = renderer._combat_vfx.feedback
            feedback.update(snapshot, frame, active_layer=renderer._camera_active_layer)
            renderer._sync_inside_building_presentation(snapshot, frame)
            pose.begin(snapshot)
            if backend == 'instanced':
                active = renderer._instanced_unit_renderer.update(snapshot, tick, sim_blend=blend,
                    active_layer=renderer._camera_active_layer, in_view=renderer._entity_in_view, paused=paused,
                    feedback=feedback, render_time_ms=render_ms, inside_presentation=renderer._inside_presentation)
            else:
                active = {'r0_building'}
                renderer._sync_snapshot_heroes(snapshot, active, None)
                renderer._sync_snapshot_enemies(snapshot, world, active)
                renderer._sync_snapshot_peasants(snapshot, active)
                renderer._sync_snapshot_guards(snapshot, active)
                renderer._sync_snapshot_tax_collector(snapshot, active)
                renderer._destroy_removed_entities(active)
            pose.end()
            input_by_id = {dto.entity_id:dto for dto in snapshot.hero_dtos + snapshot.enemy_dtos + snapshot.peasant_dtos + snapshot.guard_dtos}
            if snapshot.tax_collector_dto is not None:
                input_by_id[snapshot.tax_collector_dto.entity_id] = snapshot.tax_collector_dto
            for key, row in pose.rows.items():
                dto = input_by_id[key]
                row['input_target_x'] = dto.target_x
                row['input_windup_target_xy'] = [dto.attack_windup_target_x, dto.attack_windup_target_y]
            instance = renderer._instanced_unit_renderer
            states = instance._unit_anim_state if instance is not None else renderer._unit_anim_state
            frames.append({'frame':ordinal, 'stream_ms':stream_tick * 50, 'sim_tick':tick, 'blend':blend,
                'render_ms':render_ms, 'wall_seconds':wall[0], 'multiplier':multiplier[0], 'paused':paused,
                'boundary':boundary, 'session':frame.presentation_session_id, 'layer':renderer._camera_active_layer,
                'active_ids':sorted(str(v) for v in active), 'actors':list(pose.rows.values()),
                'retained_anim_states':primitive(states), 'inside':renderer._inside_presentation.diagnostics(),
                'inside_outside_cache':primitive(renderer._inside_presentation._outside),
                'inside_entered_cache':primitive(renderer._inside_presentation._entered),
                'feedback':{'last_seq':feedback._last_seq, 'flashes':dict(feedback.flashes),
                    'numbers':[asdict(v) for v in feedback.numbers], 'ghosts':[asdict(v) for v in feedback.ghosts]},
                'body_batch':None if instance is None else {'outside':instance._geom_node_outside.get_instance_count(),
                    'outside_hidden':instance._geom_node_outside.is_hidden(), 'inside':instance._geom_node_inside.get_instance_count(),
                    'inside_hidden':instance._geom_node_inside.is_hidden()},
                'legacy_enabled':{str(k):bool(v.enabled) for k,v in renderer._entities.items()}})
        assert frames[-1]['stream_ms'] == 1200 and frames[-1]['boundary'] == 'repeat_final'
        return {'backend':backend, 'clock':clock_mode, 'case':case, 'schedule':schedule,
                'synthetic':True, 'frame_count':len(frames), 'frames':frames}
    finally:
        pose.close()
        renderer._inside_presentation.destroy()
        renderer._destroy_removed_entities(set())
        assert not renderer._entities and not renderer._unit_anim_state and not renderer._unit_facing_state
        if renderer._instanced_unit_renderer is not None:
            renderer._instanced_unit_renderer.destroy()
            assert not renderer._instanced_unit_renderer._unit_anim_state
            assert not renderer._instanced_unit_renderer._initialized
        (anim.time, anim.get_time_multiplier, anim._live_clock_wall, anim._live_clock_value,
         anim._live_clock_paused, config.DETERMINISTIC_SIM) = prior


def run_controlled(args, manifest, helper, finder):
    import pygame
    pygame.init()
    pygame.display.set_mode((1, 1))  # SDL dummy, never a native/GPU window.
    started, records = time.perf_counter(), []
    jobs = [(backend, clock, 'interior', 'B') for backend in ('instanced', 'legacy')
            for clock in ('deterministic', 'normal', 'fast')]
    jobs += [(backend, clock, case, schedule) for backend in ('instanced', 'legacy')
             for clock in ('deterministic', 'normal', 'fast')
             for case, schedule in ([(c,s) for c in R0_MOTIONS for s in ('A','B','2','4')]
                                    + [(c,'B') for c in R0_RESETS if c != 'interior'])]
    if args.mode == 'validate-controlled':
        jobs = [job for job in jobs if job[2] in ('straight','empty_reuse','interior') and job[3]=='B']
    elif args.controlled_part == 'interior':
        jobs = jobs[:6]
    elif args.controlled_part == 'remainder':
        jobs = jobs[6:]
    with controlled_resources() as (body, atlas, resources):
        for backend, clock, case, schedule in jobs:
            result = controlled_case(backend, clock, case, schedule, body, atlas)
            name = f'{backend}_{clock}_{case}_{schedule}.json'
            helper.write_json(args.out/name, result)
            records.append({'backend':backend, 'clock':clock, 'case':case, 'schedule':schedule,
                            'path':name, 'sha256':hashlib.sha256((args.out/name).read_bytes()).hexdigest(),
                            'frames':result['frame_count']})
            if len(records)%6==0:
                print(json.dumps({'R0_backend':backend, 'clock':clock, 'completed_cases':len(records)}), flush=True)
        helper.write_json(args.out/'result.json', {'case':'R0', 'mode':args.mode, 'part':args.controlled_part, 'records':records,
            'wall_seconds':time.perf_counter()-started, 'native_window_created':False, 'simulation_updates':0,
            'sinks':['Entity/Text resource transforms, overlays and disposal', 'atlas UV/texture resource only',
                     'RAM buffer upload; actual PandaNode batch visibility', 'fixed camera up25deg'],
            'actual_paths':['InstancedUnitRenderer.update', 'legacy inside/five unit sync/removal',
                            'actual clip libraries/resolvers/interpolation/facing/CombatFeedback'],
            'limits':['Synthetic unit pipeline, not whole renderer or GPU/pixel proof.',
                      'No future gait/strike fields fabricated; raw unavailable metrics stay null.',
                      'Reset matrix B only; five motion streams A/B/C/D. Current defects preserved.'],
            'resource_instances':len(resources), 'source':{'loaded_files':finder.loaded,
                'archive_sha256':manifest['arms'][args.arm]['archive_sha256'],
                'manifest_sha256':manifest['_measurement_manifest_sha256']}})
    pygame.quit()


if __name__ == '__main__':
    main()
