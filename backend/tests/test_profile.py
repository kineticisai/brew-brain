import json

import pytest

from brewbrain import export
from brewbrain.adapters import FakeModel

REQUEST = "A Cloudbank IPA with mango and pine, no wheat, around 6.5% ABV, use Sunfall, 10 gallons"


def sections(profile):
    return {block.split("\n")[0]: block.split("\n")[1:] for block in profile.split("\n\n")}


def profile_of(client, text):
    response = client().post("/api/profile", json={"request": text})
    assert response.status_code == 200, response.text
    return response.json()["target_profile"]


def test_the_profile_follows_the_approved_format(client):
    found = sections(profile_of(client, REQUEST))

    assert list(found) == ["TARGETS", "FERMENTABLES", "HOPS", "YEASTS", "RECIPES", "STYLES"]
    # Batch Size is not in the profile.
    assert found["TARGETS"] == [
        "style: Cloudbank IPA", "flavors: mango, pine", "require: Sunfall", "exclude: wheat", "abv: 6.5",
    ]
    assert "Soft Oat Flake | creamy" in found["FERMENTABLES"]
    assert "Sunfall | 13.0 | mango, orange" in found["HOPS"]
    assert "Plain Ale | 78 | -" in found["YEASTS"]
    assert found["STYLES"] == [
        "Cloudbank IPA | OG 1.060-1.072 | FG 1.012-1.016 | IBU 30-50 | ABV 6.0-7.5 "
        "| A made-up soft, cloudy beer with mango and peach."
    ]


@pytest.mark.parametrize("text", [REQUEST, "a Copper Meadow Ale, 12 SRM", "something with toast"])
def test_the_profile_states_no_colour(client, text):
    profile = profile_of(client, text)

    assert "SRM" not in profile and "°L" not in profile


def test_recipe_blocks_use_the_units_of_the_output(client):
    profile = profile_of(client, "Orchard Haze Cloudbank IPA")

    # 85.1 g and 113.4 g in 5 gal are 0.6 and 0.8 oz per gallon. The mash hop is dropped.
    assert (
        " Cloudbank IPA | OG 1.064 | IBU 40\n"
        "grains: Field Pale 80, Soft Oat Flake 20\n"
        "hops: Ridgepine boil 60min 100%; Sunfall whirlpool 20min 0.6; Sunfall dry_hop 4days 0.8\n"
        "yeast: Orchard Ale\n"
        "mash: 154F 60min\n"
        "fermentation: 66F"
    ) in profile


def test_first_wort_is_boil_and_a_flameout_addition_is_whirlpool(client):
    profile = profile_of(client, "Meadow Copper Harvest Amber")

    assert "hops: Quiet Valley boil 60min 100%; Quiet Valley whirlpool 0min 0.14\n" in profile


def test_export_is_exactly_what_generation_sends_to_the_model(client):
    model = FakeModel()

    body = client(model=model).post("/api/brew", json={"request": REQUEST}).json()

    assert model.profiles == [profile_of(client, REQUEST)] == [body["target_profile"]]


def test_many_requests_are_exported_in_one_command(client, database, tmp_path):
    requests = tmp_path / "requests.txt"
    requests.write_text(f"{REQUEST}\n\nsomething with toast\n")
    out = tmp_path / "profiles.jsonl"

    export.main([str(requests), "--out", str(out), "--db", str(database), "--embedder", "fake"])

    assert [json.loads(line) for line in out.read_text().splitlines()] == [
        {"request": text, "target_profile": profile_of(client, text)}
        for text in (REQUEST, "something with toast")
    ]


def test_recipe_blocks_use_the_spelling_listed_above_them(client):
    profile = profile_of(client, "Night Porter")

    [spelling] = [name for name in ("Hedge Row", "Hedgerow") if name in profile]
    assert f"{spelling} boil 60min" in profile and f"{spelling} boil 10min" in profile
