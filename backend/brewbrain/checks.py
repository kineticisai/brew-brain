"""Compare a Generated Recipe with its Targets. Only ingredient Targets are firm."""

from .matching import matches

# How far a stated number may be missed before it is worth reporting.
_NUMBERS = {"abv": ("ABV", 0.5, "%"), "ibu": ("IBU", 5, "")}
_STATS = (("og", "OG", ".3f"), ("fg", "FG", ".3f"), ("ibu", "IBU", "g"), ("abv", "ABV", "g"))
_SHOWN = {"og": ".3f", "fg": ".3f", "ibu": ".1f", "abv": ".1f"}


def _firm(found, used, families):
    for term in found["require"]:
        if not any(matches(item, term, families) for item in used):
            yield f"Required ingredient “{term}” is not in the recipe."
    for term in found["exclude"]:
        names = dict.fromkeys(item["name"] for item in used if matches(item, term, families))
        if names:
            yield f"Excluded “{term}” is in the recipe: {', '.join(names)}."


def style_ranges(recipe, style):
    """Each of the style's ranges, with whether the recipe is inside it."""
    return {
        key: {"value": recipe[key], **limits, "passed": limits["min"] <= recipe[key] <= limits["max"]}
        for key, _, _ in _STATS
        if (limits := (style.get("vitals") or {}).get(key))
    }


def _departures(found, recipe, used, styles):
    for key, (label, tolerance, unit) in _NUMBERS.items():
        asked = found["numbers"].get(key)
        if asked is not None and abs(recipe[key] - asked) > tolerance:
            yield f"{label} is {recipe[key]}{unit}, not the {asked}{unit} asked for."
    tagged = {flavor for item in used for flavor in item["flavors"]}
    for flavor in found["flavors"]:
        if flavor not in tagged:
            yield f"No ingredient in the recipe is tagged “{flavor}”."

    # A name such as "stout" covers several styles: report against the closest one.
    checked = [(style, style_ranges(recipe, style)) for style in styles if style.get("vitals")]
    if checked:
        style, ranges = min(checked, key=lambda c: sum(not r["passed"] for r in c[1].values()))
        for key, label, spec in _STATS:
            result = ranges.get(key)
            if result and not result["passed"]:
                yield (
                    f"{style['name']}: {label} {result['value']:{_SHOWN[key]}} is outside "
                    f"{result['min']:{spec}}-{result['max']:{spec}}."
                )


def check(found, recipe, used, store):
    styles = [store.styles[i] for i in found["styles"]]
    return [
        *({"level": "firm", "message": m} for m in _firm(found, used, store.families)),
        *({"level": "departure", "message": m} for m in _departures(found, recipe, used, styles)),
    ]


def strict_style_check(found, recipe, store):
    """Pass or fail against every range of each named style that has ranges."""
    styles = []
    for style_id in found["styles"]:
        ranges = style_ranges(recipe, store.styles[style_id])
        if ranges:
            passed = all(r["passed"] for r in ranges.values())
            styles.append({"style": store.styles[style_id]["name"], "passed": passed, "ranges": ranges})
    return {"passed": any(s["passed"] for s in styles) if styles else None, "styles": styles}
