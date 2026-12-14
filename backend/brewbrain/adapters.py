"""The model and the embedder, each chosen by name from configuration."""

import json
import urllib.error
import urllib.request
from typing import Protocol

from .composed import ComposedRecipe


class Model(Protocol):
    def compose(self, target_profile: str) -> str: ...


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Vectors for the texts being searched."""

    def embed_query(self, text: str) -> list[float]:
        """The vector for what is being searched for."""


class AdapterError(Exception):
    """A model or embedder could not be reached or used."""


class FakeModel:
    def __init__(self, reply="This is a canned reply. No model has been run."):
        self.reply = reply
        self.profiles = []

    def compose(self, target_profile):
        self.profiles.append(target_profile)
        return self.reply


class FakeEmbedder:
    """Counts words by their first letters, so texts sharing words get similar vectors."""

    name = "fake"

    def embed(self, texts):
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text):
        vector = [0.0] * 256
        for word in text.lower().split():
            slot = 0
            for letter in word.strip(".,")[:6]:
                slot = (slot * 31 + ord(letter)) % 256
            vector[slot] += 1
        return vector


def _ollama(url, path, body, timeout=300):
    request = urllib.request.Request(
        url + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as problem:
        try:
            detail = problem.read().decode(errors="replace")[:300]
        except OSError:
            detail = f"HTTP {problem.code}"
        if problem.code == 404:
            raise AdapterError(
                f"Ollama has no model called {body['model']}. See CLAUDE.md for how to create or pull it. ({detail})"
            ) from problem
        raise AdapterError(f"Ollama refused {body['model']}: {detail}") from problem
    except (OSError, ValueError) as problem:
        raise AdapterError(f"Could not reach Ollama at {url}: {problem}") from problem


class OllamaEmbedder:
    # BGE models expect this in front of a search query, but not of the documents.
    QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

    def __init__(self, url, model):
        self.url, self.model = url, model
        self.name = f"ollama:{model}"

    def embed(self, texts):
        return _ollama(self.url, "/api/embed", {"model": self.model, "input": texts})["embeddings"]

    def embed_query(self, text):
        return self.embed([self.QUERY_PREFIX + text])[0]


class OllamaModel:
    """Sends the Target Profile as the whole prompt, with no system prompt.

    Decoding is held to the output format, which a small model needs in order to
    produce readable JSON at all. Its choices are still checked afterwards.
    """

    def __init__(self, url, model):
        self.url, self.model = url, model

    def compose(self, target_profile):
        body = {
            "model": self.model,
            "prompt": target_profile,
            "stream": False,
            "format": ComposedRecipe.model_json_schema(),
            # Ollama unloads a model after 5 minutes idle, and loading this one takes a while.
            "keep_alive": "30m",
            "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 1024},
        }
        return _ollama(self.url, "/api/generate", body)["response"]


MODELS = {
    "fake": lambda settings: FakeModel(),
    "ollama": lambda settings: OllamaModel(settings.ollama_url, settings.model_name),
}
EMBEDDERS = {
    "fake": lambda settings: FakeEmbedder(),
    "ollama": lambda settings: OllamaEmbedder(settings.ollama_url, settings.embedder_name),
}


def _choose(kind, adapters, name, settings):
    if name not in adapters:
        raise ValueError(f"Unknown {kind} {name!r}. Available: {', '.join(adapters)}")
    return adapters[name](settings)


def make_model(name, settings):
    return _choose("model", MODELS, name, settings)


def make_embedder(name, settings):
    return _choose("embedder", EMBEDDERS, name, settings)
