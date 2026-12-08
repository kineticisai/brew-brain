from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from . import pipeline
from .adapters import AdapterError, make_embedder, make_model
from .config import Settings
from .retrieval import Store

BUILD_HINT = "Build it with: python -m brewbrain.build"


class BrewRequest(BaseModel):
    request: str
    strict: bool = False


def create_app(settings=None, *, model=None, embedder=None):
    settings = settings or Settings.from_env()
    model = model or make_model(settings.model, settings)
    embedder = embedder or make_embedder(settings.embedder, settings)
    loaded = {}

    def open_store(body):
        if not body.request.strip():
            raise HTTPException(
                422, "Tell me at least one detail about the beer you want, "
                     "such as a style, a flavor or a strength."
            )
        if not settings.db.exists():
            raise HTTPException(503, f"No database at {settings.db}. {BUILD_HINT}")
        stamp = settings.db.stat().st_mtime_ns
        if loaded.get("stamp") != stamp:
            loaded.update(store=Store(settings.db), stamp=stamp)
        store = loaded["store"]
        if store.embedder != embedder.name:
            raise HTTPException(
                503, f"The database was built with the {store.embedder} embedder, "
                     f"not {embedder.name}. {BUILD_HINT}"
            )
        return store

    app = FastAPI(title="Brew Brain")

    @app.post("/api/profile")
    def profile(body: BrewRequest):
        """The pipeline up to the model: exactly what generation would send to it."""
        store = open_store(body)
        try:
            return pipeline.prepare(body.request, store, embedder)[1]
        except AdapterError as problem:
            raise HTTPException(502, str(problem)) from problem

    @app.post("/api/brew")
    def brew(body: BrewRequest):
        store = open_store(body)
        try:
            return pipeline.brew(body.request, store, embedder, model, body.strict)
        except AdapterError as problem:
            raise HTTPException(502, str(problem)) from problem

    return app
