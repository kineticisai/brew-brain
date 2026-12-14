"""Load the database and look up Candidates. Embeddings are used only for recipes."""

import json
import sqlite3
from collections import Counter

import numpy

from .matching import matches, matches_any
from .text import normalize

RECIPE_LIMIT = 3
STYLE_LIMIT = 3
INGREDIENT_LIMITS = {"fermentable": 10, "hop": 10, "yeast": 4}
# A candidate needs the properties the calculations use.
NEEDED = {"fermentable": ("yield",), "hop": ("alpha",), "yeast": ("attenuation",)}


class Store:
    """The database, held in memory and reloaded when it is rebuilt."""

    def __init__(self, path):
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            self.embedder = db.execute("SELECT value FROM meta WHERE key = 'embedder'").fetchone()[0]
            self.styles = {i: json.loads(d) for i, d in db.execute("SELECT id, data FROM styles")}
            self.style_names = {}
            for name, style_id in db.execute("SELECT name, style_id FROM style_names"):
                self.style_names.setdefault(name, []).append(style_id)
            self.flavors = [name for (name,) in db.execute("SELECT name FROM flavors")]
            self.families = {}
            for family, word, kind in db.execute("SELECT family, word, kind FROM families"):
                self.families.setdefault(family, []).append((word, kind))
            self.ingredients = {
                i: {"id": i, "kind": kind, "name": name, **json.loads(data)}
                for i, kind, name, data in db.execute("SELECT id, kind, name, data FROM ingredients")
            }
            rows = db.execute("SELECT style_id, data, vector FROM recipes ORDER BY id").fetchall()
        finally:
            db.close()
        self.recipes = [{"style_id": style_id, **json.loads(data)} for style_id, data, _ in rows]
        vectors = numpy.array([numpy.frombuffer(v, dtype=numpy.float32) for *_, v in rows])
        if len(rows):
            norms = numpy.linalg.norm(vectors, axis=1, keepdims=True)
            vectors = vectors / numpy.where(norms == 0, 1, norms)
        self.vectors = vectors
        self.by_key = {(i["kind"], normalize(i["name"])): i for i in self.ingredients.values()}

    def ingredient(self, kind, name):
        return self.by_key.get((kind, normalize(name)))


def similar_recipes(store, vector, exclude, avoid):
    """The closest Source Recipes that use nothing excluded and are in no ruled-out style."""
    if not store.recipes:
        return []
    scores = store.vectors @ numpy.asarray(vector, dtype=numpy.float32)
    found = []
    for index in numpy.argsort(-scores, kind="stable"):
        recipe = store.recipes[index]
        if recipe["style_id"] in avoid:
            continue
        if not any(matches_any(store.ingredients[i], exclude, store.families) for i in recipe["used"]):
            found.append(recipe)
        if len(found) == RECIPE_LIMIT:
            break
    return found


def _described_by(style, flavors):
    text = " " + normalize(" ".join(str(style.get(k) or "") for k in ("overall_impression", "aroma", "flavor"))) + " "
    return sum(f" {normalize(flavor)} " in text for flavor in flavors)


def candidate_styles(store, named, recipes, flavors, avoid):
    """The named styles, or else those of the similar recipes and those the flavors describe."""
    if named:
        return [store.styles[i] for i in named[:STYLE_LIMIT]]
    from_recipes = list(dict.fromkeys(r["style_id"] for r in recipes if r["style_id"]))
    described = sorted(
        (i for i in store.styles if i not in avoid and _described_by(store.styles[i], flavors)),
        key=lambda i: -_described_by(store.styles[i], flavors),
    )
    # Leave room for at least one style found by its description.
    keep = STYLE_LIMIT - 1 if described else STYLE_LIMIT
    chosen = list(dict.fromkeys([*from_recipes[:keep], *described, *from_recipes]))
    return [store.styles[i] for i in chosen[:STYLE_LIMIT]]


def _usage(recipes):
    """The fraction of the recipes using each ingredient."""
    counts = Counter(i for recipe in recipes for i in recipe["used"])
    return {i: count / len(recipes) for i, count in counts.items()}


def _main_grains(recipes):
    """The fermentable with the largest share in each recipe."""
    return {max(r["grains"], key=lambda grain: grain[1])[0] for r in recipes if r["grains"]}


def candidate_ingredients(store, recipes, styles, targets):
    """Ranked by flavor-tag matches combined with use in similar recipes and styles.

    Required ingredients and the similar recipes' main grains always have a place.
    """
    wanted = set(targets["flavors"])
    in_similar = _usage(recipes)
    style_ids = {style["id"] for style in styles}
    in_style = _usage([r for r in store.recipes if r["style_id"] in style_ids])
    most = max((i["uses"] for i in store.ingredients.values()), default=1) or 1

    def score(item):
        return (
            len(wanted & set(item["flavors"]))
            + in_similar.get(item["id"], 0)
            + in_style.get(item["id"], 0)
            + 0.1 * item["uses"] / most  # breaks ties in favour of common ingredients
        )

    found = {}
    for kind, limit in INGREDIENT_LIMITS.items():
        pool = sorted(
            (
                i for i in store.ingredients.values()
                if i["kind"] == kind
                and all(field in i for field in NEEDED[kind])
                and not matches_any(i, targets["exclude"], store.families)
            ),
            key=lambda i: (-score(i), i["name"]),
        )
        required = []
        for term in targets["require"]:
            best = next((i for i in pool if matches(i, term, store.families)), None)
            if best and best not in required:
                required.append(best)
        # Other spellings of an ingredient already listed would waste a place.
        common = {}
        for item in sorted(pool, key=lambda i: -i["uses"]):
            common.setdefault(item["same_as"], item)
        spellings = {i["same_as"]: i for i in required}
        # A base malt rarely carries the asked-for flavors, so ranking alone can drop it.
        main = _main_grains(recipes)
        for item in [i for i in pool if i["id"] in main] + pool:
            spellings.setdefault(item["same_as"], common[item["same_as"]])
        chosen = list(spellings.values())
        chosen += [i for i in required if i not in chosen]
        found[kind] = chosen[: max(limit, len(required))]
        # The asked-for flavors lead each ingredient's tags.
        found[kind] = [
            {**i, "flavors": sorted(i["flavors"], key=lambda f: f not in wanted)} for i in found[kind]
        ]
    return found
