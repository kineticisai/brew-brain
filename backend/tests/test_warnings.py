from composed import boil, reply


def messages(body, level):
    return [w["message"] for w in body["warnings"] if w["level"] == level]


def test_a_missing_required_ingredient_is_a_firm_warning(brew):
    body = brew("use Sunfall", model=reply())

    assert messages(body, "firm") == ["Required ingredient “Sunfall” is not in the recipe."]
    assert body["recipe"]


def test_an_excluded_ingredient_in_the_recipe_is_a_firm_warning(brew):
    grains = [{"name": "Field Pale", "percent": 90}, {"name": "Pale Wheat", "percent": 10}]

    body = brew("no wheat", model=reply(grains=grains))

    assert messages(body, "firm") == ["Excluded “wheat” is in the recipe: Pale Wheat."]
    assert body["recipe"]


def test_departures_from_numbers_flavors_and_style_ranges_are_reported(brew):
    body = brew("a Harbor IPA with mango, 6% ABV", model=reply())

    assert messages(body, "departure") == [
        "ABV is 5.0%, not the 6% asked for.",
        "No ingredient in the recipe is tagged “mango”.",
        "Harbor IPA: OG 1.050 is outside 1.055-1.065.",
        "Harbor IPA: IBU 39.9 is outside 50-70.",
        "Harbor IPA: ABV 5.0 is outside 5.5-6.8.",
    ]
    assert body["recipe"]
    assert "style_check" not in body


def test_a_recipe_that_meets_its_targets_has_no_warnings(brew):
    body = brew("pine, 40 IBU, 5% ABV", model=reply())

    assert body["warnings"] == []


def test_colour_is_never_warned_about(brew):
    # The recipe is far paler than a Copper Meadow Ale, and than the figure typed.
    body = brew("a Copper Meadow Ale, 30 SRM", model=reply())

    assert not any("SRM" in warning["message"] for warning in body["warnings"])


def test_strict_mode_passes_or_fails_each_style_range(brew):
    check = brew("a Harbor IPA", model=reply(), strict=True)["style_check"]

    assert check["passed"] is False
    [style] = check["styles"]
    assert {stat: result["passed"] for stat, result in style["ranges"].items()} == {
        "og": False, "fg": True, "ibu": False, "abv": False,
    }


def test_strict_mode_passes_a_recipe_in_style(brew):
    grains = [
        {"name": "Field Pale", "percent": 75},
        {"name": "Amber Toast", "percent": 18},
        {"name": "Deep Kiln", "percent": 7},
    ]
    model = reply(og=1.048, ibu=25, grains=grains, hops=[boil("Quiet Valley", 60, 100)])

    check = brew("a Copper Meadow Ale", model=model, strict=True)["style_check"]

    assert check["passed"] is True


def test_strict_mode_has_no_verdict_without_style_ranges(brew):
    check = brew("a Cellar Experiment", model=reply(), strict=True)["style_check"]

    assert check == {"passed": None, "styles": []}
