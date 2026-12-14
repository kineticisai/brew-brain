import pytest

from brewbrain import retrieval


def names(items):
    return [item["name"] for item in items]


def ingredient_names(body):
    return [item["name"] for group in body["candidates"]["ingredients"].values() for item in group]


# Similar Source Recipes (ticket 04)

def test_similar_source_recipes_are_returned(brew):
    recipes = brew("Harbor Bitter with Ridgepine")["candidates"]["recipes"]

    assert len(recipes) == 3
    assert {"Harbor Bitter"} <= set(names(recipes))


def test_extract_and_cider_recipes_are_not_source_recipes(brew):
    for text in ("Extract Shortcut Syrup Concentrate", "Orchard Cider"):
        assert not {"Extract Shortcut", "Orchard Cider"} & set(names(brew(text)["candidates"]["recipes"]))


def test_a_request_with_no_style_still_gets_candidate_styles(brew):
    body = brew("something with toast and honey")

    assert body["targets"]["styles"] == []
    assert "Copper Meadow Ale" in names(body["candidates"]["styles"])  # described with both


# Candidate ingredients (ticket 05)

@pytest.mark.parametrize("text, flavors", [
    ("mango and pine", ["mango", "pine"]),
    ("something piney and toasty", ["pine", "toast"]),
    ("lots of mangoes", ["mango"]),
    ("a Harbor IPA", []),
])
def test_flavor_words_become_targets(brew, text, flavors):
    assert brew(text)["targets"].get("flavors", []) == flavors


def test_hops_matching_more_flavors_rank_higher(brew):
    hops = names(brew("mango and pine")["candidates"]["ingredients"]["hops"])

    assert hops[0] == "Lonely Peak"  # the only hop tagged with both
    assert set(hops[1:3]) == {"Sunfall", "Ridgepine"}


def test_properties_come_from_the_source_recipes(brew):
    found = brew("mango, toast and peach")["candidates"]["ingredients"]
    by_name = {item["name"]: item for group in found.values() for item in group}

    assert by_name["Sunfall"]["alpha"] == 13
    assert by_name["Amber Toast"]["yield"] == 76
    assert by_name["Orchard Ale"]["attenuation"] == 74


def test_candidates_carry_no_colour(brew):
    candidates = brew("a Copper Meadow Ale")["candidates"]

    assert not any("color" in item for group in candidates["ingredients"].values() for item in group)
    [style] = candidates["styles"]
    assert set(style["vitals"]) == {"og", "fg", "ibu", "abv"}


def test_the_alias_file_gives_an_ingredient_its_flavor_tags(brew):
    [pale] = [i for i in brew("cracker")["candidates"]["ingredients"]["fermentables"] if i["name"] == "Field Pale"]

    assert pale["flavors"] == ["cracker", "bread"]  # the asked-for flavor first


def test_an_unmatched_ingredient_is_usable_without_flavor_tags(brew):
    found = brew("Night Porter roast")["candidates"]["ingredients"]["fermentables"]
    [grain] = [i for i in found if i["name"] == "Mystery Grain"]

    assert grain["flavors"] == []


def test_spellings_of_one_ingredient_take_one_place(brew):
    hops = names(brew("Night Porter")["candidates"]["ingredients"]["hops"])

    assert len({"Hedgerow", "Hedge Row"} & set(hops)) == 1


def test_extracts_are_never_candidates(brew):
    assert "Syrup Concentrate" not in ingredient_names(brew("an all grain beer"))


def test_the_build_reports_unmatched_names(tmp_path, capsys):
    from brewbrain import build
    from conftest import FIXTURES

    build.main(["--data", str(FIXTURES / "data"), "--aliases", str(FIXTURES / "aliases"),
                "--db", str(tmp_path / "a.db"), "--embedder", "fake"])

    assert "Mystery Grain" in capsys.readouterr().out


def test_flavored_grains_do_not_crowd_out_a_similar_recipes_main_grain(brew, monkeypatch):
    monkeypatch.setitem(retrieval.INGREDIENT_LIMITS, "fermentable", 2)

    found = brew("caramel, toffee, toast and honey")["candidates"]["ingredients"]["fermentables"]

    assert "Field Pale" in names(found)  # untagged by these flavors, but the bulk of each grain bill
    assert len(found) == 2


# Required and excluded ingredients (ticket 06)

@pytest.mark.parametrize("text, require, exclude", [
    ("use Sunfall, no wheat", ["Sunfall"], ["wheat"]),
    ("a Sunfall pale beer", ["Sunfall"], []),
    ("no wheat or oats please", [], ["wheat", "oats"]),
    ("without Sunfall, Ridgepine or Hedgerow", [], ["Sunfall", "Ridgepine", "Hedgerow"]),
    ("wheat-free", [], ["wheat"]),
    ("don't use crystal malt", [], ["crystal"]),
    ("no oats but use Sunfall and Hedgerow", ["Sunfall", "Hedgerow"], ["oats"]),
    ("include Deep Kiln", ["Deep Kiln"], []),
    ("a crystal malt backbone", ["crystal"], []),
    ("with Amber Toast", ["Amber Toast"], []),
    ("I have some Deep Kiln", ["Deep Kiln"], []),
])
def test_required_and_excluded_ingredients_become_targets(brew, text, require, exclude):
    targets = brew(text)["targets"]

    assert targets.get("require", []) == require
    assert targets.get("exclude", []) == exclude


def test_excluded_words_are_not_flavor_or_required_targets(brew):
    targets = brew("no chocolate, not too bitter, no Sunfall, mango")["targets"]

    assert targets["flavors"] == ["mango"]
    assert "require" not in targets


def test_a_required_ingredient_is_always_a_candidate(brew):
    found = brew("a Copper Meadow Ale, use Lonely Peak")

    assert "Lonely Peak" in names(found["candidates"]["ingredients"]["hops"])


def test_an_excluded_family_never_appears(brew):
    body = brew("a Cloudbank IPA like Wheat Cloud, no wheat")

    assert "Pale Wheat" not in ingredient_names(body)
    assert "Wheat Cloud" not in names(body["candidates"]["recipes"])


def test_an_excluded_ingredient_is_not_offered_by_a_similar_recipe(brew):
    body = brew("Orchard Haze, no Sunfall")

    assert "Sunfall" not in ingredient_names(body)
    assert "Orchard Haze" not in names(body["candidates"]["recipes"])


def test_an_exclusion_that_names_no_ingredient_is_reported(brew):
    body = brew("a mango beer without banana")

    assert any("banana" in warning["message"] for warning in body["warnings"])
