"""The stages in order: parsing, retrieval, assembly, model, calculations, checks."""

from . import composed, retrieval
from .adapters import AdapterError
from .calculations import calculate
from .checks import check, strict_style_check
from .matching import matches_any
from .parsing import Lexicon, parse
from .profile import assemble

PUBLIC = ("name", "flavors", "alpha", "yield", "attenuation")
PUBLIC_VITALS = ("og", "fg", "ibu", "abv")


def read_targets(request, store):
    lexicon = Lexicon(store.style_names, store.ingredients.values(), store.families, store.flavors)
    return parse(request, lexicon)


def retrieve(request, found, store, embedder):
    recipes = retrieval.similar_recipes(
        store, embedder.embed_query(request), found["exclude"], found["avoid_styles"]
    )
    styles = retrieval.candidate_styles(
        store, found["styles"], recipes, found["flavors"], found["avoid_styles"]
    )
    ingredients = retrieval.candidate_ingredients(store, recipes, styles, found)
    return {"recipes": recipes, "styles": styles, "ingredients": ingredients}


def public_targets(found, store):
    targets = {"styles": [store.styles[i]["name"] for i in found["styles"]]}
    targets.update({key: found[key] for key in ("flavors", "require", "exclude") if found[key]})
    targets.update(found["numbers"])
    return targets


def _public_style(style):
    vitals = style.get("vitals")
    shown = {k: vitals[k] for k in PUBLIC_VITALS if k in vitals} if vitals else None
    return {"id": style["id"], "name": style["name"], "vitals": shown}


def public_candidates(candidates):
    return {
        "styles": [_public_style(s) for s in candidates["styles"]],
        "recipes": [{k: r[k] for k in ("name", "style", "og", "ibu")} for r in candidates["recipes"]],
        "ingredients": {
            f"{kind}s": [{k: i[k] for k in PUBLIC if k in i} for i in items]
            for kind, items in candidates["ingredients"].items()
        },
    }


def warnings_before_composing(found, store):
    warnings = [
        {"level": "note", "message": f"Could not exclude “{name}”: it is not a known ingredient."}
        for name in found["unknown_exclusions"]
    ]
    for term in found["partial_exclusions"]:
        qualifier, _, kind = term.rpartition(" ")
        kind = {"malt": "malts", "yeast": "yeasts"}.get(kind, kind)
        message = f"“{term}” only excludes {kind} with “{qualifier}” in the name."
        warnings.append({"level": "note", "message": message})
    for term in found["require"]:
        if matches_any({"name": term, "kind": ""}, found["exclude"], store.families):
            warnings.append({"level": "note", "message": f"“{term}” is both required and excluded."})
    return warnings


def prepare(request, store, embedder):
    """Everything up to the model: used both to generate and to export training input."""
    found = read_targets(request, store)
    candidates = retrieve(request, found, store, embedder)
    return found, {
        "targets": public_targets(found, store),
        "candidates": public_candidates(candidates),
        "target_profile": assemble(found, candidates, store),
        "warnings": warnings_before_composing(found, store),
    }


def brew(request, store, embedder, model, strict=False):
    found, result = prepare(request, store, embedder)
    result.update(recipe=None, error=None, model_reply=None)
    try:
        result["model_reply"] = model.compose(result["target_profile"])
        recipe, used = calculate(composed.read(result["model_reply"]), store, found["numbers"])
    except AdapterError as problem:
        result["error"] = str(problem)
    except composed.Unusable as problem:
        result["error"] = f"The model's output is unusable, so there is no recipe. {problem}"
    else:
        result["recipe"] = recipe
        result["warnings"] += check(found, recipe, used, store)
        if strict:
            result["style_check"] = strict_style_check(found, recipe, store)
    return result
