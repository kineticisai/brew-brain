import pytest

from brewbrain.adapters import FakeModel
from brewbrain.app import create_app
from brewbrain.config import Settings


def test_a_brew_request_returns_the_models_reply(client):
    response = client(model=FakeModel("canned reply")).post(
        "/api/brew", json={"request": "something dark and roasty"}
    )

    assert response.status_code == 200
    assert response.json()["model_reply"] == "canned reply"


@pytest.mark.parametrize("text", ["", "   \n "])
def test_an_empty_brew_request_asks_for_a_detail(client, text):
    response = client().post("/api/brew", json={"request": text})

    assert response.status_code == 422
    assert "at least one detail" in response.json()["detail"]


@pytest.mark.parametrize("settings", [Settings(model="nope", embedder="fake"), Settings(model="fake", embedder="nope")])
def test_configuration_chooses_the_adapters(settings):
    with pytest.raises(ValueError, match="nope"):
        create_app(settings)
