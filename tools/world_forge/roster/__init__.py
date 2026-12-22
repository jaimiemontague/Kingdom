"""What the World Forge makes. ``forge.py`` imports the files in this folder; ``@model`` registers what they build."""

MODELS = {}


def model(path, **ao):
    """Mark a function that returns a ``Build``. path: the model file under assets/models. ao: options for ``finish``."""
    def mark(fn):
        MODELS[path] = (fn, ao)
        return fn
    return mark
