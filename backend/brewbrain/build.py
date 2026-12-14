"""Build the SQLite database from the data directory and the alias files.

    python -m brewbrain.build
"""

import argparse
import csv
import json
import sqlite3
from array import array
from collections import Counter
from pathlib import Path

from .adapters import make_embedder
from .config import Settings
from .sources import KINDS, read_recipes
from .text import normalize

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE styles (id TEXT PRIMARY KEY, name TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE style_names (name TEXT NOT NULL, style_id TEXT NOT NULL REFERENCES styles(id));
CREATE TABLE flavors (name TEXT PRIMARY KEY);
CREATE TABLE families (family TEXT NOT NULL, word TEXT NOT NULL, kind TEXT NOT NULL);
CREATE TABLE ingredients (id INTEGER PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE recipes (id INTEGER PRIMARY KEY, style_id TEXT, data TEXT NOT NULL, vector BLOB NOT NULL);
"""
# The flavor table calls fermentables "malt".
FLAVOR_KINDS = {"malt": "fermentable", "hop": "hop", "yeast": "yeast"}


def _rows(path):
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def read_style_names(styles, alias_file):
    """Map every name a style goes by to its ids. The alias file has the last word."""
    names = {}
    for style in styles:
        for name in [style["name"], *style.get("aliases", [])]:
            names.setdefault(normalize(name), {})[style["id"]] = None

    ids = {style["name"]: style["id"] for style in styles}
    overrides = {}
    for row in _rows(alias_file):
        targets = overrides.setdefault(normalize(row["name"]), {})
        if row["style"]:
            if row["style"] not in ids:
                raise SystemExit(f"{alias_file}: unknown style {row['style']!r}")
            targets[ids[row["style"]]] = None
    names.update(overrides)
    return names


def load_styles(db, data, aliases):
    source = data / "bjcp_2021_styles.json"
    styles = json.loads(source.read_text(encoding="utf-8"))["styles"]
    db.executemany(
        "INSERT INTO styles VALUES (?, ?, ?)",
        [(s["id"], s["name"], json.dumps(s)) for s in styles],
    )
    names = read_style_names(styles, aliases / "styles.csv")
    db.executemany(
        "INSERT INTO style_names VALUES (?, ?)",
        [(name, style_id) for name, ids in names.items() for style_id in ids],
    )
    return styles, names


def load_flavors(db, data, aliases):
    """Return a function giving the flavor tags of an ingredient."""
    vocabulary = (data / "flavor_vocabulary.txt").read_text(encoding="utf-8")
    words = [w.strip() for w in vocabulary.replace("\n", ",").split(",") if w.strip()]
    db.executemany("INSERT OR IGNORE INTO flavors VALUES (?)", [(w,) for w in words])
    db.executemany(
        "INSERT INTO families VALUES (?, ?, ?)",
        [(normalize(r["family"]), normalize(r["word"]), r.get("kind") or "") for r in _rows(aliases / "families.csv")],
    )

    tags = {}
    for row in _rows(data / "ingredient_flavors.csv"):
        identity = (FLAVOR_KINDS.get(row["type"]), normalize(row["ingredient"]))
        tags.setdefault(identity, {})[row["flavor"]] = None

    linked = {}
    for row in _rows(aliases / "ingredients.csv"):
        target = (row["kind"], normalize(row["flavor_name"]))
        if target not in tags:
            print(f"Warning: ingredients.csv names {row['flavor_name']!r}, which has no flavor tags")
        linked.setdefault((row["kind"], normalize(row["name"])), []).append(target)

    def flavors(identity):
        kind, key = identity
        suffix = {"fermentable": "malt", "yeast": "yeast"}.get(kind)
        targets = linked.get(identity) or [identity, (kind, f"{key} {suffix}")]
        found = {}
        for target in targets:
            found.update(tags.get(target, {}))
        return list(found)

    def spelling_of(identity):
        """What marks two names as one ingredient: the flavor name both are linked to."""
        targets = linked.get(identity)
        return " + ".join(key for _, key in targets) if targets else identity[1]

    return flavors, spelling_of


def embedding_text(recipe, ingredients):
    names = ", ".join(ingredients.name(identity) for identity in recipe["used"])
    return f"{recipe['name']}. {recipe['style']}. {names}."


def load_recipes(db, data, flavors, spelling_of, style_names, embedder):
    recipes, ingredients, unreadable = read_recipes(data / "jsons")

    uses = Counter(identity for recipe in recipes for identity in recipe["used"])
    ids = {}
    for number, identity in enumerate(ingredients.seen, 1):
        ids[identity] = number
        entry = {**ingredients.properties(identity), "flavors": flavors(identity),
                 "uses": uses[identity], "same_as": spelling_of(identity)}
        db.execute(
            "INSERT INTO ingredients VALUES (?, ?, ?, ?)",
            (number, identity[0], ingredients.name(identity), json.dumps(entry)),
        )

    texts = [embedding_text(recipe, ingredients) for recipe in recipes]
    vectors = []
    for start in range(0, len(texts), 64):
        vectors += embedder.embed(texts[start : start + 64])
        print(f"\rEmbedded {len(vectors)}/{len(texts)} recipes", end="", flush=True)
    print()

    for recipe, vector in zip(recipes, vectors):
        stored = {
            **{k: recipe[k] for k in ("name", "style", "og", "ibu", "mash", "fermentation_f")},
            "grains": [(ids[i], round(percent, 1)) for i, percent in recipe["grains"]],
            "hops": [{**hop, "id": ids[hop["id"]]} for hop in recipe["hops"]],
            "yeast": ids.get(recipe["yeast"]),
            "used": [ids[i] for i in recipe["used"]],
        }
        matched = style_names.get(normalize(recipe["style"])) or {}
        db.execute(
            "INSERT INTO recipes (style_id, data, vector) VALUES (?, ?, ?)",
            (next(iter(matched), None), json.dumps(stored), array("f", vector).tobytes()),
        )

    for kind in KINDS:
        unmatched = sorted(
            (i for i in ingredients.seen if i[0] == kind and not flavors(i) and uses[i]),
            key=lambda i: -uses[i],
        )
        if unmatched:
            listed = ", ".join(f"{ingredients.name(i)} ({uses[i]})" for i in unmatched[:20])
            print(f"Most common {kind} names without flavor tags: {listed}")
    if unreadable:
        print(f"Skipped {unreadable} unreadable recipe files")
    return len(recipes), len(ingredients.seen)


def main(argv=None):
    settings = Settings.from_env()
    parser = argparse.ArgumentParser(description="Build the Brew Brain database.")
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--aliases", type=Path, default=Path("aliases"))
    parser.add_argument("--db", type=Path, default=settings.db)
    parser.add_argument("--embedder", default=settings.embedder)
    args = parser.parse_args(argv)
    embedder = make_embedder(args.embedder, settings)

    # Build beside the old database, so a failed build leaves it in place.
    partial = args.db.with_name(args.db.name + ".partial")
    partial.unlink(missing_ok=True)
    db = sqlite3.connect(partial)
    try:
        with db:
            db.executescript(SCHEMA)
            db.execute("INSERT INTO meta VALUES ('embedder', ?)", (embedder.name,))
            styles, style_names = load_styles(db, args.data, args.aliases)
            flavors, spelling_of = load_flavors(db, args.data, args.aliases)
            recipes, ingredients = load_recipes(db, args.data, flavors, spelling_of, style_names, embedder)
    finally:
        db.close()
    partial.replace(args.db)
    print(f"Built {args.db}: {len(styles)} styles, {recipes} recipes, {ingredients} ingredients")


if __name__ == "__main__":
    main()
