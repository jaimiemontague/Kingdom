"""Finite M2 independent state/event trace, pending reviewed coverage certification.

No game imports, snapshot builders, AI digest or MotionObserver records are used.
The adjacent static type/field contract is a CANDIDATE, not certified coverage.
Unknown fields/types and tap failures block neutrality; they never become zeros.
"""
from collections import deque
from contextlib import contextmanager
from enum import Enum
import hashlib
import json
import marshal
import math
import sys
import types

DRAFT_ONLY = False
MAX_RECORDS = 20000
MAX_VALUE_NODES_PER_SNAPSHOT = 2_000_000
MAX_EVENTS_PER_INTERVAL = 10000
MAX_STEP_BYTES = 1024 * 1024
MAX_TRACE_BYTES = 128 * 1024 * 1024
REQUIRED = ('actors','buildings','world','economy','systems','ai','rng',
            'navigation_budget_cache','pending_events','delivered_events')
ROSTERS = ('heroes','enemies','peasants','guards','buildings','pois','bounties',
           'trees','log_stacks','quest_givers','rubble_records')
SYSTEMS = ('nature_system','difficulty_system','combat_system','economy','spawner',
           'lair_system','wave_event_system','neutral_building_system','buff_system',
           'cleric_heal_system','building_factory','bounty_system','poi_interaction_system',
           'quest_system','quest_chain_system','boss_encounter_system','loot_system',
           'layer_pathfinder','ai_controller')
# Retained authoritative globals, not a fictional registry for fresh get_rng(tag).
GLOBALS = {
    'game.sim.determinism': ('_BASE_SEED','_GLOBAL_RNG'),
    'game.sim.timebase': ('_SIM_NOW_MS','_TIME_MULTIPLIER'),
    'ai.basic_ai': ('_AI_RNG',),
    # WK159: hero-tax reads effective_tax_rate() from this authoritative module
    # mirror of EconomySystem.tax_stance (reset per engine build).
    'game.systems.economy': ('_ACTIVE_TAX_STANCE',),
    'game.entities.hero': ('_fallback_hero_seq',),
    'game.entities.enemy': ('_next_enemy_id',),
    'game.entities.guard': ('_next_guard_id',),
    'game.entities.peasant': ('_next_peasant_id',),
    'game.entities.rubble': ('_next_rubble_id',),
    'game.entities.buildings.base': ('_next_building_id','RESEARCH_UNLOCKS'),
    'game.systems.pathfinding': ('_PATH_CACHE','_PATH_CACHE_WORLD','_BUILDINGS_REVISION',
                                '_BLOCKED_CACHE','_BLOCKED_CACHE_KEY'),
    'game.systems.navigation': ('_pathfinding_budget',),
}
ENGINE_CONTROLS = ('paused','running','headless','_sim_accumulator','_sim_tick_counter',
                   '_FIXED_SIM_DT','_last_frame_sim_ticks','_castle_loss_handled')
CONFIG_FIELDS = ('SIM_SEED','DETERMINISTIC_SIM','TILE_SIZE','MAP_WIDTH','MAP_HEIGHT',
                 'MONSTER_DAMAGE_SCALE_NUMERATOR','MONSTER_DAMAGE_SCALE_DENOMINATOR',
                 'GOBLIN_HP','GOBLIN_ATTACK','GOBLIN_SPEED')

def canonical(value):
    return json.dumps(value,ensure_ascii=True,separators=(',',':'),sort_keys=True).encode('ascii')

def digest(value): return hashlib.sha256(canonical(value)).hexdigest()
def type_name(value): return type(value).__module__+'.'+type(value).__qualname__


class IndependentM2Trace:
    """Explicit registered records only; never recursively dump arbitrary objects.

    Runtime inventory checks use attribute NAMES solely to reject unclassified
    state. Values are read only for pinned declared fields. Object addresses are
    private lookup keys; public output uses stable role/ID plus incarnation.
    """
    def __init__(self, contract):
        if DRAFT_ONLY:
            raise RuntimeError('Uninstalled QA draft; coverage review and runtime release required')
        self.contract = contract
        self.records, self.by_object, self.incarnations = [], {}, {}
        self.faults, self.steps, self.emitted, self.delivered = [], [], [], []
        self.initial = None
        self.engine = self.bus = None
        self.last_ms = None
        self._tap = None
        self._value_nodes = 0
        self._trace_bytes = 0
        self._stdlib_rng_initial = None

    def fault(self, path, reason):
        item = {'path':path,'reason':reason}
        if item not in self.faults: self.faults.append(item)
        return {'coverage_fault':item}

    def fields(self, obj):
        names, exclusions = set(), {}
        for cls in type(obj).__mro__:
            key=cls.__module__+'.'+cls.__qualname__
            names.update(self.contract['classes'].get(key,()))
            exclusions.update(self.contract.get('exclusions',{}).get(key,{}))
        if type(obj).__module__.startswith('game.entities.'):
            names.update(self.contract.get('actor_external_fields',()))
        return names,exclusions

    def register(self, obj, role=None):
        if obj is None: return None
        found=self.by_object.get(id(obj))
        if found is not None:
            assert found['object'] is obj
            return found['key']
        if len(self.records)>=MAX_RECORDS:
            raise RuntimeError('M2 record cap exceeded; incomplete trace cannot pass')
        attrs=vars(obj) if hasattr(obj,'__dict__') else {}
        public=next((str(attrs[n]) for n in ('hero_id','entity_id','giver_id','area_id','record_id','bounty_id') if attrs.get(n) is not None),None)
        if public is None and type_name(obj) in ('game.entities.nature.Tree','game.entities.nature.LogStack'):
            public='tile:'+str(attrs['grid_x'])+':'+str(attrs['grid_y'])
        base=type_name(obj)+':'+(public or role or 'record')
        number=self.incarnations.get(base,0)+1;self.incarnations[base]=number
        record={'key':base+'#'+str(number),'object':obj}
        self.by_object[id(obj)]=record;self.records.append(record)
        return record['key']

    def encode(self,value,path):
        self._value_nodes+=1
        if self._value_nodes>MAX_VALUE_NODES_PER_SNAPSHOT:
            raise RuntimeError('M2 serialization node cap exceeded; stop, never truncate to pass')
        if isinstance(value,Enum):
            return {'enum':type_name(value),'name':value.name,'value':self.encode(value.value,path+'.value')}
        if value is None or type(value) in (bool,int,str): return value
        if type(value) is float:
            if not math.isfinite(value): return self.fault(path,'non-finite authoritative float')
            return {'float_hex':value.hex()}
        if isinstance(value,bytes): return {'bytes_hex':value.hex()}
        if isinstance(value,(list,tuple,deque)):
            return {type(value).__name__:[self.encode(x,path+'['+str(i)+']') for i,x in enumerate(value)]}
        if isinstance(value,dict):
            # Insertion order can affect future simulation; never sort it away.
            return {'dict':[[self.encode(k,path+'.key'),self.encode(v,path+'.value')] for k,v in value.items()]}
        if isinstance(value,(set,frozenset)):
            return {type(value).__name__:sorted((self.encode(x,path+'.member') for x in value),key=canonical)}
        if value is self.bus: return {'role':'event_bus'}
        if value is self.engine: return {'role':'engine'}
        movement=sys.modules.get('ai.behaviors.movement')
        if movement is not None and value is getattr(movement,'_UNBOUND_ROUTE_TASK',None):
            return {'constant':'ai.behaviors.movement._UNBOUND_ROUTE_TASK'}
        registered=self.by_object.get(id(value))
        if registered is not None and registered['object'] is value:
            return {'ref':registered['key']}
        if isinstance(value,types.ModuleType): return {'module':value.__name__}
        if isinstance(value,types.MethodType):
            return {'method':value.__func__.__module__+'.'+value.__func__.__qualname__,
                    'owner':self.encode(value.__self__,path+'.owner')}
        if isinstance(value,types.FunctionType):
            return {'function':value.__module__+'.'+value.__qualname__,
                    'code_sha256':hashlib.sha256(marshal.dumps(value.__code__)).hexdigest(),
                    'defaults':self.encode(value.__defaults__,path+'.defaults'),
                    'kwdefaults':self.encode(value.__kwdefaults__,path+'.kwdefaults'),
                    'closure':[[n,self.encode(c.cell_contents,path+'.closure.'+n)]
                               for n,c in zip(value.__code__.co_freevars,value.__closure__ or ())]}
        # Random.getstate is read-only and includes the cached Gaussian value.
        rng=sys.modules.get('random')
        if rng is not None and type(value) is rng.Random:
            return {'ref':self.register(value,'rng')}
        if type_name(value)=='numpy.ndarray':
            return {'ndarray':{'dtype':value.dtype.str,'shape':list(value.shape),
                               'bytes_sha256':hashlib.sha256(value.tobytes(order='C')).hexdigest()}}
        known,_=self.fields(value)
        if known: return {'ref':self.register(value)}
        return self.fault(path,'unregistered type '+type_name(value))

    def grid_digest(self,value,path):
        """Scan every actual row; do not trust a revision counter or cache old data."""
        if value is None: return None
        accumulator=hashlib.sha256();widths=[]
        for index,row in enumerate(value):
            encoded=canonical(self.encode(row,path+'['+str(index)+']'))
            accumulator.update(len(encoded).to_bytes(8,'big'));accumulator.update(encoded)
            widths.append(len(row))
        return {'exact_row_stream_sha256':accumulator.hexdigest(),'row_widths':widths}

    def object_record(self, obj, key):
        rng=sys.modules.get('random')
        if rng is not None and type(obj) is rng.Random:
            return {'type':'random.Random','complete_state':self.encode(obj.getstate(),key+'.getstate')}
        names,exclusions=self.fields(obj)
        data=vars(obj) if hasattr(obj,'__dict__') else {}
        slots=set()
        for cls in type(obj).__mro__:
            declared=vars(cls).get('__slots__',())
            slots.update((declared,) if isinstance(declared,str) else declared)
        present=set(data)|{n for n in slots if n not in ('__dict__','__weakref__') and hasattr(obj,n)}
        unknown=sorted(present-names-set(exclusions))
        if unknown: self.fault(key,'unclassified fields '+','.join(unknown))
        state={}
        for name in sorted(names & present):
            if name in exclusions: continue
            # Declared slot/dataclass storage only; no arbitrary snapshot getter.
            value=data[name] if name in data else object.__getattribute__(obj,name)
            if type_name(obj)=='game.entities.enemy.SkeletonArcher' and name=='_kite_target_key' and type(value) is int:
                referenced=self.by_object.get(value)
                state[name]=({'address_relation':referenced['key']} if referenced is not None
                             else self.fault(key+'.'+name,'unresolved source-defined target address'))
            elif type_name(obj)=='game.sim.separation.SeparationPhaseState' and name=='records' and isinstance(value,dict):
                # WK155 R3 stage (b): the phase-2 registry keys are id(entity)
                # addresses (private lookups per the 03 contract statement).
                # Publish the stable registered identity instead, preserving
                # exact insertion order; a key that no longer matches its
                # retained entity is a coverage fault, never silently dropped.
                rows=[]
                for address,record in value.items():
                    entity=getattr(record,'entity',None)
                    if entity is None or id(entity)!=address:
                        rows.append(self.fault(key+'.'+name,'phase2 record address does not match retained entity'))
                        continue
                    rows.append([{'address_relation':self.register(entity)},
                                 self.encode(record,key+'.'+name+'.record')])
                state[name]={'address_keyed_records':rows}
            elif type_name(obj)=='game.world.World' and name in ('tiles','visibility','heightmap'):
                state[name]=self.grid_digest(value,key+'.'+name)
            else:
                state[name]=self.encode(value,key+'.'+name)
        if type_name(obj)=='game.systems.navigation.PathfindingBudget':
            state['effective_caps']={name:self.encode(getattr(obj,name),key+'.'+name)
                                      for name in ('MAX_PLANS_PER_FRAME','MAX_EXPANSIONS_PER_FRAME')}
        return {'type':type_name(obj),'fields':state,'excluded_fields':{n:exclusions[n] for n in sorted(present & set(exclusions))}}

    def named_relations(self,sim):
        """Finite identity predicates actually read by movement/cache consumers."""
        paths=sys.modules['game.systems.pathfinding']
        result={'world_tree_set_is_sim_set':sim.world.blocked_tree_tiles is sim._blocked_tree_tiles}
        for hero in sim.heroes:
            key=self.register(hero,'heroes')
            row={'navigation_buildings_is_current':hero._navigation_buildings is sim.buildings}
            for field in ('_ai_exterior_route','_meal_service_route'):
                route=getattr(hero,field,None)
                if route is not None:
                    row[field]={'task_is_target':route.task is hero.target,
                                'world_token_is_current':route.world_token is getattr(sim.world,'visibility',sim.world)}
                    if hasattr(route,'blocked'):
                        row[field]['blocked_is_current']=route.blocked is paths._BLOCKED_CACHE
            result[key]=row
        for entry in self.records:
            obj=entry['object'];cached=getattr(obj,'_exterior_destination_cache',None)
            if cached is not None:
                result[entry['key']+'.exterior_cache']={'world_is_current':cached[0] is sim.world,
                                                       'blocked_is_current':cached[3] is paths._BLOCKED_CACHE}
        return result

    def capture(self,engine):
        self._value_nodes=0
        sim=engine.sim
        roots={'sim':self.register(sim,'sim'),'world':self.register(sim.world,'world')}
        roots.update({name:self.register(getattr(sim,name,None),name) for name in SYSTEMS})
        rosters={}
        live={}
        for name in ROSTERS:
            roster=list(getattr(sim,name,()))
            rosters[name]=[self.register(obj,name) for obj in roster]
            for obj,key in zip(roster,rosters[name]):
                stem=key.rsplit('#',1)[0]
                if stem in live and live[stem] is not obj: self.fault(name,'duplicate live public identity '+stem)
                live[stem]=obj
            if name in ('trees','log_stacks','rubble_records'):
                rosters[name]={'count':len(roster),'exact_order_sha256':digest(rosters[name])}
        rosters['tax_collector']=self.register(sim.tax_collector,'tax_collector')
        controls={n:self.encode(getattr(engine,n,None),'engine.'+n) for n in ENGINE_CONTROLS}
        controls['pause_menu_visible']=bool(getattr(engine.pause_menu,'visible',False))
        config=sys.modules.get('config')
        controls['actual_config']={n:self.encode(getattr(config,n,None),'config.'+n) for n in CONFIG_FIELDS}
        globals_state={}
        for module_name,names in GLOBALS.items():
            module=sys.modules.get(module_name)
            if module is None:
                globals_state[module_name]=self.fault(module_name,'required M2 module not loaded');continue
            globals_state[module_name]={n:(self.encode(vars(module)[n],'global.'+module_name+'.'+n) if n in vars(module)
                                           else self.fault(module_name+'.'+n,'required global absent')) for n in names}
        for module_name,cls_name,field in (('game.entities.peasant','Peasant','_spawn_counter'),
                                          ('game.systems.quest','Quest','_NEXT_ID'),
                                          ('game.systems.bounty','Bounty','_NEXT_ID')):
            module=sys.modules.get(module_name)
            globals_state[module_name+'.'+cls_name+'.'+field]=self.encode(getattr(getattr(module,cls_name,None),field,None),'class_counter')
        random_module=sys.modules.get('random')
        unchanged=random_module.getstate()==self._stdlib_rng_initial if random_module else False
        if not unchanged: self.fault('stdlib_random','module-global entropy stream advanced during fixed M2')
        globals_state['stdlib_random_nonadvance']=unchanged
        subscribers=[(event_type,callback) for event_type,callback in self.bus._subscribers if callback is not self._tap]
        events={'pending':self.encode(self.bus._queue,'event_bus.pending'),
                'subscribers':self.encode(subscribers,'event_bus.subscribers'),
                'emitted':list(self.emitted),'delivered':list(self.delivered)}
        # Keep exact digests, not1200 copies of the complete world/cache/object graph.
        globals_state={name:{'exact_state_sha256':digest(value)} for name,value in globals_state.items()}
        object_stream=hashlib.sha256();index=0
        while index<len(self.records):
            entry=self.records[index];index+=1
            state=self.object_record(entry['object'],entry['key'])
            encoded=canonical([entry['key'],digest(state)])
            object_stream.update(len(encoded).to_bytes(8,'big'));object_stream.update(encoded)
        now=int(sim._sim_now_ms)
        return {'sim_ms':now,'roots':roots,'roster_order':rosters,'engine_controls':controls,
                'authoritative_globals':globals_state,
                'named_identity_relations':self.named_relations(sim),
                'objects':{'count':index,'exact_ordered_state_sha256':object_stream.hexdigest()},'events':events,
                'coverage_faults':list(self.faults)}

    @contextmanager
    def attach(self,engine):
        """Install before update1 in BOTH fresh processes; always restore hooks."""
        assert self.engine is None and not self.steps
        self.engine=engine;self.bus=engine.sim.event_bus
        self._stdlib_rng_initial=sys.modules['random'].getstate()
        if engine.headless is not True or type_name(engine.sim.ai_controller)!='ai.basic_ai.BasicAI':
            self.fault('fixture','fixed M2 requires headless engine and actual BasicAI')
        if getattr(engine.sim.ai_controller,'llm_brain',None) is not None:
            self.fault('fixture','LLM/provider state is outside default-AI M2')
        bus=self.bus;original_emit=bus.emit
        had_instance_emit='emit' in vars(bus);saved_instance_emit=vars(bus).get('emit')
        def record(kind,event):
            try:
                target=self.emitted if kind=='emitted' else self.delivered
                if len(target)>=MAX_EVENTS_PER_INTERVAL:
                    self.fault('event.'+kind,'interval event cap exceeded');return
                target.append({'ordinal':len(target),'payload':self.encode(event,'event.'+kind)})
            except Exception as error:
                # EventBus swallows subscriber exceptions: retain a fatal coverage
                # fault without changing game control flow or fabricating a row.
                self.fault('event.'+kind,'serializer exception '+type(error).__name__)
        def emit(event):
            before=len(bus._queue)
            result=original_emit(event)
            if len(bus._queue)>before: record('emitted',bus._queue[-1])
            return result
        def delivered(event): record('delivered',event)
        self._tap=delivered;bus.emit=emit;bus.subscribe('*',delivered)
        try:
            self.initial=self.capture(engine);self.last_ms=self.initial['sim_ms']
            self._trace_bytes=len(canonical(self.initial))
            if self._trace_bytes>MAX_STEP_BYTES: raise RuntimeError('Initial M2 trace exceeds declared size cap')
            self._value_nodes=0
            yield self
        finally:
            if had_instance_emit: bus.emit=saved_instance_emit
            else: del bus.emit
            bus._subscribers[:]=[(kind,callback) for kind,callback in bus._subscribers if callback is not delivered]

    def __call__(self,engine):
        assert engine is self.engine and self.initial is not None
        if len(self.steps)>=1200: raise RuntimeError('Fixed M2 trace has only1200 updates')
        step=self.capture(engine)
        if step['sim_ms']-self.last_ms!=50: self.fault('clock','expected one completed50ms update')
        self.last_ms=step['sim_ms'];step['coverage_faults']=list(self.faults)
        size=len(canonical(step))
        if size>MAX_STEP_BYTES or self._trace_bytes+size>MAX_TRACE_BYTES:
            raise RuntimeError('M2 trace size cap exceeded; report incomplete coverage, never pad or trim')
        self._trace_bytes+=size
        self.steps.append(step);self.emitted.clear();self.delivered.clear()
        self._value_nodes=0
        return step

    def envelope(self,*,observed,provenance):
        """Called after the fixed run; never grants coverage based on equality."""
        approved=self.contract.get('status')=='REVIEWED_FOR_FIXED_M2' and not self.faults
        certified=self.contract.get('certified_sections',[]) if approved else []
        return {**provenance,'case':'M2-seed3','motion_observer_enabled':observed,
                'initial':self.initial,'steps':self.steps,'coverage_faults':list(self.faults),
                'validated_serializer_coverage':certified,
                'serializer_review_receipt':self.contract.get('review_receipt') if approved else None,
                'per_arm_diagnostics':{'stdlib_random_initial_sha256':digest(self.encode(self._stdlib_rng_initial,'initial.stdlib_random')),
                                       'meaning':'Initial entropy may differ across fresh processes; exact nonadvance is required separately in every arm.'},
                'comparison_ready':bool(approved and set(REQUIRED)<=set(certified) and len(self.steps)==1200),
                'limits':['Candidate fields are not certified by static assignment inventory.',
                          'Registered-record serialization is exact, but omitted/unclassified state blocks completeness.',
                          'Observation cost is not performance evidence. No neutrality run has been performed.']}
