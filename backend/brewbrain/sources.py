"""Read the Source Recipes, and the ingredient properties they imply."""

import json
import re
from collections import Counter
from statistics import median

from .calculations import GRAMS_PER_OZ, LITRES_PER_GAL, boil_time_factor, fahrenheit
from .text import normalize

KINDS = ("fermentable", "hop", "yeast")


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _items(recipe, group, tag):
    """BeerXML-as-JSON holds a string, one object or a list."""
    holder = recipe.get(group)
    found = holder.get(tag) if isinstance(holder, dict) else None
    return found if isinstance(found, list) else [found] if isinstance(found, dict) else []


class Ingredients:
    """Every spelling and property seen for each ingredient."""

    def __init__(self):
        self.seen = {}

    def add(self, kind, item, **properties):
        name = str(item.get("NAME") or "").strip()
        key = normalize(name)
        if not key or key == "unspecified yeast":
            return None
        entry = self.seen.setdefault((kind, key), {"names": Counter(), "values": {}, "types": Counter()})
        entry["names"][name] += 1
        if item.get("TYPE") and kind == "fermentable":
            entry["types"][item["TYPE"]] += 1
        for field, value in properties.items():
            entry["values"].setdefault(field, []).append(value)
        return (kind, key)

    def name(self, identity):
        return self.seen[identity]["names"].most_common(1)[0][0]

    def properties(self, identity):
        entry = self.seen[identity]
        found = {}
        for field, values in entry["values"].items():
            # Colour 0 is real (sugar); a zero yield, alpha or attenuation is a gap.
            usable = [v for v in values if v > 0 or field == "color"]
            if usable:
                found[field] = round(median(usable), 1)
        if entry["types"]:
            found["sugar"] = entry["types"].most_common(1)[0][0] == "Sugar"
        return found


def read_recipe(recipe, ingredients):
    """One all-grain beer in the units the model returns, or None for anything else."""
    style = recipe.get("STYLE") if isinstance(recipe.get("STYLE"), dict) else {}
    if recipe.get("TYPE") != "All Grain" or style.get("TYPE") in ("Cider", "Mead"):
        return None
    batch_gal = number(recipe.get("BATCH_SIZE")) / LITRES_PER_GAL
    if batch_gal <= 0:
        return None

    used = []
    grains = Counter()
    for item in _items(recipe, "FERMENTABLES", "FERMENTABLE"):
        if "Extract" in str(item.get("TYPE")):
            continue
        identity = ingredients.add(
            "fermentable", item, color=number(item.get("COLOR")), **{"yield": number(item.get("YIELD"))}
        )
        if identity:
            used.append(identity)
            grains[identity] += number(item.get("AMOUNT"))
    total = sum(grains.values())
    if total <= 0:
        return None

    boil_time = number(recipe.get("BOIL_TIME")) or 60
    hops = []
    for item in _items(recipe, "HOPS", "HOP"):
        alpha, kg, use = number(item.get("ALPHA")), number(item.get("AMOUNT")), item.get("USE")
        identity = ingredients.add("hop", item, alpha=alpha)
        if not identity:
            continue
        used.append(identity)
        if use == "Mash":
            continue
        time = boil_time if use == "First Wort" else number(item.get("TIME"))
        per_gal = kg * 1000 / GRAMS_PER_OZ / batch_gal
        if use == "Dry Hop":
            hops.append({"id": identity, "use": "dry_hop", "days": max(1, round(time / 1440)), "oz_per_gal": per_gal})
        elif use == "Aroma" or time <= 0:
            hops.append({"id": identity, "use": "whirlpool", "minutes": round(time), "oz_per_gal": per_gal})
        else:
            bitterness = kg * alpha * boil_time_factor(time)
            hops.append({"id": identity, "use": "boil", "minutes": round(time), "bitterness": bitterness})
    bitterness = sum(h.get("bitterness", 0) for h in hops)
    for hop in hops:
        if hop["use"] == "boil":
            hop["ibu_share"] = round(100 * hop.pop("bitterness") / bitterness) if bitterness else 0

    yeast = None
    for item in _items(recipe, "YEASTS", "YEAST"):
        identity = ingredients.add("yeast", item, attenuation=number(item.get("ATTENUATION")))
        if identity:
            used.append(identity)
            yeast = yeast or identity

    mash = recipe.get("MASH") if isinstance(recipe.get("MASH"), dict) else {}
    steps = [
        {"temp_f": round(fahrenheit(number(s.get("STEP_TEMP")))), "minutes": round(number(s.get("STEP_TIME")))}
        for s in _items(mash, "MASH_STEPS", "MASH_STEP")
        if number(s.get("STEP_TEMP")) > 0 and number(s.get("STEP_TIME")) > 0
    ]
    ferment = re.search(r"Fermentation temp:\s*(\d+)\s*°?\s*F", str(recipe.get("NOTES")))

    return {
        "name": str(recipe.get("NAME") or "Unnamed"),
        "style": str(style.get("NAME") or ""),
        "og": number(recipe.get("OG")),
        "ibu": number(recipe.get("IBU")),
        "grains": [(identity, 100 * kg / total) for identity, kg in grains.most_common()],
        "hops": hops,
        "yeast": yeast,
        "mash": steps,
        "fermentation_f": int(ferment.group(1)) if ferment else None,
        "used": list(dict.fromkeys(used)),
    }


def read_recipes(directory):
    ingredients = Ingredients()
    recipes, unreadable = [], 0
    for path in sorted(directory.glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))["RECIPES"]["RECIPE"]
            recipe = read_recipe(raw, ingredients)
        except (ValueError, KeyError, TypeError, AttributeError):
            unreadable += 1
            continue
        if recipe:
            recipes.append(recipe)
    return recipes, ingredients, unreadable
