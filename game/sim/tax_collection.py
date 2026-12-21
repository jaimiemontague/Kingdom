"""Staff the castle and coordinate collection rounds in stable roster order."""

import config


def collectors_for(context):
    """Support placement contexts that only provide the original single worker."""
    roster = getattr(context, "tax_collectors", None)
    if roster:
        return roster
    primary = getattr(context, "tax_collector", None)
    return (primary,) if primary is not None else ()


def collector_target(living_heroes: int) -> int:
    group = max(1, config.HEROES_PER_TAX_COLLECTOR)
    return max(1, (living_heroes + group - 1) // group)


def update_tax_collectors(sim, dt: float) -> None:
    from game.entities.tax_collector import CollectorState, TaxCollector

    crew = sim.tax_collectors
    if not crew:  # Collection explicitly disabled by a scenario.
        return
    target = collector_target(sum(1 for hero in sim.heroes if hero.is_alive))
    if len(crew) < target:
        # Share pending visits with the new arrivals. Keep stops already underway.
        for worker in crew:
            worker.guilds_to_visit.clear()
        while len(crew) < target:
            crew.append(TaxCollector(crew[0].castle, sim._next_collector_id))
            sim._next_collector_id += 1

    # A smaller roster stops taking new jobs immediately. Deliver outstanding
    # gold through the same physical return trip and ledger as any other round.
    for index in range(len(crew) - 1, target - 1, -1):
        if crew[index].recall():
            crew.pop(index)

    reserved = None
    waiting = 0
    if target > 1:
        waiting = sum(1 for worker in crew if worker.state == CollectorState.WAITING)
        if waiting:
            reserved = set()
            for worker in crew:
                stop = worker.target_guild
                if stop is not None:
                    reserved.add((stop.grid_x, stop.grid_y))
                reserved.update((b.grid_x, b.grid_y) for b in worker.guilds_to_visit)

    for worker in crew:
        before = sim.economy.total_tax_collected
        if reserved is not None and worker.state == CollectorState.WAITING:
            worker.update(dt, sim.buildings, sim.economy, world=sim.world,
                          reserved=reserved, waiting=waiting)
            waiting -= 1
        else:
            worker.update(dt, sim.buildings, sim.economy, world=sim.world)
        delivered = sim.economy.total_tax_collected - before
        if delivered > 0:
            sim.economy.note_income(sim._sim_now_ms, "tax", delivered)
            sim.event_bus.emit({
                "type": "tax_delivered", "amount": delivered,
                "x": float(worker.x), "y": float(worker.y),
            })

    # Retire at the castle even after a small delivery (no rest period).
    for index in range(len(crew) - 1, target - 1, -1):
        if crew[index].state != CollectorState.RETURNING:
            crew.pop(index)
