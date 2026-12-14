import pytest
from fastapi.testclient import TestClient

from brewbrain.app import create_app
from brewbrain.config import Settings


@pytest.mark.parametrize("text, expected", [
    ("a copper meadow ale please", ["Copper Meadow Ale"]),
    ("something like an Orchard IPA", ["Cloudbank IPA"]),  # alias in the style data
    ("a Harvest-Amber for autumn", ["Copper Meadow Ale"]),  # alias file
    ("a tolvik lager", ["Tølvik Lager"]),  # typed without the accent
    ("an IPA", ["Harbor IPA"]),
    ("a session ale", ["Copper Meadow Ale", "Tølvik Lager"]),
    ("a murky beer", []),  # alias switched off in the alias file
    ("something with mango", []),
    ("a lipa blossom beer", []),  # whole words only
])
def test_named_styles_become_targets(brew, text, expected):
    assert brew(text)["targets"]["styles"] == expected


def test_a_named_style_is_a_candidate_with_its_ranges(brew):
    [style] = brew("copper meadow ale")["candidates"]["styles"]

    assert style["name"] == "Copper Meadow Ale"
    assert style["vitals"]["ibu"] == {"min": 20, "max": 30}


def test_a_missing_database_says_how_to_build_it(tmp_path):
    app = create_app(Settings(model="fake", embedder="fake", db=tmp_path / "missing.db"))

    response = TestClient(app).post("/api/brew", json={"request": "an IPA"})

    assert response.status_code == 503
    assert "brewbrain.build" in response.json()["detail"]


@pytest.mark.parametrize("text, expected", [
    ("about 6.5% ABV", {"abv": 6.5}),
    ("ABV of 5", {"abv": 5}),
    ("a 4.8% copper meadow ale", {"abv": 4.8}),
    ("a 7 percent beer", {"abv": 7}),
    ("5-6% abv", {"abv": 5.5}),  # a range aims for its middle
    ("40 IBU", {"ibu": 40}),
    ("IBUs around 35", {"ibu": 35}),
    ("colour of 12 SRM", {}),  # colour is never a Target: a named style implies it
    ("SRM 8", {}),
    ("a colour of 20", {}),
    ("12 SRM, 40 IBU, 5% ABV", {"abv": 5, "ibu": 40}),
    ("a 10 gallon batch", {"batch_gal": 10}),
    ("2.5-gal please", {"batch_gal": 2.5}),
    ("my efficiency is 75%", {"efficiency": 75}),
    ("75% efficiency, 5.2% abv", {"efficiency": 75, "abv": 5.2}),
    ("ABV 6, IBU 60, 3 gallons", {"abv": 6, "ibu": 60, "batch_gal": 3}),
    ("use 20% oats", {}),
    ("0.5 oz per gallon of dry hops", {}),
])
def test_stated_numbers_become_targets(brew, text, expected):
    targets = brew(text)["targets"]

    words = ("styles", "flavors", "require", "exclude")
    assert {k: v for k, v in targets.items() if k not in words} == expected
