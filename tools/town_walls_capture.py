"""Stage a finished first ring through the real castle and construction APIs."""
import os

from game.graphics.ursina_app import UrsinaApp


def install():
    original = UrsinaApp.__init__

    def setup(app, ai_controller_factory):
        original(app, ai_controller_factory)
        engine = app.engine
        engine.welcome_card.visible = False
        engine.paused = False
        engine.zoom = float(os.environ.get("KINGDOM_WALL_ZOOM", ".65"))
        town = engine.sim.town_defenses()
        plan = town.survey().propose()
        if os.environ.get("KINGDOM_WALL_PREVIEW"):
            town.preview = plan
        else:
            town.order(plan)
            for s in list(town.work):
                town.finish(s)
            town.toggle(town.gates[0])
            town.toggle(town.gates[-1])
            # The normal builders explore the line while they work.
            for x, y in plan.boundary:
                engine.world._reveal_circle(x, y, 5)
            engine.sim._fog_revision += 1

    UrsinaApp.__init__ = setup


install()
