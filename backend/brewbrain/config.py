import os
from dataclasses import dataclass, fields
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    model: str = "ollama"
    model_name: str = "hf.co/bartowski/Llama-3.2-1B-Instruct-GGUF"
    embedder: str = "ollama"
    embedder_name: str = "hf.co/CompendiumLabs/bge-base-en-v1.5-gguf"
    ollama_url: str = "http://127.0.0.1:11434"
    db: Path = Path("brewbrain.db")

    @classmethod
    def from_env(cls):
        """Each setting can be overridden by BREW_<NAME>, such as BREW_MODEL_NAME."""
        given = {}
        for field in fields(cls):
            value = os.environ.get(f"BREW_{field.name.upper()}")
            if value:
                given[field.name] = Path(value) if field.name == "db" else value
        return cls(**given)
