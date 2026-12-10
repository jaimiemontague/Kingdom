"""Finite W3 movement fixtures with archived-source and runtime-release gates."""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import ExitStack
from fractions import Fraction
import hashlib
import heapq
import importlib.abc
import importlib.util
import json
import math
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import zipfile

DRAFT_ONLY = False
DT = 0.05
TICK_MS = 50
HERO_CLASSES = ('warrior', 'ranger', 'rogue', 'wizard', 'cleric')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')


class FrozenSource(importlib.abc.MetaPathFinder):
    """Complete archived arm; local production imports cannot fall through."""
    def __init__(self, root, selected):
        self.root, self.selected, self.loaded = root, selected, {}
        self.modules = {n[:-3].replace('/', '.'): n for n in selected if not n.endswith('/__init__.py')}
        self.packages = {n[:-12].replace('/', '.'): n for n in selected if n.endswith('/__init__.py')}
        self.namespaces = {'.'.join(n.split('.')[:i]) for n in self.modules for i in range(1, len(n.split('.')))}

    def find_spec(self, fullname, path=None, target=None):
        owner = self
        relative = self.packages.get(fullname, self.modules.get(fullname))
        if relative:
            package = fullname in self.packages
            class Loader(importlib.abc.Loader):
                def create_module(self, spec):
                    return None
                def exec_module(self, module):
                    module.__file__ = str(owner.root / relative)
                    if package:
                        module.__path__ = [str((owner.root / relative).parent)]
                    owner.loaded[relative] = digest(owner.selected[relative])
                    exec(compile(owner.selected[relative], module.__file__, 'exec'), module.__dict__)
            return importlib.util.spec_from_loader(fullname, Loader(), is_package=package)
        if fullname in self.namespaces:
            spec = importlib.util.spec_from_loader(fullname, loader=None, is_package=True)
            spec.submodule_search_locations = [str(self.root / fullname.replace('.', '/'))]
            return spec
        if fullname.split('.')[0] in ('game', 'ai', 'tools', 'config', 'main'):
            raise ModuleNotFoundError('Missing from complete frozen arm: ' + fullname)
        return None


def install_arm(root, manifest, arm):
    assert not any(n.split('.')[0] in ('game', 'ai', 'tools', 'config', 'main') for n in sys.modules)
    entry = manifest['arms'][arm]
    archive = root / entry['archive']
    assert digest(archive.read_bytes()) == entry['archive_sha256']
    with zipfile.ZipFile(archive) as bundle:
        assert set(bundle.namelist()) == set(entry['files']), 'Incomplete/extra source entries'
        selected = {n: bundle.read(n) for n in entry['files']}
    assert {n: digest(b) for n, b in selected.items()} == entry['files']
    # Assets are external to source archives and therefore require their own pins.
    assert manifest.get('asset_hashes'), 'Asset pins required even for headless constructors'
    for name, expected in manifest['asset_hashes'].items():
        assert digest((root / name).read_bytes()) == expected, name
    finder = FrozenSource(root, selected)
    sys.path.insert(0, str(root))
    sys.meta_path.insert(0, finder)
    return finder


def state_name(entity):
    return str(getattr(getattr(entity, 'state', None), 'name', ''))


def sample(entity):
    target = getattr(entity, 'target', None)
    return {
        'xy': [float(entity.x), float(entity.y)], 'kind': type(entity).__name__,
        'class': str(getattr(entity, 'hero_class', '')),
        'alive': bool(getattr(entity, 'is_alive', True)), 'state': state_name(entity),
        'hp': getattr(entity, 'hp', None), 'speed': float(getattr(entity, 'speed', 0)),
        'inside': bool(getattr(entity, 'is_inside_building', False) or getattr(entity, 'is_inside_castle', False)),
        'captured': bool(getattr(entity, 'is_captured', False)), 'layer': int(getattr(entity, 'layer', 0)),
        'relocation_seq': int(getattr(entity, '_relocation_seq', 0)),
        'motion_epoch': getattr(entity, 'motion_epoch', None),
        'target': (target.get('type') if isinstance(target, dict) else
                   getattr(target, 'hero_id', None) or getattr(target, 'entity_id', None)),
        'goal': list(entity.target_position) if getattr(entity,'target_position',None) is not None else None,
        'path': [list(p) for p in getattr(entity, 'path', ())],
        'path_partial': bool(getattr(entity, '_path_partial', False)),
        'path_goal': getattr(entity,'_path_goal',None),
        'path_failed': bool(getattr(entity,'_path_failed',False)),
        'next_replan_ms': int(getattr(entity,'_next_replan_ms',0)),
        'path_commit_until_ms': int(getattr(entity,'_path_commit_until_ms',0)),
        'obstacle_route_present': bool(getattr(entity,'_obstacle_route',None)),
        'attack_seq': int(getattr(entity, 'attack_seq', 0)),
        'windup_seq': int(getattr(entity, 'attack_windup_seq', 0)),
        'windup_deadline_ms': int(getattr(entity, 'attack_windup_resolve_ms', 0)),
    }


def roster(sim):
    from game.sim.relocation import unit_roster
    pairs = list(unit_roster(sim))
    assert len({key for key, _ in pairs}) == len(pairs), 'Duplicate live identity key'
    return dict(pairs)


def classify(before, after, marked_transfer=False):
    for key in ('inside', 'captured', 'layer', 'relocation_seq', 'motion_epoch'):
        if before[key] != after[key]:
            return 'transfer'
    if marked_transfer:
        return 'transfer'
    if not before['alive'] or not after['alive']:
        return 'dead'
    if before['inside'] or before['captured']:
        return 'interior_or_captured'
    if before['windup_seq'] or after['windup_seq'] or after['state'] in ('ATTACKING', 'FIGHTING'):
        return 'attack'
    moving = bool(after['goal'] or after['path'] or after['state'] in
                  ('MOVING', 'CHASING', 'RETREATING', 'MOVING_TO_GUILD', 'RETURNING'))
    return 'movement_intent' if moving else 'idle'


class MotionObserver:
    """Finite code-object profile taps observe imported aliases without replaying calls.

    This instrumented fixed-step probe is never timing evidence. Neutrality and
    transition controls must validate the observer before any metrics are eligible.
    """
    def __init__(self, sim):
        self.sim, self.rows, self.plans, self.pushes = sim, [], [], []; self.separation_phases = []
        self.transfers, self._frames, self._objects = [], {}, {}
        self._pending_marks, self._unknown = set(), set()
        self._sep, self._recovery, self._last = {}, {}, {}
        self._recovering, self._in_step = 0, False
        self.hook_counts = defaultdict(int)
        self.transfer_hook_coverage = 'IMPLEMENTED_STATIC_ONLY: transition controls and neutrality unvalidated'
        self.coverage_validated = False
    def identity(self, entity):
        address = id(entity)  # Internal lookup only; never serialized or used by simulation.
        if address not in self._objects:
            self._objects[address] = (entity, len(self._objects)+1)
        assert self._objects[address][0] is entity
        return self._objects[address][1]
    def actor_key(self, entity):
        for key, current in roster(self.sim).items():
            if current is entity:
                return key
        return 'detached:'+str(getattr(entity, 'hero_id', None) or getattr(entity, 'entity_id', None) or type(entity).__name__)

    @staticmethod
    def fingerprint(entity, include_position=True):
        # Reference identity detects switching buildings/capture records even if flags agree.
        state = (bool(getattr(entity,'is_inside_building',False)),
                 bool(getattr(entity,'is_inside_castle',False)),
                 id(getattr(entity,'inside_building',None)),
                 bool(getattr(entity,'is_captured',False)), id(getattr(entity,'capture_state',None)),
                 int(getattr(entity,'layer',0)), getattr(entity,'underground_area_id',None),
                 int(getattr(entity,'_relocation_seq',0)),
                 bool(getattr(entity,'_pending_exit_detached',False)))
        return state + ((entity.x,entity.y) if include_position else ())

    @staticmethod
    def add_vector(table, key, delta):
        prior = table.setdefault(key,[0.0,0.0])
        prior[0] += delta[0]
        prior[1] += delta[1]

    def mark_transfer(self, label, entity, before):
        incarnation = self.identity(entity)
        after = sample(entity)
        delta = [after['xy'][i]-before['xy'][i] for i in (0,1)]
        self._pending_marks.add(incarnation)
        self.transfers.append({'time_ms':int(self.sim._sim_now_ms), 'id':self.actor_key(entity),
                               'incarnation':incarnation, 'boundary':label, 'during_update':self._in_step,
                               'recovery':bool(self._recovering), 'before':before,'after':after,'delta':delta})
        if label == 'relocate_entity' and self._recovering:
            self.add_vector(self._recovery,incarnation,delta)

    def __enter__(self):
        from game.systems import navigation as nav
        from game.systems import pathfinding as paths
        from game.sim import separation, relocation
        from game.entities.hero_rest import HeroRestMixin
        from game.entities.hero import Hero
        from game.entities.peasant import Peasant
        self._previous_profile = sys.getprofile()
        assert self._previous_profile is None, 'Do not replace another profiler'
        transfers = [getattr(HeroRestMixin,n) for n in ('start_resting_at_building','enter_building_briefly',
                      'pop_out_of_building','detach_destroyed_exit')]
        transfers += [getattr(Hero,n) for n in ('begin_capture','release_capture','begin_descent','begin_ascent')]
        transfers += [Peasant.update, Peasant._leave_castle, relocation.relocate_entity, nav.commit_spawn_position]
        self._codes = {fn.__code__:('transfer',fn.__name__) for fn in transfers}
        for fn,kind in ((separation._recover_trapped,'recovery'),(separation.apply_entity_separation,'separation'),
                        (separation._legal_push,'push'),(nav.compute_path_worldpoints,'plan'),
                        (paths.find_path,'path'),(paths._find_path_legacy,'legacy_path'),
                        (paths.find_path_to_any,'path_any'),(nav.repair_exterior_destination,'approach_query'),
                        (nav.exterior_destination_for,'approach_cache')):
            self._codes[fn.__code__] = kind,fn.__name__
        self._budget = nav.get_pathfinding_budget()
        for entity in roster(self.sim).values():
            self.identity(entity)
        sys.setprofile(self._profile)
        return self

    def _profile(self, frame, event, result):
        if event not in ('call','return') or frame.f_code not in self._codes:
            return
        kind,label = self._codes[frame.f_code]
        local = frame.f_locals
        if event == 'call':
            self.hook_counts[label] += 1
            record = {'kind':kind,'label':label,'parent':frame.f_back,'children':[]}
            if kind == 'transfer':
                entity = local.get('entity',local.get('self'))
                record.update(entity=entity,before=sample(entity),
                              fingerprint=self.fingerprint(entity,include_position=label!='update'))
            elif kind == 'recovery':
                if local['sim'] is not self.sim:
                    return
                self._recovering += 1
            elif kind == 'separation':
                if local['sim'] is not self.sim:
                    return
                record['positions'] = {self.identity(e):(e,[e.x,e.y]) for e in roster(self.sim).values()}
                record['push_start'] = len(self.pushes)
                record['recovery_before'] = {k:list(v) for k,v in self._recovery.items()}
                _retain_separation_entry(self, record, local)
            elif kind == 'push':
                entity = local['entity']
                caller = frame.f_back.f_locals
                peers = []
                if 'initial_positions' in caller and 'i' in caller:
                    points,actors,i = caller['initial_positions'],caller['alive'],caller['i']
                    peers = [self.identity(actors[j]) for j in caller['neighbours'] if j!=i
                             and int(getattr(actors[j],'layer',0))==int(getattr(entity,'layer',0))
                             and sum((points[i][axis]-points[j][axis])**2 for axis in (0,1))<=1e-12]
                record.update(entity=entity,requested=[local['dx'],local['dy']],coincidence_peers=peers,start_xy=[entity.x,entity.y])
            elif kind in ('plan','path','path_any','approach_query','approach_cache'):
                actor = None
                parent = frame.f_back
                for _ in range(8):
                    if parent is None:
                        break
                    candidate = parent.f_locals.get('entity',parent.f_locals.get('self'))
                    if candidate is not None and hasattr(candidate,'x') and hasattr(candidate,'y'):
                        actor = candidate
                        break
                    parent = parent.f_back
                record.update(actor=actor,expansions_before=self._budget._frame_expansions)
                if kind == 'plan':
                    record['requested_goal'] = [local['goal_x'],local['goal_y']]
            self._frames[frame] = record
            return
        record = self._frames.pop(frame,None)
        if record is None:
            return
        if kind == 'transfer':
            entity = record['entity']
            if record['fingerprint'] != self.fingerprint(entity,include_position=label!='update'):
                self.mark_transfer(label,entity,record['before'])
        elif kind == 'recovery':
            self._recovering -= 1
        elif kind == 'push':
            self.pushes.append({'time_ms':int(self.sim._sim_now_ms),'incarnation':self.identity(record['entity']),
                                'requested':record['requested'],'accepted':list(result),
                                'coincidence_peers':record['coincidence_peers'],'commit_verified':False,'call_start_xy':record['start_xy'],'endpoint_commit_verified':False,'attempt_index':len(self.pushes)})
        elif kind == 'separation':
            pushes = self.pushes[record['push_start']:]
            expected = {}
            for push in pushes:
                self.add_vector(expected,push['incarnation'],push['accepted'])
            for incarnation,(entity,start) in record['positions'].items():
                recovered = [self._recovery.get(incarnation,[0,0])[i]-record['recovery_before'].get(incarnation,[0,0])[i] for i in (0,1)]
                ordinary = [entity.x-start[0]-recovered[0],entity.y-start[1]-recovered[1]]
                accepted = expected.get(incarnation,[0,0])
                verified = all(abs(ordinary[i]-accepted[i])<=1e-6 for i in (0,1))
                if not verified:
                    self._unknown.add(incarnation)
                self.add_vector(self._sep,incarnation,ordinary)
                for push in pushes:
                    if push['incarnation']==incarnation:
                        push['commit_verified'] = verified
            _retain_separation_return(self, record, local, pushes)
        elif kind in ('legacy_path','path','path_any'):
            observed = self._path_result(kind,local,result,record['children'])
            parent = record['parent']
            if parent in self._frames:
                self._frames[parent]['children'].append(observed)
            elif kind in ('path','path_any'):
                self.plans.append({'time_ms':int(self.sim._sim_now_ms), 'query_boundary':label,
                                   'actor':self.actor_key(record['actor']) if record.get('actor') is not None else None,
                                   **observed,'path_grid':[list(p) for p in result[0]] if isinstance(result,tuple) else None,
                                   'budget_charge_observed':False,'static_boundary_observed':True})
        elif kind in ('approach_query','approach_cache'):
            child = record['children'][-1] if record['children'] else {}
            if kind=='approach_query':
                outcome = ('full' if result is not None else 'failed' if 'path' in local else
                           'deferred' if 'budget' in local and 'remaining' not in local else 'invalid_input')
                details = {**child,'outcome':outcome,'approach_cache':'not_applicable',
                           'approach_search_attempted':'path' in local}
            else:
                details = ({**child,'approach_cache':'miss'} if 'point' in local else
                           {'outcome':'full' if result is not None else 'retry_throttled',
                            'approach_cache':'bypass_no_world' if local['world'] is None else 'hit_point' if result is not None else 'hit_pending'})
            details.update(query_boundary=label,returned_destination=result,
                           expansions=self._budget._frame_expansions-record['expansions_before'])
            parent=record['parent']
            if parent in self._frames:
                self._frames[parent]['children'].append(details)
            else:
                self.plans.append({'time_ms':int(self.sim._sim_now_ms),
                                   'actor':self.actor_key(record['actor']) if record['actor'] is not None else None,
                                   **details,'static_boundary_observed':True})
        elif kind == 'plan':
            child = record['children'][-1] if record['children'] else None
            details = child or {'outcome':'unresolved','cache_status':'unresolved'}
            if result is None:
                details = {'outcome':'deferred','cache_status':'not_queried'}
            self.plans.append({'time_ms':int(self.sim._sim_now_ms),
                               'actor':self.actor_key(record['actor']) if record['actor'] is not None else None,
                               'incarnation':self.identity(record['actor']) if record['actor'] is not None else None,
                               **details, 'expansions':self._budget._frame_expansions-record['expansions_before'],
                               'path':None if result is None else [list(p) for p in result],
                               'path_length_px':None if result is None else sum(math.dist(a,b) for a,b in zip(result,result[1:])),
                               'start_world':[local['start_x'],local['start_y']],
                               'requested_goal':record['requested_goal'],
                               'allow_partial':bool(local['allow_partial']), 'static_boundary_observed':True})

    @staticmethod
    def _path_result(kind, local, result, children):
        if not isinstance(result,tuple) or len(result)!=2:
            return {'outcome':'unresolved','cache_status':'unresolved'}
        path,spent = result
        if kind == 'path':
            # Wrapper recovery is a separate successful destination repair, not a partial route.
            selected = children[-1] if children else {'outcome':'unresolved','cache_status':'unresolved'}
            return {**selected,'query_expansions':spent,'destination_repaired':'recovery' in local,
                    'requested_goal_tile':local['goal']}
        if kind == 'path_any':
            return {'outcome':'full' if path and path[-1] in local.get('targets',()) else 'failed' if not path else 'unresolved',
                    'cache_status':'not_applicable','effective_goal_tile':path[-1] if path else None,
                    'query_expansions':spent}
        cache_hit = local.get('cached') is not None and local.get('valid') is True and 'expansions' not in local
        outcome = ('failed' if not path else 'full' if path[-1]==local['goal'] else
                   'partial' if local.get('partial_on_limit') and local.get('best_prefix') is not None
                   and spent>=int(local['max_expansions']) else 'unresolved')
        return {'outcome':outcome,'cache_status':'hit' if cache_hit else 'miss' if 'cache_key' in local else 'not_queried',
                'effective_goal_tile':local['goal'],'query_expansions':spent}

    def step(self, advance):
        # Pending marks from commands between updates remain until this publication.
        self._sep, self._recovery, self._unknown = {}, {}, set()
        previous = roster(self.sim)
        before = {k: sample(e) for k, e in previous.items()}
        for entity in previous.values():
            incarnation = self.identity(entity)
            if incarnation in self._last and self._last[incarnation] != self.fingerprint(entity):
                if incarnation not in self._pending_marks:
                    self._unknown.add(incarnation)
        start_ms = int(self.sim._sim_now_ms)
        self._in_step = True
        try:
            advance()  # Full GameEngine.update including its event-bus finalization.
        finally:
            self._in_step = False
        end_ms = int(self.sim._sim_now_ms)
        current = roster(self.sim)
        for key, entity in current.items():
            incarnation = self.identity(entity)
            if key not in before or previous[key] is not entity:
                self.rows.append({'time_ms':end_ms,'id':key,'incarnation':incarnation,
                                  'category':'spawn_or_reuse','after':sample(entity)})
                continue
            after = sample(entity)
            category = classify(before[key], after, incarnation in self._pending_marks)
            if incarnation in self._unknown:
                category = 'unknown_transfer_or_attribution'
            total = [after['xy'][i]-before[key]['xy'][i] for i in (0, 1)]
            separation = self._sep.get(incarnation, [0.0, 0.0])
            own = None if category in ('transfer','unknown_transfer_or_attribution') else [total[i]-separation[i] for i in (0, 1)]
            self.rows.append({'time_ms':end_ms,'dt_ms':end_ms-start_ms,'id':key,'incarnation':incarnation,
                              'category': category, 'before': before[key], 'after': after,
                              'total_delta': total, 'separation_delta': separation,
                              'recovery_delta':self._recovery.get(incarnation,[0.0,0.0]),
                              'own_delta_provisional': own,
                              'own_motion_eligible':bool(self.coverage_validated and own is not None and end_ms-start_ms==TICK_MS),
                              'transfer_coverage_validated':self.coverage_validated})
        for key,entity in previous.items():
            if key not in current or current[key] is not entity:
                self.rows.append({'time_ms':end_ms,'id':key,'incarnation':self.identity(entity),'category':'removed',
                                  'before':before[key],'terminal':sample(entity)})
        self._last = {self.identity(e):self.fingerprint(e) for e in current.values()}
        self._pending_marks.clear()

    def __exit__(self, *exc):
        sys.setprofile(self._previous_profile)
        self._frames.clear()


class FlatGrid:
    width = height = 32
    def __init__(self, tile_size):
        self.tile_size = tile_size
    def world_to_grid(self, x, y):
        return int(x // self.tile_size), int(y // self.tile_size)
    def is_walkable(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height


def independent_segment_cells(start, end, tile_size):
    """Exact rational grid-boundary subdivision; no production geometry helpers.

    Interior corner crossings include both orthogonal cells. Endpoints use their
    half-open containing tiles. Along an exact grid edge only that half-open side
    is occupied, matching the declared point-agent contract, not a body radius.
    """
    if not all(math.isfinite(v) for v in (*start,*end)):
        return None
    a = tuple(Fraction(v)/tile_size for v in start)
    b = tuple(Fraction(v)/tile_size for v in end)
    cuts = {Fraction(0),Fraction(1)}
    for axis in (0,1):
        low,high = sorted((a[axis],b[axis]))
        if math.floor(high)-math.floor(low)>128:
            return None  # Explicit finite probe bound, not a physics result.
        if b[axis]!=a[axis]:
            for boundary in range(math.floor(low),math.floor(high)+2):
                at = (Fraction(boundary)-a[axis])/(b[axis]-a[axis])
                if 0<at<1:
                    cuts.add(at)
    points = sorted(cuts)
    cells = {(math.floor(a[0]),math.floor(a[1])),(math.floor(b[0]),math.floor(b[1]))}
    if all(v.denominator==1 for v in a) and all(b[i]<a[i] for i in (0,1)):
        cells.update((int(a[0])-dx,int(a[1])-dy) for dx in (0,1) for dy in (0,1))
    for left,right in zip(points,points[1:]):
        mid = (left+right)/2
        p = tuple(a[i]+mid*(b[i]-a[i]) for i in (0,1))
        cells.add((math.floor(p[0]),math.floor(p[1])))
    for at in points[1:-1]:
        p = tuple(a[i]+at*(b[i]-a[i]) for i in (0,1))
        if all(v.denominator==1 for v in p) and all(a[i]!=b[i] for i in (0,1)):
            cells.update((int(p[0])-dx,int(p[1])-dy) for dx in (0,1) for dy in (0,1))
    return sorted(cells)


def independent_segment(world, buildings, start, end, tile_size):
    cells = independent_segment_cells(start,end,tile_size)
    if cells is None:
        return {'legal':None,'reason':'nonfinite_or_over_probe_bound','cells':None}
    blocked = {(int(b.grid_x)+x,int(b.grid_y)+y) for b in buildings
               for x in range(int(b.size[0])) for y in range(int(b.size[1]))}
    illegal = [cell for cell in cells if not (0<=cell[0]<world.width and 0<=cell[1]<world.height)
               or cell in blocked or not world.is_walkable(*cell)]
    return {'legal':not illegal,'cells':[list(c) for c in cells],'illegal_cells':[list(c) for c in illegal]}


def compare_neutrality_traces(observed, control):
    """Compare QA-owned full state/event streams, never the motion observer itself.

    This does not supply or certify a full-state serializer. Both fresh processes
    must use the same independently reviewed serializer; omissions cannot pass as
    equality. Missing serialization coverage is a release blocker.
    """
    required = {'actors','buildings','world','economy','systems','ai','rng',
                'navigation_budget_cache','pending_events','delivered_events'}
    for trace in (observed,control):
        assert trace['comparison_ready'] is True and not trace['coverage_faults']
        assert required <= set(trace['validated_serializer_coverage'])
        assert trace['serializer_review_receipt'], 'QA serializer coverage must be independently approved'
        assert trace['case']=='M2-seed3' and len(trace['steps'])==1200
        previous_ms=trace['initial']['sim_ms']
        for step in trace['steps']:
            assert not step.get('coverage_faults')
            assert step['sim_ms']-previous_ms==50,'Neutrality requires real completed50ms intervals'
            previous_ms=step['sim_ms']
    provenance = ('archive_sha256','fixture_sha256','serializer_sha256','configuration','environment',
                  'field_contract_sha256','serializer_review_receipt_sha256')
    assert all(observed[key]==control[key] for key in provenance), 'Neutrality arms differ beyond observer presence'
    assert observed['motion_observer_enabled'] is True and control['motion_observer_enabled'] is False
    if observed['initial']!=control['initial']:
        return {'equal':False,'first_differing_update':0,'compared_updates':0,'reason':'initial_state_differs'}
    for index,(left,right) in enumerate(zip(observed['steps'],control['steps'])):
        if left != right:
            return {'equal':False,'first_differing_update':index+1,'compared_updates':index+1}
    return {'equal':True,'compared_updates':1200,'scope':'QA-certified full serialized simulation/event stream'}


def independent_route_length(world, buildings, start, goal, tile_size):
    """Small exact Dijkstra oracle, independent of the production heuristic/cache."""
    blocked = {(b.grid_x+x, b.grid_y+y) for b in buildings
               for x in range(int(b.size[0])) for y in range(int(b.size[1]))}
    legal = lambda p: world.is_walkable(*p) and p not in blocked
    if not legal(start) or not legal(goal):
        return None
    distances, queue = {start: 0.0}, [(0.0, start)]
    while queue:
        cost, point = heapq.heappop(queue)
        if cost != distances[point]:
            continue
        if point == goal:
            return cost * tile_size
        x, y = point
        for dx, dy in ((-1,0),(0,-1),(0,1),(1,0),(-1,-1),(-1,1),(1,-1),(1,1)):
            nxt = x+dx, y+dy
            if not legal(nxt) or (dx and dy and (not legal((x+dx,y)) or not legal((x,y+dy)))):
                continue
            candidate = cost + math.hypot(dx, dy)
            if candidate < distances.get(nxt, math.inf):
                distances[nxt] = candidate
                heapq.heappush(queue, (candidate, nxt))
    return None


def build_route_case(kind, layout):
    from config import TILE_SIZE
    from game.entities import Building, Castle, Hero, Guard, TaxCollector, CollectorState
    from game.entities.enemy import Goblin
    start_tile, goal_tile = ((4,8),(20,8)) if layout == 'cardinal' else ((4,4),(20,20))
    point = lambda t: ((t[0]+.5)*TILE_SIZE, (t[1]+.5)*TILE_SIZE)
    world, buildings = FlatGrid(TILE_SIZE), []
    if layout == 'detour':
        obstacle = Building(11, 10, 'temple')
        obstacle.size = (3,3)
        buildings.append(obstacle)
    economy = SimpleNamespace(player_gold=0, total_tax_collected=0)
    if kind == 'goblin':
        target = Hero(*point(goal_tile), 'warrior', hero_id='wk155-route-target')
        actor = Goblin(*point(start_tile))
        actor.target = target
        advance = lambda: actor.update(DT, [target], [], buildings, guards=[], world=world)
        arrived = lambda: actor.distance_to(target.x, target.y) <= actor.attack_range
        read_goal = lambda: point(goal_tile)
    else:
        home = Castle(*goal_tile)
        home.is_constructed = True
        buildings.append(home)
        if kind == 'guard':
            actor = Guard(*point(start_tile), home_building=home)
            advance = lambda: actor.update(DT, [], world=world, buildings=buildings)
            read_goal = lambda: None if getattr(actor,'_home_navigation_blocked',True) else (actor.home_x,actor.home_y)
            arrived = lambda: state_name(actor) == 'IDLE' and actor.distance_to(actor.home_x, actor.home_y) <= 2*TILE_SIZE
        else:
            actor = TaxCollector(home)
            actor.x, actor.y = point(start_tile)
            actor._needs_departure_repair = False
            actor.state, actor.carried_gold = CollectorState.RETURNING, 25
            def read_collector_goal():
                # WK155 R3 (05): collector _path_goal is now the tile-keyed
                # stable goal (gx, gy), not pixels. Normalize to the tile's
                # world center so the independent oracle keeps exact tiles.
                goal_tile = getattr(actor,'_path_goal',None)
                return None if goal_tile is None else point(tuple(goal_tile))
            read_goal = read_collector_goal
            advance = lambda: actor.update(DT, buildings, economy, world=world)
            arrived = lambda: economy.total_tax_collected == 25 and actor.carried_gold == 0
    return world, buildings, actor, read_goal, advance, arrived


def run_route_case(kind, layout, *, max_steps=1200):
    from config import TILE_SIZE
    from game.sim import timebase
    from game.systems import navigation as nav
    timebase.set_sim_now_ms(0)
    world, buildings, actor, read_goal, advance, arrived = build_route_case(kind, layout)
    rows, reached = [], False
    goal = route_length = deadline_ms = None
    initial_tile = world.world_to_grid(actor.x,actor.y)
    fixture_sim = SimpleNamespace(world=world,buildings=buildings,heroes=[],enemies=[],guards=[],peasants=[],
                                  quest_givers=[],tax_collector=None,_sim_now_ms=0)
    if kind=='goblin':
        fixture_sim.enemies=[actor]
    elif kind=='guard':
        fixture_sim.guards=[actor]
    else:
        fixture_sim.tax_collector=actor
    observer = MotionObserver(fixture_sim)
    try:
        with observer:
            for index in range(max_steps):
                before = sample(actor)
                def tick():
                    fixture_sim._sim_now_ms=(index+1)*TICK_MS
                    timebase.set_sim_now_ms(fixture_sim._sim_now_ms)
                    nav.get_pathfinding_budget().begin_frame()
                    advance()
                observer.step(tick)
                after = sample(actor)
                if index==0:
                    # Read the first actual producer result, never prewarm its query/cache.
                    goal = read_goal()
                    if goal is None:
                        raise RuntimeError('First real producer update supplied no usable goal')
                    route_length = independent_route_length(world,buildings,initial_tile,world.world_to_grid(*goal),TILE_SIZE)
                    if route_length is None:
                        raise RuntimeError('Actual producer goal is independently unreachable')
                    deadline_ms=round(max(5.0,2*route_length/actor.speed+1.0)*1000)
                    assert deadline_ms<=60000
                rows.append({'time_ms':(index+1)*TICK_MS,'before':before,'after':after,
                             'production_segment_legal':nav.is_legal_motion_segment(world,buildings,before['xy'],after['xy']),
                             'independent_segment':independent_segment(world,buildings,before['xy'],after['xy'],TILE_SIZE),
                             'plans':nav.get_pathfinding_budget()._frame_plans,
                             'expansions':nav.get_pathfinding_budget()._frame_expansions})
                if arrived():
                    reached = True
                    break
    finally:
        timebase.set_sim_now_ms(None)
    return {'case': f'M1-{kind}-{layout}', 'goal': goal, 'independent_route_length_px': route_length,
            'repair_arrival_budget_ms': deadline_ms, 'arrived': reached, 'samples': rows,
            'arrived_within_repair_budget':bool(reached and len(rows)*TICK_MS<=deadline_ms),
            'actual_elapsed_ms':len(rows)*TICK_MS,'arrival_ms':len(rows)*TICK_MS if reached else None,
            'requested_steps':max_steps,'censoring':None if reached else 'step_cap',
            'actual_distance_px':sum(math.dist(r['before']['xy'],r['after']['xy']) for r in rows),
            'goal_distance_reduction_px':math.dist(rows[0]['before']['xy'],goal)-math.dist(rows[-1]['after']['xy'],goal),
            'plan_queries':observer.plans,'motion_samples':observer.rows,'transfers':observer.transfers,'separation_phases':observer.separation_phases,
            'limits': ['Independent rational segment oracle is implemented but unvalidated against the declared controls.',
                       'Guard baseline may fail arrival; budget comes from legal route/speed, not observed arrival.']}


def build_mixed_fixture(engine):
    """Draft exact M2 setup; constructor/legal placement review required before use."""
    from config import TILE_SIZE
    from game.entities import Hero, Guard, Peasant, TaxCollector, CollectorState
    from game.entities.builder_peasant import BuilderPeasant, BuilderPeasantPhase
    from game.entities.neutral_buildings import Farm
    from game.world import TileType
    from game.systems.navigation import is_legal_motion_segment
    castle = next(b for b in engine.buildings if str(getattr(b.building_type,'value',b.building_type)) == 'castle')
    cx, cy = castle.grid_x, castle.grid_y
    world = engine.world
    engine.sim.remove_trees_in_footprint(cx-32, cy-32, 64, 64)
    for y in range(cy-32, cy+32):
        for x in range(cx-32, cx+32):
            assert 0 <= x < world.width and 0 <= y < world.height
            world.set_tile(x, y, TileType.GRASS)
    buildings, homes = [castle], {}
    for i, kind in enumerate(HERO_CLASSES):
        key = 'temple' if kind == 'cleric' else kind+'_guild'
        home = engine.building_factory.create(key, cx-15+i*7, cy+12)
        assert home is not None, key
        home.is_constructed = home.construction_started = True
        homes[kind] = home
        buildings.append(home)
    market = engine.building_factory.create('marketplace', cx-8, cy-10)
    assert market is not None
    market.is_constructed = market.construction_started = True
    farm = Farm(cx+6, cy-10, is_constructed=True)
    buildings += [market, farm]
    engine.buildings = buildings
    point = lambda dx,dy: ((cx+dx+.5)*TILE_SIZE,(cy+dy+.5)*TILE_SIZE)
    def legal(actor):
        assert is_legal_motion_segment(world, buildings, (actor.x,actor.y), (actor.x,actor.y))
        return actor
    engine.heroes = []
    for i, kind in enumerate(HERO_CLASSES):
        for j in range(4):
            hero = Hero(*point(-8+i*4,5+j), hero_class=kind, hero_id=f'wk155-{kind}-{j}')
            hero.home_building, hero.gold = homes[kind], 200
            hero.set_event_bus(engine.event_bus)
            engine.heroes.append(legal(hero))
    engine.guards = [legal(Guard(*point(x,0),home_building=castle)) for x in (-3,5)]
    engine.peasants = [legal(Peasant(*point(x,3))) for x in (-5,7)]
    builder = BuilderPeasant(*point(-6,5),castle=castle,target_building=farm)
    builder.phase = BuilderPeasantPhase.RETURN_TO_CASTLE
    engine.peasants.append(legal(builder))
    collector = TaxCollector(castle)
    collector.x, collector.y = point(10,0)
    collector.state, collector.carried_gold = CollectorState.RETURNING, 25
    collector._needs_departure_repair = False
    engine.sim.tax_collector = legal(collector)
    engine.enemies, engine.sim.pois, engine.sim.quest_givers = [], [], []
    # WK160/W8: the live spawner gained keyword arguments (alive_enemies, ...);
    # the fixture stub stays a no-op for any signature extension.
    engine.sim.spawner.spawn = lambda _dt, *, buildings=None, **_kw: []
    engine.sim.lair_system.lairs = []
    engine.sim.lair_system.spawn_enemies = lambda _dt, _buildings: []
    engine.sim.wave_event_system.update = lambda _ctx, _dt: None
    # Existing finite-fixture holds preserve neutral tax ticking and builder cleanup.
    engine.sim._worker_scale_shot_hold = True
    neutral = engine.sim.neutral_building_system
    neutral._spawn_timer = 0.0
    neutral.spawn_interval_sec = 61.0
    assert neutral._pending_plot is None
    assert all(b.is_constructed for b in buildings)
    world.flatten_building_footprints(buildings)
    return {'castle_grid': [cx,cy], 'interventions': ['64x64 grass patch/tree removal', 'declared initial rosters',
             'routine enemy spawn producers disabled once','existing worker refill hold',
             'neutral auto-plot timer61s beyond the60s fixture; tax/cleanup retained','no health protection/refill'],
            'buildings': [{'type': str(getattr(b.building_type,'value',b.building_type)),
                           'grid': [b.grid_x,b.grid_y], 'size': list(b.size)} for b in buildings]}


class M2CoverageFault(RuntimeError):
    """The declared independent state coverage failed; never continue as a pass."""


def sample_independent_state(engine, sink, observer):
    """Suspend only our observer while the approved read-only oracle serializes.

    GameEngine.update, its final flush, and between-update fixture producers run
    outside this seam. Keep the exact saved callback, including on exceptions.
    """
    if observer is None:
        return sink(engine)
    previous = sys.getprofile()
    assert (getattr(previous,'__self__',None) is observer
            and getattr(previous,'__func__',None) is MotionObserver._profile), 'Unexpected active profiler'
    assert not observer._in_step, 'Independent serialization must follow the complete update'
    sys.setprofile(None)
    try:
        return sink(engine)
    finally:
        sys.setprofile(previous)


def record_m2_progress(directory, phase, engine, sink, completed, requested, error=None):
    """At most initial+12 checkpoints+terminal; checkpoint states are diagnostics.

    Every update still receives the full independent snapshot in memory. These
    small durable checkpoints cannot substitute for the final1200-step trace.
    """
    if directory is None:
        return
    directory = Path(directory)
    initial = getattr(sink,'initial',None)
    steps = getattr(sink,'steps',())
    faults = list(getattr(sink,'faults',()))
    row = {'phase':phase,'completed_positive_updates':completed,'sim_ms':engine.sim._sim_now_ms,
           'initial_sim_ms':initial['sim_ms'] if initial is not None else None,
           'snapshot_count':len(steps),'requested_positive_updates':requested,'coverage_faults':faults,
           'error':error,'full_trace_durable':False,'acceptance':None}
    # Last checkpoint may precede a hard-killed process. Never infer later updates.
    latest = {'progress':row,'snapshot_index':len(steps),
              'snapshot':steps[-1] if steps else initial,'diagnostic_checkpoint_only':True}
    temporary = directory/'progress_latest_snapshot.tmp'
    temporary.write_text(json.dumps(latest,separators=(',',':'),allow_nan=False)+'\n',encoding='utf-8')
    temporary.replace(directory/'progress_latest_snapshot.json')
    if initial is not None and not (directory/'progress_initial_state.json').exists():
        (directory/'progress_initial_state.json').write_text(
            json.dumps(initial,separators=(',',':'),allow_nan=False)+'\n',encoding='utf-8')
    with (directory/'progress.jsonl').open('a',encoding='utf-8') as stream:
        stream.write(json.dumps(row,separators=(',',':'),allow_nan=False)+'\n')
        stream.flush()
    print(json.dumps({'M2_progress':row},separators=(',',':'),allow_nan=False),flush=True)
    if phase=='failed':
        partial={'purpose':'failed_partial_state_only','progress':row,'initial':initial,'steps':steps,
                 'coverage_faults':faults,'comparison_ready':False,'acceptance':None}
        encoded=json.dumps(partial,separators=(',',':'),allow_nan=False).encode('utf-8')
        if len(encoded)<=128*1024*1024:
            (directory/'partial_neutrality_trace.json').write_bytes(encoded)
        else:
            write_json(directory/'partial_trace_not_written.json',
                       {'reason':'declared128MiB bound exceeded','bytes':len(encoded),'acceptance':None})


def run_mixed(seed, *, observed=True, independent_trace_sink=None, max_steps=1200, progress_dir=None):
    from ai.basic_ai import BasicAI
    from game.engine import GameEngine
    from game.entities.enemy import Goblin, Spider, SkeletonArcher
    from game.sim.timebase import set_time_multiplier
    from game.systems.navigation import is_legal_motion_segment
    from config import TILE_SIZE
    engine = GameEngine(headless=True)
    engine.ai_controller = BasicAI(llm_brain=None)
    set_time_multiplier(1.0)
    fixture = build_mixed_fixture(engine)
    initial = {k: sample(e) for k,e in roster(engine.sim).items()}
    cx,cy = fixture['castle_grid']
    trace = []
    completed = 0
    start_ms = engine.sim._sim_now_ms
    observer = None
    try:
        with ExitStack() as stack:
            # Independent QA tap must attach before the first update, in BOTH arms.
            if independent_trace_sink is not None:
                stack.enter_context(independent_trace_sink.attach(engine))
            record_m2_progress(progress_dir,'initial',engine,independent_trace_sink,completed,max_steps)
            if independent_trace_sink is not None and independent_trace_sink.faults:
                raise M2CoverageFault('Independent initial-state coverage failed before update1')
            observer=stack.enter_context(MotionObserver(engine.sim)) if observed else None
            for index in range(max_steps):
                if index == 200:
                    kinds = [Goblin]*6+[Spider]*4+[SkeletonArcher]*2
                    for j, cls in enumerate(kinds):
                        actor = cls((cx-10+(j%6)*4+.5)*TILE_SIZE,(cy-4-(j//6)*2+.5)*TILE_SIZE)
                        assert is_legal_motion_segment(engine.world,engine.buildings,(actor.x,actor.y),(actor.x,actor.y))
                        engine.enemies.append(actor)
                prior = engine.sim._sim_now_ms
                if observer is not None:
                    observer.step(lambda: engine.update(DT))
                else:
                    engine.update(DT)
                delta = engine.sim._sim_now_ms-prior
                if delta == TICK_MS:
                    completed += 1
                if independent_trace_sink is not None:
                    trace.append(sample_independent_state(engine,independent_trace_sink,observer))
                    if independent_trace_sink.faults:
                        raise M2CoverageFault(f'Independent state coverage failed after completed update{completed}')
                if delta == 0:
                    break  # Terminal/pause is reported; never fabricate1200 successful updates.
                if delta != TICK_MS:
                    raise RuntimeError(f'Expected one actual50ms update, observed delta{delta!r}')
                if completed%100==0 and completed<max_steps:
                    record_m2_progress(progress_dir,'checkpoint',engine,independent_trace_sink,completed,max_steps)
        record_m2_progress(progress_dir,'terminal',engine,independent_trace_sink,completed,max_steps)
    except BaseException as error:
        # ExitStack restored event/profiler hooks before writing failure evidence.
        record_m2_progress(progress_dir,'failed',engine,independent_trace_sink,completed,max_steps,
                           {'type':type(error).__name__,'message':str(error)})
        raise
    return {'case': f'M2-seed{seed}', 'fixture': fixture, 'initial': initial,
            'actual_sim_ms':engine.sim._sim_now_ms,'samples':observer.rows if observed else [],
            'requested_steps':max_steps,'completed_steps':completed,
            'censoring':None if engine.sim._sim_now_ms==start_ms+max_steps*TICK_MS else 'early_terminal_or_pause',
            'plans':observer.plans if observed else [],'transfers':observer.transfers if observed else [],
            'pushes':observer.pushes if observed else [],'hook_counts':dict(observer.hook_counts) if observed else {},'separation_phases':observer.separation_phases if observed else [],
            'transfer_hook_coverage':observer.transfer_hook_coverage if observed else 'observer_disabled',
            'motion_observer_enabled':observed,'independent_state_trace':trace,
            'independent_initial_state':independent_trace_sink.initial if independent_trace_sink is not None else None,
            'neutrality_coverage_faults':independent_trace_sink.faults if independent_trace_sink is not None else None,
            'neutrality_serializer_supplied':independent_trace_sink is not None,
            'acceptance':None,'limits':['Validate static hook coverage, rational legality and QA full-state serializer before metric eligibility.']}


def summarize(rows, tile_size):
    """Only coverage-complete own-motion may enter derived metric denominators."""
    result = defaultdict(lambda: {'exposure_ms': defaultdict(int), 'ineligible_own_motion_ms': 0,
                                  'own_tiles': 0.0,
                                  'separation_tiles': 0.0, 'heading_reversals': 0, 'jerk': [], 'history': []})
    for row in rows:
        rec = result[str(row.get('id','?'))+'#'+str(row.get('incarnation','?'))]
        rec['exposure_ms'][row['category']] += row.get('dt_ms',0)
        if not row.get('own_motion_eligible', False):
            rec['ineligible_own_motion_ms'] += row.get('dt_ms',0)
            rec['history'] = []
            continue
        own = row.get('own_delta_provisional')
        if own is None or row['category'] != 'movement_intent' or row.get('dt_ms') != TICK_MS:
            rec['history'] = []
            continue
        rec['own_tiles'] += math.hypot(*own)/tile_size
        rec['separation_tiles'] += math.hypot(*row['separation_delta'])/tile_size
        history = rec['history']
        if history and math.hypot(*own)>=.5 and math.hypot(*history[-1])>=.5:
            rec['heading_reversals'] += int(sum(a*b for a,b in zip(own,history[-1]))<0)
        history.append(own)
        if len(history)>=3:
            a,b,c = history[-3:]
            rec['jerk'].append(math.hypot(*(c[i]-2*b[i]+a[i] for i in (0,1)))/(tile_size*DT**3))
        rec['history'] = history[-2:]
    for rec in result.values():
        rec.pop('history')
        ordered = sorted(rec.pop('jerk'))
        rec['jerk_samples'] = len(ordered)
        rec['jerk_p95_tiles_per_sec3'] = ordered[math.ceil(.95*len(ordered))-1] if ordered else None
        rec['jerk_max_tiles_per_sec3'] = max(ordered) if ordered else None
    return dict(result)


def main():
    if DRAFT_ONLY:
        raise SystemExit('Uninstalled draft: runtime is withheld pending promotion, owner contracts and baseline release.')
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--arm', required=True)
    parser.add_argument('--case', required=True)
    parser.add_argument('--mode',choices=('validate','neutrality','baseline','retention-prefix'),default='validate')
    parser.add_argument('--steps',type=int,default=4,help='Validation only:1–20 steps; full declared runs require separate manifest release')
    parser.add_argument('--seed', type=int, choices=(3,11), default=3)
    parser.add_argument('--unobserved', action='store_true', help='M2 only; independent QA serializer still required for neutrality')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8-sig'))
    release=manifest['release']
    assert args.mode in release['allowed_modes'],'Requested mode has not been released'
    if args.mode=='validate':
        assert 1<=args.steps<=min(20,int(release['max_validation_steps']))
        steps=args.steps
    elif args.mode=='baseline':
        assert manifest.get('owner_contracts_complete'),'Fixture/observer contracts not validated'
        steps=1200
    elif args.mode=='retention-prefix':
        assert release.get('retention_prefix_steps')==4 and release.get('neutrality_coverage_approved') is True
        assert args.case=='M2' and args.seed==3 and not args.unobserved
        steps=4
    else:
        assert release.get('neutrality_coverage_approved') is True
        assert args.case=='M2' and args.seed==3
        steps=1200
    assert os.environ.get('PYTHONHASHSEED') == '0', 'Set in the fresh child process environment'
    for key,value in {'PYTHON_DOTENV_DISABLED':'1','DETERMINISTIC_SIM':'1','SIM_SEED':str(args.seed),
                      'SDL_VIDEODRIVER':'dummy','SDL_AUDIODRIVER':'dummy'}.items():
        os.environ[key] = value
    args.out.mkdir(parents=True,exist_ok=False)
    expected=manifest['harness_files']['tools/probe_motion_quality.py']
    assert digest(Path(__file__).read_bytes())==expected,'Harness differs from pinned release manifest'
    finder = install_arm(args.root.resolve(),manifest,args.arm)
    sink=None
    if args.mode in ('neutrality','retention-prefix'):
        sink,qa_pins=load_reviewed_neutrality_sink(args.root.resolve(),manifest,args.arm)
    if args.case == 'M2':
        from config import TILE_SIZE
        result = run_mixed(args.seed,observed=not args.unobserved,independent_trace_sink=sink,max_steps=steps,
                           progress_dir=args.out if sink is not None else None)
        result['descriptive_metrics'] = summarize(result['samples'], TILE_SIZE)
    else:
        assert args.seed==3 and not args.unobserved, 'M1 uses the single declared seed3 fixture'
        _,kind,layout = args.case.split('-')
        assert kind in ('goblin','guard','collector') and layout in ('cardinal','diagonal','detour')
        result = run_route_case(kind,layout,max_steps=steps)
    result['purpose']=args.mode
    result['acceptance']=None
    result['environment']={key:os.environ.get(key) for key in
                            ('PYTHONHASHSEED','PYTHON_DOTENV_DISABLED','DETERMINISTIC_SIM','SIM_SEED','SDL_VIDEODRIVER','SDL_AUDIODRIVER')}
    result['source'] = {'archive_sha256':manifest['arms'][args.arm]['archive_sha256'], 'loaded_files':finder.loaded,
                        'manifest_sha256':digest(args.manifest.read_bytes())}
    if sink is not None:
        provenance={'archive_sha256':result['source']['archive_sha256'],
                    'fixture_sha256':digest(json.dumps(result['fixture'],sort_keys=True,separators=(',',':')).encode()),
                    'fixture_harness_sha256':expected,
                    'serializer_sha256':qa_pins['adapter']['sha256'],
                    'field_contract_sha256':qa_pins['contract']['sha256'],
                    'serializer_review_receipt_sha256':qa_pins['approval']['sha256'],
                    'configuration':{'seed':args.seed,'dt_seconds':DT,'requested_updates':steps,'ai':'BasicAI(None)'},
                    'environment':result['environment']}
        envelope=sink.envelope(observed=not args.unobserved,provenance=provenance)
        encoded=json.dumps(envelope,separators=(',',':'),allow_nan=False).encode('utf-8')
        assert len(encoded)<=128*1024*1024,'Complete neutrality envelope exceeds declared128MiB bound'
        (args.out/'neutrality_trace.json').write_bytes(encoded)
        result.pop('independent_state_trace')
        result.pop('independent_initial_state')
        result['independent_trace_file']={'path':'neutrality_trace.json','sha256':digest(encoded),'bytes':len(encoded)}
        result['neutrality_comparison_ready']=envelope['comparison_ready']
        (args.out/'result.json').write_text(json.dumps(result,separators=(',',':'),allow_nan=False)+'\n',encoding='utf-8')
        if args.mode=='retention-prefix':
            assert result['completed_steps']==4 and result['actual_sim_ms']==200 and not sink.faults and sys.getprofile() is None
            return  # Independent parent compares initial+4 records to accepted R1j; never full neutrality.
        if not envelope['comparison_ready'] or result['completed_steps']!=1200 or result['censoring'] is not None:
            raise SystemExit('Incomplete/uncertified neutrality arm; raw result retained, no equality claim')
        return
    write_json(args.out/'result.json',result)


def load_reviewed_neutrality_sink(root,manifest,arm):
    """Load the separately pinned QA adapter without bypassing the arm finder."""
    pins=manifest['neutrality']
    for item in pins.values():
        path=(root/item['path']).resolve()
        assert path.is_relative_to(root) and digest(path.read_bytes())==item['sha256'],item['path']
    contract=json.loads((root/pins['contract']['path']).read_text(encoding='utf-8'))
    approval=json.loads((root/pins['approval']['path']).read_text(encoding='utf-8'))
    assert contract['status']=='REVIEWED_FOR_FIXED_M2'
    assert contract['review_receipt']==pins['approval']['path']
    assert approval['status']=='REVIEWED_FOR_FIXED_M2_PENDING_ACTUAL_NEUTRALITY'
    assert approval['serializer_sha256']==pins['adapter']['sha256']
    assert approval['accepted_archive_sha256']==manifest['arms'][arm]['archive_sha256']
    spec=importlib.util.spec_from_file_location('_wk155_independent_state',root/pins['adapter']['path'])
    module=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=module
    spec.loader.exec_module(module)
    return module.IndependentM2Trace(contract),pins


def _retain_separation_entry(observer, record, local):
    # Measurement-only primitives from the existing call tap; entry precedes recovery.
    from game.sim.separation import phase2_diagnostics
    record.update(phase_id=len(observer.separation_phases)+1,
                  transfer_cursor_entry=len(observer.transfers),
                  tick_before=int(getattr(observer.sim,'_separation_tick',0)),dt=local['dt'],
                  # WK155 R3 (Director decision 3): enemy-present calls run in
                  # _apply_enemy_present_phase2, whose locals this tap cannot
                  # see; phase2_diagnostics(sim) is the declared read surface.
                  phase2_before=phase2_diagnostics(observer.sim))
    record['entry_flags']={key:{'alive':bool(getattr(e,'is_alive',True)),
        'inside':bool(getattr(e,'is_inside_building',False) or getattr(e,'is_inside_castle',False)),
        'captured':bool(getattr(e,'is_captured',False)),'layer':int(getattr(e,'layer',0))}
        for key,(e,_) in record['positions'].items()}


def _retain_separation_return(observer, record, local, pushes):
    # A returned _legal_push vector is not a commit until this actual return boundary.
    # WK155 R3 (Director decision 3): an enemy-present call delegates to
    # _apply_enemy_present_phase2, whose locals this legacy-frame tap cannot
    # see — those windows must not be labeled 'fewer_than_two_alive' or
    # 'cadence_skipped' from the empty legacy locals. Opportunity/cap/
    # component state for phase-2 windows comes from the declared read
    # surface, phase2_diagnostics(sim), as exact per-window counter deltas;
    # legacy-frame-only facts are None (not observable), never False. Push
    # receipts, entry/return positions, recovery deltas and transfer cursors
    # stay real for both window kinds. Legacy no-enemy windows keep their
    # exact prior rows apart from the added phase2_* keys. No new cohort.
    from game.sim.separation import phase2_diagnostics
    phase2_after = phase2_diagnostics(observer.sim)
    phase2_before = record.get('phase2_before') or {}
    phase2_delta = {key: phase2_after[key]-phase2_before.get(key,0) for key in phase2_after}
    phase2_window = bool(phase2_delta.get('calls'))
    alive=local.get('alive',())
    grid_indices={index for indices in local.get('grid',{}).values() for index in indices}
    alive_index={observer.identity(e):index for index,e in enumerate(alive)}
    phase_actors=[]
    for incarnation,(entity,start) in record['positions'].items():
        recovery=[observer._recovery.get(incarnation,[0,0])[i]-record['recovery_before'].get(incarnation,[0,0])[i] for i in (0,1)]
        matches=[p for p in pushes if p['incarnation']==incarnation]
        for push in matches:
            push.update(separation_phase_id=record['phase_id'],unique_actor_pass=len(matches)==1,
                separation_return_xy=[entity.x,entity.y],
                endpoint_commit_verified=bool(len(matches)==1 and all(
                    abs(push['call_start_xy'][i]+push['accepted'][i]-(entity.x,entity.y)[i])<=1e-6 for i in (0,1))))
        index=alive_index.get(incarnation)
        member=(None if phase2_window else (index in grid_indices if index is not None else False))
        phase_actors.append({'incarnation':incarnation,'entry_xy':start,'entry_flags':record['entry_flags'][incarnation],
            'alive_index':index,'grid_member':member,'ordinary_application':member,
            'post_recovery_pre_push_xy':list(local['initial_positions'][index]) if index is not None and 'initial_positions' in local else None,
            'return_xy':[entity.x,entity.y],'recovery_delta':recovery,'alive':bool(getattr(entity,'is_alive',True)),
            'inside':bool(getattr(entity,'is_inside_building',False) or getattr(entity,'is_inside_castle',False)),
            'captured':bool(getattr(entity,'is_captured',False)),'layer':int(getattr(entity,'layer',0)),
            'push_attempts':len(matches)})
    observer.separation_phases.append({'phase_id':record['phase_id'],'time_ms':int(observer.sim._sim_now_ms),
        'transfer_cursor_entry':record['transfer_cursor_entry'],'transfer_cursor_return':len(observer.transfers),
        'dt_seconds':record['dt'],'tick_before':record['tick_before'],'tick_after':int(getattr(observer.sim,'_separation_tick',0)),
        'ordinary_parity':record['tick_before']%2==0,
        'ordinary_loop_entered':None if phase2_window else 'grid' in local,
        'disposition':'phase2_pass' if phase2_window else
                      'cadence_skipped' if record['tick_before']%2 else 'fewer_than_two_alive' if 'grid' not in local else 'ordinary_pass',
        'phase2_window':phase2_window,
        'phase2_scheduled_half':record['tick_before']%2 if phase2_window else None,
        'phase2_counters_delta':phase2_delta if phase2_window else None,
        'phase2_counters_total':phase2_after if phase2_window else None,
        'alive_count':None if phase2_window else len(alive),
        'grid_actor_count':None if phase2_window else len(grid_indices),
        'alive_roster_incarnations':None if phase2_window else [observer.identity(e) for e in alive],
        'grid':None if phase2_window else [{'cell':list(cell),'alive_indices':list(indices)} for cell,indices in local.get('grid',{}).items()],
        'radius_px':local.get('min_dist_px'),'max_step_px':local.get('max_step'),
        'actors':phase_actors,'push_indices':list(range(record['push_start'],len(observer.pushes)))})


if __name__ == '__main__':
    main()
