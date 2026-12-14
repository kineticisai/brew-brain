"""Assemble the Target Profile in the approved format (docs/model-formats.md).

It states no colour: a style's name implies it (docs/adr/0002).
"""

import re

FLAVOR_LIMIT = 5
_VITALS = (("og", "OG", ".3f"), ("fg", "FG", ".3f"), ("ibu", "IBU", "g"), ("abv", "ABV", ".1f"))


def _clean(text):
    """Names must not contain the separators of the format."""
    return " ".join(re.sub(r"[|;\n]", " ", str(text)).split())


def _amount(value):
    return f"{round(value, 2):g}"


def _targets(found, store):
    lines = []
    if found["styles"]:
        lines.append("style: " + ", ".join(store.styles[i]["name"] for i in found["styles"]))
    for key in ("flavors", "require", "exclude"):
        if found[key]:
            lines.append(f"{key}: " + ", ".join(_clean(v) for v in found[key]))
    lines += [f"{key}: {found['numbers'][key]}" for key in ("abv", "ibu") if key in found["numbers"]]
    return lines


def _ingredient(item):
    columns = [_clean(item["name"])]
    if item["kind"] == "hop":
        columns.append(f"{item['alpha']:.1f}")
    elif item["kind"] == "yeast":
        columns.append(f"{item['attenuation']:.0f}")
    columns.append(", ".join(item["flavors"][:FLAVOR_LIMIT]) or "-")
    return " | ".join(columns)


def _hop(hop, name):
    name = name(hop["id"])
    if hop["use"] == "boil":
        return f"{name} boil {hop['minutes']}min {hop['ibu_share']}%"
    time = f"{hop['days']}days" if hop["use"] == "dry_hop" else f"{hop['minutes']}min"
    return f"{name} {hop['use']} {time} {_amount(hop['oz_per_gal'])}"


def _recipe(number, recipe, store, listed):
    def name(ingredient_id):
        item = store.ingredients[ingredient_id]
        # One spelling per ingredient: the one in the lists above.
        return _clean(listed.get((item["kind"], item["same_as"]), item["name"]))

    style = store.styles[recipe["style_id"]]["name"] if recipe["style_id"] else _clean(recipe["style"])
    lines = [
        f"{number}. {style or '-'} | OG {recipe['og']:.3f} | IBU {recipe['ibu']:.0f}",
        "grains: " + ", ".join(f"{name(i)} {max(1, round(percent))}" for i, percent in recipe["grains"]),
    ]
    if recipe["hops"]:
        lines.append("hops: " + "; ".join(_hop(hop, name) for hop in recipe["hops"]))
    if recipe["yeast"]:
        lines.append(f"yeast: {name(recipe['yeast'])}")
    if recipe["mash"]:
        lines.append("mash: " + "; ".join(f"{s['temp_f']}F {s['minutes']}min" for s in recipe["mash"]))
    # Source Recipes rarely say anything about fermentation, and never how long.
    if recipe["fermentation_f"]:
        lines.append(f"fermentation: {recipe['fermentation_f']}F")
    return "\n".join(lines)


def _style(style):
    parts = [style["name"]]
    for key, label, spec in _VITALS:
        limits = (style.get("vitals") or {}).get(key)
        if limits:
            parts.append(f"{label} {limits['min']:{spec}}-{limits['max']:{spec}}")
    sentence = re.split(r"(?<=[.!?])\s", str(style.get("overall_impression") or ""))[0]
    if sentence:
        parts.append(_clean(sentence))
    return " | ".join(parts)


def assemble(found, candidates, store):
    ingredients = candidates["ingredients"]
    listed = {(i["kind"], i["same_as"]): i["name"] for items in ingredients.values() for i in items}
    sections = [
        ("TARGETS", _targets(found, store)),
        ("FERMENTABLES", [_ingredient(i) for i in ingredients["fermentable"]]),
        ("HOPS", [_ingredient(i) for i in ingredients["hop"]]),
        ("YEASTS", [_ingredient(i) for i in ingredients["yeast"]]),
        ("RECIPES", [_recipe(n, r, store, listed) for n, r in enumerate(candidates["recipes"], 1)]),
        ("STYLES", [_style(s) for s in candidates["styles"]]),
    ]
    return "\n\n".join("\n".join([title, *lines]) for title, lines in sections if lines)
