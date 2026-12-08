from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from brewbrain import build
from brewbrain.app import create_app
from brewbrain.config import Settings

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def database(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "test.db"
    build.main([
        "--data", str(FIXTURES / "data"),
        "--aliases", str(FIXTURES / "aliases"),
        "--db", str(path),
        "--embedder", "fake",
    ])
    return path


@pytest.fixture
def settings(database):
    return Settings(model="fake", embedder="fake", db=database)


@pytest.fixture
def client(settings):
    def make(**fakes):
        return TestClient(create_app(settings, **fakes))

    return make


@pytest.fixture
def brew(client):
    """Post a Brew Request and return the response body."""

    def post(text, *, model=None, **body):
        response = client(model=model).post("/api/brew", json={"request": text, **body})
        assert response.status_code == 200, response.text
        return response.json()

    return post
