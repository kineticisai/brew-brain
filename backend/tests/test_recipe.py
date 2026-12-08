"""Expected figures are worked out by hand, from:

ppg = 46 x yield. 70% efficiency (sugar is 100%). Post-boil = Batch Size + 0.5 gal and
pre-boil = post-boil + 1 gal per hour. FG from attenuation. ABV = (OG - FG) x 131.25.
Tinseth: U = 1.65 x 0.000125^(pre-boil gravity - 1) x (1 - e^(-0.04 t)) / 4.15, x 1.1 for
pellets; IBU = U x alpha x ounces x 7489 / Batch Size.
"""

import pytest

from brewbrain.adapters import FakeModel
from composed import boil, reply


def test_grain_weights_and_figures(brew):
    # 250 points / (36.8 ppg x 0.7) = 9.705 lb = 9 lb 11.3 oz.
    recipe = brew("a beer with pine", model=reply())["recipe"]

    assert recipe["grains"] == [{"name": "Field Pale", "percent": 100, "lb": 9, "oz": 11.3}]
    assert (recipe["batch_gal"], recipe["efficiency"], recipe["boil_minutes"]) == (5, 70, 60)
    assert recipe["pre_boil_gal"] == 6.5
    assert recipe["pre_boil_gravity"] == 1.042  # 50 points x 5.5 / 6.5
    assert recipe["og"] == 1.050
    assert recipe["fg"] == 1.012  # Hearth Ale attenuates 76%
    assert recipe["abv"] == 5.0
    assert "srm" not in recipe
    assert recipe["yeast"] == {"name": "Hearth Ale", "attenuation": 76}
    assert recipe["mash"] == [{"temp_f": 152, "minutes": 60}]
    assert recipe["fermentation"] == [{"temp_f": 66, "days": 14}]


def test_sugar_ignores_efficiency(brew):
    # Per lb of bill: 0.9 x 36.8 x 0.7 + 0.1 x 46 = 27.784; 250 / 27.784 = 8.998 lb.
    grains = [{"name": "Field Pale", "percent": 90}, {"name": "Beet Sugar", "percent": 10}]

    recipe = brew("a beer with pine", model=reply(grains=grains))["recipe"]

    assert [(g["lb"], g["oz"]) for g in recipe["grains"]] == [(8, 1.6), (0, 14.4)]


def test_batch_size_and_efficiency_targets_override_the_defaults(brew):
    # 500 points / (36.8 x 0.75) = 18.116 lb.
    recipe = brew("10 gallons at 75% efficiency", model=reply())["recipe"]

    assert (recipe["batch_gal"], recipe["efficiency"], recipe["pre_boil_gal"]) == (10, 75, 11.5)
    assert [(g["lb"], g["oz"]) for g in recipe["grains"]] == [(18, 1.9)]
    assert recipe["pre_boil_gravity"] == 1.046


def test_boil_hop_weights_come_from_their_share_of_ibu(brew):
    # At 1.0423 pre-boil an ounce gives 40.73 IBU at 60 min and 14.77 at 10 min.
    hops = [boil("Ridgepine", 60, 75), boil("Ridgepine", 10, 25)]

    recipe = brew("a beer with pine", model=reply(hops=hops))["recipe"]

    assert [(h["use"], h["minutes"], h["oz"]) for h in recipe["hops"]] == [
        ("boil", 60, 0.74), ("boil", 10, 0.68),
    ]
    assert recipe["ibu"] == 40.2


def test_whirlpool_and_dry_hop_weights_come_from_the_amount_per_gallon(brew):
    hops = [
        boil("Ridgepine", 60, 100),
        {"name": "Sunfall", "use": "whirlpool", "minutes": 20, "oz_per_gal": 0.6},
        {"name": "Sunfall", "use": "dry_hop", "days": 4, "oz_per_gal": 0.8},
    ]

    recipe = brew("a beer with pine", model=reply(hops=hops))["recipe"]

    assert recipe["hops"][1:] == [
        {"name": "Sunfall", "use": "whirlpool", "minutes": 20, "oz": 3.0, "ibu": 0},
        {"name": "Sunfall", "use": "dry_hop", "days": 4, "oz": 4.0, "ibu": 0},
    ]
    assert recipe["hops"][0]["oz"] == 0.98
    assert recipe["ibu"] == 39.9


def test_a_long_boil_hop_lengthens_the_boil(brew):
    recipe = brew("a beer with pine", model=reply(hops=[boil("Ridgepine", 90, 100)]))["recipe"]

    assert (recipe["boil_minutes"], recipe["pre_boil_gal"]) == (90, 7.0)


@pytest.mark.parametrize("model", [
    FakeModel("Here is a lovely beer for you!"),
    FakeModel('{"og": 1.05}'),
    reply(grains=[{"name": "Field Pale", "percent": 60}]),
    reply(grains=[{"name": "Moon Dust", "percent": 100}]),
    reply(yeast="Ridgepine"),
    reply(hops=[boil("Ridgepine", 0, 100)]),
    reply(og=5),
])
def test_unusable_model_output_is_an_error_not_a_recipe(brew, model):
    body = brew("a beer with pine", model=model)

    assert body["recipe"] is None
    assert "unusable" in body["error"]
    assert body["targets"]["flavors"] == ["pine"]
    assert body["candidates"]["ingredients"]["hops"]
    assert len(model.profiles) == 1  # no retry


@pytest.mark.parametrize("text", ["0 gallons of pine beer", "pine beer, 5% efficiency"])
def test_impossible_batch_sizes_and_efficiencies_are_ignored(brew, text):
    recipe = brew(text, model=reply())["recipe"]

    assert (recipe["batch_gal"], recipe["efficiency"]) == (5, 70)
