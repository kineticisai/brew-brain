"""Brewing maths. Gravity is specific gravity, volume US gallons, weight pounds."""

import math

from .composed import Unusable

GRAMS_PER_OZ = 28.349523125
LITRES_PER_GAL = 3.785411784
MG_PER_LITRE_PER_OZ_PER_GAL = 7489.15
SUCROSE_PPG = 46

BATCH_GAL = 5
EFFICIENCY = 70
BOIL_MINUTES = 60
BOIL_OFF_GAL_PER_HOUR = 1.0
TRUB_GAL = 0.5
# Matches the IBU figures of the Source Recipes.
PELLET_BONUS = 1.1


def fahrenheit(celsius):
    return celsius * 9 / 5 + 32


def boil_time_factor(minutes):
    """The time part of Tinseth's utilization."""
    return (1 - math.exp(-0.04 * minutes)) / 4.15


def _ibu_per_oz(alpha, minutes, boil_gravity, batch_gal):
    utilization = 1.65 * 0.000125 ** (boil_gravity - 1) * boil_time_factor(minutes) * PELLET_BONUS
    return utilization * alpha / 100 * MG_PER_LITRE_PER_OZ_PER_GAL / batch_gal


def _ingredient(store, kind, name, *needed):
    found = store.ingredient(kind, name)
    if not found or any(field not in found for field in needed):
        raise Unusable(f"“{name}” is not a known {kind}")
    return found


def calculate(composed, store, numbers):
    """Turn the model's proportions into weights, volumes and vital statistics.

    Returns the recipe and the database ingredients it uses.
    """
    grains = [(g, _ingredient(store, "fermentable", g.name, "yield")) for g in composed.grains]
    hops = [(h, _ingredient(store, "hop", h.name, "alpha")) for h in composed.hops]
    yeast = _ingredient(store, "yeast", composed.yeast, "attenuation")

    batch = numbers.get("batch_gal", BATCH_GAL)
    efficiency = numbers.get("efficiency", EFFICIENCY)
    boil_minutes = max([BOIL_MINUTES, *(h.minutes for h, _ in hops if h.use == "boil")])
    post_boil = batch + TRUB_GAL
    pre_boil = post_boil + BOIL_OFF_GAL_PER_HOUR * boil_minutes / 60

    def points_per_lb(item):
        # Sugar dissolves completely; grain gives what the brewhouse extracts.
        kept = 1 if item.get("sugar") else efficiency / 100
        return SUCROSE_PPG * item["yield"] / 100 * kept

    total_percent = sum(g.percent for g, _ in grains)
    shares = [g.percent / total_percent for g, _ in grains]
    total_lb = (composed.og - 1) * 1000 * batch / sum(
        share * points_per_lb(item) for share, (_, item) in zip(shares, grains)
    )
    ounces = [round(total_lb * share * 16, 1) for share in shares]

    og = 1 + sum(oz / 16 * points_per_lb(item) for oz, (_, item) in zip(ounces, grains)) / batch / 1000
    boil_gravity = 1 + (og - 1) * post_boil / pre_boil
    fg = 1 + (og - 1) * (1 - yeast["attenuation"] / 100)

    boil_total = sum(h.ibu_share for h, _ in hops if h.use == "boil")
    additions, ibu = [], 0
    for hop, item in hops:
        addition = {"name": item["name"], "use": hop.use}
        if hop.use == "boil":
            per_oz = _ibu_per_oz(item["alpha"], hop.minutes, boil_gravity, batch)
            oz = round(composed.ibu * hop.ibu_share / boil_total / per_oz, 2) if boil_total else 0
            addition.update(minutes=hop.minutes, oz=oz, ibu=round(oz * per_oz, 1))
            ibu += oz * per_oz
        else:
            time = {"days": hop.days} if hop.use == "dry_hop" else {"minutes": hop.minutes}
            # Whirlpool and dry hops count as no IBU (docs/model-formats.md).
            addition.update(**time, oz=round(hop.oz_per_gal * batch, 2), ibu=0)
        additions.append(addition)

    recipe = {
        "batch_gal": batch,
        "efficiency": efficiency,
        "boil_minutes": boil_minutes,
        "pre_boil_gal": round(pre_boil, 2),
        "pre_boil_gravity": round(boil_gravity, 3),
        "og": round(og, 3),
        "fg": round(fg, 3),
        "abv": round((og - fg) * 131.25, 1),
        "ibu": round(ibu, 1),
        "grains": [
            {
                "name": item["name"],
                "percent": round(share * 100, 1),
                "lb": int(oz // 16),
                "oz": round(oz % 16, 1),
            }
            for share, oz, (_, item) in zip(shares, ounces, grains)
        ],
        "hops": additions,
        "yeast": {"name": yeast["name"], "attenuation": yeast["attenuation"]},
        "mash": [step.model_dump() for step in composed.mash],
        "fermentation": [stage.model_dump() for stage in composed.fermentation],
    }
    used = [item for _, item in grains] + [item for _, item in hops] + [yeast]
    return recipe, used
