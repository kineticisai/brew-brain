"""Model replies for the tests, in the output format."""

import json

from brewbrain.adapters import FakeModel


def boil(name, minutes, share):
    return {"name": name, "use": "boil", "minutes": minutes, "ibu_share": share}


def reply(**changes):
    recipe = {
        "og": 1.050,
        "ibu": 40,
        "grains": [{"name": "Field Pale", "percent": 100}],
        "hops": [boil("Ridgepine", 60, 100)],
        "yeast": "Hearth Ale",
        "mash": [{"temp_f": 152, "minutes": 60}],
        "fermentation": [{"temp_f": 66, "days": 14}],
    }
    return FakeModel(json.dumps({**recipe, **changes}))
