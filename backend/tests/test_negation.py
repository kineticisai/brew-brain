"""What a Brew Request rules out must never be read as asked for, or dropped unsaid."""

import json
import shutil

import pytest
from composed import reply
from conftest import FIXTURES
from fastapi.testclient import TestClient

from brewbrain import build
from brewbrain.app import create_app
from brewbrain.config import Settings


def notes(body):
    return " ".join(w["message"] for w in body["warnings"] if w["level"] == "note")


def candidate_names(body, group):
    return [item["name"] for item in body["candidates"]["ingredients"][group]]


# A negated ingredient is excluded, however it is worded

@pytest.mark.parametrize("text", [
    "I don't want Sunfall",
    "I don’t want any Sunfall",
    "I dont want Sunfall",
    "I do not want Sunfall",
    "I don't like Sunfall",
    "please don't put Sunfall in it",
    "no need for Sunfall",
    "I don't want to use Sunfall",
    "anything except Sunfall",
    "I hate Sunfall",
    "no American Sunfall",
])
def test_a_negated_ingredient_is_excluded_not_required(brew, text):
    targets = brew(text)["targets"]

    assert targets["exclude"] == ["Sunfall"]
    assert "require" not in targets


@pytest.mark.parametrize("text, require, exclude", [
    ("no wheat use Sunfall", ["Sunfall"], ["wheat"]),
    ("no oats, use Sunfall or Hedgerow", ["Sunfall", "Hedgerow"], ["oats"]),
    ("no oats and use Sunfall", ["Sunfall"], ["oats"]),
    ("not too strong with Sunfall", ["Sunfall"], []),
    ("not just Sunfall", ["Sunfall"], []),
    ("no preference, use Sunfall", ["Sunfall"], []),
    ("no more than 40 IBU with Sunfall", ["Sunfall"], []),
    ("no wheat or oats or Sunfall", [], ["wheat", "oats", "Sunfall"]),
])
def test_a_negation_ends_where_its_list_ends(brew, text, require, exclude):
    targets = brew(text)["targets"]

    assert targets.get("require", []) == require
    assert targets.get("exclude", []) == exclude


# No exclusion is dropped without saying so

@pytest.mark.parametrize("text, named", [
    ("no coriander", "coriander"),
    ("a gluten free beer", "gluten"),
    ("no hops", "hops"),
    ("no American hops", "american hops"),
    ("no oats or coriander", "coriander"),
    ("no coriander, ginger or oats", "ginger"),
    ("I don't want any ginger peel in it", "ginger peel"),
])
def test_an_exclusion_that_cannot_be_applied_is_reported(brew, text, named):
    assert f"Could not exclude “{named}”" in notes(brew(text))


@pytest.mark.parametrize("text", [
    "not too strong", "not too bitter", "no preference", "not sure, something with mango",
    "no more than 5% ABV",
])
def test_a_negation_that_excludes_nothing_is_not_reported(brew, text):
    assert "Could not exclude" not in notes(brew(text))


@pytest.mark.parametrize("text", ["no Orchard yeast", "a mango beer without any orchard yeasts"])
def test_a_kind_of_yeast_is_excluded_by_name(brew, text):
    body = brew(text)

    assert body["targets"]["exclude"] == ["orchard yeast"]
    assert "Orchard Ale" not in candidate_names(body, "yeasts")
    assert "Hearth Ale" in candidate_names(body, "yeasts")
    assert "only excludes yeasts with “orchard” in the name" in notes(body)


def test_an_excluded_kind_in_the_recipe_is_a_firm_warning(brew):
    body = brew("no hearth yeast", model=reply(yeast="Hearth Ale"))

    assert any(
        w["level"] == "firm" and "Hearth Ale" in w["message"] for w in body["warnings"]
    )


# A negated style is not a Target or a Candidate

@pytest.mark.parametrize("text", [
    "not an IPA, something with mango",
    "I don't want an IPA",
    "anything but not a Harbor IPA or Cloudbank IPA",
    "something other than an IPA",
])
def test_a_negated_style_is_neither_target_nor_candidate(brew, text):
    body = brew(text)

    assert body["targets"]["styles"] == []
    assert not [s for s in body["candidates"]["styles"] if s["name"] == "Harbor IPA"]
    assert not [r for r in body["candidates"]["recipes"] if "IPA" in r["style"]]
    assert "style:" not in body["target_profile"]


def test_a_negated_style_covers_every_style_of_that_name(brew):
    body = brew("a mango beer, not an IPA")

    assert not [s for s in body["candidates"]["styles"] if "IPA" in s["name"]]


@pytest.mark.parametrize("text", [
    "a Copper Meadow Ale, not an IPA",
    "not an IPA but a Copper Meadow Ale",
    "no oats and a Copper Meadow Ale",
])
def test_a_style_asked_for_beside_a_negated_one_is_kept(brew, text):
    assert brew(text)["targets"]["styles"] == ["Copper Meadow Ale"]


@pytest.mark.parametrize("text", [
    "why not a Copper Meadow Ale?",
    "a no frills Copper Meadow Ale",
    "no-boil Copper Meadow Ale",
])
def test_a_style_is_not_ruled_out_by_a_passing_no(brew, text):
    assert brew(text)["targets"]["styles"] == ["Copper Meadow Ale"]


@pytest.mark.parametrize("text", ["no IPAs", "not an ale", "I don't want a lager"])
def test_a_ruled_out_sort_of_beer_is_not_a_candidate(brew, text):
    word = text.split()[-1].rstrip("s").lower()

    body = brew(text)

    assert not [s for s in body["candidates"]["styles"] if word in s["name"].lower().split()]
    assert "Could not exclude" not in notes(body)


@pytest.fixture
def odd_names(tmp_path):
    """Ingredient names as awkward as real ones: a blend of two hops, a malt called "Lager"."""
    shutil.copytree(FIXTURES / "data", tmp_path / "data")
    recipe = json.loads((tmp_path / "data/jsons/01-orchard-haze.json").read_text())
    body = recipe["RECIPES"]["RECIPE"]
    for key, tag, name in (("HOPS", "HOP", "Sunfall/Ridgepine"), ("FERMENTABLES", "FERMENTABLE", "Lager")):
        items = body[key][tag]
        items = items if isinstance(items, list) else [items]
        body[key][tag] = [*items, {**items[0], "NAME": name}]
    (tmp_path / "data/jsons/99-odd-names.json").write_text(json.dumps(recipe))
    database = tmp_path / "odd.db"
    build.main(["--data", str(tmp_path / "data"), "--aliases", str(FIXTURES / "aliases"),
                "--db", str(database), "--embedder", "fake"])
    app = create_app(Settings(model="fake", embedder="fake", db=database))

    def targets(text):
        return TestClient(app).post("/api/profile", json={"request": text}).json()["targets"]

    return targets


def test_a_list_is_not_read_as_one_blend(odd_names):
    assert odd_names("no Sunfall, Ridgepine or Hedgerow")["exclude"] == ["Sunfall", "Ridgepine", "Hedgerow"]


def test_not_a_lager_rules_out_the_beer_not_the_malt_of_that_name(odd_names):
    assert "exclude" not in odd_names("not a lager")
    assert odd_names("no Lager malt")["exclude"] == ["Lager"]
