"""Write the Target Profile for each Brew Request in a file, without running the model.

    python -m brewbrain.export requests.txt --out profiles.jsonl
"""

import argparse
import json
import sys
from pathlib import Path

from . import pipeline
from .adapters import make_embedder
from .config import Settings
from .retrieval import Store


def main(argv=None):
    settings = Settings.from_env()
    parser = argparse.ArgumentParser(description="Export Target Profiles as JSON lines.")
    parser.add_argument("requests", type=Path, help="one Brew Request per line")
    parser.add_argument("--out", type=Path, help="default: standard output")
    parser.add_argument("--db", type=Path, default=settings.db)
    parser.add_argument("--embedder", default=settings.embedder)
    args = parser.parse_args(argv)

    if not args.db.exists():
        raise SystemExit(f"No database at {args.db}. Build it with: python -m brewbrain.build")
    store = Store(args.db)
    embedder = make_embedder(args.embedder, settings)
    if store.embedder != embedder.name:
        raise SystemExit(f"The database was built with the {store.embedder} embedder, not {embedder.name}")

    out = args.out.open("w", encoding="utf-8") if args.out else sys.stdout
    try:
        for line in args.requests.read_text(encoding="utf-8").splitlines():
            if request := line.strip():
                profile = pipeline.prepare(request, store, embedder)[1]["target_profile"]
                out.write(json.dumps({"request": request, "target_profile": profile}, ensure_ascii=False) + "\n")
    finally:
        if args.out:
            out.close()


if __name__ == "__main__":
    main()
