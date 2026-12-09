"""Read-only W2 geometry/movement observer; no production helper imports.

Ground anchors are not sprite silhouettes. Closed episodes are streamed so a
35-minute run need not retain every historical unit or sample in memory.
"""
from collections import Counter
import json
import math


def type_key(value):
    return str(getattr(value, "value", value) or "")


def actors(sim):
    for kind, attr in (("hero", "heroes"), ("enemy", "enemies"),
                       ("worker", "peasants"), ("guard", "guards"),
                       ("quest_giver", "quest_givers")):
        for entity in getattr(sim, attr, ()):
            if not getattr(entity, "is_alive", True):
                continue
            actual = "builder" if kind == "worker" and type(entity).__name__ == "BuilderPeasant" else kind
            yield actual, entity
    collector = getattr(sim, "tax_collector", None)
    if collector is not None and getattr(collector, "is_alive", True):
        yield "collector", collector


def movement_intent(entity):
    raw_state = getattr(entity, "state", "")
    state = str(getattr(raw_state, "name", raw_state)).rsplit(".", 1)[-1].upper()
    return bool(getattr(entity, "target_position", None) or getattr(entity, "path", None)
                or getattr(entity, "stuck_active", False)
                or getattr(entity, "_pending_building_exit", None)
                or state in {"MOVING", "RETREATING", "CHASING", "MOVING_TO_GUILD", "RETURNING"})


def builder_context(entity, sim, obstacle):
    """Primitive read-only destinations; unavailable resource evidence stays null."""
    if type(entity).__name__ != "BuilderPeasant":
        return None
    tile = getattr(entity, "_target_tree_tile", None)
    tile = tuple(int(v) for v in tile) if tile is not None else None
    growth = getattr(sim, "_tree_growth_by_tile", None)
    logs = getattr(sim, "log_stacks", None)
    castle = getattr(entity, "castle", None)
    route = getattr(entity, "_travel_route", None)
    path = getattr(entity, "path", ()) or ()
    phase = str(getattr(getattr(entity, "phase", ""), "name", getattr(entity, "phase", "")))
    home_distance = math.hypot(entity.x-castle.center_x, entity.y-castle.center_y) if castle is not None else None
    return {
        "resource_tile": list(tile) if tile is not None else None,
        "resource_world_center": [tile[0]*32+16, tile[1]*32+16] if tile is not None else None,
        "tree_present": tile in growth if tile is not None and growth is not None else None,
        "tree_growth": growth.get(tile) if tile is not None and growth is not None else None,
        "log_present": any((int(log.grid_x), int(log.grid_y)) == tile for log in logs)
                       if tile is not None and logs is not None else None,
        "resource_in_recorded_footprint": (
            obstacle["grid_x"] <= tile[0] < obstacle["grid_x"]+obstacle["width"]
            and obstacle["grid_y"] <= tile[1] < obstacle["grid_y"]+obstacle["height"]
        ) if tile is not None and obstacle["category"] == "building" else None,
        "castle_id": str(getattr(castle, "entity_id", "")) if castle is not None else None,
        "castle_center": [float(castle.center_x), float(castle.center_y)] if castle is not None else None,
        "home_return_phase": phase == "RETURN_TO_CASTLE",
        "home_center_distance_pixels": home_distance,
        "within_existing_48px_home_boundary": home_distance <= 48 if home_distance is not None else None,
        "home_despawn_requested": bool(getattr(entity, "should_despawn", False)),
        "target_position": list(entity.target_position) if getattr(entity, "target_position", None) is not None else None,
        "next_waypoint": list(path[0]) if path else None,
        "committed_travel_goal": list(route[2]) if route is not None else None,
    }


def movement_context(entity, sim=None, obstacle=None):
    target = getattr(entity, "target", None)
    path = getattr(entity, "path", ()) or ()
    context = {"state": str(getattr(getattr(entity, "state", ""), "name", getattr(entity, "state", ""))),
            "phase": str(getattr(getattr(entity, "phase", ""), "name", getattr(entity, "phase", ""))),
            "path_length": len(path),
            "next_waypoint": list(path[0]) if path else None,
            "target_position": list(entity.target_position) if getattr(entity, "target_position", None) is not None else None,
            "target_type": str(target.get("type", "dict")) if isinstance(target, dict) else type(target).__name__,
            "target_id": str(getattr(target, "hero_id", None) or getattr(target, "entity_id", None) or ""),
            "has_target_position": getattr(entity, "target_position", None) is not None,
            "pending_building_exit": getattr(entity, "_pending_building_exit", None) is not None,
            "relocation_seq": int(getattr(entity, "_relocation_seq", 0)),
            "layer": int(getattr(entity, "layer", 0))}
    if sim is not None and obstacle is not None:
        builder = builder_context(entity, sim, obstacle)
        if builder is not None:
            context["builder"] = builder
    return context


class MovementObserver:
    def __init__(self, episode_file, *, initial_sim_ms=0, step_ms=50):
        self.episode_file = episode_file
        self.initial_ms = int(initial_sim_ms)
        self.last_ms = self.initial_ms
        self.step_ms = step_ms
        self.steps = 0
        self.identities = {}
        self.next_identity = 0
        self.previous_positions = {}
        self.active = {}
        self.closed_count = 0
        self.minute_rows = {}
        self.overlap_bins = Counter()
        self.terrain_bins = Counter()
        self.closed_bins = Counter()
        self.max_episode_ms = 0
        self.max_failed_progress_ms = 0
        self.worst_episodes = []
        self.topology = None
        self.footprints = {}
        self.obstacle_geometry = {}
        self.obstacle_objects = {}
        self.near_wide = set()

    def _build_geometry(self, sim):
        values = tuple((id(b), int(b.grid_x), int(b.grid_y), tuple(b.size),
                        type_key(getattr(b, "building_type", "")))
                       for b in sim.buildings)
        if values == self.topology:
            return
        self.topology = values
        self.footprints = {}
        self.obstacle_geometry = {}
        self.obstacle_objects = {}
        by_identity = {id(b): b for b in sim.buildings}
        self.near_wide = set()
        for _identity, gx, gy, size, kind in values:
            width, height = size
            building = {"category": "building", "type": kind, "grid_x": gx, "grid_y": gy,
                        "width": width, "height": height,
                        "key": f"{kind}@{gx},{gy}"}
            self.obstacle_geometry[building["key"]] = building
            self.obstacle_objects[building["key"]] = by_identity[_identity]
            for y in range(gy, gy + height):
                for x in range(gx, gx + width):
                    self.footprints.setdefault((x, y), []).append(building)
            if width >= 3 or height >= 3:
                # Coarse exposure area, explicitly separate from overlap geometry.
                self.near_wide.update((x, y)
                    for y in range(gy - 2, gy + height + 2)
                    for x in range(gx - 2, gx + width + 2))

    def _obstacle_present(self, obstacle, sim):
        if obstacle["category"] == "building":
            return self.obstacle_geometry.get(obstacle["key"]) == obstacle
        x, y = obstacle["grid_x"], obstacle["grid_y"]
        if not (0 <= x < sim.world.width and 0 <= y < sim.world.height):
            current = "terrain:out_of_bounds"
        elif sim.world.is_walkable(x, y):
            return False
        else:
            value = sim.world.get_tile(x, y) if hasattr(sim.world, "get_tile") else "blocked"
            current = "terrain:" + str(getattr(value, "name", value))
        return current == obstacle["type"]

    def _close(self, key, now, reason):
        episode = self.active.pop(key)
        episode["end_ms"] = now
        episode["duration_ms"] = now - episode["start_ms"]
        episode["end_reason"] = reason
        episode.pop("progress_position")
        episode.pop("progress_ms")
        episode.pop("_obstacle_object", None)
        self.episode_file.write(json.dumps(episode, separators=(",", ":")) + "\n")
        self.closed_count += 1
        self.closed_bins[f"{episode['kind']}|{episode['obstacle']['type']}"] += 1
        self.max_episode_ms = max(self.max_episode_ms, episode["duration_ms"])
        self.max_failed_progress_ms = max(self.max_failed_progress_ms,
                                         episode["max_failed_progress_ms"])
        self.worst_episodes.append(episode)
        self.worst_episodes.sort(key=lambda e: (e["max_failed_progress_ms"], e["duration_ms"]), reverse=True)
        del self.worst_episodes[100:]

    def sample(self, sim):
        now = int(sim._sim_now_ms)
        if now - self.last_ms != self.step_ms:
            raise AssertionError(f"Nonadvancing/reset/wrong-step sim clock: {self.last_ms}->{now}")
        self.last_ms = now
        self.steps += 1
        self._build_geometry(sim)
        minute = (now - self.initial_ms - 1) // 60000 + 1
        row = self.minute_rows.setdefault(minute, {
            "minute": minute, "steps": 0, "actor_samples": Counter(),
            "moving_actor_samples": Counter(), "distance_pixels": Counter(),
            "relocation_samples": Counter(), "relocation_distance_pixels": Counter(),
            "nonexterior_motion_samples": Counter(),
            "near_wide_actor_samples": Counter(), "intentional_interior_samples": Counter(),
            "captured_samples": Counter(), "underground_samples": Counter(),
            "exterior_overlap_samples": Counter(), "min_population": {}, "max_population": {},
            "nonwalkable_terrain_samples": Counter(),
            "min_active_buildings": None, "max_active_buildings": 0,
            "min_wide_buildings": None, "max_wide_buildings": 0,
            "wide_building_types": Counter(),
        })
        row["steps"] += 1
        active_buildings = [b for b in sim.buildings if getattr(b, "hp", 1) > 0
                            and not getattr(b, "is_lair", False)
                            and not getattr(b, "is_poi", False)
                            and not getattr(b, "has_stash_gold", False)]
        wide = [b for b in active_buildings if max(b.size) >= 3]
        for label, value in (("active_buildings", len(active_buildings)), ("wide_buildings", len(wide))):
            low = row[f"min_{label}"]
            row[f"min_{label}"] = value if low is None else min(low, value)
            row[f"max_{label}"] = max(row[f"max_{label}"], value)
        row["wide_building_types"].update(type_key(b.building_type) for b in wide)
        identities = {}
        positions = {}
        exclusions = {}
        relocated = set()
        seen_episodes = set()
        counts = Counter()
        for kind, entity in actors(sim):
            identity = id(entity)
            prior = self.identities.get(identity)
            if prior is None or prior[0] is not entity:
                self.next_identity += 1
                public = (getattr(entity, "hero_id", None) or getattr(entity, "entity_id", None)
                          or getattr(entity, "giver_id", None) or "anonymous")
                label = f"{kind}:{public}#{self.next_identity}"
            else:
                label = prior[1]
            identities[identity] = (entity, label)
            counts[kind] += 1
            row["actor_samples"][kind] += 1
            point = float(entity.x), float(entity.y)
            assert all(math.isfinite(v) for v in point), (label, point)
            relocation = int(getattr(entity, "_relocation_seq", 0))
            exposed = not (getattr(entity, "is_inside_building", False)
                           or getattr(entity, "is_inside_castle", False)
                           or getattr(entity, "is_captured", False)
                           or int(getattr(entity, "layer", 0)) != 0)
            positions[label] = (point, relocation, exposed)
            previous, old_relocation, was_exposed = self.previous_positions.get(label, (point, relocation, exposed))
            distance = math.hypot(point[0] - previous[0], point[1] - previous[1])
            if relocation != old_relocation:
                relocated.add(label)
                row["relocation_samples"][kind] += 1
                row["relocation_distance_pixels"][kind] += distance
            elif exposed and was_exposed:
                row["distance_pixels"][kind] += distance
                if distance > .05:
                    row["moving_actor_samples"][kind] += 1
            elif distance > .05:
                row["nonexterior_motion_samples"][kind] += 1
            tile = math.floor(point[0] / 32), math.floor(point[1] / 32)
            if tile in self.near_wide:
                row["near_wide_actor_samples"][kind] += 1
            if getattr(entity, "is_inside_building", False) or getattr(entity, "is_inside_castle", False):
                row["intentional_interior_samples"][kind] += 1
                exclusions[label] = "entered_intentional_interior"
                continue
            if getattr(entity, "is_captured", False):
                row["captured_samples"][kind] += 1
                exclusions[label] = "became_captured"
                continue
            if int(getattr(entity, "layer", 0)) != 0:
                row["underground_samples"][kind] += 1
                exclusions[label] = "changed_to_underground"
                continue
            intent = movement_intent(entity)
            obstacles = list(self.footprints.get(tile, ()))
            world = sim.world
            terrain = None
            if not (0 <= tile[0] < world.width and 0 <= tile[1] < world.height):
                terrain = "out_of_bounds"
            elif not world.is_walkable(*tile):
                tile_value = world.get_tile(*tile) if hasattr(world, "get_tile") else "blocked"
                terrain = str(getattr(tile_value, "name", tile_value))
            if terrain is not None:
                obstacles.append({"category": "terrain", "type": f"terrain:{terrain}",
                                  "grid_x": tile[0], "grid_y": tile[1],
                                  "width": 1, "height": 1, "key": f"terrain:{terrain}"})
            for building in obstacles:
                key = label, building["key"]
                seen_episodes.add(key)
                bin_key = f"{kind}|{building['type']}"
                if building["category"] == "building":
                    row["exterior_overlap_samples"][bin_key] += 1
                    self.overlap_bins[bin_key] += 1
                else:
                    row["nonwalkable_terrain_samples"][bin_key] += 1
                    self.terrain_bins[bin_key] += 1
                context = movement_context(entity, sim, building)
                obstacle_object = self.obstacle_objects.get(building["key"])
                episode = self.active.setdefault(key, {
                    "actor": label, "kind": kind, "obstacle": dict(building),
                    "actor_class": type(entity).__name__, "first_context": context,
                    "_obstacle_object": obstacle_object,
                    "obstacle_entity_id": str(getattr(obstacle_object, "entity_id", "")) if obstacle_object is not None else None,
                    "entry_previous_position": self.previous_positions[label][0] if label in self.previous_positions else None,
                    "entry_previous_exposed": self.previous_positions[label][2] if label in self.previous_positions else None,
                    "entry_previous_relocation_seq": self.previous_positions[label][1] if label in self.previous_positions else None,
                    "entry_displacement_pixels": distance if label in self.previous_positions else None,
                    "start_ms": now, "start_position": point,
                    "progress_ms": now, "progress_position": point,
                    "max_failed_progress_ms": 0, "intent_samples": 0,
                    "stationary_without_intent_samples": 0,
                    "first_intent_ms": None, "last_intent_ms": None,
                })
                episode["last_position"] = point
                episode["last_context"] = context
                if intent:
                    episode["intent_samples"] += 1
                    if episode["first_intent_ms"] is None:
                        episode["first_intent_ms"] = now
                    episode["last_intent_ms"] = now
                    anchor = episode["progress_position"]
                    if math.hypot(point[0] - anchor[0], point[1] - anchor[1]) >= 1:
                        episode["progress_ms"] = now
                        episode["progress_position"] = point
                    else:
                        episode["max_failed_progress_ms"] = max(
                            episode["max_failed_progress_ms"], now - episode["progress_ms"])
                else:
                    episode["stationary_without_intent_samples"] += 1
                    episode["progress_ms"] = now
                    episode["progress_position"] = point
        for kind in ("hero", "enemy", "worker", "builder", "guard", "collector", "quest_giver"):
            row["min_population"][kind] = min(row["min_population"].get(kind, counts[kind]), counts[kind])
            row["max_population"][kind] = max(row["max_population"].get(kind, 0), counts[kind])
        for key in tuple(self.active):
            if key not in seen_episodes:
                episode = self.active[key]
                present = self._obstacle_present(episode["obstacle"], sim)
                previous = self.previous_positions.get(key[0])
                current = positions.get(key[0])
                distance = (math.dist(previous[0], current[0]) if previous is not None
                            and current is not None else None)
                episode["closure"] = {
                    "actor_present": current is not None,
                    "position_before": previous[0] if previous else None,
                    "position_after": current[0] if current else None,
                    "displacement_pixels": distance,
                    "relocation_changed": key[0] in relocated,
                    "recorded_obstacle_geometry_present": present,
                }
                original = episode.get("_obstacle_object")
                original_present = any(b is original for b in sim.buildings) if original is not None else present
                episode["closure_obstacle"] = {
                    "original_building_object_present": original_present if original is not None else None,
                    "observed_position": [int(original.grid_x), int(original.grid_y), *original.size]
                        if original is not None and original_present else None,
                    "position_units": "grid_x,grid_y,width,height",
                }
                if episode["kind"] == "builder":
                    entity = next((actor for actor, label in identities.values() if label == key[0]), None)
                    episode["closure_builder_context_source"] = "current_roster" if entity is not None else "retained_previous_roster_object"
                    if entity is None:
                        entity = next((actor for actor, label in self.identities.values() if label == key[0]), None)
                    episode["closure_builder_context"] = (
                        builder_context(entity, sim, episode["obstacle"]) if entity is not None else None)
                if key[0] not in positions:
                    reason = "actor_removed_or_dead"
                elif key[0] in exclusions:
                    reason = exclusions[key[0]]
                elif key[0] in relocated:
                    reason = ("cleared_after_relocation" if present else
                              "cleared_after_relocation_and_obstacle_disappearance")
                elif not present:
                    reason = ("cleared_by_movement_and_obstacle_disappearance" if distance else
                              "obstacle_disappeared")
                else:
                    reason = ("cleared_by_movement" if distance else
                              "overlap_ended_without_actor_displacement")
                self._close(key, now, reason)
        self.identities = identities  # Retain only the current roster, never old dead objects.
        self.previous_positions = positions

    def finish(self):
        for key in tuple(self.active):
            self._close(key, self.last_ms, "still_overlapping_at_end")
        self.episode_file.flush()
        return {
            "schema": "wk154-movement-observer-5",
            "actual_elapsed_sim_ms": self.last_ms - self.initial_ms,
            "completed_steps": self.steps, "step_ms": self.step_ms,
            "observed_actor_identities": self.next_identity,
            "overlap_samples_by_kind_building": dict(self.overlap_bins),
            "nonwalkable_samples_by_kind_terrain": dict(self.terrain_bins),
            "closed_episodes_by_kind_obstacle": dict(self.closed_bins),
            "episode_count": self.closed_count,
            "max_continuous_overlap_ms": self.max_episode_ms,
            "max_failed_progress_ms": self.max_failed_progress_ms,
            "worst_100_episodes": self.worst_episodes,
            "minutes": list(self.minute_rows.values()),
            "limits": "Ground-contact tile occupancy and movement episodes, not pixel clipping. Exceptional relocation is counted separately from ordinary moving exposure. Long overlaps and coverage require independent review; completion alone is not W2 acceptance.",
        }
