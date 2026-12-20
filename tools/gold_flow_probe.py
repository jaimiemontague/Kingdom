r"""Sample hero visits, gold and actual treasury deliveries in a headless game.

Run from the repo root, one process per seed:
    .\.venv\Scripts\python.exe tools\gold_flow_probe.py --seed 3 --minutes 6
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=3)
    parser.add_argument("--minutes", type=int, default=6)
    parser.add_argument("--heroes", type=int, default=16)
    args = parser.parse_args()
    os.environ.update(SIM_SEED=str(args.seed), DETERMINISTIC_SIM="1", PYTHON_DOTENV_DISABLED="1",
                      SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import config
    import ai.basic_ai as basic_ai
    from game.engine import GameEngine
    from game.engine_facades import actions
    from game.sim.timebase import set_time_multiplier

    basic_ai._AI_RNG.seed(args.seed)
    game = GameEngine(headless=True, playtest_start=False)
    game.ai_controller = basic_ai.BasicAI(llm_brain=None)
    game.ai_controller._ai_rng.seed(args.seed)
    set_time_multiplier(config.SPEED_FAST)
    sim = game.sim
    tc = sim.tax_collector
    econ = sim.economy
    castle = tc.castle
    visits = Counter()
    seen = {}
    drops = drop_gold = lost_tax = 0
    last_credit = longest_leg = 0
    leg = None
    start = 0
    deliveries = []
    hz = config.SIM_TICK_HZ
    for tick in range(args.minutes * 60 * hz):
        if tick % hz == 0:
            for bt, x, y in config.STARTING_BUILDINGS:
                if bt in ("warrior_guild", "ranger_guild") and not any(
                    b.building_type == bt and b.hp > 0 for b in sim.buildings
                ) and econ.can_afford_building(bt):
                    game.building_menu.selected_building = bt
                    actions.place_building(game, x, y)
            while sum(h.is_alive for h in sim.heroes) < args.heroes and econ.player_gold >= config.HERO_HIRE_COST:
                before = len(sim.heroes)
                actions.try_hire_hero(game)
                if len(sim.heroes) <= before:
                    break
        game.update(1.0 / hz)
        sec = sim._sim_now_ms / 1000
        if econ.total_tax_collected > last_credit:
            deliveries.append([round(sec, 1), econ.total_tax_collected - last_credit])
            last_credit = econ.total_tax_collected
        for h in sim.heroes:
            old = seen.get(h.hero_id, (None, 0, True))
            if h.is_alive:
                if h.inside_building and h.inside_building is not old[0]:
                    bt = h.inside_building.building_type
                    visits[getattr(bt, "value", bt)] += 1
                if h.taxed_gold < old[1]:
                    drops += 1
                    drop_gold += old[1] - h.taxed_gold
            elif old[2]:
                lost_tax += h.taxed_gold
            seen[h.hero_id] = (h.inside_building, h.taxed_gold, h.is_alive)
        current = tc.state.name, tc.target_guild
        if current != leg:
            leg, start = current, sec
        if leg[0] in ("MOVING_TO_GUILD", "RETURNING"):
            if sec - start >= 8 and longest_leg < 8:
                print("slow leg", round(sec), leg[0], getattr(leg[1], "building_type", ""), sim.world.world_to_grid(tc.x, tc.y),
                      getattr(tc, "_path_goal", None), getattr(tc, "path", None), flush=True)
            longest_leg = max(longest_leg, sec - start)
        if (tick + 1) % (hz * 60) == 0 or castle.hp <= 0:
            live = [h for h in sim.heroes if h.is_alive]
            print(json.dumps(dict(seed=args.seed, sec=round(sec), heroes=len(live), visits=visits,
                  buys=sum(t["type"] == "hero_purchase" for t in econ.transaction_log), spent=econ.total_spent_by_heroes,
                  purses=sum(h.gold for h in live), tax_held=sum(h.taxed_gold for h in live), lost_tax=lost_tax,
                  drops=drops, remitted=drop_gold, stashed=sum(getattr(b, "stored_tax_gold", 0) for b in sim.buildings),
                  carried=tc.carried_gold, delivered=last_credit, deposits=len(deliveries),
                  max_leg=round(longest_leg,1), gold=econ.player_gold)), flush=True)
        if castle.hp <= 0:
            break
    print("deposits", deliveries, flush=True)


if __name__ == "__main__":
    main()
