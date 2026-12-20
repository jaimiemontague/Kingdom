"""Bounded building occupancy and entry fades, owned solely by presentation."""
from __future__ import annotations
from dataclasses import dataclass
from game.graphics.combat_feedback import visible_at

ENTRY_FADE_MS=180.0
MAX_OCCUPANCY_BADGES=64
MAX_TRACKED_HEROES=2048

@dataclass(frozen=True)
class EntryFade:
    position: tuple[float,float,float]
    opacity: float

class InsideBuildingPresentation:
    def __init__(self):
        self._outside={};self._entered={};self.fades={};self.groups={}
        self._session=None;self._time=-1.;self._badges=[]

    def update(self,snapshot,now_ms,layer,session,entities,selected_id=None):
        if session!=self._session or now_ms<self._time:
            self._outside.clear();self._entered.clear()
        self._session=session;self._time=now_ms;self.fades.clear();self.groups.clear()
        world=getattr(snapshot,'world',None);alive=set()
        for h in getattr(snapshot,'hero_dtos',())[:MAX_TRACKED_HEROES]:
            eid=h.entity_id;alive.add(eid)
            visible=h.is_alive and visible_at(world,h.x,h.y,int(getattr(h,'layer',0)),layer)
            inside=bool(h.is_inside_building)
            if not inside:
                self._entered.pop(eid,None)
                if visible:self._outside[eid]=(float(h.x),float(h.y))
                else:self._outside.pop(eid,None)
                continue
            bid=getattr(h,'inside_building_id',None)
            building=entities.get(bid)
            if not visible or building is None or not getattr(building,'enabled',True):
                self._outside.pop(eid,None);self._entered.pop(eid,None)
                continue
            self.groups.setdefault(bid,[]).append(h)
            if eid not in self._entered:
                previous=self._outside.pop(eid,None)
                self._entered[eid]=(now_ms,self._door_position(building,previous)) if previous else (now_ms-ENTRY_FADE_MS,None)
            start,pos=self._entered[eid]
            age=max(0.,now_ms-start)
            if pos is not None and age<ENTRY_FADE_MS:
                self.fades[eid]=EntryFade(pos,1.-age/ENTRY_FADE_MS)
        for cache in (self._outside,self._entered):
            for eid in tuple(cache):
                if eid not in alive:cache.pop(eid,None)
        self._sync_badges(entities,selected_id)

    @staticmethod
    def _door_position(building,previous):
        from game.graphics.ursina_coords import sim_px_to_world_xz
        from game.graphics.terrain_height import get_terrain_height
        entry = getattr(building, "_ks_entry_xz", None)
        door=getattr(building,'_ks_door_piece',None)
        if entry is not None:
            from ursina import scene, Vec3
            threshold = scene.get_relative_point(building, Vec3(entry[0], 0, entry[1]))
            x, z = float(threshold.x), float(threshold.z)
        elif door is not None:
            from ursina import scene
            p=door.world_position;f=door.forward
            bounds=door.get_tight_bounds(scene)
            if bounds is not None:
                lo,hi=bounds;x=(float(lo.x)+float(hi.x))*.5;z=(float(lo.z)+float(hi.z))*.5
                if abs(f.x)>abs(f.z):x=(float(hi.x) if f.x>0 else float(lo.x))+float(f.x)*.12
                else:z=(float(hi.z) if f.z>0 else float(lo.z))+float(f.z)*.12
            else:
                x=float(p.x)+float(f.x)*.12;z=float(p.z)+float(f.z)*.12
        elif previous is not None:
            # Prefabs without an authored doorway fade at the last exterior point.
            x,z=sim_px_to_world_xz(*previous)
        else:return None
        return (x,get_terrain_height(x,z),z)

    def _sync_badges(self,entities,selected_id):
        from ursina import Text,scene,color
        from game.graphics.ursina_scene_ignore import mark_scene_ignore
        ordered=sorted(self.groups.items(),key=lambda pair:(not any(h.entity_id==selected_id for h in pair[1]),pair[0]))[:MAX_OCCUPANCY_BADGES]
        for index,(bid,heroes) in enumerate(ordered):
            if index>=len(self._badges):
                badge=Text(parent=scene,text='',origin=(0,0),billboard=True,scale=7,enabled=False,add_to_scene_entities=False)
                badge.set_depth_test(False);badge.set_depth_write(False);badge.set_bin('fixed',112);mark_scene_ignore(badge);self._badges.append(badge)
            badge=self._badges[index];building=entities[bid]
            selected=next((h for h in heroes if h.entity_id==selected_id),None)
            text=(f'[ {str(selected.name or "Hero")[:28]} ]  ' if selected else '')+f'{len(heroes)} inside'
            if badge.text!=text:badge.text=text
            badge.color=color.cyan if selected else color.white
            key=(id(building),tuple(building.world_position),tuple(building.world_scale))
            if getattr(badge,'_ks_bounds_key',None)!=key:
                bounds=building.get_tight_bounds(scene);top=float(bounds[1].y) if bounds else float(building.y)+1
                badge.position=(building.world_x,top+.22,building.world_z);badge._ks_bounds_key=key
            badge.enabled=True
        for badge in self._badges[len(ordered):]:badge.enabled=False

    def diagnostics(self):
        return {'tracked':len(self._outside)+len(self._entered),'fades':len(self.fades),'occupied_buildings':len(self.groups),'badge_nodes':len(self._badges),'visible_badges':min(len(self.groups),MAX_OCCUPANCY_BADGES)}

    def destroy(self):
        from ursina import destroy
        for badge in self._badges:destroy(badge)
        self._badges.clear();self._outside.clear();self._entered.clear()
