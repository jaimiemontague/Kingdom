"""Independent recovery saturation, no-space release and reset controls."""
from types import SimpleNamespace

from game.sim.separation import _recover_trapped


def test_failed_first_eight_cannot_starve_other_kinds_and_reset_clears_records():
    allowed = {(69, 10), (129, 10)}
    world = SimpleNamespace(width=180, height=40,
                            is_walkable=lambda x, y: (x, y) in allowed)
    buildings = [SimpleNamespace(grid_x=x, grid_y=10, size=(3, 4)) for x in (10, 70, 130)]
    actors = []
    for index in range(17):
        gx = 10 if index < 8 else 70 if index < 16 else 130
        actors.append(SimpleNamespace(
            entity_id=f"qa-recovery-{index}", x=(gx + 1.5) * 32, y=11.5 * 32,
            is_alive=True, layer=0, is_inside_building=False,
            is_inside_castle=False, is_captured=False,
            state=SimpleNamespace(name="MOVING"), target_position=(5000, 600),
            path=[(5000, 600)], attack_windup_seq=7,
            attack_windup_resolve_ms=9500, attack_cooldown=1.2,
        ))
    sim = SimpleNamespace(
        world=world, buildings=buildings, heroes=actors[:3], enemies=actors[3:6],
        peasants=actors[6:10], guards=actors[10:13], quest_givers=actors[13:16],
        tax_collector=actors[16], _sim_now_ms=0,
    )
    _recover_trapped(sim)
    sim._sim_now_ms = 5000
    _recover_trapped(sim)
    assert not any(hasattr(a, "_relocation_seq") for a in actors)
    sim._sim_now_ms = 5500
    _recover_trapped(sim)  # First eight have no legal tile within the bounded search.
    assert sim._placement_recovery_failures == 8
    assert not any(hasattr(a, "_relocation_seq") for a in actors)
    sim._sim_now_ms = 6000
    _recover_trapped(sim)
    assert all(getattr(a, "_relocation_seq", 0) == 1 for a in actors[8:16])
    assert not any(hasattr(a, "_relocation_seq") for a in actors[:8])
    sim._sim_now_ms = 6500
    _recover_trapped(sim)
    assert actors[16]._relocation_seq == 1  # The final collector cannot starve.
    allowed.add((9, 10))
    sim._sim_now_ms = 7000
    _recover_trapped(sim)
    assert all(getattr(a, "_relocation_seq", 0) == 1 for a in actors)
    assert all(a.path == [] and a.target_position == (5000, 600) for a in actors)
    assert all((a.attack_windup_seq, a.attack_windup_resolve_ms, a.attack_cooldown)
               == (7, 9500, 1.2) for a in actors)
    sim._sim_now_ms = 7500
    _recover_trapped(sim)
    assert sim._placement_recovery_records == {}

    # A new trapped episode exists before resetting this session's clock/roster.
    actors[0].x, actors[0].y = 11.5 * 32, 11.5 * 32
    sim._sim_now_ms = 8000
    _recover_trapped(sim)
    assert sim._placement_recovery_records
    sim.heroes = sim.enemies = sim.peasants = sim.guards = sim.quest_givers = []
    sim.tax_collector = None
    sim._sim_now_ms = 0
    _recover_trapped(sim)
    assert sim._placement_recovery_records == {}
    assert sim._placement_recovery_cursor == 0
